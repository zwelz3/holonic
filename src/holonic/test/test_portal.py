"""Tests for portal discovery, traversal, and path finding."""

import pytest
from rdflib import BNode, Literal

from holonic._portals import _portal_infos
from holonic.model import PortalInfo, SealedPortalError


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


def add_parallel_portals(ds, kind, blocked_first):
    """A lead-in portal, then a blocked and an open portal from ``s`` to ``t``."""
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


def delivered_to_t(ds):
    return {(str(s), str(p), str(o)) for s, p, o in ds.backend.get_graph("urn:holon:t/interior")}


@pytest.mark.parametrize("kind", ["closed", "sealed"])
@pytest.mark.parametrize("blocked_first", [True, False])
class TestTraversePathFollowsFoundPortals:
    """A blocked and an open portal between one pair of holons (holonic#58)."""

    @pytest.fixture
    def parallel(self, ds, kind, blocked_first):
        return add_parallel_portals(ds, kind, blocked_first)

    def delivered(self, ds):
        return delivered_to_t(ds)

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


@pytest.mark.parametrize("kind", ["closed", "sealed"])
@pytest.mark.parametrize("blocked_first", [True, False])
class TestDirectTraversalChoosesAnOpenPortal:
    """A blocked and an open portal between one pair: ``traverse`` and ``dry_run`` (holonic#70)."""

    @pytest.fixture
    def parallel(self, ds, kind, blocked_first):
        return add_parallel_portals(ds, kind, blocked_first)

    def test_traverse(self, parallel):
        projected, _ = parallel.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert len(projected) == 1
        assert delivered_to_t(parallel) == {("urn:y", "urn:via", "urn:portal:open")}

    def test_dry_run(self, parallel):
        projected, _ = parallel.dry_run("urn:holon:s", "urn:holon:t")
        assert {(str(s), str(p), str(o)) for s, p, o in projected} == {
            ("urn:y", "urn:via", "urn:portal:open")
        }
        assert delivered_to_t(parallel) == set()

    def test_traverse_with_only_the_blocked_portal_raises(self, parallel, kind):
        parallel.remove_portal("urn:portal:open")
        with pytest.raises(SealedPortalError) as raised:
            parallel.traverse("urn:holon:s", "urn:holon:t")
        assert raised.value.declared_not_traversable == (kind == "closed")
        with pytest.raises(SealedPortalError):
            parallel.dry_run("urn:holon:s", "urn:holon:t")


class TestPortalInfoTraversability:
    """``PortalInfo.is_traversable`` reports a blocked portal (holonic#70)."""

    @pytest.fixture
    def portals(self, ds):
        add_traversability_fixture(ds)
        return ds

    def test_find_path_marks_a_blocked_hop(self, portals):
        path = portals.find_path("urn:holon:src", "urn:holon:dst", include_blocked=True)
        assert [(str(p.iri), p.is_traversable) for p in path] == [("urn:portal:sealed", False)]

    def test_find_path_on_open_portals_marks_each_hop_traversable(self, portals):
        path = portals.find_path("urn:holon:src", "urn:holon:dst")
        assert [p.is_traversable for p in path] == [True, True, True]

    def test_find_portals_from(self, portals):
        found = portals.find_portals_from("urn:holon:src")
        assert {str(p.iri): p.is_traversable for p in found} == {
            "urn:portal:sealed": False,
            "urn:portal:closed": False,
            "urn:portal:icon": True,
            "urn:portal:open-1": True,
        }

    def test_find_portals_to(self, portals):
        found = portals.find_portals_to("urn:holon:dst")
        assert {str(p.iri): p.is_traversable for p in found} == {
            "urn:portal:sealed": False,
            "urn:portal:closed-onward": True,
            "urn:portal:open-3": True,
        }

    def test_find_portal(self, portals):
        assert not portals.find_portal("urn:holon:src", "urn:holon:dst").is_traversable
        assert not portals.find_portal("urn:holon:src", "urn:holon:closed-hop").is_traversable
        assert portals.find_portal("urn:holon:src", "urn:holon:a").is_traversable

    def test_defaults_to_traversable(self):
        from holonic.model import PortalInfo

        info = PortalInfo("urn:portal:p", "urn:holon:s", "urn:holon:t")
        assert info.is_traversable
        assert info.to_dict()["is_traversable"] is True


def add_mixed_portal(ds, iri, source_iri, target_iri, position):
    """An open, a sealed, or a closed portal, by ``position`` modulo three."""
    if position % 3 == 1:
        ds.add_portal(iri, source_iri, target_iri, portal_type="cga:SealedPortal")
    elif position % 3 == 2:
        ds.add_portal(
            iri, source_iri, target_iri, COPY_ALL, extra_ttl=f"<{iri}> cga:isTraversable false ."
        )
    else:
        ds.add_portal(iri, source_iri, target_iri, COPY_ALL)


def count_backend_reads(ds, monkeypatch):
    """Count the backend's ``query`` and ``ask`` calls from now on."""
    counts = {"query": 0, "ask": 0}
    for name in counts:
        original = getattr(ds.backend, name)

        def counted(*args, _name=name, _original=original, **kwargs):
            counts[_name] += 1
            return _original(*args, **kwargs)

        monkeypatch.setattr(ds.backend, name, counted)
    return counts


@pytest.mark.parametrize("n", [3, 9])
class TestTraversabilityQueryCount:
    """Discovery sets ``is_traversable`` with one query per call (holonic#70)."""

    @pytest.fixture
    def mixed(self, ds, n):
        """``n`` portals out of ``hub``, ``n`` into ``sink``, and a chain of ``n`` hops."""
        for name in ("hub", "sink"):
            ds.add_holon(f"urn:holon:{name}", name)
        for i in range(n + 1):
            ds.add_holon(f"urn:holon:leaf-{i}", f"leaf-{i}")
        for i in range(n):
            add_mixed_portal(ds, f"urn:portal:out-{i}", "urn:holon:hub", f"urn:holon:leaf-{i}", i)
            add_mixed_portal(ds, f"urn:portal:in-{i}", f"urn:holon:leaf-{i}", "urn:holon:sink", i)
            add_mixed_portal(
                ds, f"urn:portal:hop-{i}", f"urn:holon:leaf-{i}", f"urn:holon:leaf-{i + 1}", i
            )
        return ds

    def expected(self, prefix, positions):
        return {f"urn:portal:{prefix}-{i}": i % 3 == 0 for i in positions}

    def test_find_portals_from(self, mixed, n, monkeypatch):
        counts = count_backend_reads(mixed, monkeypatch)
        found = mixed.find_portals_from("urn:holon:hub")
        assert {str(p.iri): p.is_traversable for p in found} == self.expected("out", range(n))
        assert counts == {"query": 2, "ask": 0}

    def test_a_page_of_iter_portals_from(self, mixed, n, monkeypatch):
        counts = count_backend_reads(mixed, monkeypatch)
        page = list(mixed.iter_portals_from("urn:holon:hub", limit=2, offset=1))
        assert len(page) == 2
        expected = self.expected("out", range(n))
        assert all(p.is_traversable == expected[str(p.iri)] for p in page)
        assert counts == {"query": 2, "ask": 0}

    def test_find_portals_to(self, mixed, n, monkeypatch):
        counts = count_backend_reads(mixed, monkeypatch)
        found = mixed.find_portals_to("urn:holon:sink")
        assert {str(p.iri): p.is_traversable for p in found} == self.expected("in", range(n))
        assert counts == {"query": 2, "ask": 0}

    def test_find_path_including_blocked_portals(self, mixed, n, monkeypatch):
        counts = count_backend_reads(mixed, monkeypatch)
        path = mixed.find_path("urn:holon:leaf-0", f"urn:holon:leaf-{n}", include_blocked=True)
        assert {str(p.iri): p.is_traversable for p in path} == self.expected("hop", range(n))
        assert counts == {"query": 3, "ask": 0}

    def test_find_path(self, mixed, monkeypatch):
        counts = count_backend_reads(mixed, monkeypatch)
        path = mixed.find_path("urn:holon:leaf-0", "urn:holon:leaf-1")
        assert [str(p.iri) for p in path] == ["urn:portal:hop-0"]
        assert counts == {"query": 2, "ask": 0}

    def test_find_path_with_a_capability(self, mixed, monkeypatch):
        mixed.backend.parse_into(
            "urn:holon:leaf-0/boundary",
            "<urn:portal:hop-0> <urn:holonic:ontology:servesCapability> <urn:cap:c> .",
            "turtle",
        )
        counts = count_backend_reads(mixed, monkeypatch)
        path = mixed.find_path("urn:holon:leaf-0", "urn:holon:leaf-1", capability="urn:cap:c")
        assert [str(p.iri) for p in path] == ["urn:portal:hop-0"]
        assert counts == {"query": 2, "ask": 0}


EXT_ONTOLOGY = "urn:ext:ontology"

SUBCLASS_AXIOMS = """
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix cga:  <urn:holonic:ontology:> .
<urn:ext:MaintenancePortal> rdfs:subClassOf cga:SealedPortal .
<urn:ext:QuarantinePortal> rdfs:subClassOf <urn:ext:MaintenancePortal> .
<urn:ext:LinkPortal> rdfs:subClassOf cga:IconPortal .
<urn:ext:SeeAlsoPortal> rdfs:subClassOf <urn:ext:LinkPortal> .
"""

SUBCLASS_PORTALS = {
    "sealed-direct": "urn:ext:MaintenancePortal",
    "sealed-indirect": "urn:ext:QuarantinePortal",
    "icon-direct": "urn:ext:LinkPortal",
    "icon-indirect": "urn:ext:SeeAlsoPortal",
}


def add_subclass_fixture(ds, axioms_graph=EXT_ONTOLOGY):
    """One portal out of ``urn:holon:src`` per entry of ``SUBCLASS_PORTALS``.

    Each portal ``urn:portal:<name>`` leads to ``urn:holon:<name>`` and is
    typed only with its downstream class. The sealed ones carry a query that
    would inject the source's one triple; the icon ones carry none.
    """
    ds.backend.parse_into(axioms_graph, SUBCLASS_AXIOMS)
    ds.add_holon("urn:holon:src", "src")
    ds.add_interior("urn:holon:src", "<urn:x> a <urn:T> .")
    for name, portal_type in SUBCLASS_PORTALS.items():
        ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior(f"urn:holon:{name}", "")
        ds.add_portal(
            f"urn:portal:{name}",
            "urn:holon:src",
            f"urn:holon:{name}",
            COPY_ALL if name.startswith("sealed") else None,
            portal_type=portal_type,
        )


