# Change Log

All notable changes to this project will be documented in this file.

## [Unreleased]

## [0.9.0] - 2026-12-11

### Breaking

Each section of `docs/MIGRATION.md` under "0.8.x → 0.9.0" has an entry
below, and the section gives the migration. An entry marked Provisional rests
on a clause listed under Known issues.

- **Statements outside a portal's declaring graphs are not read** (R4.8,
  D-0.9.0-17; holonic#83, holonic#107, holonic#108). A statement about a
  portal or template in an interior, a projection, a context, another holon's
  boundary, or a graph the registry binds to no holon is not read when holonic
  discovers, lists, checks, or traverses the portal or template. In 0.8.x
  such a statement could widen, redirect, or seal a portal, replace its query,
  or declare a portal. A traversal can still write such a statement
  into a declaring graph or make a graph a holon's boundary, because the layer
  bindings that select a traversal's target interior and a holon's boundaries
  are read from every graph (holonic#116, holonic#121), so data delivered or
  stored for one holon can still change another's portal or membrane (Known
  issues). Traversal raises `ValueError` and runs nothing
  when the declaring graphs state more than one `cga:sourceHolon`, more than
  one IRI `cga:sourceLayer`, or different CONSTRUCT queries. 0.9.0
  reads an `rdfs:subClassOf` axiom toward a portal class, which 0.8.x did not
  read, only from the registry and `urn:holonic:ontology:cga`. When `remove_holon` or `remove_layer`
  deletes the graph that declared a portal, the registry mirror is kept only
  when a remaining graph other than the registry, an interior, a projection,
  or a context still states the declaration, so a copy in another holon's
  boundary or in an unbound graph still keeps it. MIGRATION section: "A
  portal's statements are read only from the graphs that declare it".
- **`update_portal` writes to every graph that states the portal** (R4.8,
  D-0.9.0-17). It writes a new query, label, or type to the registry and to
  every graph that states the portal's `cga:sourceHolon` and
  `cga:targetHolon`, other than a holon's interior, projection, or context.
  In 0.6.0 to 0.8.x it wrote a new query or label to the registry only, and
  a new type to the registry only in 0.6.0 and from 0.7.0 also to one other
  graph that states the portal's `cga:sourceHolon`. A boundary graph that
  declares the portal now holds the updated values.
