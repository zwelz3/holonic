# CGA Ontology

The **Context-Graph Architecture (CGA) Ontology** is a lightweight OWL
vocabulary that defines the structural concepts for holonic RDF systems.

## Files

| File | Description |
|------|-------------|
| `holonic/ontology/cga.ttl` | OWL/RDFS vocabulary — classes, properties, individuals |
| `holonic/ontology/cga-shapes.ttl` | SHACL shapes constraining valid holarchy registries |

## Organization (9 sections)

| Section | Topic | Added |
|---------|-------|-------|
| 1 | Structural classes (Holon, Portal, LayerGraph, LayerRole, MembraneHealth) | 0.2.x |
| 2 | Holon type taxonomy (DataHolon, AlignmentHolon, AgentHolon, ...) | 0.2.x |
| 3 | Governance (DataDomain, BusinessProcess, Capability, ...) | 0.2.x |
| 4 | Lifecycle (HolonStatus, HolonSplit, HolonMerge) | 0.2.x |
| 5 | Object properties (layer bindings, portal, authority, stewardship, ...) | 0.2.x |
| 6 | Datatype properties (holonDepth, classification, operational, ...) | 0.2.x |
| 7 | Graph-level metadata (ClassInstanceCount + per-graph properties) | 0.3.3 |
| 8 | Graph type vocabulary (HolonicGraph + graphRole) | 0.3.4 |
| 9 | Projection pipeline vocabulary (ProjectionPipelineSpec + steps) | 0.3.5 |

## Key Classes

| Class | Description |
|-------|-------------|
| `cga:Holon` | Entity with four-layer named-graph structure |
| `cga:TraversalSpecification` | Names a source holon and prescribes how data leaves it; subclass of `prov:Plan` (0.9.0) |
| `cga:Portal` | Governed traversal mechanism between holons; a TraversalSpecification whose target is bound at declaration |
| `cga:PortalTemplate` | TraversalSpecification whose target is bound per traversal; not a Portal (0.9.0) |
| `cga:TransformPortal` | Portal carrying a SPARQL CONSTRUCT query (reshapes data during traversal) |
| `cga:IconPortal` | Portal declaring a referential relationship with no transformation (traversal returns an empty projection) |
| `cga:SealedPortal` | Portal whose traversal is currently blocked; IRI persists for discovery and future re-opening |
| `cga:LayerGraph` | A named graph serving as one layer of a holon |
| `cga:LayerRole` | Individual: Interior, Boundary, Projection, Context, Registry |
| `cga:HolonicGraph` | Umbrella class for typed graphs (0.3.4; superclass of LayerGraph) |
| `cga:ClassInstanceCount` | Reified per-graph class inventory record (0.3.3) |
| `cga:ProjectionPipelineSpec` | Named, ordered pipeline of projection steps (0.3.5) |
| `cga:ProjectionPipelineStep` | One step carrying transform name or CONSTRUCT (0.3.5) |

### Portal subtype semantics

The three portal subclasses differ in whether they carry a `cga:constructQuery` and what traversal means for each. SHACL shapes in `cga-shapes.ttl` enforce these invariants.

| Subclass | `cga:constructQuery` | Traversal behavior | Shape severity for misuse |
|----------|---------------------|--------------------|--------------------------|
| `cga:TransformPortal` | **required** (minCount 1, maxCount 1) | Executes CONSTRUCT against source; produces projection | Violation if missing |
| `cga:IconPortal` | **forbidden** (maxCount 0) | Returns empty projection; relationship is purely referential | Warning if present |
| `cga:SealedPortal` | **forbidden** (maxCount 0) | Traversal blocked entirely; any query would never fire | Warning if present |

A `cga:PortalTemplate` must carry one `cga:sourceHolon` and one `cga:constructQuery`, must not carry a `cga:targetHolon`, and must not be typed one of the four portal classes or a class whose `rdfs:subClassOf` chain to `cga:SealedPortal` or `cga:IconPortal` the validated graph states; `cga:PortalTemplateShape` reports each breach as a Violation, and `cga.ttl` declares `cga:Portal owl:disjointWith cga:PortalTemplate`. `traverse_template()` binds the target for one traversal. It raises `SealedPortalError` for a template typed `cga:SealedPortal` or a subclass of it, or marked with a `cga:isTraversable` value other than the `xsd:boolean` `true`, and `ValueError` for one typed `cga:IconPortal` or a subclass of it.

