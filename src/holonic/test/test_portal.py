"""Tests for portal discovery, traversal, and path finding."""

import pytest

from holonic.model import SealedPortalError


class TestPortalDiscovery:
    def test_find_portals_from(self, ds_with_holons):
        portals = ds_with_holons.find_portals_from("urn:holon:source")
        assert len(portals) >= 1
        p = portals[0]
        assert p.source_iri == "urn:holon:source"
        assert p.target_iri == "urn:holon:target"

    def test_find_portals_to(self, ds_with_holons):
        portals = ds_with_holons.find_portals_to("urn:holon:target")
        assert len(portals) >= 1
        assert portals[0].target_iri == "urn:holon:target"

    def test_find_portal_direct(self, ds_with_holons):
        p = ds_with_holons.find_portal("urn:holon:source", "urn:holon:target")
        assert p is not None
        assert p.iri == "urn:portal:src-to-tgt"

    def test_find_portal_returns_none_for_missing(self, ds_with_holons):
        p = ds_with_holons.find_portal("urn:holon:target", "urn:holon:source")
        assert p is None

    def test_find_portals_from_empty(self, ds):
        ds.add_holon("urn:holon:lonely", "Lonely")
        portals = ds.find_portals_from("urn:holon:lonely")
        assert portals == []


class TestPortalTraversal:
    def test_traverse_portal_produces_triples(self, ds_with_holons):
        projected = ds_with_holons.traverse_portal("urn:portal:src-to-tgt")
        assert len(projected) > 0

    def test_traverse_portal_injects_into_target(self, ds_with_holons):
        ds_with_holons.traverse_portal(
            "urn:portal:src-to-tgt",
            inject_into="urn:holon:target/interior",
        )
        g = ds_with_holons.backend.get_graph("urn:holon:target/interior")
        assert len(g) > 0

    def test_traverse_shorthand(self, ds_with_holons):
        projected, result = ds_with_holons.traverse(
            "urn:holon:source",
            "urn:holon:target",
            validate=False,
        )
        assert len(projected) > 0

    def test_traverse_raises_on_missing_portal(self, ds_with_holons):
        with pytest.raises(ValueError, match="No direct portal"):
            ds_with_holons.traverse("urn:holon:target", "urn:holon:source")

    def test_traverse_portal_raises_on_unknown_portal(self, ds):
        with pytest.raises(ValueError, match="not found"):
            ds.traverse_portal("urn:portal:nonexistent")


