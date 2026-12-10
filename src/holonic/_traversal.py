"""Portal traversal and projection injection (0.8.0).

Extracted from :class:`holonic.client.HolonicDataset` as part of the
0.8.0 god-class decomposition (AR1/CQ1). This module owns what happens
when a portal is crossed: resolving and scoping the source layers a
CONSTRUCT may see, running it, injecting the result into the target's
projection or interior, hashing the injection so a re-traversal is
idempotent, validating the projection before writing it when the
traversal fails closed, and recording the outcome.

The boundary against neighbouring delegates:

- :mod:`holonic._portals` owns which portals exist and where they point;
  this module owns crossing them.
- :mod:`holonic._membrane` owns the SHACL run; this module calls it and
  decides what a failure means for the injection.
- :mod:`holonic._provenance` owns the activity records; this module
  hands it outcomes to write.

Layer scoping (``_scoped_dataset``) lives here because it exists solely
to bound portal CONSTRUCT visibility -- the S5 fix. The shared
``_safe_layer_graph`` helper deliberately stays on the facade: holon
writes, validation, and projections all use it too.

The engine holds a back-reference to its owning ``HolonicDataset``
(``self._ds``) rather than a bare backend, because traversal reaches
across most of the facade -- layer registration, metadata refresh,
membrane validation, provenance recording, and the traversal
notification hooks.

``HolonicDataset`` keeps thin delegating wrappers for the public
methods (``traverse_portal``, ``traverse``, ``traverse_path``,
``dry_run``), so the public API is unchanged.

.. versionadded:: 0.8.0
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Iterable
from typing import TYPE_CHECKING

from rdflib import RDF, Dataset, Graph, Namespace, URIRef

from holonic import sparql as Q
from holonic.model import (
    MembraneBreachError,
    MembraneHealth,
    MembraneResult,
    PortalInfo,
    UntargetedNode,
)

if TYPE_CHECKING:
    from holonic.client import HolonicDataset

log = logging.getLogger(__name__)

CGA = Namespace("urn:holonic:ontology:")


class TraversalEngine:
    """See module docstring. Reached via ``ds._traversal``."""

    def __init__(self, ds: HolonicDataset):
        self._ds = ds

    def _scoped_dataset(self, graph_iris: Iterable[str]) -> Dataset:
        """Materialize the given named graphs as a standalone queryable dataset.

        Portal traversal is scoped to a subset of the store's graphs (S5).
        Scoping must narrow *which graphs are visible* without changing the
        *query model*: a portal CONSTRUCT written as
        ``WHERE { GRAPH ?g { ... } }`` -- the idiom every portal used before
        0.8.0, when CONSTRUCTs ran against the whole dataset -- has to keep
        working. Merging the scope into a single ``Graph`` silently broke
        that, since rdflib raises "requires a dataset (i.e. ConjunctiveGraph)"
        for a ``GRAPH`` clause evaluated against one graph.

        So the scope is rebuilt as a ``Dataset`` holding each in-scope graph
        under its own IRI. ``default_union=True`` mirrors
        :class:`~holonic.backends.rdflib_backend.RdflibBackend`: patterns
        outside a ``GRAPH`` clause see the union of the in-scope graphs, and
        ``GRAPH ?g { ... }`` binds ``?g`` to in-scope graph IRIs *only* --
        never to a graph the portal was not scoped to.

        Layers are fetched through :meth:`_safe_layer_graph`, so a layer that
        is registered but not yet materialized contributes nothing instead of
        aborting the traversal (this is reachable on Fuseki, where an empty
        graph answers 404).

        .. versionadded:: 0.8.0
        """
        scoped = Dataset(default_union=True)
        for graph_iri in graph_iris:
            target = scoped.graph(URIRef(graph_iri))
            for triple in self._ds._safe_layer_graph(graph_iri):
                target.add(triple)
        return scoped

    def _is_icon_portal(self, portal_iri: str) -> bool:
        return self._ds._portals._asks(Q.IS_ICON_PORTAL, portal_iri)

    def _run_specification(
        self,
        specification_iri: str,
        kind: str,
        *,
        unscoped_portals_allowed: bool,
    ) -> Graph:
        """Run a portal's or template's CONSTRUCT against its scoped source.

        The query, the source holon, and ``cga:sourceLayer`` are read from
        the graphs that declare the specification. Where they state the same
        CONSTRUCT queries, the smallest runs.

        ``kind`` ("Portal" or "Portal template") names the specification in
        error messages. Raises :class:`ValueError` when the specification has
        no CONSTRUCT query, its source cannot be scoped, two graphs that
        declare it state different sets of CONSTRUCT queries, or the graphs
        that declare it state more than one source holon or more than one IRI
        value of ``cga:sourceLayer``.
        """
        from holonic.client import _bind_iri, _run_construct_on_graph

        portals = self._ds._portals
        stated = portals._stated
        queries_in: dict[str, set[str]] = {}
        for row in self._ds.backend.query(
            Q.GET_PORTAL_QUERY, **portals._bindings(specification_iri)
        ):
            queries_in.setdefault(str(row["declaredIn"]), set()).add(str(row["query"]))
        if not queries_in:
            raise ValueError(f"{kind} {specification_iri} not found or has no CONSTRUCT query")
        if len({frozenset(queries) for queries in queries_in.values()}) > 1:
            raise ValueError(
                f"{kind} {specification_iri} is declared with different CONSTRUCT queries "
                f"in {', '.join(sorted(queries_in))}; nothing was run"
            )

        construct_query = min(next(iter(queries_in.values())))

        # Source layer scoping: determine what the CONSTRUCT runs against.
        #
        # Priority:
        #   1. Explicit cga:sourceLayer on the specification -> honor it
        #      (cga:DatasetRole -> whole dataset; cga:ProjectionRole or
        #      cga:InteriorRole -> that layer of the source holon). Any
        #      other value, IRI or literal, counts as no explicit layer.
        #   2. No explicit layer, source has projection graphs -> scope to
        #      projections (the governed view; raw interiors may carry PII)
        #   3. No explicit layer, no projections -> scope to the source's
        #      own interior graphs
        #   4. Nothing to scope to AND no opt-in -> raise (fail-closed)
        #
        # BREAKING in 0.8.0 (S5): a portal is NEVER silently widened to the
        # whole dataset. Previously a source with no projections ran its
        # CONSTRUCT against every graph, leaking other holons' interiors.
        # Whole-dataset traversal now requires cga:sourceLayer cga:DatasetRole
        # or unscoped_portals_allowed=True. See MIGRATION.md.

        sources = sorted(
            {str(s) for s in stated(Q.GET_PORTAL_SOURCES, specification_iri, "source")}
        )
        if len(sources) > 1:
            raise ValueError(
                f"{kind} {specification_iri} is declared with more than one source holon "
                f"({', '.join(sources)}); nothing was run"
            )
        source_iri_for_scope = sources[0] if sources else None

        layers = sorted(
            {str(lyr) for lyr in stated(Q.GET_PORTAL_SOURCE_LAYERS, specification_iri, "layer")}
        )
        if len(layers) > 1:
            raise ValueError(
                f"{kind} {specification_iri} is declared with more than one cga:sourceLayer "
                f"({', '.join(layers)}); nothing was run"
            )
        explicit_layer = URIRef(layers[0]) if layers else None

        def _graphs_for(holon: str, template: str) -> list[str]:
            return [r["graph"] for r in self._ds.backend.query(template, holon=_bind_iri(holon))]

        scope_graphs: list[str] = []
        run_whole_dataset = unscoped_portals_allowed

        if explicit_layer == CGA.DatasetRole:
            run_whole_dataset = True
        elif source_iri_for_scope and explicit_layer == CGA.InteriorRole:
            scope_graphs = _graphs_for(source_iri_for_scope, Q.GET_HOLON_INTERIORS)
        elif source_iri_for_scope and explicit_layer == CGA.ProjectionRole:
            scope_graphs = _graphs_for(source_iri_for_scope, Q.GET_HOLON_PROJECTIONS)
        elif source_iri_for_scope:
            # No explicit layer: prefer projections (the governed view),
            # else fall back to the source's own interior. Never the whole
            # dataset by default.
            scope_graphs = _graphs_for(source_iri_for_scope, Q.GET_HOLON_PROJECTIONS)
            if not scope_graphs:
                scope_graphs = _graphs_for(source_iri_for_scope, Q.GET_HOLON_INTERIORS)

        if run_whole_dataset:
            projected = self._ds.backend.construct(construct_query)
        elif scope_graphs:
            # Named graphs are preserved (not merged into one Graph) so a
            # CONSTRUCT carrying `GRAPH ?g { ... }` still resolves -- scoping
            # narrows visibility, not the query model. See _scoped_dataset.
            projected = _run_construct_on_graph(self._scoped_dataset(scope_graphs), construct_query)
        else:
            raise ValueError(
                f"{kind} {specification_iri} cannot be scoped: its source holon "
                f"{source_iri_for_scope!r} has no projection or interior graphs, "
                "and whole-dataset traversal was not explicitly permitted. "
                f"Declare `cga:sourceLayer cga:DatasetRole` on the {kind.lower()}, or "
                "call with unscoped_portals_allowed=True, to opt into the legacy "
                "whole-dataset behaviour."
            )

        return projected

    def traverse_portal(
        self,
        portal_iri: str,
        *,
        inject_into: str | None = None,
        unscoped_portals_allowed: bool = False,
    ) -> Graph:
        """Execute a portal's CONSTRUCT query against the dataset.

        The CONSTRUCT query is read FROM the dataset (not passed as arg).
        This is the graph-native pattern: the portal definition IS the
        traversal specification.

        Raises :class:`SealedPortalError` if the portal is typed
        ``cga:SealedPortal`` or a subclass of it, or declares
        a ``cga:isTraversable`` value other than ``true`` -- traversal is explicitly blocked
        regardless of whether the portal carries a CONSTRUCT query. A portal
        typed ``cga:IconPortal`` or a subclass of it returns an empty graph
        and injects nothing. The type and ``cga:isTraversable`` are read
        from the graphs that declare the portal, and a subclass is
        recognized when the registry or the ontology graph states its
        ``rdfs:subClassOf`` chain.

        Raises :class:`ValueError` if any graph types ``portal_iri``
        ``cga:PortalTemplate``. A template is traversed with
        :meth:`traverse_template`.

        The CONSTRUCT is **scoped to the source holon** (its projections if
        any, else its raw interior). Running against the whole dataset --
        which can expose other holons' interiors and leak PII -- is
        fail-closed: it requires an explicit opt-in (see
        ``unscoped_portals_allowed``). A portal whose source has neither
        projections nor interiors raises :class:`ValueError` rather than
        silently widening to the whole dataset.

        Parameters
        ----------
        portal_iri :
            IRI of the portal to traverse.
        inject_into :
            If provided, the resulting triples are also appended into
            this named graph in the dataset.
        unscoped_portals_allowed :
            Opt in to the legacy behaviour of running the CONSTRUCT against
            the entire dataset. Equivalent to declaring
            ``cga:sourceLayer cga:DatasetRole`` on the portal. Off by
            default (fail-closed).

        Returns:
        -------
        rdflib.Graph
            The projected triples.
        """
        from holonic.client import _bind_iri, _validate_iri
        from holonic.model import SealedPortalError

        _validate_iri(portal_iri, "portal_iri")
        if inject_into:
            _validate_iri(inject_into, "inject_into")
        portal = _bind_iri(portal_iri, "portal_iri")
        if self._ds.backend.ask(Q.IS_PORTAL_TEMPLATE, template=portal):
            raise ValueError(
                f"{portal_iri} is a cga:PortalTemplate, not a portal; "
                "traverse it with traverse_template(template_iri, target_iri)"
            )

        # Fail-closed: each ASK is true if *any* graph that declares the
        # portal types it sealed or marks it closed, so a dual-typed portal
        # (sealed AND, say, cga:TransformPortal) or one graph's
        # isTraversable true cannot outvote the declaration.
        asks = self._ds._portals._asks
        if asks(Q.IS_SEALED_PORTAL, portal_iri):
            raise SealedPortalError(portal_iri)
        if asks(Q.IS_CLOSED_PORTAL, portal_iri):
            raise SealedPortalError(portal_iri, declared_not_traversable=True)
        if self._is_icon_portal(portal_iri):
            return Graph()

        log.debug("traverse_portal(%s)", portal_iri)
        projected = self._run_specification(
            portal_iri, "Portal", unscoped_portals_allowed=unscoped_portals_allowed
        )

        if inject_into and projected:
            self._ds.backend.post_graph(inject_into, projected)
            self._ds._maybe_refresh(inject_into)

        return projected

    def _resolve_target_interior(self, target_iri: str) -> str:
        """Return the target's registered interior graph, or the convention name.

        Uses the first ``cga:hasInterior`` graph if one is registered,
        otherwise falls back to ``<target>/interior`` (registered by the
        caller once injection succeeds). Raises ``ValueError`` if the
        graph it uses holds a character a SPARQL IRIREF excludes.
        """
        from holonic.client import _bind_iri, _bind_stored_iri

        interior_rows = self._ds.backend.query(Q.GET_HOLON_INTERIORS, holon=_bind_iri(target_iri))
        interior = interior_rows[0]["graph"] if interior_rows else f"{target_iri}/interior"
        _bind_stored_iri(interior, "interior_graph")
        return interior

    @staticmethod
    def _projection_hash(projected: Graph | None) -> str:
        """Stable content hash of a projected graph (empty string if falsy)."""
        if not projected:
            return ""
        return hashlib.sha256(projected.serialize(format="nt").encode()).hexdigest()

    def _inject_projection(self, interior_iri: str, projected: Graph) -> None:
        """POST *projected* into *interior_iri* and refresh its metadata."""
        self._ds.backend.post_graph(interior_iri, projected)
        self._ds._maybe_refresh(interior_iri)

    def _graph_or_empty(self, graph_iri: str) -> Graph:
        """Return the triples of *graph_iri*, or an empty graph if the store has none."""
        if self._ds.backend.graph_exists(graph_iri):
            return self._ds.backend.get_graph(graph_iri)
        return Graph()

    def _stored_projection_hash(self, target_iri: str) -> str | None:
        """Read the persisted ``cga:lastProjectionHash`` for *target_iri*."""
        from holonic.client import _bind_iri

        rows = self._ds.backend.query(
            Q.GET_PROJECTION_HASH,
            context=_bind_iri(f"{target_iri}/context", "context_graph"),
            target=_bind_iri(target_iri, "target_iri"),
        )
        return rows[0]["hash"] if rows else None

    def _store_projection_hash(self, target_iri: str, proj_hash: str) -> None:
        """Persist *proj_hash* as the target's ``cga:lastProjectionHash``.

        Single ``DELETE/INSERT WHERE`` (replaces the prior read + DELETE +
        parse_into three-op sequence). ``proj_hash`` is a sha256 hex digest —
        no injection surface — and the IRIs are validated before templating.
        """
        from holonic.client import _validate_iri

        context_graph = f"{target_iri}/context"
        _validate_iri(context_graph, "context_graph")
        _validate_iri(target_iri, "target_iri")
        self._ds.backend.update(
            Q.SET_PROJECTION_HASH.format(
                context_graph=context_graph,
                target_iri=target_iri,
                proj_hash=proj_hash,
            )
        )
        self._ds._register_layer(target_iri, context_graph, "hasContext")

    def _record_traversal_outcome(
        self,
        *,
        specification_iri: str,
        kind: str,
        source_iri: str,
        target_iri: str,
        agent_iri: str,
        is_noop: bool,
        carried_data: bool,
        membrane_result: MembraneResult | None,
    ) -> None:
        """Record PROV-O provenance for a completed traversal.

        A traversal that carried no data (an icon portal) records only the
        validation, since a traversal activity asserts that the target was
        derived from the source.
        """
        if carried_data:
            label = (
                f"no-op: source unchanged ({kind.lower()} {specification_iri})"
                if is_noop
                else f"{kind} traversal via {specification_iri}"
            )
            self._ds._provenance.record_traversal_activity(
                specification_iri, source_iri, target_iri, agent_iri, label=label
            )
        if membrane_result:
            self._ds.record_validation(
                holon_iri=target_iri,
                health=membrane_result.health,
                agent_iri=agent_iri,
            )

    def _deliver(
        self,
        *,
        specification_iri: str,
        kind: str,
        source_iri: str,
        target_iri: str,
        projected: Graph,
        carries_data: bool,
        inject: bool,
        validate: bool,
        fail_on_breach: bool,
        agent_iri: str | None,
    ) -> MembraneResult | None:
        """Inject a projection into the target, validate, and record it.

        Shared by :meth:`traverse` and :meth:`traverse_template`: hash
        comparison, injection, layer registration, membrane validation, the
        projection hash, provenance, and the traversal hooks. Writes to the
        target's interior and context graphs and to the registry only, never
        to the source holon's graphs.

        When ``fail_on_breach`` is True, the projection is validated together
        with the target's interiors before it is written, and is written only
        when validation reports a health other than COMPROMISED. Raises
        :class:`MembraneBreachError` when validation reports COMPROMISED, and
        propagates any exception validation raises; in both cases nothing is
        written to the target interior. When ``fail_on_breach`` is False, the
        projection is written before validation and stays whatever validation
        reports or raises.
        """
        if fail_on_breach:
            validate = True

        target_interior = (
            self._resolve_target_interior(target_iri) if inject and carries_data else None
        )
        proj_hash = self._projection_hash(projected)

        # Hash-compare: skip injection when the projection is unchanged.
        # Only tracked when agent_iri is provided (hash is a provenance concern).
        is_noop = False
        if inject and target_interior and proj_hash and agent_iri:
            if self._stored_projection_hash(target_iri) == proj_hash:
                is_noop = True

        # Under fail_on_breach the projection is held back until validation
        # passes (D-0.9.0-18), so a breach or a raise leaves nothing to remove.
        pending: Graph | None = None
        injected_delta: Graph | None = None
        if inject and target_interior and projected and not is_noop:
            if fail_on_breach:
                pending = projected
                injected_delta = projected - self._graph_or_empty(target_interior)
            else:
                self._inject_projection(target_interior, projected)

        # Ensure the target interior graph is registered as cga:hasInterior.
        if target_interior:
            self._ds._register_layer(target_iri, target_interior, "hasInterior")

        membrane_result = None
        if validate:
            # The projection hash is written *after* this block (below), so a
            # refused traversal never poisons the no-op cache (E2): a retry
            # after fixing the boundary injects instead of reporting a phantom
            # no-op.
            if fail_on_breach:
                # Check the injected nodes for untargeted types at Violation
                # severity by default (holonic#50): SHACL passes a node no
                # shape targets, so a portal injecting the wrong type would
                # otherwise leave the membrane INTACT.
                membrane_result = self._ds._membrane.validate_membrane(
                    target_iri,
                    injected=injected_delta if injected_delta is not None else Graph(),
                    pending=pending,
                    pending_graph=target_interior if pending is not None else None,
                )
                if membrane_result.health == MembraneHealth.COMPROMISED:
                    raise MembraneBreachError(membrane_result)
                if target_interior and pending is not None:
                    self._inject_projection(target_interior, pending)
            else:
                membrane_result = self._ds.validate_membrane(target_iri)

        # Persist the projection hash only once validation has passed (E2).
        if inject and target_interior and proj_hash and agent_iri and not is_noop:
            self._store_projection_hash(target_iri, proj_hash)

        if agent_iri:
            self._record_traversal_outcome(
                specification_iri=specification_iri,
                kind=kind,
                source_iri=source_iri,
                target_iri=target_iri,
                agent_iri=agent_iri,
                is_noop=is_noop,
                carried_data=carries_data,
                membrane_result=membrane_result,
            )

        for hook in self._ds._on_traversal:
            hook(source_iri, target_iri, projected, membrane_result)

        return membrane_result

    def _traverse_via(
        self,
        portal: PortalInfo,
        *,
        inject: bool = True,
        validate: bool = True,
        fail_on_breach: bool = False,
        agent_iri: str | None = None,
        unscoped_portals_allowed: bool = False,
    ) -> tuple[Graph, MembraneResult | None]:
        """Run :meth:`traverse` through ``portal`` instead of resolving one."""
        source_iri, target_iri = portal.source_iri, portal.target_iri
        log.debug("traverse(%s -> %s) via %s", source_iri, target_iri, portal.iri)

        projected = self.traverse_portal(
            portal.iri,
            inject_into=None,
            unscoped_portals_allowed=unscoped_portals_allowed,
        )
        membrane_result = self._deliver(
            specification_iri=portal.iri,
            kind="Portal",
            source_iri=source_iri,
            target_iri=target_iri,
            projected=projected,
            carries_data=not self._is_icon_portal(portal.iri),
            inject=inject,
            validate=validate,
            fail_on_breach=fail_on_breach,
            agent_iri=agent_iri,
        )
        return projected, membrane_result

    def _resolve_direct_portal(self, source_iri: str, target_iri: str) -> PortalInfo:
        """Return a traversable direct portal, else the one ``find_portal`` returns.

        Traversing the fallback portal raises :class:`SealedPortalError`
        when it is blocked, and :class:`ValueError` when
        :func:`holonic.client.validate_iri` rejects its IRI. Raises
        :class:`ValueError` when no direct portal joins the two holons, or
        when the fallback portal is a blank node.
        """
        portal = self._ds._portals.find_traversable_portal(
            source_iri, target_iri
        ) or self._ds._portals.find_named_portal(source_iri, target_iri)
        if portal is None:
            raise ValueError(f"No direct portal from {source_iri} to {target_iri}")
        return portal

    def traverse(
        self,
        source_iri: str,
        target_iri: str,
        *,
        inject: bool = True,
        validate: bool = True,
        fail_on_breach: bool = False,
        agent_iri: str | None = None,
        unscoped_portals_allowed: bool = False,
    ) -> tuple[Graph, MembraneResult | None]:
        """High-level: find a portal, traverse it, optionally validate and record.

        Parameters
        ----------
        source_iri, target_iri :
            Source and target holon IRIs.
        inject :
            If True, inject projected triples into the target's first interior.
        validate :
            If True, validate the target membrane: after injection, or
            before it when ``fail_on_breach`` is True.
        fail_on_breach :
            If True, validate the projection together with the target's
            interiors before writing it, and write it only when the
            membrane is not COMPROMISED. When validation returns
            COMPROMISED, raise :class:`MembraneBreachError`; when it raises,
            such as :class:`ShapeTargetError`, propagate the exception. In
            both cases nothing is written to the target interior; a
            target with no registered interior still gets
            ``<target>/interior`` bound in the registry. The
            ``on_validation`` hooks run before the write. Implies
            ``validate=True``. Injected nodes whose types no boundary
            shape targets also compromise the membrane, at the target's
            declared
            ``cga:untargetedTypeSeverity`` or ``sh:Violation`` by default
            (``cga:permitsType`` exempts a class).
        agent_iri :
            If provided, record PROV-O provenance.
        unscoped_portals_allowed :
            Forwarded to :meth:`traverse_portal`; opt in to running the
            portal CONSTRUCT against the whole dataset (fail-closed off by
            default).

        A portal typed ``cga:IconPortal`` or a subclass of it yields an
        empty graph: nothing is injected or registered on the target, and no
        traversal activity is recorded.
        Validation still runs when requested.

        Returns:
        -------
        (projected_graph, membrane_result_or_none)

        A direct portal that is neither sealed nor marked with
        a ``cga:isTraversable`` value other than ``true`` is chosen over a blocked one.

        Raises:
        ------
        SealedPortalError
            If every direct portal between the two holons is blocked, a
            blank node, or named by an IRI that
            :func:`holonic.client.validate_iri` rejects, and the one
            ``find_portal`` returns is typed ``cga:SealedPortal`` or a
            subclass of it, or declares a ``cga:isTraversable`` value other than ``true``.
        ValueError
            If no direct portal exists, or if every direct portal is
            blocked, a blank node, or named by such an IRI and the one
            ``find_portal`` returns is a blank node or named by such an IRI.
            Also if :func:`holonic.client.validate_iri` rejects
            ``source_iri``, ``target_iri``, or a non-empty ``agent_iri``;
            these are checked before anything is written.
        """
        from holonic.client import _validate_iri

        _validate_iri(source_iri, "source_iri")
        _validate_iri(target_iri, "target_iri")
        if agent_iri:
            _validate_iri(agent_iri, "agent_iri")
        portal = self._resolve_direct_portal(source_iri, target_iri)
        return self._traverse_via(
            portal,
            inject=inject,
            validate=validate,
            fail_on_breach=fail_on_breach,
            agent_iri=agent_iri,
            unscoped_portals_allowed=unscoped_portals_allowed,
        )

    def traverse_template(
        self,
        template_iri: str,
        target_iri: str,
        *,
        inject: bool = True,
        validate: bool = True,
        fail_on_breach: bool = False,
        agent_iri: str | None = None,
        unscoped_portals_allowed: bool = False,
    ) -> tuple[Graph, MembraneResult | None]:
        """Traverse a portal template into a target bound for this call.

        See :meth:`holonic.client.HolonicDataset.traverse_template`.

        .. versionadded:: 0.9.0
        """
        from holonic.client import _validate_iri
        from holonic.model import SealedPortalError

        _validate_iri(template_iri, "template_iri")
        _validate_iri(target_iri, "target_iri")
        if agent_iri:
            _validate_iri(agent_iri, "agent_iri")
        template = self._ds._portals.get_portal_template(template_iri)
        if template is None:
            raise ValueError(
                f"Portal template {template_iri} not found: no graph types it "
                "cga:PortalTemplate with a cga:sourceHolon"
            )
        asks = self._ds._portals._asks
        if asks(Q.IS_SEALED_PORTAL, template_iri):
            raise SealedPortalError(template_iri, template=True)
        if asks(Q.IS_CLOSED_PORTAL, template_iri):
            raise SealedPortalError(template_iri, declared_not_traversable=True, template=True)
        if asks(Q.IS_ICON_PORTAL, template_iri):
            raise ValueError(
                f"Portal template {template_iri} is a cga:IconPortal; a template "
                "carries a CONSTRUCT query and cannot be an icon portal"
            )
        log.debug("traverse_template(%s -> %s)", template_iri, target_iri)

        projected = self._run_specification(
            template_iri,
            "Portal template",
            unscoped_portals_allowed=unscoped_portals_allowed,
        )
        membrane_result = self._deliver(
            specification_iri=template_iri,
            kind="Portal template",
            source_iri=template.source_iri,
            target_iri=target_iri,
            projected=projected,
            carries_data=True,
            inject=inject,
            validate=validate,
            fail_on_breach=fail_on_breach,
            agent_iri=agent_iri,
        )
        return projected, membrane_result

    def traverse_path(
        self,
        source_iri: str,
        target_iri: str,
        *,
        validate: bool = True,
        fail_on_breach: bool = False,
        agent_iri: str | None = None,
        capability: str | None = None,
        unscoped_portals_allowed: bool = False,
    ) -> list[tuple[Graph, MembraneResult | None]]:
        """Execute a multi-hop traversal along the shortest portal path.

        Calls :meth:`find_path` to discover the route, then traverses each
        portal of that route in sequence, with the behavior of
        :meth:`traverse` for that portal. Each hop's projected graph and
        membrane result are collected and returned.

        Parameters
        ----------
        source_iri, target_iri :
            Source and ultimate target holon IRIs.
        validate :
            If True, validate the membrane at each hop.
        fail_on_breach :
            If True and any hop produces COMPROMISED, raise
            :class:`MembraneBreachError` immediately (remaining
            hops are not executed).
        agent_iri :
            If provided, record PROV-O provenance per hop.
        capability :
            Passed to :meth:`find_path`; every portal on the path declares
            ``cga:servesCapability`` this capability IRI.
        unscoped_portals_allowed :
            Passed to :meth:`traverse_portal` for each hop.

        Returns:
        -------
        list[tuple[Graph, MembraneResult | None]]
            One entry per hop in the path.

        Raises:
        ------
        ValueError
            If no path exists between source and target.
        MembraneBreachError
            If ``fail_on_breach=True`` and a hop produces COMPROMISED.

        .. versionadded:: 0.6.0
        .. versionchanged:: 0.9.0
           Added ``capability`` and ``unscoped_portals_allowed``.
        """
        from holonic.client import _validate_iri

        if agent_iri:
            _validate_iri(agent_iri, "agent_iri")
        path = self._ds.find_path(source_iri, target_iri, capability=capability)
        if path is None:
            raise ValueError(f"No path from {source_iri} to {target_iri}")

        results = []
        for portal in path:
            projected, membrane = self._traverse_via(
                portal,
                validate=validate,
                fail_on_breach=fail_on_breach,
                agent_iri=agent_iri,
                unscoped_portals_allowed=unscoped_portals_allowed,
            )
            results.append((projected, membrane))

        return results

    def dry_run(
        self,
        source_iri: str,
        target_iri: str,
    ) -> tuple[Graph, MembraneResult]:
        """Simulate a traversal without mutating any state.

        Runs the portal's CONSTRUCT query, merges the result with the
        target's existing interior(s) in a temporary graph, and validates
        against the target's boundary shapes. Nothing is written to the
        dataset.

        Projected nodes whose types no boundary shape targets are reported in
        ``result.untargeted`` at the target's declared
        ``cga:untargetedTypeSeverity``, ``sh:Info`` by default. A
        ``traverse(..., fail_on_breach=True)`` defaults to ``sh:Violation``
        for the same nodes, so a dry run that lists untargeted nodes at Info
        predicts a breach for a fail-closed traversal.

        Validation applies SPARQL-based targets and runs no SHACL rules, as
        :meth:`validate_membrane` does, and ``result.focus_node_counts``
        counts focus nodes in the merged graph.

        Useful for CI/CD validation of CONSTRUCT query changes, mapping
        updates, and interactive development.

        Parameters
        ----------
        source_iri, target_iri :
            Source and target holon IRIs.

        Returns:
        -------
        (projected_graph, membrane_result)
            The projected triples and what-if membrane validation.

        The portal is chosen as :meth:`traverse` chooses it.

        Raises:
        ------
        SealedPortalError
            If every direct portal between the two holons is blocked, a
            blank node, or named by an IRI that
            :func:`holonic.client.validate_iri` rejects, and the one
            ``find_portal`` returns is typed ``cga:SealedPortal`` or a
            subclass of it, or declares a ``cga:isTraversable`` value other than ``true``.
        ValueError
            If no direct portal exists, or if every direct portal is
            blocked, a blank node, or named by such an IRI and the one
            ``find_portal`` returns is a blank node or named by such an IRI.
        ShapeTargetError
            If the targets of one of the target's boundary shapes cannot be
            evaluated.

        .. versionadded:: 0.6.0
        """
        from holonic._membrane import (
            find_untargeted,
            node_shape_counts,
            run_shacl,
            target_focus_nodes,
            untargeted_policy,
            untargeted_severity_label,
        )
        from holonic.client import _bind_iri, _health_from_report, _parse_shacl_report

        portal = self._resolve_direct_portal(source_iri, target_iri)

        # Run the CONSTRUCT without injecting
        projected = self.traverse_portal(portal.iri, inject_into=None)

        # Build what-if data graph: existing interiors + projected
        data_graph = Graph()
        interior_rows = self._ds.backend.query(Q.GET_HOLON_INTERIORS, holon=_bind_iri(target_iri))
        for r in interior_rows:
            data_graph += self._ds._safe_layer_graph(r["graph"])
        data_graph += projected

        # Build shapes graph from boundaries
        shapes_graph = Graph()
        missing_boundaries: list[str] = []
        boundary_rows = self._ds.backend.query(Q.GET_HOLON_BOUNDARIES, holon=_bind_iri(target_iri))
        for r in boundary_rows:
            shapes_graph += self._ds._safe_layer_graph(r["graph"], missing=missing_boundaries)

        # Validate the merged state
        if len(shapes_graph) == 0:
            return projected, MembraneResult(
                holon_iri=target_iri,
                conforms=True,
                health=MembraneHealth.INTACT,
                report_text=self._ds._no_shapes_report(missing_boundaries),
            )

        selected = target_focus_nodes(data_graph, shapes_graph)
        conforms, report_graph, report_text = run_shacl(data_graph, shapes_graph)

        report = _parse_shacl_report(report_graph)

        # Untargeted projected nodes are reported at the holon's declared
        # severity, Info by default; traverse(fail_on_breach=True) defaults
        # to Violation for the same nodes (holonic#50).
        permitted, declared = untargeted_policy(shapes_graph, _bind_iri(target_iri))
        severity = untargeted_severity_label(declared, "Info")
        candidates = set(projected.subjects(RDF.type, None))
        found = find_untargeted(data_graph, shapes_graph, permitted, candidates, selected=selected)
        untargeted = [UntargetedNode(str(n), types, severity) for n, types in found]
        health = _health_from_report(report, untargeted)

        return projected, MembraneResult(
            holon_iri=target_iri,
            conforms=conforms,
            health=health,
            report_text=report_text,
            violations=report.violations,
            warnings=report.warnings,
            infos=report.infos,
            shape_violations=report.shape_violations,
            untargeted=untargeted,
            focus_node_counts=node_shape_counts(selected, shapes_graph),
        )


__all__ = ["TraversalEngine"]
