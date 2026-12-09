"""SPARQL query templates for holonic operations.

All holonic operations -- holon discovery, portal lookup, path finding,
membrane inspection -- are expressed as SPARQL queries.  The client
submits these to the backend; no Python data-structure iteration.
"""

from collections.abc import Callable

# ──────────────────────────────────────────────────────────────
# Holon discovery
# ──────────────────────────────────────────────────────────────

LIST_HOLONS = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?holon ?label
WHERE {
    graph ?g {
        ?holon a cga:Holon .
        OPTIONAL { ?holon rdfs:label ?label }
    }
}
ORDER BY ?label
"""

GET_HOLON_LAYERS = """
PREFIX cga: <urn:holonic:ontology:>

SELECT ?graph ?role
WHERE {
    graph ?g {
        ?holon cga:hasLayer ?graph .
        OPTIONAL { ?graph cga:layerRole ?role }
    }
}
"""

GET_HOLON_INTERIORS = """
PREFIX cga: <urn:holonic:ontology:>

SELECT ?graph
WHERE {
    graph ?g {
        ?holon cga:hasInterior ?graph .
    }
}
"""

GET_HOLON_BOUNDARIES = """
PREFIX cga: <urn:holonic:ontology:>

SELECT ?graph
WHERE {
    graph ?g {
        ?holon cga:hasBoundary ?graph .
    }
}
"""

GET_HOLON_PROJECTIONS = """
PREFIX cga: <urn:holonic:ontology:>

SELECT ?graph
WHERE {
    graph ?g {
        ?holon cga:hasProjection ?graph .
    }
}
"""

GET_HOLON_CONTEXTS = """
PREFIX cga: <urn:holonic:ontology:>

SELECT ?graph
WHERE {
    graph ?g {
        ?holon cga:hasContext ?graph .
    }
}
"""

LAYER_GRAPH_REGISTERED_ELSEWHERE = """
PREFIX cga: <urn:holonic:ontology:>

ASK {
    graph ?g {
        ?other ?pred ?graph .
        FILTER(?pred IN (cga:hasInterior, cga:hasBoundary,
                          cga:hasProjection, cga:hasContext,
                          cga:hasLayer))
        FILTER(?other != ?holon)
    }
    graph ?registry {
        ?other a cga:Holon .
    }
}
"""

# ``{graph_values}`` lists the graphs asked about, and ``{graphs}`` is the
# comma-separated list of the graphs whose bindings are ignored: those a
# removal deletes. Every term is written into the text and the query takes no
# bindings, because FusekiBackend substitutes a binding for each occurrence of
# its variable name, including one inside a written IRI such as
# ``<http://example.org/data?graph=a>``.
LAYER_GRAPHS_REGISTERED_OUTSIDE_GRAPHS_TEMPLATE = """
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?graph
WHERE {{
    VALUES ?graph {{ {graph_values} }}
    graph ?g {{
        ?other ?pred ?graph .
        FILTER(?pred IN (cga:hasInterior, cga:hasBoundary,
                          cga:hasProjection, cga:hasContext,
                          cga:hasLayer))
        FILTER(?other != <{holon_iri}>)
    }}
    FILTER(?g NOT IN ({graphs}))
    graph <{registry_iri}> {{
        ?other a cga:Holon .
    }}
}}
"""

HOLON_BINDS_LAYER_GRAPH = """
PREFIX cga: <urn:holonic:ontology:>

ASK {
    graph ?registry {
        ?holon ?pred ?graph .
        FILTER(?pred IN (cga:hasInterior, cga:hasBoundary,
                          cga:hasProjection, cga:hasContext,
                          cga:hasLayer))
    }
}
"""

# ``{graphs}`` is the comma-separated list of the graphs a removal deletes.
REMOVE_REGISTRY_MIRRORS_DECLARED_ONLY_IN_GRAPHS_TEMPLATE = """
PREFIX cga: <urn:holonic:ontology:>

DELETE {{
    GRAPH <{registry_iri}> {{
        ?specification ?p ?o .
        ?holon cga:offersTemplate ?specification .
    }}
}}
WHERE {{
    {{
        SELECT DISTINCT ?specification
        WHERE {{
            graph ?graph {{
                ?specification cga:sourceHolon ?source .
            }}
            FILTER(?graph IN ({graphs}))
            FILTER(isIRI(?specification))
            FILTER NOT EXISTS {{
                graph <{registry_iri}> {{ ?specification a cga:PortalTemplate }}
                graph ?other {{
                    ?specification a cga:PortalTemplate ;
                        cga:sourceHolon ?otherSource .
                }}
                FILTER(?other NOT IN ({graphs}, <{registry_iri}>))
                FILTER NOT EXISTS {{
                    graph <{registry_iri}> {{ ?otherHolon ?otherRole ?other }}
                    FILTER(?otherRole IN (cga:hasInterior, cga:hasProjection, cga:hasContext))
                }}
            }}
            FILTER NOT EXISTS {{
                graph ?other {{
                    ?specification cga:sourceHolon ?otherSource ;
                        cga:targetHolon ?otherTarget .
                }}
                FILTER(?other NOT IN ({graphs}, <{registry_iri}>))
                FILTER NOT EXISTS {{
                    graph <{registry_iri}> {{ ?otherHolon ?otherRole ?other }}
                    FILTER(?otherRole IN (cga:hasInterior, cga:hasProjection, cga:hasContext))
                }}
                FILTER NOT EXISTS {{
                    graph ?typedIn {{ ?specification a cga:PortalTemplate }}
                    FILTER(?typedIn NOT IN ({graphs}))
                }}
            }}
        }}
    }}
    {{
        GRAPH <{registry_iri}> {{ ?specification ?p ?o . }}
    }}
    UNION
    {{
        GRAPH <{registry_iri}> {{ ?holon cga:offersTemplate ?specification . }}
    }}
}}
"""

# The statements remove_holon and remove_layer delete from a layer graph they
# keep. Both IRIs are written into the text and the queries take no bindings,
# because FusekiBackend substitutes one binding after another, so a later
# binding rewrites its variable name inside an IRI an earlier one wrote
# (holonic#93).
HOLON_STATED_OUTSIDE_PROV_IN_GRAPH_TEMPLATE = """
ASK {{
    graph <{graph_iri}> {{
        <{holon_iri}> ?p ?o .
        FILTER(!STRSTARTS(STR(?p), "http://www.w3.org/ns/prov#"))
    }}
}}
"""

DELETE_HOLON_STATEMENTS_OUTSIDE_PROV_TEMPLATE = """
DELETE {{
    graph <{graph_iri}> {{ <{holon_iri}> ?p ?o . }}
}}
WHERE {{
    graph <{graph_iri}> {{
        <{holon_iri}> ?p ?o .
        FILTER(!STRSTARTS(STR(?p), "http://www.w3.org/ns/prov#"))
    }}
}}
"""

# All four layer bindings for every holon in one query (P3: collapses the
# per-holon 4-query fan-out in iter_holons into a single scan; callers group
# ?graph by ?holon + ?pred in Python). Constant template — no store-derived
# IRIs, P1 cache-friendly.
LIST_HOLON_LAYERS = """
PREFIX cga: <urn:holonic:ontology:>