class TestPortalSubclassTraversability:
    """Subclasses of ``cga:SealedPortal`` and ``cga:IconPortal`` (holonic#71)."""

    AGENT = "urn:agent:test"

    @pytest.fixture
    def portals(self, ds):
        add_subclass_fixture(ds)
        return ds

    @pytest.mark.parametrize("name", ["sealed-direct", "sealed-indirect"])
    def test_find_path_skips_a_sealed_subclass(self, portals, name):
        assert portals.find_path("urn:holon:src", f"urn:holon:{name}") is None

    @pytest.mark.parametrize("name", ["sealed-direct", "sealed-indirect"])
    def test_find_path_includes_a_sealed_subclass_on_request(self, portals, name):
        path = portals.find_path("urn:holon:src", f"urn:holon:{name}", include_blocked=True)
        assert [str(p.iri) for p in path] == [f"urn:portal:{name}"]

    @pytest.mark.parametrize("name", ["sealed-direct", "sealed-indirect"])
    def test_traverse_a_sealed_subclass_raises(self, portals, name):
        with pytest.raises(SealedPortalError) as raised:
            portals.traverse("urn:holon:src", f"urn:holon:{name}")
        assert not raised.value.declared_not_traversable
        assert len(portals.backend.get_graph(f"urn:holon:{name}/interior")) == 0

    @pytest.mark.parametrize("name", ["sealed-direct", "sealed-indirect"])
    def test_traverse_portal_a_sealed_subclass_raises(self, portals, name):
        with pytest.raises(SealedPortalError):
            portals.traverse_portal(f"urn:portal:{name}")

    @pytest.mark.parametrize("name", ["icon-direct", "icon-indirect"])
    def test_find_path_crosses_an_icon_subclass(self, portals, name):
        path = portals.find_path("urn:holon:src", f"urn:holon:{name}")
        assert [str(p.iri) for p in path] == [f"urn:portal:{name}"]

    @pytest.mark.parametrize("name", ["icon-direct", "icon-indirect"])
    def test_traverse_an_icon_subclass_returns_empty_and_writes_nothing(self, portals, name):
        projected, _ = portals.traverse("urn:holon:src", f"urn:holon:{name}", agent_iri=self.AGENT)
        assert len(projected) == 0
        assert len(portals.backend.get_graph(f"urn:holon:{name}/interior")) == 0
        assert not portals.backend.ask(f"""
            PREFIX prov: <http://www.w3.org/ns/prov#>
            ASK {{ GRAPH ?g {{ <urn:holon:{name}> prov:wasDerivedFrom ?source }} }}
        """)

    def test_a_subclass_without_its_axiom_is_an_ordinary_portal(self, ds):
        ds.add_holon("urn:holon:s", "S")
        ds.add_interior("urn:holon:s", "<urn:x> a <urn:T> .")
        ds.add_holon("urn:holon:t", "T")
        ds.add_portal(
            "urn:portal:p",
            "urn:holon:s",
            "urn:holon:t",
            COPY_ALL,
            portal_type="urn:ext:MaintenancePortal",
        )
        projected, _ = ds.traverse("urn:holon:s", "urn:holon:t")
        assert len(projected) == 1

    @pytest.mark.parametrize("blocking", ["SealedPortal", "IconPortal"])
    def test_a_chain_split_across_graphs_is_not_followed(self, ds, blocking):
        ds.backend.parse_into(
            "urn:ext:ontology-a",
            "<urn:ext:QuarantinePortal> <http://www.w3.org/2000/01/rdf-schema#subClassOf> "
            "<urn:ext:MaintenancePortal> .",
        )
        ds.backend.parse_into(
            "urn:ext:ontology-b",
            "<urn:ext:MaintenancePortal> <http://www.w3.org/2000/01/rdf-schema#subClassOf> "
            f"<urn:holonic:ontology:{blocking}> .",
        )
        ds.add_holon("urn:holon:s", "S")
        ds.add_interior("urn:holon:s", "<urn:x> a <urn:T> .")
        ds.add_holon("urn:holon:t", "T")
        ds.add_portal(
            "urn:portal:p",
            "urn:holon:s",
            "urn:holon:t",
            COPY_ALL,
            portal_type="urn:ext:QuarantinePortal",
        )
        assert [str(p.iri) for p in ds.find_path("urn:holon:s", "urn:holon:t")] == ["urn:portal:p"]
        projected = ds.traverse_portal("urn:portal:p")
        assert len(projected) == 1
        projected, _ = ds.traverse("urn:holon:s", "urn:holon:t")
        assert len(projected) == 1


SEALED_SHAPE_MESSAGE = "SealedPortal should not carry a constructQuery"
ICON_SHAPE_MESSAGE = "IconPortal should not carry a constructQuery"


def traversable_among(ds, portal_iris):
    """The portals of ``portal_iris`` that discovery reports traversable."""
    from holonic import sparql as Q

    values = " ".join(f"<{iri}>" for iri in portal_iris)
    rows = ds.backend.query(Q.TRAVERSABLE_AMONG_TEMPLATE.format(portal_values=values))
    return {str(r["portal"]) for r in rows}


class TestPortalQueriesAgreeWithRegistryShapes:
    """The traversal queries and ``cga-shapes.ttl`` select the same portals (holonic#71)."""

    @pytest.fixture
    def declared(self, ds):
        """Every portal carries a query, so each sealed or icon shape reports its portal."""
        ds.backend.parse_into(ds.registry_iri, SUBCLASS_AXIOMS)
        ds.add_holon("urn:holon:src", "src")
        portal_types = {
            **SUBCLASS_PORTALS,
            "sealed-exact": "cga:SealedPortal",
            "icon-exact": "cga:IconPortal",
            "transform": "cga:TransformPortal",
            "unrelated": "urn:ext:AuditedPortal",
        }
        for name, portal_type in portal_types.items():
            ds.add_holon(f"urn:holon:{name}", name)
            ds.add_portal(
                f"urn:portal:{name}",
                "urn:holon:src",
                f"urn:holon:{name}",
                COPY_ALL,
                portal_type=portal_type,
            )
        return ds

    @staticmethod
    def shape_focus_nodes(ds, message):
        import pyshacl
        from rdflib import Namespace

        sh = Namespace("http://www.w3.org/ns/shacl#")
        _, report, _ = pyshacl.validate(
            ds.backend.get_graph(ds.registry_iri),
            shacl_graph=ds.backend.get_graph("urn:holonic:ontology:cga-shapes"),
            allow_infos=True,
            allow_warnings=True,
        )
        return {
            str(report.value(result, sh.focusNode))
            for result in report.subjects(sh.resultMessage, None)
            if message in str(report.value(result, sh.resultMessage))
        }

    @staticmethod
    def asked(ds, query):
        from rdflib import URIRef

        from holonic import sparql as Q

        portals = {str(r["portal"]) for r in ds.backend.query(Q.ALL_PORTALS)}
        return {p for p in portals if ds.backend.ask(query, portal=URIRef(p))}

    def test_sealed(self, declared):
        from holonic import sparql as Q

        expected = {
            "urn:portal:sealed-exact",
            "urn:portal:sealed-direct",
            "urn:portal:sealed-indirect",
        }
        all_portals = {str(r["portal"]) for r in declared.backend.query(Q.ALL_PORTALS)}
        traversable = {str(r["portal"]) for r in declared.backend.query(Q.TRAVERSABLE_PORTALS)}
        assert self.shape_focus_nodes(declared, SEALED_SHAPE_MESSAGE) == expected
        assert self.asked(declared, Q.IS_SEALED_PORTAL) == expected
        assert all_portals - traversable == expected
        assert all_portals - traversable_among(declared, all_portals) == expected

    def test_icon(self, declared):
        from holonic import sparql as Q

        expected = {
            "urn:portal:icon-exact",
            "urn:portal:icon-direct",
            "urn:portal:icon-indirect",
        }
        assert self.shape_focus_nodes(declared, ICON_SHAPE_MESSAGE) == expected
        assert self.asked(declared, Q.IS_ICON_PORTAL) == expected


