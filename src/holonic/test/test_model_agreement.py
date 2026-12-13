"""Agreement between the SysML v2 model in ``model/`` and ``docs/SPEC.md``.

``model/`` is the record of holonic's requirements and architecture
(D-0.10.0-1). ``docs/SPEC.md`` is deprecated and stays in agreement with the
model while it remains, apart from its deprecation notice, which the model
does not carry. A requirement is changed in both files, and these tests fail
while the two differ. They read the model, the specification, and
``docs/DECISIONS.md`` as text with the standard library, so the package and
its tests need no SysML tool. They rebuild, from ``docs/SPEC.md``, the lines
the model must hold for each item and compare them with the model's lines.

Text is compared under two normalizations, and no other.

- An item's text, a nested note, and an annotation's value are single lines in
  ``docs/SPEC.md``. Each is compared character for character with what stands
  between ``/* `` and `` */`` on one line of the model, or between the quotes
  of a string.
- A prose paragraph (Intent, Purpose, the paragraphs under Personas and
  Agents, the comment lines of the front matter, and the note on ``created``)
  is compared after every run of whitespace in it becomes one space.

The module map of Appendix B is compared line for line.

The tests run when a directory above this file holds ``pyproject.toml``,
``docs/SPEC.md``, and ``model/``, and skip otherwise. An installed copy in a
virtual environment inside the checkout therefore runs them.
"""

from __future__ import annotations

import ast
import pathlib
import re
import tomllib
from collections import Counter
from dataclasses import dataclass, field

import pytest


def _find_repo_root() -> pathlib.Path | None:
    """Locate the source checkout by walking up from this file."""
    for parent in pathlib.Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").is_file() and (parent / "docs" / "SPEC.md").is_file():
            return parent
    return None


ROOT = _find_repo_root()

needs_model = pytest.mark.skipif(
    ROOT is None or not (ROOT / "model" / "requirements.sysml").is_file(),
    reason="not running from a source checkout; docs and model sources unavailable",
)

# ── docs/SPEC.md ────────────────────────────────────────────────────────────

REQUIREMENTS = "Requirements"
USER_STORIES = "User Stories"
PERSONAS = "Personas"
AGENTS = "Agents"
DESIGN_CONSIDERATIONS = "Design Considerations"
COMMENTS = "Comments"
OPEN_QUESTIONS = "Open Questions and Gaps (flag for follow-up)"
APPENDIX_A = "Appendix A: Suggested Namespaces"
APPENDIX_B = "Appendix B: Module Map (0.9.0)"
SECTIONS = [
    "Intent",
    "Purpose",
    REQUIREMENTS,
    USER_STORIES,
    PERSONAS,
    AGENTS,
    DESIGN_CONSIDERATIONS,
    COMMENTS,
    OPEN_QUESTIONS,
    APPENDIX_A,
    APPENDIX_B,
]
ANNOTATION_KEYS = {
    REQUIREMENTS: {
        "priority",
        "implementation",
        "constrains",
        "governs",
        "acceptance",
        "verifiedBy",
    },
    USER_STORIES: {"role", "benefit", "acceptance"},
    PERSONAS: {"prefLabel", "altLabel"},
    AGENTS: {"prefLabel", "altLabel"},
    DESIGN_CONSIDERATIONS: set(),
    COMMENTS: set(),
    OPEN_QUESTIONS: {"owner", "recommendation", "status"},
}
FENCED_SECTIONS = {APPENDIX_A, APPENDIX_B}
"""The sections whose fenced block the model carries."""
FRONT_MATTER_KEYS = ["spec_id", "title", "spec_base", "version", "status", "authors"]
PROSE_SECTIONS = {"Intent", "Purpose", PERSONAS, AGENTS}
"""The sections whose lines before the first item are prose the model carries."""
DEPRECATION_NOTICE = "> **Deprecated.** "
SPECL_DIRECTIVES = ["specl: prose", "specl: prose", "specl: parked", "specl: parked"]

_ITEM = re.compile(r"^- ([A-Z]+\d+(?:\.\d+)?) (.*)$")
_ANNOTATION = re.compile(r"^  - ([A-Za-z]+): (.*)$")
_NOTE = re.compile(r"^    - (.*)$")
_DIRECTIVE = re.compile(r"<!--specl: [a-z]+-->")