SELECT ?holon ?pred ?graph
WHERE {
    graph ?g {
        ?holon a cga:Holon .
        ?holon ?pred ?graph .
        FILTER(?pred IN (
            cga:hasInterior, cga:hasBoundary, cga:hasProjection, cga:hasContext
        ))
    }
}
"""

# Latest traversal timestamp per holon in one aggregate query (P7: replaces
# the ~5N stale_holons fan-out). Never-traversed holons still appear (via the
# OPTIONAL) with an unbound ?latest, so the caller can mark them stale.
LATEST_TRAVERSALS = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT ?holon (MAX(?timestamp) AS ?latest)
WHERE {
    GRAPH ?hg { ?holon a cga:Holon . }
    OPTIONAL {
        GRAPH ?ag {
            ?activity a prov:Activity ;
                prov:generated ?holon ;
                prov:startedAtTime ?timestamp .
        }
    }
}
GROUP BY ?holon
"""

# Latest persisted membrane health per holon in one query (P4: replaces the
# per-holon ``validate_membrane`` fan-out inside ``holarchy_summary``). The
# inner subquery finds each holon's most-recent validation timestamp; the outer
# pattern reads the ``cga:membraneHealth`` recorded at that instant. Holons that
# have never been validated produce no row (caller leaves them out of the
# distribution). ``?health`` is a ``urn:holonic:ontology:{Intact,Weakened,
# Compromised}`` IRI mirroring ``record_validation``.
LATEST_HEALTH = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT ?holon ?health
WHERE {
    GRAPH ?g {
        ?activity prov:used           ?holon ;
                  cga:membraneHealth  ?health ;
                  prov:endedAtTime    ?timestamp .
    }
    {
        SELECT ?holon (MAX(?t) AS ?latest)
        WHERE {
            GRAPH ?g2 {
                ?a2 prov:used          ?holon ;
                    cga:membraneHealth ?h2 ;
                    prov:endedAtTime   ?t .
            }
        }
        GROUP BY ?holon
    }
    FILTER(?timestamp = ?latest)
}
"""

# ──────────────────────────────────────────────────────────────
# Portal and template declarations (D-0.9.0-16)
#
# A graph declares a portal when it states the portal's cga:sourceHolon and
# cga:targetHolon, and declares a template when it types the template
# cga:PortalTemplate and states its cga:sourceHolon. A graph that the
# registry binds as a holon's interior, projection, or context declares
# nothing. The registry declares a portal or template only when no other
# graph does, so its mirror of a declaration made elsewhere is not read.
#
# The queries below read a portal's or template's statements only from a
# graph that declares it, and read rdfs:subClassOf axioms only from the
# registry and the ontology graph. Each takes ``registry`` bound to the
# registry graph's IRI. ALL_PORTALS, PORTAL_CAPABILITIES, BLOCKED_PORTALS,
# and BLOCKED_AMONG_TEMPLATE read the registry for every portal and return
# ?inRegistry instead; _portals drops those rows for a portal that another
# graph declares.
# ──────────────────────────────────────────────────────────────

_ONTOLOGY_GRAPH = "<urn:holonic:ontology:cga>"


def _portal_statements(subject: str) -> Callable[[str], str]:
    """Return the patterns a graph states to declare the portal ``subject``.

    The patterns name their variables after the string they are called with.
    """
    return lambda name: f"{subject} cga:sourceHolon ?{name}Source ; cga:targetHolon ?{name}Target ."


def _template_statements(subject: str) -> Callable[[str], str]:
    """Return the patterns a graph states to declare the template ``subject``."""
    return lambda name: f"{subject} a cga:PortalTemplate ; cga:sourceHolon ?{name}Source ."


def _specification_statements(subject: str) -> Callable[[str], str]:
    """Return the patterns a graph states to declare the portal or template ``subject``."""
    return lambda name: (
        f"{subject} cga:sourceHolon ?{name}Source . "
        f"{{ {subject} cga:targetHolon ?{name}Target }} "
        f"UNION {{ {subject} a cga:PortalTemplate }}"
    )


def _not_a_data_layer(graph: str) -> str:
    """Return a filter that holds when the registry binds ``graph`` as no holon's
    interior, projection, or context.
    """
    name = graph.lstrip("?")
    return f"""FILTER NOT EXISTS {{
        GRAPH ?registry {{ ?{name}Holon ?{name}Role {graph} }}
        FILTER(?{name}Role IN (cga:hasInterior, cga:hasProjection, cga:hasContext))
    }}"""


def _declaring(graph: str, statements: Callable[[str], str], mirrored: str) -> str:
    """Return patterns that keep a row when ``graph``, which states ``statements``,
    declares their subject.

    They follow the patterns that bind ``graph`` in the same group.
    ``mirrored`` is the part of those patterns that a mirror repeats,
    written with their variables: the ``MINUS`` drops in one read of the
    named graphs each registry row that another declaring graph repeats,
    and ``IF`` checks the rows left from the registry one by one.
    """
    name = graph.lstrip("?")
    elsewhere = f"?{name}Elsewhere"
    repeated = f"?{name}Repeated"
    return f"""{_not_a_data_layer(graph)}
    MINUS {{
        GRAPH {repeated} {{ {mirrored} }}
        FILTER(!sameTerm({repeated}, ?registry))
        {_not_a_data_layer(repeated)}
        BIND(?registry AS {graph})
    }}
    FILTER(IF(sameTerm({graph}, ?registry), NOT EXISTS {{
        GRAPH {elsewhere} {{ {statements(elsewhere.lstrip("?"))} }}
        FILTER(!sameTerm({elsewhere}, ?registry))
        {_not_a_data_layer(elsewhere)}
    }}, true))"""


_PAIR = "?portal cga:sourceHolon ?source ; cga:targetHolon ?target ."
_TEMPLATE_SOURCE = "?template a cga:PortalTemplate ; cga:sourceHolon ?source ."


def _subclass_of(type_term: str, superclass: str) -> str:
    """Return a pattern that holds when ``type_term`` is ``superclass`` or a subclass of it
    by a chain that the registry or the ontology graph states.
    """
    return f"""{{ VALUES {type_term} {{ {superclass} }} }}
    UNION {{ GRAPH ?registry {{ {type_term} rdfs:subClassOf+ {superclass} }} }}
    UNION {{ GRAPH {_ONTOLOGY_GRAPH} {{ {type_term} rdfs:subClassOf+ {superclass} }} }}"""


def _braced(fragment: str) -> str:
    """Return ``fragment`` with its braces doubled for a ``.format()`` template."""
    return fragment.replace("{", "{{").replace("}", "}}")


# Count portals in one aggregate (P4: ``holarchy_summary`` needs the count, not
# every portal row).
COUNT_PORTALS = f"""
PREFIX cga: <urn:holonic:ontology:>
SELECT (COUNT(DISTINCT ?portal) AS ?n)
WHERE {{
    GRAPH ?g {{
        ?portal cga:sourceHolon ?source ;
                cga:targetHolon ?target .
    }}
    {_not_a_data_layer("?g")}
    FILTER NOT EXISTS {{ GRAPH ?templateIn {{ ?portal a cga:PortalTemplate }} }}
}}
"""

# ──────────────────────────────────────────────────────────────
# Portal discovery
#
# Each discovery template excludes a cga:PortalTemplate, which carries
# cga:sourceHolon too; cga:PortalTemplateShape reports one that also
# carries cga:targetHolon.
#
# FIND_PORTALS_FROM, FIND_PORTALS_FROM_SERVING, FIND_PORTALS_TO,
# FIND_PORTALS_DIRECT, and FIND_PORTAL_DIRECT (its first page of one) select
# portals in a subquery, one row per portal and
# endpoint, and read each portal's details in the outer pattern. The outer
# pattern returns a row per combination of label, query, type, and served
# capability, so ORDER BY, LIMIT, and OFFSET go in the subquery, where the
# "#PAGE" comment marks the place of LIMIT and OFFSET. The outer rows come in
# no guaranteed order; _portals._portal_infos sorts the portals it folds
# them into in the subquery's order, which puts every blank node after every
# IRI. A ?served value comes from a graph that states the same source and
# target. Every row comes from a graph that declares the portal, so
# ?inRegistry is true only for a portal that the registry alone declares.
# ──────────────────────────────────────────────────────────────

FIND_PORTALS_FROM = f"""
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?portal ?target ?label ?query ?portalType ?served ?portalIsBlank ?inRegistry
WHERE {{
    {{
        SELECT DISTINCT ?portal ?target
        WHERE {{
            GRAPH ?g {{
                ?portal cga:sourceHolon ?source ;
                    cga:targetHolon ?target .
            }}
            {_declaring("?g", _portal_statements("?portal"), _PAIR)}
            FILTER NOT EXISTS {{ GRAPH ?templateIn {{ ?portal a cga:PortalTemplate }} }}
        }}
        ORDER BY isBlank(?portal) ?portal ?target
        #PAGE
    }}
    GRAPH ?g {{
        ?portal cga:sourceHolon ?source ;
            cga:targetHolon ?target .
        OPTIONAL {{ ?portal rdfs:label ?label }}
        OPTIONAL {{ ?portal cga:constructQuery ?query }}
        OPTIONAL {{
            ?portal a ?portalType . FILTER(isIRI(?portalType) && ?portalType != cga:Portal)
        }}
        OPTIONAL {{ ?portal cga:servesCapability ?served . FILTER(isIRI(?served)) }}
    }}
    {_declaring("?g", _portal_statements("?portal"), _PAIR)}
    BIND(sameTerm(?g, ?registry) AS ?inRegistry)
    BIND(isBlank(?portal) AS ?portalIsBlank)
}}
"""

FIND_PORTALS_FROM_SERVING = f"""
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?portal ?target ?label ?query ?portalType ?served ?portalIsBlank ?inRegistry
WHERE {{
    {{
        SELECT DISTINCT ?portal ?target
        WHERE {{
            GRAPH ?g {{
                ?portal cga:sourceHolon ?source ;
                    cga:targetHolon ?target ;
                    cga:servesCapability ?capability .
            }}
            {_declaring("?g", _portal_statements("?portal"), _PAIR)}
            FILTER NOT EXISTS {{ GRAPH ?templateIn {{ ?portal a cga:PortalTemplate }} }}
        }}
        ORDER BY isBlank(?portal) ?portal ?target
        #PAGE
    }}
    GRAPH ?g {{
        ?portal cga:sourceHolon ?source ;
            cga:targetHolon ?target .
        OPTIONAL {{ ?portal rdfs:label ?label }}
        OPTIONAL {{ ?portal cga:constructQuery ?query }}
        OPTIONAL {{
            ?portal a ?portalType . FILTER(isIRI(?portalType) && ?portalType != cga:Portal)
        }}
        OPTIONAL {{ ?portal cga:servesCapability ?served . FILTER(isIRI(?served)) }}
    }}
    {_declaring("?g", _portal_statements("?portal"), _PAIR)}
    BIND(sameTerm(?g, ?registry) AS ?inRegistry)
    BIND(isBlank(?portal) AS ?portalIsBlank)
}}
"""

# ?endpoint is cga:sourceHolon or cga:targetHolon.
DECLARED_WITH_ANOTHER_ENDPOINT = """
ASK {
    GRAPH ?g { ?portal ?endpoint ?declared . FILTER(!sameTerm(?declared, ?value)) }
}
"""

# Each portal declaration with the capabilities stated in its graph: one row
# per portal, source, target, capability IRI, and ?inRegistry.
PORTAL_CAPABILITIES = f"""
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?portal ?source ?target ?capability ?inRegistry
WHERE {{
    GRAPH ?g {{
        ?portal cga:sourceHolon ?source ;
            cga:targetHolon ?target ;
            cga:servesCapability ?capability .
        FILTER(isIRI(?capability))
    }}
    {_not_a_data_layer("?g")}
    BIND(sameTerm(?g, ?registry) AS ?inRegistry)
    FILTER(isIRI(?portal))
}}
"""

FIND_PORTALS_TO = f"""
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?portal ?source ?label ?query ?portalType ?served ?portalIsBlank ?inRegistry
WHERE {{
    {{
        SELECT DISTINCT ?portal ?source
        WHERE {{
            GRAPH ?g {{
                ?portal cga:sourceHolon ?source ;
                    cga:targetHolon ?target .
            }}
            {_declaring("?g", _portal_statements("?portal"), _PAIR)}
            FILTER NOT EXISTS {{ GRAPH ?templateIn {{ ?portal a cga:PortalTemplate }} }}
        }}
        ORDER BY isBlank(?portal) ?portal ?source
        #PAGE
    }}
    GRAPH ?g {{
        ?portal cga:sourceHolon ?source ;
            cga:targetHolon ?target .
        OPTIONAL {{ ?portal rdfs:label ?label }}
        OPTIONAL {{ ?portal cga:constructQuery ?query }}
        OPTIONAL {{
            ?portal a ?portalType . FILTER(isIRI(?portalType) && ?portalType != cga:Portal)
        }}
        OPTIONAL {{ ?portal cga:servesCapability ?served . FILTER(isIRI(?served)) }}
    }}
    {_declaring("?g", _portal_statements("?portal"), _PAIR)}
    BIND(sameTerm(?g, ?registry) AS ?inRegistry)
    BIND(isBlank(?portal) AS ?portalIsBlank)
}}
"""

FIND_PORTALS_DIRECT = f"""
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?portal ?label ?query ?portalType ?served ?portalIsBlank ?inRegistry
WHERE {{
    {{
        SELECT DISTINCT ?portal
        WHERE {{
            GRAPH ?g {{
                ?portal cga:sourceHolon ?source ;
                    cga:targetHolon ?target .
            }}
            {_declaring("?g", _portal_statements("?portal"), _PAIR)}
            FILTER NOT EXISTS {{ GRAPH ?templateIn {{ ?portal a cga:PortalTemplate }} }}
        }}
        ORDER BY isBlank(?portal) ?portal
        #PAGE
    }}
    GRAPH ?g {{
        ?portal cga:sourceHolon ?source ;
            cga:targetHolon ?target .
        OPTIONAL {{ ?portal rdfs:label ?label }}
        OPTIONAL {{ ?portal cga:constructQuery ?query }}
        OPTIONAL {{
            ?portal a ?portalType . FILTER(isIRI(?portalType) && ?portalType != cga:Portal)
        }}
        OPTIONAL {{ ?portal cga:servesCapability ?served . FILTER(isIRI(?served)) }}
    }}
    {_declaring("?g", _portal_statements("?portal"), _PAIR)}
    BIND(sameTerm(?g, ?registry) AS ?inRegistry)
    BIND(isBlank(?portal) AS ?portalIsBlank)
}}
"""

FIND_PORTAL_DIRECT = FIND_PORTALS_DIRECT.replace("#PAGE", "LIMIT 1")

ALL_PORTALS = f"""
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?portal ?source ?target ?label ?portalType ?portalIsBlank ?inRegistry
WHERE {{
    graph ?g {{
        ?portal cga:sourceHolon ?source ;
            cga:targetHolon ?target .
        OPTIONAL {{ ?portal rdfs:label ?label }}
        OPTIONAL {{
            ?portal a ?portalType . FILTER(isIRI(?portalType) && ?portalType != cga:Portal)
        }}
    }}
    {_not_a_data_layer("?g")}
    BIND(sameTerm(?g, ?registry) AS ?inRegistry)
    BIND(isBlank(?portal) AS ?portalIsBlank)
    MINUS {{ GRAPH ?templateIn {{ ?portal a cga:PortalTemplate }} }}
}}
"""

# The details of one portal from a graph that declares it.
GET_PORTAL = f"""
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?source ?target ?label ?query ?portalType
WHERE {{
    GRAPH ?g {{
        ?portal cga:sourceHolon ?source ;
            cga:targetHolon ?target .
        OPTIONAL {{ ?portal rdfs:label ?label }}
        OPTIONAL {{ ?portal cga:constructQuery ?query }}
        OPTIONAL {{ ?portal a ?portalType . FILTER(?portalType != cga:Portal) }}
    }}
    {_declaring("?g", _portal_statements("?portal"), _PAIR)}
}}
LIMIT 1
"""

# The subclasses of cga:SealedPortal are grouped rather than selected DISTINCT:
# rdflib evaluates a join with a DISTINCT operand by reading every type triple
# of the store, and a join with a grouped operand once per subclass. A row
# names the blocked portal and whether its blocking statement is in the
# registry; the statement's graph declares the portal unless it is the
# registry and another graph declares it too.
BLOCKED_PORTALS = f"""
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>