- **`update_portal` removes a stored type that is a blank node or a literal**
  ([#128](https://github.com/zwelz3/holonic/issues/128), item 1). With
  `portal_type`, it removes every `rdf:type` value of the portal other than
  `cga:Portal` from every graph that states one, and then writes the new type.
  In 0.8.x it placed each stored type between `<` and `>` in a `DELETE DATA`
  update, which removed an IRI type and left a blank-node or literal type in
  place. A literal type that holds a space made it raise `ParseException`
  after it had removed the IRI types it reached before that literal. Which
  types those were depends on the order of the query's rows, and can be none.
  MIGRATION
  section: "`update_portal` removes a stored type that is a blank node or a
  literal".
- **Shapes with SPARQL-based targets apply, and SHACL rules do not run**
  (R3.4, R3.7, D-0.9.0-14). A boundary shape with an `sh:SPARQLTarget`, or
  with an instance of an `sh:SPARQLTargetType`, was skipped in 0.8.x and now
  applies, so its violations lower membrane health and make
  `traverse(..., fail_on_breach=True)` raise `MembraneBreachError`.
  `sh:expression` constraints apply as well. A shape whose targets cannot be
  evaluated raises `ShapeTargetError`, where 0.8.x ignored it. The boundary's
  `sh:rule` triples do not run, and each validation logs a warning that
  counts them. Provisional: R3.4, R3.7. MIGRATION section: "Shapes with
  SPARQL-based targets apply, and SHACL rules do not run".
- **`add_portal` and `add_portal_template` refuse the registry graph** (R4.1,
  D-0.9.0-12, D-0.9.0-13). Each raises `ValueError` and writes nothing when
  `graph_iri`, or the default `<holon>/boundary`, is the registry graph's IRI.
  Provisional: R4.1. MIGRATION sections: "`add_portal` refuses the registry
  graph, and a sealed template subclass is reported" and
  "`add_portal_template` refuses the registry graph, and `cga:isTraversable`
  must be a boolean".
- **Registry validation reports a template typed with a subclass of
  `cga:SealedPortal` or `cga:IconPortal`** (R4.7, D-0.9.0-12, D-0.9.0-13).
  `cga:PortalTemplateShape` reports such a template at Violation when the
  validated graph states the `rdfs:subClassOf` chain. `traverse_template`
  already refused the template. MIGRATION sections: "`add_portal` refuses
  the registry graph, and a sealed template subclass is reported" and
  "`add_portal_template` refuses the registry graph, and `cga:isTraversable`
  must be a boolean".
- **`add_portal`, `add_portal_template`, and `bulk_load` refuse a
  `cga:isTraversable` value that is not an `xsd:boolean`** (R9.24,
  D-0.9.0-13). Each raises `ValueError` when its Turtle states such a value,
  including an ill-typed `xsd:boolean`, which 0.8.x wrote as rdflib rewrote it.
  `bulk_load` keeps the holons and the earlier portals of the call
  (holonic#98). MIGRATION section: "`add_portal_template` refuses the
  registry graph, and `cga:isTraversable` must be a boolean".
- **Traversal blocks a portal or template marked with a `cga:isTraversable`
  value other than `true`** (R9.24, D-0.9.0-13). A plain literal such as
  `"false"` or `"true"`, a number, a language-tagged literal, an ill-typed
  `xsd:boolean`, an IRI, or a blank node now blocks it. 0.8.x did not read
  `cga:isTraversable`, so every value, `false` included, left a portal open;
  the holonic#58 entry covers `false`. `find_path` does not cross it, and the traversal methods raise
  `SealedPortalError`. MIGRATION section: "Traversal blocks a portal or
  template marked with a value other than `true`".
- **Portal discovery orders by IRI and pages by portal** (R4.2,
  D-0.9.0-10; holonic#72). `find_portals_from`, `iter_portals_from`,
  `find_portals_to`, and `iter_portals_to` return a portal once per endpoint,
  ordered by portal IRI with every blank-node portal last, where they
  returned store order and one row per type and label. `limit` and `offset`
  count portals. `find_portal` returns the portal with the smallest IRI
  between the pair, and each `PortalInfo` reports one type, label, and query.
  MIGRATION section: "Portal discovery orders by IRI, and a portal IRI names
  one pair".
- **A portal IRI names one source and target** (R4.6, D-0.9.0-10;
  holonic#72). `add_portal` raises `ValueError` and writes nothing when a
  graph already declares the portal IRI, or its `extra_ttl` states it, with
  another `cga:sourceHolon` or `cga:targetHolon`. `add_portal` and
  `add_portal_template` also refuse `extra_ttl` that states a second pair, or
  an endpoint that is not an IRI, for another portal IRI. Provisional: R4.6.
  MIGRATION section: "Portal discovery orders by IRI, and a portal IRI names
  one pair".
- **Subclasses of `cga:SealedPortal` and `cga:IconPortal` are honored**
  (R4.5, R9.24, D-0.9.0-7, D-0.9.0-17; holonic#71). A portal typed with a
  subclass of `cga:SealedPortal` is blocked, and `traverse` on a portal typed
  with a subclass of `cga:IconPortal` returns an empty graph where it raised
  `ValueError`. The `rdfs:subClassOf` chain counts when the registry or
  `urn:holonic:ontology:cga` states it within that one graph. A persistent
  store keeps the `cga.ttl` an earlier version loaded until the graph
  `urn:holonic:ontology:cga` is deleted, and the `cga-shapes.ttl` until
  `urn:holonic:ontology:cga-shapes` is deleted. MIGRATION section:
  "Subclasses of sealed and icon portals are honored".
- **A traversal activity records its portal or template** (R5.5, R9.34,
  D-0.9.0-5, D-0.9.0-12; holonic#60, holonic#75). The activity carries a
  second `prov:used` value, the portal or template, and a
  `prov:qualifiedAssociation` whose `prov:hadPlan` names it, so a query that
  reads `?activity prov:used ?source` also matches the portal.
  `rollback_traversal` re-runs the portal or template the activity used, and
  raises `ValueError` and removes nothing for one since removed.
  Provisional: R9.34. MIGRATION section: "Traversal activities use their
  portal or template".
- **Ontology domains change** (R4.7, D-0.9.0-5; holonic#60).
  `cga:sourceHolon` and `cga:isTraversable` have the domain
  `cga:TraversalSpecification`, a superclass of `cga:Portal` and a subclass
  of `prov:Plan`, where they had `cga:Portal`. `cga:constructQuery` has the
  domain `cga:TraversalSpecification` or `cga:ProjectionPipelineStep`, where
  it had `cga:TransformPortal`. Under RDFS inference, carrying
  `cga:constructQuery` no longer implies `cga:TransformPortal`, and carrying
  `cga:isTraversable` no longer implies `cga:Portal`. `add_portal_template`
  writes `<holon> cga:offersTemplate <template>` to the registry, a triple
  no earlier release emitted. Provisional: the domain of
  `cga:constructQuery`. MIGRATION section: "Traversal activities use their
  portal or template".
- **`cga:Portal` is disjoint with `cga:PortalTemplate`, and
  `cga:PortalSourceExistsShape` checks templates** (R4.7, D-0.9.0-8;
  holonic#69). `cga.ttl` states `cga:Portal owl:disjointWith
  cga:PortalTemplate`, so an OWL reasoner reports a graph inconsistent when it
  infers that one resource is both. `cga:PortalSourceExistsShape` targets
  `cga:PortalTemplate` as well as `cga:Portal`, and its message reads "Portal
  or template source holon does not exist in the holarchy." where it read
  "Portal source holon does not exist in the holarchy.". The SPARQL-based
  shapes of `cga-shapes.ttl` also declare the `cga` prefix with
  `sh:prefixes` (Fixed). MIGRATION section: "`cga:Portal` is disjoint with
  `cga:PortalTemplate`".
- **Removing a layer graph removes the registry mirror of its portals**
  (R9.20, R9.45, D-0.9.0-11; holonic#74). `remove_holon` and `remove_layer`
  remove the registry mirror of a portal or template that states its
  `cga:sourceHolon` in a deleted layer graph, unless a remaining graph other
  than the registry, an interior, a projection, or a context states what
  discovery reads for it. A portal between two other holons
  written
  with `graph_iri` into the removed holon's boundary is no longer found after
  the removal. MIGRATION section: "Removing a layer graph removes the
  registry mirror of its portals".
- **`cga:sourceLayer` matches the `cga:` terms exactly** (R9.35,
  D-0.9.0-9; holonic#70). Only `cga:DatasetRole`, `cga:InteriorRole`, and
  `cga:ProjectionRole` select a scope. Any other value, which 0.8.x matched
  by substring, scopes the CONSTRUCT as if no `cga:sourceLayer` were
  declared. Provisional: R9.35. MIGRATION section: "`cga:sourceLayer`
  matches the `cga:` terms exactly".
- **IRIs containing `|`, `^`, a backtick, or a control character are
  rejected** (R9.41, D-0.9.0-9; holonic#70). `validate_iri` and every
  `add_*` method that validates an IRI raise `ValueError` for them. A holon
  whose IRI holds a control from U+007F to U+009F, which 0.8.x accepted and
  stored, is now refused by the reads that check its IRI with
  `validate_iri`. `get_holon` and `remove_holon` raise `ValueError` for it,
  where 0.8.x returned and removed it. `holarchy_to_yfiles(show_internals=True)`
  leaves it out, and `collect_audit_trail` leaves out its surface report,
  where 0.8.x read it (holonic#142). With the default
  `metadata_updates="eager"`, a traversal into an interior graph whose IRI
  holds such a control writes the projection, then raises `ValueError`, and
  records no activity (holonic#148). With `metadata_updates="off"` it
  completes as in 0.8.x. MIGRATION section: "IRIs containing `|`, `^`, or a
  backtick are rejected".
- **`remove_holon` keeps a layer graph another registered holon binds**
  (R9.20, D-0.9.0-6; holonic#59, holonic#68, holonic#84). It removes the
  removed holon's binding to the graph, the triples in it whose subject is the
  removed holon and whose predicate is outside the PROV-O namespace, and each
  `cga:graphRole` value no other holon backs. A binding stated in a graph the
  call deletes, or by a subject the registry does not type `cga:Holon`, keeps
  no graph. A graph bound with `cga:hasLayer` is removed under the same rules.
  MIGRATION section: "`remove_holon` keeps layer graphs other holons
  register".
- **`find_path` and `traverse` honor sealed, closed, and icon portals**
  (R4.5, R9.24, R9.30, D-0.9.0-3, D-0.9.0-9; holonic#58). `find_path` does
  not route through a blocked portal, so it returns None and `traverse_path`
  raises `ValueError` where that portal was the only route.
  `traverse_portal`, `traverse`, `rollback_traversal`, and `dry_run` raise
  `SealedPortalError` for a portal declaring `cga:isTraversable false`.
  `traverse` on a `cga:IconPortal` returns an empty graph where it raised
  `ValueError`. `traverse`, `dry_run`, and `traverse_path` use an open portal
  where a blocked one joins the same pair. Provisional: R9.30. MIGRATION
  section: "`find_path` and `traverse` honor sealed, closed, and icon
  portals".
- **`on_validation` hooks run before a `fail_on_breach=True` traversal writes
  its projection** (R9.28, D-0.9.0-18). `traverse` and `traverse_template`
  with `fail_on_breach=True` validate the projection before writing it, so a
  hook that reads the target interior sees it without the projection, where
  it saw it with the projection before. The `MembraneResult` the hook
  receives still describes the interior with the projection. `on_traversal`
  hooks still run after the write, and without `fail_on_breach` the order is
  unchanged. MIGRATION section: "`fail_on_breach` validates the projection
  before it writes it".
- **`fail_on_breach=True` rejects injected nodes of a type no shape
  targets** (R3.7, D-0.9.0-2; holonic#50). `traverse` raises
  `MembraneBreachError` and writes nothing to the target interior when it
  would inject such a node, unless the target's boundary exempts the type
  with `cga:permitsType` or declares a lower `cga:untargetedTypeSeverity`.
  Provisional: R3.7. MIGRATION section: "`fail_on_breach` rejects injected
  types no shape targets".
- **Unrecognized SHACL severities compromise the membrane** (R3.6,
  D-0.9.0-1; holonic#30). A SHACL result with no severity, or with a
  severity other than `sh:Violation`, `sh:Warning`, and `sh:Info`, counts as
  a violation, where 0.8.x dropped it. `validate_membrane` returns
  `conforms=True` for a report that holds only `sh:Info` results.
  Provisional: R3.6. MIGRATION section: "Unrecognized SHACL severities
  compromise the membrane".
- **Writers check the graph and agent IRIs they write before writing**
  (R9.41, R4.4; holonic#128). `project_holon`, `apply_pipeline`, and
  `run_projection` raise `ValueError` for a `store_as` that `validate_iri`
  rejects, `run_projection` for such an `agent_iri`, and `traverse_portal`
  for such an `inject_into`, before anything is written. Two kinds of call
  that returned in 0.8.x now raise. With
  `metadata_updates="off"`, the projection writers and `traverse_portal`
  wrote an unsafe `store_as` or `inject_into` unchecked; under the default
  eager metadata they wrote the graph and then raised from the metadata
  refresh. `run_projection` recorded an unsafe `agent_iri` in its activity: a
  relative value such as `agent with space` as a `file://` IRI resolved
  against the working directory, and an absolute value such as
  `urn:agent with space` verbatim. An empty value still means none.
  MIGRATION section: "Writers check the graph and agent IRIs they write
  before writing".
- **The ontology's version and annotations change** (D-0.9.0-22).
  `cga.ttl` states `owl:versionInfo "0.9.0"`, where 0.8.x stated `"0.4.3"`,
  and a changed `dcterms:modified`; from 0.9.0 the ontology's version is the
  package version. The `skos:definition` of `cga:BoundaryRole`,
  `cga:constructQuery`, and `cga:isTraversable` is reworded, and
  `cga:MembraneHealth`, `cga:interiorTripleCount`, `cga:lastIngestion`,
  `cga:mergeRationale`, `cga:splitRationale`, and `cga:splitTarget` gain a
  definition, and `cga:MembraneHealth` a label. MIGRATION section: "The ontology's version and annotations
  change".
- **rdflib 7.4 is the lowest supported version** (`pyproject.toml`;
  holonic#128). The dependency was `rdflib>=7,<8`. The audit in holonic#128
  found that with rdflib 7.0.0 and pyshacl 0.25.0, 45 tests failed and
  `find_portals_from` reported a portal closed by `cga:isTraversable false`
  as traversable, and that one test failed on rdflib 7.1.4 and 7.2.1. It is
  now `rdflib>=7.4,<8`; rdflib 7.3 was not tested. The floor of `pyshacl`
  stays 0.25. The new `dependency-range` job in `.github/workflows/ci.yml`
  installs `rdflib==7.4.0` and `pyshacl==0.25.0` on Python 3.11 and runs the
  unit suite, and runs it again on Python 3.14 with the newest releases,
  which the classifiers list and no job tested before. MIGRATION section:
  "rdflib 7.4 is the lowest supported version".
- **`remove_holon` and `remove_layer` keep other registry triples about a
  deleted layer graph** (R9.20, R9.45, D-0.9.0-19; holonic#128). In 0.8.x,
  `remove_holon` deleted every registry triple whose subject is the IRI of a
  layer graph it deleted; `remove_layer` is new in 0.9.0. Both delete only the graph's typing, metadata, and class
  inventory records, so a triple a caller wrote about the graph, such as its
  `rdfs:label`, a `cga:layerRole`, or `rdf:type cga:LayerGraph`, stays in the
  registry. The Fixed entry "`remove_layer` and `remove_holon` keep the
  registration of a holon or portal that a deleted graph's IRI names" gives
  the reason. MIGRATION section: "Removing a layer graph keeps other registry
  triples about it".

### Changed

- **The license is Apache-2.0** (`LICENSE`, `pyproject.toml`). 0.8.x and
  earlier releases remain under the MIT License they shipped with. The
  package classifier, which named the BSD License, names the Apache Software
  License.
- **The query templates in `holonic.sparql` are internal.** The public API is
  `HolonicDataset` and the names `holonic` exports; a template changes
  without a Breaking entry. In 0.9.0, `ALL_PORTALS`, `COUNT_PORTALS`,
  `FIND_PORTALS_FROM`, `FIND_PORTALS_TO`, `FIND_PORTAL_DIRECT`,
  `GET_PORTAL_QUERY`, `WALK_OUTBOUND_PORTAL_NEIGHBORS_TEMPLATE`, and
  `WALK_INBOUND_PORTAL_NEIGHBORS_TEMPLATE` take a `registry` binding.
  Without it `COUNT_PORTALS` counts 0, `GET_PORTAL_QUERY` reads every graph,
  and the others return no rows. `ALL_PORTALS`, `FIND_PORTALS_FROM`,
  `FIND_PORTALS_TO`, and `FIND_PORTAL_DIRECT` return the column
  `portalIsBlank`, the last three also return `served`, and
  `FIND_PORTALS_FROM` and `FIND_PORTALS_TO` hold a `#PAGE` placeholder. `RECORD_TRAVERSAL` takes the
  format keys `association_iri` and `specification_iri`.

- **A portal's statements are read only from the graphs that declare it**
  (R4.8, R4.2, R4.5, R4.7, R9.20, R9.24, R9.45, D-0.9.0-17; holonic#83,
  holonic#107, holonic#108). The graphs that declare a portal or template are
  the registry and each graph the registry binds with `cga:hasBoundary` to
  an owner: a holon that offers the template, or, for a portal and a template
  no holon offers, a source holon the registry states, or the holon whose
  bound boundary names it as source when the registry states none.
  Interiors, projections, contexts, other holons' boundaries, and graphs the
  registry binds to no holon declare nothing. Discovery, `holarchy_summary`, the walks of `resolve`,
  `PortalInfo.is_traversable`, `traverse_portal`, `traverse`, `dry_run`,
  `traverse_template`, and `find_portal_templates` read a portal's types,
  source and target, `cga:sourceLayer`, `cga:constructQuery`, `rdfs:label`,
  `cga:servesCapability`, and `cga:isTraversable` from those graphs only, and
  read them together, so a sealing or closing statement in any of them
  blocks. Before, a statement in any graph counted: a `cga:sourceLayer
  cga:DatasetRole` triple in another holon's interior widened a portal to the
  whole dataset, a second `cga:sourceHolon` there redirected it, and a
  `cga:constructQuery` there replaced its query when the store returned it
  first. A
  traversal can still deliver such a statement into a declaring graph, or
  make a graph a holon's boundary, because the layer bindings it reads are
  read from every graph (Known issues). An
  `rdfs:subClassOf` axiom, which 0.8.x did not read, counts only in the
  registry or in `urn:holonic:ontology:cga`. Traversal raises `ValueError` and runs nothing when
  the declaring graphs state more than one source holon, more than one IRI
  `cga:sourceLayer`, or different CONSTRUCT queries, where store order chose
  before. The registry mirror of a portal is now removed
  with its layer graph unless a graph other than the registry, an interior, a
  projection, or a context still states it. `get_portal` raises `ValueError`
  for an IRI it cannot bind. MIGRATION.md gives the queries that find the
  data that reads differently.
- **Membrane validation applies SPARQL-based targets and runs no SHACL
  rules** (R3.4, R3.7, D-0.9.0-14). `validate_membrane`, `validate_all`,
  `dry_run`, and validation inside `traverse` run pyshacl with SHACL Advanced
  Features, so a boundary shape whose focus nodes an `sh:SPARQLTarget` or an
  instance of an `sh:SPARQLTargetType` selects is applied. Before, pyshacl
  skipped such a shape without an error, and a boundary made of them
  conformed whatever the interior held (zwelz3/weft#90). `sh:expression`
  constraints now apply too. The boundary's `sh:rule` triples are left out of
  the shapes graph pyshacl receives, so no rule infers a triple the shapes are
  checked against, and a warning gives the number ignored and names the shapes
  that declare them. The untargeted-node report counts the focus nodes
  SPARQL-based targets select, where a boundary with one skipped the check,
  and reads every target through pyshacl rather than holonic's own reading of
  the SHACL Core targets, so a node that only a shape with
  `sh:deactivated true` targets is now reported; `cga:permitsType` exempts
  its type. A shape whose targets cannot be evaluated raises the new
  `ShapeTargetError`, which names the shape: an `sh:target` value with no
  type or with no type that names a SPARQL target type, an `sh:JSTarget`, or an
  `sh:select` that does not parse, fails to evaluate, does not project
  `?this`, or calls a SHACL function the boundary declares.
- **Traversal fails closed on a `cga:isTraversable` value other than
  `true`** (R4.5, R4.7, R9.24, D-0.9.0-13). A portal or template is open
  with respect to `cga:isTraversable` only when no declaring graph states a
  value of it, or every value is the `xsd:boolean` `true` (`true` or
  `"1"^^xsd:boolean`). Any other value now blocks it, including a plain
  literal such as `"false"` or `"true"`, a number, a language-tagged
  literal, an ill-typed `xsd:boolean`, an IRI, and a blank node. 0.8.x did
  not read `cga:isTraversable`; the holonic#58 entry covers `false`. `Q.IS_CLOSED_PORTAL`,
  `Q.BLOCKED_PORTALS`, and `Q.BLOCKED_AMONG_TEMPLATE` decide this from the
  value's datatype and lexical form, so the rdflib and Fuseki backends agree
  on a value that `HolonicDataset.update` writes unrewritten. `find_path`,
  `PortalInfo.is_traversable`, `traverse_portal`, `traverse`,
  `traverse_path`, `dry_run`, and `traverse_template` follow. The message of
  `SealedPortalError` for such a portal names a value other than `true`.
  `cga:IsTraversableShape` still reports a value that is not an
  `xsd:boolean` at Violation.
- **`remove_holon` keeps the removed holon's provenance in a shared graph**
  (R9.20, D-0.4.2-2, D-0.9.0-6). From a layer graph that another holon also
  registers, `remove_holon` deleted every triple whose subject is the removed
  holon, including `<holon> prov:wasDerivedFrom <source>` in a shared context
  graph, so `collect_audit_trail` stopped reporting a traversal into the
  removed holon while the activity's triples stayed. It now keeps the triples
  whose predicate is in the PROV-O namespace, and `collect_audit_trail` still
  reports the traversal. `cga:lastProjectionHash` and every other triple
  outside that namespace are still deleted, so the first traversal into a
  holon later added under the same IRI injects. That holon inherits the kept
  `prov:wasDerivedFrom` triples, and `derivation_chain` reports the removed
  holon's sources as its own. The activities in the removed holon's own
  context graph are still deleted with it when no other holon registers it,
  which D-0.4.2-2 records as an exception. The new `remove_layer` applies the
  same rule to a graph it keeps.
- **A traversal activity names the portal or template it followed**
  ([#60](https://github.com/zwelz3/holonic/issues/60), R5.5). The activity
  `traverse`, `traverse_template`, and `record_traversal` write gains
  `prov:used <specification>` beside `prov:used <source>`, and a
  `prov:qualifiedAssociation` to a `prov:Association` with `prov:agent` and
  `prov:hadPlan <specification>`. `rollback_traversal` reads the portal or
  template from that `prov:used` value, so it rolls back template traversals
  and re-runs the portal the activity used where two portals join one pair;
  an activity recorded before this change falls back to the direct portal
  lookup. An activity that names a portal or template since removed raises
  `ValueError` and removes nothing. `get_activity` and `last_traversal` still report the source holon.
  Of the two `prov:used` values, the portal or template is the one the
  association names with `prov:hadPlan`, and the source holon is the one the
  target `prov:wasDerivedFrom`; `docs/source/api.md` gives a query that reads
  both ([#75](https://github.com/zwelz3/holonic/issues/75), D-0.9.0-12).
  `cga:constructQuery` declares the union of `cga:TraversalSpecification` and
  `cga:ProjectionPipelineStep` as its domain (was `cga:TransformPortal`).
  This domain is Provisional (Known issues).
- **Adopted specl 1.0 from PyPI** (`pixi.toml`), replacing a git pin that
  resolved to 0.2.0. This crosses two graph contracts and two item-IRI
  relocations, so `docs/SPEC.md` was migrated to **contract 2**:
  - **`spec_base` is now declared**: `https://zwelz3.github.io/holonic/spec.ttl#`.
    Every item has a permanent, dereferenceable IRI — `R1.1` resolves to
    `…/spec.ttl#R1.1`, and the graph is published to that path by the `docs` CI
    job. The `.ttl` extension is load-bearing: GitHub Pages serves it as
    `text/turtle`, which an extensionless path would not be.
  - User-story triad renamed `asA`/`soThat` → `role`/`benefit`. `role` and
    `owner` are now references, so a `# Personas` section (P1–P7) and an
    `# Agents` section (AG1) were added and the annotations point at
    identifiers rather than repeating a spelling.
  - RDF vocabulary terms moved from `constrains:` to the new `governs:`.
    `constrains:` keeps its declared range of `specl:Component`; a requirement
    governing an RDF class and one constraining a Python class are different
    claims that the single key had conflated.
  - Design Considerations and Comments carry `DN1`–`DN7` and `C1`–`C5`
    identifiers. All twelve bullets were previously **dropped in silence** —
    three of them without even a warning — so none of that content reached the
    graph.
  - Every requirement gained an `implementation:` annotation, which drives
    specl's new Progress score, distinct from the maturity score: one is
    how much is built, the other how completely it is written.
  - **Removed six `verifiedBy: none` annotations** (R1.4, R5.2, R5.3, R5.4,
    R9.2, R9.44). `none` was not a null — it minted a real
    `spec:test-none a specl:Test` node, so six unverified requirements were
    passing the verification check by pointing at a fake artifact. They now
    warn honestly.
- **Spec validation runs in CI** for the first time (`.github/workflows/ci.yml`),
  gating on SHACL Violations. Warnings become blocking automatically when the
  spec declares `status: production` — the threshold lives in the spec, not the
  workflow.
- **The maturity badge is published rather than committed.**
  `static/spec-badge.svg` is deleted; the badge is rendered into
  `docs/source/_extra/badges/` and served from GitHub Pages. A committed badge
  is derived data that has to be pushed back, which rejects the next push and
  leaves the committed copy drifting from the real score.
- `scripts/spec_compliance_check.py` now detects **implementation drift** —
  it fails if a requirement's `implementation:` annotation disagrees with what
  the checker actually observes, which is what keeps the Progress score from
  decaying into decoration. Its report header also reads the spec version
  instead of a hardcoded `0.4.2`.

### Added

- **`register_layer` binds a graph the store already holds**
  (zwelz3/weft#101, R9.46, D-0.9.0-15).
  `HolonicDataset.register_layer(holon_iri, graph_iri, role)` registers a
  named graph as the holon's `"interior"`, `"boundary"`, `"projection"`, or
  `"context"` layer. It writes to the registry the binding, `cga:HolonicGraph`
  typing, and `cga:graphRole` that the layer writer for the role writes, and
  writes nothing to the graph, so a graph written with `backend.put_graph` or
  `backend.post_graph` becomes a layer without passing through Turtle. The
  graph may be empty or absent. A second call with the same arguments leaves
  the registry's binding and typing triples and the graph unchanged. An
  unknown role or an invalid IRI raises `ValueError` before any write.
  `remove_holon` and `remove_layer` release the graph by the rules they apply
  to a graph a layer writer registers. The registry graph and the ontology
  graphs `urn:holonic:ontology:cga` and `urn:holonic:ontology:cga-shapes` are
  refused with `ValueError` before any write, so a later `remove_layer`
  cannot delete them ([#106](https://github.com/zwelz3/holonic/issues/106),
  D-0.9.0-16).
- **`MembraneResult.focus_node_counts`** (R3.8, D-0.9.0-14). Maps the IRI of
  each boundary node shape that has a target, an implicit class target
  included, to the number of focus nodes its targets select, `0` included, so
  a shape that selected no node can be told apart from a shape that passed. A
  shape with `sh:deactivated true` has no entry. `validate_membrane` and
  `dry_run` fill it. `holonic._membrane.target_focus_nodes` returns the focus nodes
  themselves per shape, and `holonic.ShapeTargetError` is raised when a
  shape's targets cannot be evaluated.
- **Portal templates** ([#60](https://github.com/zwelz3/holonic/issues/60),
  R4.7). A `cga:PortalTemplate` names a source holon and a CONSTRUCT query
  and leaves the target unbound. `add_portal_template` writes one to the
  boundary graph of the holon that offers it, and `traverse_template(template,
  target)` runs the query against the source, injects into the target,
  validates, and records provenance with the options `traverse` takes,
  writing nothing to the source holon's graphs. `find_portal_templates`,
  `get_portal_template`, and `remove_portal_template` complete the surface,
  with `PortalTemplateInfo` as the descriptor. The new class
  `cga:TraversalSpecification` (a `prov:Plan`) is the superclass of
  `cga:Portal` and `cga:PortalTemplate`; `cga:sourceHolon`,
  `cga:servesCapability`, and the newly declared `cga:sourceLayer` take it as
  their domain. `cga:PortalTemplateShape` reports a template carrying a
  `cga:targetHolon` as a Violation, and portal discovery and `find_path`
  never return a template (D-0.9.0-5). The shape also reports a
  `cga:sourceLayer` that is a literal, is not `cga:ProjectionRole`,
  `cga:InteriorRole`, or `cga:DatasetRole`, or has more than one value as a
  Violation. `traverse_portal` raises `ValueError` for a template and
  `remove_portal` returns `False` for one. `remove_portal_template` returns
  `False` for a portal. `find_portal_templates(capability=...)` reads
  `cga:servesCapability` only from a graph that also types the template
  `cga:PortalTemplate` and states its `cga:sourceHolon`.
- **`remove_layer` unbinds one layer graph from a holon that stays**
  ([#74](https://github.com/zwelz3/holonic/issues/74), R9.45).
  `HolonicDataset.remove_layer(holon_iri, graph_iri)` removes each
  `cga:hasInterior`, `cga:hasBoundary`, `cga:hasProjection`, `cga:hasContext`,
  and `cga:hasLayer` binding from the holon to the graph. It deletes the graph,
  with its typing, metadata, and class inventory records, when no other
  registered holon binds it, by the rule `remove_holon` applies, and returns
  `True`. The registry mirror of a portal or portal template declared in the
  deleted graph, and the registry's `cga:offersTemplate` triples naming such a
  template, are removed unless one remaining graph other than the registry,
  an interior, a projection, or a context states what discovery reads for the
  mirror's kind, so `find_portals_from`,
  `find_path`, and `find_portal_templates` no longer return a portal or template
  whose only declaring graph was deleted. A template's mirror, which the
  registry types `cga:PortalTemplate`, is kept by the type `cga:PortalTemplate`
  with its `cga:sourceHolon`. A portal's mirror is kept by its `cga:sourceHolon`
  with its `cga:targetHolon`, while no remaining graph types it
  `cga:PortalTemplate`. A remaining graph is one the call does not delete.
  `remove_holon` applies the rule once to all the layer graphs it deletes, so
  the order in which the holon bound them does not change which mirrors stay. A
  statement of the other kind, or a lone `cga:sourceHolon` triple, in another
  graph does not keep the mirror. After a template's mirror is removed,
  `find_portals_from` returns the template's IRI as a portal through a graph
  that states its `cga:sourceHolon` with a `cga:targetHolon`, when no remaining
  graph types the IRI `cga:PortalTemplate`. The portal's triples in other graphs
  stay. A graph that another registered holon binds keeps its contents except
  the triples whose subject is the holon and whose predicate is not in the
  PROV-O namespace, and loses each `cga:graphRole` value that no remaining
  binding backs. Those triples include the holon's bindings stated in the
  graph, so the holon can lose a layer other than the one unbound, and, in
  `<holon>/context`, its `cga:lastProjectionHash`, so the next traversal into
  the holon injects. The holon's PROV-O triples stay, so `collect_audit_trail` still reports a
  traversal into the holon that a shared context graph records, as after
  `remove_holon`. The method then returns `False`. It raises `ValueError` when the registry
  holds no layer binding from the holon to the graph, and records nothing in
  provenance (D-0.9.0-11). It also raises `ValueError` and changes nothing
  when the graph is the registry graph or one of the ontology graphs, whichever
  writer bound it, so it never deletes them
  ([#106](https://github.com/zwelz3/holonic/issues/106), D-0.9.0-16).
- **`cga:servesCapability` links a portal to the capability it serves**
  ([#57](https://github.com/zwelz3/holonic/issues/57), R4.6). The new object
  property has domain `cga:TraversalSpecification`, so it applies to a portal
  and to a portal template, and range `cga:Capability`; a portal may serve
  several capabilities. `find_path`, `find_portals_from`, and
  `iter_portals_from` take a `capability` IRI and then use only the portals
  serving it. `cga:ServesCapabilityShape` in `cga-shapes.ttl` reports a
  literal value as a Violation and a value not typed `cga:Capability` as a
  Warning (D-0.9.0-4). The portal filters read the triple only from a graph
  that also states the portal's `cga:sourceHolon` and `cga:targetHolon`. The
  library does not run the shape. `add_portal` and `add_portal_template`
  refuse a literal or blank-node value when they write it (#72); the shape
  checks values written by other means when a caller validates the registry
  against `cga-shapes.ttl`.
- **Ontology terms `cga:offersTemplate`, `cga:OffersTemplateShape`, and
  `cga:IsTraversableShape`** (R4.7, R9.24, D-0.9.0-7, D-0.9.0-8;
  holonic#69, holonic#71). `cga.ttl` declares the object property
  `cga:offersTemplate`, with domain `cga:Holon` and range
  `cga:PortalTemplate`, which `add_portal_template` writes to the registry.
  `cga-shapes.ttl` declares `cga:OffersTemplateShape`, which reports a
  `cga:offersTemplate` value that is not an IRI typed `cga:PortalTemplate`
  as a Violation, and `cga:IsTraversableShape`, which reports a
  `cga:isTraversable` value that is not an `xsd:boolean` as a Violation. The
  Fixed entries for holonic#69 and holonic#71 describe the behavior that
  uses them.
- **`traverse_path` takes `capability` and `unscoped_portals_allowed`**
  ([#70](https://github.com/zwelz3/holonic/issues/70), R9.30). It passes
  `capability` to `find_path`, so it traverses only portals serving that
  capability, and `unscoped_portals_allowed` to the traversal of each hop.
- **`PortalInfo.is_traversable`** ([#70](https://github.com/zwelz3/holonic/issues/70),
  R4.5). The field is `False` for a portal that `traverse_portal` refuses
  because a graph that declares it types it `cga:SealedPortal` or marks it with a
  `cga:isTraversable` value other than `true`. `find_path(include_blocked=True)`, `find_portal`,
  `find_portals_from`, and `find_portals_to` set it, so a caller sees which
  hops of a discovered route are blocked. It is also `False` for a portal
  that is a blank node or whose IRI `validate_iri` rejects. It defaults to
  `True` for a `PortalInfo` built by caller code. `find_portal` costs up to
  two ASK queries more. Each call of the other three costs one more SELECT.
  It reads the sealed and closed conditions of the portals the call returns
  when those include at most ten distinct portals a query can name, and
  selects every blocked portal of the store otherwise. A blank-node portal,
  a portal whose IRI `validate_iri` rejects, and a repeated row do not
  count toward the ten. `find_path` without `include_blocked` reads
  `Q.PORTAL_CAPABILITIES`, `Q.ALL_PORTALS`, and one such SELECT over the
  portals it read, restricted to those serving `capability` when one is
  given. That is three queries, where 0.8.x read one,
  `Q.ALL_PORTALS`. It reads no blocked-portal query when none of the portals it
  counts can be named, so two queries then. On a store of 400
  portals out of one hub, `find_path` takes about 200 ms where it took
  about 520 ms (D-0.9.0-9).
- **Untargeted-type check in membrane validation**
  ([#50](https://github.com/zwelz3/holonic/issues/50), R3.7, resolves SPEC
  OQ11). SHACL passes a node whose type no boundary shape targets, so a portal
  injecting the wrong type left the membrane INTACT under `fail_on_breach`.
  Validation now reports such nodes in `MembraneResult.untargeted`
  (`UntargetedNode`), at Info by default, and `traverse(fail_on_breach=True)`
  treats the nodes it injected as violations. A holon's boundary can exempt a
  class with `cga:permitsType` or set the severity with
  `cga:untargetedTypeSeverity`, both new ontology terms. The two `xfail` tests
  for OQ11 now pass. A holon whose portals inject node types its shapes do not
  target needs shapes or `cga:permitsType` declarations before using
  `fail_on_breach` (D-0.9.0-2).
- **Verification for six previously untested requirements** — R1.4, R5.2, R5.3,
  R5.4, R9.2 and R9.44 now have tests and are `implementation: verified`. 26 new
  cases across `test_ontology.py`, `test_backend.py`, `test_portal.py` and
  `test_membrane.py`, covering: no library write reaching the default graph;
  traversal recording `prov:wasDerivedFrom` while never emitting
  `cga:derivedFrom`; the `HolonSplit`/`HolonMerge` PROV subclassing; the
  graph-metadata vocabulary; and `ShapeViolation` field population.
- `test_spec_records_creation_date` guards `dct:created` in both `SPEC.md` and
  `SPEC.ttl`. The value was silently lost in the specl migration once already,
  because specl 0.2.0 had been supplying it from the clock and 1.0 requires it
  declared. It now lives in a `<!--specl -->` block and is a constant — nothing
  regenerates it.
- **rdflib deprecation noise silenced** (`pyproject.toml` `filterwarnings`).
  rdflib 7.6 renamed `Dataset.default_context` and `Dataset.contexts` but its
  own SPARQL engine still calls the old names, so every query and update the
  suite issues emitted two or three `DeprecationWarning`s from inside rdflib —
  about 10,000 per run, burying anything worth reading. Filtered by message
  rather than by category, so holonic's own deprecation warnings still
  surface. Nothing fixable downstream; drop the filter once rdflib stops
  calling its own deprecated properties.
- **`docs/ROADMAP.md`** — the human-readable view of the roadmap, moved out of
  the README. `SPEC.md` remains the machine-checked source (`R9.*` requirements,
  `OQ1`–`OQ11` open questions); the README's `## Roadmap` section duplicated it
  by hand and had already drifted, still citing `OQ1`–`OQ10`.
- **`docs/spec-history.ttl`** — spec maturity recorded as `specl:MaturityAssessment`
  activities, seeded with a baseline on 2026-08-20 and given the 0.9.0
  assessment on 2026-12-11 (maturity 100%, progress 87%, 94 of 94
  requirements clean). Written
  at release cadence by `spec-history`, deliberately not in CI: the file is
  append-only and must be committed to persist, so a CI job would have to push it
  back. Scores before this point are not comparable — they were produced under
  graph contract 1 against different shapes.
- **`test_ontology_utilization.py` — an accounting audit for the CGA ontology.**
  Every declared term is either *live* or listed in a registry
  with a stated reason; a term that is neither fails the build, as does a
  registry entry for a term that has since become live or been deleted. At
  2026-12-10, of 125 declared terms, 82 are live (66%), 43 declarative, and 0
  unaccounted.

  Liveness is established three ways because no one way suffices. Static source
  matching alone reports false deaths for interpolated IRIs — membrane health is
  emitted as `f"urn:holonic:ontology:{health.value.capitalize()}"`, so
  `cga:Intact` appears in no source file and is entirely live — so the audit
  also exercises a representative holarchy and collects what actually reaches
  the graph, and counts terms referenced by `cga-shapes.ttl`, which do work when
  a *user* writes them even though the library never does.
- **The Fuseki integration suite runs in CI**
  ([#73](https://github.com/zwelz3/holonic/issues/73)). The `integration` job
  in `.github/workflows/ci.yml` runs `pixi run -e py312 test-integration` on
  every pull request into `main` and every push to `main`.
  `scripts/run_fuseki_integration.py` starts `docker-compose.fuseki.yml`, runs
  `pytest --integration -m integration src/holonic/test` with
  `HOLONIC_FUSEKI_REQUIRED=1`,
  prints the container log when a test fails, and removes the container. With
  `HOLONIC_FUSEKI_REQUIRED=1`, an unreachable server or dataset fails the
  Fuseki tests instead of skipping them. New Fuseki tests cover `remove_holon`
  on a layer graph two holons register
  ([#59](https://github.com/zwelz3/holonic/issues/59)), the `capability`
  filter of `find_portals_from`, `iter_portals_from`, and `find_path`
  ([#57](https://github.com/zwelz3/holonic/issues/57)), and the
  `rollback_traversal` paths that run `TRAVERSAL_NAMED_SPECIFICATIONS`. The
  `test-integration` task lists every module under `src/holonic` as an input,
  so pixi reruns it after any library change.

### Fixed

- **`remove_layer` and `remove_holon` keep the registration of a holon or
  portal that a deleted graph's IRI names** ([#128](https://github.com/zwelz3/holonic/issues/128),
  R9.45, R9.20, D-0.9.0-19). Deleting a layer graph removed every registry
  triple whose subject is the graph's IRI. When that IRI also named a holon,
  `remove_layer` unregistered it, including the holon the call keeps; when it
  named a portal, the portal lost its registry mirror. `remove_holon` did the
  same, as in 0.8.0. A deleted graph now loses only its typing (`rdf:type`
  `cga:HolonicGraph` and `cga:graphRole`), its metadata
  (`cga:tripleCount`, `cga:lastModified`, `cga:refreshedAt`), and its
  `cga:ClassInstanceCount` records. Any other registry triple about the IRI,
  such as a label a caller wrote about the graph, now stays.
  `remove_holon` of a holon whose IRI names a graph another holon binds
  now keeps that graph's typing and metadata (R9.20). A deleted graph's IRI
  that names a `cga:ClassInstanceCount` record leaves the record's
  `cga:refreshedAt`, and with it the deleted graph's own value.
- **Two values of `cga:untargetedTypeSeverity` refuse membrane validation**
  ([#128](https://github.com/zwelz3/holonic/issues/128), R3.7, D-0.9.0-20).
  The severity was read with `Graph.value` over the holon's boundary graphs.
  With `sh:Info` and `sh:Violation` both stated, whether
  `traverse(fail_on_breach=True)` wrote an untargeted node or raised
  `MembraneBreachError` depended on the process's hash seed, or on the order
  of the boundary graphs. `validate_membrane`, `validate_all`, `dry_run`, and
  every traversal that validates now raise `ValueError` naming the values
  when the holon's boundary graphs state two or more distinct values. A
  fail-closed traversal raises before it writes. Provisional: R3.7.
- **An invalid argument no longer leaves a traversal half written**
  ([#128](https://github.com/zwelz3/holonic/issues/128), R4.4, R5.1).
  `traverse` and `traverse_template` checked `agent_iri` only when recording
  provenance, after they had written the projection and
  `cga:lastProjectionHash`. An invalid agent left the data in the target with
  no traversal activity, and a retry with a valid agent was recorded as
  "no-op: source unchanged". `traverse`, `traverse_template`, and
  `traverse_path` now check `source_iri`, `target_iri`, `template_iri`, and a
  non-empty `agent_iri` before the first write, with or without
  `fail_on_breach`. The projection writers and `traverse_portal` check the
  graph and agent IRIs they write first as well (see Breaking).
- **A traversal with `fail_on_breach=True` writes nothing to the target
  interior when validation fails or raises** ([#101](https://github.com/zwelz3/holonic/issues/101),
  [#118](https://github.com/zwelz3/holonic/issues/118), R9.28, D-0.9.0-18).
  `traverse` and `traverse_template` wrote the projection into the target
  interior and then validated. On a breach they removed the injected triples
  except those that contain a blank node, and when validation raised instead
  of reporting, for example `ShapeTargetError` for a boundary shape whose
  targets cannot be evaluated, or any error pyshacl raises, they kept every
  injected triple. They now validate the projection together with the
  target's interiors before writing it, and write it only when the membrane
  is not COMPROMISED. When the target interior is also one of the target's
  boundary graphs, the projection joins the shapes as well, so validation
  gives the result it would give after the write. A breach or a raise,
  `KeyboardInterrupt` included, leaves the target interior unchanged,
  blank-node triples included, and a call no longer needs the exclusive
  access to the target interior that the 0.8.0 rollback required for a
  projection that carries blank nodes. A refused traversal into a target
  with no registered interior still binds `<target>/interior` in the
  registry, as before ([#113](https://github.com/zwelz3/holonic/issues/113)).
  Without `fail_on_breach` the projection is written before validation and
  kept whatever validation reports or raises, as before.
- **`cga-shapes.ttl` declares the `cga` prefix its SPARQL queries use**
  (R3.7, D-0.9.0-14). `cga:ArchivedHolonShape`'s `sh:SPARQLTarget` and the
  `sh:sparql` constraints of the cross-holon and pipeline shapes used `cga:`
  without `sh:prefixes`, so with the file as a holon's boundary they raised
  an unknown-prefix error. The file now declares the prefix with
  `sh:declare` on `<urn:holonic:ontology:cga-shapes>`, and each query names
  it.
- **`add_portal_template` refuses the registry graph**
  ([#95](https://github.com/zwelz3/holonic/issues/95), R4.1, D-0.9.0-13).
  A template declared in the registry could not be told apart from its
  registry mirror. `add_portal_template` now raises `ValueError` and writes
  nothing when `graph_iri`, or `<holon_iri>/boundary` when `graph_iri` is
  omitted, is the registry graph's IRI, by the check `add_portal` makes.
  R4.1 and the `versionchanged` notes of `add_portal` now state the case of
  the default graph.
- **`cga:PortalTemplateShape` reports a template typed with a subclass of
  `cga:IconPortal`** (R4.7, D-0.9.0-13). `traverse_template` refused such a
  template with `ValueError` while the shape reported nothing. The shape
  reports it at Violation when the validated graph states the
  `rdfs:subClassOf` chain. A template typed with a subclass of `cga:Portal`
  or `cga:TransformPortal` is still not reported by it.
- **`add_portal`, `bulk_load`, and `add_portal_template` refuse a
  `cga:isTraversable` value that is not an `xsd:boolean`** (R9.24,
  D-0.9.0-13). In 0.8.x a value such as `"false"` or `0` in `extra_ttl` was
  written, and an ill-typed `xsd:boolean` such as `"no"^^xsd:boolean` was
  written as rdflib rewrote it, `false`; 0.8.x read neither. Each method now raises
  `ValueError` for either. `add_portal` and `add_portal_template` write
  nothing; `bulk_load` does not write the refused portal or the items after
  it, and leaves the holons and earlier portals of the call written
  ([#98](https://github.com/zwelz3/holonic/issues/98)). A value written by other
  means blocks traversal, and `cga:IsTraversableShape` reports a value of
  another datatype.
- **`add_portal` refuses the registry as `graph_iri`** (R4.1, D-0.9.0-12).
  A portal declared in the registry could not be told apart from a registry
  mirror, so removing a layer graph that held a copy of its declaration
  deleted its only declaration. `add_portal` now raises `ValueError` and
  writes nothing when `graph_iri`, or `<source_iri>/boundary` when
  `graph_iri` is omitted, is the registry graph's IRI, whether either IRI
  is given as a `str`, a `URIRef`, or a `Literal`.
- **`cga:PortalTemplateShape` reports a template typed with a subclass of
  `cga:SealedPortal`** (R4.7, D-0.9.0-12). `traverse_template` refused such
  a template while the shape, which matches the four portal classes by IRI,
  reported nothing. The shape now follows the `rdfs:subClassOf` chain that the
  validated graph states. A template marked `cga:isTraversable "false"`, a
  plain literal, by means other than `add_portal_template`, which refuses
  the value, is blocked, as a portal is (D-0.9.0-13), and
  `cga:IsTraversableShape` reports it as a Violation.
- **`pytest -n` collects the suite.** A parametrized test in
  `test_portal.py` took its id from a `BNode()` value, which differs between
  pytest-xdist workers, so collection failed. The parameters now have fixed
  ids.
- **A portal template holds one query, honors blocking declarations, and is
  removed with the holon that offers it**
  ([#69](https://github.com/zwelz3/holonic/issues/69), R4.7, R9.20).
  `add_portal_template` raises `ValueError` for an IRI that any graph already
  types `cga:PortalTemplate`; it appended a second `cga:constructQuery` and
  `cga:sourceLayer`, and which query ran depended on store order. To change a
  template, remove it with `remove_portal_template` and declare it again.
  `add_portal_template` also raises `ValueError` and writes nothing for an IRI
  that any graph states with `cga:sourceHolon` and `cga:targetHolon`, and
  `add_portal` does the same for an IRI that any graph types
  `cga:PortalTemplate`; either declaration made the other resource a template,
  which removed a working portal from `find_path` and the portal count.
  `traverse_template` raises `SealedPortalError` for a template that a
  declaring graph types `cga:SealedPortal` or marks `cga:isTraversable false`, as
  `traverse_portal` does for a portal, and raises `ValueError` for a template
  typed `cga:IconPortal`; it injected in each case. `cga:isTraversable` takes
  the domain `cga:TraversalSpecification` (was `cga:Portal`), and `cga.ttl`
  states `cga:Portal owl:disjointWith cga:PortalTemplate`.
  `cga:PortalTemplateShape` reports a second `cga:constructQuery` and a template
  typed `cga:Portal`, `cga:TransformPortal`, `cga:IconPortal`, or
  `cga:SealedPortal` as Violations, and `cga:PortalSourceExistsShape` targets
  templates, with its message now naming both. `COUNT_PORTALS`, which
  `holarchy_summary` reads, and the portal walks `resolve` follows exclude a
  template that carries `cga:targetHolon`. The new object property
  `cga:offersTemplate` (domain `cga:Holon`, range `cga:PortalTemplate`) links a
  holon to a template it offers. `add_portal_template` writes `<holon_iri>
  cga:offersTemplate <template>` to the registry, and `cga:OffersTemplateShape`
  reports a value that is not an IRI typed `cga:PortalTemplate` as a Violation.
  `remove_holon` removes each template IRI the registry records the removed
  holon as offering from every graph that holds it, as it already removed a
  template named by an IRI whose source is the removed holon; removing the
  offering holon left the template discoverable and traversable.
  `remove_portal_template` and `remove_holon` delete the `cga:offersTemplate`
  triples naming a removed template, and `remove_holon` and `remove_layer`
  delete them with the registry mirror of a template unless one graph other than
  the registry, an interior, a projection, a context, and the layer graphs the
  call deletes types it
  `cga:PortalTemplate` and states its `cga:sourceHolon`; an untyped
  `cga:sourceHolon` with a `cga:targetHolon` in another graph keeps neither
  (D-0.9.0-11). With `metadata_updates="eager"`, `remove_holon` deletes the
  metadata of a graph that held a removed portal or template, holds no triple
  afterwards, and is bound as a layer by no registered holon, where it recorded
  a triple count of 0. For a sealed template the `SealedPortalError` message
  names a portal template and says to remove the type that makes it a
  `cga:SealedPortal`; the new keyword `template` of `SealedPortalError` selects
  that text (D-0.9.0-8).
- **Portal declarations are honored by `find_path` and `traverse`**
  ([#58](https://github.com/zwelz3/holonic/issues/58), R4.5, R9.24).
  `find_path` returned routes through a `cga:SealedPortal` and through a portal
  declaring `cga:isTraversable false`, and `traverse` injected through the
  latter. `find_path` now skips both unless called with `include_blocked=True`,
  and `traverse_portal` raises `SealedPortalError` for a non-traversable portal
  (the new `declared_not_traversable` attribute is then True).
  `rollback_traversal` and `dry_run` run through `traverse_portal`, so they
  raise the same error for a portal marked `cga:isTraversable false` after the
  traversal was recorded. `traverse_path` traverses the portals `find_path`
  returned; it resolved each hop again by holon pair and could select a blocked
  portal where an open one links the same two holons. Traversing a
  `cga:IconPortal` raised `ValueError`; it now yields an empty projection, as
  `cga.ttl` defines, and `traverse` injects nothing, registers no interior, and
  records no traversal activity for it. With `validate=True` and an
  `agent_iri`, `traverse` still records the validation activity in the
  target's context graph and registers that graph (D-0.9.0-3).
- **Subclasses of `cga:SealedPortal` and `cga:IconPortal` are honored**
  ([#71](https://github.com/zwelz3/holonic/issues/71), R4.5, R9.24).
  `find_path` returned a route through a portal typed with a subclass of
  `cga:SealedPortal`, and `traverse` injected through it, while the registry's
  SHACL treated the portal as sealed. A portal typed with a subclass of
  `cga:IconPortal` raised `ValueError`. The query that selects the blocked
  portals for `find_path` and discovery, and the new `Q.IS_SEALED_PORTAL` and
  `Q.IS_ICON_PORTAL`, match the portal's types through
  `rdfs:subClassOf*`, reading the type from the graphs that declare the
  portal and the subclass chain from the registry or
  `urn:holonic:ontology:cga` (R4.8), and require no inference regime on the
  store. A subclass is recognized only when one of those two graphs states
  its whole chain; an axiom in a holon's boundary or interior is not read.
  The new `cga:IsTraversableShape` in `cga-shapes.ttl` reports a
  `cga:isTraversable` value that is not an `xsd:boolean` as a Violation.
  Traversal blocks a portal marked with such a value (D-0.9.0-13).
- **`cga:sourceLayer` no longer matches by substring**
  ([#70](https://github.com/zwelz3/holonic/issues/70), R9.35). The scoping
  that `traverse_portal` and `traverse_template` apply tested whether the
  value contained `DatasetRole`, `InteriorRole`, or `ProjectionRole`. A value
  such as `<urn:ex:NoDatasetRole>` therefore ran the CONSTRUCT against the
  whole dataset and read other holons' interiors. Only the IRIs
  `cga:DatasetRole`, `cga:InteriorRole`, and `cga:ProjectionRole` now select a
  scope. Any other value, including a literal that spells one of those IRIs,
  scopes the CONSTRUCT as if no `cga:sourceLayer` were declared (D-0.9.0-9).
- **`traverse` and `dry_run` use an open portal where a blocked one joins the
  same pair** ([#70](https://github.com/zwelz3/holonic/issues/70), R9.24).
  Both took the first portal `find_portal` returned, so with a sealed or
  `cga:isTraversable false` portal and an open portal between two holons the
  result depended on which was added first. They now traverse a portal that
  is neither and is not a blank node, and raise `SealedPortalError` only when
  every direct portal is blocked. `find_portal` is unchanged. Each call of
  `traverse` or `dry_run` costs two ASK queries more where one open portal
  joins the pair, and before that portal one more for each sealed portal and
  two more for each portal marked `cga:isTraversable false` that the store
  returns (D-0.9.0-9).
- **Discovery, `find_path`, `traverse`, `dry_run`, `remove_holon`,
  `holon_neighborhood`, and `find_portal_templates` no longer take a
  blank-node portal or template for the IRI its identifier spells** ([#70](https://github.com/zwelz3/holonic/issues/70),
  R4.5, R5.5, R9.20, R9.24). rdflib returns a blank node as its identifier,
  which has the form of a relative IRI, and several methods compared portals
  by that string. Where no direct portal between two holons was traversable
  and `find_portal` returned a blank-node portal, `traverse` and `dry_run`
  ran the portal named by the blank node's identifier, which can join two
  other holons, and `rollback_traversal` of an activity recorded before
  0.9.0 removed that portal's projection. They now raise `ValueError`, and
  the rollback removes nothing. `remove_holon` removed the portal named by
  the identifier of a blank-node portal incident to the removed holon, and
  now removes only the incident portals that are IRIs. `find_path` with a
  `capability` crossed a portal that serves nothing when a blank-node portal
  spelled the same served the capability, and with `include_blocked=True`
  crossed a blank-node portal when an IRI portal spelled the same served it.
  It now keeps a portal for a `capability` only when the portal is an IRI
  that declares the capability in a graph stating the source and target of
  the hop.
  `holon_neighborhood` and `find_portal_templates` returned one of a
  blank-node and an IRI portal or template spelled the same, and now return
  both.
- **`validate_iri` rejects every character SPARQL and Turtle exclude from an
  IRI** ([#70](https://github.com/zwelz3/holonic/issues/70), R9.41). It
  accepted `|`, `^`, the backtick, and the control characters other than NUL,
  tab, newline, and carriage return. `add_portal` therefore stored a portal
  whose IRI no SPARQL query can name, and `traverse`, `dry_run`,
  `traverse_path`, and `remove_portal` failed on that portal with a SPARQL
  parse error. `validate_iri` now rejects the characters a SPARQL or Turtle
  `IRIREF` excludes and the controls U+007F to U+009F, and accepts every
  other character, including some that RFC 3987 excludes from IRIs.
  `add_holon`, `add_portal`, `add_portal_template`, and the other methods
  that validate an IRI raise `ValueError` for these characters. A portal with
  such an IRI that another writer stored is returned by discovery with
  `is_traversable` false, and `find_path` routes around it unless called
  with `include_blocked=True`. `traverse` and `dry_run` use another open
  portal between the pair where one exists, and `traverse_portal` and
  `remove_portal` raise `ValueError` for its IRI.
- **`remove_holon` keeps a layer graph another holon registers**
  ([#59](https://github.com/zwelz3/holonic/issues/59), R9.20). A graph can be
  registered on several holons, for example one boundary passed by IRI to
  `add_boundary` on each. Removing one of those holons deleted the graph's
  contents for all of them, and the others stayed registered to an empty graph.
  `remove_holon` now deletes a layer graph, with its typing and metadata, only
  when no other holon registers it; otherwise it removes only the removed
  holon's binding. A kept graph loses a `cga:graphRole` value that no
  remaining holon's binding backs. With `metadata_updates="eager"`, the
  metadata of each surviving graph that held a removed portal is refreshed.
- **`remove_holon` keeps a layer graph only for a registered holon**
  ([#68](https://github.com/zwelz3/holonic/issues/68), R9.20). The sharing
  check counted a binding triple of any subject in any graph, so a binding
  stated in another holon's interior, or in the layer graph itself, kept the
  graph and its registry typing after every holon that registered it was
  removed. The check now counts a binding only when the registry types its
  subject `cga:Holon`, and the `cga:graphRole` check uses the same scope.
  From a kept layer graph, `remove_holon` deletes every triple whose subject
  is the removed holon and whose predicate is outside the PROV-O namespace, so
  a holon recreated under the same IRI no longer inherits its
  `cga:permitsType` policy. A graph bound with `cga:hasLayer` is
  now removed with the holon's other layer graphs; it was left behind. The
  keep-or-delete decision is made for every layer graph before any is
  deleted, so it no longer depends on the order the holon registered its
  layers (D-0.9.0-6).
- **`remove_holon` deletes the class inventory records of a deleted layer
  graph** ([#74](https://github.com/zwelz3/holonic/issues/74), R9.20). The
  `cga:ClassInstanceCount` records of a deleted graph stayed in the registry
  after its other metadata was deleted. `remove_holon` and `remove_layer` now
  release a layer graph through one helper, which deletes them. Both methods
  also remove the registry mirror of a portal or portal template declared in a
  deleted graph unless a graph the call does not delete, other than the
  registry, an interior, a projection, or a context, declares it as discovery
  reads its kind, so a portal between two other holons written only
  into the removed holon's boundary no longer stays in the registry.
- **`remove_holon` ignores a binding stated in a layer graph it deletes**
  ([#84](https://github.com/zwelz3/holonic/issues/84), R9.20). The sharing
  check counted a binding triple stated in one of the removed holon's own
  layer graphs, which the same call deletes. A graph that another holon bound
  only through such a triple was kept, left bound by nothing, and no later
  `remove_layer` or `remove_holon` call removed it. `remove_holon` now keeps a
  layer graph only when another registered holon's binding to it is stated
  in a graph the call keeps, and deletes the others with their typing and
  metadata. Layer graphs whose bindings register one another are kept. The
  `cga:graphRole` check on a kept graph no longer counts a binding stated in
  a deleted graph (D-0.9.0-6).
- **Capabilities are checked on write and matched per portal declaration**
  ([#72](https://github.com/zwelz3/holonic/issues/72), R4.2, R4.6).
  `add_portal` takes `capabilities`, an iterable of IRIs written as
  `cga:servesCapability`, as `add_portal_template` does. Both methods raise
  `ValueError` and write nothing when a capability, or a
  `cga:servesCapability` value stated in `extra_ttl`, is a literal or a blank
  node. A literal value was written before and then never matched.
  `find_path(capability=...)` crosses a portal only between the source and
  target of a declaration that serves the capability. It filtered by portal
  IRI, so a portal declared twice with different targets crossed both.
  `PortalInfo.capabilities` lists the capability IRIs each portal declares.
  `find_portals_from` and `find_portals_to` order portals by IRI, with every
  blank-node portal after every IRI portal, and apply `limit` and `offset` to
  portals. A portal with two types took two places in a page and was returned
  twice. `find_portal` returns the portal with the smallest IRI between the
  pair, and a blank-node portal only when no IRI portal joins the pair. Of
  several types, a `PortalInfo` reports the smallest whose whole
  `rdfs:subClassOf` chain to `cga:Portal` one graph states, else the smallest other than
  `cga:Portal`, and `None` for a portal typed only `cga:Portal`; a blank
  node is never reported as a type. The subclass chain is read from the
  registry or `urn:holonic:ontology:cga`, as for sealed portals. Of several labels or queries it reports
  the smallest, and `traverse`, `traverse_portal`, and `traverse_template`
  run the smallest query, where they ran the first the store returned.
  `add_portal` raises `ValueError` and writes nothing when a graph already
  declares the portal IRI, or the call's `extra_ttl` states it, with another
  `cga:sourceHolon` or `cga:targetHolon`. `add_portal` and
  `add_portal_template` also raise it, and write nothing, when `extra_ttl`
  states for another subject a second `cga:sourceHolon` or
  `cga:targetHolon`, one that is not an IRI, or one other than a graph
  already declares for it, so one portal IRI names one source and target.
  `add_portal` issues three ASK queries where it issued one, and five when
  `extra_ttl` states a pair for another portal; `add_portal_template`
  issues one more for each endpoint its `extra_ttl` states for another
  subject.
  `find_path` reads the new `sparql.PORTAL_CAPABILITIES` on every call
  (D-0.9.0-10). A discovery method,
  `find_path`, `traverse`, or `dry_run` issues one more SELECT,
  `sparql.PORTAL_CLASSES_AMONG_TEMPLATE`, when a portal it returns or runs
  has more than one type other than `cga:Portal`.
- **`fail_on_breach` no longer fails open on an unrecognized SHACL severity**
  ([#30](https://github.com/zwelz3/holonic/issues/30)). `_parse_shacl_report`
  matched severities by suffix and dropped any result it could not classify,
  so a shape declaring a custom severity left the membrane INTACT and
  `traverse(..., fail_on_breach=True)` injected the breaching data. Severities
  are now compared with `sh:Violation`, `sh:Warning` and `sh:Info` exactly, and
  a result with any other severity, or none, counts as a violation. `sh:Info`
  results, previously discarded, are kept in the new `MembraneResult.infos`
  and never lower health. `validate_membrane` and `dry_run` share one health
  rule (R3.6).
- **`MembraneResult.conforms` agrees between `validate_membrane` and
  `dry_run`.** `dry_run` passed `allow_infos=True` to pyshacl and
  `validate_membrane` did not, so a report holding only `sh:Info` results gave
  `conforms=True` from one and `False` from the other. Both now run SHACL
  through `run_shacl`, and `conforms` is false only for a result above
  `sh:Info` (R3.6).
- **Sixteen malformed `specl:Component` identifiers in `docs/SPEC.ttl`.**
  specl splits a `constrains:` value on every comma, and seven requirements
  listed symbols as `path (a, b)`, which produced components such as
  `holonic/client.py (freshness` and `is_stale)`. The lists are now written
  `path (a), path (b)`, and `test_spec_constrains_items_have_no_comma_inside_parentheses`
  fails on the old pattern.
- **Six CGA terms carried no `skos:definition`, `rdfs:label` or
  `rdfs:comment`** — `MembraneHealth`, `interiorTripleCount`, `lastIngestion`,
  `splitRationale`, `mergeRationale` and `splitTarget`, each sitting beside
  documented siblings. Now documented; a term nobody but its author can read is
  dead in a second sense. Guarded by `test_every_term_is_documented`.
- **`docker-compose.fuseki.yml` names an image that exists**
  ([#73](https://github.com/zwelz3/holonic/issues/73)). Docker Hub has no
  `apache/jena-fuseki` repository, so `pixi run test-integration` failed at
  `docker compose up`. The file now runs `stain/jena-fuseki:5.1.0`, which
  packages the Apache Jena Fuseki 5.1.0 binary distribution, and starts
  `fuseki-server --mem --update /holonic_itest` in place of the image's
  entrypoint. The image's entrypoint installs a `shiro.ini` that requires
  admin credentials for the `/data` and `/update` endpoints. Fuseki's default
  `shiro.ini` leaves dataset endpoints anonymous.
- **`docs/SPEC.md` reports zero SHACL warnings** (was 11). On 2026-12-11
  its maturity is 100% and its Requirement subscore 94/94. Open issues gained accountability metadata: OQ6
  a recommendation and owner (and lost a duplicated `status:` line), OQ10 and
  OQ11 an owner. OQ4 moved to `resolved` — its lazy-mode gate was usage
  evidence that never arrived, and the absence of usage was itself the
  determining criterion.
- `scripts/spec_compliance_check.py` no longer treats a compound check id such
  as `R9.4-predicates` as its own requirement, which had reported spurious
  implementation drift.
- **An IRI read back from the store is checked before holonic places it in
  query, update, or Turtle text** ([#128](https://github.com/zwelz3/holonic/issues/128),
  item 1; D-0.9.0-21). Caller Turtle can store an IRI that holds a character
  `validate_iri` rejects, such as `>`, by writing it as a `\u` escape, and
  0.8.0's fix for second-order injection (S3) did not reach every site that
  reads such an IRI back. The metadata refresh placed each class IRI of a
  graph in its update, `remove_holon` placed each portal IRI stated with the
  holon as source or target in the updates that remove the portal,
  `update_portal` placed each stored type of the portal in the update that
  removes it, and a traversal placed the target's stored interior graph in
  the registry Turtle that binds it. The surface reports of
  `collect_audit_trail`, `derivation_chain`, `portal_traversal_history`,
  `get_holon` as the expanded holarchy view calls it for each holon
  `list_holons` returns, `CustomSPARQL`, and `FusekiBackend.graph_exists`
  placed a stored IRI in query text. With the default
  `metadata_updates="eager"`, such an IRI in a holon's interior changed the
  text of an update against the registry. Each of these sites now checks the
  stored IRI for a character that a SPARQL IRIREF excludes: `<`, `>`, `"`,
  `{`, `}`, `|`, `^`, a backtick, a backslash, or U+0000 to U+0020. An IRI
  that holds a control from U+007F to U+009F passes this check, so each of
  these sites gives it the outcome it gave before this change. The outcomes
  that changed for such an IRI since 0.8.x come from holonic#70 and are
  listed in its entry under Breaking. Where the IRI
  is one item of a read or removal over many, holonic leaves it out: the
  class inventory leaves out such a class, `remove_holon` skips such a
  portal and keeps its triples (as it already skipped a template IRI that
  `validate_iri` rejects), and a surface report leaves out such a boundary
  graph. Where the IRI is what the call reads or writes, holonic raises
  `ValueError`: `derivation_chain`, `portal_traversal_history`, `get_holon`,
  `CustomSPARQL`, `FusekiBackend.graph_exists`, and a traversal whose target
  interior is such an IRI, which raises before it writes anything. Every
  layer binding holonic writes to the registry checks both of its IRIs.
  `collect_audit_trail` and `holarchy_to_yfiles(show_internals=True)` now
  leave out a holon whose IRI `validate_iri` rejects and continue. For an
  IRI that holds a character a SPARQL IRIREF excludes, such as `>`, 0.8.x
  raised for the whole call: `ValueError` from `collect_audit_trail` and
  pyparsing's `ParseException` from `holarchy_to_yfiles`. For an IRI that
  holds a control from U+007F to U+009F, 0.8.x read the holon, holonic#70
  made both calls raise `ValueError` for the whole call, and they now leave
  the holon out, as the holonic#70 entry under Breaking states.
  `update_portal`, `remove_portal`, and `remove_portal_template` remove the
  stored values with a graph pattern and name no stored IRI.
- **The pipeline methods validate IRIs at entry, and `remove_holon` checks
  its IRI** ([#128](https://github.com/zwelz3/holonic/issues/128)).
  `attach_pipeline`, `register_pipeline`, `list_pipelines`, `get_pipeline`,
  and `run_projection` placed the caller's IRIs in registry Turtle,
  context-graph Turtle, or query text without `validate_iri`. Each now raises
  `ValueError` for an IRI `validate_iri` rejects, before it writes anything.
  The Breaking entry "Writers check the graph and agent IRIs they write
  before writing" describes the `store_as` checks of `project_holon`,
  `apply_pipeline`, and `run_projection` and the `agent_iri` check of
  `run_projection`.
  `remove_holon` placed its `iri` in its updates, and now raises `ValueError`
  before it changes anything when `iri` holds a character a SPARQL IRIREF
  excludes.
- **`update_portal` checks every argument before its first write**
  ([#128](https://github.com/zwelz3/holonic/issues/128), item 3). It removed
  the portal's types before it checked the new type, and wrote a new query
  or label passed in the same call before that. A `portal_type` that is
  neither an IRI nor a prefixed name raised `ValueError`, and one with a
  prefix other than `cga:` raised rdflib's `BadSyntax`; either left a
  `cga:SealedPortal` untyped and traversable. Both now raise before
  anything is removed or written, so a refused call changes nothing. Two
  values still pass the check and open a sealed portal: `"cga:"` and a
  blank-node label such as `"_:x"` ([#146](https://github.com/zwelz3/holonic/issues/146), Known issues).

### Known issues

- **Provisional clauses** (holonic#110, SPEC C6). The following shipped
  without the maintainer's first-hand confirmation that rule 6 of
  `AGENTS.md` requires. `docs/SPEC.md` marks each requirement with a nested
  bullet that begins "Provisional (C6)", and each is to be confirmed in
  0.10.0 ([#137](https://github.com/zwelz3/holonic/issues/137)).
  - R3.4: running pyshacl with SHACL Advanced Features, leaving out the
    boundary's `sh:rule` triples with no option to run them, logging a
    warning that gives their number and names the shapes that declare them,
    not writing the interior, and applying the same rule in `dry_run()`.
  - R3.6: the whole requirement.
  - R3.7: the whole requirement, including the conditions under which
    `ShapeTargetError` is raised and the ontology terms `cga:permitsType`
    and `cga:untargetedTypeSeverity`. Its last sentence, which refuses two
    or more values of `cga:untargetedTypeSeverity`, was confirmed by the
    maintainer on holonic#143.
  - R4.1: the refusal of the registry graph by `add_portal` and
    `add_portal_template`.
  - R4.6: the whole requirement, including the ontology term
    `cga:servesCapability`, `cga:ServesCapabilityShape`, the checks of
    `extra_ttl`, one source and target per portal IRI, and matching a
    capability per declaration.
  - R9.30: traversing the portals `find_path` returns, and passing
    `capability` and `unscoped_portals_allowed`.
  - R9.34: re-running the CONSTRUCT of the portal or template the activity
    used.
  - R9.35: the scopes `cga:DatasetRole` and `cga:InteriorRole` select,
    matching only the three IRIs, and the same rule for `traverse_template`.
  - The domain of `cga:constructQuery`, the union of
    `cga:TraversalSpecification` and `cga:ProjectionPipelineStep`. This
    item is an ontology change, which rule 6 covers and D-0.9.0-5 records,
    rather than a SPEC clause, so `docs/SPEC.md` marks nothing for it.
- **Decision records that depart from the append-only rule** (rule 7 of
  `AGENTS.md`, holonic#110). D-0.9.0-6 and D-0.9.0-11 were rewritten in place
  on 2026-12-06: each states the amended rule in its decision text and lists
  its first choice as an alternative. D-0.4.2-2 and D-0.4.2-3 carry
  amendment notes that state the amendment by D-0.9.0-6 instead of pointing
  to an entry. Eleven further entries carry amendment notes with text
  ([#124](https://github.com/zwelz3/holonic/issues/124)). The entries stand
  as written in 0.9.0. D-0.9.0-6, D-0.9.0-11, and D-0.4.2-2 record the
  rules of R9.20 and R9.45. The maintainer confirmed R9.20 on holonic#117,
  and confirmed R9.45 there except one sentence changed afterwards, which
  the maintainer confirmed on holonic#125. D-0.4.2-3's note records that
  `ask()` is part of the store contract, which no requirement states.
- **Open paths by which one holon's data or operations change another's**
  (rule 3 of `AGENTS.md`). Each is an open issue:
  - `remove_holon` and `remove_layer` delete the removed holon's statements
    outside the PROV-O namespace from a graph another holon keeps as its
    interior or projection
    ([#109](https://github.com/zwelz3/holonic/issues/109)).
  - The layer writers `add_interior`, `add_boundary`, `add_projection`, and
    `add_context` still accept the registry graph and the ontology graphs as
    `graph_iri`, and `remove_holon` then deletes the graph, as on 0.8.0
    ([#112](https://github.com/zwelz3/holonic/issues/112)). `register_layer`
    and `remove_layer` refuse them.
  - The `cga:PortalTemplate` type checks, the layer bindings that scope a
    traversal and select the membrane's graphs, the portal edges of
    `project_holarchy`, `Q.TRAVERSAL_SPECIFICATION`, and the portals
    `remove_holon` collects are still read from every graph
    ([#116](https://github.com/zwelz3/holonic/issues/116)).
  - `traverse_portal(inject_into=...)` can write into the registry or into a
    boundary graph that declares portals
    ([#119](https://github.com/zwelz3/holonic/issues/119)).
  - A traversal can write into a graph that the target or a third holon binds
    as a boundary, which changes that holon's membrane
    ([#121](https://github.com/zwelz3/holonic/issues/121)).
  - A layer graph that `remove_holon` keeps because of a binding stated
    outside the registry outlives every holon that bound it
    ([#94](https://github.com/zwelz3/holonic/issues/94)).
  - `update_portal` removes the portal's old query, label, and types from
    every graph that states them, including another holon's interior,
    projection, or context ([#141](https://github.com/zwelz3/holonic/issues/141)).
  - `remove_holon(X)` removes, as a portal, every IRI that any graph states
    with `cga:sourceHolon` or `cga:targetHolon` X, by subject and from every
    graph. When that IRI is a registered holon, the holon is unregistered and
    its layer graphs stay in the store. `add_portal` accepts a registered
    holon's IRI as a portal IRI, and `remove_portal` on it unregisters the
    holon ([#153](https://github.com/zwelz3/holonic/issues/153)).
  - `project_holon`, `apply_pipeline`, and `run_projection` replace the graph
    `store_as` names, which can be the registry, the ontology or shapes
    graph, or another holon's boundary ([#154](https://github.com/zwelz3/holonic/issues/154)).
  - A `cga:hasLayer` statement in any graph that binds a holon to an IRI
    `validate_iri` rejects makes `refresh_metadata` of that holon raise
    `ValueError` ([#156](https://github.com/zwelz3/holonic/issues/156)).
  - Data delivered or stored for one holon can change another holon's
    membrane or portal on a default configuration, because the layer
    bindings are read from every graph (#116) and a traversal writes into
    the graph they select (#121). In the first path, no earlier traversal
    is needed. Three statements stored in any named graph G, whether G is
    another holon's interior, a context, or a graph bound to no holon,
    namely `<T> cga:hasBoundary <G>`, `<S> sh:deactivated true` for a shape
    S of T, and `<T> cga:permitsType <C>`, make G a boundary of T. T's next
    `traverse(..., fail_on_breach=True)` then writes a node that S rejects
    and reports INTACT. A traversal can also deliver such statements: one
    into a target whose interior and boundary are separate graphs delivers
    an untyped statement that binds the target's interior as one of its
    boundaries, and the untargeted check reads only typed nodes. In the
    second path, a statement in one holon's
    interior binds the registry as another holon's interior, so a
    traversal into that holon writes its projection into the registry,
    which declares every portal (R4.8), and a statement in the projection
    can widen or redirect a third holon's portal. `record_traversal` and
    `record_validation` also accept the registry or another holon's interior
    as `context_graph`
    ([#112](https://github.com/zwelz3/holonic/issues/112),
    [#121](https://github.com/zwelz3/holonic/issues/121)).
    The following query lists each layer binding that a graph other than
    the registry states and the registry does not; replace
    `<urn:holarchy:registry>` with the dataset's `registry_iri` when it
    differs. A row names a graph that acts as a layer of `?holon` although
    the registry does not state that binding.

    ```sparql
    PREFIX cga: <urn:holonic:ontology:>
    SELECT ?g ?holon ?p ?graph WHERE {
      GRAPH ?g {
        ?holon ?p ?graph .
        FILTER(?p IN (cga:hasInterior, cga:hasBoundary, cga:hasProjection,
                      cga:hasContext, cga:hasLayer))
      }
      FILTER(?g != <urn:holarchy:registry>)
      FILTER NOT EXISTS { GRAPH <urn:holarchy:registry> { ?holon ?p ?graph } }
    }
    ```
- **`remove_holon` skips a portal whose IRI a SPARQL query cannot name**
  (R9.20, D-0.9.0-21; [#87](https://github.com/zwelz3/holonic/issues/87)).
  Such an IRI holds a character that a SPARQL IRIREF excludes, such as `>`
  stored through a `\u` escape in caller Turtle. `remove_holon` removes the
  holon and leaves the triples of an incident portal with such an IRI, so
  they still name the removed holon as the portal's source or target.
  `find_portals_from` and `find_portals_to` still list the portal, with
  `is_traversable` false. A holon added later under the same IRI has the
  portal as its own. `remove_portal` raises `ValueError` for the portal's
  IRI. After `remove_holon`, `HolonicDataset.update` with the update in
  [#87, comment 7600684922](https://github.com/zwelz3/holonic/issues/87#issuecomment-7600684922),
  with the removed holon's IRI in place of `<holon>` and
  `PREFIX cga: <urn:holonic:ontology:>` declared, removes the portal's
  triples from every graph. It also removes the triples of every other IRI
  that a graph states with that holon as `cga:sourceHolon` or
  `cga:targetHolon`. This departs from R9.20, which requires the cascade to
  every portal named by an IRI where the holon is source or target. #87, in
  the 0.10.0 milestone, proposes that `remove_holon` remove such a portal by
  that graph pattern.
- **`remove_holon` raises part-way for a layer binding whose graph IRI the
  check rejects** (R9.20, D-0.9.0-21, Implications;
  [#87](https://github.com/zwelz3/holonic/issues/87)). When the registry
  states a layer binding of a holon to such an IRI, `remove_holon` of that
  holon removes the holon's incident portals and then raises `ValueError`;
  the holon stays registered without them. Caller Turtle can write the
  binding with a `\u` escape. `add_portal(..., extra_ttl=...)` for another
  holon accepts it, and the portal's registry mirror copies it into the
  registry. `remove_portal`, `remove_holon` of the portal's source, and
  `remove_layer` leave the binding in the registry, so only
  `HolonicDataset.update` removes it. A binding stated only outside the
  registry is not read by `remove_holon`, which removes the holon. In
  either case, while the holon is registered, `refresh_metadata` of it
  raises ([#156](https://github.com/zwelz3/holonic/issues/156)).
- **Defects tracked for a later release.** Each is an open issue:
  - `MembraneResult.conforms` is true when a node shape declared at
    `sh:Info` has a property shape that reports a Violation, though health
    is COMPROMISED (R3.6; [#126](https://github.com/zwelz3/holonic/issues/126)).
  - A `fail_on_breach=True` traversal into a holon whose boundary graphs
    hold no triples, or that has no boundary, writes a typed node that no
    shape targets, where one unrelated triple in the boundary makes the same
    traversal raise `MembraneBreachError` (R3.7; [#130](https://github.com/zwelz3/holonic/issues/130)).
  - A projection that states its nodes' type a subclass of a class the
    target's boundary names with `cga:permitsType` exempts those nodes from
    the untargeted check, and the axiom stays in the target interior (R3.7;
    [#131](https://github.com/zwelz3/holonic/issues/131)).
  - `rollback_traversal` re-runs the portal's or template's current
    CONSTRUCT and removes every resulting triple from every interior of the
    target, including triples the target held before the traversal or
    another traversal delivered, and leaves `cga:lastProjectionHash`, so
    the same traversal run again injects nothing (R9.34;
    [#129](https://github.com/zwelz3/holonic/issues/129)).
  - On the rdflib backend, `add_holon` or a layer writer whose Turtle fails
    to parse leaves the statements before the error written, where the
    Fuseki backend writes nothing ([#132](https://github.com/zwelz3/holonic/issues/132)).
  - `get_activity` returns `None` for every validation activity, which
    `collect_audit_trail` reports ([#133](https://github.com/zwelz3/holonic/issues/133)).
  - `traverse(inject=False, agent_iri=...)` records a traversal activity and
    `prov:wasDerivedFrom` although it writes nothing to the target
    ([#134](https://github.com/zwelz3/holonic/issues/134)).
  - `classify_sparql` returns `'select'` for an update whose `WHERE` clause
    holds a subquery, and raises `ValueError` for a one-line query whose
    prefix IRI contains `#` ([#135](https://github.com/zwelz3/holonic/issues/135)).
  - `validate_iri` and the writers accept a relative IRI, which the Turtle
    writers resolve against the working directory and the SPARQL reads do
    not, so `get_holon` does not find a holon added under a relative IRI
    ([#136](https://github.com/zwelz3/holonic/issues/136)).
  - `find_path` returns a route through a portal template that has lost its
    CONSTRUCT query: after `remove_layer` deletes the boundary of the holon
    that offers the template, while the source holon's boundary still states
    the template's `cga:sourceHolon` and `cga:targetHolon`, `find_path`
    reports the template as traversable and `traverse` raises `ValueError`
    (R9.20; [#87](https://github.com/zwelz3/holonic/issues/87)).
  - `cga.ttl` does not declare `cga:DatasetRole`, which traversal reads as a
    value of `cga:sourceLayer` and `cga:PortalTemplateShape` lists
    ([#151](https://github.com/zwelz3/holonic/issues/151)).
  - `update_portal(portal_iri, portal_type="cga:")` and
    `portal_type="_:x"` replace a `cga:SealedPortal` type, and `find_path`
    and `traverse` then use the portal ([#146](https://github.com/zwelz3/holonic/issues/146)).
  - `get_activity`, `last_traversal`, and `build_construct` place the
    caller's IRI in query text without `validate_iri`
    ([#140](https://github.com/zwelz3/holonic/issues/140)).
  - `validate_all` raises `ValueError` for the whole dataset when any graph
    types as `cga:Holon` an IRI that `validate_iri` rejects
    ([#147](https://github.com/zwelz3/holonic/issues/147)).
  - On a backend that binds by substitution, as `FusekiBackend` does, a
    bound IRI that contains the name of a later binding is rewritten
    ([#93](https://github.com/zwelz3/holonic/issues/93)), and a portal IRI that contains `?registry` makes
    `find_portals_from` and `find_path` raise a parse error
    ([#155](https://github.com/zwelz3/holonic/issues/155)).
- `add_portal` and `add_portal_template` write the default boundary graph
  `<holon>/boundary` without binding it to the holon, so a statement added to
  that graph by hand is not read, where 0.8.x read it. Whether the writers
  bind the graph is open in
  [#122](https://github.com/zwelz3/holonic/issues/122).
- Four parser warnings remain, all one upstream limitation: specl 1.0 cannot
  express a `urn:` vocabulary namespace, so the CGA terms under `governs:`
  emit as literals instead of IRIs. Reported upstream. Until it is resolved,
  CI cannot adopt `specl-translate --fail-on-warning` (available as the
  `spec-gate` task). Re-namespacing the ontology to work around this is
  explicitly **not** planned.
- OQ10 remains `open`, capping the OpenIssue subscore at 10/11. It is a
  genuine unresolved design question, not a missing annotation. OQ11 was
  resolved by R3.7.

### Consumer requests disposition

Requests from Weft, a consumer of holonic. Each shipped request is stated as
the requirements listed, and an open one is not in 0.9.0.

| Request | Requirements | Disposition |
|---------|--------------|-------------|
| Link a portal to the capability it serves ([#57](https://github.com/zwelz3/holonic/issues/57)) | R4.6 | **Shipped**; Provisional |
| Honor sealed, non-traversable, and icon portals in `find_path` and `traverse` ([#58](https://github.com/zwelz3/holonic/issues/58)) | R4.5, R9.24 | **Shipped** |
| Keep a layer graph another holon registers when `remove_holon` removes a holon ([#59](https://github.com/zwelz3/holonic/issues/59)) | R9.20 | **Shipped** |
| Traverse a portal template into a target bound per run ([#60](https://github.com/zwelz3/holonic/issues/60)) | R4.7, R5.5 | **Shipped** |
| Unregister one layer graph from a holon that stays ([#74](https://github.com/zwelz3/holonic/issues/74)) | R9.45 | **Shipped** |
| Apply SPARQL-based targets in membrane validation and count each shape's focus nodes (zwelz3/weft#39, zwelz3/weft#90; pull request [#100](https://github.com/zwelz3/holonic/pull/100)) | R3.4, R3.8 | **Shipped**; R3.4 Provisional |
| Bind a graph the store already holds as a layer (zwelz3/weft#101; pull request [#104](https://github.com/zwelz3/holonic/pull/104)) | R9.46 | **Shipped** |
| A query helper that requires a version scope ([#52](https://github.com/zwelz3/holonic/issues/52)) | None | Open |
| A backend that reads model versions from Flexo MMS ([#53](https://github.com/zwelz3/holonic/issues/53)) | None | Open |
| Let `traverse` choose the target interior that receives a projection ([#65](https://github.com/zwelz3/holonic/issues/65)) | None | Open |
| Report untargeted injected nodes at Violation without `fail_on_breach` ([#66](https://github.com/zwelz3/holonic/issues/66)) | None | Open |
| Render complex SHACL result paths in `ShapeViolation.path` ([#67](https://github.com/zwelz3/holonic/issues/67)) | None | Open |
| `add_holon` accepting more than one holon type ([#105](https://github.com/zwelz3/holonic/issues/105)) | None | Open question, 0.10.0 milestone |

## [0.8.0] - 2026-08-12

Security- and correctness-hardening release driven by the v0.7.1 holonic audit.
This release contains **breaking changes**; see `docs/MIGRATION.md`.

### Security

- **Turtle/SPARQL injection in provenance writes (S1).** `record_traversal`
  and `record_validation` (including the no-op path) now validate every IRI
  argument and escape the label literal before templating, closing an
  injection vector where a crafted IRI could append arbitrary triples.
- **Type-term injection (S2).** `holon_type` / `portal_type` are now checked
  against a strict PNAME shape or validated as a full IRI. A `':'`-containing
  value is no longer spliced raw into the Turtle body; malformed values raise
  `ValueError`.
- **`_escape_construct` backslash blindness (S4).** Backslashes are escaped
  before quotes so a trailing backslash can no longer break out of a
  triple-quoted CONSTRUCT literal.
- **Portal CONSTRUCT fail-open (S5).** A portal is now scoped to its source
  holon (projections, else interior) and **never** silently widened to the
  whole dataset. Whole-dataset traversal requires an explicit opt-in. See
  *Breaking* below.
- **Sealed-portal bypass (S6).** The seal check is now a fail-closed exact
  `ASK { ?g { <portal> a cga:SealedPortal } }`, so a dual-typed portal can no
  longer slip past the previous nondeterministic `SELECT ... LIMIT 1`.
- **Second-order store-derived IRI injection (S3).** The read path no longer
  splices result-row IRIs back into fresh query text. The ~30 `?holon` /
  `?from_holon` / `?graph` sites in `client.py` and the `ScopeResolver` BFS
  walk in `scope.py` now pass IRIs as validated `rdflib.URIRef` bindings
  through a single `_bind_iri` chokepoint; the write-only metadata refresh
  path (SPARQL UPDATE, no `initBindings`) validates every graph/holon IRI at
  entry. An IRI that reached the store via raw ingestion (bypassing the
  validating `add_*` methods) is now rejected with `ValueError` or
  `n3()`-escaped rather than becoming a delayed injection primitive.
- **`since` injection in `collect_audit_trail` (S7 — not an audit finding;
  found while remediating S1–S6).** The audit-trail query
  is assembled by string surgery, and `limit` / `offset` were already
  `int()`-cast, but the caller's `since` string was interpolated raw into the
  `FILTER`. A value carrying a quote closed the typed literal and appended
  attacker-chosen patterns to a query the caller believed was a timestamp
  filter. `since` is now validated against a strict `xsd:dateTime` shape
  (anchored `\A`/`\Z`, so a trailing newline cannot smuggle a second line)
  and emitted through rdflib's `n3()`, the same escaping the `**bindings`
  contract uses.

### Breaking

- `collect_audit_trail(since=...)` raises `ValueError` for a value that is not
  a well-formed `xsd:dateTime`, including `since=""`. Previously a malformed
  value reached the SPARQL engine, where an ill-typed comparison silently
  matched nothing — a filter that returned an empty trail rather than an
  error. Callers passing a `datetime` should pass `dt.isoformat()`.
- `traverse_portal()` / `traverse()` no longer run a portal's CONSTRUCT
  against the entire dataset when the source holon has no projections. They
  scope to the source's interior instead, and raise `ValueError` when the
  source has neither projections nor interiors. Pass
  `unscoped_portals_allowed=True` (or declare `cga:sourceLayer
  cga:DatasetRole` on the portal) to restore the legacy behaviour.
  Scoping narrows **which graphs are visible**, not how the CONSTRUCT is
  evaluated: the in-scope layers are still presented as named graphs, so a
  portal written as `WHERE { GRAPH ?g { ... } }` — the idiom every portal
  used when CONSTRUCTs ran against the whole dataset — keeps working, with
  `?g` binding to in-scope graph IRIs only. Portal queries need no rewrite.
- `add_holon(holon_type=...)` / `add_portal(portal_type=...)` raise
  `ValueError` on a type term that is neither a valid PNAME nor a valid IRI.
- **`ProjectionPipeline` execution methods dropped their `backend` parameter
  (A3).** `ProjectionStep.apply`, `ProjectionPipeline.apply`,
  `apply_to_graph`, and `apply_to_lpg` no longer accept `backend=`. The
  parameter existed only to redirect CONSTRUCT steps to `backend.construct()`,
  which ran them against the whole dataset and caused the scope-leak/chaining
  bug fixed above. Materialize the source graph first, then call `apply`
  (as `HolonicDataset.apply_pipeline` already does). See MIGRATION.md.
- **Backend `**bindings` value contract (A1/A2).** `query`/`construct`/`ask`
  now bind values by explicit rdflib term type: a value that is already an
  rdflib `Node` binds verbatim, and any other Python value binds as a typed
  `Literal`. IRIs must therefore be passed as `rdflib.URIRef` (of any scheme).
  This replaces the 0.7.x heuristic that promoted only `urn:`-prefixed strings
  to IRIs and silently mis-bound `http://` strings — and `FusekiBackend`, which
  previously discarded bindings entirely, now honors them safely.

### Fixed

- **Scoped portal traversal no longer flattens named graphs.** The first cut
  of the S5 scoping fix merged the in-scope layers into a single
  `rdflib.Graph`, which made any portal CONSTRUCT containing
  `GRAPH ?g { ... }` unevaluable — rdflib raises "You performed a query
  operation requiring a dataset (i.e. ConjunctiveGraph), but operating
  currently on a single graph." That is the shape every portal written
  before 0.8.0 uses, since CONSTRUCTs then ran against the whole dataset, so
  the break was broad and the error message pointed nowhere near the cause.
  The scope is now rebuilt as an `rdflib.Dataset` holding each in-scope layer
  under its own IRI (`default_union=True`, matching `RdflibBackend`), so both
  idioms work and `?g` still binds only to in-scope graphs. Scope graphs are
  collected through `_safe_layer_graph`, so an unmaterialized layer in the
  scope no longer aborts the traversal on Fuseki.
  Note the remaining asymmetry: `run_projection` merges a holon's interiors
  into one unnamed graph before running pipeline CONSTRUCT steps, so a
  `GRAPH` clause is not available there. That is longstanding and
  intentional — transform steps operate on a flat graph and intermediate
  results have no named-graph identity.
- **yFiles visualizations work on `yfiles-jupyter-graphs` 2.x.** 2.0 renamed
  `hierarchic_layout` to `hierarchical_layout`; the viz widgets called the
  1.x name unconditionally, so every hierarchic render — the default for all
  four widget families — raised `AttributeError`. Layout dispatch now lives
  in `holonic.viz._layout.apply_layout`, which resolves whichever spelling
  the installed version provides, so 1.x and 2.x are both supported. holonic's
  own `"hierarchic"` token is unchanged (`"hierarchical"` is accepted as an
  alias), and an unknown token now raises `ValueError` instead of silently
  falling through to the default layout.
- **An unmaterialized layer graph no longer aborts validation for the whole
  holarchy.** A layer can be registered (`cga:hasInterior` /
  `cga:hasBoundary`) before it holds any triples; Fuseki's Graph Store
  Protocol answers 404 for such a graph, which raised out of
  `validate_membrane` and therefore out of `validate_all`, which walks every
  holon in one loop. The membrane-collection sites now route through
  `_safe_layer_graph`, which treats absence as "contributes no triples" —
  equivalent for a union — while letting every other backend error
  propagate, so an unreachable store can never be mistaken for an empty one.
  When an *absent boundary* is the reason a holon has no shapes, the
  `MembraneResult.report_text` names the graphs instead of reading
  identically to "this holon defines no constraints".
- `RdflibBackend` caches parsed SPARQL for reused template strings
  (`prepareQuery` LRU), removing the per-call reparse cost on the parameterized
  read path (audit P1).
- **Fail-closed traversal is now verified (E1).** `traverse(fail_on_breach=True)`
  has passing tests that drive a genuine SHACL `Violation` (an injected instance
  of the boundary's `sh:targetClass` that violates a `sh:minCount`) and assert
  both `MembraneBreachError` and a byte-identical target interior. The two
  `sh:targetClass`-with-no-instances cases remain documented `xfail`s (SPEC
  OQ11).
- **Breach rollback no longer poisons the no-op cache (E2).** The
  `cga:lastProjectionHash` is now written only *after* validation passes, so a
  rolled-back breach leaves no stored hash; a retry after fixing the boundary
  re-injects instead of reporting a phantom no-op. The hash is written in a
  single `DELETE/INSERT WHERE` (replacing the prior read + delete + parse).
- **Breach rollback preserves concurrent writes (C2).** Rollback now removes
  exactly the triples the call injected (via targeted `DELETE DATA`) instead of
  replacing the whole interior graph, so a triple written to the same interior
  by another writer is no longer clobbered. (Blank-node-bearing projections
  still assume exclusive access — see `docs/MIGRATION.md`.)
- **`FusekiBackend` works inside a running event loop (C1).** Operations now run
  on a dedicated worker-thread loop, so calls from a Jupyter kernel or an async
  web handler no longer raise `RuntimeError: Cannot run the event loop while
  another loop is running`.
- **`FusekiClient.__aenter__` no longer orphans a live session** by
  unconditionally overwriting `self._session`; it now guards like `open()`.
- **Projection pipeline CONSTRUCT steps no longer leak the whole dataset
  (A3).** A `ProjectionPipeline` CONSTRUCT step now always runs against the
  graph it is handed (the previous step's output), instead of, when a backend
  was present, running against the entire backend dataset. This fixes two
  bugs at once: `apply_pipeline()` no longer folds triples from *other* holons
  into a single holon's projection, and multi-step pipelines now chain
  correctly (step *n* sees step *n-1*'s output). See Breaking, below, for the
  signature change this required.

### Changed

- **`FusekiBackend` reuses one client/session for its lifetime (P5)** instead of
  opening and tearing down an `aiohttp.ClientSession` (and TCP/TLS connection)
  per call. Call `close()` — or use the backend as a context manager
  (`with FusekiBackend(...) as be:`) — to release the pooled session and worker
  loop deterministically; a `weakref.finalize` handler does so best-effort at
  garbage-collection time.
- **`holarchy_summary()` reads health from persisted records by default (P4).**
  The health distribution is now derived from each holon's most-recent
  persisted `ValidationRecord` in a single aggregate query instead of
  re-running pyshacl on every holon. Holons that have never been validated no
  longer contribute to the distribution. Pass `live_health=True` for the old
  re-validate-every-holon behaviour. See `docs/MIGRATION.md`.

### Performance

- **`holarchy_summary()` no longer makes ~4+N round-trips (P4).** Counts and
  roots come from one `list_holons_summary()` pass plus an aggregate portal
  `COUNT`; health from one `LATEST_HEALTH` query; staleness from the P7
  aggregate. Per-holon `memberOf` probes and per-holon `validate_membrane`
  calls are gone.
- **`iter_holons()` runs 2 queries instead of 1+4N (P3).** Layer graphs for a
  page of holons are fetched in one `LIST_HOLON_LAYERS` query and grouped in
  Python rather than four per-holon layer queries each. Return type is
  unchanged (`HolonInfo`).
- **`stale_holons()` uses one aggregate query instead of ~5N (P7).** A single
  `MAX(?timestamp)`-per-holon query (`LATEST_TRAVERSALS`) determines staleness;
  materialization then rides the 2-query `iter_holons()`.
- **Graph metadata refresh issues one UPDATE instead of two (P2).** The eager
  per-write path now runs a single `DELETE/INSERT/WHERE` per graph (and per
  holon rollup) rather than a separate clear-then-insert, halving the update
  round-trips and closing the window between them. `batch()` remains the
  recommended wrapper for bulk ingestion.
- **The CGA ontology + shapes are parsed once per process (P6).** The bundled
  Turtle sources are parsed into a module-level cached `rdflib.Graph` and their
  triples copied into each new dataset's backend; a persistent backend that
  already holds the ontology graph skips the upload (`graph_exists` guard).

### Added

- `FusekiBackend.close()` and context-manager support (`__enter__`/`__exit__`).
- **`HolonicError` exception base (audit A1).** A new top-level
  `holonic.HolonicError` is the common base for every exception the library
  raises. `MembraneBreachError`, `SealedPortalError`, `FusekiError`, and
  `TransformNotFoundError` now derive from it, so `except HolonicError`
  catches the whole family. Each also keeps the builtin base it already
  subclassed (`SealedPortalError`→`ValueError`, `FusekiError`→`RuntimeError`,
  `TransformNotFoundError`→`KeyError`), so existing handlers are unaffected —
  see MIGRATION.md.
- **`holonic.GraphNotFoundError`** — a backend-agnostic "this named graph is
  not in the store" error, exported from `holonic` and
  `holonic.backends.store`. `AbstractHolonicStore.get_graph` still says
  backends SHOULD return an empty graph for a missing IRI; a backend that
  cannot (Fuseki: GSP answers 404 for both absent and empty) now MUST raise
  this type. `FusekiClient` raises `FusekiGraphNotFound`, which subclasses
  both it and `FusekiError`, so pre-0.8.0 `except FusekiError` handlers are
  unaffected and callers can detect absence by type rather than by matching
  `"not found"` / `"404"` in a message.
- **`ProjectionPipeline.to_spec(iri, description=None)` (audit A3).** Converts
  a code-assembled pipeline into a declarative, registry-persistable
  `ProjectionPipelineSpec` — the canonical pipeline model — so a pipeline can be
  registered via `register_pipeline()` and executed through `run_projection()`.
  Transform steps are translated to their registered names; an unregistered
  inline transform callable raises `ValueError`. New helper
  `holonic.plugins.name_for_transform()` backs the callable→name lookup.

### Internal

- `HolonicDataset.traverse()` decomposed into focused helpers
  (`_resolve_target_interior`, `_projection_hash`, `_inject_projection`,
  `_rollback_injection`, `_store_projection_hash`, `_record_traversal_outcome`),
  cutting its cyclomatic complexity (audit CQ2).
- `project_to_lpg()` decomposed into `_find_list_heads`, `_find_blank_parents`,
  and `_build_nodes_and_edges` (with per-triple `_project_triple`), and its six
  keyword knobs bundled into an internal `ProjectionOptions` dataclass — cutting
  the function's cyclomatic complexity from ~48 (audit CQ3). Behavior is
  unchanged; the existing projection tests cover it.
- Projection-pipeline registry and execution extracted from the `HolonicDataset`
  god class into a new `holonic._pipelines.PipelineManager` delegate (audit
  AR1/CQ1), following the existing `MetadataRefresher`/`ScopeResolver` pattern.
  The public methods (`register_pipeline`, `register_pipeline_ttl`,
  `attach_pipeline`, `list_pipelines`, `get_pipeline`, `run_projection`) are
  unchanged thin wrappers; the private helpers `_pipeline_to_ttl`,
  `_step_from_node`, `_read_pipeline_steps_ordered`, and
  `_record_projection_activity` moved off `HolonicDataset` onto the manager.
  Behavior is unchanged; the plugin/pipeline tests cover it.
- Console-oriented read projections extracted from `HolonicDataset` into a new
  `holonic._console.ConsoleReads` delegate (audit AR1/CQ1, "core → console
  layering"): `list_holons_summary`, `get_holon_detail`, `holon_interior_classes`,
  `holon_neighborhood`, `list_portals`, and `get_portal` now carry their logic on
  the delegate, with unchanged thin wrappers on `HolonicDataset`. Behavior is
  unchanged; the console/browser tests cover it.
- **`HolonicDataset` god-class decomposition completed (audit AR1/CQ1).** The
  four remaining clusters were extracted onto delegates following the same
  pattern as `PipelineManager`/`ConsoleReads`: `holonic._membrane.MembraneValidator`
  (`validate_membrane`, `validate_all`), `holonic._provenance.ProvenanceLog`
  (recording plus the audit/derivation/rollback reads over those records),
  `holonic._portals.PortalRegistry` (portal declaration, mutation, and
  discovery), and `holonic._traversal.TraversalEngine` (portal crossing: layer
  scoping, CONSTRUCT execution, projection injection/rollback, outcome
  recording). `client.py` drops from 3862 to 2842 lines and `HolonicDataset`
  from 89 methods to 81 — every public method retained as an unchanged thin
  wrapper, so the facade is API-identical. Verified against the full suite at
  568 passed / 9 skipped / 2 xfailed, unchanged from before the extraction.

  Two deliberate asymmetries. The traversal privates moved *without* facade
  wrappers, because each was called only from inside that cluster — so the
  extraction removes them from the facade rather than merely relocating them;
  the one in-tree test pinning `_scoped_dataset` (the S5 scoping property) was
  repointed at the delegate. And `_safe_layer_graph`, `_register_layer`, and
  `_maybe_refresh` deliberately **stayed** on `HolonicDataset`: holon writes,
  portals, traversal, validation, provenance, and projections all call them, so
  they are shared infrastructure, not any one cluster's property. Pushing them
  into a delegate would have forced the other five to reach through it.

### CI / tooling

- mypy is now part of `lint-check` (ratcheted per-module as code is cleaned).
- `aiohttp` is available in the dev environment; the Fuseki backend tests no
  longer skip unconditionally.
- Added a dockerized Apache Jena Fuseki integration suite
  (`pixi run test-integration`, opt-in `--integration` marker).
- The notebook harness now executes every example in a real IPython kernel
  (nbclient) instead of a substring heuristic that produced false greens.
- **`ipykernel` / `nbclient` / `nbformat` are declared test dependencies.**
  The notebook harness needs a `python3` kernelspec, which used to arrive
  transitively (jupyterlab in the `dev` environment, nbconvert in
  `deps-lint`). The `py311` / `py313` CI environments pull neither, so every
  notebook failed with `NoSuchKernel` before executing a cell. They are now
  declared in `feature.deps-test` and in the `test` extra, next to the task
  that needs them.
- **Release gate (packaging).** The "Verify package" CI step now runs
  `twine check dist/*` and, on a `refs/tags/v*` build, asserts the git tag
  equals `holonic.__version__` (failing the job on a mismatch) — the check that
  would have caught the 0.7.1 artifact drift. The PyPI publish step gained
  `skip-existing: true` so a re-run of a partially-published tag no longer
  hard-fails on immutable files.
- **`sync_notebooks_to_jlite.py` pins widget distributions to the syncing
  environment.** ipywidgets resolves a widget's frontend labextension by name
  and semver, and `jupyter lite build` bakes that labextension into the site
  from this environment — so a browser that resolves a different version off
  PyPI renders an empty output area instead of raising, which is close to
  undebuggable from the reader's side. Pins are rewritten on every sync (a
  re-pin overwrites rather than stacks), and a distribution missing from the
  environment is left alone with a warning, since there is then no bundled
  frontend to match.

### Documentation

- **Core project docs are no longer dropped from the site (audit
  "toctree drops core docs").** `SPEC`, `DECISIONS`, `MIGRATION`, and
  `CHANGELOG` are now first-class Sphinx pages via include-shims
  (`docs/source/{spec,decisions,migration,changelog}.md`); `index.md`'s
  "Project" toctree and its inline links point at them instead of the
  unresolvable `../SPEC`/`../DECISIONS`/`../MIGRATION`/`../../CHANGELOG` paths
  that silently omitted them. A new `test_docs_structure.py` guard fails if any
  `index.md` toctree entry stops resolving to a real document. (`fail_on_warning`
  is intentionally left `false`: rendering these large docs surfaces a
  pre-existing content-formatting warning class that is out of scope for this
  release; the toctree regression is guarded by the test instead of by `-W`.)
- **Dangling `verifiedBy:` traceability repaired (audit
  "spec-verifiedby dangling").** 39 of the requirement→test citations in
  `docs/SPEC.md` (and the generated `docs/SPEC.ttl`) named test node IDs that
  no longer existed after tests were reorganized into classes; each is now
  repointed to the current node ID, or marked `verifiedBy: none` where no test
  genuinely covers the requirement (6 such gaps: R1.4, R5.2, R5.3, R5.4, R9.2,
  R9.44). A new `test_docs_structure.py` guard statically resolves every
  node-form citation, so a future rename that orphans a link fails CI.
- **Notebook 11 no longer dies on the first threaded cell under JupyterLite.**
  Pyodide compiles CPython without pthreads, so `Thread.start()` raises
  `RuntimeError: can't start new thread` and `ThreadPoolExecutor` fails the same
  way on first `submit` — which took out two of the three dispatch patterns the
  notebook exists to demonstrate. Both now branch on
  `sys.platform == "emscripten"`: the event-queue dispatcher drops its worker
  and drains cooperatively via a new `drain()` (`wait()` still works on both
  platforms), and the asyncio adapter drops its executor and runs the traversal
  inline inside the coroutine. Agent IRIs are unchanged, so the provenance
  comparison and pattern-comparison table further down stay accurate in the
  browser. Native Python takes the threaded path exactly as before.
- **Notebook 13's viz install actually installs something under JupyterLite.**
  `%pip install "holonic[viz]"` was a no-op in the browser: the injected
  per-notebook cell has already installed a plain `holonic`, and micropip treats
  an already-present distribution as satisfying the requirement — extras
  included — so `yfiles_jupyter_graphs` never landed and the failure surfaced as
  a `ModuleNotFoundError` several cells later. The cell now names the packages
  explicitly, sidestepping extras resolution, and imports the widget package
  immediately so a failed install is reported where it happened. The retry is no
  longer silenced or wrapped in a second `except`.
- **Notebook 13 explains a holonic/yFiles version skew instead of raising
  `AttributeError`.** yFiles 2.0 renamed `hierarchic_layout` to
  `hierarchical_layout`; releases before 0.8.0 call the 1.x name directly, and
  JupyterLite installs holonic from PyPI, so a reader gets that broken pairing
  until 0.8.0 ships. The install cell now detects the combination — absence of
  `GraphWidget.hierarchic_layout` together with absence of the
  `holonic.viz._layout` shim — and raises with both versions and the two ways
  out. The check is a capability probe rather than a version comparison, because
  the working tree carries the shim while `__version__` still reads `0.7.1`
  until the release bump.

### Dependencies

- Declared the effective `rdflib>=7,<8` ceiling explicitly in `pyproject.toml`
  and `pixi.toml` rather than inheriting it transitively from `pyshacl`; the
  library binds directly against rdflib 7 APIs (`Dataset` `default_union`,
  `initBindings` term semantics).
- **Capped `yfiles-jupyter-graphs` below 3** in `pyproject.toml` and `pixi.toml`.
  The previous open-ended `>=1.7` is what broke 0.7.1 in the field: yFiles 2.0.0
  landed on 2026-08-10, ~2.5 months after that release, renaming
  `hierarchic_layout` to `hierarchical_layout`, so any clean
  `pip install holonic[viz]` from then on resolved an incompatible major and
  raised `AttributeError` on the default layout. `holonic.viz._layout` resolves
  either spelling, so both majors work now — the ceiling is there to stop the
  next major from repeating it.

## [0.7.1] - 2026-05-25 (bugfix)

- Fix jlite by adding explicit holonic install for each `.ipynb`. 
- Remove unused `pydantic` import. 

## [0.7.0] - 2026-05-11

Upstream consumer integration and API surface expansion. Driven by
friction points documented in `docs/UPSTREAM-RECOMMENDATIONS.md`
from a downstream FastAPI/React console application.

### Added

- **`classify_sparql(query)`** utility that returns the SPARQL
  form (`'select'`, `'ask'`, `'construct'`, `'describe'`,
  `'update'`). Strips comments and string literals before
  matching. Eliminates the need for consumers to reimplement
  SPARQL classification.
- **`validate_iri(iri)`** public entry point to the library's IRI
  validation. Raises `ValueError` for unsafe characters.
- **`get_activity(activity_iri)`** direct lookup of a single
  provenance activity by IRI. Returns `TraversalRecord`,
  `ValidationRecord`, or None. Eliminates the O(all) scan
  through `collect_audit_trail()`.
- **`holarchy_summary(max_age=, recent_limit=)`** aggregated
  dashboard snapshot returning `HolarchySummary` with holon
  count, portal count, root count, health distribution,
  staleness count, and recent activities. Reduces 4+ SPARQL
  round-trips to a single method call.
- **`on_traversal(callback)` / `on_validation(callback)`**
  notification hooks. Callbacks fire synchronously after each
  `traverse()` or `validate_membrane()`. Eliminates polling for
  same-process event detection.
- **`ShapeViolation` dataclass** with structured fields:
  `shape_iri`, `focus_node`, `path`, `value`, `message`,
  `severity`. Replaces opaque text-only violation reporting.
- **`MembraneResult.shape_violations`** field populated from
  the SHACL report graph with full `ShapeViolation` objects.
- **`HolarchySummary` dataclass** for dashboard integration.

### Changed

- **`collect_audit_trail()` now accepts pagination parameters:**
  `limit`, `offset`, `since` (ISO-8601 timestamp), and `kind`
  (`'traversal'` or `'validation'`). Filtering is pushed to the
  SPARQL engine via `ORDER BY DESC(?timestamp) LIMIT/OFFSET`
  and `FILTER(?timestamp > ...)`. Backward compatible; calling
  with no arguments returns the full trail as before.

### Upstream recommendations disposition

| # | Recommendation | Decision |
|---|---------------|----------|
| 1 | Async backend | Protocol definition deferred |
| 2 | Paginated audit trail | **Shipped** |
| 3 | Activity lookup | **Shipped** |
| 4 | SPARQL classification | **Shipped** |
| 5 | IRI validation (public) | **Shipped** |
| 6 | Derivation chain as graph | Declined (list[str] is correct) |
| 7 | Holarchy graph | Deferred |
| 8 | Dashboard summary | **Shipped** |
| 9 | find_path efficiency | Deferred |
| 10 | Change notification hooks | **Shipped** |
| 11 | Serialization / Pydantic | Declined (to_dict is stable API) |
| 12 | Membrane violation detail | **Shipped** |

## [0.6.0] - 2026-05-06

Comprehensive audit remediation. Addresses 38 of 40 gap tests from
the verified feature audit. Two remaining tests are marked `xfail`
pending resolution of SHACL target-class semantics (OQ11 in SPEC).

### Breaking

- **Portal CONSTRUCT queries now scope to projections by default.**
  When the source holon has registered projection graphs and the
  portal does not declare an explicit `cga:sourceLayer`, the
  CONSTRUCT query runs against the projection graphs rather than
  the full dataset. This prevents PII and sensitive data in raw
  interiors from leaking through unscoped CONSTRUCT queries.
  Portals that need full-dataset access can declare
  `cga:sourceLayer cga:InteriorRole` explicitly.

### Added

- **`MembraneResult.is_healthy`** convenience property. Returns
  `True` when `health == MembraneHealth.INTACT`.
- **Portal type in data model.** `portal_type: str | None` field
  on `PortalInfo`, `PortalSummary`, `PortalDetail`. All discovery
  SPARQL queries updated to SELECT the portal's RDF subtype.
- **`SealedPortalError`** exception (subclass of `ValueError`).
  `traverse_portal()` raises it when the portal is a
  `cga:SealedPortal`, regardless of whether a CONSTRUCT query
  exists.
- **`validate_all()`** batch membrane validation returning
  `dict[str, MembraneResult]`.
- **`update_portal(iri, construct_query=, label=, portal_type=)`**
  in-place portal update preserving the IRI and metadata.
- **`traverse(fail_on_breach=True)`** fail-closed traversal. When
  validation returns COMPROMISED, injected triples are rolled back
  and `MembraneBreachError` is raised.
- **`traverse_path(source, target)`** multi-hop traversal along
  the shortest portal path. Records provenance per hop.
- **`dry_run(source, target)`** simulates a traversal without
  mutating state. Returns projected triples and a what-if membrane
  result.
- **`compose(holon_iris, layers=)`** unions interior graphs across
  multiple holons into one queryable `rdflib.Graph`.
- **`last_traversal(holon_iri)`** returns the most recent
  `TraversalRecord` targeting a holon.
- **`derivation_chain(holon_iri)`** walks `prov:wasDerivedFrom`
  backward to return upstream holon IRIs.
- **`rollback_traversal(activity_iri)`** undoes a traversal by
  re-running the portal's CONSTRUCT and removing the projected
  triples from the target interior.
- **Incremental traversal.** `traverse()` computes a SHA-256 hash
  of the projected graph and compares against a stored hash
  (`cga:lastProjectionHash`). Identical projections are skipped
  as no-ops. Active only when `agent_iri` is provided.
- **Staleness tracking.** `freshness(holon_iri)` returns a
  `timedelta` since the last traversal. `is_stale(holon_iri,
  max_age=)` returns a boolean. `stale_holons(max_age=)` returns
  all stale holons.
- **Source layer scoping.** Portals can declare
  `cga:sourceLayer cga:ProjectionRole` or `cga:InteriorRole` to
  control which graphs the CONSTRUCT executes against. When no
  `sourceLayer` is declared, the library defaults to projection
  scope if projections exist.
- **SPEC requirements R9.23 through R9.37** covering all audit
  findings. **OQ11** captures the SHACL target-class gap as a
  critical open design decision.

### Audit Remediation (third-party + follow-up)

- **C1: Turtle injection fixed.** `_escape_ttl()` now applied to
  all user-supplied labels in `add_holon()`, `add_portal()`,
  `update_portal()`.
- **C2: `get_graph()` returns a copy.** `RdflibBackend.get_graph()`
  now creates a detached copy with namespace bindings instead of
  returning a live reference to the dataset graph.
- **S4: IRI validation at API boundaries.** `_validate_iri()`
  rejects empty strings and characters unsafe in Turtle/SPARQL
  contexts. Called at the top of all public `add_*` methods.
- **M1: SHACL report parsing uses structured graph.** Replaces
  fragile text scanning with `sh:ValidationResult` queries against
  the pyshacl report graph.
- **M2: Snapshot-based rollback.** `traverse(fail_on_breach=True)`
  snapshots the target interior before injection and restores it
  on breach. Eliminates the risk of removing pre-existing triples
  that overlapped with the projection.
- **M3: `ds.batch()` context manager.** Suppresses metadata refresh
  during the block and fires one consolidated refresh on exit.
  Nests safely. Restores mode on exception without refreshing.
- **M4: Concurrency semantics documented** in the `HolonicStore`
  protocol docstring.
- **O3: DEBUG logging** added to `add_holon`, `add_portal`,
  `traverse_portal`, `traverse`, `validate_membrane`.
- **O4: pydantic removed from hard dependencies.** Zero imports in
  the codebase; no longer installed as a required dependency.
- **S3 (partial): Dead `_get_or_create_loop` removed** from
  FusekiBackend. Connection pooling deferred to 0.7.

### Deferred to 0.7

- **S1:** Decompose `client.py` (~3,460 lines) into delegate modules.
- **S2:** Migrate to parameterized SPARQL queries via `initBindings`.
- **S3 (remaining):** FusekiBackend connection pooling.

### Fixed

- **`traverse()` now registers injected interiors.** Previously,
  `traverse_portal()` wrote triples but did not call
  `_register_layer()`, causing `validate_membrane()` to validate
  against an empty graph (vacuous INTACT false positive).
- **`get_holon()` rewritten to O(1).** Uses a direct filtered
  SPARQL query (5 queries total) instead of scanning all holons
  via `iter_holons()`.

## [0.5.0] - 2026-04-23

Breaking cleanup release. Removes the deprecated aliases that have
been warned about since 0.4.0, adds generator-based iteration for
large holarchies, and reorganizes the example notebooks into logical
sections with a landing page.

### Breaking

- **`GraphBackend` alias removed.** Use `HolonicStore` (or
  `AbstractHolonicStore` as a base class). The alias was deprecated
  in 0.4.0 and warned through all of 0.4.x.
- **`registry_graph` constructor kwarg removed.** Use `registry_iri`.
- **`ds.registry_graph` property removed.** Use `ds.registry_iri`.
- **`HOLONIC_SILENCE_DEPRECATION` env var is no longer needed.**
  There are no remaining deprecation warnings to silence.

### Added

- **`add_holon(holon_type=...)` kwarg** for asserting a functional
  subtype (e.g. `"cga:AgentHolon"`, `"cga:DataHolon"`) at creation
  time without raw SPARQL UPDATE. The holon always carries
  `a cga:Holon`; the kwarg adds a second `rdf:type` assertion.
- **Generator-based iteration with pagination.** New methods yield
  results lazily so large holarchies avoid full materialization:
  - `iter_holons(limit=, offset=)` — yields `HolonInfo` one at a time
  - `iter_portals_from(iri, limit=, offset=)` — yields `PortalInfo`
  - `iter_portals_to(iri, limit=, offset=)` — yields `PortalInfo`
  The existing `list_holons()` and `find_portals_from/to()` methods
  now delegate to the generators and also accept `limit`/`offset`.
  Pagination threads through to SPARQL LIMIT/OFFSET.
- **`bulk_load(holons=, portals=)` for batch construction.** Accepts
  lists of holon and portal specs (dicts matching the `add_holon()`
  and `add_portal()` parameter names), suppresses per-write metadata
  refresh during the batch, and fires one consolidated refresh at
  the end. Significantly faster than N individual `add_holon()` +
  `add_portal()` calls for initial holarchy construction.
- **`list_named_graphs()` is already a mandatory protocol method**
  on `HolonicStore` and implemented in both shipped backends. No
  change needed; R9.17 was already complete.
- **Projection method documentation clarified.** `project_holon()`
  and `run_projection()` are distinct operations, not aliases:
  `project_holon` is ad-hoc LPG structural collapse with no
  provenance; `run_projection` is governed pipeline execution with
  full PROV-O activity recording. Block comment in `client.py`
  explains the three projection methods and their purposes.
- **Notebook reorganization.** All 13 notebooks renumbered into
  logical sections (Foundations 01-03, Governance & Integration
  04-06, Operations 07-09, Advanced 10-13). Landing page
  (`00_start_here.ipynb`) rebuilt with sectioned tables and
  hyperlinks. All cross-references and titles corrected.
- **`py.typed` marker** added. Downstream consumers using mypy or
  pyright will now get type-checking support from holonic's
  annotations.
- **`__repr__` on `HolonicDataset`.** `repr(ds)` now shows
  `HolonicDataset(backend=RdflibBackend, holons=3, registry='...')`.
- **`to_dict()` on all dataclasses.** Every model and console-model
  dataclass (20 classes) inherits `_DictMixin` providing
  `to_dict()` for JSON-ready serialization. Enum values are
  converted to their string value automatically.
- **`export()` and `export_graph()`.** Serialize the entire dataset
  to TriG/N-Quads or a single named graph to Turtle/JSON-LD/N-Triples.
  Closes the build-to-persist gap: `ds.export()` is the
  complement to building a holarchy via `add_holon`/`add_portal`.
- **`summary()` portal display improved.** Shows
  `Label (source -> target)` when a label exists, plain
  `source -> target` when it doesn't. Eliminates the previous
  redundant display.
- **Developer landing page.** `notebooks/00_index.ipynb` provides
  a sectioned guide to all 13 example notebooks with descriptions,
  learning objectives, and a quick-reference code block. Separate
  from the JupyterLite landing page (`00_start_here.ipynb`); the
  sync script skips `00_`-prefixed notebooks so each directory
  keeps its own landing page.

### Fixed

- **Latent bug in `COLLECT_HOLONS` query.** Used `cga:classification`
  (nonexistent) instead of `cga:dataClassification`. Fixed in 0.4.3
  but included here for completeness.

## [0.4.3] - 2026-04-22

Ontology enrichment and holon subtype shapes. One **breaking change**:
`cga:dataClassification` is now an ObjectProperty ranging over
`cga:ClassificationLevel` individuals rather than a DatatypeProperty
accepting free-text strings. See `docs/MIGRATION.md` for the
migration path.

### Breaking

- **`cga:dataClassification` changed from DatatypeProperty to
  ObjectProperty.** Range is now `cga:ClassificationLevel`. Existing
  triples using string literals (`"CUI"`, `"SECRET"`) must be
  rewritten as IRI references (`cga:Internal`, `cga:Confidential`). The shipped
  individuals are `cga:Public`, `cga:Internal`, `cga:PII`, `cga:Confidential`,
  `cga:Restricted`) plus government tiers (`cga:CUI`, `cga:Secret`, `cga:TopSecret`). Downstream consumers may add domain-specific
  individuals. SHACL shapes now validate with `sh:class
  cga:ClassificationLevel` instead of `sh:datatype xsd:string`.

### Added

- **New SHACL shapes for holon subtypes:**
  - `cga:AgentHolonShape` — Info severity: agent holons should have
    interior (state/memory), boundary (output constraints), and
    context (execution history) layers populated.
  - `cga:AggregateHolonShape` — Warning severity via SPARQL: flags
    aggregate holons that have interior data but no traversal
    provenance linking that data to a `prov:Activity`. Catches
    holons misclassified as aggregates.
- **`notebooks/06_holon_subtypes.ipynb`** — new notebook exercising
  AgentHolon, AggregateHolon, and ClassificationLevel shapes. Shows
  well-formed vs. incomplete agent holons, correct vs. suspect
  aggregates, and the new typed classification values.
- **OQ10 added to SPEC** — upper-ontology alignment (BFO/CCO, gist)
  captured as a deferred open question with the alignment-not-import
  recommendation.

### Fixed

- **Latent bug in `COLLECT_HOLONS` query.** The query used
  `cga:classification` (nonexistent property) instead of
  `cga:dataClassification`. Classification values were silently
  never returned by the console model. Fixed.

## [0.4.2] - 2026-04-18

Structural lifecycle completion. The library now exposes clean
deletion for holons and portals, completing the CRUD surface that
`add_holon` / `add_portal` started. Portal creation gains
extensibility: `construct_query` is optional, the portal's RDF
type is customizable, and arbitrary Turtle can be appended via
`extra_ttl`. Portal discovery is relaxed to recognize any portal
subtype (previously hardcoded to `cga:TransformPortal`).

### Added

- **`HolonicDataset.remove_holon(iri)`** (R9.20) — cascading
  removal of a holon and all its state. Cleans up the registry
  entry, all four layer graphs, graph-typing triples,
  graph-level metadata records, the per-holon rollup, and every
  portal where the holon is source or target. Child holons that
  referenced the removed holon via `cga:memberOf` are orphaned
  (their `memberOf` triple is removed) but preserved. Provenance
  activities are preserved because provenance is immutable
  history. Idempotent — returns `False` for a non-existent IRI
  rather than raising.
- **`HolonicDataset.remove_portal(portal_iri)`** (R9.21) —
  targeted portal removal. Deletes all triples with the portal
  as subject from every graph containing them (typically the
  source boundary graph and the registry mirror). The boundary
  graph itself is preserved; sibling portals and SHACL shapes in
  the same graph are unaffected. Idempotent.
- **`add_portal()` gains three new parameters** (R9.22):
  `construct_query` is now optional (default `None`); the new
  `portal_type` kwarg (default `"cga:TransformPortal"`) lets
  callers create `cga:IconPortal`, `cga:SealedPortal`, or
  downstream subclasses; the new `extra_ttl` kwarg accepts
  additional Turtle triples for predicates carried by downstream
  portal subclasses. All existing positional-argument calls
  continue to work unchanged.
- **`cga:IconPortal` class** added to `cga.ttl`. Previously
  referenced in documentation but not declared in the ontology.
  An IconPortal represents a purely referential relationship
  between two holons — traversal returns an empty projection
  because no transformation is defined. Used when a relationship
  should be visible for discovery or display without implying a
  data flow.
- **Sharpened portal subclass semantics in the ontology.** The
  `cga:TransformPortal`, `cga:IconPortal`, and `cga:SealedPortal`
  skos:definition blocks now document the per-subtype
  `cga:constructQuery` expectations explicitly: TransformPortal
  requires one, IconPortal and SealedPortal must not carry one.
- **New SHACL shapes**: `cga:IconPortalShape` and
  `cga:SealedPortalShape` enforce the `cga:constructQuery
  maxCount 0` constraint at Warning severity. A TransformPortal
  silently reclassified to SealedPortal for temporary blocking
  retains its query definition but surfaces a warning, which is
  the intended behavior — the warning signals intent to
  reclassify back.
- **Ontology enrichment** — holistic review and improvement of
  `cga.ttl` and `cga-shapes.ttl`:
  - Ontology version bumped to 0.4.2 with `dcterms:modified`,
    `rdfs:seeAlso` (docs site, PROV-O, SHACL), and a `skos:note`
    about the standalone/alignment strategy (OQ10).
  - All 68 properties now carry `skos:definition` (29 were bare).
  - All four `LayerRole` individuals expanded from one-line to
    multi-line definitions covering what belongs in each layer,
    what the library writes automatically, and what downstream
    consumers add.
  - New `cga:ClassificationLevel` class with five individuals
    (`Public`, `CUI`, `PII`, `Secret`, `TopSecret`).
  - `cga:PortalType` individuals (`UnidirectionalPortal`,
    `BidirectionalPortal`) now have definitions and a note that
    directionality is orthogonal to subtype, populated by
    downstream consumers.
  - `cga:Holon` class gains a `skos:note` documenting the
    `dcterms:conformsTo` governance pattern.
  - New shapes: `cga:AlignmentHolonShape` (Warning: should have
    label and interior), `cga:HolonStewardshipShape` (Info: nudge
    for stewardship on all holon subtypes),
    `cga:ProjectionPipelineSpecShape` (Warning: should have label
    and steps), `cga:ProjectionPipelineStepShape` (Warning: step
    with neither transformName nor constructQuery does nothing).
  - Shapes file version bumped to 0.4.2.
- **`notebooks/04_governed_boundaries.ipynb`** — new notebook
  demonstrating governed boundary contracts. Exercises
  `cga:AlignmentHolon`, `cga:DataDomain`, `cga:dataSteward`,
  `cga:dataClassification`, `cga:usesAlignment`, and
  `PortalClassificationShape`. Builds a two-department holarchy
  with CCO and Schema.org ontologies, a governed portal with an
  alignment holon justification, and queries the full governance
  chain in a single SPARQL query.
- **Notebooks renumbered 04→05 through 11→12** to accommodate the
  new governed-boundaries notebook at position 04. All
  cross-references within notebooks updated. JupyterLite content
  and the landing notebook reflect the new numbering.
- **`src/holonic/test/test_lifecycle.py`** — 19 new tests
  covering the three lifecycle surfaces plus metadata-eager
  behavior during cascade.
- **`src/holonic/test/test_ontology.py`** — 5 new tests verifying
  the IconPortal class is declared and the three portal subtype
  shapes enforce their expected semantics (TransformPortal
  without query → violation; IconPortal/SealedPortal with query
  → warning; IconPortal/SealedPortal without query → conforms).

### Changed

- **Portal discovery queries relaxed.**
  `FIND_PORTALS_FROM/TO/DIRECT` in `holonic/sparql.py` no longer
  filter on `a cga:TransformPortal`. The `cga:sourceHolon` +
  `cga:targetHolon` predicate pair uniquely identifies a portal
  regardless of its specific subtype, and relaxing the filter
  means `cga:SealedPortal`, `cga:IconPortal`, and downstream
  subclasses created via the new `portal_type` kwarg are
  discoverable through the same public API.
- **Portal discovery deduplicated.** `FIND_PORTALS_FROM/TO/DIRECT`
  now use `SELECT DISTINCT`. The pre-0.4.2 queries matched the
  portal triples in every graph they appeared, which produced
  one duplicate row per additional graph (typically returning
  each portal twice — once from the boundary graph, once from
  the registry mirror). This was a latent bug; existing test
  assertions used `>= 1` rather than `== 1` and did not catch it.
- **`add_portal()` now fires `_maybe_refresh(graph_iri)`** after
  writing the portal triples, matching the invariant the other
  `add_*` methods maintain. Previously `add_portal` silently
  skipped metadata refresh — a latent bug surfaced while adding
  the lifecycle methods.

### SPEC updates

- **R9.20, R9.21, R9.22** added under "Shipped in 0.4.2" with
  full annotations (priority, constrains, acceptance,
  verifiedBy). Spec maturity remains at 100% (63/63 clean, 0
  violations, 0 warnings).
- **Compliance check script** extended with three new checks for
  R9.20–R9.22. Script now runs 64 checks total: 56 pass, 0 fail,
  8 manual (SHOULD items deferred per their recommendation
  text).

### Notes for downstream

No migration work is required for 0.4.2. All existing API
signatures continue to work unchanged; the three lifecycle
additions and the `add_portal()` new kwargs are additive. The
portal discovery relaxation affects what `find_portals_*`
returns when non-`TransformPortal` subtypes exist in the
registry — these were previously invisible to the public API
despite being declared in the ontology. If a downstream consumer
was relying on the hardcoded filter as a way to exclude
non-TransformPortal subtypes from results, they can re-add the
filter at the consumer level.

---

## [0.4.1] - 2026-04-18

Documentation, release hygiene, a new dispatch-patterns notebook,
restored JupyterLite deployment, and a new visualization example.
No library behavior changes.

### Added

- **`docs/source/dom-comparison.md`** — a dedicated documentation
  page mapping holonic concepts onto the W3C DOM for readers
  already familiar with that model. Covers the concept-mapping
  table, how holons might eventually be dispatched, and where the
  DOM analogy diverges. Expanded treatment of synchronous APIs
  over asynchronous substrates.
- **OQ9 in `docs/SPEC.md`** — captures DOM-style event
  propagation as a candidate coordination model, with status
  `deferred` and recommendation to verify strain against real use
  cases before committing to implementation.
- **`notebooks/11_dispatch_patterns.ipynb`** — demonstrates three
  dispatch patterns against the synchronous HolonicDataset API:
  direct synchronous, event-queue with a single worker, and
  asyncio over a single-worker `ThreadPoolExecutor`. Ties
  directly to the DOM comparison documentation. Includes a
  correctness note about rdflib's SPARQL parser not being
  thread-safe.
- **`notebooks/13_visualization.ipynb`** — restored yFiles-based
  visualization example. Uses `HolarchyViz`, `HolonViz`,
  `SPARQLExplorer`, and `ProvenanceViz` from the existing
  `holonic.viz` module. Begins with `%pip install
  "holonic[viz]"` to pull the optional `yfiles-jupyter-graphs`
  dependency.
- **JupyterLite deployment restored.** `jupyterlite/content/`
  now carries all example notebooks plus a new
  `00_start_here.ipynb` landing notebook that introduces the
  in-browser environment and its constraints. The `build_jl`
  pixi task outputs to `docs/source/_extra/jupyterlite/` and
  Sphinx's `html_extra_path` copies it verbatim into the output
  root at `/jupyterlite/`.
- **`.readthedocs.yaml`** — new config that runs `jupyter lite
  build` as a pre-build step, so the hosted docs at ReadTheDocs
  include the in-browser lab at `/jupyterlite/`.
- **"Try in browser" section** in `docs/source/index.md` linking
  to the hosted JupyterLite build.
- **`scripts/sync_notebooks_to_jlite.py`** — keeps
  `jupyterlite/content/` in sync with the canonical `notebooks/`
  directory. Invoked via `pixi run sync_notebooks_to_jlite`.
- **`scripts/spec_compliance_check.py`** — comprehensive
  release-gate audit that exercises each SPEC requirement against
  actual library behavior (not just specl annotation coverage).
  Invoked via `pixi run -e spec spec-compliance`. Reports
  53 pass, 0 fail, 8 manual (SHOULD items deferred per their
  recommendation text) for 0.4.1.
- **`ProjectionPipeline.apply_to_graph()`** — alias for
  `apply()` that matches the terminal-method naming used in SPEC
  R7.3 alongside `apply_to_lpg()`. Existing callers using
  `apply()` keep working unchanged.
- **PyPI badge** in the README (`shields.io/pypi/v/holonic`).
- **Note about conda-forge** in the README install section —
  package is available on PyPI now; `conda-forge` support is in
  progress.

### Changed

- **Spec maturity badge location** moved from `build/spec-badge.svg`
  to `static/spec-badge.svg` so the generated artifact is
  committed alongside other static assets rather than living in
  the (gitignored) build directory. README link updated.
- **Sphinx `release` in `docs/source/conf.py`** corrected from
  `0.2.0` to `0.4.1`. This was a stale config value driving an
  incorrect version label in the ReadTheDocs header.
- **Version bumped** to `0.4.1` in `pyproject.toml` and
  `src/holonic/__init__.py`.
- **`jupyterlite/requirements.txt`** rewritten; old file pinned
  `holonic>=0.1,<0.2` which was long stale.
- **SPEC R7.2 wording** aligned with actual implementation
  parameter names (`collapse_types`, `collapse_literals`,
  `resolve_blanks`, `resolve_lists`). No code change; purely a
  documentation accuracy fix surfaced by the new compliance
  check.

### Notes for downstream

No migration work is required for 0.4.1. Behavior, protocols,
and APIs are unchanged from 0.4.0. `ProjectionPipeline.apply()`
remains fully supported; `apply_to_graph()` is a new alias, not
a replacement. Upgrading is a drop-in version bump.

---

## [0.4.0] - 2026-04-16

**Breaking release.** The `GraphBackend` protocol is renamed
`HolonicStore`; the old name remains as a deprecated alias
through all of 0.4.x. `FusekiBackend` requires `dataset` as a
keyword argument. See `docs/MIGRATION.md` for a full checklist.

### Added

- **`HolonicStore` protocol** (`holonic.backends.store`) —
  replaces `GraphBackend` as the canonical backend interface.
  Identical mandatory surface.
- **`AbstractHolonicStore` ABC** — recommended base class for new
  backends. Marks mandatory methods as `@abstractmethod`;
  provides a placeholder for optional-method defaults that will
  grow over 0.4.x.
- **Optional native dispatch hook**: `refresh_graph_metadata(
  graph_iri, registry_iri)`. Backends that implement this method
  are called directly by `MetadataRefresher.refresh_graph`; backends
  without it get the generic Python fallback. Dispatch is
  duck-typed via `hasattr` — no registration required.
- **`registry_iri` parameter** on `HolonicDataset`. Replaces
  `registry_graph`; the old name remains as a deprecated
  keyword-only alias.
- **`docs/MIGRATION.md`** — per-release migration guide. 0.3.x →
  0.4.0 is the first entry.
- 13 new tests in `test_deprecation_and_dispatch.py` covering
  alias warnings, suppression via environment variable,
  parameter-rename compatibility, `FusekiBackend` constructor
  enforcement, and native-dispatch hook behavior.

### Changed (breaking)

- **`FusekiBackend` constructor**: `dataset` is now keyword-only.
  `FusekiBackend("http://...", "ds")` raises `TypeError`. Use
  `FusekiBackend("http://...", dataset="ds")`.
- **First-party backends inherit `AbstractHolonicStore`**.
  `RdflibBackend` and `FusekiBackend` now extend the ABC. Client
  code that tests `isinstance(backend, HolonicStore)` still
  works; code that tests `isinstance(backend, GraphBackend)` via
  the deprecated alias also still works.

### Deprecated

- **`GraphBackend`** importable from `holonic`, `holonic.backends`,
  and `holonic.backends.protocol`. Emits `DeprecationWarning` on
  first use per module per Python session. Scheduled for removal
  in 0.5.0.
- **`registry_graph` kwarg** on `HolonicDataset`. Emits
  `DeprecationWarning` when used. Scheduled for removal in
  0.5.0. Reading `ds.registry_graph` as an attribute is silent
  and remains supported through 0.4.x.

### Deprecation suppression

Set `HOLONIC_SILENCE_DEPRECATION=1` in the environment to
suppress all 0.4.0 deprecation warnings. Intended for CI usage
until downstream migration is complete.

### Internal

- New file: `src/holonic/backends/store.py`.
- `src/holonic/backends/protocol.py` converted to deprecation
  shim using `__getattr__`.
- `src/holonic/backends/__init__.py` rewritten to export new
  canonical names with a `__getattr__`-based `GraphBackend`
  alias.
- Package-level `src/holonic/__init__.py` gains a `__getattr__`
  shim for the same purpose.
- `src/holonic/client.py`: internal attribute renamed
  `self.registry_graph` → `self.registry_iri`. All 14
  internal call sites updated.
- `src/holonic/_metadata.py`: `refresh_graph` now discovers and
  dispatches to native `refresh_graph_metadata` when present.
- First-party backends inherit `AbstractHolonicStore`.
- New docs: `docs/MIGRATION.md`, `docs/DECISIONS.md` § 0.4.0.
- **Specl moved out of the default `dev` pixi environment.**
  A new dedicated `spec` environment pulls specl from git only
  when the spec pipeline is invoked (`pixi run -e spec ...`). Keeps
  day-to-day work from depending on a git pull of specl. See
  `CONTRIBUTING.md` § "Specl (optional, for spec work)".
- **SPEC.md fully annotated for 100% maturity.** Every requirement
  carries `priority`, `constrains`, `acceptance`, and `verifiedBy`
  sub-bullets. User stories carry `asA`, `soThat`, and `acceptance`.
  Open questions reformatted as `OQ1`–`OQ7` with `owner`,
  `recommendation`, and `status` sub-bullets. Requires specl 0.2.0+
  for the Phase 1 sub-bullet parser. Score: 60/60 requirements
  clean, 0 violations, 0 warnings. Badge rendered at
  `build/spec-badge.svg` and embedded in the README.

### Limits (known, documented)

- The optional protocol surface is currently one method
  (`refresh_graph_metadata`). Scope walking, bulk load, and
  pipeline execution native hooks are planned additively for
  0.4.x releases as evidence of native-backend benefit emerges.
- The deprecation-warning system uses module-level boolean
  flags. Multi-process deployments may emit the warning once per
  process rather than once per session cluster-wide. Acceptable
  for dev ergonomics; not a concern for production.

## [0.3.5] - 2026-04-16

### Added

- **Projection plugin system.** Projection pipelines are
  RDF-modeled specs in the registry; Python transforms are
  discovered via `importlib.metadata` entry points
  (`holonic.projections` group). Pipelines reference transforms
  by registered name. See `docs/DECISIONS.md` § 0.3.5.
- **`holonic.plugins` module** with:
  - `@projection_transform(name)` decorator for first-party
    transform registration.
  - `get_registered_transforms()` — merges first-party and
    entry-point transforms; first-party wins on name collision.
  - `resolve_transform(name)` — lookup by registered name.
  - `TransformNotFoundError` — raised at registration time when
    a pipeline references an unknown transform.
  - `transform_version(name)` — returns `"<pkg-name>==<version>"`
    for provenance recording.
  - `host_metadata()` — returns dict of hostname, platform,
    Python version, holonic version.
- **First-party transforms registered via entry points**:
  `strip_blank_nodes`, `localize_predicates`,
  `collapse_reification`. Declared in `pyproject.toml` under
  `[project.entry-points."holonic.projections"]`. Third-party
  packages register the same way.
- **CGA ontology section 9 (Projection Pipeline Vocabulary)** —
  adds `cga:ProjectionPipelineSpec` class,
  `cga:ProjectionPipelineStep` class, `cga:hasPipeline`
  (`Holon → Spec`), `cga:hasStep` (`Spec → rdf:List`), plus
  `cga:stepName`, `cga:transformName`, `cga:transformVersion`,
  `cga:runHost`, `cga:runPlatform`, `cga:runPythonVersion`,
  `cga:runHolonicVersion`. `cga:constructQuery` is reused from
  the portal vocabulary.
- **New `HolonicDataset` methods**:
  - `register_pipeline(spec)` — validates transform names, writes
    spec to registry, returns the spec IRI.
  - `register_pipeline_ttl(ttl)` — raw-Turtle escape hatch for
    advanced use.
  - `attach_pipeline(holon_iri, spec_iri)` — declares holon has
    access to a pipeline.
  - `list_pipelines(holon_iri)` — returns
    `ProjectionPipelineSummary` objects for attached pipelines.
  - `get_pipeline(spec_iri)` — returns full
    `ProjectionPipelineSpec` with step order preserved via
    `rdf:List` walk.
  - `run_projection(holon_iri, spec_iri, *, store_as=None,
    agent_iri=None)` — merges interior graphs, executes steps,
    optionally stores result as a projection layer, records a
    `prov:Activity` in the holon's context graph.
- **New dataclasses in `console_model`**:
  - `ProjectionPipelineSpec` — top-level pipeline with `iri`,
    `name`, `steps`, `description`.
  - `ProjectionPipelineStep` — one step with `name`,
    `transform_name`, `construct_query`.
  - `ProjectionPipelineSummary` — lightweight listing record.
- **Four new SPARQL templates**:
  `LIST_PIPELINES_FOR_HOLON_TEMPLATE`,
  `READ_PIPELINE_DETAIL_TEMPLATE`,
  `PIPELINE_STEPS_TEMPLATE`,
  `WALK_PIPELINE_LIST_TEMPLATE`.
- **Provenance recording for projection runs.** Activities carry
  `prov:used`, `prov:generated`, `prov:startedAtTime`,
  `prov:endedAtTime`, optional `prov:wasAssociatedWith`,
  `cga:transformVersion` per transform used, and four
  `cga:run*` host-metadata fields.
- **`run_projection` honors `metadata_updates`** per D-0.3.3-5.
  When `store_as` is set and mode is `eager`, the projection
  graph's metadata refreshes automatically. Same contract as
  other library-mediated writes.
- 20 new tests in `test_plugins.py` covering registration,
  validation, attachment, listing, detail readback,
  step-ordering preservation, execution with and without
  `store_as`, provenance recording, CONSTRUCT-only steps, the
  Turtle escape hatch, and multi-pipeline-per-holon scenarios.

### Design decisions

- `docs/DECISIONS.md` § 0.3.5 documents the 10 architectural
  decisions for this release: RDF-modeled pipelines + entry-point
  transforms (hybrid), `rdf:List` for step ordering, dataclass
  naming (`ProjectionPipelineSpec` / `ProjectionPipelineStep`),
  dogfooded entry-point registration for first-party transforms,
  loose provenance with host metadata, metadata-refresh
  consistency, narrow scope with console integration hooks,
  separate `holonic.plugins` module, transform signature
  conventions, naming.

### Internal

- Files touched: `__init__.py` (version, exports),
  `client.py` (pipeline methods + helpers), `console_model.py`
  (three new dataclasses), `sparql.py` (four templates),
  `projections.py` (first-party transforms registered via
  decorator), `ontology/cga.ttl` (section 9), `pyproject.toml`
  (version, entry points), `docs/DECISIONS.md`.
- New files: `plugins.py`, `test/test_plugins.py`.

### Limits (known, documented)

- Pipeline steps do not carry per-step arguments. Transforms are
  invoked with their defaults only. For parameterized transforms
  (e.g. `filter_by_class(class_iri)`), use the
  `construct_query` step form or wait for argument support in a
  later release.
- `transform_version()` returns `None` in source-only
  environments where `holonic` is not installed as a
  distribution. In normal `pip install` / `pip install -e .`
  environments it resolves the package and version correctly.
- Pipelines with `construct_query` steps execute the CONSTRUCT
  against the current in-memory intermediate graph via
  `rdflib.Graph.query().graph`. For multi-step CONSTRUCT
  pipelines, each step sees the previous step's output, not the
  original merged interior.
- Pre-0.3.5 projections registered via `project_holon(store_as=...)`
  or `apply_pipeline(store_as=...)` remain in place but have no
  associated `cga:ProjectionPipelineSpec`. A migration to
  synthesize minimal specs for historical projections is
  deferred to a later release (SPEC R9.11).
- Console integration is intentionally deferred. The
  `list_pipelines` and `get_pipeline` methods return
  console-shaped summary/detail records ready for consumption;
  the actual UI work lives in the `holonic-console` repo.

## [0.3.4] - 2026-04-16

### Added

- **Ontological graph categories.** Named graphs carry RDF types
  in the registry via a flat + role pattern: `<graph> a
  cga:HolonicGraph ; cga:graphRole cga:InteriorRole` (or
  `BoundaryRole`, `ProjectionRole`, `ContextRole`, `RegistryRole`).
  Type-based discovery (`SELECT ?g WHERE { ?g a cga:HolonicGraph ;
  cga:graphRole cga:InteriorRole }`) works without SPARQL
  entailment. Rationale: `docs/DECISIONS.md` § D-0.3.4-1.
- **CGA ontology section 8 (Graph Type Vocabulary)** — adds
  `cga:HolonicGraph` umbrella class, `cga:graphRole` property,
  `cga:RegistryRole` individual. `cga:LayerGraph rdfs:subClassOf
  cga:HolonicGraph` makes every existing LayerGraph discoverable
  via the new vocabulary.
- **Eager typing on registration.** `add_interior`, `add_boundary`,
  `add_projection`, `add_context` now write the typing triples
  alongside the layer binding. Zero API change; one extra triple
  per registration.
- **Registry self-typing.** The registry graph itself is typed as
  `cga:HolonicGraph` with `cga:graphRole cga:RegistryRole` on the
  first metadata refresh.
- **`holonic.scope` module.** Scoped discovery across the
  holarchy. Public classes: `ResolvePredicate` (protocol),
  `HasClassInInterior`, `CustomSPARQL`, `ResolveMatch`,
  `ScopeResolver`.
- **`HolonicDataset.resolve(predicate, from_holon, *, max_depth=3,
  order="network", limit=50)`** — BFS walk through the holarchy
  returning `ResolveMatch` records. Three topologies: `"network"`
  (outbound + inbound portals, default), `"reverse-network"`
  (inbound only), `"containment"` (`cga:memberOf` chain).
  `max_depth` clamps to `[0, 100]`; `limit` clamps to `[1, 10000]`.
  Strict BFS with alphabetical tiebreaking for determinism.
- **Two predicate classes.** `HasClassInInterior(class_iri)` uses
  the 0.3.3 class inventory when present, falls back to a direct
  interior query when not. `CustomSPARQL(ask_template)` is the
  escape hatch: templates use `{holon_iri}` and `{registry_iri}`
  placeholders substituted via `str.replace` so normal SPARQL
  braces do not need escaping.
- **Migration CLI: `holonic-migrate-registry`**. Backfills graph
  typing for layer graphs registered before 0.3.4. Dry-run by
  default; `--apply` writes. Idempotent. Added as a
  `[project.scripts]` entry point; also callable as `python -m
  holonic.cli.migrate_registry`.
- **Seven new SPARQL templates**: `TYPE_GRAPH_TEMPLATE`,
  `QUERY_GRAPH_TYPE_TEMPLATE`, `LIST_UNTYPED_LAYER_GRAPHS_TEMPLATE`,
  `WALK_OUTBOUND_PORTAL_NEIGHBORS_TEMPLATE`,
  `WALK_INBOUND_PORTAL_NEIGHBORS_TEMPLATE`,
  `WALK_MEMBER_OF_NEIGHBORS_TEMPLATE`,
  `ASK_HAS_CLASS_IN_INTERIOR_TEMPLATE`.
- 27 new tests: `test_typed_graphs.py` (ontology, eager typing,
  registry self-typing, migration CLI) and `test_scope.py`
  (predicate matching, BFS ordering, depth/limit clamps, three
  order modes, CustomSPARQL, standalone ScopeResolver).

### Design decisions

- `docs/DECISIONS.md` § 0.3.4 documents the 10 architectural
  decisions: flat + role (not subclass hierarchy) for graph
  categories, eager typing + migration CLI for backfill, narrow
  predicate API (two classes), strict BFS (no weighting),
  `holonic.scope` as a public module, typing in the existing
  registry graph, registry self-typing, health aggregates
  deferred, no protocol extension, naming.

### Internal

- Files touched: `__init__.py`, `client.py` (`_register_layer` +
  `__init__` + `resolve`), `_metadata.py` (`_ensure_registry_typed`),
  `sparql.py`, `ontology/cga.ttl`, `pyproject.toml`,
  `docs/SPEC.md`, `docs/DECISIONS.md`.
- New files: `scope.py`, `cli/__init__.py`,
  `cli/migrate_registry.py`, `test/test_typed_graphs.py`,
  `test/test_scope.py`.
- Version bumped in `__init__.py` and `pyproject.toml`.

### Limits (known, documented)

- `ASK_HAS_CLASS_IN_INTERIOR_TEMPLATE` has a fallback branch that
  queries the interior graph directly if the class inventory is
  missing (because `metadata_updates="off"` and no explicit
  refresh). This keeps correctness at the cost of slower ASK
  evaluations for unregistered callers.
- Additional predicate classes (`HasPortalProducing`,
  `HasShapeFor`, `LabelMatches`) are not yet shipped. Use
  `CustomSPARQL` for these cases. Upgrade path will be additive
  if evidence warrants first-class support.
- The `GraphBackend` protocol was NOT extended. Scope resolution
  is a pure Python implementation against the existing backend
  surface. Protocol split with optional mixin is held for 0.4.0.

## [0.3.3] - 2026-04-16

### Added

- **Graph-level metadata in the registry.** Per-graph triple counts,
  last-modified timestamps, and class inventories are now materialized
  as triples in the registry graph (`urn:holarchy:registry` by default,
  configurable via `HolonicDataset(registry_graph=...)`).
- **`HolonicDataset.refresh_metadata(holon_iri)`** — recompute and
  persist metadata for all layer graphs of a holon plus the per-holon
  rollup. Use after out-of-band backend writes.
- **`HolonicDataset.refresh_all_metadata()`** — same, for every holon
  in the registry. Returns holon count.
- **`HolonicDataset.get_graph_metadata(graph_iri)`** — read the
  currently-materialized `GraphMetadata` for a graph. Returns `None`
  if nothing has been written (either `metadata_updates="off"` with no
  explicit refresh, or the graph is unknown to the registry).
- **`HolonicDataset(metadata_updates=...)` parameter** — controls
  automatic refresh policy. `"eager"` (default) runs a refresh after
  every library-mediated write to a layer graph. `"off"` suppresses
  all automatic refreshes; callers use `refresh_metadata()` explicitly.
  Lazy mode is deliberately not included; see `docs/DECISIONS.md`
  § D-0.3.3-2.
- **`console_model.GraphMetadata`** — dataclass with fields `iri`,
  `triple_count`, `last_modified`, `refreshed_at`, `class_inventory`,
  `graph_role`. Re-exported from the top-level `holonic` package.
- **`HolonDetail` extended non-breakingly** — new optional fields
  `layer_metadata: dict[str, GraphMetadata]` and
  `holon_last_modified: str | None`. `get_holon_detail()` populates
  them when registry metadata is present.
- **CGA ontology section 7 (Graph-Level Metadata)** — adds
  `cga:ClassInstanceCount` class, per-graph properties
  (`cga:tripleCount`, `cga:lastModified`, `cga:refreshedAt`), inventory
  predicates (`cga:inGraph`, `cga:class`, `cga:count`), and the
  rollup `cga:holonLastModified`.
- **Eight new SPARQL templates in `holonic.sparql`**:
  `COUNT_GRAPH_TRIPLES_TEMPLATE`, `COUNT_GRAPH_TYPES_TEMPLATE`,
  `CLEAR_GRAPH_METADATA_TEMPLATE`, `CLEAR_HOLON_METADATA_TEMPLATE`,
  `READ_GRAPH_METADATA_TEMPLATE`, `READ_GRAPH_CLASS_INVENTORY_TEMPLATE`,
  `LIST_HOLON_LAYER_GRAPHS_TEMPLATE`, `LIST_HOLON_INTERIOR_GRAPHS_TEMPLATE`.
- **Internal `holonic._metadata.MetadataRefresher`** — unit-testable
  class that owns all graph-metadata computation. Uses stable inventory
  record IRIs (`<graph>/inventory/<slug>-<8-hex-hash>`) for
  idempotent clear + insert writes. Backend-agnostic; relies only on
  the `GraphBackend` protocol.
- 20 new tests in `test_metadata.py` covering: eager/off modes,
  refresh idempotence, multi-type inventory, inventory replacement on
  re-refresh, per-holon rollup across multiple interior graphs,
  custom registry graph, and reconciliation after out-of-band writes.

### Design decisions

- New `docs/DECISIONS.md` file captures the 10 architectural decisions
  made for 0.3.3 (registry-as-single-graph, two-mode update policy,
  reified class-inventory records, per-graph + per-holon metadata
  duality, write-trigger list, public API shape, deferred health
  aggregation, timestamp conventions, internal refresher pattern,
  naming). Append-only going forward.

### Internal

- Files touched: `__init__.py`, `client.py`, `console_model.py`,
  `sparql.py`, `ontology/cga.ttl`. New file: `_metadata.py`,
  `test/test_metadata.py`, `docs/DECISIONS.md`.
- Version bumped in `__init__.py` and `pyproject.toml`.

### Limits (known, documented)

- Direct `backend.put_graph()` / `backend.update()` calls bypass the
  eager refresh hook. Use `refresh_metadata()` to reconcile.
- `metadata_updates="lazy"` is not yet offered. Deferred pending
  evidence of a concrete need.
- Aggregate membrane health is not yet materialized in the registry.
  Deferred to 0.3.4 alongside scope resolution (see `DECISIONS.md`
  § D-0.3.3-7).

## [0.3.1] - 2026-04-13

### Added

- `holonic.console_model` module with operator-tool dataclasses:
  `HolonSummary`, `HolonDetail`, `ClassInstanceCount`,
  `NeighborhoodNode`, `NeighborhoodEdge`, `NeighborhoodGraph`
  (graphology-compatible via `to_graphology()`), `PortalSummary`,
  `PortalDetail`. Exported from the top-level `holonic` package.
- `HolonicDataset.list_holons_summary()` — single-query lightweight
  holon listing, no per-holon layer fan-out. The existing
  `list_holons()` is unchanged and remains the rich-`HolonInfo` path.
- `HolonicDataset.get_holon_detail(iri)` — full descriptor including
  layer graph IRIs and an interior triple count.
- `HolonicDataset.holon_interior_classes(iri)` — `(class_iri, count)`
  pairs across all interior graphs.
- `HolonicDataset.holon_neighborhood(iri, depth=1)` — portal-bounded
  BFS subgraph shaped for direct serialization to graphology JSON.
- `HolonicDataset.list_portals()` and `get_portal(iri)` — flat portal
  browsing, separate from the source/target-keyed `find_portals_*`
  family.
- `HolonicDataset.portal_traversal_history(iri, limit=50)` — recent
  PROV-O activities scoped to one portal. Limit is clamped to 10,000
  to bound runaway queries. **Note:** the current `RECORD_TRAVERSAL`
  template does not record the portal IRI as a structured triple, so
  history is filtered by `(source, target)` pair. Correct in the
  common case of one portal per ordered pair; if multiple portals
  share endpoints, results are pooled.
- `FusekiBackend(extra_headers={...})` and the underlying
  `FusekiClient(extra_headers={...})` — sets default headers merged
  into every outbound request. Per-call headers take precedence.
  Lets external orchestrators (e.g. holonic-console) pass bearer
  tokens, mTLS-handshake hints, or tenant identifiers through.
- New SPARQL templates in `holonic.sparql`: `COLLECT_HOLONS`,
  `COUNT_INTERIOR_CLASSES_TEMPLATE`, `COUNT_INTERIOR_TRIPLES_TEMPLATE`,
  `PORTAL_TRAVERSAL_HISTORY_TEMPLATE`.

### Internal

- Files touched: `client.py`, `sparql.py`, `__init__.py`,
  `backends/_fuseki_client.py`, `backends/fuseki_backend.py`,
  plus the new `console_model.py`. CRLF line endings on the touched
  source files normalized to LF; remaining files in the repo are
  untouched.

## [0.3.0] - 2026-04-07

### Added

- Holon visualization example
- Auto-docs

### Changed

- Extensions to the OWL and SHACL ontologies

### Fixed

- RDF-native holon depth computation and tree structure
