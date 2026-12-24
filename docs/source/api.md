# API Reference

## HolonicDataset

The primary entry point. Wraps a `HolonicStore` and exposes holon,
portal, traversal, projection, and discovery operations.

```{eval-rst}
.. autoclass:: holonic.HolonicDataset
   :members:
   :undoc-members:
   :show-inheritance:
```

## Structural Lifecycle (0.4.2)

Complete CRUD surface for holons and portals. The `add_*` methods
from earlier releases are now paired with `remove_*` counterparts,
and `add_portal()` is extensible to all portal subtypes declared in
the CGA ontology plus downstream subclasses.

**Holon lifecycle.** `HolonicDataset.add_holon(iri, label, ...)`
creates a holon; `HolonicDataset.remove_holon(iri)` performs
cascading cleanup of the registry entry, all four layer graphs,
graph-typing triples, metadata records, per-holon rollup, and every
portal where the holon is source or target. Child holons that
reference the removed holon via `cga:memberOf` are orphaned but
preserved. Provenance activities in other holons' graphs are
preserved because provenance is immutable history. A traversal
that carries data and is run with an `agent_iri` records an activity
and the triple `<target> prov:wasDerivedFrom <source>` in the graph
`<target>/context`, and `record_traversal` writes the same triples
there unless the caller names another graph. A traversal run without
an `agent_iri`, the default of `traverse` and `traverse_template`,
records no activity, and `collect_audit_trail` does not report it.
`add_context` gives a holon's context graph the IRI
`<holon>/context` by default. A
context graph of the removed holon that no other holon registers is
deleted with the activities recorded in it. A context graph another
holon shares is kept and loses the triples whose subject is the
removed holon, except those whose predicate is in the PROV-O
namespace (`http://www.w3.org/ns/prov#`). A traversal into the
removed holon recorded there therefore keeps its activity's triples
and its `prov:wasDerivedFrom` triple, and `collect_audit_trail` still
reports it. The holon's `cga:lastProjectionHash` is deleted, so the
first traversal into a holon later added under the same IRI injects.
That holon inherits the kept `prov:wasDerivedFrom` triples, and
`derivation_chain` reports the removed holon's sources as its own.
D-0.4.2-2 records the deletion of the unshared context graph as an
exception. A layer
graph that another holon also registers keeps its contents; the
removed holon's binding to it is deleted, with each `cga:graphRole`
value no remaining holon's binding backs. A binding stated in a layer
graph the same call deletes keeps no graph. Idempotent — returns `False` for a
non-existent IRI.

**Layer registration (0.9.0).** `HolonicDataset.register_layer(holon_iri,
graph_iri, role)` registers a named graph as a layer of a holon without
writing to the graph. `role` is `"interior"`, `"boundary"`,
`"projection"`, or `"context"`. The registry receives the binding,
`cga:HolonicGraph` typing, and `cga:graphRole` that `add_interior()`,
`add_boundary()`, `add_projection()`, or `add_context()` writes for that
role, and the graph keeps exactly the triples it held. A caller writes the
content through the backend, with `put_graph()` to replace it or
`post_graph()` to append to it:

```python
ds.backend.put_graph("urn:holon:x/interior/model", model_graph)
ds.register_layer("urn:holon:x", "urn:holon:x/interior/model", "interior")
```