SELECT DISTINCT ?portal ?inRegistry
WHERE {{
    {{
        {{
            SELECT ?sealedType
            WHERE {{ {_subclass_of("?sealedType", "cga:SealedPortal")} }}
            GROUP BY ?sealedType
        }}
        GRAPH ?blockedIn {{
            ?portal a ?sealedType ;
                cga:sourceHolon ?blockedSource ;
                cga:targetHolon ?blockedTarget .
        }}
    }}
    UNION
    {{
        GRAPH ?blockedIn {{
            ?portal cga:isTraversable ?open ;
                cga:sourceHolon ?blockedSource ;
                cga:targetHolon ?blockedTarget .
            FILTER(!(
                isLiteral(?open) && datatype(?open) = xsd:boolean && STR(?open) IN ("true", "1")
            ))
        }}
    }}
    {_not_a_data_layer("?blockedIn")}
    BIND(sameTerm(?blockedIn, ?registry) AS ?inRegistry)
    FILTER(isIRI(?portal))
}}
"""

# ``.format()``-templated: ``portal_values`` is a space-separated list of IRI
# terms the caller has validated. Each pattern repeats the list so that the
# store evaluates the conditions only for those portals.
BLOCKED_AMONG_TEMPLATE = (
    """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>

SELECT DISTINCT ?portal ?inRegistry
WHERE {{
    {{
        {{
            SELECT ?sealedType
            WHERE {{ """
    + _braced(_subclass_of("?sealedType", "cga:SealedPortal"))
    + """ }}
            GROUP BY ?sealedType
        }}
        GRAPH ?blockedIn {{
            VALUES ?portal {{ {portal_values} }}
            ?portal a ?sealedType ;
                cga:sourceHolon ?blockedSource ;
                cga:targetHolon ?blockedTarget .
        }}
    }}
    UNION
    {{
        GRAPH ?blockedIn {{
            VALUES ?portal {{ {portal_values} }}
            ?portal cga:isTraversable ?open ;
                cga:sourceHolon ?blockedSource ;
                cga:targetHolon ?blockedTarget .
            FILTER(!(
                isLiteral(?open) && datatype(?open) = xsd:boolean && STR(?open) IN ("true", "1")
            ))
        }}
    }}
    """
    + _braced(_not_a_data_layer("?blockedIn"))
    + """
    BIND(sameTerm(?blockedIn, ?registry) AS ?inRegistry)
}}
"""
)

# ``.format()``-templated: ``type_values`` is a space-separated list of IRI
# terms the caller has validated. A type is selected when the registry or the
# ontology graph states its whole rdfs:subClassOf chain to cga:Portal.
PORTAL_CLASSES_AMONG_TEMPLATE = f"""
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?type
WHERE {{{{
    VALUES ?type {{{{ {{type_values}} }}}}
    {{{{ GRAPH ?registry {{{{ ?type rdfs:subClassOf+ cga:Portal }}}} }}}}
    UNION
    {{{{ GRAPH {_ONTOLOGY_GRAPH} {{{{ ?type rdfs:subClassOf+ cga:Portal }}}} }}}}
}}}}
"""

# ──────────────────────────────────────────────────────────────
# Portal templates (bound to a target per traversal)
# ──────────────────────────────────────────────────────────────

FIND_PORTAL_TEMPLATES = f"""
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?template ?source ?label ?query ?layer ?templateIsBlank
WHERE {{
    graph ?g {{
        ?template a cga:PortalTemplate ;
            cga:sourceHolon ?source .
        OPTIONAL {{ ?template rdfs:label ?label }}
        OPTIONAL {{ ?template cga:constructQuery ?query }}
        OPTIONAL {{ ?template cga:sourceLayer ?layer }}
    }}
    {_declaring("?g", _template_statements("?template"), _TEMPLATE_SOURCE)}
    BIND(isBlank(?template) AS ?templateIsBlank)
}}
ORDER BY ?template
"""

FIND_PORTAL_TEMPLATES_SERVING = f"""
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?template ?source ?label ?query ?layer ?templateIsBlank
WHERE {{
    graph ?g {{
        ?template a cga:PortalTemplate ;
            cga:sourceHolon ?source .
        OPTIONAL {{ ?template rdfs:label ?label }}
        OPTIONAL {{ ?template cga:constructQuery ?query }}
        OPTIONAL {{ ?template cga:sourceLayer ?layer }}
        ?template cga:servesCapability ?capability .
    }}
    {_declaring("?g", _template_statements("?template"), _TEMPLATE_SOURCE)}
    BIND(isBlank(?template) AS ?templateIsBlank)
}}
ORDER BY ?template
"""

GET_PORTAL_TEMPLATE = f"""
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?source ?label ?query ?layer
WHERE {{
    graph ?g {{
        ?template a cga:PortalTemplate ;
            cga:sourceHolon ?source .
        OPTIONAL {{ ?template rdfs:label ?label }}
        OPTIONAL {{ ?template cga:constructQuery ?query }}
        OPTIONAL {{ ?template cga:sourceLayer ?layer }}
    }}
    {_declaring("?g", _template_statements("?template"), _TEMPLATE_SOURCE)}
}}
LIMIT 1
"""

IS_PORTAL_TEMPLATE = """
PREFIX cga: <urn:holonic:ontology:>

