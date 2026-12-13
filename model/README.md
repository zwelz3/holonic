# SysML v2 model of holonic

This directory holds a SysML v2 model of holonic in textual notation, written for [zwelz3/holonic#160](https://github.com/zwelz3/holonic/issues/160). [Weft](https://github.com/zwelz3/weft) reads it and derives a traceability matrix and a gap analysis from it.

[docs/SPEC.md](../docs/SPEC.md) is the normative text. The model restates the requirements of `docs/SPEC.md` and is not a second source for them. Where the two differ, `docs/SPEC.md` is right and the model is corrected.

Nothing in the `holonic` package, its tests, or its CI depends on Weft. Weft depends on holonic, so the reverse would be a cycle. The model is not part of the distribution.

## Files

| File | Content |
|---|---|
| `requirements.sysml` | `HolonicRequirements`: one requirement usage per item under `# Requirements` in `docs/SPEC.md`, in one package per section, with its verification method and its trace links |
| `architecture.sysml` | `HolonicArchitecture`: the components, the interfaces between them, and the flow of user story US1 |
| `satisfaction.sysml` | `HolonicSatisfaction`: one `satisfy` claim per requirement and component its `constrains:` annotation names |
| `weft.toml` | The base the model's IRIs are minted under, the repository, the key kinds of the trace links, and the recorded ref `main` |

## How the requirements follow `docs/SPEC.md`

A requirement usage has the SPEC item's identifier as its declared short name (`requirement <'R1.1'>`) and no other name. Its `doc` comment holds the item's text, character for character, on one line. A nested bullet of the item that is not a `key: value` annotation, which today is each `Provisional (C6)` note, is a `comment` in the usage. The acceptance criteria, `priority:`, `implementation:`, and `governs:` annotations are not restated.

`src/holonic/test/test_model_agreement.py` reads both files as text and fails when the identifiers, their order, a text, or a note differ. It also fails when a requirement's text holds `/*` or `*/`, which a SysML comment cannot hold. A change to a requirement in `docs/SPEC.md` is repeated by hand in `requirements.sysml`.

The other content of a requirement usage follows these rules.

| Content | Rule |
|---|---|
| `@VerificationMethod` | `test` when `verifiedBy:` names a pytest node. Otherwise the method the `verifiedBy:` prose describes: `inspect` for R2.5, R8.2, R8.3, and R9.19; `demo` for R8.4, R9.40, R9.42, and R9.43; `test` for R3.3, R8.1, R8.5, and R9.39, which name the whole suite, a manual timing, or a test with no node. R9.11 to R9.17 state `(pending ...)` and have no method |
| `validatedBy` | One key `test:<pytest node id>` per node a `verifiedBy:` annotation names |
| `trackedBy` | One key `issue:<number>` per `holonic#<number>` in the item's text, and `issue:137` on each item with a `Provisional (C6)` note, because [docs/ROADMAP.md](../docs/ROADMAP.md) ties those clauses to that issue |
| `decidedBy` | One key `decision:<identifier>` per entry of [docs/DECISIONS.md](../docs/DECISIONS.md) that the item names or whose text names the item's identifier. The identifier is the one in the entry's heading, such as `D-0.9.0-17` |

## How the architecture follows the code

Each part definition is a class, a module, or a file of this repository, and its declared short name is the dotted Python path or the repository path. Every component is software or data, so each `@Component` has `bearer = information`. `HolonicDataset` owns the eight collaborators its constructor creates. `HolonicDistribution` owns the code units the distribution ships, and the part usage `distribution` is the distribution published as `holonic`.

The interfaces are the store protocol (`HolonicStore`), the HTTP endpoints of a Fuseki dataset (`SparqlHttpEndpoint`), a Turtle file loaded from package data (`PackagedGraph`), and the public methods of `HolonicDataset` (`ClientApi`). A Fuseki server and the consumers of the library are outside the package and are not modeled.

`ValidateRegisteredHolon` is the flow of user story US1: `add_holon`, `add_interior`, `add_boundary`, and `validate_membrane`, with the steps each of them takes in the code.

The modules `holonic.exceptions`, `holonic.backends._bindings`, and `holonic.ontology` (a package with no code) have no part definition.

## How the satisfy claims follow `constrains:`

A `constrains:` annotation names components in several forms. Each name maps to one part usage, or for the store protocol to the port usage that is the protocol.

| Name in `constrains:` | Satisfying element |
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

Four names have no component. `holonic.generators (new module)` (R9.11) and `holonic.cli.migrate_projections (new CLI)` (R9.15) name modules that do not exist. `registry schema` (R9.13) and `STYLE_GUIDE.md` (R8.3) name no code unit. R9.11 and R9.15 name nothing else, so they have no satisfy claim.

A `satisfy` claim restates `constrains:` and asserts nothing about `implementation:`. The requirements whose `implementation:` is `in-progress` have claims as the others do.

## IRIs

`weft.toml` sets the project base to `https://zwelz3.github.io/holonic/model/`. It lies under the documentation site of this repository, beside the namespace of the specification, `https://zwelz3.github.io/holonic/spec.ttl#`. The ontology's namespace, `urn:holonic:ontology:`, ends in neither `/` nor `#`, and Weft accepts no such base. A requirement's IRI in the model, `https://zwelz3.github.io/holonic/model/requirement/R1%2E1`, is not its IRI in `docs/SPEC.ttl`, `https://zwelz3.github.io/holonic/spec.ttl#R1.1`. Nothing is published at the model's base.

Issue and commit keys resolve to this repository on GitHub. Test and decision keys resolve under the project base, at `test/` and `decision/`.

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
