# DECISIONS — holonic library

This document records architectural decisions and their rationale.
It complements `SPEC.md` (the normative requirements) by capturing
the reasoning behind implementation choices that are not themselves
requirements.

Decisions are grouped by release. Within a release, they appear in
roughly the order they were made.

---

## 0.3.3 — Graph-level metadata in the registry

### D-0.3.3-1 — The registry is a single designated named graph

**Decision:** All graph-level metadata, graph typing, and cross-
holon structural declarations live in a single named graph at
`urn:holarchy:registry`.

**Alternatives considered:**

- **Per-holon context graphs.** Each holon's metadata travels with
  the holon. No central registry; cross-holon queries require a
  `UNION` over context graphs.
- **Implicit registry** (the graph the library happens to write
  holon declarations to). No migration needed but "the registry"
  remains undefined.

**Rationale:** A designated registry is a prerequisite for the
0.3.4+ scoped discovery work (R9.3) and the R9.1 ontological graph
categories. Per-holon context is a valid alternative for small
single-tenant deployments but makes cross-holon metadata queries
either slow (fan-out) or impossible (federation). The implicit-
registry option kicks the design decision downstream without
avoiding it.

**Migration:** The library now writes new holon and portal
declarations directly to `urn:holarchy:registry`. Existing
deployments with declarations scattered across other graphs run a
one-shot CLI tool (`holonic-migrate-registry`) in a maintenance
window. The migration is idempotent and reversible (the tool
records what it moved in an activity on the `urn:holarchy:registry`
context).

**Implications for downstream:**

