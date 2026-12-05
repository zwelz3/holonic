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
from collections.abc import Iterable
from dataclasses import replace
from typing import TYPE_CHECKING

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


# Above this many portals, a call reads ``Q.BLOCKED_PORTALS`` rather than
# listing them in ``Q.BLOCKED_AMONG_TEMPLATE`` (D-0.9.0-9).
_MAX_LISTED_PORTALS = 10


def _is_blank(row: dict, variable: str = "portal") -> bool:
    """Return True if the row's ``{variable}IsBlank`` is true.

    ``RdflibBackend`` returns the value as ``True`` and ``FusekiBackend``
    as ``"true"``.
    """
    return row.get(f"{variable}IsBlank") in (True, "true")


def _names_an_iri(row: dict) -> bool:
    """Return True if the row's ``portal`` is an IRI that a query can name.

    It is not one when the row's ``portal`` is a blank node
    (:func:`_is_blank`), or when :func:`holonic.client.validate_iri`
    rejects it.
    """
    from holonic.client import _is_safe_iri

    return not _is_blank(row) and _is_safe_iri(str(row["portal"]))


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

    def add_portal(
        self,
        portal_iri: str,
        source_iri: str,
        target_iri: str,
        construct_query: str | None = None,
        *,
        portal_type: str = "cga:TransformPortal",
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
            Explicit boundary graph IRI. Defaults to
            ``"<source_iri>/boundary"``.

        Returns:
        -------
        str
            The portal's IRI (same as the input, returned for chaining).

        Raises:
        ------
        ValueError
            If an IRI is unsafe, or any graph types ``portal_iri``
            ``cga:PortalTemplate``. Nothing is written.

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
        from holonic.client import _bind_iri, _escape_ttl, _type_term, _validate_iri

        _validate_iri(portal_iri, "portal_iri")
        _validate_iri(source_iri, "source_iri")
        _validate_iri(target_iri, "target_iri")
        if graph_iri:
            _validate_iri(graph_iri, "graph_iri")
        if self._ds.backend.ask(Q.IS_PORTAL_TEMPLATE, template=_bind_iri(portal_iri, "portal_iri")):
            raise ValueError(
                f"{portal_iri} is already declared as a portal template; a portal "
                "cannot reuse a portal template's IRI"
            )
        graph_iri = graph_iri or f"{source_iri}/boundary"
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
        ttl += " .\n"

        if extra_body.strip():
            ttl += extra_body + "\n"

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
        capability_iris = list(capabilities)
        for capability in capability_iris:
            _validate_iri(capability, "capabilities")
        if graph_iri:
            _validate_iri(graph_iri, "graph_iri")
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
        graph_iri = graph_iri or f"{holon_iri}/boundary"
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

        self._ds.backend.parse_into(graph_iri, ttl, "turtle")
        self._ds.backend.parse_into(
            self._ds.registry_iri,
            ttl + f"<{holon_iri}> cga:offersTemplate <{template_iri}> .\n",
            "turtle",
        )
        self._ds._maybe_refresh(graph_iri)
        return template_iri

    def find_portal_templates(self, *, capability: str | None = None) -> list[PortalTemplateInfo]:
        """Discover portal templates, optionally those serving ``capability``.

        .. versionadded:: 0.9.0
        """
        from holonic.client import _bind_iri

        if capability is None:
            rows = self._ds.backend.query(Q.FIND_PORTAL_TEMPLATES)
        else:
            rows = self._ds.backend.query(
                Q.FIND_PORTAL_TEMPLATES_SERVING,
                capability=_bind_iri(capability, "capability"),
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
            Q.GET_PORTAL_TEMPLATE, template=_bind_iri(template_iri, "template_iri")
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
        holons are immutable (use remove + add to change those).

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
        """
        from holonic.client import _SENTINEL, _escape_ttl, _type_term

        # Verify portal exists
        detail = self._ds.get_portal(portal_iri)
        if detail is None:
            raise ValueError(f"Portal {portal_iri} not found")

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
                ttl = (
                    f"@prefix cga: <urn:holonic:ontology:> .\n"
                    f'<{portal_iri}> cga:constructQuery """{escaped}""" .\n'
                )
                self._ds.backend.parse_into(self._ds.registry_iri, ttl, "turtle")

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
                ttl = (
                    f"@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
                    f'<{portal_iri}> rdfs:label "{_escape_ttl(label)}" .\n'
                )
                self._ds.backend.parse_into(self._ds.registry_iri, ttl, "turtle")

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
            # Insert new type into registry AND the boundary graph
            # (boundary is where structural triples live; queries
            # look for type in the same graph as sourceHolon)
            ttl = (
                "@prefix cga: <urn:holonic:ontology:> .\n"
                f"<{portal_iri}> a {_type_term(portal_type, 'portal_type')} .\n"
            )
            self._ds.backend.parse_into(self._ds.registry_iri, ttl, "turtle")
            # Find the boundary graph
            bnd_rows = self._ds.backend.query(f"""
                PREFIX cga: <urn:holonic:ontology:>
                SELECT ?g WHERE {{
                    GRAPH ?g {{
                        <{portal_iri}> cga:sourceHolon ?s .
                    }}
                    FILTER(?g != <{self._ds.registry_iri}>)
                }} LIMIT 1
            """)
            if bnd_rows:
                self._ds.backend.parse_into(
                    bnd_rows[0]["g"],
                    ttl,
                    "turtle",
                )

        if self._ds._metadata_updates == "eager":
            self._ds._metadata.refresh_graph(self._ds.registry_iri)

    def _traversable(self, rows: Iterable[dict]) -> set[str]:
        """Return the portals of the discovery rows that :meth:`is_traversable` accepts.

        Reads one query, or none when no row names an IRI. A portal that
        is a blank node, or whose IRI :func:`holonic.client.validate_iri`
        rejects, is not returned.
        """
        named = list(dict.fromkeys(str(r["portal"]) for r in rows if _names_an_iri(r)))
        if not named:
            return set()
        if len(named) <= _MAX_LISTED_PORTALS:
            terms = " ".join(f"<{iri}>" for iri in named)
            blocked = self._ds.backend.query(Q.BLOCKED_AMONG_TEMPLATE.format(portal_values=terms))
        else:
            blocked = self._ds.backend.query(Q.BLOCKED_PORTALS)
        return set(named).difference(str(r["portal"]) for r in blocked)

    def iter_portals_from(
        self,
        source_iri: str,
        *,
        limit: int | None = None,
        offset: int | None = None,
        capability: str | None = None,
    ):
        """Yield portals originating from a holon.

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
           Added ``capability``.
        """
        from holonic.client import _bind_iri

        bindings = {"source": _bind_iri(source_iri, "source_iri")}
        q = Q.FIND_PORTALS_FROM
        if capability is not None:
            q = Q.FIND_PORTALS_FROM_SERVING
            bindings["capability"] = _bind_iri(capability, "capability")
        if limit is not None:
            q += f"\nLIMIT {int(limit)}"
        if offset is not None:
            q += f"\nOFFSET {int(offset)}"
        rows = self._ds.backend.query(q, **bindings)
        traversable = self._traversable(rows)
        for r in rows:
            yield PortalInfo(
                iri=r["portal"],
                source_iri=source_iri,
                target_iri=r["target"],
                label=r.get("label"),
                construct_query=r.get("query"),
                portal_type=r.get("portalType"),
                is_traversable=_names_an_iri(r) and r["portal"] in traversable,
            )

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
        """
        from holonic.client import _bind_iri

        q = Q.FIND_PORTALS_TO
        if limit is not None:
            q += f"\nLIMIT {int(limit)}"
        if offset is not None:
            q += f"\nOFFSET {int(offset)}"
        rows = self._ds.backend.query(q, target=_bind_iri(target_iri, "target_iri"))
        traversable = self._traversable(rows)
        for r in rows:
            yield PortalInfo(
                iri=r["portal"],
                source_iri=r["source"],
                target_iri=target_iri,
                label=r.get("label"),
                construct_query=r.get("query"),
                portal_type=r.get("portalType"),
                is_traversable=_names_an_iri(r) and r["portal"] in traversable,
            )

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

        It refuses a portal that any graph types ``cga:SealedPortal`` or a
        subclass of it, or marks ``cga:isTraversable false``. A subclass is
        recognized when a graph in the store states its ``rdfs:subClassOf``
        chain.

        .. versionadded:: 0.9.0
        """
        from holonic.client import _bind_iri

        portal = _bind_iri(portal_iri, "portal_iri")
        return not (
            self._ds.backend.ask(Q.IS_SEALED_PORTAL, portal=portal)
            or self._ds.backend.ask(Q.IS_CLOSED_PORTAL, portal=portal)
        )

    def _direct_portal_info(
        self, source_iri: str, target_iri: str, row: dict, is_traversable: bool
    ) -> PortalInfo:
        return PortalInfo(
            iri=row["portal"],
            source_iri=source_iri,
            target_iri=target_iri,
            label=row.get("label"),
            construct_query=row.get("query"),
            portal_type=row.get("portalType"),
            is_traversable=is_traversable,
        )

    def _find_portal_row(self, source_iri: str, target_iri: str) -> dict | None:
        from holonic.client import _bind_iri

        rows = self._ds.backend.query(
            Q.FIND_PORTAL_DIRECT,
            source=_bind_iri(source_iri, "source_iri"),
            target=_bind_iri(target_iri, "target_iri"),
        )
        return rows[0] if rows else None

    def find_portal(self, source_iri: str, target_iri: str) -> PortalInfo | None:
        """Find a direct portal between two holons.  Returns None if none exists."""
        row = self._find_portal_row(source_iri, target_iri)
        if row is None:
            return None
        return self._direct_portal_info(
            source_iri,
            target_iri,
            row,
            _names_an_iri(row) and self.is_traversable(row["portal"]),
        )

    def find_named_portal(self, source_iri: str, target_iri: str) -> PortalInfo | None:
        """Return the portal :meth:`find_portal` returns, or None if none exists.

        Raises :class:`ValueError` if that portal is a blank node, which no
        query can name.

        .. versionadded:: 0.9.0
        """
        row = self._find_portal_row(source_iri, target_iri)
        if row is None:
            return None
        if _is_blank(row):
            raise ValueError(
                f"The direct portal from {source_iri} to {target_iri} is a blank node, "
                "which no query can name"
            )
        return self._direct_portal_info(
            source_iri, target_iri, row, _names_an_iri(row) and self.is_traversable(row["portal"])
        )

    def find_traversable_portal(self, source_iri: str, target_iri: str) -> PortalInfo | None:
        """Find a direct portal between two holons that traversal does not refuse.

        Returns None if every direct portal between the two holons is
        sealed, marked ``cga:isTraversable false``, a blank node, or named by
        an IRI that :func:`holonic.client.validate_iri` rejects, or none
        exists.

        .. versionadded:: 0.9.0
        """
        from holonic.client import _bind_iri

        rows = self._ds.backend.query(
            Q.FIND_PORTALS_DIRECT,
            source=_bind_iri(source_iri, "source_iri"),
            target=_bind_iri(target_iri, "target_iri"),
        )
        checked: set[tuple[str, bool]] = set()
        for r in rows:
            key = (str(r["portal"]), _is_blank(r))
            if key in checked:
                continue
            checked.add(key)
            if _names_an_iri(r) and self.is_traversable(r["portal"]):
                return self._direct_portal_info(source_iri, target_iri, r, True)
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
        subclass of it, a portal declaring ``cga:isTraversable false``, a
        portal that is a blank node, or a portal named by an IRI that
        :func:`holonic.client.validate_iri` rejects, unless
        ``include_blocked`` is True. A subclass is recognized when a
        graph in the store states its ``rdfs:subClassOf`` chain.
        With ``capability``, every portal on the path is named by an IRI
        and declares ``cga:servesCapability`` that capability IRI, also
        with ``include_blocked``. Each portal's
        ``is_traversable`` is False where ``include_blocked`` let the path
        cross a blocked portal.

        .. versionchanged:: 0.9.0
           Skips sealed and non-traversable portals by default. Added
           ``include_blocked`` and ``capability``.
        """
        from holonic.client import _bind_iri

        rows = self._ds.backend.query(Q.ALL_PORTALS)
        if capability is not None:
            serving = {
                str(r["portal"])
                for r in self._ds.backend.query(
                    Q.PORTALS_SERVING_CAPABILITY,
                    capability=_bind_iri(capability, "capability"),
                )
            }
            rows = [r for r in rows if not _is_blank(r) and str(r["portal"]) in serving]
        if not include_blocked:
            traversable = self._traversable(rows)
            rows = [r for r in rows if _names_an_iri(r) and str(r["portal"]) in traversable]
        adj: dict[str, list[tuple[PortalInfo, dict]]] = {}
        for r in rows:
            p = PortalInfo(
                iri=r["portal"],
                source_iri=r["source"],
                target_iri=r["target"],
                label=r.get("label"),
                portal_type=r.get("portalType"),
            )
            adj.setdefault(p.source_iri, []).append((p, r))

        # BFS
        queue: deque[tuple[str, list[tuple[PortalInfo, dict]]]] = deque([(source_iri, [])])
        visited = {source_iri}
        while queue:
            current, path = queue.popleft()
            for portal, row in adj.get(current, []):
                new_path = path + [(portal, row)]
                if portal.target_iri == target_iri:
                    if not include_blocked:
                        return [p for p, _ in new_path]
                    traversable = self._traversable(r for _, r in new_path)
                    return [
                        replace(p, is_traversable=_names_an_iri(r) and r["portal"] in traversable)
                        for p, r in new_path
                    ]
                if portal.target_iri not in visited:
                    visited.add(portal.target_iri)
                    queue.append((portal.target_iri, new_path))
        return None


__all__ = ["PortalRegistry"]