Downstream extensions may declare subclasses of `cga:TransformPortal` that substitute a domain-specific transformation predicate (for example, a reference to a learned function) for `cga:constructQuery`. Such subclasses override the query requirement with their own SHACL shape; the ontology does not force every portal to carry a SPARQL query.

A portal typed with a downstream subclass of `cga:SealedPortal` is blocked, and one typed with a subclass of `cga:IconPortal` yields an empty projection, as for the superclass. Traversal recognizes a subclass when the registry or the ontology graph `urn:holonic:ontology:cga` states its whole `rdfs:subClassOf` chain within that one graph, and requires no inference regime (R4.8). An axiom in a holon's boundary or interior is not read. `add_portal()` writes its `extra_ttl` to the registry as well as the boundary graph, so an axiom passed there is read. A portal or template is blocked by any `cga:isTraversable` value other than the `xsd:boolean` `true`, a literal of datatype `xsd:boolean` whose lexical form is `true` or `1`; one with no value is not blocked by it. `add_portal()`, `bulk_load()`, and `add_portal_template()` refuse with `ValueError` a value of another datatype and an ill-typed `xsd:boolean` lexical form, such as `"no"^^xsd:boolean`, and `cga:IsTraversableShape` reports a value of another datatype written by other means as a Violation.

## Key Properties

### Layer bindings (0.2.x)

| Property | Domain → Range | Description |
|----------|---------------|-------------|
| `cga:hasLayer` | Holon → LayerGraph | Superproperty of the four bindings below; `remove_layer(holon, graph)` removes every binding from the holon to the graph, this one included (0.9.0) |
| `cga:hasInterior` | Holon → graph | Associates interior named graph(s) |
| `cga:hasBoundary` | Holon → graph | Associates boundary named graph(s) |
| `cga:hasProjection` | Holon → graph | Associates projection named graph(s) |
| `cga:hasContext` | Holon → graph | Associates context named graph(s) |

### Membrane validation (0.9.0)

| Property | Domain → Range | Description |
|----------|---------------|-------------|
| `cga:permitsType` | Holon → class | Stated in the holon's boundary; the class and its subclasses may enter the interior without a boundary shape that targets them |
| `cga:untargetedTypeSeverity` | Holon → `sh:Severity` | Stated in the holon's boundary; the severity at which validation reports an interior node no boundary shape targets. Default `sh:Info`, and `sh:Violation` for injected nodes in a fail-closed traversal. Two or more distinct values refuse validation with `ValueError`, and a value other than `sh:Violation`, `sh:Warning`, or `sh:Info` is read as `sh:Violation` |

### Portal (0.2.x, refined 0.4.2)