class TestCapabilityPortals:
    """Portals restricted to the capability they serve (holonic#57)."""

    COPY_ALL = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"

    @pytest.fixture
    def capabilities(self, ds):
        """Two capabilities read from one source holon.

        Review reaches ``work`` in one hop; assess reaches it in two, through
        ``hop``, and alone reaches ``side``.
        """
        for name in ("src", "hop", "work", "side"):
            ds.add_holon(f"urn:holon:{name}", name)
        for iri, source, target, capability in (
            ("urn:portal:review", "src", "work", "review"),
            ("urn:portal:assess-1", "src", "hop", "assess"),
            ("urn:portal:assess-2", "hop", "work", "assess"),
            ("urn:portal:assess-side", "src", "side", "assess"),
        ):
            ds.add_portal(
                iri,
                f"urn:holon:{source}",
                f"urn:holon:{target}",
                self.COPY_ALL,
                extra_ttl=f"<{iri}> cga:servesCapability <urn:cap:{capability}> .",
            )
        return ds

    def test_find_path_without_capability_takes_the_shortest_route(self, capabilities):
        path = capabilities.find_path("urn:holon:src", "urn:holon:work")
        assert [str(p.iri) for p in path] == ["urn:portal:review"]

    def test_find_path_keeps_only_the_capability_portals(self, capabilities):
        path = capabilities.find_path(
            "urn:holon:src", "urn:holon:work", capability="urn:cap:assess"
        )
        assert [str(p.iri) for p in path] == ["urn:portal:assess-1", "urn:portal:assess-2"]

    def test_find_path_without_a_serving_route_returns_none(self, capabilities):
        assert (
            capabilities.find_path("urn:holon:src", "urn:holon:side", capability="urn:cap:review")
            is None
        )

    def test_find_portals_from_filters_by_capability(self, capabilities):
        review = capabilities.find_portals_from("urn:holon:src", capability="urn:cap:review")
        assess = capabilities.find_portals_from("urn:holon:src", capability="urn:cap:assess")
        assert [str(p.iri) for p in review] == ["urn:portal:review"]
        assert sorted(str(p.iri) for p in assess) == [
            "urn:portal:assess-1",
            "urn:portal:assess-side",
        ]

    def test_find_portals_from_pages_within_the_capability(self, capabilities):
        page = capabilities.find_portals_from(
            "urn:holon:src", capability="urn:cap:assess", limit=1, offset=1
        )
        assert len(page) == 1
        assert str(page[0].iri) in {"urn:portal:assess-1", "urn:portal:assess-side"}

    def test_serving_stated_outside_the_declaring_graph_is_ignored(self, capabilities):
        capabilities.add_interior(
            "urn:holon:side",
            "<urn:portal:review> <urn:holonic:ontology:servesCapability> <urn:cap:assess> .",
        )
        expected = ["urn:portal:assess-1", "urn:portal:assess-side"]
        found = capabilities.find_portals_from("urn:holon:src", capability="urn:cap:assess")
        iterated = capabilities.iter_portals_from("urn:holon:src", capability="urn:cap:assess")
        path = capabilities.find_path(
            "urn:holon:src", "urn:holon:work", capability="urn:cap:assess"
        )
        assert sorted(str(p.iri) for p in found) == expected
        assert sorted(str(p.iri) for p in iterated) == expected
        assert [str(p.iri) for p in path] == ["urn:portal:assess-1", "urn:portal:assess-2"]

    @pytest.mark.parametrize("declaring_graph", ["urn:holon:src/boundary", None])
    def test_serving_stated_later_in_a_declaring_graph_matches(self, ds, declaring_graph):
        ds.add_holon("urn:holon:src", "src")
        ds.add_holon("urn:holon:work", "work")
        ds.add_portal("urn:portal:late", "urn:holon:src", "urn:holon:work", self.COPY_ALL)
        ds.backend.parse_into(
            declaring_graph or ds.registry_iri,
            "<urn:portal:late> <urn:holonic:ontology:servesCapability> <urn:cap:late> .",
            "turtle",
        )
        found = ds.find_portals_from("urn:holon:src", capability="urn:cap:late")
        iterated = ds.iter_portals_from("urn:holon:src", capability="urn:cap:late")
        path = ds.find_path("urn:holon:src", "urn:holon:work", capability="urn:cap:late")
        assert [str(p.iri) for p in found] == ["urn:portal:late"]
        assert [str(p.iri) for p in iterated] == ["urn:portal:late"]
        assert [str(p.iri) for p in path] == ["urn:portal:late"]

    def test_traverse_path_follows_only_the_capability_portals(self, capabilities):
        capabilities.add_interior("urn:holon:src", "<urn:x> a <urn:T> .")
        hops = capabilities.traverse_path(
            "urn:holon:src", "urn:holon:work", capability="urn:cap:assess", validate=False
        )
        assert len(hops) == 2
        delivered = capabilities.backend.get_graph("urn:holon:work/interior")
        assert {(str(s), str(o)) for s, _, o in delivered} == {("urn:x", "urn:T")}
        assert not capabilities.backend.graph_exists("urn:holon:side/interior")

    def test_traverse_path_without_a_serving_route_raises(self, capabilities):
        with pytest.raises(ValueError, match="No path"):
            capabilities.traverse_path(
                "urn:holon:src", "urn:holon:side", capability="urn:cap:review"
            )

    def test_traverse_path_forwards_the_unscoped_opt_in(self, capabilities):
        with pytest.raises(ValueError, match="cannot be scoped"):
            capabilities.traverse_path("urn:holon:src", "urn:holon:work", validate=False)
        hops = capabilities.traverse_path(
            "urn:holon:src",
            "urn:holon:work",
            capability="urn:cap:review",
            unscoped_portals_allowed=True,
            validate=False,
        )
        assert len(hops) == 1
        assert len(hops[0][0]) > 0

    def test_unknown_capability_finds_nothing(self, capabilities):
        assert capabilities.find_portals_from("urn:holon:src", capability="urn:cap:none") == []
        assert (
            capabilities.find_path("urn:holon:src", "urn:holon:work", capability="urn:cap:none")
            is None
        )


CGA = "urn:holonic:ontology:"
CGA_PORTAL = f"{CGA}Portal"
SERVES = f"<{CGA}servesCapability>"


def states(ds, graph_iri, triple):
    return ds.backend.ask(f"ASK {{ GRAPH <{graph_iri}> {{ {triple} }} }}")