ASK { GRAPH ?g { ?template a cga:PortalTemplate } }
"""

IS_PORTAL = """
PREFIX cga: <urn:holonic:ontology:>

ASK { GRAPH ?g { ?portal cga:sourceHolon ?source ; cga:targetHolon ?target } }
"""

TEMPLATES_OFFERED_BY = """
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?template ?g
WHERE {
    GRAPH ?registry { ?holon cga:offersTemplate ?template }
    FILTER(isIRI(?template))
    GRAPH ?g { ?template ?p ?o }
}
"""

# ──────────────────────────────────────────────────────────────
# Portal traversal
#
# ?portal names a portal or a template.
# ──────────────────────────────────────────────────────────────

# Each query below binds ?portal to a portal or template and returns one row
# or more per graph that declares it, with ?inRegistry true for the registry.
# _portals._in_declaring_graphs keeps the registry's rows only when no other
# graph declares it, so the existence check runs in Python and the store
# reads the named graphs once.
_DECLARED_IN = f"""GRAPH ?declaredIn {{ {_specification_statements("?portal")("declaredIn")} }}
    {_not_a_data_layer("?declaredIn")}
    BIND(sameTerm(?declaredIn, ?registry) AS ?inRegistry)"""

DECLARING_GRAPHS = f"""
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?declaredIn ?inRegistry
WHERE {{
    {_DECLARED_IN}
}}
"""

# ?stated is true in a declaring graph that types the portal or template
# cga:SealedPortal or a subclass of it.
IS_SEALED_PORTAL = f"""
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?inRegistry ?stated
WHERE {{
    {_DECLARED_IN}
    OPTIONAL {{
        GRAPH ?declaredIn {{ ?portal a ?type }}
        {_subclass_of("?type", "cga:SealedPortal")}
        BIND(true AS ?stated)
    }}
}}
"""

# ?stated is true in a declaring graph that states a cga:isTraversable value
# other than the xsd:boolean true.
IS_CLOSED_PORTAL = f"""
PREFIX cga: <urn:holonic:ontology:>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT DISTINCT ?inRegistry ?stated
WHERE {{
    {_DECLARED_IN}
    OPTIONAL {{
        GRAPH ?declaredIn {{
            ?portal cga:isTraversable ?open .
            FILTER(!(
                isLiteral(?open) && datatype(?open) = xsd:boolean && STR(?open) IN ("true", "1")
            ))
        }}
        BIND(true AS ?stated)
    }}
}}
"""

# ?stated is true in a declaring graph that types the portal or template
# cga:IconPortal or a subclass of it.
IS_ICON_PORTAL = f"""
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?inRegistry ?stated
WHERE {{
    {_DECLARED_IN}
    OPTIONAL {{
        GRAPH ?declaredIn {{ ?portal a ?type }}
        {_subclass_of("?type", "cga:IconPortal")}
        BIND(true AS ?stated)
    }}
}}
"""

# Traversal runs the smallest ?query, the one PortalInfo.construct_query reports.
GET_PORTAL_QUERY = f"""
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?inRegistry ?query
WHERE {{
    {_DECLARED_IN}
    OPTIONAL {{ GRAPH ?declaredIn {{ ?portal cga:constructQuery ?query }} }}
}}
"""

GET_PORTAL_SOURCES = f"""
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?inRegistry ?source
WHERE {{
    {_DECLARED_IN}
    GRAPH ?declaredIn {{ ?portal cga:sourceHolon ?source }}
}}
"""

GET_PORTAL_SOURCE_LAYERS = f"""
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?inRegistry ?layer
WHERE {{
    {_DECLARED_IN}
    OPTIONAL {{
        GRAPH ?declaredIn {{ ?portal cga:sourceLayer ?layer }}
        FILTER(isIRI(?layer))
    }}
}}
"""

# ──────────────────────────────────────────────────────────────
# Holarchy structure
# ──────────────────────────────────────────────────────────────

HOLARCHY_TREE = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?holon ?label ?parent
WHERE {
    ?holon a cga:Holon .
    OPTIONAL { ?holon rdfs:label ?label }
    OPTIONAL { ?holon cga:memberOf ?parent }
}
ORDER BY ?label
"""