The graph may be empty or absent from the store; triples written to it
later are the layer's. Registering the same graph in the same role again
adds no binding or typing triple, and an unknown role raises
`ValueError` before any write. So do the registry graph and the ontology
graphs `urn:holonic:ontology:cga` and `urn:holonic:ontology:cga-shapes`,
which `register_layer()` does not bind and `remove_layer()` does not
release (D-0.9.0-16). The layer writers still bind them
([#112](https://github.com/zwelz3/holonic/issues/112)).
`remove_holon()` and `remove_layer()` release the graph as they release
one a layer writer registered (D-0.9.0-15).

**Layers held by reference (0.10.0).** `RdflibBackend.reference_graph(graph_iri,
graph)` holds an rdflib graph in the dataset without copying it.
`register_layer()` then binds it like any other graph:

```python
ds.backend.reference_graph("urn:holon:x/interior/model", model_graph)
ds.register_layer("urn:holon:x", "urn:holon:x/interior/model", "interior")
```

Queries, traversals from the layer, projections, and membrane validation
return what they return for a copy. The layer is read-only: a write to it
raises `ReadOnlyGraphError` and changes nothing in the graph. Removing the
holon or the layer drops the reference and leaves `model_graph` as it is. A
removal, a portal update, or a rollback that would edit the graph raises
`ReadOnlyGraphError` before it changes anything. A triple the caller adds to
or removes from `model_graph` is seen by the next read, and
`refresh_metadata()` recounts it. Several holons may reference one graph,
each under its own IRI. `FusekiBackend`, and an `RdflibBackend` constructed
with a dataset, raise `UnsupportedOperationError` (D-0.10.0-1).

**Layer removal (0.9.0).** `HolonicDataset.remove_layer(holon_iri,
graph_iri)` unbinds one layer graph from a holon that stays. It removes
the holon's `cga:hasInterior`, `cga:hasBoundary`, `cga:hasProjection`,
`cga:hasContext`, and `cga:hasLayer` bindings to the graph. It deletes
the graph when no other registered holon binds it, by the rule
`remove_holon()` applies, and returns `True`. A portal or portal
template declared in a deleted graph keeps its triples in every other
graph. It loses its registry mirror, and a template loses the registry's
`cga:offersTemplate` triples naming it, unless one remaining graph other
than the registry, an interior, a projection, or a context states what
discovery reads for the mirror's kind. A
remaining graph is one the call does not delete; `remove_holon()`
applies the rule once to all the layer graphs it deletes. A template's
mirror, which the registry types `cga:PortalTemplate`, is kept by the
type `cga:PortalTemplate` with its `cga:sourceHolon`, as
`find_portal_templates()` reads it. A portal's mirror is kept by its
`cga:sourceHolon` with its `cga:targetHolon`, as `find_portals_from()`
reads it, while no remaining graph types it `cga:PortalTemplate`. A
graph another holon binds is kept, with its portals, without the triples
about the unbinding holon other than those whose predicate is in the
PROV-O namespace, and the method returns `False`. The deleted triples
include the holon's bindings stated in the graph, so `get_holon()` can
lose a layer other than the one unbound. When the graph is
`<holon>/context`, they also include the holon's `cga:lastProjectionHash`,
so the next traversal into the holon with an `agent_iri` injects its
projection even when it is unchanged, and binds the graph to the holon
again. The holon's PROV-O triples stay, as after
`remove_holon()`, so `collect_audit_trail` still reports a traversal
into the holon that a shared context graph records. It raises
`ValueError` when the holon does not bind the graph, and when the graph
is the registry graph or an ontology graph, and records no provenance.

**Portal lifecycle.** `HolonicDataset.add_portal(iri, source_iri,
target_iri, construct_query=None, *, portal_type="cga:TransformPortal",
extra_ttl=None, ...)` supports all portal subtypes. Pass
`construct_query=None` for referential or blocked subtypes; pass
`portal_type` to select the subclass; pass `extra_ttl` for
predicates carried by downstream subclasses.
`HolonicDataset.remove_portal(portal_iri)` deletes the portal's
triples from every graph containing them while preserving the
boundary graph and sibling portals. `add_portal()` raises `ValueError`
and writes nothing when `graph_iri`, or `<source_iri>/boundary` when
`graph_iri` is omitted, is the registry graph's IRI, because the
registry holds each portal's mirror. It also raises `ValueError` and
writes nothing when `extra_ttl` states `cga:isTraversable` with a value
that is not an `xsd:boolean` with a valid lexical form, such as `"false"`,
`0`, or `"no"^^xsd:boolean`.

**Portal subtype semantics.** See [`ontology.md`](./ontology.md) for
the per-subtype `cga:constructQuery` expectations enforced by SHACL
shapes: `cga:TransformPortal` requires one, `cga:IconPortal` and
`cga:SealedPortal` must not carry one.

## Ergonomics (0.5.0)

**Subtype assertion.** `add_holon(iri, label, holon_type="cga:DataHolon")`
asserts the functional subtype at creation time without raw SPARQL.

**Generators with pagination.** `iter_holons(limit=, offset=)`,
`iter_portals_from(iri, limit=, offset=, capability=)`, and
`iter_portals_to(iri, limit=, offset=)` yield results lazily.
`capability` (0.9.0) restricts outbound discovery to portals that serve
that capability; inbound discovery takes no capability filter.
The `list_holons()` and `find_portals_*()` methods delegate to these
generators and also accept `limit`/`offset`.

**Bulk load.** `bulk_load(holons=[...], portals=[...])` creates
multiple holons and portals in a single batch with one metadata
refresh at the end.

**Export.** `export_graph(iri, format='turtle')` serializes a single
named graph; `export(format='trig')` serializes the entire dataset.
Common formats: `turtle`, `trig`, `nquads`, `json-ld`, `xml`.

**Serialization.** All model and console-model dataclasses provide
`to_dict()` for JSON-ready serialization. Enum values are
automatically converted to their string value.

**Typing.** The library ships a `py.typed` marker file. Downstream
consumers using mypy or pyright get full type-checking support.

## Governance & Safety (0.6.0)

**Fail-closed traversal.** `traverse(fail_on_breach=True)` validates
the projection together with the target's interiors before it writes
the projection, and writes it only when the membrane is not COMPROMISED
(D-0.9.0-18). If COMPROMISED, `MembraneBreachError` is raised; if
validation raises, the exception propagates. Either way nothing is
written to the target interior, blank-node triples included; a target
with no registered interior still gets `<target>/interior` bound in the
registry. The
`on_validation` hooks run before the write. The projection hash is
written only after validation passes, so a refused traversal never
suppresses a later retry.

SHACL `sh:targetClass` reports conformant when the target class has no
instances, so a boundary shape that targets the *expected* type does not
catch a portal that injects the *wrong* one. Since 0.9.0 a fail-closed
traversal also treats injected nodes whose types no boundary shape
targets as violations (R3.7; see "Untargeted types" below), which closes
SPEC OQ11.

**Dry-run simulation.** `dry_run(source, target)` runs the portal's
CONSTRUCT, merges with the target's existing interior in memory, and
validates against boundary shapes. Nothing is written to the dataset.

**Multi-hop traversal.** `traverse_path(source, target)` discovers
the shortest portal path and traverses each portal of that path as
`traverse()` does.
Supports `fail_on_breach` and provenance recording per hop. `capability`
restricts the path as it restricts `find_path()`, and
`unscoped_portals_allowed` applies to every hop.

**Sealed portals.** `SealedPortalError` is raised when traversal is
attempted on a portal typed `cga:SealedPortal` or a subclass of it, or on a
portal declaring a `cga:isTraversable` value other than the `xsd:boolean`
`true`, which is `true` or `"1"^^xsd:boolean`. Any other value blocks, such
as `false`, `"false"`, `"true"`, `1`, an ill-typed `xsd:boolean`, an IRI,
or a blank node, and a portal with no value is not blocked by it. The
queries decide this from the value's datatype and lexical form as the store
holds them, so the rdflib and Fuseki backends agree. Use `update_portal(portal_type=
"cga:SealedPortal")` to seal a portal without removing it. `find_path()`
skips both kinds unless called with `include_blocked=True`, and
`PortalInfo.is_traversable` is `False` for each blocked portal it then
returns. Where a blocked and an open portal join the same two holons,
`traverse()` and `dry_run()` use the open one. Traversing a portal typed
`cga:IconPortal` or a subclass of it yields an empty graph and writes
nothing to the target. A subclass is recognized when the registry or the
ontology graph `urn:holonic:ontology:cga` states its whole
`rdfs:subClassOf` chain within that one graph (R4.8). An axiom in a holon's
boundary or interior is not read.

**Batch validation.** `validate_all()` validates every holon's
membrane and returns `dict[str, MembraneResult]`.

**Portal update.** `update_portal(iri, construct_query=, label=,
portal_type=)` updates portal properties in-place.

**Composition.** `compose([holon_iris], layers=)` unions interior
graphs across multiple holons into one queryable `rdflib.Graph`.

**Provenance helpers.** `last_traversal(holon_iri)` returns the most
recent `TraversalRecord`. `derivation_chain(holon_iri)` walks
`prov:wasDerivedFrom` backward to list upstream holons.

**Rollback.** `rollback_traversal(activity_iri)` undoes a traversal
by re-running the CONSTRUCT of the portal or portal template the
activity used and removing the projected triples from the target
interior. Since 0.9.0 it reads the specification from the activity's
`prov:used`; an activity recorded earlier falls back to the direct
portal between its source and target.

**Staleness tracking.** `freshness(holon_iri)` returns a `timedelta`
since the last traversal. `is_stale(holon_iri, max_age=)` returns a
boolean. `stale_holons(max_age=)` returns all stale holons.

**Source layer scoping.** Portal CONSTRUCTs default to projection
scope when projections exist (prevents PII leaking from raw
interiors). `cga:sourceLayer cga:InteriorRole` scopes to the source's
interior graphs, and `cga:sourceLayer cga:DatasetRole` forces
full-dataset access. Any other `cga:sourceLayer` value is treated as no
declaration.

**Batch context manager.** `with ds.batch():` suppresses per-write
metadata refresh and fires one consolidated refresh on exit. This is the
recommended wrapper for bulk ingestion: in the default `eager` mode each
`add_*` write otherwise triggers a full recompute of that graph's metadata,
so wrapping a load in `batch()` collapses N refreshes into one.

**Input validation.** All `add_*` methods validate IRIs at the API
boundary via `_validate_iri()`. Labels are escaped via `_escape_ttl()`
to prevent Turtle injection.

## Consumer Integration (0.7.1)

**Paginated audit trail.** `collect_audit_trail(limit=, offset=,
since=, kind=)` pushes filtering to the SPARQL engine via
`ORDER BY DESC(?timestamp) LIMIT/OFFSET`. Calling with no
arguments returns the full trail (backward compatible).

**Activity lookup.** `get_activity(activity_iri)` returns a
`TraversalRecord` or `ValidationRecord` for a single provenance
activity. Eliminates the O(all) scan through `collect_audit_trail()`.

**SPARQL classification.** `classify_sparql(query)` returns the
query form (`'select'`, `'ask'`, `'construct'`, `'describe'`,
`'update'`). Strips comments and string literals before matching.

**IRI validation.** `validate_iri(iri)` is the public entry point
to the library's IRI validation. Raises `ValueError` for unsafe
characters.

**Dashboard summary.** `holarchy_summary(max_age=, recent_limit=,
live_health=False)` returns a `HolarchySummary` with holon count, portal
count, root count, health distribution, staleness count, and recent
activities. As of 0.8.0 it runs a handful of aggregate queries rather than
~4+N round-trips: health is read from each holon's most-recent persisted
`ValidationRecord` by default (holons never validated do not contribute to
the distribution). Pass `live_health=True` to re-validate every membrane on
the call instead — accurate but O(N). See `docs/MIGRATION.md`.

**Notification hooks.** `on_traversal(callback)` and
`on_validation(callback)` register callbacks that fire
synchronously after each `traverse()` or `validate_membrane()`.
Eliminates polling for same-process event detection.

**Structured violations.** `ShapeViolation` dataclass with
`shape_iri`, `focus_node`, `path`, `value`, `message`, `severity`.
`MembraneResult.shape_violations` carries a `list[ShapeViolation]`
populated from the pyshacl report graph. A result whose severity is not
`sh:Warning` or `sh:Info` counts as a violation, including a custom or
missing severity, so an unrecognized report cannot pass a breach (0.9.0).
`sh:Info` results are kept in `MembraneResult.infos` and never lower health.

**Untargeted types (0.9.0).** SHACL validates only the nodes its shapes
target. `MembraneResult.untargeted` lists the typed interior nodes no boundary
shape targets, as `UntargetedNode(focus_node, types, severity)`. They are
reported at Info unless the holon's boundary declares
`cga:untargetedTypeSeverity`; `traverse(..., fail_on_breach=True)` treats the
nodes it injected as violations by default. `cga:permitsType` in the boundary
exempts a class and its subclasses.

**SPARQL-based targets and focus-node counts (0.9.0).** Membrane validation
runs pyshacl with SHACL Advanced Features, so a boundary shape whose focus
nodes `sh:target [ a sh:SPARQLTarget ; sh:select "..." ]`, or an instance of
an `sh:SPARQLTargetType`, selects is applied, and the untargeted-node report
counts the nodes such a target selects. SHACL rules (`sh:rule`) in a boundary
do not run; a warning gives their number and names the shapes that declare
them. `MembraneResult.focus_node_counts` maps the IRI of each node shape that
has a target, an implicit class target included, to the number of focus nodes
its targets select, `0` when they select none. A shape with
`sh:deactivated true` has no entry, and a node only it would select is
reported as untargeted:

```python
result = ds.validate_membrane("urn:holon:model")
for shape, count in sorted(result.focus_node_counts.items()):
    print(shape, count)
```

A shape whose targets cannot be evaluated raises `ShapeTargetError`, which
names the shape in `shape_iri`: an `sh:target` value with no type or with no
type that names a SPARQL target type, an `sh:JSTarget`, or a `sh:select` that does
not parse, fails to evaluate, does not project `?this`, or calls a SHACL
function the boundary declares (D-0.9.0-14).

**Portal templates (0.9.0).** A `cga:PortalTemplate` names a source
holon and a CONSTRUCT query and leaves the target unbound.
`add_portal_template(iri, holon_iri, source_iri, construct_query, *,
source_layer=None, capabilities=(), ...)` writes it to the boundary
graph of `holon_iri`, the holon that offers it, and mirrors it into the
registry. `traverse_template(iri, target_iri, ...)` takes the same
keywords as `traverse()`: it runs the query against the source, injects
into the target, validates, writes nothing to the target interior on
breach, and records an
activity that names the template. Nothing is written to the source
holon's graphs, so concurrent traversals into per-run target holons
leave no portals behind. `find_portal_templates(capability=)` and
`get_portal_template(iri)` discover templates, and
`remove_portal_template(iri)` removes one. Templates are not portals:
`find_path()` and the `find_portals_*()` methods never return them,
`traverse_portal()` raises `ValueError` for one, and `remove_portal()`
returns `False` for one. `add_portal_template()` raises `ValueError` for
an IRI already declared as a template or a portal, `add_portal()` raises
`ValueError` for an IRI already declared as a template, and
`add_portal_template()` records
`<holon_iri> cga:offersTemplate <template>` in the registry. Like
`add_portal()`, it raises `ValueError` and writes nothing when
`graph_iri`, or `<holon_iri>/boundary` when `graph_iri` is omitted, is
the registry graph's IRI, or when `extra_ttl` states `cga:isTraversable`
with a value that is not an `xsd:boolean`.
`remove_holon()` removes a template named by an IRI whose source is
the removed holon and every template IRI the registry records the
removed holon as offering, from every graph. A template declared in a layer graph `remove_holon()`
deletes is treated as `remove_layer()` treats it. `traverse_template()`
raises `SealedPortalError` for a template typed `cga:SealedPortal` or a
subclass of it, or marked with a `cga:isTraversable` value other than
`true`, as for a portal, and `ValueError`
for one typed `cga:IconPortal` or a subclass of it. Registry validation
against `cga-shapes.ttl` reports each such type as a Violation of
`cga:PortalTemplateShape` when the validated graph states the
`rdfs:subClassOf` chain.

**Portal capabilities (0.9.0).** `add_portal(..., capabilities=[...])`
and `add_portal_template(..., capabilities=[...])` write each IRI as
`cga:servesCapability`. Both raise `ValueError` and write nothing when a
capability, or a `cga:servesCapability` value stated in `extra_ttl`, is
a literal or a blank node. `PortalInfo.capabilities` lists the
capability IRIs a portal declares in a graph that states its source and
target. `find_path(capability=)` crosses a portal only between the
source and target of a declaration that serves the capability.
`find_portals_from()` and `find_portals_to()` order portals by IRI and
apply `limit` and `offset` to portals rather than to query rows.

**Traversal provenance (0.9.0).** A traversal activity, by portal or
template, records `prov:used` both the source holon and the
specification, and a `prov:qualifiedAssociation` whose `prov:agent` is
the agent and whose `prov:hadPlan` is the specification. Of the two
`prov:used` values, the specification is the one the association names
with `prov:hadPlan`, and the source holon is the one the activity's
`prov:generated` target `prov:wasDerivedFrom` in the same graph. An
activity recorded before 0.9.0 has one `prov:used` value, the source,
and no association. This query applies both rules (holonic#75):

```sparql
PREFIX prov: <http://www.w3.org/ns/prov#>
SELECT ?activity ?source ?plan WHERE {
    GRAPH ?g {
        ?activity prov:used ?source ;
            prov:generated ?target .
        ?target prov:wasDerivedFrom ?source .
        OPTIONAL {
            ?activity prov:used ?plan ;
                prov:qualifiedAssociation/prov:hadPlan ?plan .
        }
    }
}
```

`collect_audit_trail()`, `get_activity()`, and `last_traversal()` report
the source holon as the source. `rollback_traversal()` re-runs the
specification the activity names. It raises `ValueError` and removes
nothing when that portal or template has been removed.

## Store Protocol (0.4.0)

```{eval-rst}
.. autoclass:: holonic.HolonicStore
   :members:

.. autoclass:: holonic.AbstractHolonicStore
   :members:
   :show-inheritance:
```

> The `GraphBackend` alias was removed in 0.5.0. Use `HolonicStore`.
> See `docs/MIGRATION.md`.

## Model Types

```{eval-rst}
.. autoclass:: holonic.HolonInfo
   :members:

.. autoclass:: holonic.PortalInfo
   :members:

.. autoclass:: holonic.PortalTemplateInfo
   :members:

.. autoclass:: holonic.MembraneResult
   :members:

.. autoclass:: holonic.MembraneHealth
   :members:

.. autoclass:: holonic.MembraneBreachError
   :members:

.. autoclass:: holonic.ShapeTargetError
   :members:

.. autoclass:: holonic.SealedPortalError
   :members:

.. autoclass:: holonic.UntargetedNode
   :members:

.. autoclass:: holonic.SurfaceReport
   :members:

.. autoclass:: holonic.AuditTrail
   :members:

.. autoclass:: holonic.TraversalRecord
   :members:

.. autoclass:: holonic.ValidationRecord
   :members:
```

## Console Model (0.3.1+)

Lightweight dataclasses tuned for JSON serialization to web clients.

```{eval-rst}
.. autoclass:: holonic.HolonSummary
   :members:

.. autoclass:: holonic.HolonDetail
   :members:

.. autoclass:: holonic.ClassInstanceCount
   :members:

.. autoclass:: holonic.NeighborhoodNode
   :members:

.. autoclass:: holonic.NeighborhoodEdge
   :members:

.. autoclass:: holonic.NeighborhoodGraph
   :members:

.. autoclass:: holonic.PortalSummary
   :members:

.. autoclass:: holonic.PortalDetail
   :members:
```

## Graph-Level Metadata (0.3.3)

```{eval-rst}
.. autoclass:: holonic.GraphMetadata
   :members:
```

See `HolonicDataset.refresh_metadata()`, `refresh_all_metadata()`,
and `get_graph_metadata()` for the read/write surface.

## Scope Resolution (0.3.4)

```{eval-rst}
.. autoclass:: holonic.ResolveMatch
   :members:

.. autoclass:: holonic.HasClassInInterior
   :members:

.. autoclass:: holonic.CustomSPARQL
   :members:

.. autoclass:: holonic.ScopeResolver
   :members:
```

`ResolvePredicate` is a `typing.Protocol`. Implementations
(`HasClassInInterior`, `CustomSPARQL`) are shown above. Custom
predicates need only a `matches(backend, holon_iri, registry_iri) -> bool`
method and an `evidence() -> str` method.

See `HolonicDataset.resolve()` for the driver.

## Projection Pipelines (0.3.5)

```{eval-rst}
.. autoclass:: holonic.ProjectionPipelineSpec
   :members:

.. autoclass:: holonic.ProjectionPipelineStep
   :members:

.. autoclass:: holonic.ProjectionPipelineSummary
   :members:
```

See `HolonicDataset.register_pipeline()`, `attach_pipeline()`,
`list_pipelines()`, `get_pipeline()`, and `run_projection()` for the
driver surface.

## Plugin System (0.3.5)

```{eval-rst}
.. autoclass:: holonic.TransformNotFoundError
   :members:

.. autofunction:: holonic.projection_transform

.. autofunction:: holonic.resolve_transform

.. autofunction:: holonic.get_registered_transforms
```

Third-party transforms register via the `holonic.projections`
entry-point group in their `pyproject.toml`:

```toml
[project.entry-points."holonic.projections"]
my_transform = "mypkg.transforms:my_transform"
```

First-party transforms register via the `@projection_transform`
decorator. Both are discovered by `get_registered_transforms()`.

## Projection Types

```{eval-rst}
.. autoclass:: holonic.ProjectedGraph
   :members:

.. autoclass:: holonic.ProjectedNode
   :members:

.. autoclass:: holonic.ProjectedEdge
   :members:

.. autoclass:: holonic.ProjectionPipeline
   :members:

.. autoclass:: holonic.ProjectionStep
   :members:
```

## Backends

See [`backends.md`](./backends.md) for the full backend surface:
`RdflibBackend` (in-memory default), `FusekiBackend` (Apache Jena
Fuseki via SPARQL over HTTP), and guidance on implementing a custom
backend.