class TestPathFinding:
    def test_direct_path(self, ds_with_holons):
        path = ds_with_holons.find_path("urn:holon:source", "urn:holon:target")
        assert path is not None
        assert len(path) == 1
        assert path[0].source_iri == "urn:holon:source"
        assert path[0].target_iri == "urn:holon:target"

    def test_no_path_returns_none(self, ds_with_holons):
        path = ds_with_holons.find_path("urn:holon:target", "urn:holon:source")
        assert path is None

    def test_multi_hop_path(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_holon("urn:holon:c", "C")
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .")
        ds.add_interior("urn:holon:b", "")
        ds.add_interior("urn:holon:c", "")

        # A -> B -> C (no direct A -> C)
        ds.add_portal(
            "urn:portal:a-to-b",
            "urn:holon:a",
            "urn:holon:b",
            "CONSTRUCT { ?s a <urn:T> } WHERE { ?s a <urn:T> }",
            label="A->B",
        )
        ds.add_portal(
            "urn:portal:b-to-c",
            "urn:holon:b",
            "urn:holon:c",
            "CONSTRUCT { ?s a <urn:T> } WHERE { ?s a <urn:T> }",
            label="B->C",
        )

        path = ds.find_path("urn:holon:a", "urn:holon:c")
        assert path is not None
        assert len(path) == 2
        assert path[0].source_iri == "urn:holon:a"
        assert path[1].target_iri == "urn:holon:c"

    def test_self_path_returns_none_without_self_portal(self, ds_with_holons):
        # No source -> source portal exists, so BFS finds nothing
        path = ds_with_holons.find_path("urn:holon:source", "urn:holon:source")
        assert path is None

    def test_unknown_source_returns_none(self, ds_with_holons):
        path = ds_with_holons.find_path("urn:holon:ghost", "urn:holon:target")
        assert path is None


class TestTraverseInjection:
    """traverse() with inject=False should NOT mutate the target's interior."""

    def test_no_inject_leaves_target_interior_untouched(self, ds_with_holons):
        before = ds_with_holons.backend.get_graph("urn:holon:target/interior")
        before_size = len(before)

        projected, _ = ds_with_holons.traverse(
            "urn:holon:source",
            "urn:holon:target",
            inject=False,
            validate=False,
        )

        after = ds_with_holons.backend.get_graph("urn:holon:target/interior")
        assert len(after) == before_size
        # But the projection itself still has triples
        assert len(projected) > 0

    def test_inject_default_writes_to_target_interior(self, ds_with_holons):
        ds_with_holons.traverse(
            "urn:holon:source",
            "urn:holon:target",
            validate=False,
        )
        g = ds_with_holons.backend.get_graph("urn:holon:target/interior")
        assert len(g) > 0

    def test_traverse_without_agent_skips_provenance(self, ds_with_holons):
        ds_with_holons.traverse(
            "urn:holon:source",
            "urn:holon:target",
            validate=False,
            # no agent_iri
        )
        ctx = ds_with_holons.backend.get_graph("urn:holon:target/context")
        assert len(ctx) == 0


class TestTraversalDerivationProvenance:
    """R5.2 -- a traversal records PROV derivation and nothing structural.

    Two claims, and the second is the one worth testing. ``traverse`` records
    that the target was *derived from* the source by an activity, using
    ``prov:wasDerivedFrom``. It must not also assert ``cga:derivedFrom``,
    which says something different and permanent: that one holon structurally
    depends on another, independent of any activity.

    Emitting both would make every traversal silently declare a structural
    dependency nobody asked for, and the two claims would become
    indistinguishable in the graph -- which is what R5.2 and R5.3 exist to
    keep apart.

    Provenance is recorded only when ``agent_iri`` is supplied; a traversal
    without one writes no context graph at all. Every test here passes one,
    which is what keeps the negative assertion from passing vacuously.
    """

    PROV_DERIVED = "http://www.w3.org/ns/prov#wasDerivedFrom"
    CGA_DERIVED = "urn:holonic:ontology:derivedFrom"
    AGENT = "urn:agent:r52"

    @pytest.fixture
    def traversed(self, ds_with_holons):
        ds_with_holons.traverse(
            "urn:holon:source",
            "urn:holon:target",
            validate=False,
            agent_iri=self.AGENT,
        )
        return ds_with_holons

    def test_traversal_records_prov_derivation(self, traversed):
        assert traversed.backend.ask(f"""
            ASK {{
                GRAPH ?g {{
                    <urn:holon:target> <{self.PROV_DERIVED}> <urn:holon:source>
                }}
            }}
        """), "traverse must record prov:wasDerivedFrom from target to source"

    def test_traversal_does_not_assert_structural_dependency(self, traversed):
        """The distinction, asserted negatively.

        The positive check runs first in the same fixture state, so a
        regression that stopped recording provenance entirely would fail
        ``test_traversal_records_prov_derivation`` rather than turning this
        into a test that passes because the graph is empty.
        """
        assert traversed.backend.ask(f"""
            ASK {{ GRAPH ?g {{ ?t <{self.PROV_DERIVED}> ?s }} }}
        """), "guard: no derivation was recorded, so the check below is vacuous"

        assert not traversed.backend.ask(f"""
            ASK {{ GRAPH ?g {{ ?s <{self.CGA_DERIVED}> ?o }} }}
        """), (
            "traverse emitted cga:derivedFrom as a side effect; that property "
            "is reserved for persistent holon-to-holon structural dependency "
            "(R5.3) and must never be produced by an activity"
        )

    def test_derivation_is_attributable_to_an_activity(self, traversed):
        """Activity-level provenance, not a bare pair of IRIs.

        ``prov:wasDerivedFrom`` alone does not say what produced the
        derivation. The requirement's point is that it is attributable, so the
        same graph must carry an Activity that used the source and generated
        the target.
        """
        assert traversed.backend.ask(f"""
            PREFIX prov: <http://www.w3.org/ns/prov#>
            ASK {{
                GRAPH ?g {{
                    <urn:holon:target> <{self.PROV_DERIVED}> <urn:holon:source> .
                    ?activity a prov:Activity ;
                        prov:used <urn:holon:source> ;
                        prov:generated <urn:holon:target> ;
                        prov:wasAssociatedWith <{self.AGENT}> .
                }}
            }}
        """), "the derivation must be attributable to an agent-associated Activity"

    def test_traversal_without_an_agent_records_nothing(self, ds_with_holons):
        """No agent, no provenance -- and still no structural claim.

        Documents the condition the fixture depends on, so a future change
        that started recording unattributed provenance is caught here rather
        than silently weakening the tests above.
        """
        ds_with_holons.traverse("urn:holon:source", "urn:holon:target", validate=False)
        assert not ds_with_holons.backend.ask(f"""
            ASK {{ GRAPH ?g {{ ?t <{self.PROV_DERIVED}> ?s }} }}
        """)
        assert not ds_with_holons.backend.ask(f"""
            ASK {{ GRAPH ?g {{ ?s <{self.CGA_DERIVED}> ?o }} }}
        """)


COPY_ALL = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"


def add_traversability_fixture(ds):
    """Four routes out of ``urn:holon:src``; only the three-hop one is open.

    The sealed route (one hop) and the non-traversable route (two hops) are
    shorter than the open route to ``urn:holon:dst``, and the icon portal
    leads to a holon with no onward portal.
    """
    for name in ("src", "dst", "closed-hop", "a", "b", "icon-target"):
        ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior(f"urn:holon:{name}", "")
    ds.add_interior("urn:holon:src", "<urn:x> a <urn:T> .")
    ds.add_portal(
        "urn:portal:sealed", "urn:holon:src", "urn:holon:dst", portal_type="cga:SealedPortal"
    )
    ds.add_portal(
        "urn:portal:closed",
        "urn:holon:src",
        "urn:holon:closed-hop",
        COPY_ALL,
        extra_ttl="<urn:portal:closed> cga:isTraversable false .",
    )
    ds.add_portal("urn:portal:closed-onward", "urn:holon:closed-hop", "urn:holon:dst", COPY_ALL)
    ds.add_portal(
        "urn:portal:icon", "urn:holon:src", "urn:holon:icon-target", portal_type="cga:IconPortal"
    )
    ds.add_portal("urn:portal:open-1", "urn:holon:src", "urn:holon:a", COPY_ALL)
    ds.add_portal("urn:portal:open-2", "urn:holon:a", "urn:holon:b", COPY_ALL)
    ds.add_portal("urn:portal:open-3", "urn:holon:b", "urn:holon:dst", COPY_ALL)


class TestPortalTraversability:
    """Sealed, non-traversable, and icon portals (holonic#58)."""

    AGENT = "urn:agent:test"

    @pytest.fixture
    def portals(self, ds):
        add_traversability_fixture(ds)
        return ds

    def test_find_path_takes_only_the_open_route(self, portals):
        path = portals.find_path("urn:holon:src", "urn:holon:dst")
        assert [str(p.iri) for p in path] == [
            "urn:portal:open-1",
            "urn:portal:open-2",
            "urn:portal:open-3",
        ]

    def test_find_path_includes_blocked_portals_on_request(self, portals):
        path = portals.find_path("urn:holon:src", "urn:holon:dst", include_blocked=True)
        assert [str(p.iri) for p in path] == ["urn:portal:sealed"]

    def test_find_path_skips_a_non_traversable_last_hop(self, portals):
        assert portals.find_path("urn:holon:src", "urn:holon:closed-hop") is None

    def test_find_path_crosses_an_icon_portal(self, portals):
        path = portals.find_path("urn:holon:src", "urn:holon:icon-target")
        assert [str(p.iri) for p in path] == ["urn:portal:icon"]

    def test_traverse_sealed_portal_raises(self, portals):
        with pytest.raises(SealedPortalError) as raised:
            portals.traverse("urn:holon:src", "urn:holon:dst")
        assert not raised.value.declared_not_traversable

    def test_traverse_non_traversable_portal_raises(self, portals):
        with pytest.raises(SealedPortalError, match="isTraversable") as raised:
            portals.traverse("urn:holon:src", "urn:holon:closed-hop")
        assert raised.value.declared_not_traversable
        assert len(portals.backend.get_graph("urn:holon:closed-hop/interior")) == 0

    def test_traverse_portal_non_traversable_raises(self, portals):
        with pytest.raises(SealedPortalError):
            portals.traverse_portal("urn:portal:closed")

    def test_traversable_true_does_not_block(self, ds):
        ds.add_holon("urn:holon:s", "S")
        ds.add_interior("urn:holon:s", "<urn:x> a <urn:T> .")
        ds.add_holon("urn:holon:t", "T")
        ds.add_portal(
            "urn:portal:open",
            "urn:holon:s",
            "urn:holon:t",
            COPY_ALL,
            extra_ttl="<urn:portal:open> cga:isTraversable true .",
        )
        projected, _ = ds.traverse("urn:holon:s", "urn:holon:t")
        assert len(projected) == 1
        assert [str(p.iri) for p in ds.find_path("urn:holon:s", "urn:holon:t")] == [
            "urn:portal:open"
        ]

    def test_traverse_icon_portal_returns_empty_and_writes_nothing(self, portals):
        before = len(portals.backend.get_graph("urn:holon:icon-target/interior"))
        projected, membrane = portals.traverse(
            "urn:holon:src", "urn:holon:icon-target", agent_iri=self.AGENT
        )
        assert len(projected) == 0
        assert membrane is not None
        assert len(portals.backend.get_graph("urn:holon:icon-target/interior")) == before
        assert not portals.backend.ask("""
            PREFIX prov: <http://www.w3.org/ns/prov#>
            ASK { GRAPH ?g { <urn:holon:icon-target> prov:wasDerivedFrom ?source } }
        """)

    def test_traverse_portal_icon_returns_empty(self, portals):
        assert len(portals.traverse_portal("urn:portal:icon")) == 0

    def test_traverse_open_portal_injects(self, portals):
        projected, _ = portals.traverse("urn:holon:src", "urn:holon:a")
        assert len(projected) == 1
        assert len(portals.backend.get_graph("urn:holon:a/interior")) == 1

    def test_traverse_path_follows_the_open_route(self, portals):
        hops = portals.traverse_path("urn:holon:src", "urn:holon:dst", validate=False)
        assert len(hops) == 3
        assert len(portals.backend.get_graph("urn:holon:dst/interior")) == 1

    def test_traverse_icon_portal_registers_no_interior(self, ds):
        ds.add_holon("urn:holon:s", "S")
        ds.add_interior("urn:holon:s", "<urn:x> a <urn:T> .")
        ds.add_holon("urn:holon:t", "T")
        ds.add_portal("urn:portal:icon", "urn:holon:s", "urn:holon:t", portal_type="cga:IconPortal")
        ds.traverse("urn:holon:s", "urn:holon:t", agent_iri=self.AGENT)
        assert not ds.backend.ask("""
            PREFIX cga: <urn:holonic:ontology:>
            ASK { GRAPH ?g { <urn:holon:t> cga:hasInterior ?interior } }
        """)


VIA_OPEN = "CONSTRUCT { ?s <urn:via> <urn:portal:open> } WHERE { ?s a <urn:T> }"


def add_blocked_portal(ds, kind):
    if kind == "sealed":
        ds.add_portal(
            "urn:portal:blocked", "urn:holon:s", "urn:holon:t", portal_type="cga:SealedPortal"
        )
    else:
        ds.add_portal(
            "urn:portal:blocked",
            "urn:holon:s",
            "urn:holon:t",
            COPY_ALL,
            extra_ttl="<urn:portal:blocked> cga:isTraversable false .",
        )


@pytest.mark.parametrize("kind", ["closed", "sealed"])
@pytest.mark.parametrize("blocked_first", [True, False])
class TestTraversePathFollowsFoundPortals:
    """A blocked and an open portal between one pair of holons (holonic#58)."""

    @pytest.fixture
    def parallel(self, ds, kind, blocked_first):
        for name in ("origin", "s", "t"):
            ds.add_holon(f"urn:holon:{name}", name)
            ds.add_interior(f"urn:holon:{name}", "")
        ds.add_interior("urn:holon:origin", "<urn:x> a <urn:T> .")
        ds.add_interior("urn:holon:s", "<urn:y> a <urn:T> .")
        ds.add_portal("urn:portal:lead-in", "urn:holon:origin", "urn:holon:s", COPY_ALL)
        if blocked_first:
            add_blocked_portal(ds, kind)
        ds.add_portal("urn:portal:open", "urn:holon:s", "urn:holon:t", VIA_OPEN)
        if not blocked_first:
            add_blocked_portal(ds, kind)
        return ds

    def delivered(self, ds):
        return {
            (str(s), str(p), str(o)) for s, p, o in ds.backend.get_graph("urn:holon:t/interior")
        }

    def test_single_hop(self, parallel):
        hops = parallel.traverse_path("urn:holon:s", "urn:holon:t", validate=False)
        assert len(hops) == 1
        assert self.delivered(parallel) == {("urn:y", "urn:via", "urn:portal:open")}

    def test_last_hop_of_a_longer_path(self, parallel):
        hops = parallel.traverse_path("urn:holon:origin", "urn:holon:t", validate=False)
        assert len(hops) == 2
        assert self.delivered(parallel) == {
            ("urn:x", "urn:via", "urn:portal:open"),
            ("urn:y", "urn:via", "urn:portal:open"),
        }