COMPUTE_DEPTH = """
PREFIX cga: <urn:holonic:ontology:>

SELECT ?holon (COUNT(?ancestor) AS ?depth)
WHERE {
    ?holon a cga:Holon .
    OPTIONAL { ?holon cga:memberOf+ ?ancestor }
}
GROUP BY ?holon
"""

# ──────────────────────────────────────────────────────────────
# Provenance recording (SPARQL UPDATE templates)
# ──────────────────────────────────────────────────────────────

RECORD_TRAVERSAL = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>

INSERT DATA {{
    GRAPH <{context_graph}> {{
        <{activity_iri}> a prov:Activity ;
            rdfs:label "{label}" ;
            prov:wasAssociatedWith <{agent_iri}> ;
            prov:qualifiedAssociation <{association_iri}> ;
            prov:used <{source_iri}> , <{specification_iri}> ;
            prov:generated <{target_iri}> ;
            prov:startedAtTime "{timestamp}"^^xsd:dateTime .

        <{association_iri}> a prov:Association ;
            prov:agent <{agent_iri}> ;
            prov:hadPlan <{specification_iri}> .

        <{target_iri}> prov:wasDerivedFrom <{source_iri}> .
    }}
}}
"""

# The specification a traversal activity followed: the prov:used value that
# declares cga:sourceHolon, whose domain is cga:TraversalSpecification. A
# registry holds no rdfs:subClassOf triples, so the property identifies a
# portal or template where its asserted type would not. Activities recorded
# before 0.9.0 name no specification and return no row.
TRAVERSAL_SPECIFICATION = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT ?specification ?target
WHERE {
    GRAPH ?g {
        ?activity a prov:Activity ;
            prov:used ?specification ;
            prov:generated ?target .
    }
    FILTER EXISTS { GRAPH ?declaredIn { ?specification cga:sourceHolon ?source } }
}
LIMIT 1
"""

