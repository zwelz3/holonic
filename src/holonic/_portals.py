"""Portal registry: declaration, mutation, and discovery (0.8.0).

Extracted from :class:`holonic.client.HolonicDataset` as part of the
0.8.0 god-class decomposition (AR1/CQ1). This module owns the portal
lifecycle -- declaring a portal (with its CONSTRUCT body, source/target
endpoints, and type terms), updating and removing it, and the discovery
surface over the registry: portals leaving or entering a holon, lookup
by IRI, and shortest-path search across the portal graph.

Traversal is deliberately *not* here. This module answers "which
portals exist and where do they point"; :mod:`holonic._traversal`
answers "what happens when one is crossed".

The registry holds a back-reference to its owning ``HolonicDataset``
(``self._ds``) rather than a bare backend, because portal writes reach
into the facade's metadata-refresh machinery (``_maybe_refresh``).
This mirrors :class:`holonic._pipelines.PipelineManager` and
:class:`holonic._console.ConsoleReads`.

``HolonicDataset`` keeps thin delegating wrappers for every public
method here, so the public API is unchanged.

.. versionadded:: 0.8.0
"""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Collection, Iterable
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import XSD

from holonic import sparql as Q

# Module-level rather than deferred like the other client helpers: this is a
# default argument value in update_portal, so it is evaluated when the class
# body executes. It must also be the *same* object the facade's wrapper
# forwards, because "was this argument passed?" is an identity check.
from holonic.client import _SENTINEL  # noqa: E402
from holonic.model import PortalInfo, PortalTemplateInfo

if TYPE_CHECKING:
    from holonic.client import HolonicDataset

log = logging.getLogger(__name__)


def _split_prefixes(extra_ttl: str | None) -> tuple[str, str]:
    """Split caller Turtle into its ``@prefix`` lines and the remaining body.

    The prefix lines go at the top of the combined block, because Turtle
    requires a prefix declaration before any triple that uses it.
    """
    prefixes = ""
    body = ""
    for line in (extra_ttl or "").splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("@prefix") and stripped.endswith("."):
            prefixes += line + "\n"
        else:
            body += line + "\n"
    return prefixes, body


def _capability_iris(capabilities: Iterable[str]) -> list[str]:
    """Return ``capabilities`` as a list of IRIs safe to write as Turtle.

    Raises:
        TypeError: If ``capabilities`` is a single string.
        ValueError: If a value is an rdflib ``Literal`` or ``BNode``, or an
            unsafe IRI.
    """
    from holonic.client import _validate_iri

    if isinstance(capabilities, str):
        raise TypeError("capabilities takes an iterable of IRIs, not a single string")
    iris = list(capabilities)
    for capability in iris:
        if isinstance(capability, Literal | BNode):
            raise ValueError(
                f"capabilities must hold IRIs, not the {type(capability).__name__} {capability!r}"
            )
        _validate_iri(capability, "capabilities")
    return iris


def _refuse_non_iri_capabilities(written: Graph) -> None:
    """Raise ``ValueError`` if ``written`` states ``cga:servesCapability`` with a non-IRI value."""
    from holonic.client import CGA

    for subject, value in written.subject_objects(CGA.servesCapability):
        if not isinstance(value, URIRef):
            raise ValueError(
                f"cga:servesCapability of <{subject}> must be an IRI, not {value.n3()}"
            )


def _refuse_non_boolean_traversability(written: Graph) -> None:
    """Raise ``ValueError`` if ``written`` states a non-``xsd:boolean`` ``cga:isTraversable``.

    A value is an ``xsd:boolean`` when it is a literal of that datatype
    whose lexical form is valid for it, as ``sh:datatype`` requires.
    """
    from holonic.client import CGA

    for subject, value in written.subject_objects(CGA.isTraversable):
        if isinstance(value, Literal) and value.datatype == XSD.boolean:
            if not value.ill_typed:
                continue
            # rdflib has already rewritten the ill-typed lexical form.
            stated = "a literal typed xsd:boolean whose lexical form is not valid for it"
        else:
            stated = value.n3()
        raise ValueError(
            f"cga:isTraversable of {subject.n3()} must be an xsd:boolean, not {stated}; "
            "write false or true"
        )


def _stated_endpoints(
    written: Graph, own_iri: str, own_endpoints: dict[URIRef, URIRef] | None
) -> list[tuple[URIRef, URIRef, URIRef]]:
    """Return each endpoint that ``written`` states for a subject IRI other than ``own_iri``.

    An endpoint is a ``cga:sourceHolon`` or ``cga:targetHolon`` value,
    returned with its subject and predicate. ``own_endpoints`` maps each
    endpoint predicate to the one value ``written`` may state for
    ``own_iri``, or is None to leave ``own_iri`` unchecked.

    Raises:
        ValueError: If ``written`` states for ``own_iri`` a value other
            than ``own_endpoints`` gives, or for another subject more
            than one value of an endpoint predicate or a value that is
            not an IRI.
    """
    from holonic.client import CGA

    own = URIRef(own_iri)
    stated = []
    for predicate in (CGA.sourceHolon, CGA.targetHolon):
        for subject in set(written.subjects(predicate)):
            values = set(written.objects(subject, predicate))
            if subject == own:
                others = set() if own_endpoints is None else values - {own_endpoints[predicate]}
                if others:
                    raise ValueError(
                        f"extra_ttl states {predicate.n3()} {min(others, key=str).n3()} for "
                        f"{own_iri}, which add_portal declares between the holons passed"
                    )
                continue
            if len(values) > 1:
                raise ValueError(
                    f"extra_ttl states more than one {predicate.n3()} of {subject.n3()}"
                )
            (value,) = values
            if not isinstance(value, URIRef):
                raise ValueError(
                    f"{predicate.n3()} of {subject.n3()} must be an IRI, not {value.n3()}"
                )
            if isinstance(subject, URIRef):
                stated.append((subject, predicate, value))
    return stated