class TestCapabilityDeclarations:
    """Capabilities checked on write and matched per declaration (holonic#72)."""

    COPY_ALL = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
    SRC = "urn:holon:src"

    @pytest.fixture
    def holons(self, ds):
        for name in ("src", "a", "b"):
            ds.add_holon(f"urn:holon:{name}", name)
        return ds

    def declare(self, ds, method, **kwargs):
        """Declare ``urn:portal:p`` from ``src`` as a portal or a template."""
        if method == "add_portal":
            ds.add_portal("urn:portal:p", self.SRC, "urn:holon:a", self.COPY_ALL, **kwargs)
        else:
            ds.add_portal_template("urn:portal:p", "urn:holon:a", self.SRC, self.COPY_ALL, **kwargs)

    def nothing_written(self, ds):
        return not ds.backend.ask("ASK { GRAPH ?g { <urn:portal:p> ?p ?o } }")

    def test_add_portal_writes_capabilities_to_boundary_and_registry(self, holons):
        holons.add_portal(
            "urn:portal:p",
            self.SRC,
            "urn:holon:a",
            self.COPY_ALL,
            capabilities=["urn:cap:x", "urn:cap:y"],
        )
        for graph in (f"{self.SRC}/boundary", holons.registry_iri):
            for capability in ("urn:cap:x", "urn:cap:y"):
                assert states(holons, graph, f"<urn:portal:p> {SERVES} <{capability}>")
        found = holons.find_portals_from(self.SRC, capability="urn:cap:y")
        assert [str(p.iri) for p in found] == ["urn:portal:p"]

    @pytest.mark.parametrize("value", [Literal("urn:cap:x"), BNode()])
    @pytest.mark.parametrize("method", ["add_portal", "add_portal_template"])
    def test_a_capability_that_is_not_an_iri_is_refused(self, holons, method, value):
        with pytest.raises(ValueError, match="capabilities"):
            self.declare(holons, method, capabilities=[value])
        assert self.nothing_written(holons)

    @pytest.mark.parametrize("method", ["add_portal", "add_portal_template"])
    def test_a_single_string_for_capabilities_is_refused(self, holons, method):
        with pytest.raises(TypeError, match="iterable"):
            self.declare(holons, method, capabilities="urn:cap:x")
        assert self.nothing_written(holons)

    @pytest.mark.parametrize(
        "value",
        [
            '"urn:cap:x"',
            '"urn:cap:x"^^<http://www.w3.org/2001/XMLSchema#anyURI>',
            "[ a cga:Capability ]",
        ],
    )
    @pytest.mark.parametrize("method", ["add_portal", "add_portal_template"])
    def test_a_capability_in_extra_ttl_that_is_not_an_iri_is_refused(self, holons, method, value):
        extra_ttl = f"<urn:portal:p> cga:servesCapability <urn:cap:ok>, {value} ."
        with pytest.raises(ValueError, match="servesCapability"):
            self.declare(holons, method, extra_ttl=extra_ttl)
        assert self.nothing_written(holons)

    def test_capability_path_uses_only_the_declaration_that_serves_it(self, holons):
        holons.add_portal(
            "urn:portal:p",
            self.SRC,
            "urn:holon:a",
            self.COPY_ALL,
            extra_ttl=f"<urn:portal:p> {SERVES} <urn:cap:c> .",
        )
        holons.backend.parse_into(
            "urn:graph:elsewhere",
            "<urn:portal:p> <urn:holonic:ontology:sourceHolon> <urn:holon:src> ;"
            " <urn:holonic:ontology:targetHolon> <urn:holon:b> .",
            "turtle",
        )
        assert holons.find_path(self.SRC, "urn:holon:b", capability="urn:cap:c") is None
        to_a = holons.find_path(self.SRC, "urn:holon:a", capability="urn:cap:c")
        assert [p.target_iri for p in to_a] == ["urn:holon:a"]
        serving = holons.find_portals_from(self.SRC, capability="urn:cap:c")
        assert [p.target_iri for p in serving] == ["urn:holon:a"]
        assert [p.target_iri for p in holons.find_path(self.SRC, "urn:holon:b")] == ["urn:holon:b"]

    def test_traverse_path_crosses_only_the_declaration_that_serves_the_capability(self, holons):
        holons.add_portal(
            "urn:portal:p",
            self.SRC,
            "urn:holon:a",
            self.COPY_ALL,
            extra_ttl=f"<urn:portal:p> {SERVES} <urn:cap:c> .",
        )
        holons.backend.parse_into(
            "urn:graph:elsewhere",
            "<urn:portal:p> <urn:holonic:ontology:sourceHolon> <urn:holon:src> ;"
            " <urn:holonic:ontology:targetHolon> <urn:holon:b> .",
            "turtle",
        )
        holons.add_interior(self.SRC, "<urn:x> a <urn:T> .")
        with pytest.raises(ValueError, match="No path"):
            holons.traverse_path(self.SRC, "urn:holon:b", capability="urn:cap:c", validate=False)
        assert not holons.backend.graph_exists("urn:holon:b/interior")

    def test_portal_info_lists_the_capabilities_its_declaration_serves(self, holons):
        holons.add_portal(
            "urn:portal:1",
            self.SRC,
            "urn:holon:a",
            self.COPY_ALL,
            extra_ttl=f"<urn:portal:1> {SERVES} <urn:cap:y>, <urn:cap:x> .",
        )
        holons.add_portal("urn:portal:2", "urn:holon:a", "urn:holon:b", self.COPY_ALL)
        holons.add_interior("urn:holon:b", f"<urn:portal:2> {SERVES} <urn:cap:z> .")
        holons.backend.parse_into(
            holons.registry_iri, f'<urn:portal:1> {SERVES} "urn:cap:w" .', "turtle"
        )
        served = ("urn:cap:x", "urn:cap:y")
        assert [p.capabilities for p in holons.find_portals_from(self.SRC)] == [served]
        assert [p.capabilities for p in holons.iter_portals_from(self.SRC)] == [served]
        assert [p.capabilities for p in holons.find_portals_to("urn:holon:a")] == [served]
        assert [p.capabilities for p in holons.iter_portals_to("urn:holon:a")] == [served]
        assert holons.find_portal(self.SRC, "urn:holon:a").capabilities == served
        path = holons.find_path(self.SRC, "urn:holon:b")
        assert [p.capabilities for p in path] == [served, ()]
        serving_x = holons.find_portals_from(self.SRC, capability="urn:cap:x")
        assert [p.capabilities for p in serving_x] == [served]

    def test_portal_info_serves_no_capability_by_default(self):
        assert PortalInfo("urn:portal:p", "urn:holon:s", "urn:holon:t").capabilities == ()

    def test_portals_from_a_holon_page_by_portal(self, holons):
        holons.add_portal(
            "urn:portal:1",
            self.SRC,
            "urn:holon:a",
            self.COPY_ALL,
            extra_ttl=f"<urn:portal:1> a <urn:ex:Special> ; {SERVES} <urn:cap:x>, <urn:cap:y> .",
        )
        holons.add_portal(
            "urn:portal:2",
            self.SRC,
            "urn:holon:b",
            self.COPY_ALL,
            extra_ttl=f"<urn:portal:2> {SERVES} <urn:cap:x> .",
        )
        assert [str(p.iri) for p in holons.find_portals_from(self.SRC)] == [
            "urn:portal:1",
            "urn:portal:2",
        ]
        for capability in (None, "urn:cap:x"):
            pages = [
                holons.find_portals_from(self.SRC, limit=1, offset=n, capability=capability)
                for n in (0, 1, 2)
            ]
            assert [[str(p.iri) for p in page] for page in pages] == [
                ["urn:portal:1"],
                ["urn:portal:2"],
                [],
            ]

    def test_portals_to_a_holon_page_by_portal(self, holons):
        holons.add_portal(
            "urn:portal:1",
            self.SRC,
            "urn:holon:b",
            self.COPY_ALL,
            extra_ttl="<urn:portal:1> a <urn:ex:Special> .",
        )
        holons.add_portal("urn:portal:2", "urn:holon:a", "urn:holon:b", self.COPY_ALL)
        assert [str(p.iri) for p in holons.find_portals_to("urn:holon:b")] == [
            "urn:portal:1",
            "urn:portal:2",
        ]
        pages = [holons.find_portals_to("urn:holon:b", limit=1, offset=n) for n in (0, 1, 2)]
        assert [[str(p.iri) for p in page] for page in pages] == [
            ["urn:portal:1"],
            ["urn:portal:2"],
            [],
        ]

    def test_discovery_orders_portals_by_iri(self, holons):
        for portal, source, target in (
            ("urn:portal:c", self.SRC, "urn:holon:b"),
            ("urn:portal:a", self.SRC, "urn:holon:b"),
            ("urn:portal:b", "urn:holon:a", "urn:holon:b"),
        ):
            holons.add_portal(portal, source, target, self.COPY_ALL)
        holons.backend.parse_into(
            "urn:graph:elsewhere",
            "<urn:portal:a> <urn:holonic:ontology:sourceHolon> <urn:holon:src> ;"
            " <urn:holonic:ontology:targetHolon> <urn:holon:a> .",
            "turtle",
        )
        from_src = holons.find_portals_from(self.SRC)
        into_b = holons.find_portals_to("urn:holon:b")
        assert [(str(p.iri), p.target_iri) for p in from_src] == [
            ("urn:portal:a", "urn:holon:a"),
            ("urn:portal:a", "urn:holon:b"),
            ("urn:portal:c", "urn:holon:b"),
        ]
        assert [(str(p.iri), p.source_iri) for p in into_b] == [
            ("urn:portal:a", self.SRC),
            ("urn:portal:b", "urn:holon:a"),
            ("urn:portal:c", self.SRC),
        ]

    def test_folded_portals_are_sorted_whatever_the_row_order(self):
        rows = [
            {"portal": "urn:portal:b", "source": "urn:holon:s", "target": "urn:holon:t"},
            {"portal": "urn:portal:a", "source": "urn:holon:s", "target": "urn:holon:u"},
            {"portal": "urn:portal:a", "source": "urn:holon:s", "target": "urn:holon:t"},
        ]
        for ordered in (rows, rows[::-1]):
            assert [(p.iri, p.target_iri) for p in _portal_infos(ordered)] == [
                ("urn:portal:a", "urn:holon:t"),
                ("urn:portal:a", "urn:holon:u"),
                ("urn:portal:b", "urn:holon:t"),
            ]

    def test_folded_fields_do_not_depend_on_the_row_order(self):
        edge = {"portal": "urn:portal:p", "source": "urn:holon:s", "target": "urn:holon:t"}
        rows = [
            {**edge, "portalType": CGA_PORTAL, "label": "zeta", "query": "Q2"},
            {**edge, "portalType": f"{CGA}TransformPortal", "label": "alpha", "query": "Q1"},
            {**edge, "portalType": "urn:ex:Special"},
        ]
        for ordered in (rows, rows[::-1]):
            (portal,) = _portal_infos(ordered)
            assert (portal.portal_type, portal.label, portal.construct_query) == (
                "urn:ex:Special",
                "alpha",
                "Q1",
            )
            (classified,) = _portal_infos(ordered, portal_classes={f"{CGA}TransformPortal"})
            assert classified.portal_type == f"{CGA}TransformPortal"

    def test_a_portal_typed_only_portal_has_no_portal_type(self):
        edge = {"portal": "urn:portal:p", "source": "urn:holon:s", "target": "urn:holon:t"}
        (only_base,) = _portal_infos([{**edge, "portalType": CGA_PORTAL}])
        assert only_base.portal_type is None

    def test_a_portal_typed_portal_and_sealed_reports_sealed(self, holons):
        holons.add_portal(
            "urn:portal:p",
            self.SRC,
            "urn:holon:a",
            portal_type="cga:SealedPortal",
            label="zeta",
            extra_ttl='<urn:portal:p> a cga:Portal ; rdfs:label "alpha" .',
        )
        found = [
            *holons.find_portals_from(self.SRC),
            *holons.find_portals_to("urn:holon:a"),
            holons.find_portal(self.SRC, "urn:holon:a"),
            *holons.find_path(self.SRC, "urn:holon:a", include_blocked=True),
        ]
        assert {(p.portal_type, p.label) for p in found} == {(f"{CGA}SealedPortal", "alpha")}


def discovered(ds, source_iri, target_iri):
    """The portals from ``source_iri`` to ``target_iri`` as each discovery method returns them."""
    return {
        "find_portals_from": [
            p for p in ds.find_portals_from(source_iri) if p.target_iri == target_iri
        ],
        "iter_portals_from": [
            p for p in ds.iter_portals_from(source_iri) if p.target_iri == target_iri
        ],
        "find_portals_to": [
            p for p in ds.find_portals_to(target_iri) if p.source_iri == source_iri
        ],
        "iter_portals_to": [
            p for p in ds.iter_portals_to(target_iri) if p.source_iri == source_iri
        ],
        "find_portal": [ds.find_portal(source_iri, target_iri)],
        "find_path": ds.find_path(source_iri, target_iri, include_blocked=True),
    }


class TestOnePortalIriOnePair:
    """``add_portal`` refuses a portal IRI already declared between other holons (holonic#72)."""

    SRC = "urn:holon:src"

    @pytest.fixture
    def holons(self, ds):
        for name in ("src", "a", "b"):
            ds.add_holon(f"urn:holon:{name}", name)
        return ds

    def mentions(self, ds, term):
        return ds.backend.ask(f"ASK {{ GRAPH ?g {{ <urn:portal:p> ?p {term} }} }}")

    @pytest.mark.parametrize("graphs", [("urn:graph:1", "urn:graph:2"), (None, None)])
    def test_a_second_target_is_refused(self, holons, graphs):
        first, second = graphs
        holons.add_portal(
            "urn:portal:p",
            self.SRC,
            "urn:holon:a",
            COPY_ALL,
            capabilities=["urn:cap:c"],
            graph_iri=first,
        )
        with pytest.raises(ValueError, match="already declared"):
            holons.add_portal("urn:portal:p", self.SRC, "urn:holon:b", COPY_ALL, graph_iri=second)
        assert not self.mentions(holons, "<urn:holon:b>")
        assert second is None or not holons.backend.graph_exists(second)
        assert holons.find_path(self.SRC, "urn:holon:b", capability="urn:cap:c") is None
        assert holons.find_path(self.SRC, "urn:holon:b") is None

    def test_a_second_source_is_refused(self, holons):
        holons.add_portal("urn:portal:p", self.SRC, "urn:holon:b", COPY_ALL)
        with pytest.raises(ValueError, match="already declared"):
            holons.add_portal("urn:portal:p", "urn:holon:a", "urn:holon:b", COPY_ALL)
        assert not self.mentions(holons, "<urn:holon:a>")
        assert not holons.backend.graph_exists("urn:holon:a/boundary")

    def test_a_declaration_written_outside_the_library_counts(self, holons):
        holons.backend.parse_into(
            "urn:graph:elsewhere",
            "<urn:portal:p> <urn:holonic:ontology:sourceHolon> <urn:holon:src> ;"
            " <urn:holonic:ontology:targetHolon> <urn:holon:a> .",
            "turtle",
        )
        with pytest.raises(ValueError, match="already declared"):
            holons.add_portal("urn:portal:p", self.SRC, "urn:holon:b", COPY_ALL)
        assert not self.mentions(holons, "<urn:holon:b>")

    def test_the_same_pair_again_adds_to_the_declaration(self, holons):
        holons.add_portal(
            "urn:portal:p",
            self.SRC,
            "urn:holon:a",
            COPY_ALL,
            capabilities=["urn:cap:x"],
            label="zeta",
        )
        holons.add_portal(
            "urn:portal:p",
            self.SRC,
            "urn:holon:a",
            COPY_ALL,
            capabilities=["urn:cap:y"],
            label="alpha",
        )
        (portal,) = holons.find_portals_from(self.SRC)
        assert (portal.label, portal.capabilities) == ("alpha", ("urn:cap:x", "urn:cap:y"))