# Every specification a traversal activity names, declared or not: the plan
# of its qualified association, and each prov:used value its target was not
# derived from while another used value is such a source. An activity
# recorded before 0.9.0 returns no row.
TRAVERSAL_NAMED_SPECIFICATIONS = """
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT DISTINCT ?specification
WHERE {
    GRAPH ?g {
        ?activity a prov:Activity ;
            prov:generated ?target .
        {
            ?activity prov:qualifiedAssociation ?association .
            ?association prov:hadPlan ?specification .
        } UNION {
            ?activity prov:used ?specification , ?source .
            ?target prov:wasDerivedFrom ?source .
            FILTER NOT EXISTS { ?target prov:wasDerivedFrom ?specification }
        }
    }
}
ORDER BY ?specification
"""

# A traversal activity's source holon and target. The activity also uses its
# specification (0.9.0), so the source is the used entity the target was
# derived from in the same graph, which is how COLLECT_TRAVERSALS pairs them.
# Rows with that derivation sort first; an activity without it still answers.
TRAVERSAL_ENDPOINTS = """
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT ?source ?target
WHERE {
    GRAPH ?g {
        ?activity a prov:Activity ;
            prov:used ?source ;
            prov:generated ?target .
        BIND(EXISTS { ?target prov:wasDerivedFrom ?source } AS ?derived)
    }
}
ORDER BY DESC(?derived)
LIMIT 1
"""

RECORD_VALIDATION = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>

INSERT DATA {{
    GRAPH <{context_graph}> {{
        <{activity_iri}> a prov:Activity ;
            rdfs:label "Membrane validation" ;
            prov:wasAssociatedWith <{agent_iri}> ;
            prov:used <{holon_iri}> ;
            cga:membraneHealth <{health_iri}> ;
            prov:endedAtTime "{timestamp}"^^xsd:dateTime .
    }}
}}
"""

# Read the persisted incremental-traversal hash. Bound variables (``?context``,
# ``?target``) go through the ``**bindings`` chokepoint, so this is a constant
# template (P1 cache-hit) with no store-derived IRIs spliced into text (S3).
GET_PROJECTION_HASH = """
PREFIX cga: <urn:holonic:ontology:>
SELECT ?hash WHERE {
    GRAPH ?context {
        ?target cga:lastProjectionHash ?hash .
    }
}
"""

# Replace the persisted hash in one DELETE/INSERT WHERE (collapses the prior
# read + DELETE WHERE + parse_into three-op sequence, closing the read-then-act
# window on the hash triple). SPARQL UPDATE cannot pre-bind, so this is
# ``.format()``-templated; the caller validates both IRIs and ``proj_hash`` is a
# sha256 hex digest (no injection surface).
SET_PROJECTION_HASH = """
PREFIX cga: <urn:holonic:ontology:>
DELETE {{ GRAPH <{context_graph}> {{ <{target_iri}> cga:lastProjectionHash ?old . }} }}
INSERT {{ GRAPH <{context_graph}> {{ <{target_iri}> cga:lastProjectionHash "{proj_hash}" . }} }}
WHERE {{
    OPTIONAL {{ GRAPH <{context_graph}> {{ <{target_iri}> cga:lastProjectionHash ?old . }} }}
}}
"""

# ──────────────────────────────────────────────────────────────
# Provenance collection (SPARQL SELECT)
# ──────────────────────────────────────────────────────────────

COLLECT_TRAVERSALS = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?activity ?label ?agent ?source ?target ?timestamp
WHERE {
    GRAPH ?g {
        ?activity a prov:Activity ;
            prov:used      ?source ;
            prov:generated ?target .
        OPTIONAL { ?activity rdfs:label             ?label }
        OPTIONAL { ?activity prov:wasAssociatedWith ?agent }
        OPTIONAL { ?activity prov:startedAtTime     ?timestamp }
    }
    FILTER EXISTS {
        GRAPH ?g { ?target prov:wasDerivedFrom ?source }
    }
}
ORDER BY ?timestamp
"""

COLLECT_VALIDATIONS = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?activity ?holon ?health ?agent ?timestamp
WHERE {
    GRAPH ?g {
        ?activity a prov:Activity ;
            prov:used          ?holon ;
            cga:membraneHealth ?health .
        OPTIONAL { ?activity prov:wasAssociatedWith ?agent }
        OPTIONAL { ?activity prov:endedAtTime       ?timestamp }
    }
}
ORDER BY ?timestamp
"""

COLLECT_DERIVATION_CHAIN = """
PREFIX prov: <http://www.w3.org/ns/prov#>

