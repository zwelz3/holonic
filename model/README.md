# SysML v2 model of holonic

This directory holds a SysML v2 model of holonic in textual notation, written for [zwelz3/holonic#160](https://github.com/zwelz3/holonic/issues/160). [Weft](https://github.com/zwelz3/weft) reads it and derives a traceability matrix and a gap analysis from it.

The model is the record of holonic's requirements and architecture (D-0.10.0-1 in [docs/DECISIONS.md](../docs/DECISIONS.md)). [docs/SPEC.md](../docs/SPEC.md) is deprecated. It stays in the repository, and the model holds its content apart from what the table below lists as not carried. A requirement is added or changed in `requirements.sysml`, and `docs/SPEC.md` is edited to agree while it remains. `src/holonic/test/test_model_agreement.py` fails while the two differ.

## Files

| File | Content |
|---|---|
| `requirements.sysml` | `HolonicRequirements`: one requirement usage per item under `# Requirements` in `docs/SPEC.md`, in one package per section, with its annotations, its verification method, and its trace links |
| `specification.sysml` | `SpecificationConcepts`: the concepts of `docs/SPEC.md` that SysML v2 and the Weft profile do not define. `HolonicSpecification`: the front matter, Intent, Purpose, user stories, personas, agents, design considerations, comments, open questions, and appendices |
| `architecture.sysml` | `HolonicArchitecture`: the components, the interfaces between them, the systems outside the repository, and the flow of user story US1 |
| `satisfaction.sysml` | `HolonicSatisfaction`: one `satisfy` claim or allocation per requirement and component its `constrains:` annotation names |
| `constrains.toml` | The satisfying elements of each name a `constrains:` annotation uses |
| `weft.toml` | The base the model's IRIs are minted under, the repository, the key kinds of the trace links, and the recorded ref `main` |

`architecture.sysml`, the `SpecificationConcepts` package, `constrains.toml`, and `weft.toml` are written by hand. Every other line of the model agrees with `docs/SPEC.md` and `docs/DECISIONS.md` under the rules below, and the test checks each one.

## What the model carries of `docs/SPEC.md`

The last column states what reads the construct in Weft. "Report" is the traceability matrix and gap analysis of `weft report`, and "validation" is the profile's shapes. Weft's normative graph carries every construct.

| Content of `docs/SPEC.md` | Count | Construct in the model | Read by |
|---|---|---|---|
| Front matter: `spec_id`, `title`, `spec_base`, `version`, `status`, `authors` | 6 keys | `@SpecificationRecord` on `HolonicSpecification`; `spec_id` is also the package's short name | Normative graph only |
| Comment lines of the front matter | 1 paragraph | `comment specBaseNote` | Normative graph only |
| `created` in the `<!--specl -->` block, and the note that follows it | 1 value, 2 paragraphs | `created` of `@SpecificationRecord`; `comment createdNote`, the two paragraphs joined | Normative graph only |
| The deprecation notice above the Intent heading | 1 paragraph | Not carried. It states the document's relation to the model | |
| The `<!--specl: prose-->` and `<!--specl: parked-->` directives | 4 | Not carried. They instruct specl's parser and state nothing about holonic | |
| Intent, Purpose | 2 paragraphs | `doc Intent`, `doc Purpose` on `HolonicSpecification` | Normative graph only |
| Headings under `# Requirements` | 9 `##`, 10 `###` | A package per heading; a `##` heading's identifier (`R1`) is the package's short name | Normative graph only |
| Requirement identifier and text | 94 | `requirement <'R1.1'>` with the text as `doc` | Report (row, Text), validation |
| Nested notes (`Provisional (C6)`) | 8 | `comment note1` in the requirement | Normative graph only |
| `priority:` | 94 | `priority` of `@SpecItem`, a `PriorityKind` | Normative graph only |
| `implementation:` | 94 | `implementation` of `@SpecItem`, an `ImplementationKind`; it also selects `satisfy` or `allocate` | Normative graph; the report through the claim |
| `constrains:` | 94 annotations, 242 names | `constrains` of `@SpecItem`, the names as written; one `satisfy` claim or allocation per element the names map to | Report (Satisfied by, Components) for `satisfy` |
| `governs:` | 3 | `governs` of `@SpecItem`, as written | Normative graph only |
| `acceptance:` on a requirement | 102 | `comment acceptance1`, `acceptance2`, ... in the requirement | Normative graph only |
| `verifiedBy:` naming pytest nodes | 202 values, 206 nodes | `validatedBy` of `@TraceLinks`, one key `test:<node id>` per node | Report (Tests) |
| `verifiedBy:` holding other text | 19 | `comment verifiedBy1`, ... in the requirement; `@VerificationMethod` states the method the text describes | Report (Method) for the method |
| User stories: identifier, text, `role:`, `benefit:`, `acceptance:` | 7 | `use case <'US1'>` with the text as `doc`, `actor role` typed by the persona, `comment benefit`, `comment acceptance1` | Normative graph only |
| Personas: identifier, text, `prefLabel:`, `altLabel:`, and the paragraph above them | 7 | `part def <'P1'> :> Persona` with the text as `doc` and `@Labels`; the paragraph is the `doc` of the package | Normative graph only |
| Agents: identifier, text, `prefLabel:`, and the paragraph above them | 1 | `part def <'AG1'> :> Agent`, as a persona | Normative graph only |
| Design considerations | 7 | `item <'DN1'> : DesignConsideration` with the text as `doc` | Normative graph only |
| Comments | 6 | `item <'C1'> : SpecificationComment` with the text as `doc` | Normative graph only |
| Open questions: identifier, text, `owner:`, `recommendation:`, `status:` | 11 | `item <'OQ1'> : OpenQuestion` with the text as `doc`, `owner` redefined to the agent, `comment recommendation`, `@QuestionRecord` | Normative graph only |
| Appendix A, the prefixes | 8 | One `String` attribute per prefix in the package `<'Appendix A'>` | Normative graph only |
| Appendix B, the module map | 1 block | `comment moduleMap`, line for line; each entry also has an element in `architecture.sysml` | Normative graph only |
| The order of an item's annotations | | Not carried. The order states nothing | |
| The info string `turtle` of Appendix A's fenced block | 1 | Not carried. It names the notation of the block, and the attributes state the prefixes | |
| Markdown emphasis and code spans in text | | Carried as written, as characters of the text | |

Item text, a nested note, and an annotation's value are restated character for character on one line. A prose paragraph is restated with each run of whitespace as one space.

## How the requirements agree with `docs/SPEC.md`

A requirement usage has the SPEC item's identifier as its declared short name and no other name. The other content follows these rules.

| Content | Rule |
|---|---|
| `@VerificationMethod` | `test` when `verifiedBy:` names a pytest node. Otherwise the method the `verifiedBy:` text describes: `inspect` for R2.5, R8.2, R8.3, and R9.19; `demo` for R8.4, R9.40, R9.42, and R9.43; `test` for R3.3, R8.1, R8.5, and R9.39, which name the whole suite, a manual timing, or a test with no node. R9.11 to R9.17 state `(pending ...)` and have no method |
| `validatedBy` | One key `test:<pytest node id>` per node a `verifiedBy:` annotation names. R9.18 writes four function names after one path, and each is a node of that file |
| `trackedBy` | One key `issue:<number>` per `holonic#<number>` in the item, and `issue:137` on each item with a `Provisional (C6)` note, because [docs/ROADMAP.md](../docs/ROADMAP.md) ties those clauses to that issue |
| `decidedBy` | One key `decision:<identifier>` per entry of [docs/DECISIONS.md](../docs/DECISIONS.md) that the item names or whose text names the item's identifier. The identifier is the one in the entry's heading, such as `D-0.9.0-17` |

## How the satisfy claims follow `constrains:`

A `constrains:` annotation names components in several forms. `constrains.toml` maps each name to one part usage, or for the store protocol to the port usage that is the protocol. A requirement whose `implementation:` is `verified` has one `satisfy` claim per element. A requirement whose `implementation:` is `in-progress` is allocated to the element (`allocate 'R4.5' to distribution.dataset`), because a `satisfy` claim asserts that the element satisfies the requirement. Weft's report counts no allocation, so it lists those requirements as having no satisfying element.

| Name in `constrains:` | Element |
|---|---|
| `HolonicDataset`, `HolonicDataset.<method>`, `HolonicDataset discovery methods`, `holonic/client.py`, `holonic/client.py (<name>)`, `holonic.client.<name>` | `distribution.dataset` |
| `holonic._membrane.<name>` | `distribution.dataset.membrane` |
| `holonic/_traversal.py (_deliver)` | `distribution.dataset.traversal` |
| `MetadataRefresher` | `distribution.dataset.metadataRefresher` |
| `holonic.scope` | `distribution.dataset.scope` |
| `HolonicStore` | `distribution.abstractStore.store`, the port |
| `AbstractHolonicStore` | `distribution.abstractStore` |
| `holonic.backends.store` | `distribution.abstractStore.store` and `distribution.abstractStore` |
| `RdflibBackend` | `distribution.rdflibBackend` |
| `FusekiBackend` | `distribution.fusekiBackend` |
| `_fuseki_client` | `distribution.fusekiBackend.client` |
| `cga.ttl`, `cga.ttl section <n>`, `holonic/ontology/cga.ttl (<term>)` | `distribution.cgaOntology` |
| `cga-shapes.ttl`, `holonic/ontology/cga-shapes.ttl (<shape>)` | `distribution.cgaShapes` |
| `sparql.py`, `sparql.py templates`, `sparql.py (<name>)`, `holonic/sparql.py`, `holonic/sparql.py (<name>)` | `distribution.sparqlTemplates` |
| `MembraneResult`, `UntargetedNode`, `ShapeTargetError`, `holonic/model.py (<name>)` | `distribution.resultModel` |
| `console_model.py`, `HolonDetail`, `NeighborhoodGraph.to_graphology`, `ProjectionPipelineStep`, `holonic/console_model.py (<name>)` | `distribution.consoleModel` |
| `projections.py`, `project_to_lpg`, `ProjectionPipeline` | `distribution.projections` |
| `holonic.plugins`, `holonic.plugins.host_metadata` | `distribution.plugins` |
| `holonic.cli.migrate_registry` | `distribution.migrateRegistry` |
| `src/holonic/test/`, `test_console_methods.py` | `distribution.testSuite` |
| `pyproject.toml`, `pyproject.toml pytest config`, `pyproject.toml optional-dependencies`, `package-data declaration`, `release workflow`, `holonic/__init__.py`, `holonic/backends/__init__.py`, `holonic/backends/protocol.py` | `distribution` |
| `jupyterlite/`, `scripts/sync_notebooks_to_jlite.py`, `.readthedocs.yaml`, `pixi.toml (tasks-jlite)`, `docs/source/_extra/jupyterlite/` | `jupyterLite` |

Four names have no element. `holonic.generators (new module)` (R9.11) and `holonic.cli.migrate_projections (new CLI)` (R9.15) name modules that do not exist. `registry schema` (R9.13) and `STYLE_GUIDE.md` (R8.3) name no code unit. R9.11 and R9.15 name nothing else, so they have neither a claim nor an allocation.

## How the architecture follows the code

Each part definition with `@Component` is a class, a module, or a file of this repository, and its declared short name is the dotted Python path or the repository path. Every component is software or data, so each has `bearer = information`. `HolonicDataset` owns the eight collaborators its constructor creates. `HolonicDistribution` owns the code units the distribution ships, and the part usage `distribution` is the distribution published as `holonic`.

The interfaces are the store protocol (`HolonicStore`), the HTTP endpoints of a Fuseki server (`SparqlHttpEndpoint`), a Turtle file loaded from package data (`PackagedGraph`), and the public methods of `HolonicDataset` (`ClientApi`).

A Fuseki server and the consumers of the library are outside the repository. The Weft profile has no stereotype for a system outside the one under design, so `FusekiServer` and `Consumer` are part definitions with no stereotype, and `fusekiServer`, `holonicConsole`, and `weft` are their usages. Each is connected to the distribution by an interface usage. Weft's report lists none of them, because it lists stereotyped parts and satisfying elements.

`ValidateRegisteredHolon` is the flow of user story US1: `add_holon`, `add_interior`, `add_boundary`, and `validate_membrane`, with the steps each of them takes in the code.

Every Python file under `src/holonic/` outside `test/`, and every entry of Appendix B, has a part usage in the model. Two files have none: `cli/__init__.py` and `ontology/__init__.py` hold a docstring and no code. `backends/protocol.py` and the `__init__.py` files of `holonic` and `holonic.backends` are import paths and belong to `distribution`. The seven files of `viz/` are the one component `holonic.viz`.

## What the test checks

`src/holonic/test/test_model_agreement.py` reads `docs/SPEC.md`, `docs/DECISIONS.md`, and this directory as text with the standard library. It rebuilds every line of `requirements.sysml`, of the `HolonicSpecification` package, and of `satisfaction.sysml` from the two documents and `constrains.toml`, and fails at the first line that differs. It also fails in these cases.

- `docs/SPEC.md` holds a section, a front-matter key, an annotation key, or a line that the model has no place for, such as a bullet whose identifier has another form, a note at another indent, a second paragraph under an item, a fenced block outside the appendices, a `##` or `###` heading outside `# Requirements`, a heading of `# Requirements` with no item under it, or text on the line of a specl directive.
- A text holds `/*` or `*/`, which a SysML comment cannot hold.
- A `constrains:` name is missing from `constrains.toml`, or `constrains.toml` names a path of part and port usages that `architecture.sysml` does not declare. A path may pass through a usage a definition inherits from the definitions named after `:>` or `specializes` in its header, and a supertype that `architecture.sysml` does not define, or a definition that specializes itself, fails the test. The check reads a definition written `part def` or `port def` with an unquoted name. A valid path therefore fails when it passes through a definition written with `abstract` or a quoted name, through a supertype from another file or the standard library, through a supertype whose quoted name holds a comma, or through a definition whose short name holds `{` or `;` and whose supertype list continues on the next line. The check reads text by its tab indentation and does not read braces: a definition stands one tab deep, and its usages stand two tabs deep on the lines after its header, one to a line, written `part` or `port`, an optional short name, an unquoted name, and a type, as every line of `architecture.sysml` is written. A file whose indentation disagrees with its braces is read by its indentation, so a path can pass that SysML does not declare. A valid path fails when a definition or a usage on it is written in another form, such as a prefix before `part def`, an indentation of spaces, a body on the header's line, a usage with no type, a quoted name, or a multiplicity before the colon, or when the path continues through a usage typed by a qualified name or through the body of a nested usage.
- A Python file under `src/holonic/` or an entry of Appendix B has no part usage and is not excluded with a reason in the test, or an excluded file holds more than a docstring.
- An entry heading of `docs/DECISIONS.md` has another form than `### D-<release>-<number>`, a dash (`—` or `--`), and a title.
- `model/` or a directory under it holds a SysML file the test does not read, or a line of a file written by hand, outside its comments, holds one of the keywords `requirement`, `concern`, `use case`, `satisfy`, `allocate`, `verify`, or `item` (other than `item def`), or a short name of the form of an item's identifier. A keyword inside a string or a quoted name counts.
- An item's identifier is declared as a short name more than once.

A change to a requirement is therefore made by hand in the model and in `docs/SPEC.md`, and an entry of `docs/DECISIONS.md` that names a requirement is repeated in the model as a `decidedBy` key. The test's failure message gives the line of the model and the line `docs/SPEC.md` gives for it. The test also fails when `docs/SPEC.md` loses its deprecation notice. The script that first generated the files is not in the repository, because the test holds the same rules and checks every line they give.

The test does not read `architecture.sysml` beyond its declarations. Whether the architecture matches the code is checked by review.

## IRIs

`weft.toml` sets the project base to `https://zwelz3.github.io/holonic/model/`. It lies under the documentation site of this repository, beside the namespace of the specification, `https://zwelz3.github.io/holonic/spec.ttl#`. The ontology's namespace, `urn:holonic:ontology:`, ends in neither `/` nor `#`, and Weft accepts no such base. A requirement's IRI in the model, `https://zwelz3.github.io/holonic/model/requirement/R1%2E1`, is not its IRI in `docs/SPEC.ttl`, `https://zwelz3.github.io/holonic/spec.ttl#R1.1`. Nothing is published at the model's base.

Issue and commit keys resolve to this repository on GitHub. Test and decision keys resolve under the project base, at `test/` and `decision/`.

## Why holonic does not depend on Weft

Nothing in holonic's package, its test suite, or its CI imports or installs Weft. Three facts of the two repositories at the time of this change give the reason.

- Weft's `pyproject.toml` requires `holonic==0.9`. A dependency of holonic on Weft, at run time or in a test, would make each package a requirement of the other.
- Weft has no versioned release. Its repository has no version tag, and its package states version 0.0.3 and the development status Pre-Alpha.
- Weft reads SysML through sysml-toolkit's Python bindings, which no index serves. The bindings' import name, `sysmlv2`, belongs to an unrelated project on PyPI, so Weft does not declare them as a dependency and builds them from source with git, a Rust toolchain, and maturin (Weft's decision 0002 and its `CONTRIBUTING.md`). A holonic CI job that ran Weft would build that toolchain's output first.

Rule 9 of [AGENTS.md](../AGENTS.md) also holds for the model's check in the unit suite: the test reads files of the checkout and fetches nothing.

The checks of the model therefore divide as follows.

| Check | Where it runs | Command |
|---|---|---|
| The model and `docs/SPEC.md` agree, and every module and module-map entry has an element | holonic's CI, in the `test` jobs, which run the unit suite from the checkout, and in the `pip-install` job, whose virtual environment lies inside the checkout. The test skips in the `dependency-range` jobs, which run the installed package from outside the checkout | `pytest -o addopts="" src/holonic/test/test_model_agreement.py` |
| sysml-toolkit's checks of the textual notation (parsing, name resolution, well-formedness) | With Weft only, by hand | `check`, under "Checking and reporting with Weft" below |
| The Weft profile's shapes | With Weft only, by hand | `validate`, in the same section |
| The traceability matrix and gap analysis | With Weft only, by hand | `weft report`, in the same section |

A change to the model that the unit suite accepts can therefore still fail to parse. A pull request that changes a file in this directory states the result of `check` and `validate` in its description.

Weft could run in holonic's CI as a tool, in an environment of its own as specl runs in the `spec` environment, without holonic depending on it. That needs a Weft release and a wheel of the bindings that a CI job can install without building them. Such an environment installs the released holonic that Weft pins, beside the checkout, and Weft reads the model's files and not the checkout's package.

## Checking and reporting with Weft

Weft is not on PyPI. These commands run from the top level of this repository with Weft installed from its repository, its `mcp` extra, and the SysML v2 standard library directory in `WEFT_SYSML_LIBRARY`.

`weft report` writes the traceability matrix, the component sections, and the gap analysis of a recorded ref. `weft.toml` records `main`, so the command reads the model at the commit `main` points to.

```sh
weft report main --configuration model/weft.toml --sources "model/*.sysml" --profile
```

Weft's `check` and `validate` are tools of its MCP service and have no command of their own. `check` runs sysml-toolkit's checks on the working tree's sources, and `validate` runs the Weft profile's shapes over the model derived from them.

```sh
weft mcp --root . --configuration model/weft.toml --sources "model/*.sysml" --profile
```

The same two tools are functions of `weft.service`:

```python
import os
from pathlib import Path

from weft.service import Project, check, validate

project = Project(
    Path("."),
    Path("model/weft.toml"),
    ("model/*.sysml",),
    Path(os.environ["WEFT_SYSML_LIBRARY"]),
    True,
)
assert check(project)["passed"]
assert validate(project)["passed"]
```

`validate` passes when no result is at Violation. It reports a Warning for each requirement that no verification case verifies, because the model has no verification case, and for each requirement with no verification method.

`weft report` derives every recorded ref, so the local repository needs a branch `main` whose commit holds the model. A report of another branch needs that branch recorded. Adding a `[branch."<name>"]` table to `model/weft.toml` in the working tree, without committing it, is enough for `weft report <name>`.