- `holonic-console` service registrations and service catalog live
  outside `urn:holarchy:registry` — the console's service registry
  is a different concern (which graph stores to query) than the
  holonic registry (what's in those stores). Do not conflate.
- Multi-tenant or federated deployments will eventually need
  multiple registries. The IRI pattern `urn:holarchy:<name>/registry`
  is reserved for that; a flat `urn:holarchy:registry` is the
  single-tenant default.
- Deployments that already keep their holon declarations in a
  non-default graph can alias via configuration
  (`HolonicDataset(registry_graph_iri="custom:iri")`) — the
  default lands on `urn:holarchy:registry`.

**Open for the future:**

- Federation of multiple registries (R9 item, deferred beyond 0.3.x).
- Registry-as-holon recursion (SPEC.md Open Question 1). The
  registry IRI is hardcoded now; becoming a holon is a later
  decision.

### D-0.3.3-2 — Two metadata update modes only

**Decision:** `HolonicDataset(metadata_updates: Literal["eager", "off"] = "eager")`.

**Alternatives considered:** Adding a `"lazy"` mode with deferred
writes and a `flush_metadata()` call.

**Rationale:** Two modes are significantly easier to reason about
than three. Eager covers interactive use (console, notebooks). Off
covers batch pipelines where the caller manages metadata explicitly
via `refresh_metadata()`. Lazy mode is a third semantic regime
(dirty tracking, flush semantics, race conditions under concurrent
reads) that deserves its own design pass, not a rushed inclusion.

If lazy mode emerges as necessary in 0.3.4+, the existing API
accommodates it additively (`"lazy"` added to the Literal, no
breaking change to existing callers).

### D-0.3.3-3 — Class inventory uses reified `ClassInstanceCount` resources

**Decision:** Class inventory is recorded as:

```turtle
<urn:holon:foo/interior/radar/inventory/ex-TrackMessage>
    a cga:ClassInstanceCount ;
    cga:inGraph     <urn:holon:foo/interior/radar> ;
    cga:class       <urn:vocab:TrackMessage> ;
    cga:count       1247 ;
    cga:refreshedAt "2026-04-16T18:30:00.123456Z"^^xsd:dateTime .
```

**Alternatives considered:**

- **Direct predicate.** `?g cga:containsType ?cls` (reuses existing
  property). Simpler, but loses counts.
- **Blank-node inventory.** `?g cga:typeInventory [ cga:class ?c ; cga:instanceCount N ]`.
  Captures counts but blank nodes are awkward to update in SPARQL.

**Rationale:** Reified records with stable IRIs are addressable and
updatable. SPARQL UPDATE on a specific count becomes a one-pattern
DELETE/INSERT. The IRI encodes the (graph, class) pair so refresh
is idempotent. The `console_model.ClassInstanceCount` dataclass
from 0.3.1 maps directly to these records.

**IRI convention:** `<graph-iri>/inventory/<slugified-class-iri>`
where slug is a URL-safe encoding of the class local name (with a
hash suffix for disambiguation when local names collide).

### D-0.3.3-4 — Metadata lives at both per-graph and per-holon levels

**Decision:** Per-graph metadata (`cga:tripleCount`, `cga:lastModified`,
`cga:classInstanceCount`) is the source of truth. Per-holon rollups
(existing `cga:interiorTripleCount`, new `cga:holonLastModified`,
rolled-up `cga:containsType`) are derived on the same write.

**Rationale:** The console and other consumers frequently ask both
"how many triples in this interior graph?" and "how many total
triples across this holon's interior?" Maintaining both costs one
extra rollup query per metadata update and saves every reader from
summing themselves. The existing `cga:interiorTripleCount` on
`cga:Holon` stays in place; we are extending, not replacing.

### D-0.3.3-5 — Update triggers

**Metadata refreshes automatically on these library-mediated writes:**

- `traverse_portal()`, `traverse()` — target interior graph(s)
- `add_interior()`, `add_boundary()`, `add_projection()`, `add_context()`
- `apply_pipeline()` with `store_as=...`
- `project_holon(store_as=...)` — the projection graph AND the
  source interior graphs (projection counts as a read of the
  sources, but their `lastModified` is not affected; their
  class inventory is re-verified)

**Metadata does NOT refresh on:**

- Direct `backend.put_graph()` / `backend.post_graph()` / `backend.update()`
  calls — the library cannot intercept these. Document as a known
  limit. Provide `HolonicDataset.refresh_metadata(holon_iri)` and
  `refresh_all_metadata()` as escape hatches.

**Membrane health is NOT registry metadata.** Current membrane
health remains in the holon's context graph as a `prov:Activity`
payload, as it does today. Aggregating health into the registry is
a separate future decision — see D-0.3.3-7 below.

### D-0.3.3-6 — API additions

Three new methods and one new dataclass:

- `HolonicDataset.refresh_metadata(holon_iri: str) -> None`
- `HolonicDataset.refresh_all_metadata() -> None`
- `HolonicDataset.get_graph_metadata(graph_iri: str) -> GraphMetadata | None`
- `holonic.console_model.GraphMetadata` — dataclass with fields
  `iri: str`, `triple_count: int`, `last_modified: datetime | None`,
  `class_inventory: list[ClassInstanceCount]`, `graph_role: str | None`

`HolonicDataset.get_holon_detail()` is extended to include per-layer
graph metadata. Existing field names are unchanged.

### D-0.3.3-7 — Deferred: aggregate membrane health at registry level

**Status:** Open design decision, not resolved in 0.3.3.

**Context:** Per-traversal membrane health already lives in context
graphs as PROV-O activities. A holon's "current membrane health"
(the health reported by its most recent validation) is easy to
query but requires walking context. Surfacing the most-recent
health as registry metadata (e.g. `cga:currentMembraneHealth`)
would accelerate dashboards and discovery.

**Reasons to defer:**

- Mixing structural metadata (counts, types) with operational state
  (health, activity) in the same registry graph muddies the model.
- The console's polling model already re-queries context on each
  refresh, so the performance win is unclear.
- A registry-level current-health field needs eager invalidation
  semantics (when does "current" become "stale"?), which reopens
  the eager/lazy/off question from D-0.3.3-2.

**Reasons to eventually adopt:**

- Scope resolution (R9.3) would benefit from fast "find healthy
  holons within scope X" queries.
- Aggregate dashboards ("show health across 500 holons") are slow
  when each requires a context walk.
- Other operational aggregates (last traversal timestamp, recent
  error count) would want similar treatment.

**Recommendation:** Revisit in 0.3.4 alongside scope resolution.
If scope resolution needs fast health-predicate matching, introduce
registry-level health aggregates then. Otherwise, keep health in
context.

### D-0.3.3-8 — Timestamp precision and timezone

**Decision:** All metadata timestamps use `xsd:dateTime` with UTC
and microsecond precision. Python-side:
`datetime.now(timezone.utc).isoformat()`.

**Rationale:** Deterministic sort order, no timezone ambiguity,
microsecond precision covers high-rate pipeline scenarios without
sub-millisecond collisions.

### D-0.3.3-9 — MetadataRefresher as an internal class

**Decision:** Graph-metadata computation lives in a new private
class `holonic._metadata.MetadataRefresher`. `HolonicDataset`
delegates to it for all metadata work. The class is
unit-testable independently of the full dataset.

**Rationale:** Isolates the logic, keeps `client.py` from growing
another hundred lines of SPARQL-string mechanics, and makes the PR
tractable to review. The class is private (`_metadata`) because
the public API is the `HolonicDataset` methods, not the refresher
itself. If the refresher needs to be swapped (for a backend-native
implementation in 0.3.4+), it can be promoted to a protocol later.

### D-0.3.3-10 — Naming

- Existing `cga:interiorTripleCount` on `cga:Holon` retained.
- New per-graph properties on `cga:LayerGraph`:
  `cga:tripleCount`, `cga:lastModified`, `cga:refreshedAt`.
- New class for inventory records: `cga:ClassInstanceCount`.
- New predicates: `cga:inGraph`, `cga:class`, `cga:count`.
- New predicate on `cga:Holon`: `cga:holonLastModified` (rolled-up
  max of interior `lastModified` values).
- New SPARQL templates in `sparql.py`: `REFRESH_GRAPH_METADATA_TEMPLATE`,
  `COUNT_GRAPH_TRIPLES_TEMPLATE`, `COUNT_GRAPH_TYPES_TEMPLATE`,
  `ROLLUP_HOLON_METADATA_TEMPLATE`, `MIGRATE_TO_REGISTRY_TEMPLATE`.
- New config parameter: `HolonicDataset(metadata_updates: ..., registry_graph_iri: str = "urn:holarchy:registry")`.

---

## 0.3.4 — Ontological graph categories and scoped discovery

### D-0.3.4-1 — Flat class + role properties, not subclass hierarchy

**Decision:** Graph categorization uses one umbrella class
(`cga:HolonicGraph`) and a `cga:graphRole` property ranged over role
individuals:

```turtle
<urn:holon:foo/interior/radar> a cga:HolonicGraph ;
    cga:graphRole cga:InteriorRole .
```

**Alternatives considered:**

- Subclass hierarchy: `cga:InteriorGraph rdfs:subClassOf cga:HolonicGraph`,
  `?g a cga:InteriorGraph`. Shorter queries, but a graph playing two
  roles (e.g. provenance hub's interior that is both an interior and
  a provenance store) has to carry two incompatible types.

**Rationale:**

1. The ontology already uses `cga:LayerRole` individuals
   (`cga:InteriorRole`, `cga:BoundaryRole`, `cga:ProjectionRole`,
   `cga:ContextRole`) — extending them to graph-level typing reuses
   existing vocabulary.
2. Multi-role graphs are not hypothetical. `cga:AggregateHolon` in
   the existing ontology implies aggregate interiors that double as
   provenance stores or index graphs.
3. Query verbosity cost is one extra triple pattern
   (`?g a cga:HolonicGraph ; cga:graphRole cga:InteriorRole` vs
   `?g a cga:InteriorGraph`). Negligible.

**Implications:**

- Role individuals are reused for both layer-binding (`cga:LayerGraph
  cga:layerRole ?role`) and graph-categorization (`cga:HolonicGraph
  cga:graphRole ?role`). This is a deliberate merge, not a name
  collision — they describe the same concept (the role a graph plays
  in a holon's layered structure).
- Adding a new role means defining a new `cga:LayerRole` individual.
  No class-hierarchy surgery required.
- `cga:RegistryRole` is a new role individual for the registry graph
  itself, which is not a layer of any particular holon.

### D-0.3.4-2 — Write typing eagerly on registration; CLI for backfill

**Decision:** `add_interior`, `add_boundary`, `add_projection`,
`add_context` each write the typing triple to the registry
immediately. A separate migration CLI
(`scripts/holonic-migrate-registry.py`, exposed via `[project.scripts]`
as `holonic-migrate-registry`) adds typing to layer graphs registered
before 0.3.4.

**Alternatives considered:**

- Eager only. Existing deployments never get typed graphs until they
  re-register, which they may never do.
- CLI only. New registrations pay a manual step that is easily
  forgotten.

**Rationale:** Both paths are cheap. The registration-time write is
one extra triple. The CLI handles the one-time backfill for operators
who have existing holarchies. The CLI prints a diff-style summary so
operators can audit what changed before acknowledging.

**Migration semantics:**

- Idempotent: running the CLI twice is safe; it skips graphs that
  already carry the typing triple.
- Read-only by default. Pass `--apply` to actually write. Without the
  flag it prints the plan.
- Writes land in the registry graph. No content in layer graphs is
  touched.
- Exits non-zero if the registry is unreachable or malformed. Exits
  zero on no-op (everything already typed).

### D-0.3.4-3 — Narrow scope resolution for 0.3.4

**Decision:** Ship two predicate classes:

- `HasClassInInterior(class_iri)` — uses the class inventory from
  0.3.3
- `CustomSPARQL(ask_template)` — escape hatch; template binds
  `?holon` and must return an ASK result

Defer `HasPortalProducing`, `HasShapeFor`, `LabelMatches` until
usage patterns demand them. The `CustomSPARQL` escape hatch covers
these cases for 0.3.4 callers who can write their own ASK query.

**Rationale:** Two predicate classes is a tractable PR. The console
only needs `HasClassInInterior` for its initial discovery use case.
Adding more predicates is a patch-level change if evidence emerges
that `CustomSPARQL` is being abused to work around missing predicates.

### D-0.3.4-4 — Strict BFS topology, no weighting

**Decision:** `resolve(...)` performs a strict BFS from `from_holon`
through the portal graph. All 1-hop neighbors are ranked before any
2-hop neighbor. Within a single hop, order is determined by the
secondary `order` parameter (alphabetical by IRI as default tiebreak
for determinism).

**Alternatives considered:**

- Weighted walks where alignment holons score higher than data
  holons, or portals with specific properties rank above others.

**Rationale:** Weighted walks solve problems that are not yet
concrete. When a real use case surfaces, a `weight_fn` parameter can
be added additively.

**Topology direction modes** (the `order` parameter):

- `"network"` (default) — BFS through outbound portals, then
  inbound portals
- `"containment"` — BFS through `cga:memberOf` chain (parent first,
  then siblings, then descendants)
- `"reverse-network"` — BFS through inbound portals only; useful
  for "what depends on this holon" debugging queries

### D-0.3.4-5 — Scope resolution lives in `holonic.scope`

**Decision:** New `holonic.scope` module houses predicate classes,
the match dataclass, and the resolver implementation. `HolonicDataset`
delegates via `self.resolve(...)`.

**Rationale:** Parallels the `holonic._metadata` split from 0.3.3 —
keeps `client.py` from accumulating more SPARQL mechanics. Unlike
`_metadata` (private module), `scope` is public because callers need
to import predicate classes to construct them. `holonic.scope` joins
`holonic.projections` as a public module alongside the core client.

### D-0.3.4-6 — Graph-category typing uses the existing registry graph

**Decision:** Typing triples go into the registry graph established
in 0.3.3 (`urn:holarchy:registry` by default, configurable). No
separate typing graph.

**Rationale:** The registry is already the metadata catalog. Adding
graph-category triples to it keeps one queryable surface for all
graph-metadata operations. Separating them would force every
discovery query to `UNION` across graphs.

### D-0.3.4-7 — Role individual for the registry graph itself

**Decision:** The registry graph is typed on first metadata refresh:

```turtle
<urn:holarchy:registry> a cga:HolonicGraph ;
    cga:graphRole cga:RegistryRole .
```

**Rationale:** Self-description is minimal and has low blast radius.
Makes the registry discoverable by the same query pattern as any
other typed graph (`SELECT ?g WHERE { ?g a cga:HolonicGraph ;
cga:graphRole cga:RegistryRole }`). Defers the harder
"registry-as-holon" question (SPEC.md Open Question 1) — typing the
graph does not require modeling it as the interior of a RegistryHolon.

### D-0.3.4-8 — Skip health aggregates in this release

**Decision:** Per-holon health aggregates in the registry remain
deferred (see D-0.3.3-7). 0.3.4 scope resolution uses
`validate_membrane()` via `CustomSPARQL` for callers who need
health-predicate matching.

**Rationale:** Scope resolution ships usefully without health
aggregates. If the console's usage of `resolve()` reveals a common
health-filter pattern, the aggregate can be added in 0.3.5 with the
use case as shape.

### D-0.3.4-9 — Default Python implementation; no protocol extension yet

**Decision:** `resolve(...)` is implemented as a sequence of SPARQL
queries against the existing `GraphBackend` protocol surface. No new
protocol methods added in 0.3.4.

**Rationale:** Protocol split (mandatory/optional) is 0.4.0 work per
SPEC R9.5. Adding protocol methods now and removing them in 0.4.0
creates migration churn. The default Python implementation has
acceptable performance for the target scale (hundreds of holons);
backends that want native optimization get the hook in 0.4.0 along
with graph-metadata operations.

### D-0.3.4-10 — Naming

- New ontology entities: `cga:HolonicGraph` class, `cga:graphRole`
  object property, `cga:RegistryRole` individual (+ existing role
  individuals gain implicit usage in the new predicate).
- New Python module: `holonic.scope`.
- New classes: `ResolvePredicate`, `HasClassInInterior`,
  `CustomSPARQL`, `ResolveMatch`, `ResolveOrder`.
- New method: `HolonicDataset.resolve(...)`.
- New SPARQL templates: `TYPE_GRAPH_TEMPLATE`, `QUERY_GRAPH_TYPE_TEMPLATE`,
  `HAS_CLASS_IN_INTERIOR_TEMPLATE`, `WALK_PORTAL_NEIGHBORS_TEMPLATE`,
  `WALK_MEMBER_OF_TEMPLATE`, `WALK_INBOUND_PORTALS_TEMPLATE`.
- New CLI: `holonic-migrate-registry` (entry point).

---

## 0.3.5 — Projection plugin system

### D-0.3.5-1 — Pipelines as RDF, transforms as entry points

**Decision:** A projection pipeline is modeled as a
`cga:ProjectionPipelineSpec` resource in the registry graph carrying
an ordered list of `cga:ProjectionPipelineStep` entries. Python
transforms (the functions that actually manipulate graphs) are
discovered via `importlib.metadata.entry_points(group="holonic.projections")`.
Steps reference transforms by registered name, not by Python dotted
path.

**Alternatives considered:**

- Entry-point-only (no RDF modeling). Pipelines live entirely in
  Python; nothing persists across processes.
- RDF-only (no entry points). Steps reference Python transforms by
  dotted path. Every third-party transform has to expose its own
  import surface; no validation possible until run time.

**Rationale:** The hybrid matches the "dataset IS the holarchy"
principle established for portals: the pipeline is an RDF object,
addressable, portable, and recordable in provenance. The entry-point
layer gives third parties a first-class plugin path without RDF
tooling. Name lookups happen at registration time and at run time,
so a pipeline referencing a missing transform fails at registration.

### D-0.3.5-2 — Step ordering via rdf:List

**Decision:** `cga:hasStep` points to an `rdf:List` of
`cga:ProjectionPipelineStep` resources. The list provides canonical
ordering via `rdf:first` / `rdf:rest`.

**Alternatives considered:**

- Ordinal properties (`cga:stepIndex 0`, `1`, `2`). Easier to update
  with SPARQL but requires an index-maintenance burden and drifts
  when steps are inserted mid-list.

**Rationale:** RDF lists are the idiomatic way to express ordered
sequences. rdflib handles them natively. Pipelines are registered
atomically; the update-in-place case is not a target workflow for
0.3.5. If it becomes one later, switching to reified ordinals is
a non-breaking migration.

### D-0.3.5-3 — Python API shape: `ProjectionPipelineSpec` + `ProjectionPipelineStep`

**Decision:** Two new public dataclasses in `holonic.console_model`:

```python
ProjectionPipelineStep(
    name: str,                   # human-readable step label
    transform_name: str | None,  # entry-point-registered transform
    construct_query: str | None, # inline SPARQL CONSTRUCT
)

ProjectionPipelineSpec(
    iri: str,
    name: str,                   # human-readable pipeline name
    steps: list[ProjectionPipelineStep],
    description: str | None = None,
)
```

Caller-facing methods on `HolonicDataset` take these dataclasses;
internal registry writes serialize them to Turtle. A Turtle escape
hatch (`register_pipeline_ttl(ttl)`) is also provided for advanced
callers who want full control over the registry statements.

**Rationale:** Naming reflects the conceptual hierarchy:
pipeline-as-a-whole is the top-level spec, steps are subordinate.
The dataclasses keep callers out of Turtle for common cases while
preserving access for advanced ones.

### D-0.3.5-4 — All transforms (first-party + third-party) via entry points

**Decision:** The `holonic` package declares its own first-party
transforms (`strip_blank_nodes`, `localize_predicates`,
`extract_types`, `filter_by_class`, `collapse_reification`) via
`[project.entry-points."holonic.projections"]` in its own
`pyproject.toml`. Third-party packages register transforms the
same way. No hardcoded registry.

**Rationale:** Dogfooding keeps the system honest. If the entry-point
mechanism has any quirks, the library exercises them every time it
runs. No code-path divergence between first-party and third-party
transforms.

**Implication:** The library's own transforms acquire registered
names and become addressable from RDF specs. Existing Python imports
of `holonic.projections.strip_blank_nodes` continue to work — entry
points are additive, not replacing the module-level exports.

**Amendment (0.8.0):** Only transforms with a genuine `(Graph) -> Graph`
signature are registered. `extract_types` (returns a `dict`),
`filter_by_class` (requires a `class_iri` argument), and
`collapse_reification` (returns a `ProjectedGraph`, an LPG structure)
are therefore **not** registered — pipeline steps and `put_graph`
depend on the `Graph -> Graph` contract. The registered set is
`strip_blank_nodes` and `localize_predicates`. The three unregistered
functions remain importable and callable directly.

### D-0.3.5-5 — Loose provenance with host-machine metadata

**Decision:** `run_projection()` records a `prov:Activity` in the
target holon's context graph containing:

- `prov:used <pipeline_spec_iri>`
- `prov:generated <output_graph_iri>`
- `prov:startedAtTime`, `prov:endedAtTime`
- `prov:wasAssociatedWith <agent_iri>` (optional)
- `cga:transformVersion ?v` for each transform used (entry-point
  package name + version, looked up via `importlib.metadata`)
- `cga:runHost` (hostname), `cga:runPlatform` (OS + architecture),
  `cga:runPythonVersion` (Python version), `cga:runHolonicVersion`
  (holonic package version)

**Alternatives considered:** Strict recording (hash source bytecode);
no recording.

**Rationale:** Loose recording covers the common reproducibility
question ("what version of which transform ran?") without the
complexity of bytecode hashing. Host metadata adds deployment
context useful in multi-tenant or cross-environment debugging.

### D-0.3.5-6 — `run_projection` honors `metadata_updates` per D-0.3.3-5

**Decision:** `run_projection(holon_iri, spec_iri, store_as=...)`
calls `_maybe_refresh(store_as)` after writing the output graph,
same as every other library-mediated write. Extends D-0.3.3-5's
trigger list.

**Rationale:** Consistency. A projection graph is a layer graph
like any other; it should carry the same metadata as one produced
by `apply_pipeline()`.

### D-0.3.5-7 — Narrow 0.3.5 with console hook stubs

**Decision:** 0.3.5 ships:

- Spec registration and persistence
- Pipeline execution with provenance
- Entry-point transform discovery
- First-party transforms exposed via entry points
- Two predicate query helpers (`list_projection_pipelines`,
  `get_projection_pipeline`) sized for later console consumption

0.3.5 does NOT ship:

- Migration of pre-0.3.5 projection graphs to retrofit specs
- A `get_projection_activity_history(holon_iri)` method
- Console-side integration

Forward-looking note for the console:
`list_projection_pipelines(holon_iri)` returns `ProjectionPipelineSummary`
with just enough fields for a list view. The corresponding detail
method is `get_projection_pipeline(spec_iri)`. Console integration
can consume both without requiring further library changes.

### D-0.3.5-8 — New module: `holonic.plugins`

**Decision:** Entry-point discovery, transform registry, and the
`@projection_transform` decorator live in `holonic.plugins`. The
existing `holonic.projections` module continues to house the
transform functions themselves and is the package that declares
them as entry points.

**Rationale:** Keeps the plugin machinery (introspection, registry
lookups) separate from the transforms it catalogs. Parallels
the `holonic._metadata` / `holonic.scope` split: one module per
cross-cutting concern.

### D-0.3.5-9 — Transform protocol

**Decision:** A projection transform is any callable with signature
`(graph: rdflib.Graph, **kwargs) -> rdflib.Graph`. Keyword arguments
are specific to the transform; specs don't carry arguments in 0.3.5
(transforms are called with their defaults). If argument passing
becomes necessary, it can be added as a `cga:stepArguments` literal
holding a JSON blob.

**Rationale:** Matches the existing `ProjectionStep` protocol in
`holonic.projections`. No new function signature to learn.

### D-0.3.5-10 — Naming

- New ontology entities: `cga:ProjectionPipelineSpec`,
  `cga:ProjectionPipelineStep`, `cga:hasPipeline`, `cga:hasStep`,
  `cga:stepName`, `cga:transformName`, `cga:transformVersion`,
  `cga:runHost`, `cga:runPlatform`, `cga:runPythonVersion`,
  `cga:runHolonicVersion`. `cga:constructQuery` is reused from the
  existing portal vocabulary.
- New Python module: `holonic.plugins`.
- New dataclasses in `holonic.console_model`:
  `ProjectionPipelineSpec`, `ProjectionPipelineStep`,
  `ProjectionPipelineSummary`.
- New methods on `HolonicDataset`: `register_pipeline`,
  `register_pipeline_ttl`, `attach_pipeline`, `list_pipelines`,
  `get_pipeline`, `run_projection`.
- New decorator: `@projection_transform(name)`.
- New SPARQL templates: `LIST_PIPELINES_FOR_HOLON_TEMPLATE`,
  `READ_PIPELINE_DETAIL_TEMPLATE`, `PIPELINE_STEPS_TEMPLATE`.
- Entry point group: `holonic.projections`.

---

## 0.4.0 — Protocol rename and mandatory/optional split

### D-0.4.0-1 — Split shape: Protocol + ABC with defaults

**Decision:** The canonical backend interface is a Protocol
(`HolonicStore`) for mandatory methods and an ABC
(`AbstractHolonicStore`) that inherits the protocol and provides
default implementations of optional methods. Backend authors may
either (a) implement the Protocol duck-typed, getting only the
mandatory surface, or (b) inherit the ABC, getting mandatory +
optional defaults for free.

**Alternatives considered:**

- Two Protocols (mandatory and extended) with `isinstance` dispatch.
  No defaults; more boilerplate at dispatch sites.
- Single Protocol + `capabilities: set[str]` attribute. Least
  Pythonic, most flexible for backends with partial native
  support.
- Module-level dispatch functions. No protocol surface change
  beyond the rename, but no native-optimization hook either.

**Rationale:** Protocol + ABC is the textbook Python pattern for
"structural typing with recommended base class." Keeps the
existing `MetadataRefresher`/`ScopeResolver` architecture — those
helpers dispatch to native overrides via `hasattr` checks. Users
get a clean type annotation (`HolonicStore`), backend authors get
a convenient base (`AbstractHolonicStore`), and the library keeps
its generic fallback path.

### D-0.4.0-2 — Minimal optional surface for 0.4.0

**Decision:** The optional surface in 0.4.0 is a single method:
`refresh_graph_metadata(graph_iri, registry_iri)`. Additional
optional methods (scope walking, bulk load, pipeline execution)
are added additively in 0.4.x as evidence warrants.

**Rationale:** Ships the protocol split with one working example.
Proves the dispatch mechanism end-to-end. Avoids committing to
large extension surfaces before the split pattern is validated
against real backends.

### D-0.4.0-3 — Deprecation: `GraphBackend` alias through all of 0.4.x

**Decision:** `GraphBackend` remains importable as a deprecated
alias from `holonic`, `holonic.backends`, and
`holonic.backends.protocol` through every 0.4.x release.
Removal scheduled for 0.5.0.

**Suppression:** Set `HOLONIC_SILENCE_DEPRECATION=1` in the
environment. Used by CI until downstream migration is complete.

**Warning policy:** One warning per Python session per import
path. The package-level `__getattr__` tracks whether it has
warned and stays silent after the first access. Keeps CI output
readable; one-shot is enough signal.

**Rationale:** Ample runway for downstream projects
(holonic-console, hnn-scaffold, third-party backends) to
migrate. Hard removal at 0.5.0 is the forcing function. Silent
forever (never removing the alias) would clutter the public API
permanently.

### D-0.4.0-4 — `registry_graph` → `registry_iri` parameter rename

**Decision:** `HolonicDataset.__init__` accepts `registry_iri` as
the canonical name. `registry_graph` remains as a deprecated
keyword-only fallback that (a) raises `ValueError` if both are
passed and (b) emits a `DeprecationWarning` if `registry_graph`
is used. The attribute `self.registry_graph` is preserved as a
silent read-only property aliased to `self.registry_iri`, so
existing code reading the attribute continues to work without
warnings.

**Rationale:** Internal helpers (`MetadataRefresher`,
`ScopeResolver`, SPARQL templates) already use `registry_iri`.
The public parameter was the odd one out. The property alias
keeps the attribute-read path silent because warning every
`ds.registry_graph` access would be unreasonably noisy for
minimal information value.

### D-0.4.0-5 — Duck-typed acceptance; `hasattr` for native dispatch

**Decision:** `HolonicDataset.__init__` accepts any object matching
the `HolonicStore` protocol, whether it inherits the ABC or not.
Library helpers (`MetadataRefresher`, etc.) dispatch to optional
native methods via `hasattr(store, method_name)` checks, not
`isinstance` checks or capability-registry lookups.

**Rationale:** Matches Python's structural-typing idiom. Backend
authors don't have to inherit the ABC if they don't want to; they
get the full feature surface either way (just potentially slower
for the Python-fallback paths).

### D-0.4.0-6 — `FusekiBackend` constructor: `dataset` keyword-only

**Decision:** `FusekiBackend` constructor is
`FusekiBackend(base_url, *, dataset, ...)`. The previous
`FusekiBackend(base_url, dataset, ...)` positional form raises
`TypeError` in 0.4.0.

**Alternatives considered:** Keep both forms, accept a positional
`dataset` with a runtime deprecation warning.

**Rationale:** 0.4.0 is our breaking window. The fix is
mechanical — every call site changes `FusekiBackend(url, "ds")`
to `FusekiBackend(url, dataset="ds")`. Small user base per our
D-0.4.0-3 rationale; clean break is worth more than soft
migration.

### D-0.4.0-7 — First-party backends inherit the ABC

**Decision:** `RdflibBackend(AbstractHolonicStore)` and
`FusekiBackend(AbstractHolonicStore)`. First-party backends
dogfood the recommended pattern.

**Rationale:** If we advertise the ABC as the recommended base,
our own backends should use it. Keeps us honest about the
ergonomics.

### D-0.4.0-8 — No changes to other protocol surfaces (`list_holons` etc.)

**Decision:** The `list_holons` / `list_holons_summary` split from
0.3.1 is preserved as-is. The `_register_layer` argument order
stays `(holon_iri, graph_iri, predicate)`.

**Rationale:** These are real differences, not naming quirks.
`list_holons` does per-holon fan-out and returns rich
`HolonInfo`; `list_holons_summary` is single-query and returns
lightweight `HolonSummary`. Forcing them into one method with
a boolean flag would mix return types in a confusing way.
`_register_layer` is internal — no user benefit to rearranging
its arguments.

### D-0.4.0-9 — Migration documentation: `docs/MIGRATION.md`

**Decision:** A dedicated migration guide lives at
`docs/MIGRATION.md`. It covers:

- Import rename table (old path → new path)
- Parameter rename: `registry_graph` → `registry_iri`
- `FusekiBackend` constructor change
- Deprecation-warning suppression instructions
- Timeline: all aliases kept through 0.4.x, removed 0.5.0

**Rationale:** One place for downstream maintainers to check
when bumping their holonic dependency. No archaeology across
CHANGELOG entries required.

### D-0.4.0-10 — Naming

- New protocol: `HolonicStore` (replaces `GraphBackend`).
- New ABC: `AbstractHolonicStore`.
- New canonical module: `holonic.backends.store`. Old
  `holonic.backends.protocol` preserved as a deprecation shim.
- Canonical parameter: `registry_iri` (was `registry_graph`).
- Silence env var: `HOLONIC_SILENCE_DEPRECATION=1`.
- New optional protocol method: `refresh_graph_metadata(graph_iri,
  registry_iri)`. Implementations return a `GraphMetadata` or
  `None`.

### D-0.4.0-11 — Specl isolated to its own pixi environment

**Decision:** The specl git dependency is declared only under
the `deps-spec` feature, which is included in a dedicated `spec`
environment but not in the `dev` environment used for day-to-day
work. Spec tasks (`spec-translate`, `spec-validate`, `spec-score`,
`spec-badge`) are accessed via `pixi run -e spec ...`.

**Alternatives considered:**

- Keep specl in `dev` as today. Every `pixi install` pulls the
  git repo.
- Move specl to PyPI and include it as a regular dependency.
  Blocked on specl publishing to PyPI.
- Make specl a conditional dependency loaded only if a task
  requests it. Pixi doesn't have a clean primitive for this.

**Rationale:** Day-to-day contributors shouldn't pay the cost of a
git clone and resolution step for infrastructure they don't use.
Spec-driven development remains a supported workflow, but only
materializes its dependencies when invoked. First-time `pixi run -e
spec ...` resolves the environment; subsequent runs are fast.

**Consequence:** `CONTRIBUTING.md` documents the split. The README
and INSTRUCTIONS continue to reference `pixi run -e dev ...` as the
default. When specl ships to PyPI, this separation can be
revisited.

---

## 0.4.2 — Structural lifecycle completion

### D-0.4.2-1 — Orphan children rather than cascade-delete them

**Decision:** When `remove_holon(parent)` is called, any child
holons declared via `cga:memberOf <parent>` have their `memberOf`
triple removed but are themselves preserved as root-level holons.

**Alternatives considered:**

1. Cascade-delete children — matches filesystem `rm -rf` semantics.
2. Refuse to remove a holon with children — requires explicit
   detachment before deletion.
3. Orphan children — the chosen option.

**Rationale:** The `cga:memberOf` relationship expresses
containment, not ownership. Dissolving a containment scope does
not dissolve what was inside it. A research department being
closed does not delete its projects; they become top-level
projects or get reassigned. Cascade-delete would surprise users
and risk data loss. Refusing to remove with children shifts the
decision burden onto callers for what is usually a routine
operation (reorganization). Orphaning is the semantically honest
middle ground, and callers who actually want cascade-delete can
iterate over children first.

**Implications:** `remove_holon` is safe to call on any holon in
the holarchy without requiring caller awareness of the
containment topology. Downstream consumers that need
cascade-delete build it on top by listing children first.

### D-0.4.2-2 — Preserve provenance activities on `remove_holon`

**Decision:** `remove_holon` deletes the holon's four layer
graphs (interior, boundary, projection, context) and registry
entries, but does NOT search out and delete `prov:Activity`
records in OTHER holons' context graphs that happen to reference
the removed holon.

**Alternatives considered:**

1. Scrub all references to the removed holon from every context
   graph in the holarchy.
2. Leave provenance untouched — the chosen option.

**Rationale:** Provenance is immutable history. An activity
recording "holon X sent a projection to holon Y on date Z" is
true regardless of whether holon X still exists at query time.
Scrubbing provenance would degrade the audit trail and violate
PROV-O semantics. Consumers that want to filter out activities
referencing deleted holons can do so at query time with a
`FILTER EXISTS { ?holon a cga:Holon }` clause.

**Implications:** The context graphs of surviving holons may
carry references to IRIs that no longer resolve to `cga:Holon`
instances in the registry. This is correct behavior. The
`PortalTargetExistsShape` and `PortalSourceExistsShape` in
`cga-shapes.ttl` apply only to active portal definitions in the
registry, not to historical activity records in context graphs.

**Amended by D-0.9.0-6:** `remove_holon` deletes provenance in one
case, and it is an exception to the rationale above. It deletes the
removed holon's own context graph, when no other holon registers
it, with the activities stored there. A traversal activity is
written to the target's context graph, so this deletes the record
of every traversal into the removed holon. From a context graph
that another holon also registers, which `remove_holon` keeps, it
deletes the triples whose subject is the removed holon except those
whose predicate is in the PROV-O namespace. The activity's triples
and `<holon> prov:wasDerivedFrom <source>` stay, so
`collect_audit_trail` still reports a traversal into the removed
holon that a shared context graph records. `<holon>
cga:lastProjectionHash` is deleted. Until 2026-12-06 `remove_holon`
also deleted the PROV-O triples, and `collect_audit_trail` stopped
reporting such a traversal. The decision holds for every other graph
and for the activities in a kept graph: `remove_holon` deletes no
triple whose subject is an activity or its `prov:Association` from a
graph it keeps.

### D-0.4.2-3 — SELECT COUNT over ASK for existence checks

**Decision:** `remove_holon`'s existence check uses
`SELECT (COUNT(*) AS ?n) WHERE { ... }` rather than
`ASK { ... }`.

**Alternatives considered:**

1. Use `ASK` via `backend.query()` — idiomatic SPARQL for
   existence questions.
2. Use `backend.ask()` directly — bypasses the generic `query()`
   path.
3. Use `SELECT COUNT` — the chosen option.

**Rationale:** The `HolonicStore.query()` method is specified to
return a list of dict-shaped rows. ASK queries produce a single
boolean which the rdflib backend implements via a `result.vars`
iteration path that returns None, causing a `TypeError` when the
caller tries to iterate. `backend.ask()` exists as a dedicated
method, but its contract is less uniform across backend
implementations than `query()` is. SELECT COUNT returns a normal
row with an integer binding, works identically against every
backend that implements `HolonicStore`, and gives the same
answer.

**Implications:** Downstream backend implementers don't need to
specialize ASK handling to be compatible with `remove_holon`.
The pattern generalizes — any future existence-check use case in
the library can adopt the same COUNT-based idiom.

**Amended by D-0.9.0-6:** `ask()` is an abstract method of
`HolonicStore`, and `remove_holon` calls `backend.ask()` for its
sharing check since 0.9.0. The rationale's statement that the
contract of `backend.ask()` is less uniform than that of `query()`
no longer holds. A backend must implement `ask()` to support
`remove_holon`. The existence check keeps `SELECT COUNT`, which
gives the same answer.

### D-0.4.2-4 — Warning severity for IconPortal / SealedPortal query shapes

**Decision:** `cga:IconPortalShape` and `cga:SealedPortalShape`
report `sh:Warning` severity (not `sh:Violation`) when a portal
of those subtypes carries a `cga:constructQuery`.

**Alternatives considered:**

1. Violation severity — matches the strictness of
   `cga:TransformPortalShape` (which uses Violation for a missing
   query).
2. No shape — rely on the `rdfs:domain cga:TransformPortal` on
   `cga:constructQuery` plus caller discipline.
3. Warning severity — the chosen option.

**Rationale:** Consider a TransformPortal temporarily reclassified
to SealedPortal for maintenance. The operator's intent is to
unblock traversal later, at which point the portal reverts to
TransformPortal. Deleting the `constructQuery` just because the
type changed would lose information the operator wants to keep.
Violation severity would force callers to choose between keeping
the query (SHACL validation fails) or losing it (losing intent).
Warning preserves the query on disk while making the misuse
visible — operators who validate their registry will see the
warning and either remove the query permanently or unblock the
portal. No shape at all leaves incoherence undetectable. Warning
is the honest middle.

**Implications:** Callers who enforce "conforms=True" strictly in
CI will see warnings from validly-intended SealedPortal
temporarily-stored queries. They can either relax the threshold
to "no Violations" or clear the query when sealing and re-add it
when unsealing. The SPEC R3.2 description documents the
expectation; callers who choose stricter enforcement can subclass
the shape and bump severity.

### D-0.4.2-5 — `add_portal()` extensibility via three new kwargs

**Decision:** `add_portal()` gains three new parameters: make
`construct_query` optional, add `portal_type`, add `extra_ttl`.
Existing positional calls continue to work.

**Alternatives considered:**

1. Add a separate `add_icon_portal()` / `add_sealed_portal()`
   method per subtype. Symmetric but creates combinatorial growth
   when downstream extensions add more subtypes.
2. Replace `add_portal()` with a builder pattern (`PortalBuilder`
   with chainable setters). More flexible but breaks the existing
   call sites and adds conceptual overhead for the common case.
3. Extend `add_portal()` with optional kwargs — the chosen option.

**Rationale:** Option 3 keeps the common case (TransformPortal
with CONSTRUCT) a one-line call identical to 0.4.0. Subtype
support appears as additional keyword arguments with sensible
defaults, so the learning curve is proportional to the
complexity of what you're building. Downstream subclasses that
carry domain-specific transformation predicates use `extra_ttl`
to supply them in a single call; they don't need a second
`backend.parse_into()` and they automatically get graph typing
(0.3.4) and metadata refresh (0.3.3) for free.

**Implications:** The signature grows from 4 positional+2 keyword
parameters to 4 positional+4 keyword parameters. Complexity in
callers is bounded because subtype-specific defaults mean most
callers still write a 3- or 4-argument call. Downstream
extensions declare their own portal subclass in their own
namespace and call `add_portal(portal_type="ext:MyPortal",
extra_ttl="...")`; the library doesn't need to know about them.

### D-0.4.2-6 — Relax portal discovery queries to match any subtype

**Decision:** `FIND_PORTALS_FROM`, `FIND_PORTALS_TO`, and
`FIND_PORTAL_DIRECT` drop their `a cga:TransformPortal` filter
and match any RDF node carrying `cga:sourceHolon` +
`cga:targetHolon`. They also gain `SELECT DISTINCT` to deduplicate
across the boundary and registry graphs.

**Alternatives considered:**

1. Keep the `cga:TransformPortal` filter, add separate discovery
   methods per subtype (`find_sealed_portals_from`, etc.).
2. Relax the filter entirely — the chosen option.
3. Make the filter configurable via a method parameter
   (`find_portals_from(source, portal_type=...)`).

**Rationale:** The `cga:sourceHolon` + `cga:targetHolon`
predicate pair uniquely identifies a portal regardless of
specific subtype — that pair IS the definitive portal structural
signature in the CGA ontology. Filtering on a specific subclass
omits valid portals that the caller should see. The only reason
the pre-0.4.2 queries had the filter was that `cga:SealedPortal`
and `cga:IconPortal` were not in common use. With 0.4.2's
extensibility work making non-TransformPortal subtypes creatable
through the public API, the filter became actively wrong. Option
3 (parameterized filter) is attractive but was deferred: no
current consumer has expressed a need to filter by subtype, and
the `PortalInfo.iri` is sufficient for consumer-side filtering
when needed.

**Implications:** This is a behavior change documented in
`CHANGELOG.md` (0.4.2 "Changed" section) and `MIGRATION.md`
(0.4.1 → 0.4.2 section). Consumers relying on the old filter's
implicit subtype-exclusion behavior must add their own filter.
Consumers that want all portal subtypes visible — the common
case — get the correct behavior without changes.

---

## How to add a decision to this document

## 0.6.0 -- Audit remediation

### D-0.6.0-1 -- Snapshot-based rollback for fail_on_breach

**Context.** The original `fail_on_breach` rollback removed projected triples individually from the target interior. If any projected triple overlapped with pre-existing data, the rollback deleted that data too, leaving the target in a worse state than before.

**Decision.** Snapshot the target interior before injection (`get_graph()` returns a copy post-C2 fix). On breach, restore the snapshot via `put_graph()`. This is correct for all backends and handles the overlap case.

**Alternatives considered.** (a) SPARQL UPDATE transactions (backend-specific, Fuseki only). (b) Per-triple removal with overlap detection (complex, error-prone). Snapshot is simpler and backend-neutral.

**Amended by D-0.9.0-18:** A `fail_on_breach=True` traversal no longer writes before it validates, so it neither restores a snapshot nor removes a delta.

### D-0.6.0-2 -- pydantic removed from hard dependencies

**Context.** pydantic was listed in `dependencies` but imported nowhere in the codebase. It adds ~5MB of compiled extensions for users who only need the core library.

**Decision.** Remove from hard deps. If needed for a downstream consumer (e.g., console), add as an optional extra at that time.

### D-0.6.0-3 -- client.py decomposition deferred to pre-0.7

**Context.** `client.py` is ~3,460 lines containing all CRUD, traversal, validation, provenance, projection, console, export, and pipeline methods. The third-party audit (S1) correctly identifies this as the single biggest maintenance risk.

**Decision.** Defer the full decomposition to 0.7 planning. The existing delegation pattern (`self._metadata`, `self._scope`) is the template. Planned extraction groups:

- Traversal: traverse, traverse_portal, traverse_path, dry_run, rollback_traversal
- Validation: validate_membrane, validate_all, surface_report
- Provenance: record_traversal, record_validation, collect_audit
- Console: list_holons_summary, get_holon_detail, neighborhood, etc.

CRUD methods stay in HolonicDataset as the core API surface.

**Rationale for deferral.** Extraction is a refactoring risk that should be done carefully with a clean test-green baseline. It does not add user-facing functionality. The 0.6.0 scope is already large (38 gap tests, 32 audit tests, 1 breaking change).

### D-0.6.0-4 -- Parameterized SPARQL deferred to pre-0.7

**Context.** SPARQL queries are built via f-string interpolation and `.replace()`. The `bindings` parameter on `query()` exists but is unused. The third-party audit (S2) identifies this as fragile.

**Decision.** Defer migration to parameterized queries to 0.7 planning. The current approach works because all interpolated values are IRIs (syntactically constrained). The migration path: start with security-sensitive queries (traverse, remove_holon), then extend to FusekiBackend's HTTP payloads.

### D-0.6.0-5 -- Concurrency semantics documented

**Context.** The `HolonicStore` protocol said nothing about thread safety. The third-party audit (M4) correctly notes this is important for federated deployments.

**Decision.** Added a "Concurrency semantics" section to the `HolonicStore` protocol docstring documenting: RdflibBackend is not thread-safe; FusekiBackend is safe for concurrent reads but multi-step operations are not atomic; callers serialize at the application level.

## 0.7.0 -- Upstream consumer integration

### D-0.7.0-1 -- Paginated audit trail at the SPARQL level

**Context.** A downstream console application called `collect_audit_trail()` on every poll (every 3 seconds), loading the entire PROV-O history into memory, then slicing with Python `[offset:limit]`. For a system with 10,000 traversals this transfers all records over SPARQL on every page load.

**Decision.** Add `limit`, `offset`, `since`, and `kind` parameters to `collect_audit_trail()`. The SPARQL query strips its existing `ORDER BY`, appends `ORDER BY DESC(?timestamp) LIMIT/OFFSET`, and optionally adds a `FILTER(?timestamp > ...)` clause. Filtering moves from Python to the SPARQL engine.

### D-0.7.0-2 -- Push back on Pydantic models (upstream #11)

**Context.** The console defines its own Pydantic response models because the library's `to_dict()` output doesn't have a documented schema. The upstream recommendation was to add Pydantic models to the library for all public return types.

**Decision.** Decline. Pydantic was removed from hard dependencies in 0.6.0. The library uses plain dataclasses with a `_DictMixin` that provides `to_dict()` on all 20+ return types. This is the stable serialization API. The console owns its Pydantic response models; the library should not dictate serialization framework choices to consumers.

### D-0.7.0-3 -- Push back on derivation chain as graph (upstream #6)

**Context.** `derivation_chain(iri)` returns `list[str]`. The console re-fetches holon details for each IRI, then builds graphology JSON manually. The upstream recommendation was to return a `NeighborhoodGraph` with `to_graphology()`.

**Decision.** Decline the return type change. `list[str]` is the correct abstraction for a provenance chain. The library returns data; the console builds visualization. Coupling the return type to a visualization format (graphology) would be a layering violation. The N+1 re-fetch concern is valid but belongs in a separate optimization (batch `get_holon` or richer chain objects), not in a return-type change.

### D-0.7.0-4 -- ShapeViolation structured type (upstream #12)

**Context.** `MembraneResult.violations` was a `list[str]` of human-readable text. When operators investigate a breach, they need to know which SHACL shape was violated, which focus node, which path, and what value triggered it.

**Decision.** Add `ShapeViolation` dataclass with `shape_iri`, `focus_node`, `path`, `value`, `message`, `severity`. Add `MembraneResult.shape_violations: list[ShapeViolation]`. Populated from the pyshacl report graph (structured parsing, not text scanning). The text `violations` list is preserved for backward compatibility.

### D-0.7.0-5 -- Notification hooks (upstream #10)

**Context.** The console polls `collect_audit_trail()` every 3 seconds to detect new events. Events are always delayed by the poll interval.

**Decision.** Add `on_traversal(callback)` and `on_validation(callback)` hook methods. Callbacks fire synchronously within the calling thread after each `traverse()` or `validate_membrane()`. This eliminates polling for events generated by the same process. Cross-process notification (separate agents writing to Fuseki) still requires polling.

### D-0.7.0-6 -- AggregateHolonShape SPARQL constraint removed

**Context.** The AggregateHolonShape had a SPARQL constraint checking whether interior data was populated by traversal provenance. Two bugs: (a) pyshacl ignores `sh:severity sh:Warning` on SPARQLConstraintComponent, always reporting `sh:Violation`; (b) the constraint queries the registry graph but provenance lives in context graphs, so it can never be satisfied.

**Decision.** Remove the SPARQL constraint entirely. The provenance check belongs in runtime validation (e.g., a custom `validate_aggregate_provenance()` method), not in a SHACL shape that queries the wrong graph. The label constraint (`sh:minCount 1, sh:severity sh:Warning`) is preserved.

### D-0.7.0-7 -- Notebook execution as part of test pipeline

**Context.** Notebooks were checked for cleanliness (no committed outputs) but never executed. Several notebooks had runtime errors that went undetected until manual testing.

**Decision.** Add `scripts/test_notebooks.py` that executes every notebook's code cells in a plain Python interpreter. Skips Jupyter-specific constructs (`%pip`, `!shell`, top-level `await`). Catches `ImportError` for optional deps (matplotlib). Wired into `pixi run test` via `test-notebooks` task so notebook execution is verified on every test run.

Decisions are append-only within a release section. Each decision
has:

- **ID** — `D-<version>-<index>` for cross-reference.
- **Decision** — one paragraph or a bulleted list. The *what*.
- **Alternatives considered** — two or more options that were
  rejected, each in one line or short paragraph.
- **Rationale** — why the chosen option won against the alternatives.
- **Implications** / **Open for the future** where useful.

When a decision is overturned in a later release, the original entry
stays in place (historical record) and a new entry in the later
release section references it (`Supersedes D-0.3.3-X`).

## 0.9.0 -- Fail-closed membrane validation

### D-0.9.0-1 -- Unrecognized SHACL severities count as violations

**Context.** `_parse_shacl_report` matched `sh:resultSeverity` by string suffix and skipped any result that did not end in `Violation` or `Warning`. A boundary shape that declared a custom severity, or a result with no severity, therefore produced an INTACT membrane, and `traverse(fail_on_breach=True)` injected the data (holonic#30).

**Decision.** Compare the severity with `sh:Violation`, `sh:Warning`, and `sh:Info` as IRIs. Any other value, or none, counts as a violation. `sh:Info` results are kept in `MembraneResult.infos` and never lower health. `validate_membrane` and `dry_run` derive health through one function, `_health_from_report`. Specified as R3.6.

**Alternatives considered.** (a) Treat every unclassified result as a violation, including `sh:Info`, as the issue first proposed; rejected because `sh:Info` is a standard severity whose meaning is "does not fail", and a shape author who chose it would see the membrane compromised. (b) Raise on an unrecognized severity; rejected because validation of other holons in `validate_all` would stop on one holon's shape.

**Rationale.** The membrane's guarantee is that data a shape rejects does not pass. A parser that cannot classify a result has no grounds to treat it as passing.

### D-0.9.0-2 -- Untargeted types are reported, and breach a fail-closed traversal

**Context.** SHACL validates only the focus nodes a shape targets. A portal that injects nodes of a type no boundary shape names leaves the membrane INTACT, so `fail_on_breach` could not stop a schema mismatch (SPEC OQ11, holonic#50). Two tests in `test_verified_gaps.py` were marked `xfail` for this.

**Decision.**

- Membrane validation reports every typed interior node that no boundary shape targets as an `UntargetedNode` in `MembraneResult.untargeted`. Targeting follows SHACL Core: `sh:targetClass` with `rdfs:subClassOf*` in the data graph, implicit class targets, `sh:targetNode`, `sh:targetSubjectsOf`, and `sh:targetObjectsOf`. A boundary that uses a SPARQL-based target (`sh:target`) skips the check, because its focus nodes are known only by running it.
- A holon states its policy in its boundary graph: `cga:permitsType` exempts a class and its subclasses, and `cga:untargetedTypeSeverity` sets the severity.
- Without a declared severity, `validate_membrane` and `dry_run` report untargeted nodes at Info, which leaves health unchanged. `traverse(fail_on_breach=True)` checks only the nodes it injected, at Violation by default.

Specified as R3.7. OQ11 is resolved.

**Alternatives considered.** (a) SPEC OQ11 option (b), requiring at least one instance of each `sh:targetClass` after injection; rejected because it fails a valid interior that has no instances of some class yet, trading a missed breach for a false one. (b) Check every interior node at Violation under `fail_on_breach`; rejected because nodes already in the interior, such as ontology terms kept in a second interior graph, would block every traversal. (c) Violation by default in `validate_membrane`; rejected because it would compromise existing holons whose interiors hold untargeted types without any change on their part.

**Rationale.** Restricting the strict check to injected nodes stops the case `fail_on_breach` exists for (a portal delivering the wrong type) without reinterpreting data that was already accepted. Reporting at Info elsewhere makes the gap visible without changing health.

**Implications.** A holon whose portals inject auxiliary node types (measurement records, provenance nodes) needs either shapes that target them or `cga:permitsType` declarations before it uses `fail_on_breach`.

**Amended by D-0.9.0-14:** A boundary that uses a SPARQL-based target no longer skips the check, and `find_untargeted` no longer returns `None`. Membrane validation runs pyshacl with SHACL Advanced Features, and a node is targeted when it is a focus node pyshacl selects for some boundary shape, through a SHACL Core target or a SPARQL-based one. A shape with `sh:deactivated true` targets no node, so a node that only such a shape would select is reported as untargeted, and `traverse(fail_on_breach=True)` refuses it when it injects the node, unless `cga:permitsType` exempts its type. A shape whose targets cannot be evaluated raises `ShapeTargetError` instead of being skipped.

### D-0.9.0-3 -- Path finding and traversal honor sealed, closed, and icon portals

**Context.** `find_path` built its adjacency from every registered portal, so it returned routes through a `cga:SealedPortal` and through a portal declaring `cga:isTraversable false`. `traverse_portal` checked only `cga:SealedPortal` and injected through a non-traversable portal. On a `cga:IconPortal`, whose definition in `cga.ttl` states that traversal returns an empty projection, it raised `ValueError` because the portal has no CONSTRUCT query (holonic#58).

**Decision.**

- `find_path` reads `Q.TRAVERSABLE_PORTALS`, which excludes a portal that any graph types `cga:SealedPortal` or marks `cga:isTraversable false`. `include_blocked=True` reads `Q.ALL_PORTALS` as before, for discovery.
- `traverse_portal` raises `SealedPortalError` for both declarations, checked in every graph. For `cga:isTraversable false` the error's `declared_not_traversable` attribute is True and the message names the property.
- `traverse_portal` returns an empty graph for a `cga:IconPortal`. `traverse` then injects nothing, registers no interior on the target, stores no projection hash, and records no traversal activity, because that activity asserts `prov:wasDerivedFrom` from source to target. Validation and its record run as requested.
- `find_path` keeps icon portals, since the ontology defines them as traversable.

Specified in R4.5 and R9.24.

**Alternatives considered.** (a) A new exception class for `cga:isTraversable false`; rejected because callers that already catch `SealedPortalError` would let such a traversal error escape, and the issue asks for the same error. (b) Exclude icon portals from `find_path`; rejected because it changes which holons are reachable for navigation, which is the role the ontology gives an icon portal. (c) Change the ontology to state that an icon portal cannot be traversed; rejected because the empty-projection definition already describes a usable behavior and the code was what disagreed. (d) Filter blocked portals in Python after `Q.ALL_PORTALS`; rejected because the per-frontier rewrite of `find_path` in holonic#41 can bind its `VALUES` clause into `Q.TRAVERSABLE_PORTALS` and keep the exclusion in SPARQL (R4.2).

**Implications.** A path through an icon portal carries no data across that hop, so `traverse_path` over such a path delivers nothing past it.

`Q.TRAVERSABLE_PORTALS`, `Q.IS_SEALED_PORTAL`, `Q.IS_CLOSED_PORTAL`, and `Q.IS_ICON_PORTAL` match the exact `rdf:type` and run without inference. A portal typed only as a subclass of `cga:SealedPortal` or `cga:IconPortal` is treated as an ordinary portal.

Only the `xsd:boolean` value `false` of `cga:isTraversable` blocks a portal. A plain literal `"false"` or the integer `0` leaves it open, and no shape constrains the datatype.

`traverse_path` traverses the portals `find_path` returned, by portal IRI. `traverse(source, target)` resolves one portal for the pair through `find_portal`, so with a blocked and an open portal between the same two holons it raises `SealedPortalError` when `find_portal` returns the blocked one.

`rollback_traversal` and `dry_run` run through `traverse_portal`. They raise `SealedPortalError` for a portal that was sealed or marked `cga:isTraversable false` after the traversal was recorded.

**Amended by D-0.9.0-7:** `Q.TRAVERSABLE_PORTALS`, `Q.IS_SEALED_PORTAL`, and `Q.IS_ICON_PORTAL` match a portal typed with a subclass of `cga:SealedPortal` or `cga:IconPortal` when a named graph states the subclass chain. `cga:IsTraversableShape` reports a `cga:isTraversable` value that is not an `xsd:boolean` as a Violation. Only the `xsd:boolean` value `false` still blocks a portal.

**Amended by D-0.9.0-9:** `traverse` and `dry_run` choose a direct portal that is neither sealed nor marked `cga:isTraversable false` before they fall back to `find_portal`, so a blocked portal between the pair no longer hides an open one. `find_path` reads `Q.ALL_PORTALS` and removes the portals that are not traversable. It reads the blocked portals with `Q.BLOCKED_AMONG_TEMPLATE`, which lists the portals, when the portals it read, restricted to those serving `capability` when one is given, include at most ten a query can name, and with `Q.BLOCKED_PORTALS` otherwise. The two queries replace `Q.TRAVERSABLE_PORTALS`. Without `include_blocked`, `find_path` reads `Q.ALL_PORTALS` and one blocked-portal query, two queries where it read one. With a `capability` it also reads `Q.PORTALS_SERVING_CAPABILITY`, three queries where it read two. It reads no blocked-portal query when none of the portals it read, restricted to those serving `capability` when one is given, can be named by a query.

**Amended by D-0.9.0-17.**

### D-0.9.0-4 -- A portal names the capability it serves

**Context.** `cga:Capability` states a service with `cga:requiresInput` and `cga:producesOutput`, and a `cga:TransformPortal` carries data between holons. No term linked the two, so a reader of the registry could not tell which portals carry a capability's input, and `find_path` could not be restricted to them (holonic#57).

**Decision.**

- `cga:servesCapability` is an object property with domain `cga:Portal` and range `cga:Capability`. A portal may serve several capabilities, and a capability may be served by several portals. A portal declares it through `add_portal(extra_ttl=...)`, which writes it to the portal's graph and the registry.
- `find_path`, `find_portals_from`, and `iter_portals_from` take `capability`. `find_portals_from` restricts in its SPARQL query, so `limit` and `offset` page within the capability. `find_path` reads the set of serving portals with one SPARQL query and builds its adjacency from those portals only. Both queries read `cga:servesCapability` from a graph that also states the portal's `cga:sourceHolon` and `cga:targetHolon`, so a copy of the triple in another graph does not make the portal serve the capability.
- `cga:ServesCapabilityShape` targets the subjects of `cga:servesCapability`. A non-IRI value is a Violation. A value not typed `cga:Capability` in the validated graph is a Warning, because a capability may be typed in a holon's interior rather than in the registry.
- `cga:requiresInput` keeps its unspecified range.

Specified as R4.6.

**Alternatives considered.** (a) Link from the capability's input instead, by giving `cga:requiresInput` a node (input holon, query, contributed shape) that points at the portal; deferred because it changes the meaning of an existing property, and `cga:servesCapability` does not preclude it. (b) Target `cga:Portal` in the shape; rejected because a registry holds portals typed only by their subclass and has no `rdfs:subClassOf` triples, so `sh:targetClass cga:Portal` selects none of them. (c) A Violation for an untyped capability; rejected because registry validation would then fail for every capability declared in a holon's interior.

**Implications.** The term is an addition to the graph contract; no emitted triple changes for a portal that does not declare it.

**Amended by D-0.9.0-10:** `add_portal` takes `capabilities` and refuses a `cga:servesCapability` value that is not an IRI before it writes, as `add_portal_template` does. `find_path` keeps an edge only when the declaration of that source and target serves the capability, and `add_portal` refuses a portal IRI that a graph already declares between other holons.

### D-0.9.0-5 -- A portal template is traversed into a target bound per call

**Context.** A portal names its source and target, and `add_portal` writes it to the source holon's boundary graph. A consumer that creates a working holon per run (zwelz3/weft decision 0010) therefore writes a portal into the boundary graph of each source holon a run reads and removes it afterwards. Two concurrent runs against one store see each other's portals, and a run that fails before cleanup leaves its portals behind (holonic#60).

**Decision.**

- `cga:TraversalSpecification`, a subclass of `prov:Plan`, names a source holon and prescribes how data leaves it. `cga:Portal` becomes its subclass, with the target bound at declaration. The new `cga:PortalTemplate` is its other subclass, with the target bound per traversal. A template is not a `cga:Portal`, so `cga:PortalShape` does not require a target of it.
- `cga:sourceHolon` and `cga:servesCapability` take the domain `cga:TraversalSpecification`. `cga:constructQuery` takes the union of `cga:TraversalSpecification` and `cga:ProjectionPipelineStep` as its domain, because pipeline steps already carry it. `cga:sourceLayer`, which `traverse_portal` read without a declaration, is declared with domain `cga:TraversalSpecification` and no range, because its value `cga:DatasetRole` names no layer of the source.
- `add_portal_template` writes the template to the boundary graph of a holon the caller names (the holon that offers the capability) and mirrors it into the registry, as `add_portal` does. A capability's templates are found by `?t cga:servesCapability ?c ; a cga:PortalTemplate`; no property is added to `cga:Capability`, and `cga:requiresInput` is unchanged.
- `traverse_template(template, target)` runs the template's CONSTRUCT through the scoping `traverse_portal` uses, then the steps `traverse` runs after its CONSTRUCT: hash comparison, injection, layer registration, validation, fail-closed rollback, the projection hash, provenance, and the traversal hooks. Both methods share one private helper for those steps. Nothing is written to the source holon's graphs.
- Every portal discovery template and both `find_path` adjacency templates exclude a resource typed `cga:PortalTemplate`, so a template that wrongly carries `cga:targetHolon` is still not returned. `cga:PortalTemplateShape` reports that template, a template without `cga:constructQuery`, and a template without exactly one `cga:sourceHolon` IRI as Violations. It also reports a `cga:sourceLayer` that is not an IRI, is not one of `cga:ProjectionRole`, `cga:InteriorRole`, and `cga:DatasetRole`, or has more than one value as a Violation. It targets `cga:PortalTemplate` by class, which selects templates because `add_portal_template` asserts that class directly.
- A traversal activity records `prov:used` the specification alongside the source holon, and `prov:qualifiedAssociation` to a `prov:Association` with `prov:agent` the agent and `prov:hadPlan` the specification. `prov:wasAssociatedWith` stays. The association is minted as `urn:prov:association:<id>`, with the activity's `<id>`, rather than as a blank node: holonic's provenance contains no blank nodes, and a minted IRI survives export and a later `DELETE DATA`.
- `rollback_traversal` selects the specification as the activity's `prov:used` value that declares `cga:sourceHolon` in some graph. A registry carries no `rdfs:subClassOf` triples, so a portal typed `cga:TransformPortal` is not found by `a cga:TraversalSpecification`, while every specification declares `cga:sourceHolon`. An activity names a specification when it has a `prov:qualifiedAssociation` with a `prov:hadPlan`, or a `prov:used` value other than the source holon its target `prov:wasDerivedFrom`. An activity that names none was recorded before 0.9.0 and falls back to the direct portal from its source to its target. An activity that names a specification no graph declares with `cga:sourceHolon`, because the portal or template was removed, raises `ValueError` and removes nothing, since the direct portal between the pair is not the specification the activity followed. `get_activity` and `last_traversal` prefer the `prov:used` value the target `prov:wasDerivedFrom`, which is how `COLLECT_TRAVERSALS` already paired source and target.

Specified in R4.7 and R5.5, with R4.6 and R9.34 amended.

**Alternatives considered.** (a) Make `cga:PortalTemplate` a subclass of `cga:Portal`; rejected because `cga:PortalShape` requires a `cga:targetHolon` and every portal reader would need to exclude the subclass. (b) Write a transient portal into the source boundary inside `traverse_template` and remove it after; rejected because that is the residue and interference the issue describes. (c) Copy `<specification> a cga:TraversalSpecification` into the context graph so rollback selects by type within one graph; rejected because it duplicates a registry assertion into every context graph, and `remove_portal` deletes a portal's subject triples from every graph, which would erase the copy. (d) Locate the specification through `prov:hadPlan`; rejected as the rollback anchor because PROV-O requires an agent on the association, while `prov:used` holds for any activity. (e) A blank-node association; rejected for the reasons above.

**Upper-ontology alignment.** OQ10 places upper-ontology alignment in optional modules, and no alignment module exists in `src/holonic/ontology/`, so `cga.ttl` gains no BFO or CCO term. The intended mapping for that module is: `cga:TraversalSpecification` as a subclass of the CCO class labeled "Directive Information Content Entity"; a traversal activity as a BFO "process"; and the specification related to the activity by the CCO property labeled "prescribes". The IRIs are to be verified against the CCO and BFO releases the module pins.

**Implications.** Each change to the graph contract adds a triple or widens a declaration:

- A portal written by `add_portal` keeps every class it inferred before, since `cga:targetHolon` keeps the domain `cga:Portal`, and gains `cga:TraversalSpecification` and `prov:Plan`. One inference is removed: a resource carrying `cga:constructQuery` is no longer inferred to be a `cga:TransformPortal`. That inference was false for pipeline steps and for icon or sealed portals carrying a query, and no library operation applies RDFS inference to the registry.
- A SPARQL reader outside holonic that selects `?activity prov:used ?source` for a traversal now receives two rows per activity recorded from 0.9.0, one of them the specification. `MIGRATION.md` gives the join that selects the source.
- `cga:PortalTemplateShape` requires at least one `cga:constructQuery`, and `traverse_template` runs the first the store returns, as `traverse_portal` does for a portal.
- `remove_holon` removes a template whose `cga:sourceHolon` is the removed holon, through the same query that removes its portals. A template declared in the removed holon's boundary graph with another source keeps its registry mirror; `remove_portal_template` removes it. Such a template stays discoverable and traversable after the holon whose boundary graph holds it is removed.
- `traverse_portal` raises `ValueError` for a resource that any graph types `cga:PortalTemplate`, and `remove_portal` returns `False` for it. This is the rule by which portal discovery excludes a template. `remove_portal_template` returns `False` for a resource that no graph types `cga:PortalTemplate`.
- `traverse_template` does not read `cga:isTraversable`, `cga:SealedPortal`, or `cga:IconPortal` declared on a template, so a template carrying any of them is traversed and injects.
- `traverse_template` does not require the target to be a registered holon. For an unregistered target IRI it injects into `<target>/interior` and registers that graph with `cga:hasInterior`.

**Amended by D-0.9.0-10:** `traverse_template` and `traverse_portal` run the smallest CONSTRUCT query a specification states, not the first the store returns.

**Amended by D-0.9.0-12:** The activity keeps both `prov:used` values (holonic#75). The specification is the `prov:used` value that the activity's `prov:qualifiedAssociation` names with `prov:hadPlan`, and the source holon is the one its target `prov:wasDerivedFrom`. `docs/source/api.md` gives the query that applies both rules, and `MIGRATION.md` gives one pattern for each rule and refers to `api.md` for the query.

**Amended by D-0.9.0-18:** With `fail_on_breach=True` the shared steps run in the order hash comparison, layer registration, validation, injection, with no rollback.

### D-0.9.0-6 -- `remove_holon` keeps a layer graph only for a registered holon

**Context.** Since holonic#59, `remove_holon` keeps a layer graph that another holon also registers, and removes only the removed holon's binding to it. The rules had no record. A review at `4550710` found three gaps (holonic#68). The sharing check, `Q.LAYER_GRAPH_REGISTERED_ELSEWHERE`, matched a binding triple of any subject in any graph. A binding stated in a third holon's interior, or in the layer graph itself, therefore kept the graph and its registry typing after every holon that registered it was removed. Where the stray binding sat in one of the removed holon's own layer graphs, the outcome depended on the order in which the layers were deleted. A kept boundary also kept the policy triples whose subject is the removed holon, such as `cga:permitsType`, and a holon recreated under the same IRI inherited them. `remove_holon` collected only the four role predicates, so a graph bound with `cga:hasLayer` stayed after its holon was removed.

**Decision.**

- **Keep-if-shared rule.** `remove_holon` deletes a layer graph only when no other holon registers it. Another holon registers a graph when a binding triple (`cga:hasInterior`, `cga:hasBoundary`, `cga:hasProjection`, `cga:hasContext`, or `cga:hasLayer`) with that holon as subject and the graph as object is stated in a named graph the call does not delete, and the registry types that subject `cga:Holon`. Otherwise the graph keeps its contents, its `cga:HolonicGraph` typing, and its metadata, and the removed holon's binding to it is deleted. `remove_holon` applies the rule to every layer graph of the holon before it deletes any of them.
- **Bindings in deleted graphs.** A binding triple stated in a layer graph the call deletes keeps no graph (holonic#84). The kept graphs are the largest set of the holon's layer graphs of which each is registered by a binding stated outside the holon's layer graphs or in a graph of the set. `remove_holon` computes the set by asking the sharing question of every layer graph, then asking it again of the kept graphs with the bindings in the deleted ones ignored, until no kept graph is dropped. Layer graphs whose bindings register one another are therefore kept, and the result does not depend on the order of the layer graphs. The first pass is one ASK per layer graph. Each repetition is one SELECT query that returns which of the kept graphs are still bound, and it runs only when the call both keeps and deletes a graph. Each repetition but the last drops at least one kept graph and leaves at least one, so a call whose first pass keeps m graphs issues at most m repetitions. A repetition runs only when the first pass keeps at most n-1 of the holon's n layer graphs, so deciding which graphs to keep issues at most n-1 repetitions and at most 2n-1 sharing queries. The bound is reached when each of the n layer graphs is bound only by a binding stated in the next and the last is bound by nothing, because each repetition then drops one graph. A repetition's text names the graphs it asks about, so `RdflibBackend` parses each repetition, and a call parses at most n-1 such texts. With `metadata_updates="eager"`, the metadata refresh at the end of the call asks `Q.LAYER_GRAPH_REGISTERED_ELSEWHERE` again for each graph the call touched that no longer exists, so a whole call can issue more sharing queries than 2n-1.
- **Scope of the sharing ASK.** `Q.LAYER_GRAPH_REGISTERED_ELSEWHERE` requires the binding's subject to be typed `cga:Holon` in the registry graph. The registry IRI is passed as the binding `registry`, as the holon and graph IRIs are. `Q.LAYER_GRAPHS_REGISTERED_OUTSIDE_GRAPHS_TEMPLATE`, which the repetitions run, takes no bindings: the registry and holon IRIs and the ignored graphs are written into its text, and the kept graphs into a `VALUES` block, because `FusekiBackend` substitutes a binding for every occurrence of its variable name in the text, including one inside a written IRI such as `<http://example.org/data?graph=a>`. The binding triple itself is read in every named graph, because the layer reads that validation uses (`Q.GET_HOLON_BOUNDARIES`, `Q.GET_HOLON_INTERIORS`, and the others) read bindings in every named graph.
- **Role rule.** On a kept graph, a `cga:graphRole` value that layer registration writes (`cga:InteriorRole`, `cga:BoundaryRole`, `cga:ProjectionRole`, `cga:ContextRole`) is removed when no other holon registers the graph under the predicate of that role. The check uses the same scope as the sharing ASK: `remove_holon` deletes the graphs it does not keep before it applies the rule, so a binding stated in a deleted graph backs no role. Any other `cga:graphRole` value is kept.
- **Statements about the removed holon.** From each layer graph that is kept, `remove_holon` deletes every triple whose subject is the removed holon and whose predicate is not in the PROV-O namespace, `http://www.w3.org/ns/prov#`. It keeps the triples whose predicate is in that namespace, such as `<holon> prov:wasDerivedFrom <source>`, which a traversal into the holon writes to its context graph. The predicate alone decides, so `<holon> rdf:type prov:Entity` is deleted. A traversal writes two triples whose subject is its target, `prov:wasDerivedFrom` and `cga:lastProjectionHash`, and `collect_audit_trail` and `derivation_chain` read only the first. `<holon> cga:lastProjectionHash` is deleted, so the first traversal into a holon later added under the removed IRI injects. With `metadata_updates="eager"`, the metadata of each kept graph that lost a triple is refreshed after the removal. `remove_layer` applies the same rule to a graph it keeps (D-0.9.0-11).
- **`cga:hasLayer`.** `remove_holon` collects `cga:hasLayer` bindings with the four role predicates, and applies the same rules to them.
- **Existence check.** The existence check keeps `SELECT COUNT`. D-0.4.2-3 is amended to state that `backend.ask()` is part of the store contract.
- **Provenance.** `remove_holon` deletes the activities in the removed holon's own context graph when no other holon registers it, and keeps the removed holon's PROV-O statements in a context graph that another holon registers. D-0.4.2-2 is amended to state the deletion as an exception to its rationale.

Specified in R9.20.

**Alternatives considered.** (a) Read the binding triple only in the registry; rejected because a registered holon whose binding sits in another graph validates against that graph, and removing a different holon would delete it. (b) Leave the scope unrestricted and document it, as holonic#59 did; rejected because one stray triple then keeps a graph permanently, and the outcome depended on deletion order. (c) Delete only the policy predicates `cga:permitsType` and `cga:untargetedTypeSeverity` from a kept graph; rejected because any statement about a holon in its boundary acts as that holon's policy, and a list of predicates misses terms added later. (d) Also delete triples with the removed holon as object from a kept graph; rejected because those triples state facts about other resources, and D-0.4.2-2 keeps references to a removed holon. (e) Ignore a binding stated in any layer graph of the removed holon, kept or deleted; rejected because a binding in a kept graph survives the call, and the holon it binds still reads the graph as its layer. (f) Keep the smallest set instead, so layer graphs whose bindings register only one another are deleted. The smallest set is also a fixed point: it deletes those graphs together with the bindings they state, so it leaves no graph bound by nothing. Rejected because each of those bindings survives when the set is kept. The graphs that only the largest set keeps are the ones that outlive their binders: the bindings that keep them are stated outside the registry, `remove_holon` collects a holon's layer graphs from the registry only, and `remove_layer` raises `ValueError` for a binding stated outside the registry, so removing the holons that bind them deletes neither the graphs nor their typing and metadata. (g) Delete every triple whose subject is the removed holon from a kept graph, PROV-O triples included, as this record decided until 2026-12-06. A holon later added under the removed IRI then inherits no `prov:wasDerivedFrom`, and `derivation_chain` reports none of the removed holon's sources. Rejected because it drops traversals into the removed holon from the audit trail: `Q.COLLECT_TRAVERSALS` reports a traversal only when the activity's graph also states `?target prov:wasDerivedFrom ?source`, so `collect_audit_trail` stopped reporting a traversal that a shared context graph records, although the activity's own triples stayed. (h) Keep `<holon> cga:lastProjectionHash` with the PROV-O triples; rejected because `_stored_projection_hash` reads it from `<target>/context`, so the first traversal into a holon later added under the removed IRI would skip injection when the projection is unchanged.

**Implications.**

- A kept interior or projection graph that states facts about the removed holon's IRI as a domain resource loses those triples.
- A binding triple whose subject is not a registered holon keeps no graph. A binding of the removed holon stated outside the registry, such as in a third holon's interior, is not deleted. When no other holon registers the graph, the binding names a deleted graph. When another holon keeps the graph, a holon later added under the removed IRI reads the binding: `get_holon` lists the graph among its layers, and `validate_membrane` validates the new holon against the shapes the graph holds.
- A registered holon whose binding to a graph is stated only in one of the removed holon's deleted layer graphs loses the graph, which is deleted with its typing and metadata. Before holonic#84 the graph was kept and left bound by nothing, so no later `remove_layer` or `remove_holon` call could remove it.
- Provenance activities stored in the removed holon's own context graph are deleted with it. A traversal activity is written to the target's context graph, so removing a holon deletes the record of every traversal into it. Activities in other holons' graphs that reference the removed holon are kept, as D-0.4.2-2 states.
- A context graph that another holon also registers is kept with the removed holon's PROV-O triples. After a traversal from `urn:holon:src` into `urn:holon:dst`, `add_context("urn:holon:peer", "", graph_iri="urn:holon:dst/context")`, and `remove_holon("urn:holon:dst")`, the kept graph still holds the activity's triples and `<urn:holon:dst> prov:wasDerivedFrom <urn:holon:src>`, and no longer holds `<urn:holon:dst> cga:lastProjectionHash`. `collect_audit_trail().traversals` holds the traversal before and after the removal. D-0.4.2-2 treats provenance as immutable history; its amendment states the deletion of the removed holon's own context graph as an exception.
- A holon later added under the removed IRI inherits the removed holon's PROV-O triples in every kept graph. After the removal above and `add_holon("urn:holon:dst", ...)`, `derivation_chain("urn:holon:dst")` returns `["urn:holon:src"]`, the removed holon's source, as the new holon's own. A policy is not inherited, because `cga:permitsType` and every other triple outside the PROV-O namespace are deleted.

**Amended on 2026-12-06:** The maintainer chose the alternative this record first listed as (g): `remove_holon` keeps the removed holon's PROV-O triples in a kept layer graph, so `collect_audit_trail` keeps reporting a traversal into the removed holon that a shared context graph records. The record above states the rule. Its first choice, deleting every triple whose subject is the removed holon, is now alternative (g), and the inheritance by a holon later added under the removed IRI is stated under Implications. The maintainer extended the rule to `remove_layer` on the same date (D-0.9.0-11).

### D-0.9.0-7 -- Sealed and icon portals are matched through their subclasses

**Context.** D-0.9.0-3 matched `cga:SealedPortal` and `cga:IconPortal` by the exact `rdf:type`, and D-0.4.2-5 invites portal subclasses in a downstream namespace. A portal typed with a subclass of `cga:SealedPortal` was returned by `find_path` and traversed by `traverse`. The registry's SHACL treated the same portal as sealed, because `sh:targetClass` follows `rdfs:subClassOf*` in the data graph. A portal typed with a subclass of `cga:IconPortal` raised `ValueError` for its missing CONSTRUCT query. Only the `xsd:boolean` value `false` of `cga:isTraversable` blocked a portal, and no shape constrained the datatype (holonic#71).

**Decision.**

- `Q.TRAVERSABLE_PORTALS` and `Q.IS_SEALED_PORTAL` match a portal with a type `?t` such that `?t rdfs:subClassOf* cga:SealedPortal`. `Q.IS_ICON_PORTAL` matches `?t rdfs:subClassOf* cga:IconPortal`. The path has length zero for the exact class, so a portal typed `cga:SealedPortal` or `cga:IconPortal` matches as before.
- The type triple is read from any named graph, as the queries already read declarations. The subclass axioms are read from any named graph. The whole chain from the portal's type to `cga:SealedPortal` or `cga:IconPortal` is matched within one graph, because a property path inside `GRAPH` is evaluated against one graph.
- A subclass is recognized only when its `rdfs:subClassOf` axiom is in a graph the query reads. A type whose chain no named graph states is treated as an ordinary portal type. The store needs no inference regime.
- `Q.IS_SEALED_PORTAL` and `Q.IS_ICON_PORTAL` bind the path's start to a type of the portal under test. On rdflib the store then follows `rdfs:subClassOf` from that portal's types and does not enumerate the classes of the store; SPARQL 1.1 leaves the evaluation order to the engine, and Jena's order is not measured.
- `Q.TRAVERSABLE_PORTALS` selects the distinct subclasses of `cga:SealedPortal` once, following `rdfs:subClassOf` down from `cga:SealedPortal`, and removes the portals typed with one of them through `MINUS`. Its `cga:isTraversable false` and `cga:PortalTemplate` conditions also use `MINUS`, with the same meaning as the `FILTER NOT EXISTS` they replace, because each `MINUS` pattern shares only `?portal` with the outer pattern.
- `Q.IS_CLOSED_PORTAL` is unchanged.
- `cga:IsTraversableShape` targets the subjects of `cga:isTraversable` and reports a value that is not an `xsd:boolean` as a Violation.

Specified in R4.5 and R9.24.

**Alternatives considered.** (a) Require an RDFS inference regime on the store; rejected because rdflib's in-memory store and a default Fuseki dataset provide none, so the result would depend on the deployment. (b) Write the superclass types onto the portal in `add_portal`; rejected because an axiom stated after the portal would not reach it, and every portal would gain triples in the graph contract. (c) An exact-type pattern and an `rdfs:subClassOf+` pattern joined by `UNION`, as the review proposed; rejected in favor of `rdfs:subClassOf*`, which expresses both in one pattern. (d) Follow a chain whose axioms are stated in different graphs; rejected because SPARQL 1.1 has no portable form for a path over the union of the named graphs, and the default graph holds that union in some store configurations and not in others. (e) Keep the conditions of `Q.TRAVERSABLE_PORTALS` in `FILTER NOT EXISTS`; rejected because rdflib evaluates that pattern again for each candidate portal, while it evaluates a `MINUS` pattern once. (f) Also block on the plain literal `"false"` or the integer `0`; rejected because the shape reports such a value, and a query that accepted several spellings would read values the range of `cga:isTraversable` excludes.

**Rationale.** Matching subclasses fails closed: a portal the data declares sealed is not traversed. The traversal queries and `cga-shapes.ttl` then select the same portals from the same data. Property paths keep the behavior identical on every store that implements SPARQL 1.1.

**Implications.**

- A portal typed with a subclass of `cga:SealedPortal` is excluded from `find_path` and raises `SealedPortalError` from `traverse` and `traverse_portal`, where it was traversed before. A portal typed with a subclass of `cga:IconPortal` yields an empty projection where it raised `ValueError`.
- A chain to `cga:SealedPortal` stated in any named graph seals every portal of that type, including a chain stated in a holon's interior. This follows D-0.9.0-3, which reads `cga:SealedPortal` itself from any graph. A stray type triple changed one portal; a stray axiom changes every portal of a class.
- A chain to `cga:IconPortal` stated in any named graph does the same silently: every portal of that type then yields an empty projection from `traverse` and `traverse_portal`, with no error, while `find_path` still crosses it. A holon interior receives such an axiom from any traversal whose CONSTRUCT copies a graph that states it. Whether axioms are read only from the registry and the ontology graphs is open.
- The queries and the registry's SHACL agree when the validated graph holds the subclass axioms. SHACL reads only the validated graph, so a registry validated without the axioms does not report a subclass instance as sealed, while the queries still block it.
- On rdflib, `Q.TRAVERSABLE_PORTALS` iterates the named graphs once per condition and once per subclass of `cga:SealedPortal` rather than once per candidate portal, so it costs less than the exact-type form it replaces. `Q.IS_SEALED_PORTAL` and `Q.IS_ICON_PORTAL` iterate them once for the portal's types and once more for each type.
- The library does not run `cga:IsTraversableShape`. It applies when a caller validates the registry against `cga-shapes.ttl`, as `cga:ServesCapabilityShape` does.

**Amended by D-0.9.0-9:** `Q.BLOCKED_PORTALS` replaces `Q.TRAVERSABLE_PORTALS`. It selects the sealed and the closed portals under the conditions above, joined by `UNION`, and groups the subclasses of `cga:SealedPortal` where this record selects them `DISTINCT`. The statement on the cost of `Q.TRAVERSABLE_PORTALS` above does not hold: rdflib tests each row of the outer pattern against each row of a `MINUS` pattern, so the query cost the number of portals times the number of blocked portals, and alternative (e) rests on the same mistake. D-0.9.0-9 states the measured costs.

**Amended by D-0.9.0-13:** `add_portal`, `bulk_load`, and `add_portal_template` raise `ValueError` when their Turtle states a `cga:isTraversable` value that is not an `xsd:boolean` with a valid lexical form. `add_portal` and `add_portal_template` then write nothing; `bulk_load` does not write the refused portal or the items after it, and the holons and earlier portals of the call stay written (holonic#98). Traversal no longer reads `cga:isTraversable` as this record states. A portal or template is blocked when any graph states for it a `cga:isTraversable` value other than the `xsd:boolean` `true`, so the reading that only the `xsd:boolean` `false` blocks no longer holds, and alternative (f) is superseded: the plain literal `"false"`, the integer `0`, and every other value outside the range of `cga:isTraversable` now block. `Q.IS_CLOSED_PORTAL` changes with `Q.BLOCKED_PORTALS`, so the statement that it is unchanged no longer holds. `cga:IsTraversableShape` still reports such a value at Violation.

**Amended by D-0.9.0-17.**

### D-0.9.0-8 -- A portal template holds one query, honors blocking declarations, and is removed with the holon that offers it

**Context.** A review of the templates of D-0.9.0-5 at `4550710` found five gaps (holonic#69). `cga:PortalTemplateShape` allowed several `cga:constructQuery` values, and `add_portal_template` appended to an existing template, so declaring a template a second time left two queries and two `cga:sourceLayer` values, and the query `traverse_template` ran depended on store order. `traverse_template` injected through a template typed `cga:SealedPortal` or `cga:IconPortal` or marked `cga:isTraversable false`, and a template also typed `cga:TransformPortal` conformed. `COUNT_PORTALS` and the two portal walks of scope resolution counted a template that carried `cga:targetHolon`. `cga:PortalSourceExistsShape` did not check a template's source. Nothing in the registry linked a template to the holon that offers it, so removing that holon left the template discoverable and traversable.

**Decision.**

- `cga:PortalTemplateShape` requires exactly one `cga:constructQuery`. Its `cga:sourceLayer` constraint already allowed at most one value. `add_portal_template` raises `ValueError` and writes nothing when any graph types the IRI `cga:PortalTemplate`. A caller changes a template by removing it with `remove_portal_template` and declaring it again.
- `add_portal_template` raises `ValueError` and writes nothing when any graph states the IRI with `cga:sourceHolon` and `cga:targetHolon`, the pattern by which `find_path` and `COUNT_PORTALS` recognize a portal. `add_portal` raises `ValueError` and writes nothing when any graph types the IRI `cga:PortalTemplate`. Each check is an ASK over every named graph, as the duplicate check is.
- `traverse_template` asks `Q.IS_SEALED_PORTAL`, `Q.IS_CLOSED_PORTAL`, and `Q.IS_ICON_PORTAL` of the template before it runs the query, the same queries `traverse_portal` asks of a portal, so each declaration counts in any graph. A sealed template raises `SealedPortalError`. A template marked `cga:isTraversable false` raises `SealedPortalError` with `declared_not_traversable` True. A template typed `cga:IconPortal` raises `ValueError`. `cga:isTraversable` takes the domain `cga:TraversalSpecification`, since it now suspends a template.
- `SealedPortalError` takes a keyword `template`, False by default. With it True the message names a portal template, and for a sealed template it says to remove the type that makes it a `cga:SealedPortal`, because reclassifying a template as `cga:TransformPortal` is a Violation of `cga:PortalTemplateShape`. The message for a portal is unchanged.
- `cga.ttl` states `cga:Portal owl:disjointWith cga:PortalTemplate`. `cga:PortalTemplateShape` reports at Violation an `rdf:type` value of a template that is one of `cga:Portal`, `cga:TransformPortal`, `cga:IconPortal`, and `cga:SealedPortal`. The shape lists the four classes, because a registry carries no `rdfs:subClassOf` triples for `sh:class` to follow.
- `COUNT_PORTALS`, `WALK_OUTBOUND_PORTAL_NEIGHBORS_TEMPLATE`, and `WALK_INBOUND_PORTAL_NEIGHBORS_TEMPLATE` exclude a resource that any graph types `cga:PortalTemplate`, as the discovery templates do.
- `cga:PortalSourceExistsShape` targets `cga:PortalTemplate` as well as `cga:Portal`.
- `cga:offersTemplate` is an object property with domain `cga:Holon` and range `cga:PortalTemplate`. `add_portal_template` writes `<holon_iri> cga:offersTemplate <template>` to the registry only, as a registry fact about the holon like its layer bindings. It registers no layer, as `add_portal` registers none.
- `remove_holon` removes every template IRI the registry records the removed holon as offering, and every template named by an IRI whose `cga:sourceHolon` is the removed holon, from every graph that holds the template's triples. When updates are eager, it refreshes the metadata of each of those graphs that still holds a triple or that a registered holon binds as a layer, and deletes the metadata of each other one, which the call has emptied and which no holon registers. `remove_portal_template`, and `remove_holon` for a removed template, delete the registry's `cga:offersTemplate` triples naming it, so a holon that remains offers no removed template.
- `cga:OffersTemplateShape` targets the subjects of `cga:offersTemplate`, as `cga:ServesCapabilityShape` targets those of `cga:servesCapability`, and reports at Violation a value that is not an IRI typed `cga:PortalTemplate`. The class check is a Violation rather than the Warning `cga:ServesCapabilityShape` uses, because `add_portal_template` writes the link and the template's type to the registry together.

Specified in R4.7 and R9.20. This supersedes two implications of D-0.9.0-5: a template declared in a removed holon's boundary graph with another source no longer outlives that holon when the holon offers it, and `traverse_template` reads `cga:isTraversable`, `cga:SealedPortal`, and `cga:IconPortal` on a template.

**Alternatives considered.** (a) Replace an existing template's triples in `add_portal_template`; rejected because a caller that reuses an IRI by mistake would overwrite another declaration without notice, while a removal followed by a declaration states the replacement. (b) Add `ORDER BY` to `Q.GET_PORTAL_QUERY` so one of two queries runs deterministically; rejected because the declaration would still state two queries and the shape would still accept it. (c) Reject `cga:isTraversable` on a template at Violation instead of honoring it; rejected because `false` suspends a template without deleting its declaration, and a traversal that ignores a blocking declaration fails open. (d) Traverse a template typed `cga:IconPortal` to an empty projection, as for an icon portal; rejected because a template exists to run its query, and an empty result would hide a declaration the shape reports. (e) Register the graph `add_portal_template` writes as a `cga:hasBoundary` graph of the offering holon, so that removing the holon deletes the graph and its templates; rejected because a registered boundary that holds no shape makes membrane validation run SHACL where it reported no shapes, which reports the holon's typed interior nodes as untargeted and lets a `fail_on_breach` traversal into the holon breach (D-0.9.0-2). Declaring a template changes nothing about how the offering holon validates. (f) Leave a template in place when its offering holon is removed, and document that `remove_portal_template` removes it; rejected because the template stays discoverable and traversable from a holon that no longer exists, which is the residue the issue reports. (g) Rely only on the treatment of the portals and templates declared in each layer graph `remove_holon` deletes (D-0.9.0-11); rejected as the only rule because a template written to a graph the offering holon does not register would survive, while `cga:offersTemplate` names the offering holon wherever the template is written. (h) Reuse `cga:exposesPortal`; rejected because its range is `cga:Portal`, which is disjoint with `cga:PortalTemplate`. (i) A new `SealedPortalError` subclass for templates; rejected because a keyword keeps every existing `except SealedPortalError` handler and the portal message unchanged.

**Implications.**

- `cga:offersTemplate` is an addition to the graph contract. A template written before it carries no offering link, so removing its offering holon leaves it; `remove_portal_template` removes it.
- A `cga:offersTemplate` triple stated outside the registry is not read. Removing the holon it names removes no template, and removing the template it names leaves the triple in place. `remove_holon` also does not read a `cga:offersTemplate` triple in the registry whose object is a blank node, because it removes a template by its IRI and a blank node's label can equal another template's IRI. It skips an offered IRI that `validate_iri` rejects, such as `<urn:t:a|b>`, and keeps that template, because the removal would splice the IRI into a SPARQL update that fails to parse after other specifications are already removed (holonic#87).
- `add_portal_template` does not check the triples of `extra_ttl`. A second `cga:constructQuery` stated there is written with the template, `traverse_template` runs the query the store returns first, and `cga:PortalTemplateShape` reports the template.
- A portal and a portal template cannot share an IRI through `add_portal` and `add_portal_template`. A declaration on the second resource would make the first a template, which `find_path`, the discovery queries, and `COUNT_PORTALS` exclude, so a working portal would stop being found. A resource written by other means, such as `parse_into`, is not checked at write time; `cga:PortalTemplateShape` reports a template that carries `cga:targetHolon` or a portal type.
- Removing a template's source holon or its offering holon removes the template, so a traversal recorded through it cannot be rolled back afterwards (D-0.9.0-5). Roll back before removing either holon.
- A template declared in a layer graph `remove_holon` deletes, which the removed holon neither offers nor is the source of, loses its triples in that graph with the graph, under D-0.9.0-11. It loses its registry mirror and the registry's `cga:offersTemplate` triples naming it unless one graph other than the registry and the layer graphs the call deletes types it `cga:PortalTemplate` and states its `cga:sourceHolon`, and its triples in every other graph stay. A graph that states its `cga:sourceHolon` with a `cga:targetHolon` and no type keeps neither, because D-0.9.0-11 keeps a mirror the registry types `cga:PortalTemplate` only through the template's own pattern. The three rules together leave no template named by an IRI whose source holon or offering holon `remove_holon` removed, and no registry mirror or offering link of a template whose only declaring graph `remove_holon` deleted.
- Under RDFS inference, a resource carrying `cga:isTraversable` is inferred a `cga:TraversalSpecification`, no longer a `cga:Portal`. No library operation applies RDFS inference to the registry.
- The blocking checks on a template are the portal's queries, so a later change to how those queries match types applies to templates too. A template typed only by a subclass of `cga:Portal` is not reported by the shape, which matches the four classes by IRI; the disjointness axiom covers it for an OWL reasoner.

**Amended by D-0.9.0-12:** `cga:PortalTemplateShape` also reports at Violation a template typed with a class whose `rdfs:subClassOf` chain to `cga:SealedPortal` the validated graph states, which `traverse_template` refuses. A template typed with a subclass of `cga:Portal`, `cga:TransformPortal`, or `cga:IconPortal` is still not reported by `cga:PortalTemplateShape`. Where the validated graph states the chain, `cga:PortalShape` reports a template typed with a subclass of `cga:Portal` at Violation for its missing `cga:targetHolon`, and `cga:IconPortalShape` and `cga:SealedPortalShape` report a template typed with a subclass of their class at Warning for its `cga:constructQuery`. A template marked `cga:isTraversable` with a value other than the `xsd:boolean` `false` is traversed, as a portal is.

**Amended by D-0.9.0-13:** `cga:PortalTemplateShape` also reports at Violation a template typed with a class whose `rdfs:subClassOf` chain to `cga:IconPortal` the validated graph states. A template typed with a subclass of `cga:Portal` or `cga:TransformPortal` is still not reported by it. The implication that `add_portal_template` does not check the triples of `extra_ttl` is out of date. Under D-0.9.0-10 it refuses a `cga:servesCapability` value there that is not an IRI, and a `cga:sourceHolon` or `cga:targetHolon` stated there for another subject that is not one IRI or that a graph already declares with another value, and under D-0.9.0-13 it refuses a `cga:isTraversable` value there that is not an `xsd:boolean`. It still writes a second `cga:constructQuery` stated there with the template. A template marked with any `cga:isTraversable` value other than the `xsd:boolean` `true` is blocked, so the statement of the amendment by D-0.9.0-12 that a template marked with a value other than the `xsd:boolean` `false` is traversed no longer holds.

**Amended by D-0.9.0-17.**

### D-0.9.0-9 -- Traversal chooses an open portal and reads `cga:sourceLayer` by IRI

**Context.** A review at `4550710` found three defects in how a traversal chooses and scopes a portal (holonic#70). `_run_specification` tested whether the `cga:sourceLayer` value contained `DatasetRole`, `InteriorRole`, or `ProjectionRole`, so `<urn:ex:NoDatasetRole>` ran a portal's or template's CONSTRUCT against the whole dataset and read another holon's interior, against R9.35. `traverse` and `dry_run` took the portal `find_portal` returned (`LIMIT 1`, unordered), which can be blocked while an open portal joins the same pair, as the implications of D-0.9.0-3 recorded. `traverse_path` took no `capability`, so a route that `find_path(..., capability=c)` returned could not be traversed under the same restriction.

**Decision.**

- `_run_specification` reads only IRI values of `cga:sourceLayer` and compares them with `cga:DatasetRole`, `cga:InteriorRole`, and `cga:ProjectionRole` as IRIs. Any other value, including a literal that spells one of those IRIs, is treated as no declaration. The CONSTRUCT then reads the source's projections, else its interiors. Templates run through the same method.
- `traverse` and `dry_run` resolve the portal through `PortalRegistry.find_traversable_portal`, which reads every direct portal between the pair with `Q.FIND_PORTALS_DIRECT` and returns the first that is neither sealed nor marked `cga:isTraversable false`. When none is, they fall back to the portal `find_portal` returns, read through `PortalRegistry.find_named_portal`, and `traverse_portal` raises `SealedPortalError` for that portal as before. `find_named_portal` raises `ValueError` when that portal is a blank node, so a traversal never runs the portal named by the IRI that the blank node's identifier spells, which can join two other holons. `rollback_traversal` reads the direct portal for an activity that names no specification through the same method. `find_portal` keeps its behavior, and `Q.FIND_PORTAL_DIRECT` is `Q.FIND_PORTALS_DIRECT` with `LIMIT 1`.
- `traverse_path` takes `capability`, passed to `find_path`, and `unscoped_portals_allowed`, passed to the traversal of each hop.
- `PortalInfo` gains `is_traversable`, default `True`. `find_portals_from`, `iter_portals_from`, `find_portals_to`, `iter_portals_to`, and `find_path` with `include_blocked=True` set it with one query per call. A portal is traversable when a query can name it and the query does not select it as blocked; the difference is computed in Python, and only for rows that name an IRI, so a blank-node row whose identifier spells a traversable IRI is not marked traversable. With a `capability`, `find_path` keeps a row of `Q.ALL_PORTALS` when the row is not a blank node and `Q.PORTALS_SERVING_CAPABILITY`, which selects only IRIs, selects its portal. A blank-node portal serving the capability therefore does not admit the IRI portal spelled as its identifier, and the reverse. A portal whose IRI `validate_iri` rejects is kept when it serves the capability, so `find_path(include_blocked=True)` returns it on a route marked not traversable, as it does without a `capability`. `Q.BLOCKED_PORTALS` selects the blocked portals of the store: the portals typed with a subclass of `cga:SealedPortal`, joined by `UNION` with the portals marked `cga:isTraversable false`. It selects the subclasses once, following `rdfs:subClassOf*` to `cga:SealedPortal` within one graph, and matches the type triple and the `cga:isTraversable false` triple each in any graph, as `Q.IS_SEALED_PORTAL` and `Q.IS_CLOSED_PORTAL` do. It selects only IRIs, so a blocked blank-node portal whose identifier spells an IRI does not block the portal that IRI names. `Q.BLOCKED_AMONG_TEMPLATE` states the same conditions for the portals it lists in a `VALUES ?portal` block inside each pattern, so the store evaluates them only for those portals. A call that returns at most ten portals a query can name lists them, and a call that returns more reads `Q.BLOCKED_PORTALS` (Implications). Neither query has a `cga:PortalTemplate` condition, because every discovery query already excludes a template. Without `include_blocked`, `find_path` reads `Q.ALL_PORTALS` and leaves out of its adjacency every portal that is not traversable. `find_portal` and `find_traversable_portal` examine one or a few portals and use `PortalRegistry.is_traversable`, which runs `Q.IS_SEALED_PORTAL` and `Q.IS_CLOSED_PORTAL`, the queries `traverse_portal` runs before it refuses a portal.
- `add_holon`, `add_portal`, `add_portal_template`, and every other method that calls `validate_iri` reject an IRI containing a character that SPARQL's and Turtle's `IRIREF` exclude, U+0000 to U+0020, `<`, `>`, `"`, `{`, `}`, `|`, `\`, `^`, and the backtick, or a control from U+007F to U+009F. The check rejected only some of them, and it accepted `|`, `^`, and the backtick, so `add_portal` stored a portal that no query could name. `validate_iri` accepts every other character, including characters RFC 3987 excludes from IRIs, such as surrogates, noncharacters, and private-use characters outside a query.
- A portal with such an IRI can still be in a store that another writer filled. Discovery returns it with `is_traversable` false and leaves it out of the `VALUES` block, so the other portals of the call are still returned and marked. `find_path` without `include_blocked` routes around it, and `find_traversable_portal` skips it. `traverse_portal` rejects its IRI with `ValueError`.
- `Q.FIND_PORTALS_FROM`, `Q.FIND_PORTALS_FROM_SERVING`, `Q.FIND_PORTALS_TO`, `Q.FIND_PORTALS_DIRECT`, and `Q.ALL_PORTALS` project `?portalIsBlank`, true when the portal is a blank node, which another writer can store. Discovery reports such a portal with `is_traversable` false, `find_path` without `include_blocked` leaves it out of its adjacency, and `find_traversable_portal` skips it. No query can name a blank node, and `FusekiBackend` returns one as the label Jena gives it in that result only, so the value cannot identify the node in another query. Within one result, a portal is identified by its row value and `?portalIsBlank`: `find_traversable_portal` and `holon_neighborhood` key their rows that way. `Q.FIND_PORTAL_TEMPLATES` and `Q.FIND_PORTAL_TEMPLATES_SERVING` project `?templateIsBlank`, and `find_portal_templates` keys its rows by the template's row value and that flag. `remove_holon` removes only the portals incident to the holon that are IRIs, so a blank-node portal does not remove the portal named by the IRI its identifier spells.
- `Q.ALL_PORTALS` excludes a template with a `MINUS` pattern where it used `FILTER NOT EXISTS`. The pattern shares only `?portal` with the outer pattern, so both forms select the same rows (D-0.9.0-7). rdflib evaluates the `FILTER NOT EXISTS` pattern once per row and the `MINUS` pattern once, and the right operand of the `MINUS` pattern holds only the templates. rdflib then tests each row of the outer pattern against each template, so the `MINUS` form costs the number of portals times the number of templates (Implications).

Specified in R4.5, R5.5, R9.20, R9.24, R9.30, and R9.35.

**Alternatives considered.** (a) Raise `ValueError` for an unrecognized `cga:sourceLayer` value; rejected because a value outside the three IRIs that contained none of the role names already received the default scope, and the default scope is bounded to the source holon. `cga:PortalTemplateShape` reports such a value on a template when the registry is validated. (b) Make `find_portal` prefer a traversable portal; rejected because `find_portal` is discovery, which returns blocked portals as `find_path(include_blocked=True)` does, and `is_traversable` now tells a caller which it got. (c) Compute `is_traversable` inside the discovery SELECT queries with `EXISTS` patterns; rejected because it copies the sealed and closed conditions into every discovery query, where they can drift from the ASK queries `traverse_portal` runs. (d) Run the two ASK queries for each portal a discovery method returns; rejected because a page of N portals then costs up to 2N requests, which on `FusekiBackend` are HTTP round trips. (e) Choose the direct portal with `Q.BLOCKED_AMONG_TEMPLATE`; not taken because few portals join one pair, and the ASK queries are the checks `traverse_portal` applies, so the chosen portal is one it does not refuse. (f) Append a `VALUES ?portal` block after the query that reads every portal; rejected because the trailing block restricts only the rows returned. rdflib evaluates the query's pattern and each `MINUS` pattern over every portal of the store first, so a page of five portals cost as much as a read of every portal. (g) `FILTER NOT EXISTS` conditions that follow `rdfs:subClassOf*` from each listed portal's own types, as `Q.IS_SEALED_PORTAL` does; not taken because rdflib evaluates those patterns once per listed portal, so the cost grows with the page size. For a page of five, that query took 122 ms with 200 other portals and 514 ms with 800, against 54 ms and 233 ms for the listed `MINUS` form that preceded `Q.BLOCKED_AMONG_TEMPLATE` and 246 ms and 2441 ms for the trailing `VALUES` form. (h) Mark a portal whose IRI no query can name, or a blank-node portal, as traversable, or leave it out of the results; rejected because `traverse_portal` refuses it, and leaving it out would shorten a page below its `limit`. (i) Choose the query by whether the call has a `limit`, as `c2a3328` did; rejected because a page has no bound either, and an unpaged call that returns few portals then pays for every portal of the store. On the store of 805 named graphs below, a list of 200 took 6399 ms against 418 ms for `Q.BLOCKED_PORTALS`. (j) Read `Q.BLOCKED_PORTALS` for every call; not taken because a call that returns few portals then pays for every blocked portal of the store. For five portals it took 418 ms against 203 ms listed on the store of 805 named graphs, and 45 ms against 2 ms on the hub of 800. (k) Remove the blocked portals in SPARQL with `MINUS`, as `Q.TRAVERSABLE_PORTALS` did; rejected because rdflib evaluates a `MINUS` pattern by testing each row of the outer pattern against each row of the pattern, so the query cost the number of portals times the number of blocked portals. It took 4280 ms on the store of 805 named graphs and 1931 ms on the hub of 800, against 418 ms and 45 ms for `Q.BLOCKED_PORTALS`. (l) Select the subclasses of `cga:SealedPortal` with `SELECT DISTINCT`, as D-0.9.0-7 did; rejected because rdflib does not join a `DISTINCT` operand pattern by pattern: it evaluates the type pattern with `?sealedType` unbound, which reads every type triple of the store, and joins the results. Written that way, `Q.BLOCKED_PORTALS` took 1268 ms and 93 ms. (m) Recognize a blank node from the form of its row value; rejected because rdflib returns a blank node's identifier and Jena a label such as `b0`, and each has the form of a relative IRI. (n) Choose between `Q.BLOCKED_AMONG_TEMPLATE` and `Q.BLOCKED_PORTALS` by the shape of the store, from the number of named graphs and of blocked portals as well as the number of portals a call returns, in place of a fixed limit; not taken in this decision and left to the maintainer. The fixed limit loses on the store shapes the Implications name.

**Implications.** A call of `find_portals_from`, `iter_portals_from`, `find_portals_to`, `iter_portals_to`, or `find_path` with `include_blocked=True` issues one more SELECT whatever the number of portals it returns, and none when it returns no portal a query can name. `find_path` without `include_blocked` reads `Q.ALL_PORTALS` and one blocked-portal query, two SELECT queries where it read one, and with a `capability` that a portal serves also `Q.PORTALS_SERVING_CAPABILITY`, three where it read two. It reads no blocked-portal query when none of the portals it counts can be named. `TestTraversabilityQueryCount` pins two queries and no ASK for the discovery methods, and which blocked-portal query each call reads with 3, 9, and 12 portals; for `find_path` it pins the counts that the amendment by D-0.9.0-10 below states. `TestCapabilityPortals::test_find_path_reads_three_queries` pins three for `find_path` with a `capability` that a portal serves. `test_a_call_lists_ten_nameable_portals_and_no_more` pins the listed read for ten portals a query can name beside a blank-node portal, and the store-wide read for eleven. `find_portal` issues up to two ASK queries more than before, and `traverse` and `dry_run` two ASK queries more for a pair joined by one open portal.

On rdflib the cost of `Q.BLOCKED_AMONG_TEMPLATE` grows with the number of portals listed and with the number of named graphs in the store, and the cost of `Q.BLOCKED_PORTALS` grows with the number of named graphs and the number of blocked portals. Timed alone on a store of 805 named graphs holding five portals out of `urn:holon:src` and 800 portals each out of its own holon, a third of them sealed and a third closed, `Q.BLOCKED_AMONG_TEMPLATE` took 203, 378, 684, 1231, 3115, and 6399 ms with 5, 10, 20, 40, 100, and 200 portals listed, and `Q.BLOCKED_PORTALS` took 418 ms. On a store of 5 named graphs holding 800 such portals out of one hub, the listed query took 2, 3, 6, 10, 25, and 50 ms, and `Q.BLOCKED_PORTALS` took 45 ms. On the first store both costs grow with the number of named graphs, and the list costs more than a read of every blocked portal from between 10 and 20 portals listed, so a call lists at most ten. On the second store the list stays cheaper up to about 200 portals, and a call there that returns more than ten portals pays up to 45 ms where a list would cost less. `Q.ALL_PORTALS`, which `find_path` reads, took 791 ms on the first store and 397 ms on the second; with the `FILTER NOT EXISTS` it replaces, 41379 ms and 688 ms.

The fixed limit loses on two other store shapes, timed alone at `733e346` with the median of three runs. On a store of 6 named graphs holding 8000 portals, 5360 of them blocked, `Q.BLOCKED_PORTALS` took 292 ms, and with 20000 portals, 13400 of them blocked, 676 ms, while a list of 11 took 3 ms on each. On a store of 2001 named graphs holding 2000 portals, 20 of them blocked, a list took 602 ms with 5 portals and 847 ms with 10, while `Q.BLOCKED_PORTALS` took 161 ms. A call there that returns ten or fewer portals pays up to five times the store-wide read. `FILTER(isIRI(?portal))` in `Q.BLOCKED_PORTALS`, which this decision adds after `733e346`, raises the cost of the store-wide read where it selects many portals. With both forms timed in one process, alternating, with the median of five runs, the read took 370 ms against 287 ms without the filter on the store of 8000 portals, 1086 ms against 801 ms on the store of 20000, 378 ms against 360 ms on the store of 805 named graphs, and 184 ms against 185 ms on the store of 2001 named graphs. A call or a page on the store of 8000 or 20000 portals that returns 11 or more portals therefore pays 370 to 1086 ms for the store-wide read where a list costs 3 ms.

The `MINUS` form of `Q.ALL_PORTALS` costs the number of portals times the number of templates. With 2000 portals and 100 templates in 5 named graphs it took 814 ms against 948 ms for `FILTER NOT EXISTS`. With as many templates as portals in one graph it costs more than `FILTER NOT EXISTS`: 754 ms against 407 ms with 400 of each, and 7569 ms against 1070 ms with 1600 of each. `_console.py` and `client.py` read the same query.

The calls took the following times on one machine shared with other work, with a load average between 4.5 and 9.9. Each head ran in its own process, the three heads in shuffled order in each round. A process timed three calls after one untimed call and took their median, except for `find_portals_to`, which it timed once. Each cell gives the median across 6 rounds, or 5 rounds for `find_portals_to`, and the range across rounds. A "many graphs" store is built as the first store above, and the "one hub" store holds 400 portals out of one hub in 5 named graphs. `3a08ee9` sets no `is_traversable`. `c2a3328` reads `Q.TRAVERSABLE_PORTALS` for a call without a `limit` and for `find_path`, and the listed `MINUS` form for a call with a `limit`. `find_portals_to` is dominated by `Q.FIND_PORTALS_TO`, whose `FILTER NOT EXISTS` rdflib evaluates once per row, at every head.

| Call | Store | `3a08ee9` | `c2a3328` | This decision |
| --- | --- | --- | --- | --- |
| `find_portals_from`, 5 portals | many graphs, 800 other portals | 244 ms (239 to 261) | 3610 ms (3332 to 3944) | 450 ms (437 to 491) |
| `find_portals_from(limit=5)` | many graphs, 800 other portals | 116 ms (109 to 145) | 312 ms (303 to 343) | 315 ms (310 to 341) |
| `find_portals_to`, 801 portals | many graphs, 800 other portals | 45.2 s (38.4 to 48.0) | 46.9 s (40.6 to 61.7) | 46.2 s (40.0 to 57.3) |
| `find_portals_from`, 400 portals | one hub | 352 ms (344 to 421) | 898 ms (855 to 1077) | 439 ms (405 to 482) |
| `find_path` | one hub | 519 ms (511 to 581) | 527 ms (513 to 711) | 204 ms (191 to 239) |

`TestTraversabilityOfAPage` asserts that the store looks up no type or `cga:isTraversable` triple without its subject bound while it evaluates `Q.BLOCKED_AMONG_TEMPLATE` for a page, and no type triple without its type bound while it evaluates `Q.BLOCKED_PORTALS`, which the `SELECT DISTINCT` form of alternative (l) looks up.

Jena's cost was not measured. Its optimizer may evaluate the patterns of `Q.BLOCKED_AMONG_TEMPLATE` in another order; each pattern names the listed portals, so no order reads another portal's conditions.

`is_traversable` therefore has three sources, `Q.BLOCKED_PORTALS`, `Q.BLOCKED_AMONG_TEMPLATE`, and the two ASK queries. They state the same conditions, including the subclass matching of D-0.9.0-7, and D-0.9.0-3 already depends on that agreement between `find_path` and `traverse_portal`. A change to the conditions in one is made in the others. `TestBlockedPortalQueries` compares the three, and the `MINUS` form of `Q.TRAVERSABLE_PORTALS`, on each traversability fixture: blocked routes, sealed subclasses, subclass chains split across graphs, icon portals, templates, portals stated in several graphs, blank-node portals, and IRIs no query can name. `TestPortalQueriesAgreeWithRegistryShapes` compares them with the registry's shapes.

Where two open portals join one pair, `traverse` and `dry_run` use the one with the smaller IRI (D-0.9.0-10).

A specification with several IRI values of `cga:sourceLayer` is scoped by one of them, chosen by store order, as before.

**Amended by D-0.9.0-10:** `Q.FIND_PORTALS_DIRECT` selects the portals between a pair in a subquery ordered by IRI, and `Q.FIND_PORTAL_DIRECT` is its first page of one, so `find_portal` returns the portal with the smallest IRI and `find_traversable_portal` the open portal with the smallest IRI, which `TestDirectTraversalTakesTheSmallestOpenIri` pins for `traverse`. `find_path` reads `Q.PORTAL_CAPABILITIES` on every call, where it read `Q.PORTALS_SERVING_CAPABILITY` only with a `capability`, so each count above for `find_path` without a `capability` gains one SELECT query. Each count above gains one SELECT query, `Q.PORTAL_CLASSES_AMONG_TEMPLATE`, when a portal the call returns, or for `traverse` and `dry_run` the portal they run, has more than one type other than `cga:Portal`. `TestDirectTraversalClassifiesOnlyItsPortal` pins that `traverse` and `dry_run` read none beside a sealed portal with two types.

**Amended by D-0.9.0-17.**

### D-0.9.0-10 -- A capability is checked on write and matched per declaration

Amends D-0.9.0-4, D-0.9.0-5, and D-0.9.0-9.

**Context.** A review of holonic#57 found three gaps (holonic#72). `add_portal(extra_ttl=...)` wrote a literal `cga:servesCapability` value, which no capability filter matched afterwards, and the library never runs `cga:ServesCapabilityShape`. `find_path` filtered its adjacency by portal IRI, so a portal declared in two graphs with different targets crossed both edges when only one declaration served the capability. `PortalInfo` did not carry the capabilities, and `find_portals_from` applied `limit` and `offset` to query rows, so a portal with two types took two places in a page. A review of the first fix found that `add_portal` mirrors every declaration into the registry graph, so two calls declaring one portal IRI between different pairs put both pairs and every capability of either call into one graph, where per-declaration matching cannot separate them. The same review found that `portal_type` could be a class other than a portal class, such as `owl:NamedIndividual`, and that traversal ran the first CONSTRUCT query the store returned while `PortalInfo.construct_query` reported the smallest.

**Decision.**

- `add_portal` takes `capabilities`, an iterable of IRIs, as `add_portal_template` does. Both raise `TypeError` for a single string and `ValueError` for an rdflib `Literal` or `BNode` among the capabilities. Both parse the Turtle they are about to write and raise `ValueError` when a `cga:servesCapability` value in it is not an IRI, which covers `extra_ttl`. Nothing is written when a check fails.
- `add_portal` raises `ValueError` and writes nothing when a graph already declares the portal IRI with a `cga:sourceHolon` or `cga:targetHolon` other than the ones passed, or when the Turtle it is about to write, which includes `extra_ttl`, states the portal IRI with another one. `add_portal` and `add_portal_template` also raise `ValueError` and write nothing when that Turtle states, for another subject, more than one `cga:sourceHolon` or `cga:targetHolon`, one that is not an IRI, or one other than a graph already declares for that subject, so `extra_ttl` cannot give another portal a second pair. The parse that checks the capabilities checks the Turtle, and `Q.DECLARED_WITH_ANOTHER_ENDPOINT`, one ASK query for each endpoint the Turtle states for a subject IRI other than the template `add_portal_template` declares, checks every graph before the write. It replaces `Q.DECLARED_WITH_OTHER_ENDPOINTS`, which checked the portal IRI alone. `add_portal` refuses an IRI that a graph types `cga:PortalTemplate` before this check (D-0.9.0-8), so a template's `cga:sourceHolon` never reaches it. A second call with the same source and target is accepted and adds its triples to the existing declaration, as before. One portal IRI written by `add_portal` or `add_portal_template` therefore names one source and target. The per-declaration matching below decides only for declarations that neither method wrote. The maintainer chose the refusal on 2026-12-04.
- `find_path` reads `Q.PORTAL_CAPABILITIES`, one row per portal, source, target, and capability IRI stated together in one graph. It keeps an adjacency edge only when the row for that portal, source, and target serves the capability. `Q.PORTALS_SERVING_CAPABILITY`, which selected portal IRIs, is removed.
- `PortalInfo.capabilities` holds the sorted capability IRIs a portal declares between the source and target it names. Every method that returns a `PortalInfo` fills it, and a literal value is not listed.
- `Q.FIND_PORTALS_FROM`, `Q.FIND_PORTALS_FROM_SERVING`, `Q.FIND_PORTALS_TO`, and `Q.FIND_PORTAL_DIRECT` select portals in a subquery, which carries the ordering by IRI and any `LIMIT` and `OFFSET`. The subquery orders by `isBlank(?portal)` before `?portal`, because SPARQL orders every blank node before every IRI, so every blank-node portal comes after every IRI portal. The outer pattern reads the details and capabilities, and the library folds its rows into one `PortalInfo` per portal and endpoint and sorts the result in the same order, blank-node portals after IRI portals and each by portal, source, and target, because SPARQL does not carry a subquery's order to the outer rows. A blank-node portal folds apart from an IRI spelled the same and gets `is_traversable` false, as D-0.9.0-9 requires.
- `portal_type` is the smallest type IRI, other than `cga:Portal`, for which one named graph states an `rdfs:subClassOf` chain to `cga:Portal`, matched within one graph as D-0.9.0-7 matches `cga:SealedPortal`. When no type has such a chain, it is the smallest type IRI other than `cga:Portal`. A portal typed only `cga:Portal` has `portal_type` None, as in released versions, whose discovery queries never select `cga:Portal`. The chains are read with `Q.PORTAL_CLASSES_AMONG_TEMPLATE`, and only when a call returns a portal with more than one type other than `cga:Portal`, because the rule picks a lone type either way. `find_path` reads every portal of the store but classifies only the types of the portals on the path it returns, and `find_traversable_portal`, which `traverse` and `dry_run` use, reads every portal between the pair but classifies only the portal it returns.
- Where a portal has several labels or CONSTRUCT queries, `label` and `construct_query` are the smallest, so the result does not depend on the store's row order. `Q.GET_PORTAL_QUERY` returns every CONSTRUCT query of a portal or template, and `traverse_portal`, and through it `traverse` and `dry_run`, and `traverse_template` run the smallest, which is the query `construct_query` reports.

Specified in R4.2 and R4.6.

**Alternatives considered.** (a) Run `cga:ServesCapabilityShape` with pyshacl on each write; rejected because its Violation constraint is a node-kind check that a parse of the written Turtle performs without the shapes graph, and its Warning constraint depends on graphs the write does not touch. (b) Name the parameter `serves_capability`, as the issue proposed; rejected because `add_portal_template` already takes `capabilities` for the same property. (c) Keep `Q.PORTALS_SERVING_CAPABILITY` and select `?portal ?source ?target` in it, as the issue proposed; rejected because `find_path` needs every edge's capabilities to fill `PortalInfo.capabilities`, and a second query for the filter would read a subset of the same rows. (d) Fold all rows in Python and slice the list for `limit` and `offset`; rejected because the store would send the rows of every portal of the holon for each page, over HTTP on `FusekiBackend`, where the subquery sends the rows of the page. On rdflib the chosen query still evaluates every portal of the holon, as the Implications state. (e) Stop mirroring `cga:servesCapability` into the registry; not taken, because the type, label, and query triples of two pairs would still mix in the registry, and the maintainer chose the refusal. (f) State in R4.6 that per-declaration matching does not hold for portals written by `add_portal`; not taken for the same reason. (g) Report `cga:Portal` for a portal typed only `cga:Portal`, as R4.2 stated; rejected because released versions report None and `PortalInfo.__repr__` prints None as "Portal". (h) Leave out types from vocabularies such as OWL and RDFS; rejected because any vocabulary can type a portal, and the list would need upkeep. (i) Classify each type inside the discovery queries with an `OPTIONAL` property path; rejected because rdflib would follow the path for every row of every call, while the separate query runs only for a portal with several types. (j) `ORDER BY ?query LIMIT 1` in `Q.GET_PORTAL_QUERY`; not taken because the order of strings under `ORDER BY` is the engine's, while `construct_query` takes Python's `min`.

**Rationale.** A declaration is a `cga:servesCapability` triple stated in one graph with the portal's source and target. The write check, the path filter, the listing on `PortalInfo`, and the page all use that unit, so they give one answer to which capabilities a portal serves on an edge. Because neither `add_portal` nor `add_portal_template` writes a second pair for a portal IRI, whether the arguments or `extra_ttl` state it, the registry mirror cannot join a capability that one call wrote to another call's pair.

**Implications.**

- A caller that passed a literal capability through `extra_ttl` now gets `ValueError`.
- `find_portals_from` and `find_portals_to` return a portal with several types or labels once, ordered by IRI. They returned one item per combination before, in store order.
- `find_path` runs the capability query on every call, with or without `capability`.
- Triples written to the store without `add_portal` or `add_portal_template` are not checked. `cga:ServesCapabilityShape` remains the check for them.
- `PortalTemplateInfo` does not carry the capabilities a template serves.
- `Q.FIND_PORTALS_DIRECT`, which D-0.9.0-9 introduced, selects the portals between a pair in the same kind of subquery, ordered by IRI, and `Q.FIND_PORTAL_DIRECT` is its first page of one. `find_portal` therefore returns the portal with the smallest IRI between the pair, and a blank-node portal only when no IRI portal joins the pair, and `find_traversable_portal` the open portal with the smallest IRI, where D-0.9.0-9 records store order.
- `find_path` reads `Q.PORTAL_CAPABILITIES` besides `Q.ALL_PORTALS` and the blocked-portal query of D-0.9.0-9. Where no portal on the path it returns has more than one type other than `cga:Portal`, it therefore issues three SELECT queries with or without `capability` and `include_blocked`, and two when it reads no blocked-portal query. `TestTraversabilityQueryCount` pins these counts, including beside an unrelated portal with two types, and pins four for a path through a portal with two types.
- `Q.PORTAL_CAPABILITIES` selects only portals named by an IRI (D-0.9.0-9), so a blank-node portal that `find_path` crosses with `include_blocked=True` carries no capabilities, while discovery lists those its own graph states. `find_path` gives a blank-node portal no capabilities whatever its identifier spells, so a blank-node portal beside an IRI portal spelled the same between the same pair does not take the IRI portal's capabilities, whichever of the two breadth-first search meets first. `TestIriSpelledAsABlankNode::test_a_blank_hop_beside_the_iri_takes_none_of_its_capabilities` pins this in both orders.
- A call that returns a portal with several types other than `cga:Portal` issues one more SELECT, `Q.PORTAL_CLASSES_AMONG_TEMPLATE`.
- A subclass chain split across graphs is not followed. An axiom `ext:P rdfs:subClassOf cga:TransformPortal` stated alone in a downstream graph does not make `ext:P` a portal class, because `cga.ttl` states the rest of the chain in the ontology graph, and `portal_type` then falls back to the smallest type. `TestPortalTypeOfDiscoveredPortals::test_a_chain_split_across_graphs_is_not_followed` pins this. A store opened with `load_ontology=False` recognizes no `cga:` class.
- `add_portal` raises `ValueError` where it wrote a second pair for a portal IRI, its own or another that `extra_ttl` names, and `add_portal_template` where its `extra_ttl` gave another portal a second pair. A caller removes the portal first or mints another IRI. `add_portal` issues `Q.IS_PORTAL_TEMPLATE` and one `Q.DECLARED_WITH_ANOTHER_ENDPOINT` for each endpoint it writes for a subject IRI: three ASK queries for a call whose `extra_ttl` states no endpoint, where it issued one before, and five for a call whose `extra_ttl` states a pair for another portal. `add_portal_template` issues one `Q.DECLARED_WITH_ANOTHER_ENDPOINT` for each endpoint its `extra_ttl` states for another subject IRI. `TestOnePortalIriOnePair::test_add_portal_asks_once_for_templates_and_once_per_endpoint` pins the ASK queries of both `add_portal` calls.
- `PortalTemplateInfo.construct_query` and `get_portal` still report the first value the store returns.
- A page costs more than at the head of #70. With 600 portals from one holon, each to its own holon, `find_portals_from(limit=10, offset=50)` and `find_portals_from` without a page took the following median times of five calls on rdflib. The first table was recorded with this decision, and the second was measured in one later session. Both ran on shared machines with other work running, so a row compares with the rows of its own table and not with the other table's.

| Head | Page of 10 | Every portal |
| --- | --- | --- |
| `1df9649`, #70 before `Q.TRAVERSABLE_AMONG_TEMPLATE` | 0.49 s | 2.02 s |
| `274309f`, #70 | 0.03 s | 0.73 s |
| `b4b22fa`, #72 before the merge of `main` | 0.73 s | 2.03 s |

| Head | Page of 10 | Every portal |
| --- | --- | --- |
| `e2ca387`, `main` | 0.04 s | 0.61 s |
| `e8ba237`, #72 with blank-node portals ordered last | 0.64 s | 1.78 s |

- On rdflib at `b4b22fa`, two parts of `Q.FIND_PORTALS_FROM` account for the difference. `ORDER BY` makes the store evaluate the subquery, with its `cga:PortalTemplate` check, for every portal of the holon before `LIMIT` applies: the subquery alone took 0.37 s ordered and 0.01 s without `ORDER BY`. The store also evaluates the outer pattern for every portal of the holon before it joins the page, so the whole query took 0.59 s without `ORDER BY` and 0.72 s with it. Jena's cost was not measured.
- The maintainer accepted this cost for now, and holonic#89 tracks the research into a page that does not read every portal of the holon.

**Amended by D-0.9.0-17.**

### D-0.9.0-11 -- `remove_layer` unbinds one layer graph from a holon that stays

**Context.** `remove_holon` releases each layer graph of the holon it removes by the rules of D-0.9.0-6. No operation removed one binding from a holon that stays. Weft needs one when a version holon drops one of its interiors, such as an exported ontology, and is kept (holonic#74).

**Decision.**

- `HolonicDataset.remove_layer(holon_iri, graph_iri)` removes every `cga:hasInterior`, `cga:hasBoundary`, `cga:hasProjection`, `cga:hasContext`, and `cga:hasLayer` triple from the holon to the graph in the registry. A graph the holon binds in two roles loses both bindings.
- The private helper `_release_layer_graph` releases the graph, and `remove_holon` calls the same helper for each of its layer graphs. The keep-if-shared rule decides whether the helper keeps the graph. `remove_holon` decides it for every layer graph before it releases any, and releases the deleted graphs before the kept ones, as D-0.9.0-6 requires. Before either method deletes a graph, the private helper `_remove_registry_mirrors_declared_only_in` applies the mirror rule below once to the set of graphs the call deletes: `remove_layer` passes the one graph it deletes, and `remove_holon` every layer graph it does not keep. The helper runs `Q.REMOVE_REGISTRY_MIRRORS_DECLARED_ONLY_IN_GRAPHS_TEMPLATE`, one SPARQL update whose `WHERE` selects the portals and templates and whose `DELETE` removes their registry triples and the registry's `cga:offersTemplate` triples naming them, so no IRI read from the store is written into the update. The template receives the set as a list of IRIs written into `IN` and `NOT IN` filters, because a binding names one term, and SPARQL Update takes no bindings. `Q.COUNT_INTERIOR_CLASSES_TEMPLATE` receives its graphs written into a `VALUES` block for the same first reason. The helper applies the role rule and the deletion of statements about the holon to a kept graph, as D-0.9.0-6 states them.
- A graph no other registered holon binds is deleted with its registry triples and its `cga:ClassInstanceCount` records.
- A portal or portal template that states its `cga:sourceHolon` in such a graph loses its triples there with the graph. The rule below applies to one named by an IRI, because `add_portal` and `add_portal_template` write a mirror only for an IRI. The registry triples about a blank node stay. Its registry mirror, and for a template the registry's `cga:offersTemplate` triples naming it, are kept only when one remaining graph other than the registry states what discovery reads for the mirror's kind. A remaining graph is one the call does not delete. A mirror the registry types `cga:PortalTemplate` is a template's, and is kept by `cga:sourceHolon` with the type `cga:PortalTemplate`, as `find_portal_templates` reads it. Any other mirror is a portal's, and is kept by `cga:sourceHolon` with `cga:targetHolon`, as `find_portals_from` reads it, provided no remaining graph types the portal `cga:PortalTemplate`, because `find_portals_from` excludes a portal that any graph types so, and after the call the deleted graphs hold nothing. A statement of the other kind keeps neither. Otherwise they are removed. Its triples in every other graph stay. `add_portal` and `add_portal_template` mirror a declaration into the registry, and the mirror would otherwise keep the portal discoverable by `find_portals_from` and `find_path` with no declaring graph. A kept graph keeps the portals declared in it.
- The method returns `True` when it deleted the graph and `False` when it kept it.
- The method raises `ValueError` when the registry holds no layer binding from the holon to the graph. It checks the binding and not the holon's type, so it accepts a target that `traverse_template` bound with `cga:hasInterior` in the registry without typing it `cga:Holon`, and releases that interior by the same rules. R9.45 requires only the binding.
- Nothing is recorded in provenance, as `remove_holon` records nothing.
- With `metadata_updates="eager"`, the metadata of the registry is refreshed, and that of a kept graph that lost statements about the holon. Releasing a graph changes no other graph.

Specified as R9.45, with R9.20 amended.

**Alternatives considered.** (a) Return `None`; rejected because a caller whose graphs are shared would need a second query to learn whether the graph still exists. (b) Keep the holon's own triples in a kept graph; rejected because a policy such as `<holon> cga:permitsType ...` in a shared boundary would take effect again if the holon later binds that boundary again. (c) Remove a binding wherever it is stated, as `remove_portal` removes a portal's triples from every graph; rejected because `_register_layer` writes bindings only to the registry, and a binding triple inside a layer graph is that graph's data. (d) Remove each portal or template declared in a deleted graph from every graph, as `remove_portal` does; rejected because a copy of a declaration in a deleted graph, such as one a traversal with a copy-everything CONSTRUCT writes into a target's interior, would then delete portals between unrelated holons and a portal another bound graph still declares. Only the registry mirror loses its declaring graph. (e) Keep a mirror when another graph states either discovery pattern, or choose the pattern by whether any graph types the specification `cga:PortalTemplate`; rejected because the statement that keeps the mirror is then one the discovery query for the mirror's kind does not read. A template's mirror kept by an untyped `cga:sourceHolon` with `cga:targetHolon` stays, and `find_portal_templates` returns it from the registry, but neither `find_portals_from` nor `find_portal_templates` reads the statement that kept it. A portal's mirror kept by another graph that types its IRI `cga:PortalTemplate` with a `cga:sourceHolon` stays, and `find_portals_from` excludes the IRI. (f) Apply the rule to each deleted graph in turn, counting the graphs the call deletes later as other graphs, as `f93850c` did; rejected because the outcome of `remove_holon` then depends on the order in which the holon bound its layers. A typing `cga:PortalTemplate` in a deleted graph released after the portal's declaring graph removed the mirror of a portal that `find_portals_from` returned through a remaining graph, and the reverse order kept it. (g) Evaluate the rule for each deleted graph alone before deleting any; rejected because the other deleted graphs still count, so two deleted graphs that both declare a portal keep its mirror with no declaring graph left. (h) Select the portals and templates with a query, then delete each mirror with an update that names its IRI, as `dbe9672` did; rejected because the update then contains an IRI read from the store. rdflib's Turtle parser stores an IRI that SPARQL cannot write as an `IRIREF`, such as `urn:p:a b`, and that update fails to parse, so the removal raises and leaves the holon and its graphs in place. (i) Delete every triple whose subject is the holon from a kept graph, PROV-O triples included, as this record decided until 2026-12-06; rejected because a holon that still exists then loses from `collect_audit_trail` a traversal into it that a shared context graph records once it unbinds that graph, and because `remove_holon` keeps those triples, so the two methods would delete different triples whose subject is the holon from a graph both keep.

**Rationale.** One helper gives both operations one rule for when a graph outlives a binding. From a shared graph that both operations keep, they therefore delete the same triples whose subject is the holon. The graph's other triples can end in different states: `remove_holon` removes each portal named by an IRI whose source or target is the holon from every graph (R9.20), and `remove_layer` keeps the portals declared in a kept graph (R9.45).

**Implications.**

- `remove_holon` deletes the `cga:ClassInstanceCount` records of a deleted layer graph, where before they stayed in the registry.
- `remove_holon` also removes the registry mirror of a portal or template declared in a deleted layer graph whose source is another holon, such as a portal between two other holons written with `graph_iri` into the removed holon's boundary, unless another graph states it as discovery reads it. Before, the mirror stayed. Portals named by an IRI incident to the removed holon are removed from every graph in an earlier step, so the helper finds none of them.
- A graph that holds triples about a portal or template without the statements discovery reads for its kind does not keep the registry mirror, and keeps those triples. This includes a graph that states only the `cga:sourceHolon`, such as the result of a CONSTRUCT that lists portals by source, and a graph that states a template's `cga:sourceHolon` with a `cga:targetHolon`. Once a template's mirror is removed, `find_portals_from` returns the IRI as a portal through such a graph, with no registry mirror, when no remaining graph types it `cga:PortalTemplate`. A remaining graph that types the IRI `cga:PortalTemplate` without its `cga:sourceHolon` keeps no mirror, and `find_portals_from` excludes the IRI, so neither discovery query returns it.
- The rule reads every graph the call deletes as absent. The order in which a holon bound its layer graphs therefore does not change which mirrors `remove_holon` keeps: a typing `cga:PortalTemplate` in one deleted graph does not remove the mirror of a portal that a remaining graph declares, and a declaration in one deleted graph keeps no mirror of a portal or template declared in another.
- A portal or template is selected by `cga:sourceHolon` stated in the graph, because the registry holds no `rdfs:subClassOf` triples and a portal may be typed only by a subclass of `cga:Portal`.
- A binding by a registered holon stated outside the registry keeps a graph. `remove_layer` raises `ValueError` when the registry holds none of the holon's bindings to the graph, even if another graph states one.
- On a kept graph, `remove_layer` deletes the graph's triples whose subject is the holon and whose predicate is not in the PROV-O namespace, as R9.45 requires, and keeps the holon's PROV-O triples, as `remove_holon` does (D-0.9.0-6). The deleted triples include each binding of the holon stated in that graph: a binding to the kept graph itself, and a binding to another layer graph. `get_holon` reads bindings from every graph, so after `remove_layer(holon, K)` the holon can lose a layer other than `K`, whose graph is not deleted.
- A context graph that another holon also registers keeps the traversals into the unbinding holon. After a traversal from `urn:holon:src` into `urn:holon:dst`, `add_context("urn:holon:peer", "", graph_iri="urn:holon:dst/context")`, and `remove_layer("urn:holon:dst", "urn:holon:dst/context")`, the kept graph still holds the activity's triples and `<urn:holon:dst> prov:wasDerivedFrom <urn:holon:src>`, and no longer holds `<urn:holon:dst> cga:lastProjectionHash`. `collect_audit_trail().traversals` holds the traversal before and after the call.
- `_stored_projection_hash` reads the hash from `<target>/context` whether or not the target binds that graph. After the call above, the next traversal from `urn:holon:src` into `urn:holon:dst` with an `agent_iri` therefore finds no stored hash, injects its projection, and is recorded as a traversal, not as a no-op (R9.36). It also binds `urn:holon:dst/context` to the holon again with `cga:hasContext`, as every traversal that carries data and runs with an `agent_iri` binds its target's context graph.

**Amended on 2026-12-06:** On a kept graph, `remove_layer` keeps the holon's PROV-O triples, as `remove_holon` keeps the removed holon's (D-0.9.0-6), and deletes every other triple whose subject is the holon, `cga:lastProjectionHash` included. Until this amendment `remove_layer` deleted the PROV-O triples as well, so a holon that still exists lost from `collect_audit_trail` a traversal into it that a shared context graph records once it unbound that graph; that choice is now alternative (i). `_release_layer_graph` applies one rule to a kept graph for both methods and takes no argument that distinguishes them, so from a graph that both keep, `remove_holon` and `remove_layer` delete the same triples whose subject is the holon, as the rationale states. A graph that no other registered holon binds is deleted as before.

**Amended by D-0.9.0-16:** `remove_layer` raises `ValueError` and changes nothing when the graph is the registry graph or an ontology graph.

**Amended by D-0.9.0-17.**

**Amended by D-0.9.0-19.**

### D-0.9.0-12 -- Portal and template validation follows what the library refuses

Amends D-0.9.0-5 and D-0.9.0-8.

**Context.** Four questions about portals and templates remained after holonic#82, and the maintainer answered them on 2026-12-05. `add_portal(..., graph_iri=<registry>)` wrote a portal whose declaration the registry could not tell apart from a mirror, so removing an unrelated layer graph that held a copy of the declaration deleted the portal's only declaration (review of holonic#78). `traverse_template` refused a template typed with a subclass of `cga:SealedPortal` whose `rdfs:subClassOf` chain a named graph stated, while `cga:PortalTemplateShape` matched the four portal classes by IRI and reported nothing. A template marked `cga:isTraversable "false"`, a plain literal, was traversed, while `cga:IsTraversableShape` reported it as a Violation. A traversal activity names the source holon and the specification with `prov:used`, and holonic#75 asked whether the plan should be identified by `prov:hadPlan` alone.

**Decision.**

- `add_portal` raises `ValueError` and writes nothing when the graph it would write the declaration to is the registry graph: `graph_iri`, or `<source_iri>/boundary` when `graph_iri` is omitted. The check compares the string forms of that graph IRI and of the registry IRI, so a `URIRef` or `Literal` given as `graph_iri` or as the dataset's `registry_iri` is refused as a `str` is. It runs after `_validate_iri` and before any query.
- `cga:PortalTemplateShape` gains a property shape with the path `( rdf:type [ sh:oneOrMorePath rdfs:subClassOf ] )` that reports `cga:SealedPortal` among the values at Violation. It reports a template typed with a class whose `rdfs:subClassOf` chain to `cga:SealedPortal` the validated graph states. The path starts with one `rdfs:subClassOf` step, so a template typed `cga:SealedPortal` itself is reported by the existing property that lists the four portal classes and not by the new one. Both properties report a template typed `cga:SealedPortal` and a sealed subclass, and a template typed `cga:SealedPortal` when the validated graph states an `rdfs:subClassOf` cycle through `cga:SealedPortal`, such as `cga:SealedPortal rdfs:subClassOf cga:SealedPortal`.
- `traverse_template` keeps traversing a template marked `cga:isTraversable "false"`, and the Violation that `cga:IsTraversableShape` reports is the contract. D-0.9.0-7 decided that only the `xsd:boolean` value `false` blocks a portal and rejected reading other spellings (its alternative (f)). D-0.9.0-8 made the template's blocking checks the portal's queries. Neither record makes an exception for templates, and `TestPortalTemplates::test_a_string_false_does_not_suspend_a_template` pins the result.
- A traversal activity keeps both `prov:used` values (holonic#75). A reader tells them apart by two rules. The specification is the `prov:used` value that the activity's `prov:qualifiedAssociation` names with `prov:hadPlan`. The source holon is the `prov:used` value that the activity's `prov:generated` target `prov:wasDerivedFrom` in the same graph. An activity recorded before 0.9.0 has one `prov:used` value, the source, and no association. `docs/source/api.md` gives one query that applies both rules, and `TestTraversalSpecificationProvenance` runs a copy that `test_docs_structure.py` compares with it. `MIGRATION.md` gives one pattern for each rule and refers to `api.md` for the query. `rollback_traversal` keeps locating the specification as D-0.9.0-5 states.

Specified in R4.1 and R4.7.

**Alternatives considered.** (a) Compare `graph_iri` with the registry after normalizing the IRI; rejected because the store names a graph by the characters of its IRI, so a spelling that normalization equated with the registry IRI names a different graph, which `add_portal` can write without touching the registry. (b) A SPARQL-based constraint for the subclass check; rejected because a SHACL Core property path expresses it and runs on a processor without SHACL-AF. (c) Replace the four-class property with a path of zero or more `rdfs:subClassOf` steps over the same four classes; rejected because it would also report a template typed with a subclass of `cga:Portal` or `cga:TransformPortal`, which `traverse_template` does not refuse. (d) Make `traverse_template` refuse a template whose `cga:isTraversable` value is any literal spelling `false`; rejected for the reason D-0.9.0-7 rejected its alternative (f), and because a template would then be read differently from a portal. (e) Record the plan only through `prov:hadPlan`, with `prov:used` naming the source alone; the maintainer chose to keep the current record and document how to read it (holonic#75).

**Implications.**

- A caller that wrote a portal into the registry with `graph_iri` gets `ValueError`, and declares the portal in another graph instead, which `add_portal` mirrors into the registry.
- `add_portal_template` still accepts the registry as `graph_iri`, and its declaration is then indistinguishable from its mirror in the same way.
- `cga:PortalTemplateShape` reads only the validated graph, so a subclass axiom stated in another named graph is not seen, while `traverse_template` reads a chain that any one named graph states and refuses the template. The shape and `traverse_template` agree when the validated graph holds the axioms, as D-0.9.0-7 states for portals.
- A template typed with a subclass of `cga:IconPortal` is refused by `traverse_template` with `ValueError` and is not reported by `cga:PortalTemplateShape`. When the validated graph states the chain, `cga:IconPortalShape` reports the template's `cga:constructQuery` at Warning, because `sh:targetClass` follows `rdfs:subClassOf` in the validated graph.
- A reader that joins `?activity prov:used ?x` alone still receives two rows for an activity recorded from 0.9.0, as D-0.9.0-5 states.

**Amended by D-0.9.0-13:** `add_portal_template` refuses the registry graph as `add_portal` does, for `graph_iri` and for its `<holon_iri>/boundary` default, so the implication that it accepts the registry no longer holds. `cga:PortalTemplateShape` reports a template typed with a subclass of `cga:IconPortal` at Violation when the validated graph states the chain. `add_portal` and `add_portal_template` refuse `cga:isTraversable "false"` in `extra_ttl`. The decision that `traverse_template` keeps traversing a template marked `cga:isTraversable "false"` is reversed: traversal blocks a portal or a template marked with any `cga:isTraversable` value other than the `xsd:boolean` `true`, so a template is still read as a portal is, and alternative (d) is adopted in a wider form. `TestPortalTemplates::test_a_string_false_suspends_a_template` replaces `test_a_string_false_does_not_suspend_a_template` and pins the new result.

**Amended by D-0.9.0-17.**

### D-0.9.0-13 -- Templates refuse the registry graph, icon subclasses are reported, and `cga:isTraversable` is written as a boolean and read failing closed

Amends D-0.9.0-7, D-0.9.0-8, and D-0.9.0-12.

**Context.** The maintainer decided four questions about portal templates and traversability on 2026-12-06. `add_portal_template` accepted the registry as `graph_iri`, so a template declared there could not be told apart from its registry mirror, while `add_portal` refuses the registry under D-0.9.0-12. R4.1 stated the refusal of `add_portal` only for an explicit `graph_iri`, and the `versionchanged` notes of `add_portal` named only `graph_iri` (holonic#95). `traverse_template` refused a template typed with a subclass of `cga:IconPortal` with `ValueError`, and `cga:PortalTemplateShape` did not report it. `add_portal` and `add_portal_template` wrote any `cga:isTraversable` value that `extra_ttl` stated. A portal or template marked `"false"`, a plain literal, was therefore written without an error and traversed, and only registry validation against `cga-shapes.ttl` reported the value. Traversal read only the `xsd:boolean` `false` as blocking (D-0.9.0-7), so a value outside the range of `cga:isTraversable`, written by any writer that does not check it, left a portal or template open. The fourth decision is that traversal fails closed on such a value.

**Decision.**

- `add_portal_template` raises `ValueError` and writes nothing when the graph it would write the declaration to is the registry graph: `graph_iri`, or `<holon_iri>/boundary` when `graph_iri` is omitted. The check is the one `add_portal` makes. It compares the string forms of that graph IRI and of the registry IRI, so a `URIRef` or `Literal` given as `graph_iri` or as the dataset's `registry_iri` is refused as a `str` is, and it runs after `_validate_iri` and before any query. R4.1 states the refusal for both methods, for an explicit `graph_iri` and for its default.
- The property of `cga:PortalTemplateShape` with the path `( rdf:type [ sh:oneOrMorePath rdfs:subClassOf ] )` lists `cga:SealedPortal` and `cga:IconPortal` in its `sh:not [ sh:in ( ... ) ]`. It reports at Violation a template typed with a class whose `rdfs:subClassOf` chain to either class the validated graph states, which `traverse_template` refuses. A template typed `cga:IconPortal` itself is reported by the property that lists the four portal classes and not by this one, as D-0.9.0-12 states for `cga:SealedPortal`. A template typed with a subclass of `cga:Portal` or `cga:TransformPortal` is not reported by `cga:PortalTemplateShape`, because `traverse_template` does not refuse it. `TestPortalTemplateShape::test_template_typed_a_traversable_portal_subclass_is_not_reported` fails if either class joins the list.
- `add_portal`, `bulk_load` through it, and `add_portal_template` raise `ValueError` when the Turtle they would write states `cga:isTraversable`, for any subject, with a value that is not an `xsd:boolean` literal with a valid lexical form. The check reads the parsed declaration, as the `cga:servesCapability` check does, and runs before the declaration is written, so `add_portal` and `add_portal_template` write nothing. `bulk_load` calls `add_portal` once per portal, after it has written its holons, so it does not write the refused portal or the items after it, and the holons and the earlier portals of the call stay written. The accepted values are those `cga:IsTraversableShape` accepts, so `"0"^^xsd:boolean` is accepted and blocks traversal as `false` does, and the ill-typed `"no"^^xsd:boolean` is refused. These three methods are the ones that check the value on write. The library has no setter for `cga:isTraversable`, and a template is suspended by declaring it with `cga:isTraversable false` in `extra_ttl`.
- These writers write a `cga:isTraversable` value without the check: the layer writers `add_interior`, `add_boundary`, `add_projection`, and `add_context`; `HolonicDataset.update`; `register_pipeline_ttl`, which writes to the registry; `apply_pipeline` and `run_projection` with `store_as`, which store a pipeline's result; `project_holon` with `store_as`, which copies a value that is an IRI; `materialize_rdfs`, which writes the values RDFS entailment derives, for example through a property declared `rdfs:subPropertyOf cga:isTraversable`; `traverse`, `traverse_path`, `traverse_template`, and `traverse_portal` with `inject_into`, which inject a CONSTRUCT result into the target; and the backend's `parse_into`, `put_graph`, `post_graph`, and `update`. `cga:IsTraversableShape` reports a value of another datatype that they write, and traversal blocks a portal or template they mark with any value other than the `xsd:boolean` `true`. The shape does not report every ill-typed `xsd:boolean` they write; the implications below name the cases. Whether to guard any of them is for the maintainer to decide.
- Traversal fails closed on the value. A portal or template is open with respect to `cga:isTraversable` only when no graph states a value of it for the portal or template, or every value stated is the `xsd:boolean` `true`: a literal of datatype `xsd:boolean` whose lexical form is `true` or `1`. Any other value blocks it, including `false`, `"0"^^xsd:boolean`, the plain literals `"false"`, `"true"`, and `"0"`, the integer `1`, a language-tagged literal, an ill-typed `xsd:boolean`, an IRI, and a blank node. `SealedPortalError` is raised with `declared_not_traversable` True, and its message names a `cga:isTraversable` value other than `true`.
- Every reader of `cga:isTraversable` uses one of three queries. `Q.IS_CLOSED_PORTAL` serves `traverse_portal`, `traverse_template`, and the `is_traversable` of one portal; `Q.BLOCKED_PORTALS` and `Q.BLOCKED_AMONG_TEMPLATE` serve the `is_traversable` of the portals that discovery and `find_path` return, and through it `traverse`, `traverse_path`, and `dry_run`. Each selects a value for which `!(isLiteral(?open) && datatype(?open) = xsd:boolean && STR(?open) IN ("true", "1"))` holds. The condition reads the datatype and the lexical form the store holds, so rdflib and Jena give the same answer, including for a value that `HolonicDataset.update` writes to Fuseki with its lexical form unchanged. It raises no evaluation error for an IRI or a blank node, because `isLiteral` is false for them and a conjunction with a false operand is false. `Q.IS_CLOSED_PORTAL` still binds only `?portal`, and the other two queries bind nothing, so textual substitution (holonic#93) has no second variable to rewrite.
- rdflib rewrites the lexical form of an `xsd:boolean` it parses from Turtle: a case variant of `true`, such as `"TRUE"`, becomes `true`, and every other invalid form becomes `false`. A value written with `parse_into` or a layer writer reaches the store as rdflib rewrote it, on the Fuseki backend too, whose `parse_into` posts rdflib's serialization, and traversal reads the rewritten value. `"TRUE"^^xsd:boolean` written with `parse_into` is therefore traversed, and written with `HolonicDataset.update` it keeps its lexical form and is blocked.
- `cga:IsTraversableShape` stays at Violation, and the write guard stays.

Specified in R4.1, R4.5, R4.7, and R9.24.

**Alternatives considered.** (a) Convert a value such as `"false"` to the `xsd:boolean` `false` on write; rejected because the store would then hold a value the caller's Turtle does not state. (b) Check only the values `extra_ttl` states for the declared IRI; rejected because `cga:IsTraversableShape` targets every subject of `cga:isTraversable`, and a statement about another portal in `extra_ttl` reaches the boundary graph and the registry in the same write. (c) Accept any literal typed `xsd:boolean`, including an ill-typed one; rejected because `sh:datatype` reports an ill-typed literal, so the guard and the shape would disagree. (d) Guard the layer writers `add_interior`, `add_boundary`, `add_projection`, and `add_context` as well; not adopted, because they pass the caller's Turtle to the store without parsing it, and the check would parse every layer, bulk interiors included, a second time to find one predicate. They write around the portal methods as `parse_into` does, the shape reports what they write, and traversal blocks what they mark with a value other than `true`. (e) Fail closed at traversal instead of guarding writes; rejected as the only check because the guard reports the error at the call that wrote the value, and a blocked traversal reports it later to whoever traverses. Both are adopted. (f) Report a template typed with a subclass of `cga:IconPortal` through a separate property; rejected because one path with a two-member list states the same constraint with one message. (g) Keep the reading of D-0.9.0-7, under which only the `xsd:boolean` `false` blocks and any other value leaves the portal or template open; rejected by the maintainer on 2026-12-06, because a value outside the range, written by a writer that does not check it, then left open a portal or template that its author may have meant to close. (h) Decide traversability in Python from the value a query returns; rejected because rdflib has already rewritten an ill-typed lexical form by then, and `FusekiBackend` returns a row value as its lexical form without its datatype, so the two backends would disagree. (i) Block only on a literal that spells `false` in some datatype; rejected because it fails open on a value such as an IRI or a misspelling, which the maintainer's decision closes.

**Implications.**

- A caller that wrote a template into the registry with `graph_iri` gets `ValueError` and declares the template in another graph, which `add_portal_template` mirrors into the registry.
- A caller that passed `cga:isTraversable "false"`, `"0"`, `0`, or `"false"^^xsd:string` in `extra_ttl` gets `ValueError` where the portal or template was written and left open. A caller that passed an ill-typed `xsd:boolean`, such as `"no"^^xsd:boolean`, `"FALSE"^^xsd:boolean`, or `" false "^^xsd:boolean`, gets `ValueError` where rdflib rewrote the value to `false` and the portal or template was written and blocked.
- `bulk_load` writes its holons and portals one at a time, so a refused portal leaves the holons and the earlier portals of the call written, as its other refusals do. `TestTraversabilityIsWrittenAsABoolean::test_bulk_load_keeps_what_it_wrote_before_a_refused_portal` pins this. holonic#98 tracks making `bulk_load` all or nothing.
- The guard reads only the Turtle of the call, so a store that already holds a non-boolean value keeps it. Traversal now blocks the portal or template that value marks, where D-0.9.0-7 left it open: `find_path` no longer crosses it, its `is_traversable` is False, and `traverse_portal`, `traverse`, and `traverse_template` raise `SealedPortalError`. Removing every `cga:isTraversable` value other than `true` opens it again. `cga:IsTraversableShape` reports a value of another datatype.
- The shape and traversal disagree on two kinds of value. A value that rdflib rewrote to a valid `true` is traversed. On the Fuseki backend the store receives the rewritten literal, `"true"^^xsd:boolean`, which the shape accepts; on the rdflib backend the stored literal keeps rdflib's ill-typed flag, and the shape reports it. An ill-typed `xsd:boolean` written with `HolonicDataset.update` on the rdflib backend carries no ill-typed flag, so pyshacl 0.40.2 does not report it, and traversal blocks it.
- `"1"^^xsd:boolean` is open, as `true` is, and `"0"^^xsd:boolean` blocks, as `false` does.
- When the validated graph states the chain, a template typed with a subclass of `cga:IconPortal` is reported at Violation by `cga:PortalTemplateShape` and at Warning by `cga:IconPortalShape` for its `cga:constructQuery`. `cga:PortalTemplateShape` reads only the validated graph, so an axiom stated in another named graph is not seen, while `traverse_template` reads a chain that any one named graph states.

### D-0.9.0-14 -- Membrane validation applies SPARQL-based targets and runs no SHACL rules

Amends D-0.9.0-2.

**Context.** `run_shacl` called `pyshacl.validate` without `advanced=True`. pyshacl reads `sh:target` only with SHACL Advanced Features enabled and otherwise skips it without an error, so a boundary shape whose focus nodes an `sh:SPARQLTarget` selects was never applied, and a boundary made of such shapes conformed whatever the interior held. `find_untargeted` returned `None` for a boundary that used `sh:target` (D-0.9.0-2), so the untargeted-node report was empty as well. Weft's profile shapes select every focus node with an `sh:SPARQLTarget` (zwelz3/weft#90; review 6208087783 on zwelz3/weft#91), and Weft's R9.2 requires the number of focus nodes each policy node shape's target selects. The maintainer chose on 2026-12-06 to apply the targets in holonic rather than have Weft evaluate them outside it.

In pyshacl 0.40.1, the version `pixi.lock` pins, and in 0.25.0, the floor `pyproject.toml` declares, `advanced=True` enables four features. It applies `sh:target` with an `sh:SPARQLTarget`, with an instance of an `sh:SPARQLTargetType`, and with an `sh:JSTarget` when SHACL-JS is enabled. It evaluates `sh:expression` constraints. It registers each `sh:SPARQLFunction` the shapes graph declares, for the duration of the run. It runs SHACL rules (`sh:rule`) before it validates. To give the rules a graph to write, pyshacl copies the data graph when `inplace` is false, its default, and with `inplace=True` the rules write into the caller's graph. On the copy, a triple a rule infers counts toward the shapes and is then discarded, so an interior that lacks a value a shape requires validates as `Intact` when a rule infers the value.

**Decision.**

- `run_shacl` passes `advanced=True` and `inplace=True` to pyshacl, and passes a copy of the shapes graph without its `sh:rule` triples. When the boundary declares a rule, it logs a warning that gives the number of `sh:rule` values ignored and names the shapes that declare them. No parameter turns rules on.
- With no rule to run, pyshacl's copy of the data graph protects nothing, so pyshacl validates the data graph in place. No triple is written to it: the other advanced features register functions and read the graph. `validate_membrane` and `dry_run` build the data graph from copies of the layer graphs, so the store is not written either.
- `target_focus_nodes(data, shapes)` returns, for each shape that has a target and is not deactivated, the focus nodes its targets select. A shape has a target when it has a value of `sh:targetClass`, `sh:targetNode`, `sh:targetSubjectsOf`, `sh:targetObjectsOf`, or `sh:target`, or when it is also an `rdfs:Class` or an `owl:Class` and so an implicit class target. It builds pyshacl's `ShapesGraph`, registers the shapes graph's `sh:SPARQLTargetType` declarations with `pyshacl.target`, and asks each `Shape` for its focus nodes with advanced features on. pyshacl therefore resolves `sh:prefixes` and binds target-type parameters for the count as it does for validation.
- `find_untargeted` treats a node as targeted when it is a focus node of some shape as `target_focus_nodes` computes them, which skips a shape with `sh:deactivated true` as validation does. This replaces holonic's own reading of the SHACL Core targets, so the untargeted report and validation select focus nodes through one implementation. It never returns `None`.
- A shape whose targets cannot be evaluated raises `ShapeTargetError`, which names the shape and chains the error pyshacl, rdflib, or holonic raised. This covers an `sh:target` value with no type, or with no type that names a SPARQL target type, for which pyshacl raises `ShapeLoadError` (an `sh:JSTargetType` is not registered without SHACL-JS); an `sh:JSTarget`, which pyshacl ignores without SHACL-JS and then fails on with a `KeyError`; a `sh:select` that does not parse or fails to evaluate; and one that does not project `?this`, which raises even when it returns no row, a case pyshacl skips without an error. It also covers a target whose `sh:select` calls a SHACL function the shapes graph declares (a subject typed `sh:Function`, `sh:SPARQLFunction`, or `sh:JSFunction`): pyshacl registers such a function only during its own run, and evaluated without it the target selects fewer nodes than validation does. A call is found by parsing the query text pyshacl builds, with the prefixes it applies and those the data graph binds, and collecting the IRI of each function call in the query algebra, including the patterns of `EXISTS` and `NOT EXISTS`, which rdflib keeps outside the nodes its algebra walk visits. A prefixed name resolves as pyshacl resolves it, and an IRI used as a term in a triple pattern is not a call. The query is parsed only when the shapes graph declares a SHACL function, and `target_focus_nodes` reads the data graph's prefixes without binding any in it. `validate_membrane` and `dry_run` evaluate the targets before pyshacl runs, so they raise `ShapeTargetError` instead of the `KeyError` or `IndexError` pyshacl raises for a malformed target.
- `MembraneResult.focus_node_counts` maps the IRI of each node shape that has a target, an implicit class target included, to the number of focus nodes its targets select, `0` included. A shape with `sh:deactivated true`, a property shape, a blank-node shape, and a shape without a target get no entry. `validate_membrane` and `dry_run` fill it from the same `target_focus_nodes` result that `find_untargeted` reads.

Specified in R3.4, R3.7, and R3.8.

**Alternatives considered.** (a) `advanced=True` alone; rejected because rules would run on pyshacl's copy, and a value a rule infers would make an interior conform that lacks it. (b) A `rules` keyword, off by default, on `validate_membrane`, `validate_all`, `dry_run`, and the `traverse` methods; not adopted, because the inferred triples exist only in the copy pyshacl validates and are discarded, so a validation with rules on reports on triples no layer graph holds. Materializing inferred triples is the job of pipelines and projections. A keyword added later does not break a caller. (c) Weft evaluates the targets outside holonic; rejected by the maintainer on 2026-12-06, because every consumer of such a boundary would repeat the evaluation and `validate_membrane` would still report a vacuous `Intact`. (d) Evaluate only `sh:SPARQLTarget` queries in holonic, with holonic's own prefix handling; rejected because it would reimplement the resolution of `sh:prefixes` and `sh:declare` and the parameter binding of `sh:SPARQLTargetType`, and any difference from pyshacl would make the count and the untargeted report disagree with the shapes validation applied. (e) Keep holonic's reading of the SHACL Core targets and add the SPARQL-based ones beside it; rejected for the same reason. (f) Compute focus nodes with a second `pyshacl.validate` run over probe shapes that copy each shape's targets and add a constraint every focus node fails, which would apply SHACL functions as validation does; rejected as the default because pyshacl writes a report entry per focus node, which measured 474.7 ms against 16.6 ms for direct evaluation at 1,000 focus nodes and 2,667.7 ms against 97.1 ms at 5,000. (g) Treat a target that cannot be evaluated as a violation, or skip the shape; rejected, because a defective boundary is not defective data, and skipping leaves the shape's nodes unchecked while the result reads as if they passed. (h) Keep pyshacl's copy of the data graph (`inplace=False`); rejected because it copies the interior on every validation, about 25 ms per 3,000 triples, to protect against rules that no longer run.

**Implications.**

- A boundary whose shapes select focus nodes with an `sh:SPARQLTarget` or an `sh:SPARQLTargetType` is now applied. A holon whose interior violates such a shape is reported `Weakened` or `Compromised` where it was `Intact`, and `traverse(fail_on_breach=True)` raises `MembraneBreachError` and rolls back where it injected. `sh:expression` constraints now apply as well.
- A boundary that declares `sh:rule` validates as before rule inference: the rules do not run, and a warning is logged on every validation.
- A malformed SPARQL-based target, which validation used to ignore, now raises `ShapeTargetError` from `validate_membrane`, `validate_all`, `dry_run`, and `traverse` with `validate=True`. With `fail_on_breach=True` the error is raised after the injection and the injection is not rolled back, as for any other exception validation raises (holonic#101).
- A SPARQL-based target that calls a SHACL function the boundary declares raises `ShapeTargetError`, though pyshacl's own validation applies it. Alternative (f) would support it at the measured cost.
- Each SPARQL-based target query runs twice per validation: once in `target_focus_nodes` and once inside pyshacl. On a Weft profile boundary over 100 requirements, `target_focus_nodes` took 218.5 ms and `run_shacl` 366.5 ms.
- `target_focus_nodes` skips a shape with `sh:deactivated true`, as pyshacl's validation does, so its targets are not evaluated, it has no count, and it covers no node in the untargeted report. The SHACL Core reading it replaces did not read `sh:deactivated`, so a node that only a deactivated shape targeted is now reported as untargeted. Deactivating a shape therefore does not restore the outcome a boundary had before this record, under which any `sh:target` skipped the check for every node. Deactivating the shape and naming with `cga:permitsType` a type of every node the untargeted report lists does.
- `cga-shapes.ttl` declares the `cga` prefix with `sh:declare` on `<urn:holonic:ontology:cga-shapes>`, and `cga:ArchivedHolonShape`'s target and the `sh:sparql` constraints of the cross-holon and pipeline shapes name it with `sh:prefixes`. Without the declaration the target raises `ShapeTargetError` and the constraints raise an unknown-prefix error when the file is a boundary, because the data graph membrane validation builds does not bind `cga`.
- `find_untargeted` and `target_focus_nodes`, like `pyshacl.validate`, add pyshacl's two system triples (`owl:Class rdfs:subClassOf rdfs:Class` and `owl:DatatypeProperty rdfs:subClassOf rdf:Property`) to the shapes graph they are given.

**Amended by D-0.9.0-18:** With `fail_on_breach=True`, a traversal whose validation reports a breach or raises, `ShapeTargetError` included, writes nothing to the target interior, so there is no injection to roll back or to keep.

### D-0.9.0-15 -- `register_layer` binds a graph the store already holds

**Context.** The layer writers `add_interior`, `add_boundary`, `add_projection`, and `add_context` take Turtle text, parse it into the layer graph with `parse_into`, and register the graph. Weft builds version holons whose interior and projection graphs hold tens of thousands of triples as rdflib graphs (zwelz3/weft#101). Serializing such a graph to Turtle for a layer writer to parse again cost about 8 seconds on Weft's F Prime model. Weft writes the graph with `backend.put_graph` instead and then calls a layer writer with empty Turtle and the graph's IRI. That depends on the layer writer adding to the graph rather than replacing it. The store protocol states that `parse_into` appends, but no record or docstring states what a layer writer does with a graph that already holds triples. D-0.9.0-6 and D-0.9.0-11 share a context graph with the same idiom, `add_context("urn:holon:peer", "", graph_iri=...)`.

**Decision.**

- `HolonicDataset.register_layer(holon_iri, graph_iri, role)` registers a named graph as a layer of a holon. `role` is `"interior"`, `"boundary"`, `"projection"`, or `"context"`, the layer names `compose(layers=...)` takes. The method writes to the registry the three triples the layer writer for the role writes through `_register_layer`: the binding `<holon_iri> cga:hasInterior <graph_iri>` (or `cga:hasBoundary`, `cga:hasProjection`, `cga:hasContext`), `<graph_iri> a cga:HolonicGraph`, and `<graph_iri> cga:graphRole` with the role's `cga:LayerRole` individual. It returns `graph_iri`.
- **Content.** The method writes nothing to `graph_iri`. The graph holds the same triples after the call as before, so the call neither replaces nor adds to its content. A caller writes the content through the backend, with `put_graph` to replace it or `post_graph` to append to it, before or after the call. The store protocol states both semantics.
- **Empty or missing graph.** The method registers a graph that holds no triples or that the store does not hold. `HolonicStore.graph_exists` returns `False` for both, and the store protocol treats them as equivalent. The triples written to the graph later are the layer's. With `metadata_updates="eager"`, the graph's metadata records a triple count of 0.
- **Second registration.** A second call with the same arguments writes triples the registry already holds, so the registry's binding and typing triples are unchanged and the graph is unchanged. With `metadata_updates="eager"`, the graph's metadata is refreshed again. A holon may register one graph under several roles, and several holons may register one graph, as with the layer writers.
- **Wrong role.** A `role` other than the four strings raises `ValueError` before any write. So does an IRI that `_validate_iri` rejects. The method does not check that the registry types `holon_iri` `cga:Holon`, as the layer writers do not.
- **Removal.** A graph that this method registers is bound by the same registry triples as one a layer writer registers. `remove_holon` and `remove_layer` therefore release it by D-0.9.0-6 and D-0.9.0-11: the graph is kept while another registered holon binds it, a kept graph keeps the PROV-O triples about the unbound holon and loses its other triples about that holon, and an unshared graph is deleted with its typing and metadata.
- **`cga:isTraversable`.** The method writes no triple to the layer graph, and to the registry only the three triples above, so it writes no `cga:isTraversable` value. The write guard of D-0.9.0-13 covers `add_portal`, `bulk_load`, and `add_portal_template`, and is unchanged. The layer writers are not guarded (D-0.9.0-13, alternative (d)). A value written with `put_graph` or `post_graph`, which D-0.9.0-13 lists among the unchecked writers, blocks traversal when it is not the `xsd:boolean` `true`, whether or not the graph is registered.
- With `metadata_updates="eager"`, the metadata of `graph_iri` is refreshed, as after a layer writer.

Specified as R9.46.

**Alternatives considered.** (a) Let each layer writer accept an rdflib `Graph` as well as Turtle text; rejected because each writer would need a rule for whether a graph argument replaces or appends, a choice the store protocol already offers as `put_graph` and `post_graph`, and because four signatures would change type for one need. A graph that is already in the store, such as one written with `HolonicDataset.update` or by another client of a Fuseki dataset, would still have no registration path that writes nothing. (b) State that the layer writers append and keep the empty-Turtle idiom; rejected because a call whose purpose is registration then parses Turtle and posts a graph, which on the Fuseki backend is an HTTP request that carries no triples, and because the name of a layer writer says it adds content. (c) Refuse an empty or missing graph; rejected because the store protocol treats an empty graph and a missing one as equivalent, so the refusal would also reject a layer that is empty on purpose, and a caller that registers a graph before writing it would have to reverse the order. (d) Take the role as a `cga:LayerRole` IRI or as the binding predicate; rejected because `compose` already names layers by the four strings.

**Rationale.** The registry holds a layer's registration and the layer graph holds its content. A method that writes only the registration leaves the content to the store protocol, whose `put_graph` and `post_graph` already state replace and append, so the library needs no new rule for either.

**Implications.**

- A caller holding a large rdflib graph writes it with `backend.put_graph(graph_iri, graph)` and calls `register_layer(holon_iri, graph_iri, role)`. The graph is not serialized to Turtle.
- The layer writers are unchanged, and the empty-Turtle idiom keeps working.
- `register_layer` accepts every graph IRI that a layer writer accepts, including the registry graph and the ontology graphs. Neither refuses them.

**Amended by D-0.9.0-16:** `register_layer` refuses the registry graph and the ontology graphs, so the last implication above no longer holds for it.

**Amended by D-0.9.0-17.**

### D-0.9.0-16 -- `register_layer` and `remove_layer` refuse the registry and the ontology graphs

Amends D-0.9.0-11 and D-0.9.0-15.

**Context.** `register_layer` accepted the IRI of the registry graph and the IRIs of the two ontology graphs that `_ontology_graphs` loads, `urn:holonic:ontology:cga` and `urn:holonic:ontology:cga-shapes` (D-0.9.0-15). `remove_layer` deletes a layer graph that no other registered holon binds (D-0.9.0-11). After `register_layer(h, registry_iri, "interior")`, `remove_layer(h, registry_iri)` therefore deleted the registry, and with it every holon and every portal and template mirror the dataset recorded. The same calls with `urn:holonic:ontology:cga-shapes` deleted the shipped shapes graph (holonic#106). The layer writers `add_interior`, `add_boundary`, `add_projection`, and `add_context` write the same binding through their `graph_iri` argument, and `remove_holon` releases it as `remove_layer` does. Those five methods shipped before 0.9.0.

**Decision.**

- `register_layer` raises `ValueError` and writes nothing when `graph_iri` is the dataset's registry graph or one of the ontology graphs `urn:holonic:ontology:cga` and `urn:holonic:ontology:cga-shapes`. The check compares string forms, as the registry check of `add_portal` and `add_portal_template` does (D-0.9.0-13), and runs after `_validate_iri` and before any write. The ontology graph IRIs are refused whether or not the dataset loaded the ontology.
- `remove_layer` raises `ValueError` and changes nothing for the same IRIs, before it reads the registry, whichever writer bound the graph. A layer writer's binding to one of these graphs stays in the registry, and the graph is not deleted.
- The private method `_refuse_a_dataset_graph` makes the check for both methods. The private mapping `_ONTOLOGY_GRAPH_FILES` names the ontology graphs and their files, and `_ontology_graphs` reads it.
- The layer writers and `remove_holon` are unchanged. holonic#112 tracks them.

Specified in R9.45 and R9.46.

**Alternatives considered.** (a) Refuse the graphs in the layer writers as well. Not adopted in this record, because the layer writers are released methods and a refusal there is a Breaking change for the maintainer to decide in holonic#112. (b) Let `remove_layer` remove the binding and keep the graph, as it does for a graph another holon binds. Rejected, because the rule for a kept graph deletes from it every triple whose subject is the holon and whose predicate is outside the PROV-O namespace, and for the registry those triples are the holon's own registration. The rule would need an exception for the registry. A refusal can later be relaxed to an unbinding without breaking a caller; the reverse change would break one. (c) Make `_release_layer_graph` keep these graphs, which covers `remove_holon` as well. Not adopted, for the reason in (b), and because `remove_holon` is a released method whose change belongs with the layer writers in holonic#112. (d) Refuse every IRI in the `urn:holonic:ontology:` namespace. Rejected, because that namespace names ontology terms, and the dataset loads only the two graphs.

**Rationale.** The registry holds every holon's registration, and the ontology graphs hold the vocabulary and shapes the dataset loads at construction. `Q.IS_SEALED_PORTAL` reads `rdfs:subClassOf` axioms from any named graph, which includes those of `cga.ttl`. A layer binding exposes a graph to deletion by `remove_layer`, so `register_layer` does not bind either kind of graph and `remove_layer` does not release one. The layer writers still bind them, and holonic#112 holds that path. Both methods are new in 0.9.0, so the refusal changes no released behavior.

**Implications.**

- `add_boundary(h, "", graph_iri=registry_iri)` followed by `remove_holon(h)` still deletes the registry, as on 0.8.0. holonic#112 tracks it.
- `remove_layer` cannot remove a layer writer's binding to one of these graphs. `HolonicDataset.update` can delete the binding triples.

### D-0.9.0-17 -- A portal's statements are read from the registry and its owners' boundaries

Amends D-0.9.0-3, D-0.9.0-7, D-0.9.0-8, D-0.9.0-9, D-0.9.0-10, D-0.9.0-11, D-0.9.0-12, and D-0.9.0-15.

**Context.** holonic read the statements about a portal or template from every named graph. A holon's interior receives what traversals into that holon deliver, so one holon's data could change another holon's portal. A `cga:sourceLayer cga:DatasetRole` triple in any interior widened a portal or template to the whole dataset, and a second `cga:sourceHolon` there redirected its scope, with the outcome chosen by store order (holonic#83). A `cga:constructQuery` in an unrelated interior replaced a portal's query when it sorted first (D-0.9.0-10). One `rdfs:subClassOf` axiom from a portal class to `cga:SealedPortal` or `cga:IconPortal` in any interior sealed or emptied every portal of that class (holonic#107, D-0.9.0-7, Implications). holonic#108 asked which graphs may declare a portal or template and offered three options. On 2026-12-09 the maintainer confirmed option B on holonic#117, in the reading that the comment of 2026-12-07 on holonic#108 gave it: only the registry and the boundary graphs bound to a portal's source holon, or to the holon that offers a template, declare it (comments 7568249845 and 7568417880). The second comment also confirmed the rules for combining the declaring graphs, for conflicting queries, for `update_portal`, and for the layer bindings.

**Decision.**

- The owners of a template are the holons that the registry states offer it with `cga:offersTemplate`. The owners of a portal, and of a template that no holon offers, are the holons that the registry states as its `cga:sourceHolon`, or, when the registry states no `cga:sourceHolon` for it, each holon that a graph the registry binds to that holon with `cga:hasBoundary` states as its `cga:sourceHolon`.
- The graphs that declare a portal or template are the registry graph and each graph that the registry binds with `cga:hasBoundary` to one of its owners. A graph that the registry binds to a holon with `cga:hasInterior`, `cga:hasProjection`, or `cga:hasContext` declares nothing, whatever other binding it has. Another holon's boundary and a graph that the registry binds to no holon declare nothing. A boundary that names its own holon as the source of a portal or template for which the registry states a different `cga:sourceHolon` is another holon's boundary, so it declares nothing. The bindings and the `cga:offersTemplate` triples are read from the registry graph only.
- Discovery (`find_portals_from`, `iter_portals_from`, `find_portals_to`, `iter_portals_to`, `find_portal`, `find_traversable_portal`, `find_path`, `find_portal_templates`, `get_portal_template`, `list_portals`, `get_portal`, `holon_neighborhood`, `summary`), the portal count of `holarchy_summary`, the portal walks of `resolve`, `is_traversable`, `traverse_portal`, `traverse`, `dry_run`, and `traverse_template` read a portal's or template's `rdf:type` values, `cga:sourceHolon`, `cga:targetHolon`, `cga:sourceLayer`, `cga:constructQuery`, `rdfs:label`, `cga:servesCapability`, and `cga:isTraversable` only from its declaring graphs.
- The declaring graphs are read together. A portal or template is blocked when one of them types it `cga:SealedPortal` or a subclass of it, or states for it a `cga:isTraversable` value other than the `xsd:boolean` `true`. It is an icon portal when one of them types it `cga:IconPortal` or a subclass of it. A discovered endpoint pair, its label, query, types, and capabilities come from one declaring graph that states the pair, as R4.6 decides capabilities, and the pairs and values of all declaring graphs are joined.
- `traverse_portal`, `traverse`, `dry_run`, and `traverse_template` raise `ValueError` and run no query when the declaring graphs state more than one `cga:sourceHolon`, more than one IRI value of `cga:sourceLayer`, or, in two of them, different sets of `cga:constructQuery` values. Where every declaring graph that states a query states the same set, the smallest query runs, as D-0.9.0-10 states.
- A type counts as a subclass of `cga:Portal`, `cga:SealedPortal`, or `cga:IconPortal` only through an `rdfs:subClassOf` chain that the registry graph or `urn:holonic:ontology:cga` states, matched within one of the two as D-0.9.0-7 matches it within one graph.
- `update_portal` deletes each old value from every graph, as before, and writes the new query, label, and type to the registry and to every graph that states the portal's `cga:sourceHolon` and `cga:targetHolon` and that the registry does not bind as an interior, projection, or context.
- When `remove_holon` or `remove_layer` deletes the layer graph that declared a portal, the registry mirror is kept only when a graph that is not deleted, not the registry, and not bound as an interior, projection, or context still states the declaration (D-0.9.0-6, D-0.9.0-11).
- The reads of the `cga:PortalTemplate` type by which `traverse_portal` and `remove_portal` refuse a template, `add_portal` and `add_portal_template` refuse an IRI, and discovery excludes a template, and the layer bindings that scope a traversal, are unchanged and still read every graph (holonic#116).

Specified in R4.8, with R4.2, R4.5, R4.7, R9.20, R9.24, and R9.45 amended.

**Alternatives considered.** (1) The reading this pull request first built: the declaring graph as holonic#108's issue body worded option B: every graph that states the portal's source and target, other than interiors, projections, and contexts, with the registry read only when no other graph declares the portal. Rejected because another holon's boundary and a graph that no holon binds could then declare a portal by restating its endpoints, so a traversal whose `inject_into` names such a graph could widen, close, redirect, or replace a portal, and because the registry fallback stopped reading a sealed type or a query that `update_portal` had written to the registry only. (2) Exclude only interiors; rejected because a projection is written by `project_holon` and a context by every traversal's provenance, so each carries another holon's data as an interior does. (3) Read the registry only, as option A of holonic#108 states for discovery; rejected because a boundary graph registered with `register_layer` would then declare nothing, and R9.46 requires a `cga:isTraversable false` in such a boundary to block. (4) Read the boundary in preference to the registry, or the registry in preference to the boundary, when both state a value; rejected because either order lets one graph's value hide the other's sealing or closing, where reading both fails closed. (5) Run the smallest of all queries the declaring graphs state, as D-0.9.0-10 states; rejected because a query added to one declaring graph would then replace the query of another when it sorts first. (6) Raise whenever the declaring graphs state more than one CONSTRUCT query, as the comment of 2026-12-07 on holonic#108 proposed; rejected because `add_portal_template` writes a second query given in `extra_ttl` to the boundary and to the registry (R4.7), so data holonic's writers produced would stop traversing. (7) Make each holon whose bound boundary names it as source an owner even when the registry states another source, as the head of 2026-12-09 did; rejected because another holon's boundary then seals, closes, redirects, or replaces the query of a portal the registry assigns to a different holon. (8) Make a template's source holon an owner beside its offering holon; rejected because the source holon then decides the scope of a template that another holon offers over its data. (9) Read subclass axioms only from `urn:holonic:ontology:cga`; rejected because D-0.4.2-5 invites downstream portal classes and R4.5 recognizes them, and their axioms then have no graph to live in. (10) Read subclass axioms from the declaring graphs; rejected because an axiom states a class, not a portal, and one boundary's axiom would then reach every portal of the class that boundary declares while not reaching the same class elsewhere. (11) Write `update_portal`'s new values to the declaring graphs only; rejected because a graph passed to `add_portal` as `graph_iri` that no holon binds would then keep no query after an update deleted the old one.

**Rationale.** A portal is structure, and D-0.3.3-1 places structure in the registry, which holonic's writers own. A holon's boundary is the graph through which that holon states its own portals, so the boundaries of a portal's owners are the only other graphs read. The registry's `cga:sourceHolon` names a portal's owner when it states one, so another holon cannot become an owner by naming itself as source in its own boundary. Interiors, projections, contexts, other holons' boundaries, and unbound graphs hold what traversals and callers write there, so none of their statements about a portal, as R4.8 lists them, decides it. The reads of the `cga:PortalTemplate` type and of the layer bindings still read every graph (holonic#116), and `traverse_portal(inject_into=g)` can write into a declaring graph (holonic#119). Reading the registry and the owners' boundaries together keeps every sealing and closing statement in force, so a disagreement between them blocks or refuses rather than widens.

**Implications.**

- Data written by `add_portal` and `add_portal_template` reads as before. Its registry copy is a declaring graph, and the boundary is one too when the registry binds it to the source or offering holon.
- `add_portal` writes to `<source>/boundary` without binding it, and `add_portal_template` writes to `<holon>/boundary` without binding it (R4.7). Until a layer writer or `register_layer` binds that graph, statements added to it by hand are not read, and the registry copy is.
- Statements in an interior, projection, or context, in another holon's boundary, or in a graph no holon binds are no longer read. Subclass axioms outside the registry and the ontology graph are no longer read. MIGRATION.md gives the queries that list them.
- `update_portal` in 0.6.0 to 0.8.x wrote a new query or label to the registry only. It wrote a new type to the registry only in 0.6.0, and from 0.7.0 also to one other graph that states the portal's `cga:sourceHolon`. A portal that it sealed carries the sealed type in the registry, which is read, so the portal stays sealed, and an updated query or label is read from the registry.
- `find_portals_to` and the inbound walk of `resolve` read the same declarations as outbound discovery.
- `cga:PortalTemplateShape`, `cga:SealedPortalShape`, and the other shapes validate the registry. A statement that only a bound boundary holds is read and not validated.
- `traverse_portal(p, inject_into=g)` writes into any graph the caller names. A graph that is the registry or a boundary of one of a portal's owners declares that portal (holonic#119).

### D-0.9.0-18 -- A fail-closed traversal validates the projection before it writes it

Amends D-0.6.0-1, D-0.9.0-5, and D-0.9.0-14, and replaces the delta rollback of C2 (0.8.0, `docs/MIGRATION.md`) for these paths.

**Context.** `traverse` and `traverse_template` with `fail_on_breach=True` wrote the projection into the target interior with `post_graph`, validated the target's membrane, and on a breach removed the triples they had added. Since 0.8.0 (C2 in `docs/MIGRATION.md`) the removal was a `DELETE DATA` of the delta between the projection and the interior read before the write, so that a concurrent writer's triples survive it. `DELETE DATA` cannot name a blank node already in the store, so every injected triple that contains a blank node stayed after a breach (holonic#118). When validation raised instead of reporting, for example `ShapeTargetError`, the injected triples stayed as well (holonic#101). `MembraneValidator.validate_membrane` builds its data graph in Python as the union of the holon's interior graphs, so the projection can join that union without being written.

**Decision.**

- For `traverse` and `traverse_template` with `fail_on_breach=True`, validating the projection before writing it replaces the delta rollback of C2. When membrane validation fails or raises, `KeyboardInterrupt` included, the projection is not written and the target interior is unchanged.
- With `fail_on_breach=True`, `_deliver` reads the target interior, computes the delta that the untargeted-type check of D-0.9.0-2 reads, and passes the projection to `MembraneValidator.validate_membrane` as `pending`, with the target interior as `pending_graph`. Validation adds `pending` to the data graph, and also to the shapes graph when `pending_graph` is a boundary graph of the target as well as an interior (D-0.9.0-11 allows one graph in both roles), so the result is the one validation after the write would give. Validation writes nothing to the store. `_deliver` writes the projection with `post_graph`, and refreshes the interior's metadata when `metadata_updates="eager"`, only when validation returns a health other than COMPROMISED.
- The `on_validation` hooks run inside validation, so with `fail_on_breach=True` they now run before the projection is written. The `MembraneResult` they receive describes the interior with the projection, as before. The `on_traversal` hooks still run after the write.
- With `fail_on_breach=False`, `_deliver` writes the projection before it validates, as before, and keeps it whatever validation reports or raises.
- `_rollback_injection` is removed, because no path writes a projection that it later removes. `rollback_traversal` (R9.34) is unchanged.
- The registration of `<target>/interior` and the projection hash are written as before: the registration before validation, which holonic#113 tracks, and the hash only after validation passes (E2). A refused traversal into a target with no registered interior therefore writes three registry triples, `<target> cga:hasInterior <target/interior>`, `<target/interior> a cga:HolonicGraph`, and `<target/interior> cga:graphRole cga:InteriorRole`, and nothing to `<target/interior>`.
- With `fail_on_breach=True` the steps D-0.9.0-5 lists run in the order hash comparison, layer registration, validation, injection, with no rollback.

Specified in R9.28.

**Alternatives considered.** (a) Keep the delta rollback of C2 and apply it on a raise as on a breach, as #115 first did. Rejected because it keeps every injected triple that contains a blank node: SPARQL Update cannot name a stored blank node, and the Fuseki backend's `post_graph` stores fresh blank nodes, so the rollback cannot delete them by identity. (b) Keep (a) and state the limit in R9.28, the CHANGELOG, and Known issues, as #115 did at `9ec3a82`. Rejected because the requirement would then state that a fail-closed traversal leaves data in the target that its membrane rejected, which contradicts rule 3 of `AGENTS.md`. (c) Delete the injected blank-node triples by pattern, with the blank nodes as variables. Rejected because the pattern also matches a structurally equal subgraph that the interior held before the call or that another writer added during it. (d) Restore a snapshot of the interior with `put_graph`, as D-0.6.0-1 decided. Rejected for the reason C2 replaced it: the whole-graph write removes a concurrent writer's triples. (e) Skolemize the projection's blank nodes before writing it, so that the delta rollback can name them. Rejected because it changes the triples a traversal writes, which rule 4 of `AGENTS.md` treats as a migration. (f) Add `pending` to the data graph only. Rejected because, when the receiving interior is also a boundary graph of the target, a projected shape or `cga:permitsType` would not take part in the validation that decides the write and would take part in every validation after it: a traversal could write a projection that leaves the target COMPROMISED, or be refused for one that validation after the write accepts.

**Rationale.** A write that does not happen needs no undo. Validation already builds the interior's union in memory, so the projection joins it there without a write, and the outcome no longer depends on whether the store can name what was written.

**Implications.**

- A `fail_on_breach=True` call no longer needs exclusive access to the target interior for a projection that carries blank nodes, which `docs/MIGRATION.md` required for C2. A triple another writer adds to the target interior between validation's read and the write is not validated together with the projection.
- A hook registered with `on_validation` that reads the target interior during a `fail_on_breach=True` traversal sees the interior without the projection. CHANGELOG lists this under Breaking.
- On a breach or a raise the target interior's metadata is not refreshed, because the interior did not change.

### D-0.9.0-21 -- An IRI read back from the store is skipped in a bulk operation and refused as the subject of a call

**Context.** Caller Turtle can store an IRI that `validate_iri` rejects, such as one that holds `>`, by writing the character as a `\u` escape, because the parser decodes the escape and no `add_*` method sees the IRI. 0.8.0 (S3) routed most read-back IRIs through `_bind_iri`, which raises `ValueError` for such an IRI. The audit of `c06a056` (holonic#128, item 1) found sites that still placed a read-back IRI in query, update, or Turtle text: the metadata refresh, `remove_holon` and `remove_traversal_specification`, `update_portal`, the traversal's write of the target interior binding, the surface reports of `collect_audit_trail`, `derivation_chain`, `portal_traversal_history`, `get_holon`, `CustomSPARQL`, and `FusekiBackend.graph_exists`. Some of these sites handle one IRI that the caller named, and others handle every IRI a query returns. A store written by 0.8.x can also hold an IRI with a control from U+007F to U+009F, which a SPARQL IRIREF admits and which `validate_iri` rejects since holonic#70.

**Decision.**

- A site that places an IRI read back from the store in query, update, or Turtle text checks it for a character that a SPARQL IRIREF excludes: `<`, `>`, `"`, `{`, `}`, `|`, `^`, a backtick, a backslash, or U+0000 to U+0020. `_is_iriref` is the check and `_bind_stored_iri` raises `ValueError` when it fails. `validate_iri` keeps its stricter set, which also excludes U+007F to U+009F, for an IRI a caller passes in, and a read-back site that checked the IRI against that set before this record keeps the check, so an IRI with such a control has the outcome it had there. Those sites bind the IRI with `_bind_iri`, as `get_holon`'s layer queries and the surface report's holon do, or filter it with `_is_safe_iri`: the template filter of `remove_holon`, the checks of portal discovery that a portal can be named (`_names_an_iri` and `_nameable`), and `_portal_classes_among`. Each of the filters leaves out an IRI with a control from U+007F to U+009F.
- **Skip.** When the IRI is one item of an operation over many, the operation leaves it out and continues: a class in the class inventory, a portal `remove_holon` collects, a boundary graph of a surface report, a participating holon of `collect_audit_trail`, and a holon of `holarchy_to_yfiles(show_internals=True)`. The last two read each holon through a site that keeps `_bind_iri`, so they leave out a holon whose IRI `validate_iri` rejects. The triples that state the IRI are kept.
- **Refuse.** When the IRI is what the call reads or writes, the call raises `ValueError` and changes nothing: the holon of `get_holon` and of `derivation_chain`, the source and target of `portal_traversal_history`, the candidate of `CustomSPARQL`, the graph of `FusekiBackend.graph_exists`, the specification of `remove_traversal_specification`, the graph a layer binding names, and the target interior of a traversal.
- A removal that can name the stored values with a graph pattern does so and checks nothing: `update_portal`, `remove_portal`, and `remove_portal_template` remove a portal's stored values with `DELETE { GRAPH ?g ... } WHERE { GRAPH ?g ... }`.

**Alternatives considered.** (a) Refuse in every case, so that one unsafe IRI anywhere in the store makes a bulk operation raise. Rejected because the caller of a bulk operation did not name the IRI and cannot avoid it: one triple in any graph would make the metadata refresh of that graph, `remove_holon` of an unrelated holon, or the whole audit trail raise, and the eager metadata refresh would raise inside every `add_*` call that writes such a graph. (b) Skip in every case, returning an empty result for a holon or portal the caller named. Rejected because an empty result for a named subject reads as "no such data", while the store holds data the call cannot express. (c) Use `validate_iri` at the read-back sites. Rejected because it changes the outcome for an IRI with a control from U+007F to U+009F, which 0.8.x read and wrote, and which a SPARQL IRIREF admits. (d) Escape the IRI instead of checking it. Rejected because SPARQL decodes a `\u` escape before it parses the query, so an escaped `>` ends the IRI as the raw character does, and percent-encoding the character names a different IRI.

**Rationale.** A bulk operation answers a question about the store, and an item it cannot express is left out of the answer, as `remove_holon` already left out a template IRI that `validate_iri` rejects. A call about one subject answers a question about that subject, and a subject it cannot express makes the answer impossible, so the call says so.

**Implications.**

- A portal stored under an IRI the check rejects is not removed by `remove_holon`, and `remove_portal` rejects its IRI, so only a store-level delete removes it. Discovery returns such a portal with `is_traversable` false, because a query cannot name it (D-0.9.0-9), so `find_path` and `traverse` do not use it.
- holonic#87 expects `remove_holon` to refuse such a portal before it changes the store. Under this record it skips the portal and removes the holon.
- A layer graph the check rejects still makes `remove_holon` raise part-way, as in holonic#87's second case, because the layer removal binds the graph with `_bind_iri` after it has removed the holon's portals.

### D-0.9.0-19 -- A deleted layer graph loses only its own registry triples

Amends D-0.9.0-11.

**Context.** `_release_layer_graph` deleted every registry triple whose subject is the IRI of a layer graph it deletes, as D-0.9.0-11 decided ("deleted with its registry triples"). That IRI can also name a holon or a portal. `add_interior("urn:holon:a", ttl, graph_iri="urn:holon:a")` followed by `remove_layer("urn:holon:a", "urn:holon:a")` removed the registration of the holon that R9.45 says the call keeps: `get_holon` then returned `None`, and `remove_holon` returned `False` and left the holon's other layer graphs in the store. A layer graph named by another holon's IRI unregistered that holon, and one named by a portal's IRI removed the portal's registry mirror (holonic#128, item 4). `remove_holon` releases each layer graph through the same helper, and 0.8.0's `remove_holon` ran the same deletion.

**Decision.**

- A deleted layer graph loses from the registry the triples that describe it as a graph: `rdf:type` with the object `cga:HolonicGraph`, every `cga:graphRole` value, its metadata `cga:tripleCount`, `cga:lastModified`, and `cga:refreshedAt`, and the `cga:ClassInstanceCount` records whose `cga:inGraph` is the graph. Every other registry triple whose subject is the graph's IRI stays.
- The rule applies to `remove_layer` and `remove_holon`, which share `_release_layer_graph`.
- A `cga:ClassInstanceCount` record whose IRI is the deleted graph's IRI keeps its `cga:refreshedAt`, because that value describes the record and not the graph. The deleted graph's own `cga:refreshedAt` value has the same subject and predicate, so the registry cannot tell the two apart, and the graph's value stays as well. Until the graph that owns the record is refreshed again, its `class_inventory` can then list the record's type twice.
- `remove_holon` deletes the removed holon's own registry triples in a later step. When another registered holon binds a graph whose IRI is the removed holon's IRI, that step keeps the graph's typing and metadata, because R9.20 keeps every layer graph another holon binds.

**Alternatives considered.** (a) Keep deleting every registry triple about the graph unless the registry types the IRI `cga:Holon` or states a `cga:sourceHolon` for it. Rejected because the exception lists the kinds of resource holonic names today, and a registry statement of any other kind about the IRI would still be deleted with a graph that it does not describe. (b) Delete only the triples holonic's writers emit about a graph: the type `cga:HolonicGraph`, the four layer-registration roles, and the metadata. Rejected because another `cga:graphRole` value would then outlive the graph it describes; `cga:graphRole` has the domain `cga:HolonicGraph`, so each value describes a graph whoever wrote it. (c) Refuse a graph IRI that names a holon or a portal. Rejected because the layer writers accept such an IRI, so a refusal in `remove_layer` would leave a binding that no call removes. (d) Also delete `rdf:type cga:LayerGraph`. Not adopted, because no writer emits that typing and the ontology audit registers `cga:LayerGraph` as a term the library does not instantiate; a caller's `cga:LayerGraph` typing of a deleted graph stays, as any other caller statement does.

**Rationale.** R9.45 names what a deleted graph takes with it: its registry typing, its metadata, and its `cga:ClassInstanceCount` records. R9.20 names the same for `remove_holon`. Selecting those triples by predicate, and by object for `rdf:type`, deletes what describes the graph and keeps what describes another resource under the same IRI.

**Implications.**

- A registry triple about a deleted graph's IRI that is neither graph typing nor metadata, such as a label a caller wrote, stays after `remove_layer` or `remove_holon`. Before, it was deleted.
- `MetadataRefresher.forget_graph` deletes the same three metadata predicates and the same records, and keeps the typing.
- Before, `remove_holon` of a holon whose IRI named a graph that another holon binds deleted that graph's typing and metadata from the registry; the graph stayed bound without them.

### D-0.9.0-20 -- Two values of `cga:untargetedTypeSeverity` refuse membrane validation

**Context.** `untargeted_policy` read the holon's `cga:untargetedTypeSeverity` with `Graph.value` over the union of its boundary graphs, which returns one of the values when several are stated. With `sh:Info` and `sh:Violation` both stated, whether `traverse(fail_on_breach=True)` wrote an injected node no shape targets or raised `MembraneBreachError` depended on the hash seed of the process when both values sat in one graph, and on the order of the boundary graphs when they sat in two (holonic#128, item 6). R3.7 says the declared value is resolved as R3.6 resolves a SHACL severity. R3.6 classifies the one severity of a result and says nothing about a subject with two.

**Decision.**

- `untargeted_policy` reads every value of `cga:untargetedTypeSeverity` whose subject is the holon in the union of its boundary graphs. With two or more distinct values it raises `ValueError` naming the holon and the values. One value, stated in one graph or in several, is resolved as before.
- `validate_membrane`, `validate_all`, `dry_run`, and every traversal that validates read the policy, so each raises. A traversal with `fail_on_breach=True` raises before it writes the projection (D-0.9.0-18). One with `fail_on_breach=False` writes the projection before it validates and keeps it, as D-0.9.0-18 decides for a validation that raises.
- The check runs whether or not validation finds an untargeted node.

Specified in R3.7.

**Alternatives considered.** (a) Resolve each value as R3.6 does and apply the most severe. Deterministic, and it fails closed. It is the narrower of the readings, so rule 3 of `AGENTS.md` ("A value holonic does not recognize refuses rather than defaults to a wider reading") does not exclude it. Not adopted, because it chooses a reading the boundary does not state, and because a refusal leaves both choices open: a refusal can later be relaxed to this rule without breaking a holon that declares one value, while the reverse change would break a holon that declares two. (b) Refuse only when the values resolve to different labels, so that `sh:Violation` with a custom severity IRI passes as Violation. Rejected because the rule would then depend on R3.6's mapping, and a boundary that states two terms for one setting is ambiguous whichever label they map to. (c) Raise only when validation finds an untargeted node. Rejected because whether a validation succeeds would then depend on the data validated, and the ambiguity lies in the boundary.

**Rationale.** A holon's untargeted-node severity is one setting. Two values in its boundary graphs leave the setting undecided, and any rule that picks one makes the outcome depend on something the boundary does not state.

**Implications.**

- A holon whose boundary graphs state two values, for example a shared boundary and a holon's own boundary that each declare one, cannot be validated until one value is removed. `validate_all` raises at that holon.

### D-0.9.0-22 -- The ontology's version follows the package version

**Context.** The ontology header of `cga.ttl` states `owl:versionInfo` and `dcterms:modified`, and the header comments of `cga.ttl` and `cga-shapes.ttl` name a version. Earlier releases set these values inconsistently. At the tag `v0.3.0`, `cga.ttl` states `owl:versionInfo "0.3.0"` and no `dcterms:modified`, and both header comments say v0.3.0. 0.4.0 changed `cga.ttl`, and 0.4.2 changed both files, and each left `owl:versionInfo` and both header comments at 0.3.0. 0.4.3 changed both files and replaced the stale values: `owl:versionInfo "0.4.3"`, `dcterms:modified "2026-04-22"`, and v0.4.3 in both header comments. The repository has no `v0.4.3` tag; these values first appear in commit `050a5c3`, which carries 0.4.3 and 0.5.0 together. 0.5.0 changed `cga.ttl` again in commits `32e739c` and `f65c18b`, and 0.7.0 changed both files, each without updating the values. 0.7.0's change to `cga.ttl` (commit `9fe76d6`) rewrote 33 annotation triples. No release from 0.5.0 to 0.8.0 updated the values, so each shipped files that named 0.4.3. 0.9.0 changes both files (holonic#128). The maintainer stated the rule below in holonic#139, comment 7599991159.

**Decision.**

- From 0.9.0 on, `owl:versionInfo` in `cga.ttl` and the version in the header comments of `cga.ttl` and `cga-shapes.ttl` are the package version of the release.
- For 0.9.0, `dcterms:modified` in `cga.ttl` is the release date. When the 0.9.0 tag lands after 2026-12-10, the release commit changes it to that date without a further confirmation.

**Alternatives considered.** (a) Set the values to the last release that changed the ontology, as 0.4.3 did. Not adopted, because the maintainer's rule ties them to the package version. (b) Leave the values as they were. Not adopted, because the files would go on naming a release whose ontology they do not hold.

**Rationale.** Comment 7599991159 states the rule and gives no reason for it. The following reason is the author's of this entry, not the maintainer's. `_load_ontology` keeps an ontology graph that a store already holds, so a persistent store keeps the ontology of the release that loaded it. When the version follows the package version, the `owl:versionInfo` that a store's `urn:holonic:ontology:cga` graph states names that release, and the upgrade steps in `docs/MIGRATION.md` can be matched against it.

**Implications.**

- A release that changes no term still changes `owl:versionInfo` and the two header comments.
- holonic#139, comment 7599991159, does not state whether `dcterms:modified` changes in a release that leaves the ontology unchanged.

## 0.10.0 -- Layers held by reference

### D-0.10.0-1 -- A store may hold a layer graph by reference, read-only

**Context.** `RdflibBackend.put_graph` copies every triple of the graph it is given, and so does rdflib's `Dataset.graph` when it is given a graph. A caller that has built an rdflib graph and registers it with `register_layer` (D-0.9.0-15) therefore holds the graph twice, and pays for the copy even when nothing writes to the layer. A holarchy with one holon per version of a model pays once per version (holonic#165). holonic#53 asks for the same thing of another store: interiors that live elsewhere, are read through holonic, and are read-only.

**Decision.**

- `AbstractHolonicStore` gains two methods with defaults. `reference_graph(graph_iri, graph)` holds an rdflib graph as a named graph in place. The default raises `UnsupportedOperationError`. `read_only_graphs()` returns the IRIs of the graphs the store refuses to write. The default returns an empty set. Neither is added to the `HolonicStore` protocol, so a store that satisfies the protocol alone stays valid, and the library reads a store without `read_only_graphs` as one that refuses no graph.
- `RdflibBackend` implements both for the dataset it creates. Its rdflib store reads a referenced context from the caller's graph. A backend constructed with a `dataset` raises `UnsupportedOperationError`, because that dataset's store is the caller's. `FusekiBackend` keeps the defaults, because a server cannot read a graph in the client's memory.
- **Registration is unchanged.** `register_layer` binds the graph, in any role, with the triples R9.46 states. The registry does not state that the layer is held by reference.
- **Read-only.** `put_graph`, `post_graph`, and `parse_into` to a referenced graph raise `ReadOnlyGraphError` whatever they would write. A SPARQL update raises it when it would add a triple to the graph, remove one, or clear it. The layer writers, `add_portal`, `store_as`, and a traversal into the graph raise it through those methods.
- **Removal.** `delete_graph` and `DROP GRAPH` drop the reference and leave the caller's graph as it is, so `remove_holon` and `remove_layer` release a referenced layer by the rules of D-0.9.0-6 and D-0.9.0-11. An operation that would edit a read-only graph raises `ReadOnlyGraphError` before its first write: `remove_portal`, `remove_portal_template`, `update_portal`, and `remove_holon` when such a graph states the portal or template, `remove_holon` and `remove_layer` when another registered holon keeps the graph and it states a triple they delete about the removed holon, and `rollback_traversal` when a referenced interior states a projected triple. `remove_layer` first releases a boundary that no other holon binds.
- **The caller keeps the graph.** A change the caller makes to it is seen by the next read. holonic is not told of the change, so graph metadata is stale until `refresh_metadata`.
- **One graph, several IRIs.** Two holons may reference one graph under two IRIs. `GRAPH ?g` finds it under each, and the union of all graphs holds each triple once, as rdflib does for copies.

Specified as R9.47.

**Alternatives considered.** (a) A `copy=False` parameter on `put_graph`. Rejected because `put_graph` replaces a graph's content and leaves the graph writable, and this operation does neither, and because the parameter would enter the mandatory protocol that every store implements. (b) A graph argument on `register_layer` or on the layer writers. Rejected because D-0.9.0-15 keeps content in the store's methods and registration in the registry, and rejected a graph argument for that reason. (c) Copy the graph at the first write. Rejected because the write would then succeed on a copy the caller does not see, and because holonic#53 needs a refusal. (d) Let writes through to the caller's graph. Rejected because two holons can reference one graph, so a write through one holon would change the other (rule 3 of `AGENTS.md`). (e) Load a graph when it is first read. Not adopted: the lookups that use `GRAPH ?g` read every named graph, so every graph would be loaded by the first lookup. (f) Skip a read-only graph when a removal deletes statements from every graph that holds them. Rejected because a portal a referenced boundary declares would then still be found after `remove_portal` returned `True`. (g) State `cga:materializationMode` for the holon. Rejected because its domain is `cga:Holon` and a holon can hold some layers by reference and copy others, because `cga.ttl` defines its values only by naming them, and because a referenced graph is an ordinary graph to every reader of the dataset.

**Rationale.** Whether the store copied a graph is a property of the store and not of the holarchy, so it belongs beside `put_graph` and has no triple. A graph read in place is safe to share only when nothing writes to it, and a refusal before the first write leaves the caller a dataset it can still use. Rule 1 of `AGENTS.md` keeps state out of Python. A reference adds none that the holarchy depends on: the in-memory store is Python memory whether or not it copied the triples, and the binding of the layer stays in the registry.

**Implications.**

- A referenced graph lives as long as the process. A caller that needs the dataset to outlive the process, or to be written, uses `put_graph`.
- `get_graph` still returns a copy, so an operation that calls it, membrane validation among them, still copies a referenced layer while it runs.
- A SPARQL update that names a read-only graph after other graphs can have changed those before it raises, as after any error rdflib raises during an update.
- `RdflibBackend` depends on the methods rdflib's `Memory` store overrides from `Store`. A change to them in an rdflib release is caught by `test_reference_graph.py`.
- The Flexo backend of holonic#53 can state its read-only interiors through `read_only_graphs()` and raise `ReadOnlyGraphError`.