SELECT ?derived ?source
WHERE {
    GRAPH ?g {
        ?derived prov:wasDerivedFrom ?source .
    }
}
"""

# ──────────────────────────────────────────────────────────────
# Holon listing for browser/list views (0.3.1)
#
# Lighter than LIST_HOLONS -- returns the optional "registry" facets
# (member_of, classification) in one query so callers don't N+1
# the layer-graph queries when they only need a summary.
# ──────────────────────────────────────────────────────────────

COLLECT_HOLONS = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?holon ?label ?member_of ?classification ?kind
WHERE {
    GRAPH ?g {
        ?holon a cga:Holon .
        OPTIONAL { ?holon rdfs:label        ?label }
        OPTIONAL { ?holon cga:memberOf      ?member_of }
        OPTIONAL { ?holon cga:dataClassification ?classification }
        OPTIONAL {
            ?holon a ?kind .
            FILTER(?kind != cga:Holon)
        }
    }
}
ORDER BY ?label
"""

# ──────────────────────────────────────────────────────────────
# Interior class instance counts (0.3.1)
#
# Bind ?g via VALUES to scope the query to a holon's interior
# graph IRIs. Using VALUES rather than concatenating keeps the
# template parsable by static SPARQL validators.
# ──────────────────────────────────────────────────────────────

COUNT_INTERIOR_CLASSES_TEMPLATE = """
SELECT ?class (COUNT(DISTINCT ?subject) AS ?cnt)
WHERE {{
    VALUES ?g {{ {graph_values} }}
    GRAPH ?g {{
        ?subject a ?class .
    }}
}}
GROUP BY ?class
ORDER BY DESC(?cnt)
"""

COUNT_INTERIOR_TRIPLES_TEMPLATE = """
SELECT (COUNT(*) AS ?cnt)
WHERE {{
    VALUES ?g {{ {graph_values} }}
    GRAPH ?g {{ ?s ?p ?o }}
}}
"""

# ──────────────────────────────────────────────────────────────
# Portal traversal history scoped to one portal (0.3.1)
#
# The current RECORD_TRAVERSAL template does not write a structured
# triple linking the activity back to the portal IRI; the portal IRI
# only appears inside the rdfs:label string. Until that changes,
# scope by (source, target) pair -- correct in the common case where
# at most one portal exists per ordered pair.
# ──────────────────────────────────────────────────────────────

PORTAL_TRAVERSAL_HISTORY_TEMPLATE = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?activity ?label ?agent ?timestamp
WHERE {{
    GRAPH ?g {{
        ?activity a prov:Activity ;
            prov:used      <{source_iri}> ;
            prov:generated <{target_iri}> .
        OPTIONAL {{ ?activity rdfs:label             ?label }}
        OPTIONAL {{ ?activity prov:wasAssociatedWith ?agent }}
        OPTIONAL {{ ?activity prov:startedAtTime     ?timestamp }}
    }}
}}
ORDER BY DESC(?timestamp)
LIMIT {limit}
"""

# ══════════════════════════════════════════════════════════════
# 0.3.3 -- GRAPH-LEVEL METADATA TEMPLATES
#
# All templates read from and write to the registry graph
# (urn:holarchy:registry by default; configurable via
# HolonicDataset(registry_iri=...)). Substitution is done
# with str.format(registry_iri=..., graph_iri=..., ...).
# See docs/DECISIONS.md § 0.3.3 for the design rationale.
# ══════════════════════════════════════════════════════════════

COUNT_GRAPH_TRIPLES_TEMPLATE = """
SELECT (COUNT(*) AS ?n)
WHERE {{
    GRAPH <{graph_iri}> {{ ?s ?p ?o }}
}}
"""

COUNT_GRAPH_TYPES_TEMPLATE = """
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>

SELECT ?class (COUNT(?s) AS ?n)
WHERE {{
    GRAPH <{graph_iri}> {{ ?s rdf:type ?class }}
}}
GROUP BY ?class
ORDER BY DESC(?n)
"""

# NOTE: the former CLEAR_GRAPH_METADATA_TEMPLATE / CLEAR_HOLON_METADATA_TEMPLATE
# pair was retired in 0.8.0 (audit P2). MetadataRefresher now issues a single
# DELETE/INSERT/WHERE per refresh instead of a separate clear-then-insert, so
# the standalone clear templates no longer have a caller.

READ_GRAPH_METADATA_TEMPLATE = """
PREFIX cga: <urn:holonic:ontology:>

SELECT ?triple_count ?last_modified
WHERE {{
    GRAPH <{registry_iri}> {{
        OPTIONAL {{ <{graph_iri}> cga:tripleCount ?triple_count }}
        OPTIONAL {{ <{graph_iri}> cga:lastModified ?last_modified }}
    }}
}}
"""

READ_GRAPH_CLASS_INVENTORY_TEMPLATE = """
PREFIX cga: <urn:holonic:ontology:>

SELECT ?class ?n ?refreshed_at
WHERE {{
    GRAPH <{registry_iri}> {{
        ?inv a cga:ClassInstanceCount ;
             cga:inGraph <{graph_iri}> ;
             cga:class ?class ;
             cga:count ?n .
        OPTIONAL {{ ?inv cga:refreshedAt ?refreshed_at }}
    }}
}}
ORDER BY DESC(?n)
"""

LIST_HOLON_LAYER_GRAPHS_TEMPLATE = """
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?graph
WHERE {{
    GRAPH ?g {{
        <{holon_iri}> ?pred ?graph .
        FILTER(?pred IN (cga:hasInterior, cga:hasBoundary,
                          cga:hasProjection, cga:hasContext,
                          cga:hasLayer))
    }}
}}
"""

LIST_HOLON_INTERIOR_GRAPHS_TEMPLATE = """
PREFIX cga: <urn:holonic:ontology:>

SELECT ?graph
WHERE {{
    GRAPH ?g {{
        <{holon_iri}> cga:hasInterior ?graph .
    }}
}}
"""

# ══════════════════════════════════════════════════════════════
# 0.3.4 -- TYPED GRAPHS AND SCOPE RESOLUTION
#
# Templates write graph-category typing into the registry and walk
# the holarchy for scoped discovery. See docs/DECISIONS.md § 0.3.4.
# ══════════════════════════════════════════════════════════════

TYPE_GRAPH_TEMPLATE = """
PREFIX cga: <urn:holonic:ontology:>