def _paged(query: str, limit: int | None, offset: int | None) -> str:
    """Put LIMIT and OFFSET where ``query`` marks ``#PAGE``."""
    page = ""
    if limit is not None:
        page += f"LIMIT {int(limit)} "
    if offset is not None:
        page += f"OFFSET {int(offset)}"
    return query.replace("#PAGE", page)


_CGA_PORTAL = "urn:holonic:ontology:Portal"


def _portal_type(types: set[str], portal_classes: Collection[str]) -> str | None:
    """Return the smallest of ``types`` in ``portal_classes``, else the smallest of ``types``.

    ``cga:Portal`` is never returned, so a portal typed only ``cga:Portal``
    gets None.
    """
    specific = types - {_CGA_PORTAL}
    return min(specific.intersection(portal_classes) or specific, default=None)


def _types_to_classify(rows: Iterable[dict[str, Any]]) -> set[str]:
    """Return the types of every portal that rows type with more than one class.

    ``cga:Portal`` is left out, since :func:`_portal_type` never returns it.
    """
    types: dict[str, set[str]] = {}
    for r in rows:
        if r.get("portalType") is not None and str(r["portalType"]) != _CGA_PORTAL:
            types.setdefault(str(r["portal"]), set()).add(str(r["portalType"]))
    return set().union(*(found for found in types.values() if len(found) > 1))


def _is_blank(row: dict, variable: str = "portal") -> bool:
    """Return True if the row's ``{variable}IsBlank`` is true.

    ``RdflibBackend`` returns the value as ``True`` and ``FusekiBackend``
    as ``"true"``.
    """
    return row.get(f"{variable}IsBlank") in (True, "true")


def _in_registry(row: dict) -> bool:
    """Return True if the row's ``inRegistry`` is true.

    ``RdflibBackend`` returns the value as ``True`` and ``FusekiBackend``
    as ``"true"``.
    """
    return row.get("inRegistry") in (True, "true")


