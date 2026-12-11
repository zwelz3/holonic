# Migration Guide

One place to find every breaking or deprecated change the library
introduces. Sections are newest-first.

---

## 0.8.x → 0.9.0

### A portal's statements are read only from the graphs that declare it (#83, #107, #108)

holonic now reads a portal's or template's types, `cga:sourceHolon`,
`cga:targetHolon`, `cga:sourceLayer`, `cga:constructQuery`, `rdfs:label`,
`cga:servesCapability`, and `cga:isTraversable` only from the graphs that
declare it (R4.8, D-0.9.0-17). Those graphs are the registry and each graph
the registry binds with `cga:hasBoundary` to an owner of the portal or
template. The owners of a template are the holons the registry states offer
it with `cga:offersTemplate`. The owners of a portal, and of a template no
holon offers, are the source holons the registry states; when the registry
states none, they are the holons whose bound boundary names them as its
source. A graph the registry binds as a holon's
interior, projection, or context declares nothing, and neither does another
holon's boundary or a graph the registry binds to no holon. 0.8.x read these
statements from every graph.

The following data reads differently:

- A statement about a portal or template in a graph that does not declare it
  is no longer read. Such a statement could widen a portal's scope with
  `cga:sourceLayer cga:DatasetRole`, redirect it with a second
  `cga:sourceHolon`, replace its query, seal it with `a cga:SealedPortal`,
  or declare a portal of its own. 0.8.x did not read `cga:isTraversable`,
  `cga:servesCapability`, or `rdfs:subClassOf` axioms for portals at all;
  0.9.0 reads the first two from the declaring graphs only, and the axioms
  as the bullet on `rdfs:subClassOf` below states. This includes statements added by hand to
  the boundary graph `add_portal` or `add_portal_template` wrote, when no
  layer writer or `register_layer` has bound that graph to the owner.
  A traversal can still write such a statement into a declaring graph, or
  make a graph a holon's boundary, because the layer bindings that select a
  traversal's target interior and a holon's boundaries are read from every
  graph (#116, #121). CHANGELOG.md lists these paths under Known issues.
- A statement in the registry or in an owner's bound boundary is read as
  before. The declaring graphs are read together: a sealed type or a
  `cga:isTraversable` value other than `true` in any of them blocks the
  portal.
- Traversal raises `ValueError` and runs nothing when the declaring graphs
  state more than one `cga:sourceHolon`, more than one IRI value of
  `cga:sourceLayer`, or, in two of them, different sets of
  `cga:constructQuery` values. In 0.8.x, store order chose the source holon,
  the source layer, and the query.
- 0.9.0 reads an `rdfs:subClassOf` axiom toward a portal class, which
  0.8.x did not, only from the registry and from
  `urn:holonic:ontology:cga`. A downstream class whose axiom is in another
  graph stays an ordinary portal class, as in 0.8.x, so a portal typed with
  a subclass of `cga:SealedPortal` declared there is traversed. An axiom passed in
  `extra_ttl` to `add_portal` is written to the registry and is still read.
- `update_portal` in 0.6.0 to 0.8.x deleted the old query, label, or type from
  every graph. It wrote a new query or label to the registry only. It wrote a
  new type to the registry only in 0.6.0, and from 0.7.0 also to one other
  graph that states the portal's `cga:sourceHolon`. The registry is a
  declaring graph, so these values are read: a portal that `update_portal`
  sealed stays sealed, and an updated query runs. `update_portal` now writes
  to the registry and to every graph that states the portal's source and
  target, other than interiors, projections, and contexts.
- When `remove_holon` or `remove_layer` deletes the layer graph that declared
  a portal, the registry mirror is now kept only when a graph that is not
  deleted, not the registry, and not an interior, projection, or context
  still states the declaration (R9.20, R9.45). In 0.8.x, deleting a layer
  graph removed no mirror; `remove_holon` removed only the portals that
  named the removed holon as source or target.

The statements that `add_portal`, `add_portal_template`, and `update_portal`
write read as before. The three queries below find the data that
reads differently. Each names the default registry graph,
`urn:holarchy:registry`; replace that IRI where the store uses another.

This query lists each statement about a portal or template that no graph
declaring it states:

```sparql
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?specification ?graph ?property ?value
WHERE {
    VALUES ?property {
        rdf:type cga:sourceHolon cga:targetHolon cga:sourceLayer cga:constructQuery
        rdfs:label cga:servesCapability cga:isTraversable
    }
    GRAPH ?graph { ?specification ?property ?value }
    FILTER EXISTS { GRAPH ?anywhere { ?specification cga:sourceHolon ?anySource } }
    MINUS {
        { BIND(<urn:holarchy:registry> AS ?declaring) }
        UNION
        {
            { GRAPH <urn:holarchy:registry> { ?owner cga:offersTemplate ?specification } }
            UNION
            {
                { GRAPH <urn:holarchy:registry> { ?specification cga:sourceHolon ?owner } }
                UNION
                {
                    GRAPH <urn:holarchy:registry> { ?owner cga:hasBoundary ?ownBoundary }
                    GRAPH ?ownBoundary { ?specification cga:sourceHolon ?owner }
                    FILTER NOT EXISTS {
                        GRAPH <urn:holarchy:registry> { ?layerHolon ?layerRole ?ownBoundary }
                        FILTER(?layerRole IN (cga:hasInterior, cga:hasProjection, cga:hasContext))
                    }
                    FILTER NOT EXISTS { GRAPH <urn:holarchy:registry> { ?specification cga:sourceHolon ?registeredSource } }
                }
                FILTER NOT EXISTS { GRAPH <urn:holarchy:registry> { ?offering cga:offersTemplate ?specification } }
            }
            GRAPH <urn:holarchy:registry> { ?owner cga:hasBoundary ?declaring }
            FILTER NOT EXISTS {
                GRAPH <urn:holarchy:registry> { ?dataHolon ?dataRole ?declaring }
                FILTER(?dataRole IN (cga:hasInterior, cga:hasProjection, cga:hasContext))
            }
        }
        GRAPH ?declaring { ?specification ?property ?value }
    }
}
ORDER BY ?specification ?graph ?property
```

For each row, copy the statement into the registry or into the owner's
boundary if it should hold, and delete it otherwise. A portal that only a
non-declaring graph states is no longer a portal; declare it with
`add_portal` if it should be one.

This query lists each portal or template whose declaring graphs state more
than one source holon or IRI source layer, or different CONSTRUCT queries, so
that traversal raises `ValueError`:

```sparql
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?specification ?property
WHERE {
    VALUES ?property { cga:sourceHolon cga:sourceLayer cga:constructQuery }
    {
        SELECT ?specification ?declaring
        WHERE {
            GRAPH ?anywhere { ?specification cga:sourceHolon ?anySource }
            { BIND(<urn:holarchy:registry> AS ?declaring) }
            UNION
            {
                { GRAPH <urn:holarchy:registry> { ?owner cga:offersTemplate ?specification } }
                UNION
                {
                    { GRAPH <urn:holarchy:registry> { ?specification cga:sourceHolon ?owner } }
                    UNION
                    {
                        GRAPH <urn:holarchy:registry> { ?owner cga:hasBoundary ?ownBoundary }
                        GRAPH ?ownBoundary { ?specification cga:sourceHolon ?owner }
                        FILTER NOT EXISTS {
                            GRAPH <urn:holarchy:registry> { ?layerHolon ?layerRole ?ownBoundary }
                            FILTER(?layerRole IN (cga:hasInterior, cga:hasProjection, cga:hasContext))
                        }
                        FILTER NOT EXISTS { GRAPH <urn:holarchy:registry> { ?specification cga:sourceHolon ?registeredSource } }
                    }
                    FILTER NOT EXISTS { GRAPH <urn:holarchy:registry> { ?offering cga:offersTemplate ?specification } }
                }
                GRAPH <urn:holarchy:registry> { ?owner cga:hasBoundary ?declaring }
                FILTER NOT EXISTS {
                    GRAPH <urn:holarchy:registry> { ?dataHolon ?dataRole ?declaring }
                    FILTER(?dataRole IN (cga:hasInterior, cga:hasProjection, cga:hasContext))
                }
            }
        }
    }
    {
        SELECT ?specification (?declaring AS ?other)
        WHERE {
            GRAPH ?anywhere { ?specification cga:sourceHolon ?anySource }
            { BIND(<urn:holarchy:registry> AS ?declaring) }
            UNION
            {
                { GRAPH <urn:holarchy:registry> { ?owner cga:offersTemplate ?specification } }
                UNION
                {
                    { GRAPH <urn:holarchy:registry> { ?specification cga:sourceHolon ?owner } }
                    UNION
                    {
                        GRAPH <urn:holarchy:registry> { ?owner cga:hasBoundary ?ownBoundary }
                        GRAPH ?ownBoundary { ?specification cga:sourceHolon ?owner }
                        FILTER NOT EXISTS {
                            GRAPH <urn:holarchy:registry> { ?layerHolon ?layerRole ?ownBoundary }
                            FILTER(?layerRole IN (cga:hasInterior, cga:hasProjection, cga:hasContext))
                        }
                        FILTER NOT EXISTS { GRAPH <urn:holarchy:registry> { ?specification cga:sourceHolon ?registeredSource } }
                    }
                    FILTER NOT EXISTS { GRAPH <urn:holarchy:registry> { ?offering cga:offersTemplate ?specification } }
                }
                GRAPH <urn:holarchy:registry> { ?owner cga:hasBoundary ?declaring }
                FILTER NOT EXISTS {
                    GRAPH <urn:holarchy:registry> { ?dataHolon ?dataRole ?declaring }
                    FILTER(?dataRole IN (cga:hasInterior, cga:hasProjection, cga:hasContext))
                }
            }
        }
    }
    GRAPH ?declaring { ?specification ?property ?value }
    GRAPH ?other { ?specification ?property ?otherValue }
    FILTER(?value != ?otherValue)
    FILTER(?property != cga:sourceLayer || (isIRI(?value) && isIRI(?otherValue)))
    FILTER(?property != cga:constructQuery
        || NOT EXISTS { GRAPH ?other { ?specification cga:constructQuery ?value } })
}
ORDER BY ?specification ?property
```

For each row, delete the values that should not hold from the registry or
the boundary, or set the query with `update_portal`.

This query lists the `rdfs:subClassOf` axioms toward a portal class that are
stated outside the registry and the ontology graph:

```sparql
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?graph ?class ?superclass
WHERE {
    VALUES ?top { cga:Portal cga:SealedPortal cga:IconPortal }
    GRAPH ?graph { ?class rdfs:subClassOf ?superclass . ?superclass rdfs:subClassOf* ?top }
    FILTER(?graph NOT IN (<urn:holarchy:registry>, <urn:holonic:ontology:cga>))
}
ORDER BY ?graph ?class
```

Copy the axioms that should hold into the registry, with
`ds.backend.parse_into(ds.registry_iri, ttl)`.

### `update_portal` removes a stored type that is a blank node or a literal

`update_portal(portal_iri, portal_type=...)` removes every `rdf:type` value of
the portal other than `cga:Portal`, in every graph that states one, before it
writes the new type. In 0.8.x it removed only the IRI values, so a blank node
or a literal stated as the portal's type stayed after the call. A literal
that holds a space made the call raise `ParseException` after it had removed
the IRI types it reached before that literal. Which types those were depends on
the order of the query's rows, and can be none.

Code that states a type of this kind on a portal and expects it to survive a
type change states it again after `update_portal` returns. This query lists
the portals that state such a type, and the graphs that state it:

```sparql
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?graph ?portal ?type
WHERE {
    GRAPH ?declaring { ?portal cga:sourceHolon ?source ; cga:targetHolon ?target }
    GRAPH ?graph { ?portal a ?type FILTER(!isIRI(?type)) }
}
ORDER BY ?graph ?portal
```

### Shapes with SPARQL-based targets apply, and SHACL rules do not run

Membrane validation now runs pyshacl with SHACL Advanced Features. A boundary
shape that selects its focus nodes with `sh:target [ a sh:SPARQLTarget ]`, or
with an instance of an `sh:SPARQLTargetType`, was skipped before, so the
membrane reported `Intact` whatever the interior held. It is now applied:

- a holon whose interior violates such a shape is reported `Weakened` or
  `Compromised` by `validate_membrane()`, `validate_all()`, and `dry_run()`;
- `traverse(..., fail_on_breach=True)` raises `MembraneBreachError` and
  writes nothing to the target interior where it used to inject;
- `MembraneResult.untargeted` no longer comes back empty for such a boundary,
  and lists the typed nodes no target selects, at Info unless the holon
  declares `cga:untargetedTypeSeverity`;
- a node that only a shape with `sh:deactivated true` targets is listed in
  `MembraneResult.untargeted`, because validation checks it against no shape.

`sh:expression` constraints apply as well.

Deactivating a shape with `sh:deactivated true` does not leave the nodes it
would select unchecked. The untargeted check covers every typed node that no
active shape targets: a node only a deactivated shape would select, and a
node of a type no shape selects. Such nodes are listed in
`MembraneResult.untargeted` at the holon's `cga:untargetedTypeSeverity` when
its boundary declares one. Otherwise they are listed at Info by
`validate_membrane()` and `dry_run()`, and the nodes
`traverse(..., fail_on_breach=True)` injects count at Violation and raise
`MembraneBreachError`. To validate a boundary as 0.8.x did while its shapes
are fixed, deactivate those shapes and name with `cga:permitsType` in the
holon's boundary a type of every node that `MembraneResult.untargeted` lists; a node with a named type, or
with a subclass of one, is exempt from the check.

The targets of a shape that cannot be evaluated now raise
`holonic.ShapeTargetError` naming the shape, where they used to be ignored.
The causes are:

- an `sh:target` value with no type, or with no type that names a SPARQL
  target type, which includes an instance of an `sh:JSTargetType`;
- an `sh:JSTarget`, because holonic does not enable SHACL-JS;
- an `sh:select` that does not parse or fails to evaluate;
- an `sh:select` that does not project `?this`, whether or not it returns a
  row;
- an `sh:select` that calls a SHACL function the boundary declares, which
  pyshacl's own validation would apply: inline the function's query into the
  target to validate such a boundary.

The boundary's `sh:rule` triples are ignored, and each validation logs a
warning that gives their number and names the shapes that declare them. A
boundary that relied on rule inference to supply values its shapes require
must materialize them into the interior, for example with a projection
pipeline, before validation.

### `add_portal` refuses the registry graph, and a sealed template subclass is reported

`add_portal(..., graph_iri=...)` raises `ValueError` and writes nothing when
`graph_iri`, or `<source_iri>/boundary` when `graph_iri` is omitted, is the
registry graph's IRI. The registry holds the mirror of every
portal, so a declaration written there could not be told apart from a mirror,
and removing a layer graph that held a copy of it deleted it. Declare the
portal in another graph; `add_portal` still mirrors it into the registry.

A registry validated against `cga-shapes.ttl` reports a portal template typed
with a subclass of `cga:SealedPortal` as a Violation of
`cga:PortalTemplateShape` when the validated graph states the
`rdfs:subClassOf` chain. `traverse_template()` already refused such a template.
Remove the type to make the template traversable.

### `add_portal_template` refuses the registry graph, and `cga:isTraversable` must be a boolean

`add_portal_template(..., graph_iri=...)` raises `ValueError` and writes
nothing when `graph_iri`, or `<holon_iri>/boundary` when `graph_iri` is
omitted, is the registry graph's IRI, as `add_portal()` does. Declare the
template in another graph; `add_portal_template()` still mirrors it into the
registry.

`add_portal()` and `add_portal_template()` raise `ValueError` and write
nothing when `extra_ttl` states `cga:isTraversable` with a value that is not
an `xsd:boolean` with a valid lexical form. `bulk_load()` raises
`ValueError` at the portal whose `extra_ttl` states such a value and does
not write it or the items after it; the holons and the earlier portals of
the call stay written ([#98](https://github.com/zwelz3/holonic/issues/98)
tracks making `bulk_load()` all or nothing). In
0.8.x a value of another datatype, such as `"false"`, `"0"`, `0`, or
`"false"^^xsd:string`, was written. An ill-typed `xsd:boolean`, such as
`"no"^^xsd:boolean`, `"FALSE"^^xsd:boolean`, or `" false "^^xsd:boolean`,
was written as `false`: rdflib rewrites its lexical form when it parses
`extra_ttl`, on the rdflib and the Fuseki backend alike. 0.8.x did not read
`cga:isTraversable`, so neither value had an effect. Each such call now
raises `ValueError`. Write `false` or
`true`:

```python
ds.add_portal_template(
    "urn:template:t",
    "urn:holon:service",
    "urn:holon:records",
    query,
    extra_ttl="<urn:template:t> cga:isTraversable false .",
)
```

A value already in the store, or written with `parse_into()`, a layer
writer such as `add_boundary()`, `update()`, or another writer that
D-0.9.0-13 lists, is not checked on write. Traversal blocks the portal or
template it marks, as the next section describes, and registry validation
reports a value of another datatype.

A registry validated against `cga-shapes.ttl` reports a portal template typed
with a subclass of `cga:IconPortal` as a Violation of
`cga:PortalTemplateShape` when the validated graph states the
`rdfs:subClassOf` chain. `traverse_template()` already refused such a template
with `ValueError`.

### Traversal blocks a portal or template marked with a value other than `true`

Traversal treats a portal or template as open with respect to
`cga:isTraversable` only when no declaring graph states a value of it, or
every value is the `xsd:boolean` `true`, written `true` or `"1"^^xsd:boolean`. Any other
value blocks it: a plain literal such as `"false"` or `"true"`, a number
such as `0` or `1`, a language-tagged literal, an ill-typed `xsd:boolean`
such as `"TRUE"^^xsd:boolean` written with `update()`, an IRI, or a blank
node. 0.8.x did not read `cga:isTraversable`, so every value, `false`
included, left the portal open; the section "`find_path` and `traverse`
honor sealed, closed, and icon portals" covers `false`. `find_path()`
no longer crosses such a portal, its `PortalInfo.is_traversable` is
`False`, and `traverse_portal()`, `traverse()`, `traverse_path()`,
`dry_run()`, and `traverse_template()` raise `SealedPortalError` with
`declared_not_traversable` set to `True`. The error's message now says that
the portal declares a `cga:isTraversable` value other than `true`.

This query lists the values that block in 0.9.0 other than `false`. It
also lists values in graphs that do not declare the portal, which 0.9.0 does
not read; the first query under "A portal's statements are read only from
the graphs that declare it" lists those:

```sparql
PREFIX cga: <urn:holonic:ontology:>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT ?specification ?value ?graph
WHERE {
    GRAPH ?graph { ?specification cga:isTraversable ?value }
    FILTER(!(isLiteral(?value) && datatype(?value) = xsd:boolean
             && STR(?value) IN ("true", "1", "false", "0")))
}
```

Delete each value, or replace it with `true` or `false`. rdflib rewrites an
ill-typed `xsd:boolean` it parses from Turtle before the store receives it:
a case variant of `true`, such as `"TRUE"`, becomes `true`, and every other
invalid form becomes `false`. A value written with `parse_into()` or a
layer writer is read as rewritten.

### Portal discovery orders by IRI, and a portal IRI names one pair (#72)

`find_portals_from()`, `iter_portals_from()`, `find_portals_to()`, and
`iter_portals_to()` return portals ordered by portal IRI, then by the other
endpoint's IRI, with every blank-node portal after every IRI portal, where
they returned store order. They return a portal once
per endpoint: a portal with two types or two labels was returned once per
combination and took that many places in a page. `limit` and `offset` now
count portals. A caller that paged with offsets computed against the
duplicated rows reads different pages.

`find_portal()` returns the portal with the smallest IRI between the pair,
and a blank-node portal only when no IRI portal joins the pair, where it
returned the first the store gave. `traverse()` and `dry_run()` take
the open portal with the smallest IRI. Each `PortalInfo` reports one type,
label, and query: the type whose whole `rdfs:subClassOf` chain to
`cga:Portal` the registry or `urn:holonic:ontology:cga` states within that
one graph (the smallest, if several), else the smallest type other than
`cga:Portal`, and `None` for a portal typed only `cga:Portal`. The traversal
methods run the smallest CONSTRUCT query a portal or template states.

`add_portal()` raises `ValueError` and writes nothing when a graph already
declares the portal IRI, or the call's `extra_ttl` states it, with another
`cga:sourceHolon` or `cga:targetHolon`. `add_portal()` and
`add_portal_template()` also refuse `extra_ttl` that states a second pair,
or an endpoint that is not an IRI, for another portal IRI.
Calling it again with the same source and target still adds the new
declaration's triples to the existing ones. To move a portal, call
`remove_portal()` first, or mint a new IRI for the second pair:

```python
ds.remove_portal("urn:portal:p")
ds.add_portal("urn:portal:p", "urn:holon:src", "urn:holon:b", query)
```

A store filled by other writers can still declare one portal IRI between
several pairs. Capability filters then match each declaration on its own
pair.

### Subclasses of sealed and icon portals are honored (#71)

A portal typed with a subclass of `cga:SealedPortal` is now blocked as a
`cga:SealedPortal` is. `find_path()` skips it unless called with
`include_blocked=True`, and `traverse()` and `traverse_portal()` raise
`SealedPortalError` where they injected through it. A portal typed with a
subclass of `cga:IconPortal` returns an empty graph from `traverse()` where
it raised `ValueError`. To traverse such a portal again, retype it or remove
the `rdfs:subClassOf` declaration.

A subclass is recognized when the registry graph or the ontology graph
`urn:holonic:ontology:cga` states its `rdfs:subClassOf` chain to
`cga:SealedPortal` or `cga:IconPortal`, and the whole chain must be stated in
that one graph (R4.5, D-0.9.0-17). An axiom in any other graph, such as a
holon's interior or boundary, is not read, and a type whose chain neither
graph states is treated as an ordinary portal type. `add_portal()` writes its
`extra_ttl` to the boundary graph and the registry, so an axiom passed there
is read by traversal and by registry validation alike:

```python
ds.add_portal(
    "urn:portal:maintenance",
    "urn:holon:a",
    "urn:holon:b",
    portal_type="ext:MaintenancePortal",
    extra_ttl='''
        @prefix ext: <urn:ext:> .
        ext:MaintenancePortal rdfs:subClassOf cga:SealedPortal .
    ''',
)
```

Registry validation against `cga-shapes.ttl` now reports a
`cga:isTraversable` value that is not an `xsd:boolean`, such as `"false"` or
`0`, as a Violation, and traversal blocks a portal or template marked with
such a value, as "Traversal blocks a portal or template marked with a value
other than `true`" describes. Write `false` or `true` as an `xsd:boolean`.

`HolonicDataset` loads `cga.ttl` into the graph `urn:holonic:ontology:cga`
and `cga-shapes.ttl` into `urn:holonic:ontology:cga-shapes`, each only when
the store does not already hold that graph. A persistent store loaded by an
earlier version therefore keeps the earlier ontology and shapes: the 0.8.x
domains, none of the terms 0.9.0 adds, and the 0.8.x shapes. Deleting only
the shapes graph leaves the ontology graph stale. To load both, delete both
graphs and construct the `HolonicDataset` again:

```python
backend.delete_graph("urn:holonic:ontology:cga")
backend.delete_graph("urn:holonic:ontology:cga-shapes")
ds = HolonicDataset(backend)
```

Deleting `urn:holonic:ontology:cga` also deletes every statement added to
that graph after holonic loaded it. Such a statement can be an
`rdfs:subClassOf` axiom that seals or empties every portal of a class, which
0.9.0 reads from that graph (R4.5), and a portal of that class reads as
open once the axiom is gone. A store that 0.8.x loaded holds no axiom that
holonic honored, because 0.8.x did not honor subclasses, but it can hold
other statements a caller added. Export the statements that the stored
graph holds and the earlier version's `cga.ttl` does not, delete the
graphs, and add those statements back after the reload.

### Traversal activities use their portal or template (#60)

A traversal activity recorded by `traverse()`, `traverse_template()`, or
`record_traversal()` now carries two `prov:used` values, the source holon and
the portal or template, and a qualified association:

```turtle
<urn:prov:traversal:abc> prov:used <urn:holon:source> , <urn:portal:p> ;
    prov:qualifiedAssociation <urn:prov:association:abc> .
<urn:prov:association:abc> a prov:Association ;
    prov:agent <urn:agent:a> ;
    prov:hadPlan <urn:portal:p> .
```

A SPARQL query of your own that reads `?activity prov:used ?source` for a
traversal now matches the portal too. Select the source holon by the
derivation the activity records in the same graph:

```sparql
GRAPH ?g {
    ?activity prov:used ?source ; prov:generated ?target .
    ?target prov:wasDerivedFrom ?source .
}
```

`collect_audit_trail()`, `get_activity()`, and `last_traversal()` already
select the source this way. Select the portal or template as the plan of the
activity's qualified association:

```sparql
GRAPH ?g {
    ?activity prov:used ?plan ;
        prov:qualifiedAssociation/prov:hadPlan ?plan .
}
```

An activity recorded before 0.9.0 has no association, so this pattern matches
nothing for it. `docs/source/api.md` gives one query that reads both values
(#75).

`rollback_traversal()` reads the portal from the activity, so where two
portals join the same pair of holons it re-runs the one the activity used
rather than whichever `find_portal()` returned. Activities
recorded before 0.9.0 roll back as before. An activity recorded from 0.9.0
whose portal or template has since been removed raises `ValueError` and
removes nothing. Roll back before removing the portal or template.

`cga:sourceHolon` now has the domain `cga:TraversalSpecification`, a
superclass of `cga:Portal` and a subclass of `prov:Plan`, as does the new
`cga:servesCapability`, and
`cga:constructQuery` has the domain `cga:TraversalSpecification` or
`cga:ProjectionPipelineStep`. Under RDFS inference a portal keeps every class
it had and also has the classes `cga:TraversalSpecification` and `prov:Plan`, since `cga:targetHolon` still has the domain `cga:Portal`, except that
carrying `cga:constructQuery` no longer implies `cga:TransformPortal`.
`cga:isTraversable` now has the domain `cga:TraversalSpecification`, so
carrying it no longer implies `cga:Portal` either. The domain of
`cga:constructQuery` is Provisional: the maintainer has not confirmed it, and
it is to be confirmed in 0.10.0 (CHANGELOG, Known issues).

`add_portal_template()` records `<holon> cga:offersTemplate <template>` in the
registry, a triple no earlier release emitted, and `remove_holon()` removes
each template IRI the registry records the removed holon as offering. A registry validated against
`cga-shapes.ttl` reports a `cga:offersTemplate` value that is not an IRI typed
`cga:PortalTemplate` as a Violation.

Per-run portals can be replaced by portal templates: declare the template once
with `add_portal_template()` and call `traverse_template(template, target)` in
each run instead of `add_portal()`, `traverse()`, and `remove_portal()`.

### The ontology's version and annotations change

`cga.ttl` states `owl:versionInfo "0.9.0"`, where 0.8.x stated `"0.4.3"`,
and a changed `dcterms:modified`. From 0.9.0 the ontology's `owl:versionInfo`
is the package version (D-0.9.0-22). The `skos:definition` of
`cga:BoundaryRole`, `cga:constructQuery`, and `cga:isTraversable` is
reworded, and `cga:MembraneHealth`, `cga:interiorTripleCount`,
`cga:lastIngestion`, `cga:mergeRationale`, `cga:splitRationale`, and
`cga:splitTarget` gain a definition, and `cga:MembraneHealth` gains a
label. A query that selects on
`owl:versionInfo` or on definition text returns different rows.

A persistent store keeps the `cga.ttl` an earlier version loaded until the
graph `urn:holonic:ontology:cga` is deleted, and the next `HolonicDataset`
constructed on the store loads the 0.9.0 ontology. Deleting the graph also
deletes any statement added to it, such as a sealing `rdfs:subClassOf`
axiom, so export those statements first.

### rdflib 7.4 is the lowest supported version

0.9.0 requires `rdflib>=7.4,<8`, where 0.8.x accepted `rdflib>=7,<8`. On
rdflib 7.0, holonic 0.9.0 reads a portal closed by `cga:isTraversable false`
as open (holonic#128). An environment pinned to rdflib 7.0 to 7.3 raises the pin to
7.4 or later before it installs holonic 0.9.0.

### `cga:Portal` is disjoint with `cga:PortalTemplate` (#69)

`cga.ttl` now states `cga:Portal owl:disjointWith cga:PortalTemplate`. An
OWL reasoner reports a graph inconsistent when it infers that one resource is
both a `cga:PortalTemplate` and a `cga:Portal`. `add_portal()` and
`add_portal_template()` refuse an IRI that a graph declares as the other
kind, so the library's writers do not produce such a resource. Data written
by other means can.

The following query returns each resource that a graph types
`cga:PortalTemplate` and for which one of these is stated:

- A graph types it `cga:Portal`, or a class that the ontology graph
  `urn:holonic:ontology:cga` states, through `rdfs:subClassOf` statements, is
  a subclass of `cga:Portal`.
- A graph types it with a class whose `rdfs:subClassOf` chain the registry
  states to `cga:Portal` or to a class of the previous item.
- A graph states for it `cga:targetHolon`, `cga:portalType`,
  `cga:usesAlignment`, `cga:sourceRealizes`, `cga:targetRealizes`, or
  `cga:activationEvent`, the six properties whose domain `cga.ttl` states is
  `cga:Portal`.

The query reads the registry at `urn:holarchy:registry`; replace that IRI
where the dataset uses another `registry_iri`. The query is not a complete
check. A reasoner infers that a resource is a portal from other statements as
well, for example the range of `cga:exposesPortal`, a subproperty of one of
the six properties, a subclass chain split between the ontology graph and the
registry, or a subclass axiom stated in any other graph.

```sparql
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT DISTINCT ?resource WHERE {
    GRAPH ?templateGraph { ?resource a cga:PortalTemplate }
    {
        GRAPH ?typeGraph { ?resource a ?class }
        {
            GRAPH <urn:holonic:ontology:cga> { ?class rdfs:subClassOf* cga:Portal }
        } UNION {
            GRAPH <urn:holarchy:registry> { ?class rdfs:subClassOf+ ?portalClass }
            GRAPH <urn:holonic:ontology:cga> { ?portalClass rdfs:subClassOf* cga:Portal }
        }
    } UNION {
        VALUES ?property {
            cga:targetHolon cga:portalType cga:usesAlignment
            cga:sourceRealizes cga:targetRealizes cga:activationEvent
        }
        GRAPH ?propertyGraph { ?resource ?property ?value }
    }
}
```

The following check computes the RDFS closure of the union of the store's
graphs and returns each resource that the closure types both `cga:Portal` and
`cga:PortalTemplate`. It also returns the cases named above as missed by
the query. It computes RDFS entailment only, so it does not follow OWL
axioms such as `owl:equivalentClass` or `owl:sameAs`: a template typed with
a class that a graph states equivalent to `cga:Portal`, or a template stated
`owl:sameAs` a portal, is not returned. Those cases need an OWL reasoner, as
named at the start of this section. The check needs owlrl, which the
`entailment` extra installs, and it holds a copy of every graph in memory.
For a `HolonicDataset` `ds`:

```python
import owlrl
from rdflib import RDF, Graph, Namespace

CGA = Namespace("urn:holonic:ontology:")
union = Graph()
for graph_iri in ds.backend.list_named_graphs():
    union += ds.backend.get_graph(graph_iri)
owlrl.DeductiveClosure(owlrl.RDFS_Semantics).expand(union)
both = set(union.subjects(RDF.type, CGA.Portal)) & set(
    union.subjects(RDF.type, CGA.PortalTemplate)
)
```

Remove such a resource and declare it again with `add_portal()` or
`add_portal_template()`.

Registry validation against `cga-shapes.ttl` applies
`cga:PortalSourceExistsShape` to templates as well as portals, so it reports
a template whose `cga:sourceHolon` the validated graph does not type
`cga:Holon` as a Violation. The shape's message changed from "Portal source
holon does not exist in the holarchy." to "Portal or template source holon
does not exist in the holarchy.", so code that matches the message text
needs the new text. A persistent store keeps the shapes an earlier version
loaded until it reloads them, as "Subclasses of sealed and icon portals are
honored" describes.

### Removing a layer graph removes the registry mirror of its portals (#74)

`remove_holon()` and the new `remove_layer()` remove the registry mirror of a
portal or portal template that states its `cga:sourceHolon` in a deleted layer
graph, unless one remaining graph other than the registry, an interior, a
projection, or a context states what discovery reads for the mirror's kind. A remaining graph is one the call does not delete:
`remove_holon()` applies the rule once to all the layer graphs it deletes, so
the order in which the holon bound them does not change the outcome. A
template's mirror, which the registry types `cga:PortalTemplate`, is kept by the
type `cga:PortalTemplate` with its `cga:sourceHolon`. A portal's mirror is kept
by its `cga:sourceHolon` with its `cga:targetHolon`, while no remaining graph
types it `cga:PortalTemplate`. A portal between two other holons written with
`graph_iri` into the removed holon's boundary was found by `find_portals_from()`
and `find_path()` after the boundary was deleted, through the mirror
`add_portal()` writes into the registry; it is no longer found. To keep such a
portal, declare it in a graph that stays, for example the boundary of its source
holon. A portal also declared in another graph keeps its declarations there and
its mirror, and triples about a portal in any other graph are not deleted.

### Removing a layer graph keeps other registry triples about it (#128)

When `remove_holon()` or `remove_layer()` deletes a layer graph, 0.9.0 deletes
the graph's typing (`rdf:type cga:HolonicGraph`, `cga:graphRole`), its metadata
(`cga:tripleCount`, `cga:lastModified`, `cga:refreshedAt`), and its
`cga:ClassInstanceCount` records from the registry. Any other registry triple
whose subject is the graph's IRI stays, such as an `rdfs:label`, a
`cga:layerRole`, or `rdf:type cga:LayerGraph` that a caller wrote. In 0.8.x,
`remove_holon()` deleted every registry triple whose subject is the graph's
IRI, which also unregistered a holon or portal named by the same IRI
(D-0.9.0-19); `remove_layer()` is new in 0.9.0.

A caller that relied on the earlier cleanup deletes its own triples about the
graph after the call, when the registry describes nothing the caller keeps
under the same IRI, such as a holon, a portal, a portal template, or a
projection pipeline. The update deletes every registry triple whose subject is
the IRI:

```sparql
DELETE WHERE { GRAPH <urn:holarchy:registry> { <graph> ?p ?o } }
```

Replace `<urn:holarchy:registry>` with the dataset's `registry_iri` when it
differs, and `<graph>` with the deleted graph's IRI.

### Writers check the graph and agent IRIs they write before writing (#128)

`project_holon()`, `apply_pipeline()`, and `run_projection()` raise
`ValueError` for a `store_as` that `validate_iri()` rejects, `run_projection()`
for such an `agent_iri`, and `traverse_portal()` for such an `inject_into`.
Each raises before it writes anything. Two kinds of call that returned in
0.8.x now raise:

- `project_holon()`, `apply_pipeline()`, and `run_projection()` with an unsafe
  `store_as`, and `traverse_portal()` with an unsafe `inject_into`, when
  `metadata_updates="off"`. Each wrote the graph unchecked. Under the default
  eager metadata each wrote the graph and then raised from the metadata
  refresh, so the graph stayed although the call failed.
- `run_projection()` with an unsafe `agent_iri`. It recorded a relative value
  such as `agent with space` as a `file://` IRI resolved against the working
  directory, and an absolute value such as `urn:agent with space` verbatim.

An empty value still means none. Percent-encode an unsafe character instead,
as for every `add_*` method.

### `cga:sourceLayer` matches the `cga:` terms exactly (#70)

`traverse_portal()` and `traverse_template()` compared the `cga:sourceLayer`
value with `DatasetRole`, `InteriorRole`, and `ProjectionRole` by substring,
so a value such as `<urn:ex:NoDatasetRole>` ran the CONSTRUCT against the
whole dataset. Only the IRIs `cga:DatasetRole`, `cga:InteriorRole`, and
`cga:ProjectionRole` now select a scope. Any other value, including a literal
that spells one of those IRIs, scopes the CONSTRUCT as if no `cga:sourceLayer`
were declared. The CONSTRUCT then reads the source's projections, else its
interiors. A portal that
relied on a value of its own to read the whole dataset declares
`cga:sourceLayer cga:DatasetRole` instead.

### IRIs containing `|`, `^`, or a backtick are rejected (#70)

`validate_iri()`, and every `add_*` method that validates an IRI, now raise
`ValueError` for an IRI containing `|`, `^`, a backtick, or a character from
U+0000 to U+0020 or U+007F to U+009F. SPARQL and Turtle do not allow `|`, `^`,
the backtick, or a character up to U+0020 in an IRI, so a portal stored under
such an IRI could not be traversed. Percent-encode the character instead
(`%7C`, `%5E`, `%60`). A portal already stored under such an IRI is returned
by discovery with `is_traversable` false, and `find_path()` routes around it.
`remove_portal()` rejects its IRI too, so delete its triples through the store
and add the portal again under an encoded IRI.

0.8.x accepted the controls U+007F to U+009F, so a 0.8.x store can hold a
holon or a layer graph whose IRI holds one. The reads that check a holon's IRI
with `validate_iri` now refuse such a holon. `get_holon()` and
`remove_holon()` raise `ValueError` for it. `holarchy_to_yfiles(show_internals=True)`
leaves it out, and `collect_audit_trail()` leaves out its surface report.
With the default `metadata_updates="eager"`, a traversal into an interior
graph whose IRI holds such a control writes the projection, then raises
`ValueError`, and records no activity (#148). To keep such a holon or graph
usable, percent-encode the control (`%C2%85` for U+0085), copy its triples to
the encoded IRI, and delete the old IRI's triples through the store.

### `remove_holon` keeps layer graphs other holons register (#59)

`remove_holon()` no longer deletes a layer graph that another holon also
registers; it removes only the removed holon's binding to that graph. The kept
graph loses a `cga:graphRole` value when no remaining holon binds the graph
under the predicate of that role. To delete a shared graph together with its
registry typing and metadata, remove every holon that registers it.
`backend.delete_graph()` deletes only the graph's contents: the holons'
bindings to the graph, its `cga:HolonicGraph` and `cga:graphRole` typing, and
its metadata records stay in the registry.

Another holon registers a graph when a binding triple with that holon as
subject is stated in any named graph and the registry types that subject
`cga:Holon`. A binding triple whose subject is not a registered holon, for
example in an export graph, keeps no graph (#68). Nor does a binding triple
stated in a layer graph that the same `remove_holon()` call deletes (#84): a
graph that another holon binds only through such a triple is deleted with its
typing and metadata, where it was kept and left bound by nothing. Layer graphs
whose bindings keep one another are kept. From a graph that is kept,
`remove_holon()` deletes every triple whose subject is the removed holon and
whose predicate is not in the PROV-O namespace (`http://www.w3.org/ns/prov#`),
so a holon recreated under the same IRI does not inherit a `cga:permitsType`
or `cga:untargetedTypeSeverity` policy from a shared boundary. The removed
holon's PROV-O triples stay, so `collect_audit_trail()` still reports a
traversal into it that a shared context graph records. A holon recreated under
the same IRI inherits them: `derivation_chain()` returns the removed holon's
sources. The new `remove_layer()` applies the same rule to a graph it keeps,
so a holon that unbinds a shared context graph keeps its traversals in the
audit trail. A graph the holon binds with `cga:hasLayer` is removed under the
same rules as its other layer graphs.

### `find_path` and `traverse` honor sealed, closed, and icon portals (#58)

`find_path()` no longer returns a route through a `cga:SealedPortal` or a
portal declaring `cga:isTraversable false`. Where such a portal was the only
route, `find_path()` now returns `None` and `traverse_path()` raises
`ValueError`. Pass `include_blocked=True` to `find_path()` to see those routes.

`traverse_portal()` and `traverse()` raise `SealedPortalError` for a portal
declaring `cga:isTraversable false`, which they previously traversed. Remove
the declaration, or set it to `true`, to traverse such a portal.

`rollback_traversal()` and `dry_run()` run the portal through
`traverse_portal()`, so they raise `SealedPortalError` for the same portals. A
traversal recorded while its portal was open cannot be rolled back after the
portal is sealed or marked `cga:isTraversable false`. Roll back before
blocking the portal, or lift the declaration for the rollback.

`traverse_path()` traverses the portals that `find_path()` returned. Where a
blocked portal and an open portal link the same two holons, it uses the open
one. `traverse(source, target)` and `dry_run(source, target)` also use the
open one (#70). They raise `SealedPortalError` only when every direct portal between the two
holons is blocked. `find_portal()` is unchanged and can return the blocked
portal; its `PortalInfo.is_traversable` is then `False`.

`traverse()` on a `cga:IconPortal` returns an empty graph where it raised
`ValueError`. It injects nothing, registers no interior on the target, and
records no traversal activity. With `validate=True` and an `agent_iri` it
records the validation activity in the target's context graph, as for any
other portal.

### `fail_on_breach` validates the projection before it writes it (#101, #118)

`traverse(..., fail_on_breach=True)` and `traverse_template(...,
fail_on_breach=True)` validate the projection together with the target's
interiors before writing it, and write it only when the membrane is not
COMPROMISED (D-0.9.0-18). A breach or a validation that raises writes nothing
to the target interior, so the blank-node triples that the 0.8.0 rollback
(C2, below) kept are not written either. A `fail_on_breach=True` call no
longer needs the exclusive access to the target interior that C2 required for
a projection that carries blank nodes. A triple another writer adds to the
target interior between validation and the write is not validated together
with the projection. A refused traversal into a target with no registered
interior still binds `<target>/interior` in the registry (#113). When the
target interior is also one of the target's boundary graphs, the projection
joins the shapes as well, so validation gives the result it would give after
the write.

The `on_validation` hooks now run before the projection is written. A hook
that reads the target interior during a `fail_on_breach=True` traversal sees
the interior without the projection, where it saw the projection before 0.9.0.
The `MembraneResult` it receives describes the interior with the projection, as
before. A hook that needs the written interior reads it from an `on_traversal`
hook, which still runs after the write. Without `fail_on_breach` the order is
unchanged.

### `fail_on_breach` rejects injected types no shape targets (#50)

`traverse(..., fail_on_breach=True)` now treats each node it injects whose
types no boundary shape targets as a violation, writes nothing to the target
interior, and raises `MembraneBreachError`. Before 0.9.0 such nodes passed, because SHACL
validates only the nodes its shapes target.

A traversal breaks under this change when its portal injects auxiliary node
types (for example measurement or provenance nodes) that the target's shapes do
not name. Either add shapes that target those types, or exempt them in the
target's boundary graph:

```turtle
<urn:holon:target> cga:permitsType ex:Measurement .
```

`cga:permitsType` also exempts subclasses. To report such nodes without
failing the traversal, declare `cga:untargetedTypeSeverity sh:Warning` (or
`sh:Info`) on the holon instead. Declare one value: when the holon's boundary
graphs state two distinct values, membrane validation raises `ValueError`.
`validate_membrane()` and `dry_run()` keep
their health; they list untargeted nodes in `MembraneResult.untargeted` at Info
unless the holon declares a severity.

### Unrecognized SHACL severities compromise the membrane (#30)

A SHACL result whose severity is not `sh:Violation`, `sh:Warning`, or
`sh:Info`, or that has no severity, now counts as a violation. Before 0.9.0
such results were dropped. A boundary shape that declares a custom severity
therefore now compromises the membrane when it fails. `sh:Info` results are
reported in `MembraneResult.infos`.

`validate_membrane()` now returns `conforms=True` for a report that holds
only `sh:Info` results, as `dry_run()` already did. Health is unaffected.

---

## 0.7.x → 0.8.0

Security- and correctness-hardening release. The breaking changes below
all close audit-confirmed defects; each has a narrow, explicit escape
hatch where legacy behaviour is still needed.

### Portals no longer widen to the whole dataset (S5)

`traverse_portal()` and `traverse()` previously ran a portal's CONSTRUCT
against **every** graph in the dataset when the source holon had no
projections. A broad `WHERE` clause could therefore pull in unrelated
holons' interiors — a cross-holon PII leak.

Now the CONSTRUCT is scoped to the source holon:

1. explicit `cga:sourceLayer` on the portal wins
   (`cga:DatasetRole` → whole dataset, `cga:ProjectionRole` /
   `cga:InteriorRole` → that layer of the source);
2. otherwise the source's projections (the governed view), if any;
3. otherwise the source's own interior graphs.

If the source has neither projections nor interiors, `traverse_portal()`
now raises `ValueError` instead of silently running against everything.

**To restore the old behaviour** for a specific call, pass
`unscoped_portals_allowed=True`, or declare
`<portal> cga:sourceLayer cga:DatasetRole` on the portal.

**Your portal queries do not need rewriting.** Scoping changes which graphs
a CONSTRUCT can see, not how it is evaluated. The in-scope layers are still
presented as named graphs, so the common shape

```sparql
CONSTRUCT { ... } WHERE { GRAPH ?g { ... } }
```

keeps working — `?g` simply binds to the in-scope graph IRIs instead of
every graph in the dataset. A CONSTRUCT with no `GRAPH` clause sees the
union of the in-scope graphs, as before.

### Sealed-portal enforcement is fail-closed (S6)

The seal check no longer uses a nondeterministic `SELECT ?type ... LIMIT 1`
plus a substring test. It is now an exact `ASK { GRAPH ?g { <portal> a
cga:SealedPortal } }`. A portal typed as both `cga:SealedPortal` and some
other portal type is now reliably blocked. If you relied on a dual-typed
portal being traversable, remove the `cga:SealedPortal` type.

### Type terms are validated (S2)

`add_holon(holon_type=...)` and `add_portal(portal_type=...)` now raise
`ValueError` unless the value is a prefixed name (`prefix:Local`) or a
valid full IRI. Values that previously slipped through the loose
`":" in holon_type` check (and could inject Turtle) are rejected.

### `collect_audit_trail(since=...)` is validated as an `xsd:dateTime`

`collect_audit_trail` splices its timestamp filter into the query as *text*
rather than as a binding, so `since` is now checked before it reaches the
engine and emitted through rdflib's `n3()`. A value that is not a well-formed
`xsd:dateTime` raises `ValueError`:

```
since must be an ISO-8601 xsd:dateTime (e.g. '2026-01-31T12:00:00Z'), got '2026-01-31'
```

Previously such a value was interpolated raw. That had two consequences, and
the second is the one that affects working code:

1. A value carrying a quote could close the literal and append arbitrary
   patterns to the query — the read-path twin of S1.
2. A merely *malformed* value produced an ill-typed SPARQL comparison, which
   matched nothing and returned an **empty trail**. Callers that passed
   something unparseable got silence, not an error.

So the migration risk is not code that passes good timestamps — it is code
that passed bad ones and treated the empty result as "no activity since then".
Those call sites now raise. The two most likely forms:

| previously | now | fix |
|---|---|---|
| `since="2026-01-31"` (date only) | `ValueError` | `since="2026-01-31T00:00:00Z"` |
| `since=""` (unset config/env value) | `ValueError` | pass `None`, or omit the argument |

Note `since=""` specifically: the check is `since is not None`, not a
truthiness test, so an empty string is validated rather than skipped. If you
forward an optional value straight through, normalize it first:

```python
ds.collect_audit_trail(since=raw_since or None)
```

What is accepted (verified against the implementation): a date and time
separated by `T`, with optional fractional seconds and an optional timezone
(`Z` or `±HH:MM`). A timezone is **not** required, so both of these work:

```python
from datetime import UTC, datetime

ds.collect_audit_trail(since=datetime.now(UTC).isoformat())  # aware
ds.collect_audit_trail(since=datetime.now().isoformat())     # naive
```

Passing `datetime.isoformat()` is the recommended form for any `datetime` you
already hold. Bare dates, epoch seconds, and locale-formatted strings are not
accepted.

### Backend query bindings take rdflib terms (A1/A2)

The `**bindings` keyword on `backend.query()` / `construct()` / `ask()` now
binds by explicit rdflib term type instead of guessing from the string:

- a value that is already an rdflib `Node` (`URIRef` / `Literal` / `BNode`)
  binds verbatim, and
- any other Python value binds as a typed `Literal`.

So an IRI must be passed as `rdflib.URIRef` — of **any** scheme:

```python
from rdflib import URIRef

# 0.7.x: only urn: strings became IRIs; http:// silently bound as a literal
backend.query(q, holon="urn:holon:1")          # was OK by accident
backend.query(q, holon="http://example.org/1") # silently matched nothing

# 0.8.0: explicit and scheme-agnostic
backend.query(q, holon=URIRef("urn:holon:1"))
backend.query(q, holon=URIRef("http://example.org/1"))
```

`FusekiBackend` previously ignored `**bindings` entirely (turning a
parameterized lookup into an unfiltered scan); it now honors them via
injection-safe `n3()` substitution, matching `RdflibBackend`.

### FusekiBackend holds a pooled session; prefer `close()` / `with` (C1/P5)

`FusekiBackend` now dispatches every operation onto a long-lived
worker-thread event loop and reuses one `FusekiClient` / `aiohttp`
session for its lifetime. Two consequences:

- **It now works inside a running event loop** (Jupyter, FastAPI/aiohttp
  handlers). Previously every call raised `RuntimeError: Cannot run the
  event loop while another loop is running`. No code change is required to
  benefit.
- **It owns a background thread and an open socket pool** until released.
  Close it deterministically when done:

  ```python
  with FusekiBackend("http://localhost:3030", dataset="ds") as be:
      ...  # be.query(...), be.update(...)
  # session + worker loop torn down on exit

  # or, without a context manager:
  be = FusekiBackend("http://localhost:3030", dataset="ds")
  try:
      ...
  finally:
      be.close()
  ```

  A `weakref.finalize` handler closes the session best-effort at GC, and
  the thread is a daemon (so it never blocks interpreter exit), but calling
  `close()` avoids "Unclosed client session" warnings and frees sockets
  promptly. Calling any method after `close()` raises `RuntimeError`.

### Fail-closed traversal rollback is delta-based (C2)

`traverse(..., fail_on_breach=True)` now rolls a breach back by deleting
exactly the triples it injected, rather than replacing the whole target
interior from a pre-injection snapshot. Concurrent writes to the same
interior therefore survive a rollback. **Caveat:** `DELETE DATA` cannot
name blank nodes, so a projection that injects blank-node-bearing triples
still requires exclusive access to the target interior for the duration of
a `fail_on_breach=True` call. If you traverse concurrently into a shared
target with blank-node projections, serialize those calls yourself.

### `holarchy_summary()` health comes from persisted records (P4)

For dashboards, `holarchy_summary()` no longer re-validates every membrane on
each call. The `health_distribution` is now built from each holon's
most-recent persisted `ValidationRecord` in a single aggregate query. Two
consequences:

- A holon that has **never** been recorded via `record_validation()` (directly
  or through a `traverse()`/`validate_membrane()` flow that persists a record)
  does not appear in any health bucket. On a holarchy with no validation
  history the distribution is all-zero — where 0.7.x would have re-derived it
  live.
- To restore the old semantics (re-run pyshacl for every holon on every call),
  pass `live_health=True`:

  ```python
  # 0.8.0: recompute health live, as 0.7.x always did
  summary = ds.holarchy_summary(live_health=True)
  ```

The counts, root count, staleness count, and recent activities are unchanged.

### All library exceptions now derive from `HolonicError` (A1)

A new base class, `holonic.HolonicError`, sits under every exception the
library raises. You can now catch the whole family at once:

```python
from holonic import HolonicError

try:
    ds.traverse(source, target, fail_on_breach=True)
except HolonicError as exc:  # membrane breach, sealed portal, backend error...
    log.warning("holonic operation failed: %s", exc)
```

This is **additive**. Each exception keeps the builtin base it subclassed
before 0.8.0, so existing handlers continue to work unchanged:

| Exception | Pre-0.8.0 base | 0.8.0 bases |
| --- | --- | --- |
| `MembraneBreachError` | `Exception` | `HolonicError` |
| `SealedPortalError` | `ValueError` | `HolonicError, ValueError` |
| `FusekiError` | `RuntimeError` | `HolonicError, RuntimeError` |
| `TransformNotFoundError` | `KeyError` | `HolonicError, KeyError` |

No code change is required unless you want to adopt the broader
`except HolonicError` catch. The only observable break is for code that
asserted an exact base (e.g. `Type.__bases__ == (ValueError,)`) or that
registered `MembraneBreachError` as a *non*-library error -- it is now a
`HolonicError`.

### Projection pipeline steps run against the source graph (A3)

`ProjectionStep.apply`, `ProjectionPipeline.apply`, `apply_to_graph`, and
`apply_to_lpg` no longer take a `backend` argument. A CONSTRUCT step now
always runs against the graph it is handed -- the previous step's output --
rather than, when a backend was passed, against the entire backend dataset.

That old behaviour was a bug: `apply_pipeline()` would fold triples from
*other* holons into a single holon's projection, and multi-step pipelines
did not actually chain (each CONSTRUCT re-read the whole dataset).

```python
# 0.7.x -- backend passed through; CONSTRUCT steps hit the whole dataset
result = pipeline.apply(source_graph, backend=ds.backend)

# 0.8.0 -- materialize the source, then apply; steps stay scoped to it
result = pipeline.apply(source_graph)
```

`HolonicDataset.apply_pipeline(holon_iri, pipeline)` is unchanged and now
correctly scopes to the named holon's merged interiors -- prefer it over
calling `pipeline.apply` with a hand-built graph.

New: `ProjectionPipeline.to_spec(iri, description=None)` converts a
code-built pipeline into a declarative `ProjectionPipelineSpec` you can
`register_pipeline()` and later `run_projection()`. Transform steps must be
registered (via `@projection_transform` or the `holonic.projections`
entry-point group); an unregistered inline callable raises `ValueError`.

### `HolonicDataset` pipeline internals moved to a delegate (AR1/CQ1)

The projection-pipeline registry and execution logic now live on a
`holonic._pipelines.PipelineManager` reached via `ds._pipelines`, part of the
0.8.0 decomposition of the `HolonicDataset` god class. The public methods
(`register_pipeline`, `register_pipeline_ttl`, `attach_pipeline`,
`list_pipelines`, `get_pipeline`, `run_projection`) are unchanged and require
no migration.

Only affected: code reaching into **private** helpers that were previously
attributes of `HolonicDataset` -- `_pipeline_to_ttl`, `_step_from_node`,
`_read_pipeline_steps_ordered`, and `_record_projection_activity`. These are
now methods of `PipelineManager`; call them via `ds._pipelines.<name>(...)`.

### `HolonicDataset` console reads moved to a delegate (AR1/CQ1)

The console-oriented read methods (`list_holons_summary`, `get_holon_detail`,
`holon_interior_classes`, `holon_neighborhood`, `list_portals`, `get_portal`)
now carry their logic on a `holonic._console.ConsoleReads` delegate reached via
`ds._console`. The public methods are unchanged thin wrappers and require no
migration; only code that reached into the (private) implementation is
affected. This lifts the presentation-shaped reads out of the core dataset
surface (the audit's "core -> console layering" concern).

### `HolonicDataset` membrane validation moved to a delegate (AR1/CQ1)

`validate_membrane` and `validate_all` now carry their logic on a
`holonic._membrane.MembraneValidator` reached via `ds._membrane`. Both public
methods are unchanged thin wrappers and require no migration.

The `_no_shapes_report` helper became the module-level function
`holonic._membrane.no_shapes_report`; `HolonicDataset._no_shapes_report`
remains as a delegating `@staticmethod`, so existing callers still work.

### `HolonicDataset` provenance moved to a delegate (AR1/CQ1)

The provenance cluster now lives on a `holonic._provenance.ProvenanceLog`
reached via `ds._provenance`: `record_traversal`, `record_validation`,
`collect_audit_trail`, `portal_traversal_history`, `get_activity`,
`last_traversal`, `derivation_chain`, and `rollback_traversal`. All eight
public methods are unchanged thin wrappers and require no migration.

Only affected: code reaching into the private `_build_surface_report`, now
`ds._provenance._build_surface_report(...)`.

### `HolonicDataset` portal registry moved to a delegate (AR1/CQ1)

Portal declaration, mutation, and discovery now live on a
`holonic._portals.PortalRegistry` reached via `ds._portals`: `add_portal`,
`remove_portal`, `update_portal`, `iter_portals_from`, `find_portals_from`,
`iter_portals_to`, `find_portals_to`, `find_portal`, and `find_path`. All are
unchanged thin wrappers and require no migration.

Note the generator methods (`iter_portals_from`, `iter_portals_to`) now return
the delegate's generator rather than being generator functions themselves.
Iteration, laziness, and results are identical; only
`inspect.isgeneratorfunction(ds.iter_portals_from)` changes, from `True` to
`False`.

### `HolonicDataset` traversal moved to a delegate (AR1/CQ1)

Portal crossing now lives on a `holonic._traversal.TraversalEngine` reached via
`ds._traversal`: the public `traverse_portal`, `traverse`, `traverse_path`, and
`dry_run` remain as unchanged thin wrappers and require no migration.

This cluster moved with **no facade wrappers for its privates**, because each
was called only from within the cluster itself. Code reaching into any of
`_scoped_dataset`, `_resolve_target_interior`, `_projection_hash`,
`_inject_projection`, `_rollback_injection`, `_stored_projection_hash`,
`_store_projection_hash`, or `_record_traversal_outcome` must now go through
`ds._traversal.<name>(...)`. The in-tree test that pinned `_scoped_dataset`
(the S5 scoping property) was updated accordingly.

`_safe_layer_graph` deliberately stayed on `HolonicDataset`: holon writes,
validation, and projections all use it, so it is shared infrastructure rather
than traversal-owned.

---

## 0.6.0 → 0.7.0

No breaking changes. All additions are backward-compatible.

### collect_audit_trail() signature change

The method now accepts optional keyword arguments (`limit`,
`offset`, `since`, `kind`). Calling with no arguments returns the
full trail as before. If you were passing positional arguments
(not possible in 0.6.0), this is a no-op.

### MembraneResult has a new field

`shape_violations: list[ShapeViolation]` is added with a default
empty list. Existing code that unpacks or inspects `MembraneResult`
is unaffected; the new field is additive.

### AggregateHolonShape SPARQL constraint removed

The SPARQL constraint that checked whether AggregateHolon interiors
were populated by traversal provenance has been removed. It had two
bugs: pyshacl ignored `sh:severity sh:Warning` (always reported as
Violation), and it queried the registry graph for provenance that
lives in context graphs (so it could never be satisfied). If you
had code that depended on this constraint firing, it was already
broken; the removal makes the shape's behavior match its intent.

### New public API

`classify_sparql()`, `validate_iri()`, `get_activity()`,
`holarchy_summary()`, `on_traversal()`, `on_validation()`,
`ShapeViolation`, `HolarchySummary`. All are new; no existing
API surface is affected.

### Notebook execution in test pipeline

`pixi run test` now runs `test-notebooks` in addition to
`test-unit`. If you have notebooks with runtime errors that
previously went undetected, they will now fail the test suite.

---

## 0.5.0 → 0.6.0

One breaking change. All other additions are backward-compatible.

### Breaking: Portal CONSTRUCT queries default to projection scope

**Before (0.5.0):** Portal CONSTRUCT queries always ran against the
full dataset (union of all named graphs). A CONSTRUCT like
`WHERE { ?s a ex:Employee ; ?p ?o }` would match every triple about
employees, including PII in raw interiors.

**After (0.6.0):** When the source holon has registered projection
graphs (via `add_projection()`), the CONSTRUCT runs against the
projection graphs only. Projections exist to be the governed,
sanitized view; raw interiors may contain data the portal should
not see.

**If you need full-dataset access**, add `cga:sourceLayer
cga:InteriorRole` to the portal:

```python
ds.add_portal(
    "urn:portal:full-access", source, target, construct_query,
    extra_ttl=(
        '<urn:portal:full-access> '
        '<urn:holonic:ontology:sourceLayer> '
        '<urn:holonic:ontology:InteriorRole> .'
    ),
)
```

**If the source holon has no projections**, behavior is unchanged:
the CONSTRUCT runs against the full dataset.

---

## 0.4.3 → 0.5.0

Three breaking removals. All were deprecated in 0.4.0 with warnings
through the entire 0.4.x series.

| Removed | Replacement | Was deprecated since |
|---------|-------------|---------------------|
| `GraphBackend` (class alias) | `HolonicStore` | 0.4.0 |
| `HolonicDataset(registry_graph=...)` | `HolonicDataset(registry_iri=...)` | 0.4.0 |
| `ds.registry_graph` (property) | `ds.registry_iri` | 0.4.0 |

**Migration steps:**

1. Find and replace `GraphBackend` with `HolonicStore` in imports
   and type annotations.
2. Replace `registry_graph=` with `registry_iri=` in constructor
   calls.
3. Replace `ds.registry_graph` with `ds.registry_iri` in attribute
   access.
4. Remove `HOLONIC_SILENCE_DEPRECATION=1` from your environment.

### New features (no migration required)

| Feature | Description |
|---------|-------------|
| `add_holon(holon_type=...)` | Assert a functional subtype at creation time |
| `iter_holons(limit=, offset=)` | Generator-based lazy iteration with pagination |
| `iter_portals_from(iri, limit=, offset=)` | Generator-based portal iteration with pagination |
| `iter_portals_to(iri, limit=, offset=)` | Generator-based portal iteration with pagination |
| `list_holons(limit=, offset=)` | Existing method now accepts pagination kwargs |
| `find_portals_from(iri, limit=, offset=)` | Existing method now accepts pagination kwargs |
| `find_portals_to(iri, limit=, offset=)` | Existing method now accepts pagination kwargs |
| `bulk_load(holons=, portals=)` | Batch construction with one metadata refresh at the end |
| `export(format='trig')` | Serialize the entire dataset to TriG, N-Quads, etc. |
| `export_graph(iri, format='turtle')` | Serialize a single named graph |
| `to_dict()` on all dataclasses | JSON-ready serialization (enums converted to strings) |
| `py.typed` marker | Enables mypy/pyright type checking for downstream consumers |
| `repr(ds)` | Shows backend type, holon count, and registry IRI |

---

## 0.4.2 → 0.4.3

One breaking change. All other additions are backward-compatible.

### Breaking: `cga:dataClassification` is now an ObjectProperty

**Before (0.4.2 and earlier):**
```turtle
<urn:holon:x> cga:dataClassification "CUI" .
```

**After (0.4.3):**
```turtle
<urn:holon:x> cga:dataClassification cga:Internal .
```

The property changed from `owl:DatatypeProperty` (range `xsd:string`)
to `owl:ObjectProperty` (range `cga:ClassificationLevel`). The CGA
ontology ships five standard individuals: `cga:Public`, `cga:Internal`,
`cga:PII`, `cga:Confidential`, `cga:Restricted`) plus government tiers (`cga:CUI`, `cga:Secret`, `cga:TopSecret`).

**Migration steps:**

1. Find all triples using string-valued `cga:dataClassification`
   in your holarchy:
   ```sparql
   SELECT ?holon ?val WHERE {
       ?holon cga:dataClassification ?val .
       FILTER(isLiteral(?val))
   }
   ```
2. Replace each string literal with the corresponding IRI:
   ```sparql
   DELETE { GRAPH ?g { ?h cga:dataClassification "CUI" } }
   INSERT { GRAPH ?g { ?h cga:dataClassification cga:Internal } }
   WHERE  { GRAPH ?g { ?h cga:dataClassification "CUI" } }
   ```
3. If you used custom classification values not in the shipped
   enumeration, declare your own individuals:
   ```turtle
   ex:FOUO a cga:ClassificationLevel ; rdfs:label "FOUO" .
   ```

### New shapes (no migration required)

| Shape | Targets | Severity | What it checks |
|-------|---------|----------|----------------|
| `cga:AgentHolonShape` | `cga:AgentHolon` | Info | Should have interior, boundary, and context layers |
| `cga:AggregateHolonShape` | `cga:AggregateHolon` | Warning | Interior data without traversal provenance |

---

## 0.4.1 → 0.4.2

Zero required changes. All additions are backward-compatible.

### Behavioral changes in portal discovery

Two latent bugs were fixed. Both are behavioral changes rather than
API changes, so no code needs to move, but downstream consumers
should know about them.

**`find_portals_from/to/direct` no longer return duplicates.**
Pre-0.4.2 queries matched portal triples in every graph where the
portal appeared, so each portal came back twice.

**`find_portals_from/to/direct` now return all portal subtypes,
not just `cga:TransformPortal`.** Pre-0.4.2 queries hardcoded a
type filter that silently omitted non-TransformPortal subtypes.

---

## 0.3.x → 0.4.0

0.4.0 was the first release labeled as breaking. The changes are
small in code volume, large in naming.

### Summary

| Change | Scope |
|--------|-------|
| `GraphBackend` → `HolonicStore` | Imports, type annotations |
| `registry_graph=` → `registry_iri=` | `HolonicDataset` constructor |
| `FusekiBackend(url, ds)` → `FusekiBackend(url, dataset=ds)` | Every `FusekiBackend` construction |

The `GraphBackend` and `registry_graph` aliases were kept through
0.4.x with deprecation warnings, then removed in 0.5.0 (see above).
The `FusekiBackend` positional form was removed immediately in 0.4.0
with no compatibility shim.

---

### Getting help

- Questions on the library's design decisions: `docs/DECISIONS.md`
- Specification: `docs/SPEC.md`
- Bug reports and migration issues: file on the holonic GitHub
  repository.
