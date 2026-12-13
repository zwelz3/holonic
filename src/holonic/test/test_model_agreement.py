"""Agreement between ``model/requirements.sysml`` and ``docs/SPEC.md``.

``model/`` restates each requirement of ``docs/SPEC.md`` as a SysML v2
requirement usage, and ``docs/SPEC.md`` stays the normative text. These tests
read both files as text with the standard library, so the package and its
tests need no SysML tool.

The comparison uses one normalization. A requirement's text in ``SPEC.md`` is
the rest of its bullet line after the identifier and one space. Its text in the
model is what stands between ``doc /* `` and `` */`` on the line after
``requirement <'ID'> {``. The two are compared character for character. A
nested bullet of a requirement that is not a ``key: value`` annotation (the
``Provisional (C6)`` notes) is compared in the same way with the
``comment /* ... */`` lines of the requirement usage, in order.

The tests only run from a source checkout; against an installed wheel the
files are absent and the tests skip.
"""

from __future__ import annotations

import pathlib
import re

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

_SPEC_ITEM = re.compile(r"^- (R\d+\.\d+) (.*)$")
_SPEC_ANNOTATION = re.compile(r"^  - [A-Za-z]+: ")
_SPEC_DETAIL = re.compile(r"^    - (.*)$")
_MODEL_REQUIREMENT = re.compile(r"^\t+requirement <'([^']+)'> \{$")
_MODEL_DOC = re.compile(r"^\t+doc /\* (.*) \*/$")
_MODEL_COMMENT = re.compile(r"^\t+comment /\* (.*) \*/$")

Requirements = dict[str, tuple[str, list[str]]]


def _spec_requirements(root: pathlib.Path) -> Requirements:
    """Return the text and the detail bullets of each item under ``# Requirements``."""
    found: Requirements = {}
    in_requirements = False
    current: str | None = None
    for line in (root / "docs" / "SPEC.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            in_requirements = line == "# Requirements"
            current = None
            continue
        if not in_requirements:
            continue
        item = _SPEC_ITEM.match(line)
        if item:
            current = item[1]
            assert current not in found, f"docs/SPEC.md states {current} twice"
            found[current] = (item[2], [])
            continue
        detail = _SPEC_DETAIL.match(line)
        if current and detail and not _SPEC_ANNOTATION.match(line):
            found[current][1].append(detail[1])
    return found


def _model_requirements(root: pathlib.Path) -> Requirements:
    """Return the ``doc`` text and the ``comment`` texts of each requirement usage."""
    found: Requirements = {}
    lines = (root / "model" / "requirements.sysml").read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines):
        requirement = _MODEL_REQUIREMENT.match(line)
        if not requirement:
            continue
        identifier = requirement[1]
        assert identifier not in found, f"model/requirements.sysml states {identifier} twice"
        doc = _MODEL_DOC.match(lines[number + 1])
        assert doc, f"{identifier} has no one-line doc comment on the line after its declaration"
        comments = []
        for following in lines[number + 2 :]:
            comment = _MODEL_COMMENT.match(following)
            if not comment:
                break
            comments.append(comment[1])
        found[identifier] = (doc[1], comments)
    return found


@needs_model
def test_model_states_the_requirements_of_the_spec_in_order() -> None:
    """The model has one requirement usage per SPEC requirement, in SPEC order."""
    assert ROOT is not None
    spec = list(_spec_requirements(ROOT))
    assert spec, "no requirement found in docs/SPEC.md; the parser or the file changed shape"
    assert list(_model_requirements(ROOT)) == spec


@needs_model
def test_model_requirement_text_is_the_spec_text() -> None:
    """Each requirement usage's ``doc`` and ``comment`` texts are the SPEC item's."""
    assert ROOT is not None
    spec = _spec_requirements(ROOT)
    model = _model_requirements(ROOT)
    differing = [identifier for identifier in spec if model.get(identifier) != spec[identifier]]
    assert not differing, (
        "model/requirements.sysml differs from docs/SPEC.md, which is the normative text, "
        f"in the text or the nested notes of: {differing}"
    )


@needs_model
def test_spec_requirement_text_survives_a_sysml_comment() -> None:
    """No requirement text holds ``/*`` or ``*/``.

    A SysML comment ends at the first ``*/``, and it has no escape for one.
    The SysML tool the model is read with also drops a ``/*`` from a comment's
    body.
    """
    assert ROOT is not None
    unsafe = [
        identifier
        for identifier, (text, details) in _spec_requirements(ROOT).items()
        if any("/*" in part or "*/" in part for part in (text, *details))
    ]
    assert not unsafe, (
        "these requirements of docs/SPEC.md hold a comment delimiter, which "
        f"model/requirements.sysml cannot restate in a doc comment: {unsafe}"
    )