@dataclass
class Item:
    """One identified bullet of ``docs/SPEC.md``."""

    identifier: str
    text: str
    section: str
    heading: str | None = None
    subheading: str | None = None
    annotations: list[tuple[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def values(self, key: str) -> list[str]:
        return [value for found, value in self.annotations if found == key]

    def value(self, key: str) -> str:
        (value,) = self.values(key)
        return value

    def split(self, key: str) -> list[str]:
        """Return the comma-separated names of every ``key`` annotation, as specl splits them."""
        return [name.strip() for value in self.values(key) for name in value.split(",")]


def _collapse(text: str) -> str:
    return " ".join(text.split())


@dataclass
class Spec:
    """The content of ``docs/SPEC.md``."""

    front_matter: dict[str, str]
    front_matter_note: str
    created: str
    created_note: str
    sections: dict[str, list[str]]
    items: list[Item]
    unread: list[str]
    """The lines that are no heading, item, annotation, note, or expected prose, with their
    line numbers. The model carries none of them."""

    def of(self, section: str) -> list[Item]:
        return [item for item in self.items if item.section == section]

    def prose(self, section: str) -> str:
        """Return the paragraphs of ``section`` that stand before its first item."""
        lines = []
        for line in self.sections[section]:
            if _ITEM.match(line):
                break
            if not line.startswith("<!--"):
                lines.append(line)
        return _collapse(" ".join(lines))

    def fenced(self, section: str) -> list[str]:
        """Return the lines of the one fenced block of ``section``."""
        lines = self.sections[section]
        start = next(number for number, line in enumerate(lines) if line.startswith("```"))
        end = lines.index("```", start + 1)
        return lines[start + 1 : end]


def _outside_html_comments(numbered: list[str]) -> list[str]:
    """Return the non-blank lines that no ``<!-- -->`` block holds."""
    outside = []
    commented = False
    for entry in numbered:
        line = entry.split(": ", 1)[1] if ": " in entry else ""
        if line.startswith("<!--"):
            commented = True
        if not commented and line.strip():
            outside.append(entry)
        if line.rstrip().endswith("-->"):
            commented = False
    return outside


def _read_spec(root: pathlib.Path) -> Spec:
    lines = (root / "docs" / "SPEC.md").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "---"
    end = lines.index("---", 1)
    front_matter: dict[str, str] = {}
    note = []
    for line in lines[1:end]:
        if line.startswith("# "):
            note.append(line[2:])
        else:
            key, value = line.split(": ", 1)
            front_matter[key] = value
    body = lines[end + 1 :]
    html = re.findall(r"<!--(.*?)-->", "\n".join(body), re.DOTALL)
    created = re.fullmatch(r"specl\ncreated: (\S+)\n", html[0])
    assert created, "docs/SPEC.md no longer opens with the <!--specl created: --> block"
    assert html[2:] == SPECL_DIRECTIVES, (
        "docs/SPEC.md holds an HTML comment the model does not carry"
    )
    sections: dict[str, list[str]] = {}
    items: list[Item] = []
    section = heading = subheading = None
    current: Item | None = None
    unread: list[str] = []
    preamble: list[str] = []
    fenced = False
    empty: dict[str, str] = {}
    for number, line in enumerate(body, end + 2):
        if line.startswith("```"):
            fenced = not fenced
        if fenced or line.startswith("```"):
            if section in FENCED_SECTIONS:
                sections[section].append(line)
            else:
                unread.append(f"{number}: {line}")
            continue
        if line.startswith("# "):
            unread.extend(empty.values())
            empty.clear()
            section, heading, subheading, current = line[2:], None, None, None
            sections[section] = []
            continue
        if section is None:
            preamble.append(f"{number}: {line}")
            continue
        sections[section].append(line)
        if line.startswith(("## ", "### ")):
            if line.startswith("## "):
                heading, subheading, current = line[3:], None, None
            else:
                subheading, current = line[4:], None
            if section == REQUIREMENTS:
                empty[line] = f"{number}: {line} (a heading with no item)"
            else:
                unread.append(f"{number}: {line}")
        elif found := _ITEM.match(line):
            current = Item(found[1], found[2], section, heading, subheading)
            items.append(current)
            empty.pop(f"## {heading}", None)
            empty.pop(f"### {subheading}", None)
        elif current and (found := _ANNOTATION.match(line)):
            current.annotations.append((found[1], found[2]))
        elif current and (found := _NOTE.match(line)):
            current.notes.append(found[1])
        elif line.strip() and not _DIRECTIVE.fullmatch(line):
            if (
                line.startswith("<!--")
                or current
                or line.startswith("- ")
                or section not in PROSE_SECTIONS
            ):
                unread.append(f"{number}: {line}")
    opening = _outside_html_comments(preamble)
    assert opening and opening[0].split(": ", 1)[1].startswith(DEPRECATION_NOTICE), (
        "docs/SPEC.md no longer opens with its deprecation notice (D-0.10.0-1)"
    )
    unread.extend(opening[1:])
    return Spec(
        front_matter,
        _collapse(" ".join(note)),
        created[1],
        _collapse(html[1]),
        sections,
        items,
        unread,
    )


# ── model/ ──────────────────────────────────────────────────────────────────


def _model_lines(root: pathlib.Path, name: str) -> list[str]:
    return (root / "model" / name).read_text(encoding="utf-8").splitlines()


def _strings(values: list[str]) -> str:
    quoted = [f'"{value}"' for value in values]
    return quoted[0] if len(quoted) == 1 else "(" + ", ".join(quoted) + ")"


def _name(value: str) -> str:
    return value if re.fullmatch(r"[A-Za-z_]\w*", value) else f"'{value}'"


def _comments(name: str, values: list[str]) -> list[str]:
    return [f"comment {name}{number} /* {value} */" for number, value in enumerate(values, 1)]


# ── verifiedBy, issues, and decisions ───────────────────────────────────────

_NODE = re.compile(r"[\w./]+::[\w:]+")
_BARE_TEST = re.compile(r"test_\w+")
PROVISIONAL_ISSUE = "137"
"""The issue ``docs/ROADMAP.md`` ties the Provisional clauses of 0.9.0 to."""


def _tests(value: str) -> list[str]:
    """Return the pytest nodes a ``verifiedBy`` value names.

    A token with ``::`` is a node. A bare function name that follows one, as
    R9.18 writes four tests of one file, is a node of that file.
    """
    nodes: list[str] = []
    path = None
    for token in (token.strip().rstrip(".,") for token in re.split(r",|\band\b", value)):
        if "::" in token:
            path = token.split("::")[0]
            nodes.append(token)
        elif path and _BARE_TEST.fullmatch(token):
            nodes.append(f"{path}::{token}")
    return nodes


def _is_only_tests(value: str) -> bool:
    """Return whether a ``verifiedBy`` value holds nothing but the nodes ``_tests`` returns."""
    rest = _BARE_TEST.sub("", _NODE.sub("", value))
    return bool(_tests(value)) and not re.sub(r",|\band\b|\s", "", rest)


_DECISION_HEADING = re.compile(r"### D-[0-9]+\.[0-9]+\.[0-9]+-[0-9]+ (—|--) \S")


def _decisions(root: pathlib.Path) -> dict[str, list[str]]:
    """Return, by requirement identifier, the decision entries whose text names it."""
    text = (root / "docs" / "DECISIONS.md").read_text(encoding="utf-8").replace("\r", "")
    malformed = [
        line
        for line in text.splitlines()
        if line.startswith("### ") and not _DECISION_HEADING.match(line)
    ]
    assert not malformed, f"docs/DECISIONS.md has entry headings of another form: {malformed}"
    parts = re.split(r"(?m)^### (D-[0-9.]+-[0-9]+) ", text)
    found: dict[str, list[str]] = {}
    for decision, rest in zip(parts[1::2], parts[2::2], strict=True):
        entry = re.split(r"(?m)^## ", rest)[0]
        for requirement in sorted(set(re.findall(r"\bR[0-9]+\.[0-9]+\b", entry))):
            found.setdefault(requirement, []).append(decision)
    return found


def _decision_order(root: pathlib.Path) -> list[str]:
    text = (root / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    return re.findall(r"(?m)^### (D-[0-9.]+-[0-9]+) ", text)


# ── the lines the model must hold ───────────────────────────────────────────

MODEL_FILES = {
    "architecture.sysml",
    "requirements.sysml",
    "satisfaction.sysml",
    "specification.sysml",
}
"""The SysML files of ``model/``. The architecture is written by hand; these tests
rebuild every line of the other three, except the ``SpecificationConcepts``
package, from ``docs/SPEC.md``."""

METHODS_WITHOUT_A_TEST = {
    "R2.5": "inspect",
    "R3.3": "test",
    "R8.1": "test",
    "R8.2": "inspect",
    "R8.3": "inspect",
    "R8.4": "demo",
    "R8.5": "test",
    "R9.19": "inspect",
    "R9.39": "test",
    "R9.40": "demo",
    "R9.42": "demo",
    "R9.43": "demo",
}
"""The verification method of each requirement whose ``verifiedBy:`` names no pytest
node and is not ``(pending ...)``, read from the prose of that annotation."""

SATISFIED = "verified"
"""The ``implementation:`` value under which a component the requirement constrains is
claimed to ``satisfy`` it. Under any other value the requirement is allocated to it."""


def _indented(depth: int, lines: list[str]) -> list[str]:
    return ["\t" * depth + line if line else "" for line in lines]


def _trace_links(item: Item, naming: dict[str, list[str]], order: list[str]) -> list[str]:
    """Return the ``@TraceLinks`` lines of a requirement.

    A requirement is validated by each pytest node its ``verifiedBy:``
    annotations name. It is tracked by each ``holonic#N`` its item names, and
    by ``PROVISIONAL_ISSUE`` when it has a ``Provisional (C6)`` note. It is
    decided by each entry of ``docs/DECISIONS.md`` that the item names or
    whose text names the requirement, in the order of that file.
    """
    written = " ".join([item.text, *item.notes, *(value for _, value in item.annotations)])
    issues = sorted(set(re.findall(r"holonic#(\d+)", written)), key=int)
    if any(note.startswith("Provisional (C6)") for note in item.notes):
        issues.append(PROVISIONAL_ISSUE)
    tests = [node for value in item.values("verifiedBy") for node in _tests(value)]
    decisions = set(naming.get(item.identifier, [])) | set(re.findall(r"D-[0-9.]+-\d+", written))
    features = (
        ("trackedBy", "issue", issues),
        ("validatedBy", "test", tests),
        ("decidedBy", "decision", sorted(decisions, key=order.index)),
    )
    links = [
        f"\t{feature} = {_strings([f'{kind}:{key}' for key in keys])};"
        for feature, kind, keys in features
        if keys
    ]
    return ["@TraceLinks {", *links, "}"] if links else []


def _method(item: Item) -> list[str]:
    values = item.values("verifiedBy")
    if any(_tests(value) for value in values):
        method = "test"
    elif all("(pending" in value for value in values):
        return []
    else:
        method = METHODS_WITHOUT_A_TEST[item.identifier]
    return [f"@VerificationMethod {{ kind = VerificationMethodKind::{method}; }}"]


def _requirement(item: Item, naming: dict[str, list[str]], order: list[str]) -> list[str]:
    """Return the lines of the requirement usage of ``item``."""
    prose = [value for value in item.values("verifiedBy") if not _is_only_tests(value)]
    record = [
        f"\tpriority = PriorityKind::{_name(item.value('priority'))};",
        f"\timplementation = ImplementationKind::{_name(item.value('implementation'))};",
        f"\tconstrains = {_strings(item.split('constrains'))};",
    ]
    if item.values("governs"):
        record.append(f"\tgoverns = {_strings(item.split('governs'))};")
    body = [
        f"doc /* {item.text} */",
        *_comments("note", item.notes),
        *_comments("acceptance", item.values("acceptance")),
        *_comments("verifiedBy", prose),
        "@SpecItem {",
        *record,
        "}",
        *_method(item),
        *_trace_links(item, naming, order),
    ]
    return [f"requirement <'{item.identifier}'> {{", *_indented(1, body), "}"]


def _separated(blocks: list[list[str]]) -> list[str]:
    """Return ``blocks`` joined with one empty line between each two."""
    lines: list[str] = []
    for block in blocks:
        lines += ([""] if lines else []) + block
    return lines


def _requirements_file(spec: Spec, root: pathlib.Path) -> list[str]:
    """Return every line of ``model/requirements.sysml``.

    Each ``##`` heading under ``# Requirements`` is a package with the
    heading's identifier as its short name, and each ``###`` heading a package
    in it.
    """
    naming = _decisions(root)
    order = _decision_order(root)
    headings: dict[str, list[tuple[str | None, list[Item]]]] = {}
    for item in spec.of(REQUIREMENTS):
        assert item.heading is not None, f"{item.identifier} stands under no ## heading"
        runs = headings.setdefault(item.heading, [])
        if not runs or runs[-1][0] != item.subheading:
            runs.append((item.subheading, []))
        runs[-1][1].append(item)
    packages = []
    for heading, runs in headings.items():
        short, name = heading.split(" ", 1)
        blocks = []
        for subheading, items in runs:
            usages = _separated([_requirement(item, naming, order) for item in items])
            if subheading is None:
                blocks.append(usages)
            else:
                blocks.append([f"package '{subheading}' {{", *_indented(1, usages), "}"])
        packages.append(
            [f"package <'{short}'> '{name}' {{", *_indented(1, _separated(blocks)), "}"]
        )
    return [
        "package HolonicRequirements {",
        "\tprivate import ModelingMetadata::*;",
        "\tprivate import VerificationCases::*;",
        "\tprivate import WeftProfile::*;",
        "\tprivate import SpecificationConcepts::*;",
        "",
        *_indented(1, _separated(packages)),
        "}",
    ]


def _other_item(item: Item) -> list[str]:
    """Return the lines of the element of an item that is no requirement."""
    doc = f"doc /* {item.text} */"
    identifier = item.identifier
    if item.section == USER_STORIES:
        opening = f"use case <'{identifier}'> {{"
        body = [
            doc,
            f"actor role : Personas::'{item.value('role')}';",
            f"comment benefit /* {item.value('benefit')} */",
            *_comments("acceptance", item.values("acceptance")),
        ]
    elif item.section in (PERSONAS, AGENTS):
        labels = f"prefLabel = {_strings([item.value('prefLabel')])};"
        if item.values("altLabel"):
            labels += f" altLabel = {_strings(item.values('altLabel'))};"
        kind = "Persona" if item.section == PERSONAS else "Agent"
        opening = f"part def <'{identifier}'> :> {kind} {{"
        body = [doc, f"@Labels {{ {labels} }}"]
    elif item.section == OPEN_QUESTIONS:
        opening = f"item <'{identifier}'> : OpenQuestion {{"
        body = [
            doc,
            f"ref part :>> owner : Agents::'{item.value('owner')}';",
            f"comment recommendation /* {item.value('recommendation')} */",
            f"@QuestionRecord {{ status = QuestionStatusKind::{_name(item.value('status'))}; }}",
        ]
    else:
        kind = (
            "DesignConsideration"
            if item.section == DESIGN_CONSIDERATIONS
            else "SpecificationComment"
        )
        opening = f"item <'{identifier}'> : {kind} {{"
        body = [doc]
    return [opening, *_indented(1, body), "}"]


def _specification_package(spec: Spec) -> list[str]:
    """Return every line of the ``HolonicSpecification`` package of ``specification.sysml``."""
    front = spec.front_matter
    authors = [author.strip() for author in front["authors"].strip("[]").split(",")]
    prefixes = []
    for line in spec.fenced(APPENDIX_A):
        prefix = re.fullmatch(r"@prefix (\w+): +<([^>]+)> \.", line)
        assert prefix, f"Appendix A holds a line that declares no prefix: {line}"
        prefixes.append(f'attribute {prefix[1]} : String = "{prefix[2]}";')
    packages = []
    for section in (
        USER_STORIES,
        PERSONAS,
        AGENTS,
        DESIGN_CONSIDERATIONS,
        COMMENTS,
        OPEN_QUESTIONS,
    ):
        blocks = [_other_item(item) for item in spec.of(section)]
        if section in PROSE_SECTIONS:
            blocks[0] = [f"doc /* {spec.prose(section)} */", "", *blocks[0]]
        packages.append([f"package {_name(section)} {{", *_indented(1, _separated(blocks)), "}"])
    appendix_a, appendix_b = (name.split(": ", 1) for name in (APPENDIX_A, APPENDIX_B))
    packages.append(
        [f"package <'{appendix_a[0]}'> '{appendix_a[1]}' {{", *_indented(1, prefixes), "}"]
    )
    module_map = [
        "comment moduleMap /*",
        *(f" * {line}" for line in spec.fenced(APPENDIX_B)),
        " */",
    ]
    packages.append(
        [f"package <'{appendix_b[0]}'> '{appendix_b[1]}' {{", *_indented(1, module_map), "}"]
    )
    record = [
        "@SpecificationRecord {",
        f'\tspecId = "{front["spec_id"]}";',
        f'\ttitle = "{front["title"]}";',
        f'\tspecBase = "{front["spec_base"]}";',
        f'\tversion = "{front["version"]}";',
        f'\tstatus = "{front["status"]}";',
        f"\tauthors = {_strings(authors)};",
        f'\tcreated = "{spec.created}";',
        "}",
        f"comment specBaseNote /* {spec.front_matter_note} */",
        f"comment createdNote /* {spec.created_note} */",
        "",
        f"doc Intent /* {spec.prose('Intent')} */",
        f"doc Purpose /* {spec.prose('Purpose')} */",
        "",
    ]
    return [
        f"package <'{front['spec_id']}'> HolonicSpecification {{",
        "\tprivate import ScalarValues::*;",
        "\tprivate import SpecificationConcepts::*;",
        "",
        *_indented(1, record + _separated(packages)),
        "}",
    ]


def _constrained_elements(root: pathlib.Path) -> tuple[dict[str, list[str]], dict[str, str]]:
    """Return ``model/constrains.toml``: the elements of each name, and the names with none."""
    mapping = tomllib.loads((root / "model" / "constrains.toml").read_text(encoding="utf-8"))
    elements: dict[str, list[str]] = {}
    for element, table in mapping["element"].items():
        for name in table["names"]:
            elements.setdefault(name, []).append(element)
    return elements, mapping["no-element"]


def _satisfaction_file(spec: Spec, root: pathlib.Path) -> list[str]:
    """Return every line of ``model/satisfaction.sysml``.

    Each requirement has one line per element its ``constrains:`` names map
    to: a ``satisfy`` claim when its ``implementation:`` is ``SATISFIED``, and
    an allocation otherwise.
    """
    elements, _ = _constrained_elements(root)
    links = []
    for item in spec.of(REQUIREMENTS):
        constrained: list[str] = []
        for name in item.split("constrains"):
            constrained += [found for found in elements.get(name, []) if found not in constrained]
        for element in constrained:
            if item.value("implementation") == SATISFIED:
                links.append(f"\tsatisfy '{item.identifier}' by {element};")
            else:
                links.append(f"\tallocate '{item.identifier}' to {element};")
    return [
        "package HolonicSatisfaction {",
        "\tprivate import HolonicArchitecture::*;",
        "\tprivate import HolonicRequirements::**;",
        "",
        *links,
        "}",
    ]


def _first_difference(found: list[str], expected: list[str]) -> str:
    """Describe the first line at which ``found`` and ``expected`` differ."""
    for number, (ours, theirs) in enumerate(zip(found, expected, strict=False), 1):
        if ours != theirs:
            return f"line {number} is\n  {ours}\nand docs/SPEC.md gives\n  {theirs}"
    return f"the model has {len(found)} lines and docs/SPEC.md gives {len(expected)}"


# ── the tests of the specification ──────────────────────────────────────────


@needs_model
def test_spec_holds_nothing_the_model_does_not_carry() -> None:
    """Every section, front-matter key, annotation key, and line of ``docs/SPEC.md`` is read.

    A line that is no heading, item, annotation, nested note, or expected
    prose reaches neither the model nor, without a parser warning,
    ``docs/SPEC.ttl``: a bullet whose identifier has another form, a note at
    another indent, a continuation line, or a second paragraph under an item.
    """
    assert ROOT is not None
    spec = _read_spec(ROOT)
    assert list(spec.sections) == SECTIONS
    assert list(spec.front_matter) == FRONT_MATTER_KEYS
    assert not spec.unread, "docs/SPEC.md holds lines the model does not carry:\n" + "\n".join(
        spec.unread
    )
    assert {item.section for item in spec.items} == set(ANNOTATION_KEYS)
    unknown = [
        f"{item.identifier} {key}"
        for item in spec.items
        for key, _ in item.annotations
        if key not in ANNOTATION_KEYS[item.section]
    ]
    assert not unknown
    noted = [item.identifier for item in spec.items if item.notes and item.section != REQUIREMENTS]
    assert not noted, f"only a requirement's nested notes are carried: {noted}"
    for section in (APPENDIX_A, APPENDIX_B):
        assert sum(line.startswith("```") for line in spec.sections[section]) == 2


_TOKEN = re.compile(
    r"""
    (?P<kept> "(?:[^"\\\n]|\\.)*"    # a string
            | '(?:[^'\\\n]|\\.)*' )  # a quoted name
    | //[^\n]*                        # a comment to the end of the line
    | /\*.*?\*/                       # a comment between its delimiters
    """,
    re.DOTALL | re.VERBOSE,
)


def _without_comments(lines: list[str]) -> list[str]:
    """Return the lines with every ``/* */`` and ``//`` comment removed.

    Strings and quoted names are kept whole, so a comment delimiter inside
    one starts no comment. A ``/*`` that nothing closes is kept as text.
    """
    return _TOKEN.sub(lambda found: found["kept"] or "", "\n".join(lines)).splitlines()


@needs_model
def test_model_has_the_files_these_tests_read() -> None:
    """``model/`` holds the four SysML files, and the two written by hand state no item."""
    assert ROOT is not None
    found = {
        path.relative_to(ROOT / "model").as_posix() for path in (ROOT / "model").rglob("*.sysml")
    }
    assert found == MODEL_FILES
    concepts = _model_lines(ROOT, "specification.sysml")
    concepts = concepts[: concepts.index("package <'holonic-001'> HolonicSpecification {")]
    stated = re.compile(
        r"\b(requirement|concern|use case|satisfy|allocate|verify|item(?! def))\b"
        r"|<'[A-Z]+\d+(\.\d+)?'>"
    )
    by_hand = [*concepts, *_model_lines(ROOT, "architecture.sysml")]
    assert [line for line in _without_comments(by_hand) if stated.search(line)] == []


@needs_model
def test_requirements_file_is_what_the_spec_gives() -> None:
    """``model/requirements.sysml`` holds the lines ``docs/SPEC.md`` gives, and no other.

    The lines carry each requirement's identifier, section, text, nested
    notes, annotations, verification method, and trace links.
    """
    assert ROOT is not None
    spec = _read_spec(ROOT)
    assert spec.of(REQUIREMENTS), "no requirement found in docs/SPEC.md"
    found = _model_lines(ROOT, "requirements.sysml")
    expected = _requirements_file(spec, ROOT)
    assert found == expected, _first_difference(found, expected)


@needs_model
def test_specification_package_is_what_the_spec_gives() -> None:
    """``HolonicSpecification`` holds the lines ``docs/SPEC.md`` gives, and no other.

    The lines carry the front matter, Intent, Purpose, the user stories,
    personas, agents, design considerations, comments, and open questions with
    their annotations, the prefixes of Appendix A, and the module map of
    Appendix B.
    """
    assert ROOT is not None
    spec = _read_spec(ROOT)
    found = _model_lines(ROOT, "specification.sysml")
    found = found[found.index("package <'holonic-001'> HolonicSpecification {") :]
    expected = _specification_package(spec)
    assert found == expected, _first_difference(found, expected)


_DEFINITION = re.compile(
    r"\t(?:part|port) def (?:<'[^']+'> )?(\w+)(?:\s*(?::>|\bspecializes\b)\s*([^{;]*))?"
)
_USAGE = re.compile(r"(\t+)(?:part|port) (?:<'[^']+'> )?(\w+) : ~?(\w+)")


def _features(architecture: list[str]) -> dict[str, dict[str, str]]:
    """Return, by definition name, the type of each part and port usage the definition has.

    A definition has the usages it declares and those of every definition it
    specializes, the first named first. The usages the package owns are under
    the empty name. A definition owns the usages two tabs deep on the lines
    after its header, up to the next line one tab deep.

    A definition is read when it is written ``part def`` or ``port def`` one
    tab deep with an unquoted name. The usages of any other block one tab deep
    belong to no definition here.

    The supertypes of a definition are the names between ``:>`` or
    ``specializes`` and the ``{`` or ``;`` that ends the definition's header,
    on its line or on the lines after it, comments apart. A supertype that
    ``architecture.sysml`` does not define, an empty name in the list, and a
    definition that specializes itself, directly or through others, each fail
    the test.
    """
    features: dict[str, dict[str, str]] = {"": {}}
    general: dict[str, list[str]] = {}
    owner = ""
    header = ""
    for physical in _without_comments(architecture):
        line = f"{header} {physical.strip()}" if header else physical
        header = ""
        if _DEFINITION.match(line) and not re.search(r"[{;]", line):
            header = line
            continue
        if found := _DEFINITION.match(line):
            owner = found[1]
            features.setdefault(owner, {})
            if found[2] is not None:
                general[owner] = [name.split("::")[-1].strip() for name in found[2].split(",")]
            continue
        if re.match(r"\t\S", line):
            owner = ""
        if found := _USAGE.match(line):
            if len(found[1]) == (2 if owner else 1):
                features[owner][found[2]] = found[3]
    declared = {name: dict(usages) for name, usages in features.items()}
    unknown = {
        special: names
        for special, names in general.items()
        if any(not name or name not in declared for name in names)
    }
    assert not unknown, f"architecture.sysml defines no such supertypes: {unknown}"

    def having(definition: str, path: tuple[str, ...]) -> dict[str, str]:
        assert definition not in path, (
            f"architecture.sysml: {' :> '.join((*path, definition))} specializes itself"
        )
        usages = dict(declared.get(definition, {}))
        for ancestor in general.get(definition, []):
            usages = {**having(ancestor, (*path, definition)), **usages}
        return usages

    for special in general:
        features[special] = having(special, ())
    return features


@needs_model
def test_satisfaction_file_follows_the_constrains_annotations() -> None:
    """``model/satisfaction.sysml`` holds one line per requirement and element it constrains.

    ``model/constrains.toml`` gives the satisfying elements of each name a
    ``constrains:`` annotation uses, or the reason the name has none.
    """
    assert ROOT is not None
    spec = _read_spec(ROOT)
    elements, without = _constrained_elements(ROOT)
    assert not set(elements) & set(without)
    assert all(reason.strip() for reason in without.values())
    used = {name for item in spec.of(REQUIREMENTS) for name in item.split("constrains")}
    assert used == set(elements) | set(without), (
        "model/constrains.toml and the constrains: annotations of docs/SPEC.md name different "
        f"components: {sorted(used ^ (set(elements) | set(without)))}"
    )
    found = _model_lines(ROOT, "satisfaction.sysml")
    expected = _satisfaction_file(spec, ROOT)
    assert found == expected, _first_difference(found, expected)
    features = _features(_model_lines(ROOT, "architecture.sysml"))
    for path in {element for found_elements in elements.values() for element in found_elements}:
        owner = ""
        for usage in path.split("."):
            assert usage in features.get(owner, {}), (
                f"model/constrains.toml names {path}, and architecture.sysml declares no such path"
            )
            owner = features[owner][usage]


@needs_model
def test_spec_text_survives_a_sysml_comment_and_a_sysml_string() -> None:
    """No text holds ``/*`` or ``*/``, and no value written as a string holds ``"`` or a backslash.

    A SysML comment ends at the first ``*/``, and it has no escape for one.
    The SysML tool the model is read with also drops a ``/*`` from a comment's
    body.
    """
    assert ROOT is not None
    spec = _read_spec(ROOT)
    as_strings = {"constrains", "governs", "prefLabel", "altLabel"}
    unsafe = []
    for item in spec.items:
        texts = [item.text, *item.notes, *(value for _, value in item.annotations)]
        if any("/*" in text or "*/" in text for text in texts):
            unsafe.append(item.identifier)
        if any(
            '"' in value or "\\" in value for key, value in item.annotations if key in as_strings
        ):
            unsafe.append(item.identifier)
    prose = [spec.front_matter_note, spec.created_note, *spec.fenced(APPENDIX_B)]
    prose += [spec.prose(section) for section in sorted(PROSE_SECTIONS)]
    assert not any("/*" in text or "*/" in text for text in prose)
    assert not any('"' in value or "\\" in value for value in spec.front_matter.values())
    assert not unsafe, f"the model cannot restate these items of docs/SPEC.md: {unsafe}"


# ── the architecture ────────────────────────────────────────────────────────

MODULES = {
    "__init__.py": "holonic",
    "_console.py": "holonic._console.ConsoleReads",
    "_membrane.py": "holonic._membrane.MembraneValidator",
    "_metadata.py": "holonic._metadata.MetadataRefresher",
    "_pipelines.py": "holonic._pipelines.PipelineManager",
    "_portals.py": "holonic._portals.PortalRegistry",
    "_provenance.py": "holonic._provenance.ProvenanceLog",
    "_traversal.py": "holonic._traversal.TraversalEngine",
    "client.py": "holonic.client.HolonicDataset",
    "console_model.py": "holonic.console_model",
    "exceptions.py": "holonic.exceptions",
    "model.py": "holonic.model",
    "plugins.py": "holonic.plugins",
    "projections.py": "holonic.projections",
    "scope.py": "holonic.scope.ScopeResolver",
    "sparql.py": "holonic.sparql",
    "backends/__init__.py": "holonic",
    "backends/_bindings.py": "holonic.backends._bindings",
    "backends/_fuseki_client.py": "holonic.backends._fuseki_client.FusekiClient",
    "backends/fuseki_backend.py": "holonic.backends.fuseki_backend.FusekiBackend",
    "backends/protocol.py": "holonic",
    "backends/rdflib_backend.py": "holonic.backends.rdflib_backend.RdflibBackend",
    "backends/store.py": "holonic.backends.store.AbstractHolonicStore",
    "cli/migrate_registry.py": "holonic.cli.migrate_registry",
    "ontology/cga.ttl": "holonic/ontology/cga.ttl",
    "ontology/cga-shapes.ttl": "holonic/ontology/cga-shapes.ttl",
    "viz/__init__.py": "holonic.viz",
    "viz/_layout.py": "holonic.viz",
    "viz/formatters.py": "holonic.viz",
    "viz/graph_builder.py": "holonic.viz",
    "viz/provenance.py": "holonic.viz",
    "viz/styles.py": "holonic.viz",
    "viz/widgets.py": "holonic.viz",
    "test/": "holonic.test",
}
"""The declared short name of the part usage that models each file of ``src/holonic/``."""

UNMODELED = {
    "cli/__init__.py": "Holds a docstring and no code.",
    "ontology/__init__.py": "Holds a docstring and no code; the two Turtle files are modeled.",
}
"""The Python files of ``src/holonic/`` with no element in the model, and why."""


@needs_model
def test_every_module_of_the_package_has_an_element_in_the_model() -> None:
    """Each Python file under ``src/holonic/`` outside ``test/`` is modeled or excluded."""
    assert ROOT is not None
    package = ROOT / "src" / "holonic"
    files = {
        path.relative_to(package).as_posix()
        for path in package.rglob("*.py")
        if "test" not in path.relative_to(package).parts
    }
    assert files == (set(MODULES) | set(UNMODELED)) - {
        name for name in MODULES if not name.endswith(".py")
    }
    for name in UNMODELED:
        body = ast.parse((package / name).read_text(encoding="utf-8")).body
        assert len(body) == 1 and isinstance(body[0], ast.Expr), (
            f"src/holonic/{name} holds more than a docstring and has no element in the model"
        )
    architecture = "\n".join(_model_lines(ROOT, "architecture.sysml"))
    usages = set(re.findall(r"(?m)^\t+(?:part|port) <'([^']+)'> \w+ : ", architecture))
    assert set(MODULES.values()) <= usages
    for name in MODULES:
        assert (package / name).exists(), name


@needs_model
def test_every_entry_of_the_module_map_has_an_element_in_the_model() -> None:
    """Each file and directory Appendix B lists maps to an element through ``MODULES``."""
    assert ROOT is not None
    spec = _read_spec(ROOT)
    directory = ""
    entries = []
    for line in spec.fenced(APPENDIX_B)[1:]:
        name = re.sub(r"^[│├└─ ]+", "", line).split()[0]
        nested = line.startswith("│")
        if name.endswith("/") and not nested:
            directory = name
            if name == "test/":
                entries.append(name)
        else:
            entries.append((directory if nested else "") + name)
    assert len(entries) > 10, "Appendix B changed shape"
    assert [entry for entry in entries if entry not in MODULES] == []


@needs_model
def test_item_identifiers_are_declared_once_across_the_model() -> None:
    """No short name of a SPEC item is declared twice, in any file of the model.

    The SysML tool the model is read with reports no duplicate short name.
    """
    assert ROOT is not None
    spec = _read_spec(ROOT)
    declared: Counter[str] = Counter()
    for path in sorted((ROOT / "model").rglob("*.sysml")):
        declared.update(re.findall(r"<'([^']+)'>", path.read_text(encoding="utf-8")))
    identifiers = [item.identifier for item in spec.items]
    assert len(set(identifiers)) == len(identifiers)
    assert {
        identifier: declared[identifier] for identifier in identifiers if declared[identifier] != 1
    } == {}