| Property | Domain → Range | Description |
|----------|---------------|-------------|
| `cga:sourceHolon` | TraversalSpecification → Holon | Traversal origin (all portal subtypes and templates; domain widened from Portal in 0.9.0) |
| `cga:targetHolon` | Portal → Holon | Traversal destination (all portal subtypes; never on a template) |
| `cga:sourceLayer` | TraversalSpecification → layer role | Part of the source the query reads: `cga:ProjectionRole`, `cga:InteriorRole`, or `cga:DatasetRole` for the whole dataset (declared in 0.9.0). `cga:DatasetRole` itself is not yet declared in `cga.ttl` (holonic#151) |
| `cga:constructQuery` | TraversalSpecification or ProjectionPipelineStep → string | SPARQL CONSTRUCT query (required for TransformPortal and PortalTemplate; forbidden on IconPortal and SealedPortal by SHACL shape) |
| `cga:isTraversable` | TraversalSpecification → boolean | A value other than the `xsd:boolean` `true` (`true` or `"1"^^xsd:boolean`) in a declaring graph blocks the portal or template; no value leaves it open. `add_portal`, `add_portal_template`, and `bulk_load` refuse a value that is not an `xsd:boolean` (0.9.0) |
| `cga:memberOf` | Holon → Holon | Holarchy containment |
| `cga:offersTemplate` | Holon → PortalTemplate | The holon offers the template; `add_portal_template` writes it to the registry, and `remove_holon` removes each template IRI the registry records the holon as offering (0.9.0). `cga:OffersTemplateShape` reports a value that is not an IRI typed `cga:PortalTemplate` as a Violation. |
| `cga:servesCapability` | TraversalSpecification → Capability | A capability whose input the portal or template carries; `find_path`, `find_portals_from`, and `find_portal_templates` filter on it (0.9.0). The portal filters read the triple only from a graph that also states the portal's `cga:sourceHolon` and `cga:targetHolon`. `find_portal_templates` reads it only from a graph that also types the template `cga:PortalTemplate` and states its `cga:sourceHolon`. `add_portal` and `add_portal_template` refuse a literal or blank-node value, from `capabilities` or `extra_ttl`, with `ValueError`. `cga:ServesCapabilityShape` checks a registry written by other means when a caller validates it against `cga-shapes.ttl`. |

### Derivation (distinguished in 0.3.2)

| Property | Domain → Range | Description |
|----------|---------------|-------------|
| `cga:derivedFrom` | Holon → Holon | Persistent structural dependency |
| `prov:wasDerivedFrom` | Entity → Entity | Event-level derivation via PROV-O |

These are distinct concepts; both coexist. See `cga.ttl` § 5 for the
full skos:definition.

### Graph-level metadata (0.3.3)

| Property | Domain → Range | Description |
|----------|---------------|-------------|
| `cga:tripleCount` | LayerGraph → integer | Triple count at last modification |
| `cga:lastModified` | LayerGraph → dateTime | UTC timestamp of most recent write |
| `cga:refreshedAt` | (any) → dateTime | Last metadata refresh timestamp |
| `cga:inGraph` | ClassInstanceCount → LayerGraph | Graph this inventory record covers |
| `cga:class` | ClassInstanceCount → Class | rdf:type being counted |
| `cga:count` | ClassInstanceCount → integer | Number of instances |
| `cga:holonLastModified` | Holon → dateTime | Rolled-up max of layer lastModified |

### Graph typing (0.3.4)

| Property | Domain → Range | Description |
|----------|---------------|-------------|
| `cga:graphRole` | HolonicGraph → LayerRole | Role a graph plays; may be multi-valued |

### Projection pipelines (0.3.5)

| Property | Domain → Range | Description |
|----------|---------------|-------------|
| `cga:hasPipeline` | Holon → ProjectionPipelineSpec | Holon declares pipeline availability |
| `cga:hasStep` | ProjectionPipelineSpec → rdf:List | Ordered list of steps |
| `cga:stepName` | ProjectionPipelineStep → string | Human-readable label |
| `cga:transformName` | ProjectionPipelineStep → string | Entry-point-registered transform name |

### Projection-run provenance (0.3.5)

These attach to `prov:Activity` records produced by `run_projection()`.

| Property | Description |
|----------|-------------|
| `cga:transformVersion` | "pkg==version" for each transform used |
| `cga:runHost` | Hostname where the run executed |
| `cga:runPlatform` | OS + architecture string |
| `cga:runPythonVersion` | Python interpreter version |
| `cga:runHolonicVersion` | holonic library version |

## Namespace

```turtle
@prefix cga: <urn:holonic:ontology:> .
```

## Other namespaces used

```turtle
@prefix prov:    <http://www.w3.org/ns/prov#> .
@prefix sh:      <http://www.w3.org/ns/shacl#> .
@prefix owl:     <http://www.w3.org/2002/07/owl#> .
@prefix rdfs:    <http://www.w3.org/2000/01/rdf-schema#> .
@prefix dcterms: <http://purl.org/dc/terms/> .
@prefix schema:  <https://schema.org/> .
@prefix skos:    <http://www.w3.org/2004/02/skos/core#> .
```