INSERT DATA {{
    GRAPH <{registry_iri}> {{
        <{graph_iri}> a cga:HolonicGraph ;
            cga:graphRole cga:{role} .
    }}
}}
"""

QUERY_GRAPH_TYPE_TEMPLATE = """
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?role
WHERE {{
    GRAPH <{registry_iri}> {{
        <{graph_iri}> cga:graphRole ?role .
    }}
}}
"""

LIST_UNTYPED_LAYER_GRAPHS_TEMPLATE = """
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?graph ?role
WHERE {{
    GRAPH ?g1 {{
        ?holon ?pred ?graph .
        FILTER(?pred IN (cga:hasInterior, cga:hasBoundary,
                          cga:hasProjection, cga:hasContext))
        BIND(
            IF(?pred = cga:hasInterior,   cga:InteriorRole,
            IF(?pred = cga:hasBoundary,   cga:BoundaryRole,
            IF(?pred = cga:hasProjection, cga:ProjectionRole,
            IF(?pred = cga:hasContext,    cga:ContextRole, ?pred))))
            AS ?role
        )
    }}
    FILTER NOT EXISTS {{
        GRAPH <{registry_iri}> {{
            ?graph cga:graphRole ?existing_role .
        }}
    }}
}}
"""

# ── Scope resolution ──
#
# The resolver issues one BFS query per hop. At each hop, it asks
# the backend for the neighbors of the current frontier. Portal
# traversal is directional: "network" follows source->target edges
# outbound, then inbound; "reverse-network" follows only inbound;
# "containment" walks the cga:memberOf chain.

# These walk templates take the BFS frontier IRI as a **bound variable**
# (``?from_holon``), not a spliced ``<{from_holon}>`` -- the frontier is a
# store-derived neighbour IRI from the previous hop, so binding it (rather
# than re-interpolating result-row text) is what closes the second-order
# injection path (S3). As constant strings they also hit the prepared-query
# cache (P1). Callers pass ``from_holon=_bind_iri(iri)`` and ``registry``.

_OUTBOUND = "?portal cga:sourceHolon ?from_holon ; cga:targetHolon ?neighbor ."
_INBOUND = "?portal cga:targetHolon ?from_holon ; cga:sourceHolon ?neighbor ."

WALK_OUTBOUND_PORTAL_NEIGHBORS_TEMPLATE = f"""
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?neighbor
WHERE {{
    GRAPH ?g {{
        ?portal cga:sourceHolon ?from_holon ;
                cga:targetHolon ?neighbor .
    }}
    {_declaring("?g", _portal_statements("?portal"), _OUTBOUND)}
    FILTER NOT EXISTS {{ GRAPH ?templateIn {{ ?portal a cga:PortalTemplate }} }}
}}
ORDER BY ?neighbor
"""

WALK_INBOUND_PORTAL_NEIGHBORS_TEMPLATE = f"""
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?neighbor
WHERE {{
    GRAPH ?g {{
        ?portal cga:targetHolon ?from_holon ;
                cga:sourceHolon ?neighbor .
    }}
    {_declaring("?g", _portal_statements("?portal"), _INBOUND)}
    FILTER NOT EXISTS {{ GRAPH ?templateIn {{ ?portal a cga:PortalTemplate }} }}
}}
ORDER BY ?neighbor
"""

WALK_MEMBER_OF_NEIGHBORS_TEMPLATE = """
PREFIX cga: <urn:holonic:ontology:>

SELECT DISTINCT ?neighbor
WHERE {
    GRAPH ?g {
        { ?from_holon cga:memberOf ?neighbor }
        UNION
        { ?neighbor cga:memberOf ?from_holon }
    }
}
ORDER BY ?neighbor
"""

# ── Predicate templates ──
#
# The holon under test (``?holon``), its registry graph (``?registry``)
# and the wanted class (``?want_class``) are all bound variables, not
# spliced text: the holon IRI is store-derived at walk time, so binding it
# closes the second-order injection path (S3). Callers pass
# ``holon=_bind_iri(iri)``, ``registry=_bind_iri(...)``,
# ``want_class=_bind_iri(...)``.

ASK_HAS_CLASS_IN_INTERIOR_TEMPLATE = """
PREFIX cga: <urn:holonic:ontology:>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>

ASK WHERE {
    {
        GRAPH ?registry {
            ?inv a cga:ClassInstanceCount ;
                 cga:inGraph ?g ;
                 cga:class ?want_class ;
                 cga:count ?n .
            FILTER(?n > 0)
        }
        GRAPH ?reg {
            ?holon cga:hasInterior ?g .
        }
    }
    UNION
    {
        # Fallback when the registry has not materialized class
        # inventory for this graph yet: query the interior directly.
        GRAPH ?reg {
            ?holon cga:hasInterior ?g .
        }
        GRAPH ?g {
            ?s rdf:type ?want_class .
        }
    }
}
"""

# ══════════════════════════════════════════════════════════════
# 0.3.5 -- PROJECTION PIPELINE TEMPLATES
# ══════════════════════════════════════════════════════════════

LIST_PIPELINES_FOR_HOLON_TEMPLATE = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?spec ?name ?description (COUNT(?step) AS ?step_count)
WHERE {{
    GRAPH <{registry_iri}> {{
        <{holon_iri}> cga:hasPipeline ?spec .
        ?spec rdfs:label ?name .
        OPTIONAL {{ ?spec rdfs:comment ?description }}
        OPTIONAL {{
            ?spec cga:hasStep ?list .
            ?list rdf:rest*/rdf:first ?step .
        }}
    }}
}}
GROUP BY ?spec ?name ?description
ORDER BY ?name
"""

READ_PIPELINE_DETAIL_TEMPLATE = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?name ?description
WHERE {{
    GRAPH <{registry_iri}> {{
        <{spec_iri}> a cga:ProjectionPipelineSpec ;
            rdfs:label ?name .
        OPTIONAL {{ <{spec_iri}> rdfs:comment ?description }}
    }}
}}
"""

PIPELINE_STEPS_TEMPLATE = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>

SELECT ?step ?step_name ?transform_name ?construct_query
WHERE {{
    GRAPH <{registry_iri}> {{
        <{spec_iri}> cga:hasStep ?list .
        ?list rdf:rest*/rdf:first ?step .
        OPTIONAL {{ ?step cga:stepName        ?step_name }}
        OPTIONAL {{ ?step cga:transformName   ?transform_name }}
        OPTIONAL {{ ?step cga:constructQuery  ?construct_query }}
    }}
}}
"""

# Note: the SELECT order above intentionally relies on the rdf:List
# structure for ordering. We reconstruct the canonical order in
# Python by walking the list explicitly to avoid SPARQL ORDER BY
# ambiguity.

WALK_PIPELINE_LIST_TEMPLATE = """
PREFIX cga: <urn:holonic:ontology:>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>

SELECT ?head
WHERE {{
    GRAPH <{registry_iri}> {{
        <{spec_iri}> cga:hasStep ?head .
    }}
}}
"""
