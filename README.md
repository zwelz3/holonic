![holonic](https://raw.githubusercontent.com/zwelz3/holonic/main/static/holonic_banner.png)

[![PyPI](https://img.shields.io/pypi/v/holonic.svg)](https://pypi.org/project/holonic/)
[![Try on JupyterLite](https://raw.githubusercontent.com/zwelz3/holonic/main/static/jlite-badge.svg)](https://zwelz3.github.io/holonic/jupyterlite/index.html)
[![spec maturity](https://zwelz3.github.io/holonic/badges/spec.svg)](https://github.com/zwelz3/holonic/blob/main/docs/SPEC.md)


> **[Try holonic in your browser](https://zwelz3.github.io/holonic/jupyterlite/index.html)** -- 13 example notebooks running on JupyterLite. No install required.

A lightweight Python client for building holonic knowledge graphs (based on Cagle's four-graph holonic RDF model) backed by rdflib, Apache Jena Fuseki, or any SPARQL-compliant quad store.

## The Four-Graph Model

Every `Holon` has four (or more!) named graphs, each answering a distinct question:

| Layer          | Question                | RDF Mechanism                       |
| -------------- | ----------------------- | ----------------------------------- |
| **Interior**   | What is true inside?    | Named graph, A-Box triples          |
| **Boundary**   | What is allowed?        | SHACL shapes, portal definitions    |
| **Projection** | What do outsiders see?  | External bindings, translated vocab |
| **Context**    | Where does this belong? | Membership, temporal annotations    |

The holon's IRI threads through all four layers as both the identity anchor and a subject in cross-layer triples.

## Design Principle

> The dataset IS the holarchy. Python methods are convenience, not architecture.

A holon is not a Python object containing four `rdflib.Graph` attributes. A holon is an **IRI** whose associated named graphs exist in an RDF dataset. Portals are RDF triples in boundary graphs, discoverable via SPARQL. Traversal runs CONSTRUCT queries against the dataset with `GRAPH` scoping. All state lives in the quad store.

## Install

```bash
pip install holonic
```

Optional extras: `holonic[entailment]` (owlrl, for `materialize_rdfs`), `holonic[fuseki]` (aiohttp, for `FusekiBackend`), `holonic[viz]` (networkx and yFiles widgets), `holonic[notebooks]`, and, for development, `holonic[dev]`, `holonic[docs]`, `holonic[lint]`, `holonic[test]`.

> `conda-forge` support is in progress. Until the feedstock lands, install via `pip` inside a conda or mamba environment.

## Dev Install

Requires [`pixi`](https://pixi.sh).

```bash
pixi run -e dev first    # editable install + lint + tests + docs
pixi run -e dev test     # tests only
pixi run serve           # jupyterlab with the example notebooks
```

See [`CONTRIBUTING.md`](https://github.com/zwelz3/holonic/blob/main/CONTRIBUTING.md) for the full development setup, including the separate `spec` pixi environment used by the SPEC validation pipeline.

## Quick Start

```python
from holonic import HolonicDataset

ds = HolonicDataset()  # rdflib in-memory backend

# Create a holon with multiple interior graphs
ds.add_holon("urn:holon:acme", "Acme Corp")
ds.add_interior("urn:holon:acme", '''
    @prefix schema: <https://schema.org/> .
    <urn:person:alice> a schema:Person ;
        schema:name "Alice Chen" ;
        schema:jobTitle "Engineering Lead" .
''', graph_iri="urn:holon:acme/interior/people")

ds.add_interior("urn:holon:acme", '''
    @prefix schema: <https://schema.org/> .
    <urn:person:alice> schema:workLocation "San Francisco" .
''', graph_iri="urn:holon:acme/interior/locations")

# Query across all interiors
rows = ds.query('''
    PREFIX schema: <https://schema.org/>
    SELECT ?person ?name ?location WHERE {
        GRAPH ?g1 { ?person schema:name ?name }
        GRAPH ?g2 { ?person schema:workLocation ?location }
    }
''')
```

## Backends

| Backend         | Import                                                      | Infrastructure   |
| --------------- | ----------------------------------------------------------- | ---------------- |
| `RdflibBackend` | `from holonic import RdflibBackend`                         | None (in-memory) |
| `FusekiBackend` | `from holonic.backends.fuseki_backend import FusekiBackend` | Fuseki server; `pip install holonic[fuseki]` |
| Custom          | Implement `HolonicStore` protocol                           | Any quad store   |

```python
# Fuseki backend
from holonic.backends.fuseki_backend import FusekiBackend

ds = HolonicDataset(
    backend=FusekiBackend("http://localhost:3030", dataset="holarchy")
)
```

> Upgrading? 0.9.0 carries breaking changes -- a portal's statements are read
> only from the graphs that declare it, boundary shapes with SPARQL-based
> targets apply, `fail_on_breach=True` rejects injected types no shape targets,
> a `cga:isTraversable` value other than `true` blocks a portal (0.8.x read
> none, `false` included), `remove_holon` keeps layer graphs other holons
> bind, `add_portal` refuses the registry graph, writers refuse an IRI holding
> `|`, `^`, or a backtick, a traversal activity also records its portal with
> `prov:used`, and rdflib 7.4 is the lowest supported version. A persistent store keeps
> the ontology an earlier version loaded until the graph
> `urn:holonic:ontology:cga` is deleted, and the shapes until
> `urn:holonic:ontology:cga-shapes` is deleted.
> Deleting the ontology graph also deletes any statement added to it, such as
> a sealing `rdfs:subClassOf` axiom, so export those statements first.
> From 0.9.0 holonic is licensed under Apache-2.0; earlier releases remain MIT.
> 0.8.0 changed portal CONSTRUCT scoping, argument validation on
> `collect_audit_trail(since=)` and type terms, and the backend `**bindings`
> contract. Older jumps have their own entries (the `GraphBackend`
> alias and `registry_graph` kwarg were removed in 0.5.0). See
> [`docs/MIGRATION.md`](https://github.com/zwelz3/holonic/blob/main/docs/MIGRATION.md) for the full checklist.

## Key Concepts

### Holons Have Multiple Interior Graphs

A holon's interior is a *set* of named graphs, not a single graph:

```python
ds.add_interior(holon, ttl_a, graph_iri="urn:holon:x/interior/contacts")
ds.add_interior(holon, ttl_b, graph_iri="urn:holon:x/interior/payroll")
```

### Portals Are RDF, Discovered via SPARQL

```python
# Register (writes triples into boundary graph)
ds.add_portal("urn:portal:a-to-b", source, target, construct_query)

# Discover (SPARQL query, not Python iteration)
portals = ds.find_portals_from("urn:holon:source")
path = ds.find_path("urn:holon:a", "urn:holon:c")  # multi-hop BFS
```

### Traversal Runs CONSTRUCT Against the Dataset

```python
# Low-level: execute a portal's CONSTRUCT
projected = ds.traverse_portal("urn:portal:a-to-b",
                                inject_into="urn:holon:b/interior")

# High-level: find portal → traverse → validate → record provenance
projected, membrane = ds.traverse(
    "urn:holon:source", "urn:holon:target",
    validate=True,
    agent_iri="urn:agent:pipeline",
)
```

### Membrane Validation Operates on Graph Unions

```python
result = ds.validate_membrane("urn:holon:target")
# Validates union of all cga:hasInterior graphs
# against union of all cga:hasBoundary graphs
```

### Projections: RDF → Visualization

Two modes: **CONSTRUCT** (stays in RDF, storable in the holarchy) and **Pythonic** (exits RDF into dicts/LPG for visualization).

```python
from holonic import project_to_lpg, ProjectionPipeline, CONSTRUCT_STRIP_TYPES

# Full LPG projection — types, literals, blank nodes, lists all collapsed
lpg = project_to_lpg(graph,
    collapse_types=True,       # rdf:type → node.types list
    collapse_literals=True,    # literals → node.attributes dict
    resolve_blanks=True,       # blank nodes → nested dicts
    resolve_lists=True,        # rdf:first/rest → Python lists
)
lpg.to_dict()  # JSON-serializable

# Composable pipeline (CONSTRUCT + Python transforms)
lpg = (
    ProjectionPipeline("viz-prep")
    .add_construct("strip_types", CONSTRUCT_STRIP_TYPES)
    .add_transform("localize", localize_predicates)
    .apply_to_lpg(source_graph)
)

# Project a holon (merge interiors → LPG, store result)
lpg = ds.project_holon("urn:holon:air", store_as="urn:holon:air/projection/viz")

# Project the holarchy topology (holons as nodes, portals as edges)
topo = ds.project_holarchy()
```

## CGA Ontology

The package includes a lightweight OWL vocabulary (`holonic/ontology/cga.ttl`) and SHACL shapes (`cga-shapes.ttl`) defining the structural concepts: `cga:Holon`, `cga:Portal` with subclasses `cga:TransformPortal` / `cga:IconPortal` / `cga:SealedPortal`, `cga:hasInterior`, `cga:hasBoundary`, `cga:constructQuery`, and others. Per-subtype portal semantics (TransformPortal requires a `constructQuery`; IconPortal and SealedPortal must not carry one) are enforced by SHACL shapes. See [`docs/source/ontology.md`](https://github.com/zwelz3/holonic/blob/main/docs/source/ontology.md) for the full concept map.

## Example Notebooks

| Example                                  | Description                                                                             |
| ---------------------------------------- | --------------------------------------------------------------------------------------- |
| `notebooks/01_holon_basics.ipynb`        | Holon creation, multi-interior, membrane validation                                     |
| `notebooks/02_portal_traversal.ipynb`    | Portal discovery, multi-hop paths, provenance                                           |
| `notebooks/03_projections.ipynb`         | Type/literal/blank-node collapse, pipelines, holarchy projection                        |
| `notebooks/04_cco_to_schemaorg.ipynb`    | Cross-standard data translation (CCO → Schema.org)                                      |
| `notebooks/05_governed_boundaries.ipynb` | Governed boundary contracts: alignment holons, stewardship, classification enforcement  |
| `notebooks/06_holon_subtypes.ipynb`      | AgentHolon, AggregateHolon subtypes, SHACL shapes, ClassificationLevel enum             |
| `notebooks/07_graph_metadata.ipynb`      | Graph-level metadata, eager/off modes, refresh policies                                 |
| `notebooks/08_scope_resolution.ipynb`    | BFS scope resolution, predicates, ordering modes                                        |
| `notebooks/09_console_views.ipynb`       | Console dataclasses, neighborhood graphs, graphology export                             |
| `notebooks/10_projection_plugins.ipynb`  | Projection plugin system, pipeline registration, provenance                             |
| `notebooks/11_dispatch_patterns.ipynb`   | Synchronous, event-queue, and asyncio dispatch patterns                                 |
| `notebooks/12_holarchy_viz.ipynb`        | Holarchy topology (data-structure view; its last cell requires `networkx`, in `holonic[viz]`) |
| `notebooks/13_visualization.ipynb`       | Interactive yFiles widgets for holons, holarchies, provenance (requires `holonic[viz]`) |

Notebooks 01-11 run with the base install. Notebook 12's last cell requires `networkx`, and notebook 13 requires the optional `viz` extra (`pip install holonic[viz]`) for the yFiles-based widgets.

**Try in browser:** The [hosted documentation](https://zwelz3.github.io/holonic/) includes a JupyterLite build that runs notebooks 01-13 in your browser without any local installation. The yFiles widgets in notebook 13 work there too -- their frontend is a JupyterLab extension bundled into the site at build time, and the notebook installs the matching Python package on first run.

Notebook 11 is the one place the browser behaves differently: Pyodide builds CPython without threads, so its event-queue and asyncio dispatch patterns detect `sys.platform == "emscripten"` and fall back to a cooperative drain and an inline coroutine respectively. Both record the same provenance as the threaded path.

Notebooks are committed with outputs stripped; execute them locally with `pixi run serve` or run the lint check (`pixi run check-notebooks`) to confirm your working copy stays clean before committing.

## Documentation

```bash
pip install holonic[docs]
sphinx-build -b html docs/source docs/_build/html
```

Or

```bash
pixi run build_html_docs
```

and open the `index.html`

## Tests

```bash
pip install holonic[dev]
pytest
```

or 

```bash
pixi run test
```

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    HolonicDataset                       │
│         (facade — thin wrappers, stable API)            │
├─────────────────────────────────────────────────────────┤
│                       Delegates                         │
│  TraversalEngine · MembraneValidator · ProvenanceLog    │
│  PortalRegistry · PipelineManager · ConsoleReads        │
│  MetadataRefresher · ScopeResolver                      │
├─────────────────────────────────────────────────────────┤
│                  HolonicStore Protocol                  │
│         graph_exists · get/put/post/delete_graph        │
│         query · construct · ask · update                │
│                                                         │
│                AbstractHolonicStore (ABC)               │
│         recommended base + optional native hooks        │
├──────────────────┬──────────────────┬───────────────────┤
│  RdflibBackend   │  FusekiBackend   │  YourBackend      │
│  (rdflib.Dataset)│  (HTTP/SPARQL)   │  (protocol impl)  │
└──────────────────┴──────────────────┴───────────────────┘
```

`HolonicDataset` is the public surface; each delegate owns one cluster of behavior and is
reached through a private attribute (`ds._traversal`, `ds._membrane`, ...). Public methods are
thin wrappers, so the facade stays API-stable while the clusters evolve independently.

Backends inherit `AbstractHolonicStore` for the recommended path (abstract-method enforcement plus hook points for optional native methods). Duck-typed `HolonicStore` protocol implementations also work — the library dispatches to native methods via `hasattr` where present, falling back to generic Python implementations otherwise.

## References

- Kurt Cagle, "The Living Graph: Holons and the Four-Graph Model," *The Ontologist*, March 2026
- Arthur Koestler, *The Ghost in the Machine*, 1967
- W3C SHACL Specification
- W3C PROV-O Ontology