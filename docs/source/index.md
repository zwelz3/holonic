# holonic — Graph-Native Holonic RDF Systems

```{toctree}
:maxdepth: 2
:caption: Contents

api
projections
backends
ontology
dom-comparison
```

```{toctree}
:maxdepth: 1
:caption: Project

spec
decisions
migration
changelog
```

## Overview

`holonic` is a lightweight Python client for building holonic
knowledge graphs backed by rdflib, Apache Jena Fuseki, or any
SPARQL-compliant quad store.

A holon is an IRI whose associated named graphs exist in an RDF
dataset. The dataset IS the holarchy — no separate registry
object. Portals are RDF triples discoverable via SPARQL; membranes
are SHACL shapes; all state lives in the graph.

## ✨ Try it in your browser ✨

[![Try on JupyterLite](./static/jlite-badge.svg)](https://zwelz3.github.io/holonic/jupyterlite/index.html)

No installation required. The example notebooks run entirely in your browser via JupyterLite and Pyodide.

13 notebooks covering holons, portals, projections, governance,
scope resolution, and dispatch patterns, all of which run in the
browser. Notebook 13 installs the yFiles widget package on first
run. See `00_start_here.ipynb` inside the lab for the full guide.

## Quick Start

```python
from holonic import HolonicDataset

ds = HolonicDataset()  # rdflib backend, in-memory

ds.add_holon("urn:holon:source", "Source Data")
ds.add_interior("urn:holon:source", '''
    <urn:item:1> a <urn:type:Widget> ;
        <urn:prop:name> "Alpha" .
''')

print(ds.summary())
```

## Feature Tour

| Feature | Introduced | Entry point |
|---------|-----------|-------------|
| Four-graph holon model | 0.1.x | `add_holon`, `add_interior`, `add_boundary`, `add_projection`, `add_context` |
| Portal traversal + provenance | 0.2.x | `add_portal`, `traverse_portal`, `traverse`, `find_path` |
| Membrane validation (SHACL) | 0.2.x | `validate_membrane` |
| Projection utilities | 0.3.0 | `project_holon`, `apply_pipeline`, `project_holarchy` |
| Console-friendly dataclasses | 0.3.1 | `list_holons_summary`, `get_holon_detail`, `holon_neighborhood` |
| Graph-level metadata | 0.3.3 | `refresh_metadata`, `get_graph_metadata` |
| Ontological graph types | 0.3.4 | `cga:HolonicGraph` + `cga:graphRole`; `holonic-migrate-registry` CLI |
| Scope resolution | 0.3.4 | `resolve(predicate, from_holon, ...)` |
| Projection plugin system | 0.3.5 | `register_pipeline`, `run_projection`, `@projection_transform` |
| Protocol rename + ABC | 0.4.0 | `HolonicStore`, `AbstractHolonicStore` |

## Backends

- **RdflibBackend** — Default. Zero infrastructure, pure Python.
- **FusekiBackend** — Apache Jena Fuseki via SPARQL over HTTP.
- **Custom** — Implement the `HolonicStore` protocol, or inherit
  `AbstractHolonicStore` for optional-method defaults.

See [`backends`](./backends) for the full protocol surface.

## Migrating between releases

`GraphBackend` was renamed to `HolonicStore` in 0.4.0, and the
deprecated alias was removed in 0.5.0. The [migration guide](migration)
covers every release with breaking changes, including 0.9.0.

## Generating Documentation

```bash
pip install holonic[docs]
sphinx-build -b html docs/source docs/_build/html
```

## Running the Example Notebooks

```bash
pixi run serve
```

This launches JupyterLab with the thirteen example notebooks in `notebooks/` available. Notebooks are committed with outputs stripped; executing them locally populates output cells without affecting the committed state. Run `pixi run check-notebooks` before committing to confirm no outputs leaked in.

## Roadmap

The [roadmap](https://github.com/zwelz3/holonic/blob/main/docs/ROADMAP.md) lists what shipped in each release and what comes next. The [specification](spec) states the requirements; it is deprecated in favor of the SysML v2 model in [`model/`](https://github.com/zwelz3/holonic/tree/main/model), which holds the same requirements.