def _declared(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return ``rows`` without the registry's rows of each portal that another graph declares.

    A row comes from the registry when its ``inRegistry`` is true. Rows
    without ``inRegistry`` are kept.
    """
    rows = list(rows)
    elsewhere = {(_is_blank(r), str(r["portal"])) for r in rows if not _in_registry(r)}
    return [
        r for r in rows if not (_in_registry(r) and (_is_blank(r), str(r["portal"])) in elsewhere)
    ]


def _in_declaring_graphs(rows: Iterable[dict[str, Any]], column: str) -> list[Any]:
    """Return the bound ``column`` values of the rows from graphs that declare
    a portal or template.

    ``rows`` answer one query about one portal or template, with a row or
    more per graph that declares it and ``inRegistry`` true for the
    registry's. The registry's rows count only when no other graph's row is
    among them.
    """
    rows = list(rows)
    declaring = [r for r in rows if not _in_registry(r)] or rows
    return [r[column] for r in declaring if r.get(column) is not None]


def _declared_only_in_the_registry(rows: Iterable[dict[str, Any]]) -> set[str]:
    """Return the IRIs of the portals whose rows all come from the registry.

    ``rows`` hold every declaration of each portal they name, as
    ``Q.ALL_PORTALS`` returns them, or only rows from graphs that declare
    it, as the discovery queries return them.
    """
    rows = [r for r in rows if not _is_blank(r)]
    elsewhere = {str(r["portal"]) for r in rows if not _in_registry(r)}
    return {str(r["portal"]) for r in rows if _in_registry(r)} - elsewhere


def _portal_infos(
    rows: Iterable[dict[str, Any]],
    *,
    source_iri: str | None = None,
    target_iri: str | None = None,
    portal_classes: Collection[str] = frozenset(),
) -> list[PortalInfo]:
    """Fold discovery rows into one ``PortalInfo`` per portal, source, and target.

    A row binds ``source`` unless ``source_iri`` is given, and ``target``
    unless ``target_iri`` is given. Where rows bind several values,
    ``label`` and ``construct_query`` take the smallest, ``portal_type``
    takes :func:`_portal_type` of them and ``portal_classes``, and
    ``capabilities`` holds all ``served`` values, sorted. The list is
    sorted by portal IRI, then source IRI, then target IRI, with every
    blank-node portal after every IRI portal. A blank-node portal is kept
    apart from an IRI spelled the same and has ``is_traversable`` False;
    every other portal has True.
    """
    edges: dict[tuple[bool, str, str, str], dict[str, set[str]]] = {}
    for r in rows:
        edge = (
            _is_blank(r),
            str(r["portal"]),
            source_iri or str(r["source"]),
            target_iri or str(r["target"]),
        )
        values = edges.setdefault(edge, {k: set() for k in ("label", "query", "type", "served")})
        for key, column in (
            ("label", "label"),
            ("query", "query"),
            ("type", "portalType"),
            ("served", "served"),
        ):
            if r.get(column) is not None:
                values[key].add(str(r[column]))
    return [
        PortalInfo(
            iri=portal,
            source_iri=source,
            target_iri=target,
            label=min(values["label"], default=None),
            construct_query=min(values["query"], default=None),
            portal_type=_portal_type(values["type"], portal_classes),
            capabilities=tuple(sorted(values["served"])),
            is_traversable=not blank,
        )
        for (blank, portal, source, target), values in sorted(edges.items())
    ]


# Above this many portals, a call reads ``Q.BLOCKED_PORTALS`` rather than
# listing them in ``Q.BLOCKED_AMONG_TEMPLATE`` (D-0.9.0-9).
_MAX_LISTED_PORTALS = 10


def _names_an_iri(row: dict) -> bool:
    """Return True if the row's ``portal`` is an IRI that a query can name.

    It is not one when the row's ``portal`` is a blank node
    (:func:`_is_blank`), or when :func:`holonic.client.validate_iri`
    rejects it.
    """
    from holonic.client import _is_safe_iri

    return not _is_blank(row) and _is_safe_iri(str(row["portal"]))


def _nameable(portal: PortalInfo) -> bool:
    """Return True if a query can name ``portal``, as :func:`_portal_infos` folded it.

    It is not one when the fold marked it not traversable, as a blank
    node, or when :func:`holonic.client.validate_iri` rejects its IRI.
    """
    from holonic.client import _is_safe_iri

    return portal.is_traversable and _is_safe_iri(portal.iri)


def _edge(portal: PortalInfo) -> tuple[bool, str, str, str]:
    """Return the key :func:`_portal_infos` folds ``portal`` under."""
    return (not portal.is_traversable, portal.iri, portal.source_iri, portal.target_iri)


def _shortest_path(
    portals: Iterable[PortalInfo], source_iri: str, target_iri: str
) -> list[PortalInfo] | None:
    """Return the fewest ``portals`` leading from ``source_iri`` to ``target_iri``, or None.

    Of several such paths, the one breadth-first search over ``portals``
    in the given order reaches first.
    """
    adj: dict[str, list[PortalInfo]] = {}
    for portal in portals:
        adj.setdefault(portal.source_iri, []).append(portal)
    queue: deque[tuple[str, list[PortalInfo]]] = deque([(source_iri, [])])
    visited = {source_iri}
    while queue:
        current, path = queue.popleft()
        for portal in adj.get(current, []):
            new_path = path + [portal]
            if portal.target_iri == target_iri:
                return new_path
            if portal.target_iri not in visited:
                visited.add(portal.target_iri)
                queue.append((portal.target_iri, new_path))
    return None


def _template_info(template_iri: str, row: dict) -> PortalTemplateInfo:
    return PortalTemplateInfo(
        iri=template_iri,
        source_iri=row["source"],
        label=row.get("label"),
        construct_query=row.get("query"),
        source_layer=row.get("layer"),
    )


class PortalRegistry:
    """See module docstring. Reached via ``ds._portals``."""

    def __init__(self, ds: HolonicDataset):
        self._ds = ds

    def _refuse_the_registry(self, graph_iri: str, specification: str) -> None:
        """Raise ``ValueError`` if ``graph_iri`` names the registry graph.

        ``specification`` names what the caller declares, for the message.
        """
        # Either IRI may be an rdflib URIRef or Literal, which never equals a str.
        if str(graph_iri) == str(self._ds.registry_iri):
            raise ValueError(
                f"{graph_iri} is the registry graph, which holds each {specification}'s "
                f"mirror; declare the {specification} in another graph"
            )

    def _refuse_another_pair(self, endpoints: Iterable[tuple[URIRef, URIRef, URIRef]]) -> None:
        """Raise ``ValueError`` if a graph declares a subject with another endpoint than given.

        Each item is a subject, ``cga:sourceHolon`` or ``cga:targetHolon``,
        and the endpoint about to be written for it.
        """
        from holonic.client import _bind_iri

        for subject, predicate, value in endpoints:
            if self._ds.backend.ask(
                Q.DECLARED_WITH_ANOTHER_ENDPOINT,
                portal=_bind_iri(str(subject), "extra_ttl"),
                endpoint=predicate,
                value=_bind_iri(str(value), "extra_ttl"),
            ):
                raise ValueError(
                    f"Portal {subject} is already declared with another source or target; "
                    "remove it before declaring it between other holons"
                )

    def add_portal(
        self,
        portal_iri: str,
        source_iri: str,
        target_iri: str,
        construct_query: str | None = None,
        *,
        portal_type: str = "cga:TransformPortal",
        capabilities: Iterable[str] = (),
        extra_ttl: str | None = None,
        label: str | None = None,
        graph_iri: str | None = None,
    ) -> str:
        """Register a portal in the source holon's boundary graph.

        The portal definition IS RDF in the boundary named graph.
        Discovery uses SPARQL, not Python lookups.

        Parameters
        ----------
        portal_iri :
            IRI for the portal resource.
        source_iri :
            IRI of the source holon.
        target_iri :
            IRI of the target holon.
        construct_query :
            Optional SPARQL CONSTRUCT query that produces the target
            interior from the source. Omit for portal subtypes that do
            not carry a SPARQL transformation (e.g. ``cga:IconPortal``,
            ``cga:SealedPortal``, or downstream subclasses whose
            transformation is specified by a different predicate).
        portal_type :
            RDF type for the portal. Defaults to ``"cga:TransformPortal"``.
            Accepts a prefixed name (``"cga:SealedPortal"``,
            ``"ext:NeuralPortal"``) or a full IRI. The caller is
            responsible for ensuring the type resolves to a declared
            class.
        capabilities :
            Capability IRIs the portal serves, each written as
            ``cga:servesCapability``.
        extra_ttl :
            Additional Turtle triples appended verbatim to the portal
            block before parsing. Useful for portal subclasses that
            carry extra predicates. Applied to both the boundary graph
            and the registry mirror. The string should NOT include
            ``@prefix`` declarations -- the method prepends the
            standard prefix block.
        label :
            Human-readable label. Defaults to "<source> -> <target>".
        graph_iri :
            Explicit boundary graph IRI, other than the registry
            graph's. Defaults to ``"<source_iri>/boundary"``.

        Returns:
        -------
        str
            The portal's IRI (same as the input, returned for chaining).

        Raises:
        ------
        TypeError
            If ``capabilities`` is a single string.
        ValueError
            If an IRI is unsafe, ``graph_iri`` or its default is the
            registry graph's IRI, any graph types ``portal_iri``
            ``cga:PortalTemplate``, a capability is an rdflib ``Literal``
            or ``BNode``, ``extra_ttl`` states ``cga:servesCapability``
            with a literal or blank node, ``extra_ttl`` or a graph
            already declares ``portal_iri`` with a ``cga:sourceHolon``
            other than ``source_iri`` or a ``cga:targetHolon`` other than
            ``target_iri``, ``extra_ttl`` states for another subject more
            than one ``cga:sourceHolon`` or ``cga:targetHolon`` or one
            that is not an IRI, or a graph already declares a subject IRI
            of ``extra_ttl`` with a ``cga:sourceHolon`` or
            ``cga:targetHolon`` other than ``extra_ttl`` states, or
            ``extra_ttl`` states ``cga:isTraversable`` with a value that is
            not a valid ``xsd:boolean``, such as ``"false"`` or ``0``.
            Nothing is written.

        A portal already declared between the same two holons gains the
        triples of the new declaration beside its existing ones.

        .. versionchanged:: 0.9.0
           Added ``capabilities``. Refuses a ``cga:servesCapability``
           value that is not an IRI, a portal IRI already declared
           between other holons, a second pair that ``extra_ttl`` states
           for any subject, an IRI declared as a portal template, the
           registry graph as ``graph_iri`` or as the
           ``<source_iri>/boundary`` default when ``graph_iri`` is
           omitted, and a ``cga:isTraversable`` value in ``extra_ttl``
           that is not an ``xsd:boolean``.

        Examples:
        --------
        Minimal TransformPortal with CONSTRUCT (the 0.3.x/0.4.0 form,
        unchanged)::

            ds.add_portal(
                "urn:portal:a-to-b",
                source_iri="urn:holon:a",
                target_iri="urn:holon:b",
                construct_query="CONSTRUCT { ?s ?p ?o } WHERE { GRAPH ?g { ?s ?p ?o } }",
            )

        SealedPortal with no CONSTRUCT query::

            ds.add_portal(
                "urn:portal:sealed",
                source_iri="urn:holon:a",
                target_iri="urn:holon:b",
                portal_type="cga:SealedPortal",
            )

        Downstream portal subclass carrying extra predicates::

            ds.add_portal(
                "urn:portal:neural",
                source_iri="urn:holon:a",
                target_iri="urn:holon:b",
                portal_type="ext:NeuralPortal",
                extra_ttl='''
                    @prefix ext: <urn:ext:> .
                    <urn:portal:neural> ext:transformRef <urn:model:v1> ;
                        ext:portalWeight 0.87 .
                ''',
            )
        """
        from holonic.client import CGA, _bind_iri, _escape_ttl, _type_term, _validate_iri

        _validate_iri(portal_iri, "portal_iri")
        _validate_iri(source_iri, "source_iri")
        _validate_iri(target_iri, "target_iri")
        capability_iris = _capability_iris(capabilities)
        if graph_iri:
            _validate_iri(graph_iri, "graph_iri")
        graph_iri = graph_iri or f"{source_iri}/boundary"
        self._refuse_the_registry(graph_iri, "portal")
        if self._ds.backend.ask(Q.IS_PORTAL_TEMPLATE, template=_bind_iri(portal_iri, "portal_iri")):
            raise ValueError(
                f"{portal_iri} is already declared as a portal template; a portal "
                "cannot reuse a portal template's IRI"
            )
        # TODO to_pithy_id
        lbl = label or f"{source_iri} -> {target_iri}"

        extra_prefixes, extra_body = _split_prefixes(extra_ttl)

        ttl = f"""
            @prefix cga:  <urn:holonic:ontology:> .
            @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
            {extra_prefixes}
            <{portal_iri}> a {_type_term(portal_type, "portal_type")} ;
                cga:sourceHolon <{source_iri}> ;
                cga:targetHolon <{target_iri}> ;
                rdfs:label "{_escape_ttl(lbl)}\""""
        if construct_query is not None:
            escaped_query = construct_query.replace("\\", "\\\\").replace('"', '\\"')
            ttl += f' ;\n                cga:constructQuery """{escaped_query}"""'
        for capability in capability_iris:
            ttl += f" ;\n                cga:servesCapability <{capability}>"
        ttl += " .\n"

        if extra_body.strip():
            ttl += extra_body + "\n"
        written = Graph().parse(data=ttl, format="turtle")
        _refuse_non_iri_capabilities(written)
        _refuse_non_boolean_traversability(written)
        endpoints = {CGA.sourceHolon: URIRef(source_iri), CGA.targetHolon: URIRef(target_iri)}
        self._refuse_another_pair(
            [(URIRef(portal_iri), predicate, value) for predicate, value in endpoints.items()]
            + _stated_endpoints(written, portal_iri, endpoints)
        )

        self._ds.backend.parse_into(graph_iri, ttl, "turtle")
        # Also ensure portal is visible from registry
        self._ds.backend.parse_into(self._ds.registry_iri, ttl, "turtle")
        self._ds._maybe_refresh(graph_iri)
        return portal_iri

    def add_portal_template(
        self,
        template_iri: str,
        holon_iri: str,
        source_iri: str,
        construct_query: str,
        *,
        source_layer: str | None = None,
        capabilities: Iterable[str] = (),
        extra_ttl: str | None = None,
        label: str | None = None,
        graph_iri: str | None = None,
    ) -> str:
        """Declare a portal template in the boundary graph of ``holon_iri``.

        See :meth:`holonic.client.HolonicDataset.add_portal_template`.

        .. versionadded:: 0.9.0
        """
        from holonic.client import _bind_iri, _escape_ttl, _type_term, _validate_iri

        _validate_iri(template_iri, "template_iri")
        _validate_iri(holon_iri, "holon_iri")
        _validate_iri(source_iri, "source_iri")
        capability_iris = _capability_iris(capabilities)
        if graph_iri:
            _validate_iri(graph_iri, "graph_iri")
        graph_iri = graph_iri or f"{holon_iri}/boundary"
        self._refuse_the_registry(graph_iri, "portal template")
        if self._ds.backend.ask(
            Q.IS_PORTAL_TEMPLATE, template=_bind_iri(template_iri, "template_iri")
        ):
            raise ValueError(
                f"Portal template {template_iri} is already declared; remove it with "
                "remove_portal_template before declaring it again"
            )
        if self._ds.backend.ask(Q.IS_PORTAL, portal=_bind_iri(template_iri, "template_iri")):
            raise ValueError(
                f"{template_iri} is already declared as a portal; a portal template "
                "cannot reuse a portal's IRI"
            )
        lbl = label or f"{source_iri} -> ?"
        extra_prefixes, extra_body = _split_prefixes(extra_ttl)
        escaped_query = construct_query.replace("\\", "\\\\").replace('"', '\\"')

        ttl = f"""
            @prefix cga:  <urn:holonic:ontology:> .
            @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
            {extra_prefixes}
            <{template_iri}> a cga:PortalTemplate ;
                cga:sourceHolon <{source_iri}> ;
                rdfs:label "{_escape_ttl(lbl)}\""""
        ttl += f' ;\n                cga:constructQuery """{escaped_query}"""'
        if source_layer is not None:
            ttl += f" ;\n                cga:sourceLayer {_type_term(source_layer, 'source_layer')}"
        for capability in capability_iris:
            ttl += f" ;\n                cga:servesCapability <{capability}>"
        ttl += " .\n"
        if extra_body.strip():
            ttl += extra_body + "\n"
        written = Graph().parse(data=ttl, format="turtle")
        _refuse_non_iri_capabilities(written)
        _refuse_non_boolean_traversability(written)
        self._refuse_another_pair(_stated_endpoints(written, template_iri, None))

        self._ds.backend.parse_into(graph_iri, ttl, "turtle")
        self._ds.backend.parse_into(
            self._ds.registry_iri,
            ttl + f"<{holon_iri}> cga:offersTemplate <{template_iri}> .\n",
            "turtle",
        )
        self._ds._maybe_refresh(graph_iri)
        return template_iri

    def _registry(self) -> URIRef:
        """Return the registry graph's IRI as the ``registry`` binding the portal queries take."""
        from holonic.client import _bind_iri

        return _bind_iri(self._ds.registry_iri, "registry_iri")

    def find_portal_templates(self, *, capability: str | None = None) -> list[PortalTemplateInfo]:
        """Discover portal templates, optionally those serving ``capability``.

        .. versionadded:: 0.9.0
        """
        from holonic.client import _bind_iri

        if capability is None:
            rows = self._ds.backend.query(Q.FIND_PORTAL_TEMPLATES, registry=self._registry())
        else:
            rows = self._ds.backend.query(
                Q.FIND_PORTAL_TEMPLATES_SERVING,
                capability=_bind_iri(capability, "capability"),
                registry=self._registry(),
            )
        templates: dict[tuple[str, bool], PortalTemplateInfo] = {}
        for r in rows:
            key = (str(r["template"]), _is_blank(r, "template"))
            templates.setdefault(key, _template_info(str(r["template"]), r))
        return list(templates.values())

    def get_portal_template(self, template_iri: str) -> PortalTemplateInfo | None:
        """Return the template declared at ``template_iri``, or None.

        .. versionadded:: 0.9.0
        """
        from holonic.client import _bind_iri

        rows = self._ds.backend.query(
            Q.GET_PORTAL_TEMPLATE,
            template=_bind_iri(template_iri, "template_iri"),
            registry=self._registry(),
        )
        return _template_info(template_iri, rows[0]) if rows else None

    def remove_portal(self, portal_iri: str) -> bool:
        """Remove a portal from the dataset.

        Cleans up all triples with ``portal_iri`` as subject across every
        named graph that contains them (typically the source holon's
        boundary graph and the registry mirror). The boundary graph
        itself is preserved; only the triples about this specific
        portal are deleted.

        Parameters
        ----------
        portal_iri :
            The portal's IRI.

        Returns:
        -------
        bool
            ``True`` if the portal existed and was removed. ``False`` if
            the IRI was not found in any graph (idempotent -- not an
            error).

        Notes:
        -----
        Does NOT remove:

        - The source or target holons
        - The boundary graph itself (other portals or SHACL shapes may
          live there)
        - Provenance activities referencing this portal

        When ``metadata_updates="eager"``, metadata for each affected
        graph is refreshed after the removal.

        .. versionchanged:: 0.9.0
           Returns ``False`` and removes nothing for an IRI that any
           graph types ``cga:PortalTemplate``.
        """
        from holonic.client import _bind_iri

        if self._ds.backend.ask(Q.IS_PORTAL_TEMPLATE, template=_bind_iri(portal_iri, "portal_iri")):
            return False
        return self.remove_traversal_specification(portal_iri)

    def remove_portal_template(self, template_iri: str) -> bool:
        """Remove a portal template's triples from every graph that holds them.

        Returns ``False`` and removes nothing when no graph types
        ``template_iri`` ``cga:PortalTemplate``.

        .. versionadded:: 0.9.0
        """
        from holonic.client import _bind_iri

        if not self._ds.backend.ask(
            Q.IS_PORTAL_TEMPLATE, template=_bind_iri(template_iri, "template_iri")
        ):
            return False
        return self.remove_traversal_specification(template_iri)

    def remove_traversal_specification(self, specification_iri: str) -> bool:
        """Remove a portal's or template's triples, whichever the IRI names.

        Also removes the registry's ``cga:offersTemplate`` triples naming the
        IRI. Returns ``True`` if any graph held triples with
        ``specification_iri`` as subject.
        """
        rows = list(
            self._ds.backend.query(
                f"""
            SELECT DISTINCT ?g WHERE {{
                GRAPH ?g {{ <{specification_iri}> ?p ?o }}
            }}
            """
            )
        )
        if not rows:
            return False

        affected_graphs = [str(r["g"]) for r in rows]

        # Delete all triples with the specification as subject in each graph
        for g in affected_graphs:
            self._ds.backend.update(
                f"""
                DELETE WHERE {{
                    GRAPH <{g}> {{ <{specification_iri}> ?p ?o }}
                }}
                """
            )

        # Belt-and-suspenders: also delete from the registry in case the
        # portal was added without the registry mirror being picked up
        # by the graph search (e.g. if the portal's only subject-position
        # triples were in blank-node contexts that elided the discovery).
        if self._ds.registry_iri not in affected_graphs:
            self._ds.backend.update(
                f"""
                DELETE WHERE {{
                    GRAPH <{self._ds.registry_iri}> {{ <{specification_iri}> ?p ?o }}
                }}
                """
            )

        self._ds.backend.update(
            f"""
            PREFIX cga: <urn:holonic:ontology:>
            DELETE WHERE {{
                GRAPH <{self._ds.registry_iri}> {{
                    ?holon cga:offersTemplate <{specification_iri}>
                }}
            }}
            """
        )

        # Refresh metadata for affected graphs if eager
        for g in affected_graphs:
            self._ds._maybe_refresh(g)

        return True

    def _stated(self, query: str, specification_iri: str, column: str) -> list[Any]:
        """Return the ``column`` values that ``query`` reads from the graphs
        declaring the portal or template ``specification_iri``.

        ``query`` is one of the queries in ``sparql.py`` that bind
        ``?portal`` and ``?registry`` and return ``?inRegistry``.
        """
        from holonic.client import _bind_iri

        rows = self._ds.backend.query(
            query,
            portal=_bind_iri(specification_iri, "specification_iri"),
            registry=self._registry(),
        )
        return _in_declaring_graphs(rows, column)

    def update_portal(
        self,
        portal_iri: str,
        *,
        construct_query: str | None = _SENTINEL,
        label: str | None = _SENTINEL,
        portal_type: str | None = _SENTINEL,
    ) -> None:
        """Update a portal's properties in-place.

        Only the provided keyword arguments are changed; unspecified
        properties are preserved. The portal IRI and source/target
        holons are immutable (use remove + add to change those). Each
        new value is written to every graph that declares the portal and
        to the registry.

        Parameters
        ----------
        portal_iri :
            IRI of the portal to update.
        construct_query :
            New CONSTRUCT query string, or None to remove it.
        label :
            New label, or None to remove it.
        portal_type :
            New RDF type (e.g. ``"cga:SealedPortal"``).

        Raises:
        ------
        ValueError
            If the portal does not exist.

        .. versionadded:: 0.6.0
        .. versionchanged:: 0.9.0
           Writes the new query and label to the graphs that declare the
           portal as well as to the registry, and the new type to all of
           them, where it wrote the query and label to the registry only
           and the type to the registry and one other graph.
        """
        from holonic.client import _SENTINEL, _escape_ttl, _type_term

        # Verify portal exists
        detail = self._ds.get_portal(portal_iri)
        if detail is None:
            raise ValueError(f"Portal {portal_iri} not found")
        written_to = list(
            dict.fromkeys(
                [str(g) for g in self._stated(Q.DECLARING_GRAPHS, portal_iri, "declaredIn")]
                + [self._ds.registry_iri]
            )
        )

        def write(ttl: str) -> None:
            for graph in written_to:
                self._ds.backend.parse_into(graph, ttl, "turtle")

        # Build targeted updates for each changed property.
        # rdflib's get_graph returns a reference (not copy), so we use
        # per-graph SPARQL DELETE WHERE with explicit graph names.
        if construct_query is not _SENTINEL:
            # Find which graphs contain the old constructQuery
            cq_graphs = self._ds.backend.query(f"""
                PREFIX cga: <urn:holonic:ontology:>
                SELECT DISTINCT ?g WHERE {{
                    GRAPH ?g {{ <{portal_iri}> cga:constructQuery ?q }}
                }}
            """)
            # Delete old value from each graph individually
            for row in cq_graphs:
                g_iri = row["g"]
                self._ds.backend.update(f"""
                    PREFIX cga: <urn:holonic:ontology:>
                    DELETE WHERE {{
                        GRAPH <{g_iri}> {{ <{portal_iri}> cga:constructQuery ?old }}
                    }}
                """)
            # Insert new query via Turtle parse (avoids SPARQL escaping)
            if construct_query is not None:
                escaped = construct_query.replace("\\", "\\\\").replace('"', '\\"')
                write(
                    f"@prefix cga: <urn:holonic:ontology:> .\n"
                    f'<{portal_iri}> cga:constructQuery """{escaped}""" .\n'
                )

        if label is not _SENTINEL:
            lbl_graphs = self._ds.backend.query(f"""
                PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
                SELECT DISTINCT ?g WHERE {{
                    GRAPH ?g {{ <{portal_iri}> rdfs:label ?l }}
                }}
            """)
            for row in lbl_graphs:
                g_iri = row["g"]
                self._ds.backend.update(f"""
                    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
                    DELETE WHERE {{
                        GRAPH <{g_iri}> {{ <{portal_iri}> rdfs:label ?old }}
                    }}
                """)
            if label is not None:
                write(
                    f"@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
                    f'<{portal_iri}> rdfs:label "{_escape_ttl(label)}" .\n'
                )

        if portal_type is not _SENTINEL and portal_type is not None:
            # Find and remove old subtypes per-graph
            type_graphs = self._ds.backend.query(f"""
                PREFIX cga: <urn:holonic:ontology:>
                SELECT DISTINCT ?g ?type WHERE {{
                    GRAPH ?g {{
                        <{portal_iri}> a ?type .
                        FILTER(?type != cga:Portal)
                    }}
                }}
            """)
            for row in type_graphs:
                g_iri = row["g"]
                old_type = row["type"]
                self._ds.backend.update(f"""
                    DELETE DATA {{
                        GRAPH <{g_iri}> {{
                            <{portal_iri}> a <{old_type}> .
                        }}
                    }}
                """)
            write(
                "@prefix cga: <urn:holonic:ontology:> .\n"
                f"<{portal_iri}> a {_type_term(portal_type, 'portal_type')} .\n"
            )

        for graph in written_to:
            self._ds._maybe_refresh(graph)

    def _traversable(
        self, portals: Iterable[PortalInfo], rows: Iterable[dict[str, Any]]
    ) -> set[str]:
        """Return the IRIs of the folded portals that :meth:`is_traversable` accepts.

        ``rows`` are the rows ``portals`` were folded from. Reads one
        query, or none when no portal is :func:`_nameable`. A portal that
        is not is not returned.
        """
        named = list(dict.fromkeys(p.iri for p in portals if _nameable(p)))
        if not named:
            return set()
        if len(named) <= _MAX_LISTED_PORTALS:
            terms = " ".join(f"<{iri}>" for iri in named)
            blocked = self._ds.backend.query(
                Q.BLOCKED_AMONG_TEMPLATE.format(portal_values=terms), registry=self._registry()
            )
        else:
            blocked = self._ds.backend.query(Q.BLOCKED_PORTALS, registry=self._registry())
        registry_only = _declared_only_in_the_registry(rows)
        return set(named).difference(
            str(r["portal"])
            for r in blocked
            if not _in_registry(r) or str(r["portal"]) in registry_only
        )

    def _portal_classes_among(self, types: Iterable[str]) -> set[str]:
        """Return the given types that a graph states a subclass chain to ``cga:Portal`` for."""
        from holonic.client import _is_safe_iri

        terms = " ".join(f"<{t}>" for t in sorted(set(types)) if _is_safe_iri(t))
        if not terms:
            return set()
        rows = self._ds.backend.query(
            Q.PORTAL_CLASSES_AMONG_TEMPLATE.format(type_values=terms), registry=self._registry()
        )
        return {str(r["type"]) for r in rows}

    def _folded(
        self,
        rows: Iterable[dict[str, Any]],
        *,
        source_iri: str | None = None,
        target_iri: str | None = None,
    ) -> list[PortalInfo]:
        """Return :func:`_portal_infos` of the :func:`_declared` ``rows``, reading which types are
        portal classes.
        """
        rows = _declared(rows)
        return _portal_infos(
            rows,
            source_iri=source_iri,
            target_iri=target_iri,
            portal_classes=self._portal_classes_among(_types_to_classify(rows)),
        )

    def _with_portal_types(
        self,
        portals: list[PortalInfo],
        rows: Iterable[dict[str, Any]],
        *,
        source_iri: str | None = None,
        target_iri: str | None = None,
    ) -> list[PortalInfo]:
        """Return ``portals`` with each ``portal_type`` that :meth:`_folded` gives it from ``rows``.

        ``portals`` are some of those :func:`_portal_infos` folds ``rows``
        into, with the same ``source_iri`` and ``target_iri``, unchanged
        but for ``capabilities``. The portal classes are read only among
        the types of ``portals``.
        """
        wanted = {_edge(p) for p in portals}
        typed = {
            _edge(p): p.portal_type
            for p in self._folded(
                (
                    r
                    for r in rows
                    if (
                        _is_blank(r),
                        str(r["portal"]),
                        source_iri or str(r["source"]),
                        target_iri or str(r["target"]),
                    )
                    in wanted
                ),
                source_iri=source_iri,
                target_iri=target_iri,
            )
        }
        return [replace(p, portal_type=typed[_edge(p)]) for p in portals]

    def _with_traversability(
        self, portals: list[PortalInfo], rows: Iterable[dict[str, Any]]
    ) -> list[PortalInfo]:
        """Return the ``portals`` folded from ``rows`` with ``is_traversable`` set, in at most
        one query.
        """
        traversable = self._traversable(portals, rows)
        return [replace(p, is_traversable=_nameable(p) and p.iri in traversable) for p in portals]

    def iter_portals_from(
        self,
        source_iri: str,
        *,
        limit: int | None = None,
        offset: int | None = None,
        capability: str | None = None,
    ):
        """Yield portals originating from a holon.

        Portals are yielded once per portal and target, ordered by portal
        IRI and then target IRI, with every blank-node portal after every
        IRI portal. ``limit`` and ``offset`` count those portals, not
        query rows. A target that is not an IRI, which only another writer
        can store, has no specified place among a portal's targets, so a
        page can place it differently from the unpaged listing.
        ``portal_type``, ``label``, and ``construct_query`` are chosen as
        :class:`~holonic.model.PortalInfo` states.

        Parameters
        ----------
        limit :
            Maximum number of portals to yield.
        offset :
            Number of portals to skip.
        capability :
            If given, yield only portals declaring
            ``cga:servesCapability`` this capability IRI.

        Yields:
        ------
        PortalInfo

        .. versionadded:: 0.5.0
        .. versionchanged:: 0.9.0
           Added ``capability``. Pages by portal and orders by IRI; a
           portal with several types or labels was yielded once per
           combination.
        """
        from holonic.client import _bind_iri

        bindings = {"source": _bind_iri(source_iri, "source_iri")}
        q = Q.FIND_PORTALS_FROM
        if capability is not None:
            q = Q.FIND_PORTALS_FROM_SERVING
            bindings["capability"] = _bind_iri(capability, "capability")
        rows = self._ds.backend.query(
            _paged(q, limit, offset), registry=self._registry(), **bindings
        )
        yield from self._with_traversability(self._folded(rows, source_iri=source_iri), rows)

    def find_portals_from(
        self,
        source_iri: str,
        *,
        limit: int | None = None,
        offset: int | None = None,
        capability: str | None = None,
    ) -> list[PortalInfo]:
        """Discover portals originating from a holon.  Pure SPARQL.

        Returns a materialized list. For lazy iteration, use
        :meth:`iter_portals_from`.
        """
        return list(
            self.iter_portals_from(source_iri, limit=limit, offset=offset, capability=capability)
        )

    def iter_portals_to(
        self,
        target_iri: str,
        *,
        limit: int | None = None,
        offset: int | None = None,
    ):
        """Yield portals targeting a holon.

        Portals are yielded once per portal and source, ordered by portal
        IRI and then source IRI, with every blank-node portal after every
        IRI portal. ``limit`` and ``offset`` count those portals, not
        query rows. A source that is not an IRI, which only another writer
        can store, has no specified place among a portal's sources, so a
        page can place it differently from the unpaged listing.
        ``portal_type``, ``label``, and ``construct_query`` are chosen as
        :class:`~holonic.model.PortalInfo` states.

        Parameters
        ----------
        limit :
            Maximum number of portals to yield.
        offset :
            Number of portals to skip.

        Yields:
        ------
        PortalInfo

        .. versionadded:: 0.5.0
        .. versionchanged:: 0.9.0
           Pages by portal and orders by IRI; a portal with several types
           or labels was yielded once per combination.
        """
        from holonic.client import _bind_iri

        rows = self._ds.backend.query(
            _paged(Q.FIND_PORTALS_TO, limit, offset),
            target=_bind_iri(target_iri, "target_iri"),
            registry=self._registry(),
        )
        yield from self._with_traversability(self._folded(rows, target_iri=target_iri), rows)

    def find_portals_to(
        self,
        target_iri: str,
        *,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[PortalInfo]:
        """Discover portals targeting a holon.  Pure SPARQL.

        Returns a materialized list. For lazy iteration, use
        :meth:`iter_portals_to`.
        """
        return list(self.iter_portals_to(target_iri, limit=limit, offset=offset))

    def is_traversable(self, portal_iri: str) -> bool:
        """Return False if :meth:`HolonicDataset.traverse_portal` refuses the portal.

        It refuses a portal that a graph declaring it types
        ``cga:SealedPortal`` or a subclass of it, or marks with a
        ``cga:isTraversable`` value other than ``true``. A subclass is
        recognized when the registry or the ontology graph states its
        ``rdfs:subClassOf`` chain.

        .. versionadded:: 0.9.0
        """
        return not (
            self._stated(Q.IS_SEALED_PORTAL, portal_iri, "stated")
            or self._stated(Q.IS_CLOSED_PORTAL, portal_iri, "stated")
        )

    def _direct_portal(self, source_iri: str, target_iri: str) -> PortalInfo | None:
        """Return the direct portal with the smallest IRI between two holons, or None.

        A blank-node portal is returned only when no IRI portal joins them.
        """
        from holonic.client import _bind_iri

        rows = self._ds.backend.query(
            Q.FIND_PORTAL_DIRECT,
            source=_bind_iri(source_iri, "source_iri"),
            target=_bind_iri(target_iri, "target_iri"),
            registry=self._registry(),
        )
        portals = self._folded(rows, source_iri=source_iri, target_iri=target_iri)
        return portals[0] if portals else None

    def _checked(self, portal: PortalInfo) -> PortalInfo:
        """Return ``portal`` with ``is_traversable`` set by :meth:`is_traversable`."""
        return replace(portal, is_traversable=_nameable(portal) and self.is_traversable(portal.iri))

    def find_portal(self, source_iri: str, target_iri: str) -> PortalInfo | None:
        """Find a direct portal between two holons.  Returns None if none exists."""
        portal = self._direct_portal(source_iri, target_iri)
        return None if portal is None else self._checked(portal)

    def find_named_portal(self, source_iri: str, target_iri: str) -> PortalInfo | None:
        """Return the portal :meth:`find_portal` returns, or None if none exists.

        Raises :class:`ValueError` if that portal is a blank node, which no
        query can name.

        .. versionadded:: 0.9.0
        """
        portal = self._direct_portal(source_iri, target_iri)
        if portal is None:
            return None
        if not portal.is_traversable:
            raise ValueError(
                f"The direct portal from {source_iri} to {target_iri} is a blank node, "
                "which no query can name"
            )
        return self._checked(portal)

    def find_traversable_portal(self, source_iri: str, target_iri: str) -> PortalInfo | None:
        """Find a direct portal between two holons that traversal does not refuse.

        Returns the one with the smallest IRI, or None if every direct
        portal between the two holons is sealed, marked with
        a ``cga:isTraversable`` value other than ``true``, a blank node, or named by an IRI that
        :func:`holonic.client.validate_iri` rejects, or none exists.

        .. versionadded:: 0.9.0
        """
        from holonic.client import _bind_iri

        rows = self._ds.backend.query(
            Q.FIND_PORTALS_DIRECT,
            source=_bind_iri(source_iri, "source_iri"),
            target=_bind_iri(target_iri, "target_iri"),
            registry=self._registry(),
        )
        for portal in _portal_infos(rows, source_iri=source_iri, target_iri=target_iri):
            if _nameable(portal) and self.is_traversable(portal.iri):
                return self._with_portal_types(
                    [portal], rows, source_iri=source_iri, target_iri=target_iri
                )[0]
        return None

    def find_path(
        self,
        source_iri: str,
        target_iri: str,
        *,
        include_blocked: bool = False,
        capability: str | None = None,
    ) -> list[PortalInfo] | None:
        """Find a portal chain via BFS over the SPARQL-discovered portal graph.

        Returns a list of PortalInfo forming a path, or None if unreachable.
        A path never crosses a portal typed ``cga:SealedPortal`` or a
        subclass of it, a portal declaring a ``cga:isTraversable`` value other than ``true``, a
        portal that is a blank node, or a portal named by an IRI that
        :func:`holonic.client.validate_iri` rejects, unless
        ``include_blocked`` is True. A subclass is recognized when the
        registry or the ontology graph states its ``rdfs:subClassOf`` chain.
        With ``capability``, every portal on the path is named by an IRI
        and declares ``cga:servesCapability`` that capability IRI in a
        graph that states the source and target the path uses, also with
        ``include_blocked``. Each portal's
        ``is_traversable`` is False where ``include_blocked`` let the path
        cross a blocked portal.

        .. versionchanged:: 0.9.0
           Skips sealed and non-traversable portals by default. Added
           ``include_blocked`` and ``capability``.
        """
        from holonic.client import _bind_iri

        wanted = None if capability is None else str(_bind_iri(capability, "capability"))
        capability_rows = self._ds.backend.query(Q.PORTAL_CAPABILITIES, registry=self._registry())
        rows = self._ds.backend.query(Q.ALL_PORTALS, registry=self._registry())
        registry_only = _declared_only_in_the_registry(rows)
        rows = _declared(rows)
        served: dict[tuple[str, str, str], set[str]] = {}
        for r in capability_rows:
            if _in_registry(r) and str(r["portal"]) not in registry_only:
                continue
            edge = (str(r["portal"]), str(r["source"]), str(r["target"]))
            served.setdefault(edge, set()).add(str(r["capability"]))
        portals = []
        for found in _portal_infos(rows):
            capabilities = (
                served.get((found.iri, found.source_iri, found.target_iri), set())
                if found.is_traversable
                else set()
            )
            if wanted is None or wanted in capabilities:
                portals.append(replace(found, capabilities=tuple(sorted(capabilities))))
        if not include_blocked:
            traversable = self._traversable(portals, rows)
            portals = [p for p in portals if p.is_traversable and p.iri in traversable]
        path = _shortest_path(portals, source_iri, target_iri)
        if path is None:
            return None
        path = self._with_portal_types(path, rows)
        return self._with_traversability(path, rows) if include_blocked else path


__all__ = ["PortalRegistry"]