class TestPortalTypeOfDiscoveredPortals:
    """``portal_type`` is None for ``cga:Portal`` alone and prefers a portal class (holonic#72)."""

    SRC = "urn:holon:src"

    @pytest.fixture
    def holons(self, ds):
        for name in ("src", "a"):
            ds.add_holon(f"urn:holon:{name}", name)
        return ds

    def portal_types(self, ds):
        return {
            method: [p.portal_type for p in found]
            for method, found in discovered(ds, self.SRC, "urn:holon:a").items()
        }

    def test_a_portal_typed_only_portal_has_no_portal_type(self, holons):
        holons.add_portal(
            "urn:portal:p", self.SRC, "urn:holon:a", COPY_ALL, portal_type="cga:Portal"
        )
        assert set(map(tuple, self.portal_types(holons).values())) == {(None,)}

    def test_a_portal_class_is_preferred_to_a_smaller_type_of_another_kind(self, holons):
        holons.add_portal(
            "urn:portal:p",
            self.SRC,
            "urn:holon:a",
            portal_type="cga:SealedPortal",
            extra_ttl="<urn:portal:p> a <http://www.w3.org/2002/07/owl#NamedIndividual> .",
        )
        assert set(map(tuple, self.portal_types(holons).values())) == {(f"{CGA}SealedPortal",)}

    def test_a_downstream_portal_class_is_recognized_through_its_axioms(self, holons):
        holons.backend.parse_into(
            EXT_ONTOLOGY,
            f"""
            @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
            <urn:ext:NeuralPortal> rdfs:subClassOf <{CGA}TransformPortal> .
            <{CGA}TransformPortal> rdfs:subClassOf <{CGA}Portal> .
            """,
            "turtle",
        )
        holons.add_portal(
            "urn:portal:p",
            self.SRC,
            "urn:holon:a",
            COPY_ALL,
            portal_type="urn:ext:NeuralPortal",
            extra_ttl="<urn:portal:p> a <http://www.w3.org/2002/07/owl#NamedIndividual> .",
        )
        assert set(map(tuple, self.portal_types(holons).values())) == {("urn:ext:NeuralPortal",)}

    def test_without_a_recognized_class_the_smallest_type_is_reported(self, holons):
        holons.add_portal(
            "urn:portal:p",
            self.SRC,
            "urn:holon:a",
            COPY_ALL,
            portal_type="urn:ext:Unknown",
            extra_ttl="<urn:portal:p> a <http://www.w3.org/2002/07/owl#NamedIndividual> .",
        )
        assert set(map(tuple, self.portal_types(holons).values())) == {
            ("http://www.w3.org/2002/07/owl#NamedIndividual",)
        }


class TestTraversalRunsTheReportedQuery:
    """Traversal runs the CONSTRUCT that ``construct_query`` reports (holonic#72)."""

    LARGER = "CONSTRUCT { ?s a <urn:ex:Two> } WHERE { ?s a <urn:T> }"
    SMALLER = "CONSTRUCT { ?s a <urn:ex:One> } WHERE { ?s a <urn:T> }"

    @pytest.fixture
    def two_queries(self, ds):
        for name in ("src", "a"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior("urn:holon:src", "<urn:x> a <urn:T> .")
        for query in (self.LARGER, self.SMALLER):
            ds.add_portal("urn:portal:p", "urn:holon:src", "urn:holon:a", query)
        return ds

    def test_traverse_portal_runs_the_smallest_query(self, two_queries):
        assert two_queries.find_portal("urn:holon:src", "urn:holon:a").construct_query == (
            self.SMALLER
        )
        projected = two_queries.traverse_portal("urn:portal:p")
        assert {str(o) for o in projected.objects()} == {"urn:ex:One"}

    def test_traverse_injects_the_smallest_query_result(self, two_queries):
        two_queries.traverse("urn:holon:src", "urn:holon:a", validate=False)
        delivered = two_queries.backend.get_graph("urn:holon:a/interior")
        assert {str(o) for o in delivered.objects()} == {"urn:ex:One"}


class TestDiscoveryOrderDoesNotFollowInsertion:
    """Pages and ``find_portal`` follow IRI order when portals are added in reverse (holonic#72)."""

    SRC = "urn:holon:src"
    PORTALS = [f"urn:portal:{i}" for i in range(6)]

    @pytest.fixture
    def reversed_portals(self, ds):
        """One portal per entry of ``PORTALS``, added in reverse IRI order.

        ``urn:portal:<i>`` leads from ``src`` to ``urn:holon:t<i>``, serves
        ``urn:cap:c``, and has a twin ``urn:portal:<i>-in`` from
        ``urn:holon:t<i>`` into ``sink``.
        """
        ds.add_holon(self.SRC, "src")
        ds.add_holon("urn:holon:sink", "sink")
        for i in reversed(range(len(self.PORTALS))):
            ds.add_holon(f"urn:holon:t{i}", f"t{i}")
            ds.add_portal(
                self.PORTALS[i],
                self.SRC,
                f"urn:holon:t{i}",
                COPY_ALL,
                capabilities=["urn:cap:c"],
            )
            ds.add_portal(f"{self.PORTALS[i]}-in", f"urn:holon:t{i}", "urn:holon:sink", COPY_ALL)
        return ds

    def pages(self, method, *args, **kwargs):
        return [
            str(p.iri)
            for n in range(len(self.PORTALS) + 1)
            for p in method(*args, limit=1, offset=n, **kwargs)
        ]

    def test_pages_from_a_holon(self, reversed_portals):
        ds = reversed_portals
        assert self.pages(ds.find_portals_from, self.SRC) == self.PORTALS
        assert self.pages(ds.find_portals_from, self.SRC, capability="urn:cap:c") == self.PORTALS

    def test_pages_into_a_holon(self, reversed_portals):
        expected = [f"{p}-in" for p in self.PORTALS]
        assert self.pages(reversed_portals.find_portals_to, "urn:holon:sink") == expected

    def test_find_portal_returns_the_smallest_iri(self, ds):
        for name in ("src", "a"):
            ds.add_holon(f"urn:holon:{name}", name)
        for portal in reversed(self.PORTALS):
            ds.add_portal(portal, self.SRC, "urn:holon:a", COPY_ALL)
        assert ds.find_portal(self.SRC, "urn:holon:a").iri == self.PORTALS[0]


class TestCapabilitiesComeFromTheDeclaringGraph:
    """``PortalInfo.capabilities`` ignores a triple stated outside the declaration (holonic#72)."""

    def test_a_capability_stated_in_another_graph_is_not_listed(self, ds):
        for name in ("src", "a"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_portal(
            "urn:portal:p", "urn:holon:src", "urn:holon:a", COPY_ALL, capabilities=["urn:cap:x"]
        )
        ds.add_interior("urn:holon:a", f"<urn:portal:p> {SERVES} <urn:cap:stray> .")
        found = discovered(ds, "urn:holon:src", "urn:holon:a")
        assert {method: [p.capabilities for p in portals] for method, portals in found.items()} == {
            method: [("urn:cap:x",)] for method in found
        }
        serving = ds.find_portals_from("urn:holon:src", capability="urn:cap:x")
        assert [p.capabilities for p in serving] == [("urn:cap:x",)]


TEMPLATE = "urn:template:records"
TEMPLATE_QUERY = "CONSTRUCT { ?r a <urn:ex:Input> } WHERE { ?r a <urn:ex:Record> }"
PROV = "http://www.w3.org/ns/prov#"


def add_template_fixture(ds):
    """A source holon read by a template that a separate service holon offers.

    ``run-1`` and ``run-2`` stand for per-run working holons; nothing in the
    fixture links them to the source.
    """
    ds.add_holon("urn:holon:records", "Records")
    ds.add_interior(
        "urn:holon:records",
        "<urn:rec:1> a <urn:ex:Record> . <urn:rec:2> a <urn:ex:Record> .",
    )
    ds.add_holon("urn:holon:review", "Review service")
    for name in ("run-1", "run-2"):
        ds.add_holon(f"urn:holon:{name}", name)
    ds.add_portal_template(
        TEMPLATE,
        "urn:holon:review",
        "urn:holon:records",
        TEMPLATE_QUERY,
        capabilities=["urn:cap:review"],
    )


def graph_triples(ds, graph_iri):
    if not ds.backend.graph_exists(graph_iri):
        return set()
    return set(ds.backend.get_graph(graph_iri))


def activity_into(ds, target_iri):
    rows = ds.backend.query(f"""
        PREFIX prov: <{PROV}>
        SELECT ?activity WHERE {{
            GRAPH ?g {{ ?activity a prov:Activity ; prov:generated <{target_iri}> }}
        }}
    """)
    assert len(rows) == 1
    return str(rows[0]["activity"])


class TestPortalTemplates:
    """A template traversed into targets bound per call (holonic#60)."""

    AGENT = "urn:agent:run"

    @pytest.fixture
    def templated(self, ds):
        add_template_fixture(ds)
        return ds

    def test_declaration_is_discoverable_by_capability(self, templated):
        templated.add_portal_template(
            "urn:template:other",
            "urn:holon:review",
            "urn:holon:records",
            TEMPLATE_QUERY,
            source_layer="cga:InteriorRole",
            capabilities=["urn:cap:other"],
        )
        assert [t.iri for t in templated.find_portal_templates()] == [
            "urn:template:other",
            TEMPLATE,
        ]
        serving = templated.find_portal_templates(capability="urn:cap:review")
        assert [t.iri for t in serving] == [TEMPLATE]
        assert serving[0].source_iri == "urn:holon:records"
        assert serving[0].construct_query == TEMPLATE_QUERY
        other = templated.get_portal_template("urn:template:other")
        assert other.source_layer == "urn:holonic:ontology:InteriorRole"
        assert templated.get_portal_template("urn:template:missing") is None

    def test_declaration_is_written_to_the_offering_holon(self, templated):
        assert templated.backend.ask(f"""
            PREFIX cga: <urn:holonic:ontology:>
            ASK {{ GRAPH <urn:holon:review/boundary> {{
                <{TEMPLATE}> a cga:PortalTemplate ;
                    cga:sourceHolon <urn:holon:records> ;
                    cga:servesCapability <urn:cap:review> .
            }} }}
        """)
        assert not templated.backend.graph_exists("urn:holon:records/boundary")

    def test_traversals_into_two_targets_inject_into_each(self, templated):
        for target in ("urn:holon:run-1", "urn:holon:run-2"):
            projected, _ = templated.traverse_template(TEMPLATE, target, agent_iri=self.AGENT)
            assert len(projected) == 2
            assert len(graph_triples(templated, f"{target}/interior")) == 2

    def test_traversals_leave_no_residue_in_the_source_or_declaration(self, templated):
        """Two runs of one template, as two concurrent working holons would."""
        records = {
            g: graph_triples(templated, g)
            for g in ("urn:holon:records/boundary", "urn:holon:records/interior")
        }
        declaration = graph_triples(templated, "urn:holon:review/boundary")
        registry = graph_triples(templated, templated.registry_iri)

        templated.traverse_template(TEMPLATE, "urn:holon:run-1", agent_iri=self.AGENT)
        templated.traverse_template(TEMPLATE, "urn:holon:run-2", agent_iri=self.AGENT)

        for graph_iri, before in records.items():
            assert graph_triples(templated, graph_iri) == before
        assert graph_triples(templated, "urn:holon:review/boundary") == declaration
        assert not templated.backend.ask("""
            PREFIX cga: <urn:holonic:ontology:>
            ASK { GRAPH ?g { ?portal cga:targetHolon ?target } }
        """)
        added = graph_triples(templated, templated.registry_iri) - registry
        assert all(str(s).startswith("urn:holon:run-") for s, _, _ in added)
        assert not {TEMPLATE, "urn:holon:records"} & {str(o) for _, _, o in added}

    def test_activity_names_the_template_target_and_plan(self, templated):
        templated.traverse_template(TEMPLATE, "urn:holon:run-1", agent_iri=self.AGENT)
        assert templated.backend.ask(f"""
            PREFIX prov: <{PROV}>
            ASK {{ GRAPH <urn:holon:run-1/context> {{
                ?activity a prov:Activity ;
                    prov:used <{TEMPLATE}> , <urn:holon:records> ;
                    prov:generated <urn:holon:run-1> ;
                    prov:wasAssociatedWith <{self.AGENT}> ;
                    prov:qualifiedAssociation ?association .
                ?association a prov:Association ;
                    prov:agent <{self.AGENT}> ;
                    prov:hadPlan <{TEMPLATE}> .
                <urn:holon:run-1> prov:wasDerivedFrom <urn:holon:records> .
            }} }}
        """)

    def test_audit_reads_the_source_holon_not_the_template(self, templated):
        templated.traverse_template(TEMPLATE, "urn:holon:run-1", agent_iri=self.AGENT)
        trail = templated.collect_audit_trail(kind="traversal")
        assert [(t.source_iri, t.target_iri) for t in trail.traversals] == [
            ("urn:holon:records", "urn:holon:run-1")
        ]
        activity = templated.get_activity(trail.traversals[0].activity_iri)
        assert activity.source_iri == "urn:holon:records"
        assert templated.last_traversal("urn:holon:run-1").source_iri == "urn:holon:records"

    def test_rollback_removes_one_targets_injection(self, templated):
        templated.traverse_template(TEMPLATE, "urn:holon:run-1", agent_iri=self.AGENT)
        templated.traverse_template(TEMPLATE, "urn:holon:run-2", agent_iri=self.AGENT)
        removed = templated.rollback_traversal(activity_into(templated, "urn:holon:run-1"))
        assert removed == 2
        assert graph_triples(templated, "urn:holon:run-1/interior") == set()
        assert len(graph_triples(templated, "urn:holon:run-2/interior")) == 2

    def test_fail_on_breach_removes_the_injection(self, templated):
        from holonic.model import MembraneBreachError

        templated.add_boundary(
            "urn:holon:run-1",
            "<urn:shape:Input> a sh:NodeShape ; sh:targetClass <urn:ex:Input> ; "
            "sh:property [ sh:path rdfs:label ; sh:minCount 1 ] .",
        )
        with pytest.raises(MembraneBreachError):
            templated.traverse_template(TEMPLATE, "urn:holon:run-1", fail_on_breach=True)
        assert graph_triples(templated, "urn:holon:run-1/interior") == set()

    def test_source_layer_selects_the_interior_over_a_projection(self, templated):
        templated.add_projection("urn:holon:records", "<urn:rec:public> a <urn:ex:Record> .")
        projected, _ = templated.traverse_template(TEMPLATE, "urn:holon:run-1", validate=False)
        assert {str(s) for s in projected.subjects()} == {"urn:rec:public"}

        templated.add_portal_template(
            "urn:template:interior",
            "urn:holon:review",
            "urn:holon:records",
            TEMPLATE_QUERY,
            source_layer="cga:InteriorRole",
        )
        projected, _ = templated.traverse_template(
            "urn:template:interior", "urn:holon:run-2", validate=False
        )
        assert {str(s) for s in projected.subjects()} == {"urn:rec:1", "urn:rec:2"}

    def test_discovery_and_path_finding_never_return_a_template(self, templated):
        templated.add_portal_template(
            "urn:template:malformed",
            "urn:holon:review",
            "urn:holon:records",
            TEMPLATE_QUERY,
            extra_ttl="<urn:template:malformed> cga:targetHolon <urn:holon:run-1> .",
        )
        assert templated.find_portals_from("urn:holon:records") == []
        assert templated.find_portals_to("urn:holon:run-1") == []
        assert templated.find_portal("urn:holon:records", "urn:holon:run-1") is None
        assert templated.find_path("urn:holon:records", "urn:holon:run-1") is None
        assert (
            templated.find_path("urn:holon:records", "urn:holon:run-1", include_blocked=True)
            is None
        )
        assert templated.list_portals() == []
        with pytest.raises(ValueError, match="No direct portal"):
            templated.traverse("urn:holon:records", "urn:holon:run-1")

    def test_traverse_template_rejects_a_portal(self, ds_with_holons):
        with pytest.raises(ValueError, match="Portal template urn:portal:src-to-tgt not found"):
            ds_with_holons.traverse_template("urn:portal:src-to-tgt", "urn:holon:target")

    def test_remove_holon_removes_templates_reading_it(self, templated):
        templated.remove_holon("urn:holon:records")
        assert templated.find_portal_templates() == []

    def test_remove_portal_template(self, templated):
        assert templated.remove_portal_template(TEMPLATE)
        assert templated.find_portal_templates() == []
        assert not templated.remove_portal_template(TEMPLATE)

    def test_capability_stated_outside_the_declaring_graph_is_ignored(self, templated):
        templated.add_portal_template(
            "urn:template:other", "urn:holon:review", "urn:holon:records", TEMPLATE_QUERY
        )
        templated.add_interior(
            "urn:holon:run-1",
            "<urn:template:other> <urn:holonic:ontology:servesCapability> <urn:cap:review> .",
        )
        serving = templated.find_portal_templates(capability="urn:cap:review")
        assert [t.iri for t in serving] == [TEMPLATE]

    @pytest.mark.parametrize("declaring_graph", ["urn:holon:review/boundary", None])
    def test_capability_stated_later_in_a_declaring_graph_matches(self, templated, declaring_graph):
        templated.backend.parse_into(
            declaring_graph or templated.registry_iri,
            f"<{TEMPLATE}> <urn:holonic:ontology:servesCapability> <urn:cap:late> .",
            "turtle",
        )
        serving = templated.find_portal_templates(capability="urn:cap:late")
        assert [t.iri for t in serving] == [TEMPLATE]

    def test_traverse_portal_rejects_a_template(self, templated):
        with pytest.raises(ValueError, match="is a cga:PortalTemplate.*traverse_template"):
            templated.traverse_portal(TEMPLATE, inject_into="urn:holon:run-1/interior")
        assert graph_triples(templated, "urn:holon:run-1/interior") == set()

    def test_remove_portal_leaves_a_template(self, templated):
        assert not templated.remove_portal(TEMPLATE)
        assert [t.iri for t in templated.find_portal_templates()] == [TEMPLATE]

    def test_remove_portal_template_leaves_a_portal(self, ds_with_holons):
        assert not ds_with_holons.remove_portal_template("urn:portal:src-to-tgt")
        assert ds_with_holons.find_portal("urn:holon:source", "urn:holon:target") is not None


class TestTraversalSpecificationProvenance:
    """A portal traversal names its portal, and old activities still roll back."""

    AGENT = "urn:agent:test"

    OTHER_QUERY = "CONSTRUCT { ?r <urn:ex:other> 'x' } WHERE { ?r a <urn:ex:Record> }"

    def test_portal_traversal_names_the_portal(self, ds_with_holons):
        ds_with_holons.traverse(
            "urn:holon:source", "urn:holon:target", validate=False, agent_iri=self.AGENT
        )
        assert ds_with_holons.backend.ask(f"""
            PREFIX prov: <{PROV}>
            ASK {{ GRAPH <urn:holon:target/context> {{
                ?activity prov:used <urn:portal:src-to-tgt> , <urn:holon:source> ;
                    prov:generated <urn:holon:target> ;
                    prov:qualifiedAssociation ?association .
                ?association a prov:Association ;
                    prov:agent <{self.AGENT}> ;
                    prov:hadPlan <urn:portal:src-to-tgt> .
            }} }}
        """)

    def test_rollback_uses_the_recorded_portal(self, ds_with_holons):
        """Two portals join one pair; rollback re-runs the one the activity used."""
        ds_with_holons.add_interior("urn:holon:target", "")
        ds_with_holons.add_portal(
            "urn:portal:names-only",
            "urn:holon:source",
            "urn:holon:target",
            "PREFIX src: <urn:src:> CONSTRUCT { ?r <urn:x:named> ?n } WHERE { ?r src:name ?n }",
        )
        activity = ds_with_holons.record_traversal(
            "urn:portal:names-only", "urn:holon:source", "urn:holon:target", self.AGENT
        )
        ds_with_holons.traverse_portal(
            "urn:portal:names-only", inject_into="urn:holon:target/interior"
        )
        ds_with_holons.traverse_portal(
            "urn:portal:src-to-tgt", inject_into="urn:holon:target/interior"
        )
        before = len(graph_triples(ds_with_holons, "urn:holon:target/interior"))

        assert ds_with_holons.rollback_traversal(activity) == 2
        assert len(graph_triples(ds_with_holons, "urn:holon:target/interior")) == before - 2

    def test_rollback_of_an_activity_recorded_before_0_9_0(self, ds_with_holons):
        ds_with_holons.traverse("urn:holon:source", "urn:holon:target", validate=False)
        assert len(graph_triples(ds_with_holons, "urn:holon:target/interior")) > 0
        ds_with_holons.backend.update(f"""
            PREFIX prov: <{PROV}>
            INSERT DATA {{ GRAPH <urn:holon:target/context> {{
                <urn:prov:traversal:legacy> a prov:Activity ;
                    prov:wasAssociatedWith <{self.AGENT}> ;
                    prov:used <urn:holon:source> ;
                    prov:generated <urn:holon:target> .
                <urn:holon:target> prov:wasDerivedFrom <urn:holon:source> .
            }} }}
        """)
        ds_with_holons.rollback_traversal("urn:prov:traversal:legacy")
        assert graph_triples(ds_with_holons, "urn:holon:target/interior") == set()

    def test_rollback_of_a_removed_template_removes_nothing(self, ds):
        """A direct portal joins the same pair; rollback must not re-run it."""
        add_template_fixture(ds)
        ds.add_portal("urn:portal:other", "urn:holon:records", "urn:holon:run-1", self.OTHER_QUERY)
        ds.traverse_template(TEMPLATE, "urn:holon:run-1", validate=False, agent_iri=self.AGENT)
        activity = activity_into(ds, "urn:holon:run-1")
        ds.traverse_portal("urn:portal:other", inject_into="urn:holon:run-1/interior")
        before = graph_triples(ds, "urn:holon:run-1/interior")
        assert len(before) == 4
        ds.remove_portal_template(TEMPLATE)

        with pytest.raises(ValueError, match=f"{activity} names specification {TEMPLATE}"):
            ds.rollback_traversal(activity)
        assert graph_triples(ds, "urn:holon:run-1/interior") == before

    def test_rollback_of_a_removed_portal_removes_nothing(self, ds):
        """The activity used a portal since removed; another joins the pair."""
        add_template_fixture(ds)
        ds.add_portal("urn:portal:p1", "urn:holon:records", "urn:holon:run-1", TEMPLATE_QUERY)
        ds.traverse("urn:holon:records", "urn:holon:run-1", validate=False, agent_iri=self.AGENT)
        activity = activity_into(ds, "urn:holon:run-1")
        ds.remove_portal("urn:portal:p1")
        ds.add_portal("urn:portal:p2", "urn:holon:records", "urn:holon:run-1", self.OTHER_QUERY)
        ds.traverse_portal("urn:portal:p2", inject_into="urn:holon:run-1/interior")
        before = graph_triples(ds, "urn:holon:run-1/interior")
        assert len(before) == 4

        with pytest.raises(ValueError, match=f"{activity} names specification urn:portal:p1"):
            ds.rollback_traversal(activity)
        assert graph_triples(ds, "urn:holon:run-1/interior") == before

    def test_rollback_of_a_removed_specification_without_another_portal_raises(self, ds):
        add_template_fixture(ds)
        ds.traverse_template(TEMPLATE, "urn:holon:run-1", validate=False, agent_iri=self.AGENT)
        activity = activity_into(ds, "urn:holon:run-1")
        ds.remove_portal_template(TEMPLATE)
        with pytest.raises(ValueError, match="names specification"):
            ds.rollback_traversal(activity)
        assert len(graph_triples(ds, "urn:holon:run-1/interior")) == 2

    def test_rollback_of_an_unknown_activity_raises(self, ds_with_holons):
        with pytest.raises(ValueError, match="not found"):
            ds_with_holons.rollback_traversal("urn:prov:traversal:none")


SCOPE_QUERY = "CONSTRUCT { ?s <urn:value> ?o } WHERE { ?s <urn:value> ?o }"


@pytest.mark.parametrize("specification", ["portal", "template"])
class TestSourceLayerMatchesTheTerm:
    """``cga:sourceLayer`` selects a scope only by the exact ``cga:`` IRI (holonic#70)."""

    @staticmethod
    def add_holons(ds, projected):
        """A source with an interior and, if ``projected``, a projection, and another holon."""
        ds.add_holon("urn:holon:src", "src")
        ds.add_interior("urn:holon:src", "<urn:src:interior> <urn:value> 1 .")
        if projected:
            ds.add_projection("urn:holon:src", "<urn:src:projection> <urn:value> 2 .")
        ds.add_holon("urn:holon:other", "other")
        ds.add_interior("urn:holon:other", "<urn:other:secret> <urn:value> 3 .")
        ds.add_holon("urn:holon:dst", "dst")
        ds.add_holon("urn:holon:service", "service")
        return ds

    @pytest.fixture
    def scoped(self, ds):
        return self.add_holons(ds, projected=True)

    @pytest.fixture
    def unprojected(self, ds):
        return self.add_holons(ds, projected=False)

    def read_subjects(self, ds, specification, layer):
        if specification == "portal":
            ds.add_portal(
                "urn:portal:scoped",
                "urn:holon:src",
                "urn:holon:dst",
                SCOPE_QUERY,
                extra_ttl=f"<urn:portal:scoped> cga:sourceLayer {layer} .",
            )
            projected = ds.traverse_portal("urn:portal:scoped")
        else:
            ds.add_portal_template(
                "urn:template:scoped",
                "urn:holon:service",
                "urn:holon:src",
                SCOPE_QUERY,
                extra_ttl=f"<urn:template:scoped> cga:sourceLayer {layer} .",
            )
            projected, _ = ds.traverse_template(
                "urn:template:scoped", "urn:holon:dst", validate=False
            )
        return {str(s) for s in projected.subjects()}

    @pytest.mark.parametrize(
        "layer",
        [
            "<urn:ex:NoDatasetRole>",
            "<urn:ex:NoInteriorRole>",
            '"urn:holonic:ontology:DatasetRole"',
            '"urn:holonic:ontology:InteriorRole"',
        ],
    )
    def test_another_value_reads_the_default_scope(self, scoped, specification, layer):
        assert self.read_subjects(scoped, specification, layer) == {"urn:src:projection"}

    @pytest.mark.parametrize(
        "layer", ["<urn:ex:NoProjectionRole>", '"urn:holonic:ontology:ProjectionRole"']
    )
    def test_another_value_without_a_projection_reads_the_interior(
        self, unprojected, specification, layer
    ):
        assert self.read_subjects(unprojected, specification, layer) == {"urn:src:interior"}

    @pytest.mark.parametrize(
        "layer, subjects",
        [
            ("cga:ProjectionRole", {"urn:src:projection"}),
            ("cga:InteriorRole", {"urn:src:interior"}),
            (
                "cga:DatasetRole",
                {"urn:src:interior", "urn:src:projection", "urn:other:secret"},
            ),
        ],
    )
    def test_a_cga_role_selects_its_scope(self, scoped, specification, layer, subjects):
        assert self.read_subjects(scoped, specification, layer) == subjects


@pytest.mark.parametrize("sealed_type", ["urn:ext:MaintenancePortal", "urn:ext:QuarantinePortal"])
class TestSealedSubclassBesideAnOpenPortal:
    """A portal typed with a subclass of ``cga:SealedPortal`` (holonic#70, holonic#71).

    ``s`` reaches ``t`` through that portal and an open one, added after it,
    and reaches ``u`` only through another portal of the subclass.
    """

    @pytest.fixture
    def parallel(self, ds, sealed_type):
        ds.backend.parse_into(EXT_ONTOLOGY, SUBCLASS_AXIOMS)
        for name in ("s", "t", "u"):
            ds.add_holon(f"urn:holon:{name}", name)
            ds.add_interior(f"urn:holon:{name}", "")
        ds.add_interior("urn:holon:s", "<urn:y> a <urn:T> .")
        for iri, target in (("urn:portal:sealed-t", "t"), ("urn:portal:sealed-u", "u")):
            ds.add_portal(
                iri, "urn:holon:s", f"urn:holon:{target}", COPY_ALL, portal_type=sealed_type
            )
        ds.add_portal("urn:portal:open", "urn:holon:s", "urn:holon:t", VIA_OPEN)
        return ds

    def test_find_portals_from_marks_it_blocked(self, parallel):
        found = parallel.find_portals_from("urn:holon:s")
        assert {str(p.iri): p.is_traversable for p in found} == {
            "urn:portal:sealed-t": False,
            "urn:portal:sealed-u": False,
            "urn:portal:open": True,
        }

    def test_find_path_including_blocked_portals_marks_it_blocked(self, parallel):
        path = parallel.find_path("urn:holon:s", "urn:holon:u", include_blocked=True)
        assert [(str(p.iri), p.is_traversable) for p in path] == [("urn:portal:sealed-u", False)]

    def test_find_portal_marks_it_blocked(self, parallel):
        assert not parallel.find_portal("urn:holon:s", "urn:holon:u").is_traversable

    def test_traverse_uses_the_open_portal(self, parallel):
        parallel.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert delivered_to_t(parallel) == {("urn:y", "urn:via", "urn:portal:open")}


def add_differently_blocked_portals(ds):
    """Portals out of ``src`` blocked in different ways and graphs, and one out of ``other``.

    ``urn:portal:closed-elsewhere`` is marked traversable in the registry and
    not traversable in another holon's interior.
    """
    ds.backend.parse_into(
        ds.registry_iri,
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
        "@prefix cga: <urn:holonic:ontology:> .\n"
        "<urn:ext:MaintenancePortal> rdfs:subClassOf cga:SealedPortal .\n"
        "<urn:ext:QuarantinePortal> rdfs:subClassOf <urn:ext:MaintenancePortal> .\n",
    )
    xsd = "<http://www.w3.org/2001/XMLSchema#boolean>"
    statements = {
        "open": None,
        "closed": "cga:isTraversable false",
        "closed-zero": f'cga:isTraversable "0"^^{xsd}',
        "closed-elsewhere": "cga:isTraversable true",
    }
    sealed_types = {
        "sealed": "cga:SealedPortal",
        "sealed-direct": "urn:ext:MaintenancePortal",
        "sealed-indirect": "urn:ext:QuarantinePortal",
    }
    ds.add_holon("urn:holon:src", "src")
    ds.add_holon("urn:holon:other", "other")
    for name in [*statements, *sealed_types]:
        ds.add_holon(f"urn:holon:{name}", name)
    for name, statement in statements.items():
        ds.add_portal(
            f"urn:portal:{name}",
            "urn:holon:src",
            f"urn:holon:{name}",
            COPY_ALL,
            extra_ttl=f"<urn:portal:{name}> {statement} ." if statement else None,
        )
    for name, sealed_type in sealed_types.items():
        ds.add_portal(
            f"urn:portal:{name}", "urn:holon:src", f"urn:holon:{name}", portal_type=sealed_type
        )
    ds.add_portal("urn:portal:elsewhere", "urn:holon:other", "urn:holon:open", COPY_ALL)
    ds.add_interior(
        "urn:holon:other",
        "<urn:portal:closed-elsewhere> <urn:holonic:ontology:isTraversable> false .",
    )
    return ds


DIFFERENTLY_BLOCKED = {
    "urn:portal:open": True,
    "urn:portal:closed": False,
    "urn:portal:closed-zero": False,
    "urn:portal:closed-elsewhere": False,
    "urn:portal:sealed": False,
    "urn:portal:sealed-direct": False,
    "urn:portal:sealed-indirect": False,
}


class TestTraversabilityOfAPage:
    """Discovery reads the blocking conditions of the portals it returns only (holonic#70)."""

    @pytest.fixture
    def blocked(self, ds):
        return add_differently_blocked_portals(ds)

    @staticmethod
    def portal_lookups(ds, monkeypatch):
        """Record the store lookups by type or ``cga:isTraversable`` with no subject."""
        from rdflib import RDF, URIRef

        store = ds.backend.dataset.store
        original = store.triples
        predicates = {RDF.type, URIRef("urn:holonic:ontology:isTraversable")}
        unbound: list[tuple] = []

        def triples(pattern, *args, **kwargs):
            if pattern[0] is None and pattern[1] in predicates:
                unbound.append(pattern)
            return original(pattern, *args, **kwargs)

        monkeypatch.setattr(store, "triples", triples)
        return unbound

    def test_find_portals_from(self, blocked):
        found = blocked.find_portals_from("urn:holon:src")
        assert {str(p.iri): p.is_traversable for p in found} == DIFFERENTLY_BLOCKED

    def test_agrees_with_the_queries_traversal_runs(self, blocked):
        from rdflib import URIRef

        from holonic import sparql as Q

        all_portals = {str(r["portal"]) for r in blocked.backend.query(Q.ALL_PORTALS)}
        refused = {
            p
            for p in all_portals
            if blocked.backend.ask(Q.IS_SEALED_PORTAL, portal=URIRef(p))
            or blocked.backend.ask(Q.IS_CLOSED_PORTAL, portal=URIRef(p))
        }
        traversable = {str(r["portal"]) for r in blocked.backend.query(Q.TRAVERSABLE_PORTALS)}
        assert traversable_among(blocked, all_portals) == all_portals - refused == traversable
        assert traversable == {"urn:portal:open", "urn:portal:elsewhere"}

    @pytest.mark.parametrize("limit", [1, 7])
    def test_a_page_reads_no_other_portal(self, blocked, limit, monkeypatch):
        unbound = self.portal_lookups(blocked, monkeypatch)
        page = list(blocked.iter_portals_from("urn:holon:src", limit=limit))
        assert len(page) == limit
        assert unbound == []

    def test_find_path_including_blocked_portals_reads_no_other_portal(self, blocked, monkeypatch):
        unbound = self.portal_lookups(blocked, monkeypatch)
        path = blocked.find_path("urn:holon:src", "urn:holon:sealed", include_blocked=True)
        assert [(str(p.iri), p.is_traversable) for p in path] == [("urn:portal:sealed", False)]
        assert unbound == []


class TestTraversabilityWithTextualBindings:
    """Discovery and traversal checks work when bindings are substituted into the text.

    ``FusekiBackend`` binds a variable by substituting the term into the
    query, so the queries must name every IRI they read (holonic#70).
    """

    @pytest.fixture
    def textual(self, ds, monkeypatch):
        from holonic.backends._bindings import substitute_bindings

        add_differently_blocked_portals(ds)
        for name in ("query", "ask"):
            original = getattr(ds.backend, name)

            def substituted(sparql, _original=original, **bindings):
                return _original(substitute_bindings(sparql, bindings))

            monkeypatch.setattr(ds.backend, name, substituted)
        return ds

    def test_find_portals_from(self, textual):
        found = textual.find_portals_from("urn:holon:src")
        assert {str(p.iri): p.is_traversable for p in found} == DIFFERENTLY_BLOCKED

    def test_find_portals_to(self, textual):
        found = textual.find_portals_to("urn:holon:open")
        assert {str(p.iri): p.is_traversable for p in found} == {
            "urn:portal:open": True,
            "urn:portal:elsewhere": True,
        }

    @pytest.mark.parametrize("portal", sorted(DIFFERENTLY_BLOCKED))
    def test_find_portal(self, textual, portal):
        found = textual.find_portal("urn:holon:src", portal.replace("portal", "holon"))
        assert found.is_traversable == DIFFERENTLY_BLOCKED[portal]

    def test_find_path_including_blocked_portals(self, textual):
        path = textual.find_path("urn:holon:src", "urn:holon:closed", include_blocked=True)
        assert [(str(p.iri), p.is_traversable) for p in path] == [("urn:portal:closed", False)]


UNNAMEABLE_IRIS = ["urn:portal:a|b", "urn:portal:a^b", "urn:portal:a`b"]


@pytest.mark.parametrize("unnameable", UNNAMEABLE_IRIS)
class TestIriThatSparqlCannotName:
    """An IRI a SPARQL ``IRIREF`` excludes (holonic#70).

    No query can name a portal with such an IRI, so ``traverse_portal``
    cannot run it.
    """

    @pytest.fixture
    def stored(self, ds, unnameable):
        """``s`` reaches ``t`` through an open portal and one with ``unnameable``,
        which another writer stored, and reaches ``u`` only through the latter.
        """
        from rdflib import RDF, Literal, URIRef

        for name in ("s", "t", "u"):
            ds.add_holon(f"urn:holon:{name}", name)
            ds.add_interior(f"urn:holon:{name}", "")
        ds.add_interior("urn:holon:s", "<urn:y> a <urn:T> .")
        ds.add_portal("urn:portal:open", "urn:holon:s", "urn:holon:t", VIA_OPEN)
        cga = "urn:holonic:ontology:"
        registry = ds.backend.dataset.graph(URIRef(ds.registry_iri))
        for target in ("t", "u"):
            portal = URIRef(f"{unnameable}-{target}")
            registry.add((portal, RDF.type, URIRef(f"{cga}Portal")))
            registry.add((portal, URIRef(f"{cga}sourceHolon"), URIRef("urn:holon:s")))
            registry.add((portal, URIRef(f"{cga}targetHolon"), URIRef(f"urn:holon:{target}")))
            registry.add((portal, URIRef(f"{cga}constructQuery"), Literal(COPY_ALL)))
        return ds

    def test_add_holon_rejects_it(self, ds, unnameable):
        with pytest.raises(ValueError, match="unsafe for RDF serialization"):
            ds.add_holon(unnameable, "holon")

    def test_add_portal_rejects_it(self, ds, unnameable):
        with pytest.raises(ValueError, match="unsafe for RDF serialization"):
            ds.add_portal(unnameable, "urn:holon:s", "urn:holon:t", COPY_ALL)

    def test_add_portal_template_rejects_it(self, ds, unnameable):
        with pytest.raises(ValueError, match="unsafe for RDF serialization"):
            ds.add_portal_template(unnameable, "urn:holon:s", "urn:holon:t", COPY_ALL)

    def test_find_portals_from_reports_it_not_traversable(self, stored, unnameable):
        found = stored.find_portals_from("urn:holon:s")
        assert {str(p.iri): p.is_traversable for p in found} == {
            "urn:portal:open": True,
            f"{unnameable}-t": False,
            f"{unnameable}-u": False,
        }

    def test_find_portals_to_reports_it_not_traversable(self, stored, unnameable):
        found = stored.find_portals_to("urn:holon:u")
        assert [(str(p.iri), p.is_traversable) for p in found] == [(f"{unnameable}-u", False)]

    def test_find_path_including_blocked_portals_reports_it(self, stored, unnameable):
        path = stored.find_path("urn:holon:s", "urn:holon:u", include_blocked=True)
        assert [(str(p.iri), p.is_traversable) for p in path] == [(f"{unnameable}-u", False)]

    def test_find_portal_reports_it_not_traversable(self, stored, unnameable):
        assert not stored.find_portal("urn:holon:s", "urn:holon:u").is_traversable

    def test_traverse_uses_the_open_portal(self, stored):
        stored.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert delivered_to_t(stored) == {("urn:y", "urn:via", "urn:portal:open")}

    def test_traverse_portal_refuses_it(self, stored, unnameable):
        with pytest.raises(ValueError, match="unsafe for RDF serialization"):
            stored.traverse_portal(f"{unnameable}-u")
