"""Tests for portal discovery, traversal, and path finding."""

import pytest
from rdflib import RDF, XSD, BNode, Literal, URIRef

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


def traversability_reads(ds, monkeypatch):
    """Record each blocked-portal query: of ``every`` portal of the store, or of ``listed`` ones."""
    from holonic import sparql as Q

    listed = Q.BLOCKED_AMONG_TEMPLATE.split("{portal_values}")[0].format()
    reads: list[str] = []
    original = ds.backend.query

    def query(sparql, **bindings):
        if sparql == Q.BLOCKED_PORTALS:
            reads.append("every")
        elif sparql.startswith(listed):
            reads.append("listed")
        return original(sparql, **bindings)

    monkeypatch.setattr(ds.backend, "query", query)
    return reads


@pytest.fixture(params=["listed", "every"])
def either_read(request, monkeypatch):
    """Discovery reads the ``listed`` portals' conditions, or ``every`` blocked portal."""
    import holonic._portals

    limit = 10**6 if request.param == "listed" else 0
    monkeypatch.setattr(holonic._portals, "_MAX_LISTED_PORTALS", limit)
    return request.param


@pytest.mark.parametrize("n", [3, 9, 12])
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

    def test_find_path_to_a_reachable_holon(self, mixed, monkeypatch):
        counts = count_backend_reads(mixed, monkeypatch)
        path = mixed.find_path("urn:holon:leaf-0", "urn:holon:leaf-1")
        assert [str(p.iri) for p in path] == ["urn:portal:hop-0"]
        assert counts == {"query": 3, "ask": 0}

    def test_find_path_with_a_capability(self, mixed, monkeypatch):
        mixed.backend.parse_into(
            mixed.registry_iri,
            "<urn:portal:hop-0> <urn:holonic:ontology:servesCapability> <urn:cap:c> .",
            "turtle",
        )
        counts = count_backend_reads(mixed, monkeypatch)
        path = mixed.find_path("urn:holon:leaf-0", "urn:holon:leaf-1", capability="urn:cap:c")
        assert [str(p.iri) for p in path] == ["urn:portal:hop-0"]
        assert counts == {"query": 3, "ask": 0}

    def test_find_path(self, mixed, n, monkeypatch):
        counts = count_backend_reads(mixed, monkeypatch)
        assert mixed.find_path("urn:holon:leaf-0", f"urn:holon:leaf-{n}") is None
        assert counts == {"query": 3, "ask": 0}

    def test_find_path_beside_a_portal_with_two_types(self, mixed, monkeypatch):
        mixed.add_portal(
            "urn:portal:unrelated",
            "urn:holon:sink",
            "urn:holon:hub",
            COPY_ALL,
            extra_ttl="<urn:portal:unrelated> a <http://www.w3.org/2002/07/owl#NamedIndividual> .",
        )
        counts = count_backend_reads(mixed, monkeypatch)
        path = mixed.find_path("urn:holon:leaf-0", "urn:holon:leaf-1")
        assert [str(p.iri) for p in path] == ["urn:portal:hop-0"]
        assert counts == {"query": 3, "ask": 0}

    def test_find_path_through_a_portal_with_two_types(self, mixed, monkeypatch):
        mixed.backend.parse_into(
            mixed.registry_iri,
            "<urn:portal:hop-0> a <http://www.w3.org/2002/07/owl#NamedIndividual> .",
            "turtle",
        )
        counts = count_backend_reads(mixed, monkeypatch)
        path = mixed.find_path("urn:holon:leaf-0", "urn:holon:leaf-1")
        assert [(str(p.iri), p.portal_type) for p in path] == [
            ("urn:portal:hop-0", "urn:holonic:ontology:TransformPortal")
        ]
        assert counts == {"query": 4, "ask": 0}

    def test_find_path_with_a_capability_no_portal_serves(self, mixed, n, monkeypatch):
        counts = count_backend_reads(mixed, monkeypatch)
        assert mixed.find_path("urn:holon:hub", "urn:holon:leaf-0", capability="urn:cap:c") is None
        assert counts == {"query": 2, "ask": 0}

    def test_a_call_lists_at_most_ten_portals(self, mixed, n, monkeypatch):
        def read(portals):
            return "listed" if portals <= 10 else "every"

        reads = traversability_reads(mixed, monkeypatch)
        mixed.find_portals_from("urn:holon:hub")
        mixed.find_portals_to("urn:holon:sink", offset=1)
        list(mixed.iter_portals_from("urn:holon:hub", limit=2))
        mixed.find_path("urn:holon:leaf-0", f"urn:holon:leaf-{n}", include_blocked=True)
        mixed.find_path("urn:holon:hub", "urn:holon:leaf-0")
        assert reads == [read(n), read(n - 1), "listed", read(n), read(3 * n)]


@pytest.mark.parametrize(("nameable", "read"), [(10, "listed"), (11, "every")])
def test_a_call_lists_ten_nameable_portals_and_no_more(ds, nameable, read, monkeypatch):
    """A blank-node portal among the call's portals does not count toward the ten (holonic#70)."""
    ds.add_holon("urn:holon:hub", "hub")
    for i in range(nameable):
        ds.add_holon(f"urn:holon:leaf-{i}", f"leaf-{i}")
        add_mixed_portal(ds, f"urn:portal:out-{i}", "urn:holon:hub", f"urn:holon:leaf-{i}", i)
    ds.backend.parse_into(
        ds.registry_iri,
        "[] a <urn:holonic:ontology:Portal> ;\n"
        "    <urn:holonic:ontology:sourceHolon> <urn:holon:hub> ;\n"
        "    <urn:holonic:ontology:targetHolon> <urn:holon:leaf-0> .\n",
    )
    reads = traversability_reads(ds, monkeypatch)
    found = ds.find_portals_from("urn:holon:hub")
    assert len(found) == nameable + 1
    assert reads == [read]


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


def add_subclass_fixture(ds, axioms_graph=None):
    """One portal out of ``urn:holon:src`` per entry of ``SUBCLASS_PORTALS``.

    ``SUBCLASS_AXIOMS`` go into ``axioms_graph``, the registry by default.

    Each portal ``urn:portal:<name>`` leads to ``urn:holon:<name>`` and is
    typed only with its downstream class. The sealed ones carry a query that
    would inject the source's one triple; the icon ones carry none.
    """
    ds.backend.parse_into(axioms_graph or ds.registry_iri, SUBCLASS_AXIOMS)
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


def add_split_chain(ds, blocking):
    """``urn:portal:p`` from ``s`` to ``t``, typed with a subclass of ``cga:<blocking>``
    whose chain the registry and the ontology graph state, one link each.
    """
    ds.backend.parse_into(
        ds.registry_iri,
        "<urn:ext:QuarantinePortal> <http://www.w3.org/2000/01/rdf-schema#subClassOf> "
        "<urn:ext:MaintenancePortal> .",
    )
    ds.backend.parse_into(
        "urn:holonic:ontology:cga",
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
        add_split_chain(ds, blocking)
        assert [str(p.iri) for p in ds.find_path("urn:holon:s", "urn:holon:t")] == ["urn:portal:p"]
        projected = ds.traverse_portal("urn:portal:p")
        assert len(projected) == 1
        projected, _ = ds.traverse("urn:holon:s", "urn:holon:t")
        assert len(projected) == 1


class TestSubclassAxiomInTheOntologyGraph:
    """R9.24: ``traverse()`` honors a subclass whose axiom ``urn:holonic:ontology:cga`` states."""

    AGENT = "urn:agent:test"

    @pytest.fixture
    def portal_of(self, ds):
        def declare(blocking):
            ds.backend.parse_into(
                "urn:holonic:ontology:cga",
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
                portal_type="urn:ext:MaintenancePortal",
            )
            return ds

        return declare

    def test_traverse_a_sealed_subclass_raises(self, portal_of):
        ds = portal_of("SealedPortal")
        with pytest.raises(SealedPortalError) as raised:
            ds.traverse("urn:holon:s", "urn:holon:t", agent_iri=self.AGENT)
        assert not raised.value.declared_not_traversable
        assert not ds.backend.graph_exists("urn:holon:t/interior")

    def test_traverse_an_icon_subclass_returns_empty_and_writes_nothing(self, portal_of):
        ds = portal_of("IconPortal")
        projected, _ = ds.traverse("urn:holon:s", "urn:holon:t", agent_iri=self.AGENT)
        assert len(projected) == 0
        assert not ds.backend.graph_exists("urn:holon:t/interior")
        assert not ds.backend.ask("""
            PREFIX prov: <http://www.w3.org/ns/prov#>
            ASK { GRAPH ?g { <urn:holon:t> prov:wasDerivedFrom ?source } }
        """)


SEALED_SHAPE_MESSAGE = "SealedPortal should not carry a constructQuery"
ICON_SHAPE_MESSAGE = "IconPortal should not carry a constructQuery"


def blocked_among(ds, portal_iris):
    """The portals of ``portal_iris`` that ``Q.BLOCKED_AMONG_TEMPLATE`` reports blocked."""
    from rdflib import URIRef

    from holonic import sparql as Q

    values = " ".join(f"<{iri}>" for iri in portal_iris)
    query = Q.BLOCKED_AMONG_TEMPLATE.format(portal_values=values)
    return {str(r["portal"]) for r in ds.backend.query(query, registry=URIRef(ds.registry_iri))}


def add_declared_portals(ds):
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


class TestPortalQueriesAgreeWithRegistryShapes:
    """The traversal queries and ``cga-shapes.ttl`` select the same portals (holonic#71)."""

    @pytest.fixture
    def declared(self, ds):
        add_declared_portals(ds)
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
    def all_portals(ds):
        from rdflib import URIRef

        from holonic import sparql as Q

        return {
            str(r["portal"])
            for r in ds.backend.query(Q.ALL_PORTALS, registry=URIRef(ds.registry_iri))
        }

    def asked(self, ds, query):
        return {p for p in self.all_portals(ds) if ds._portals._asks(query, p)}

    def test_sealed(self, declared):
        from rdflib import URIRef

        from holonic import sparql as Q

        expected = {
            "urn:portal:sealed-exact",
            "urn:portal:sealed-direct",
            "urn:portal:sealed-indirect",
        }
        all_portals = self.all_portals(declared)
        rows = declared.backend.query(Q.BLOCKED_PORTALS, registry=URIRef(declared.registry_iri))
        blocked = {str(r["portal"]) for r in rows}
        assert self.shape_focus_nodes(declared, SEALED_SHAPE_MESSAGE) == expected
        assert self.asked(declared, Q.IS_SEALED_PORTAL) == expected
        assert all_portals & blocked == expected
        assert blocked_among(declared, all_portals) == expected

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

    def test_find_path_reads_three_queries(self, capabilities, monkeypatch):
        counts = count_backend_reads(capabilities, monkeypatch)
        capabilities.find_path("urn:holon:src", "urn:holon:work", capability="urn:cap:assess")
        assert counts == {"query": 3, "ask": 0}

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

    @pytest.mark.parametrize(
        "graph,matched", [("bound boundary", True), ("registry", True), ("unbound boundary", False)]
    )
    def test_serving_stated_later_matches_only_in_a_declaring_graph(self, ds, graph, matched):
        """A boundary the registry does not bind to the source declares nothing (holonic#108)."""
        ds.add_holon("urn:holon:src", "src")
        ds.add_holon("urn:holon:work", "work")
        ds.add_portal("urn:portal:late", "urn:holon:src", "urn:holon:work", self.COPY_ALL)
        if graph == "bound boundary":
            ds.register_layer("urn:holon:src", "urn:holon:src/boundary", "boundary")
        ds.backend.parse_into(
            ds.registry_iri if graph == "registry" else "urn:holon:src/boundary",
            "<urn:portal:late> <urn:holonic:ontology:servesCapability> <urn:cap:late> .",
            "turtle",
        )
        found = ds.find_portals_from("urn:holon:src", capability="urn:cap:late")
        iterated = ds.iter_portals_from("urn:holon:src", capability="urn:cap:late")
        path = ds.find_path("urn:holon:src", "urn:holon:work", capability="urn:cap:late")
        expected = ["urn:portal:late"] if matched else []
        assert [str(p.iri) for p in found] == expected
        assert [str(p.iri) for p in iterated] == expected
        assert [str(p.iri) for p in path or []] == expected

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

    @pytest.mark.parametrize(
        "value", [Literal("urn:cap:x"), BNode()], ids=["literal", "blank-node"]
    )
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
        holons.register_layer(self.SRC, "urn:graph:elsewhere", "boundary")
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
        holons.register_layer(self.SRC, "urn:graph:elsewhere", "boundary")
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
        holons.register_layer(self.SRC, "urn:graph:elsewhere", "boundary")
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

    def test_a_stored_literal_endpoint_is_another_endpoint(self, holons):
        holons.backend.parse_into(
            "urn:graph:elsewhere",
            '<urn:portal:p> <urn:holonic:ontology:targetHolon> "urn:holon:a" .',
            "turtle",
        )
        with pytest.raises(ValueError, match="already declared"):
            holons.add_portal("urn:portal:p", self.SRC, "urn:holon:a", COPY_ALL)
        assert not self.mentions(holons, "<urn:holon:a>")

    @pytest.mark.parametrize(
        ("extra_ttl", "declared"),
        [
            (None, 2),
            (
                "<urn:portal:q> cga:sourceHolon <urn:holon:src> ; cga:targetHolon <urn:holon:b> .",
                4,
            ),
        ],
    )
    def test_add_portal_asks_once_for_templates_and_once_per_endpoint(
        self, holons, monkeypatch, extra_ttl, declared
    ):
        from holonic import sparql as Q

        asked = []
        original = holons.backend.ask

        def ask(sparql, **bindings):
            asked.append(sparql)
            return original(sparql, **bindings)

        monkeypatch.setattr(holons.backend, "ask", ask)
        holons.add_portal("urn:portal:p", self.SRC, "urn:holon:a", COPY_ALL, extra_ttl=extra_ttl)
        assert asked == [Q.IS_PORTAL_TEMPLATE] + [Q.DECLARED_WITH_ANOTHER_ENDPOINT] * declared

    @pytest.mark.parametrize(
        "extra_ttl",
        [
            "<urn:portal:p> cga:targetHolon <urn:holon:b> .",
            "<urn:portal:p> cga:sourceHolon <urn:holon:b> .",
            "@prefix p: <urn:portal:> .\np:p cga:targetHolon <urn:holon:b> .",
        ],
    )
    def test_extra_ttl_stating_another_endpoint_is_refused(self, holons, extra_ttl):
        with pytest.raises(ValueError, match="extra_ttl"):
            holons.add_portal(
                "urn:portal:p",
                self.SRC,
                "urn:holon:a",
                COPY_ALL,
                capabilities=["urn:cap:c"],
                extra_ttl=extra_ttl,
            )
        assert not self.mentions(holons, "?o")
        assert not holons.backend.graph_exists(f"{self.SRC}/boundary")
        assert holons.find_path(self.SRC, "urn:holon:b", capability="urn:cap:c") is None

    def test_a_repeated_call_whose_extra_ttl_states_another_target_is_refused(self, holons):
        holons.add_portal("urn:portal:p", self.SRC, "urn:holon:a", COPY_ALL)
        with pytest.raises(ValueError, match="extra_ttl"):
            holons.add_portal(
                "urn:portal:p",
                self.SRC,
                "urn:holon:a",
                COPY_ALL,
                label="second",
                extra_ttl="<urn:portal:p> cga:targetHolon <urn:holon:b> .",
            )
        assert not self.mentions(holons, "<urn:holon:b>")
        assert not self.mentions(holons, '"second"')
        assert [p.target_iri for p in holons.find_portals_from(self.SRC)] == ["urn:holon:a"]

    def test_extra_ttl_restating_the_endpoints_is_accepted(self, holons):
        holons.add_portal(
            "urn:portal:p",
            self.SRC,
            "urn:holon:a",
            COPY_ALL,
            extra_ttl=(
                "<urn:portal:p> cga:sourceHolon <urn:holon:src> ;"
                " cga:targetHolon <urn:holon:a> .\n"
                "<urn:portal:q> cga:targetHolon <urn:holon:b> ."
            ),
        )
        assert [p.target_iri for p in holons.find_portals_from(self.SRC)] == ["urn:holon:a"]

    def test_extra_ttl_declaring_another_portal_between_other_holons_is_refused(self, holons):
        holons.add_portal(
            "urn:portal:p2", self.SRC, "urn:holon:a", COPY_ALL, capabilities=["urn:cap:c"]
        )
        with pytest.raises(ValueError, match="urn:portal:p2 is already declared"):
            holons.add_portal(
                "urn:portal:p1",
                self.SRC,
                "urn:holon:x",
                COPY_ALL,
                extra_ttl=(
                    "<urn:portal:p2> cga:sourceHolon <urn:holon:src> ;"
                    " cga:targetHolon <urn:holon:b> ."
                ),
            )
        assert not holons.backend.ask("ASK { GRAPH ?g { <urn:portal:p1> ?p ?o } }")
        assert not holons.backend.ask(
            "ASK { GRAPH ?g { ?p <urn:holonic:ontology:targetHolon> <urn:holon:b> } }"
        )
        assert [(p.iri, p.target_iri) for p in holons.find_portals_from(self.SRC)] == [
            ("urn:portal:p2", "urn:holon:a")
        ]
        assert holons.find_path(self.SRC, "urn:holon:b", capability="urn:cap:c") is None

    @pytest.mark.parametrize(
        ("extra_ttl", "refusal"),
        [
            ("<urn:portal:p2> cga:targetHolon <urn:holon:b> .", "already declared"),
            ("<urn:portal:p2> cga:sourceHolon <urn:holon:b> .", "already declared"),
            (
                "<urn:portal:p3> cga:sourceHolon <urn:holon:src> ;"
                " cga:targetHolon <urn:holon:a>, <urn:holon:b> .",
                "more than one",
            ),
            (
                "[] cga:sourceHolon <urn:holon:src> ;"
                " cga:targetHolon <urn:holon:a>, <urn:holon:b> .",
                "more than one",
            ),
            (
                '<urn:portal:p3> cga:sourceHolon <urn:holon:src> ; cga:targetHolon "urn:holon:b" .',
                "must be an IRI",
            ),
        ],
    )
    def test_extra_ttl_stating_a_second_pair_for_any_subject_is_refused(
        self, holons, extra_ttl, refusal
    ):
        holons.add_portal("urn:portal:p2", self.SRC, "urn:holon:a", COPY_ALL)
        with pytest.raises(ValueError, match=refusal):
            holons.add_portal(
                "urn:portal:p1", self.SRC, "urn:holon:a", COPY_ALL, extra_ttl=extra_ttl
            )
        assert not holons.backend.ask("ASK { GRAPH ?g { <urn:portal:p1> ?p ?o } }")
        assert [(p.iri, p.target_iri) for p in holons.find_portals_from(self.SRC)] == [
            ("urn:portal:p2", "urn:holon:a")
        ]

    def test_a_template_s_extra_ttl_declaring_another_pair_is_refused(self, holons):
        holons.add_portal(
            "urn:portal:p2", self.SRC, "urn:holon:a", COPY_ALL, capabilities=["urn:cap:c"]
        )
        with pytest.raises(ValueError, match="urn:portal:p2 is already declared"):
            holons.add_portal_template(
                "urn:template:t",
                self.SRC,
                self.SRC,
                COPY_ALL,
                extra_ttl=(
                    "<urn:portal:p2> cga:sourceHolon <urn:holon:src> ;"
                    " cga:targetHolon <urn:holon:b> ."
                ),
            )
        assert holons.find_portal_templates() == []
        assert holons.find_path(self.SRC, "urn:holon:b", capability="urn:cap:c") is None

    def test_extra_ttl_declaring_one_pair_for_another_portal_is_accepted(self, holons):
        holons.add_portal("urn:portal:p2", self.SRC, "urn:holon:a", COPY_ALL)
        holons.add_portal(
            "urn:portal:p1",
            self.SRC,
            "urn:holon:a",
            COPY_ALL,
            extra_ttl=(
                "<urn:portal:p2> cga:targetHolon <urn:holon:a> .\n"
                "<urn:portal:p3> cga:sourceHolon <urn:holon:src> ;"
                " cga:targetHolon <urn:holon:b> ."
            ),
        )
        assert [(p.iri, p.target_iri) for p in holons.find_portals_from(self.SRC)] == [
            ("urn:portal:p1", "urn:holon:a"),
            ("urn:portal:p2", "urn:holon:a"),
            ("urn:portal:p3", "urn:holon:b"),
        ]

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
            holons.registry_iri,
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

    def test_a_chain_split_across_graphs_is_not_followed(self, holons):
        subclass_of = "<http://www.w3.org/2000/01/rdf-schema#subClassOf>"
        holons.backend.parse_into(
            holons.registry_iri,
            f"<urn:ext:NeuralPortal> {subclass_of} <{CGA}TransformPortal> .",
            "turtle",
        )
        assert holons.backend.ask(
            f"ASK {{ GRAPH ?g {{ <{CGA}TransformPortal> {subclass_of} <{CGA}Portal> }} }}"
        )
        holons.add_portal(
            "urn:portal:p",
            self.SRC,
            "urn:holon:a",
            COPY_ALL,
            portal_type="urn:ext:NeuralPortal",
            extra_ttl="<urn:portal:p> a <http://www.w3.org/2002/07/owl#NamedIndividual> .",
        )
        assert set(map(tuple, self.portal_types(holons).values())) == {
            ("http://www.w3.org/2002/07/owl#NamedIndividual",)
        }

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


@pytest.mark.parametrize("method", ["iter_portals_from", "iter_portals_to"])
def test_the_facade_states_the_portal_info_rule_for_portal_type(method):
    from holonic import HolonicDataset
    from holonic._portals import PortalRegistry

    rule = (
        "``portal_type``, ``label``, and ``construct_query`` are chosen as "
        ":class:`~holonic.model.PortalInfo` states."
    )
    for owner in (HolonicDataset, PortalRegistry):
        assert rule in " ".join(getattr(owner, method).__doc__.split())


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


class TestATemplateTakesNoPlaceInAPage:
    """A template that carries ``cga:targetHolon`` takes no page slot (holonic#72).

    Its IRI sorts before the portal's, so a page that selected it before
    excluding it would come back empty.
    """

    S = "urn:holon:s"
    T = "urn:holon:t"

    @pytest.fixture
    def stored(self, ds):
        for holon in (self.S, self.T):
            ds.add_holon(holon, holon)
        ds.add_portal_template(
            "urn:p:0",
            self.S,
            self.S,
            COPY_ALL,
            capabilities=["urn:cap:c"],
            extra_ttl=f"<urn:p:0> cga:targetHolon <{self.T}> .",
        )
        ds.add_portal("urn:p:1", self.S, self.T, COPY_ALL, capabilities=["urn:cap:c"])
        return ds

    def test_find_portals_from(self, stored):
        assert [p.iri for p in stored.find_portals_from(self.S, limit=1)] == ["urn:p:1"]
        found = stored.find_portals_from(self.S, limit=1, capability="urn:cap:c")
        assert [p.iri for p in found] == ["urn:p:1"]

    def test_find_portals_to(self, stored):
        assert [p.iri for p in stored.find_portals_to(self.T, limit=1)] == ["urn:p:1"]

    def test_find_portal(self, stored):
        assert stored.find_portal(self.S, self.T).iri == "urn:p:1"
        assert stored._portals.find_traversable_portal(self.S, self.T).iri == "urn:p:1"


def classification_reads(ds, monkeypatch):
    """Record each ``Q.PORTAL_CLASSES_AMONG_TEMPLATE`` query from now on."""
    from holonic import sparql as Q

    prefix = Q.PORTAL_CLASSES_AMONG_TEMPLATE.split("{type_values}")[0].format()
    reads: list[str] = []
    original = ds.backend.query

    def query(sparql, **bindings):
        if sparql.startswith(prefix):
            reads.append(sparql)
        return original(sparql, **bindings)

    monkeypatch.setattr(ds.backend, "query", query)
    return reads


class TestDirectTraversalClassifiesOnlyItsPortal:
    """``traverse`` and ``dry_run`` classify only the portal they use (holonic#72)."""

    @pytest.fixture
    def beside_two_types(self, ds):
        """An open portal from ``s`` to ``t``, and a sealed one with two types and a smaller IRI."""
        for name in ("s", "t"):
            ds.add_holon(f"urn:holon:{name}", name)
            ds.add_interior(f"urn:holon:{name}", "")
        ds.add_interior("urn:holon:s", "<urn:y> a <urn:T> .")
        ds.add_portal("urn:portal:b-open", "urn:holon:s", "urn:holon:t", VIA_OPEN)
        ds.add_portal(
            "urn:portal:a-sealed",
            "urn:holon:s",
            "urn:holon:t",
            portal_type="cga:SealedPortal",
            extra_ttl="<urn:portal:a-sealed> a <http://www.w3.org/2002/07/owl#NamedIndividual> .",
        )
        return ds

    def test_traverse(self, beside_two_types, monkeypatch):
        reads = classification_reads(beside_two_types, monkeypatch)
        beside_two_types.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert delivered_to_t(beside_two_types) == {("urn:y", "urn:via", "urn:portal:open")}
        assert reads == []

    def test_dry_run(self, beside_two_types, monkeypatch):
        reads = classification_reads(beside_two_types, monkeypatch)
        projected, _ = beside_two_types.dry_run("urn:holon:s", "urn:holon:t")
        assert len(projected) == 1
        assert reads == []

    def test_the_portal_used_is_classified(self, beside_two_types, monkeypatch):
        beside_two_types.backend.parse_into(
            beside_two_types.registry_iri,
            "<urn:portal:b-open> a <http://www.w3.org/2002/07/owl#NamedIndividual> .",
            "turtle",
        )
        reads = classification_reads(beside_two_types, monkeypatch)
        found = beside_two_types._portals.find_traversable_portal("urn:holon:s", "urn:holon:t")
        assert (found.iri, found.portal_type) == (
            "urn:portal:b-open",
            "urn:holonic:ontology:TransformPortal",
        )
        assert len(reads) == 1
        assert "a-sealed" not in reads[0]


class TestDirectTraversalTakesTheSmallestOpenIri:
    """Of two open portals between a pair, traversal runs the smaller IRI (holonic#72)."""

    @pytest.fixture
    def two_open(self, ds):
        for name in ("s", "t"):
            ds.add_holon(f"urn:holon:{name}", name)
            ds.add_interior(f"urn:holon:{name}", "")
        ds.add_interior("urn:holon:s", "<urn:y> a <urn:T> .")
        for portal in ("urn:portal:2", "urn:portal:1"):
            ds.add_portal(
                portal,
                "urn:holon:s",
                "urn:holon:t",
                f"CONSTRUCT {{ ?s <urn:via> <{portal}> }} WHERE {{ ?s a <urn:T> }}",
            )
        return ds

    def test_find_traversable_portal(self, two_open):
        found = two_open._portals.find_traversable_portal("urn:holon:s", "urn:holon:t")
        assert found.iri == "urn:portal:1"

    def test_traverse(self, two_open):
        two_open.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert delivered_to_t(two_open) == {("urn:y", "urn:via", "urn:portal:1")}


def test_pages_follow_the_order_of_one_portals_targets(ds):
    """A portal another writer declared in the registry toward several targets pages by target
    (holonic#72).
    """
    targets = [f"urn:holon:t{i}" for i in range(5)]
    ds.add_holon("urn:holon:s", "s")
    ds.backend.parse_into(
        ds.registry_iri,
        "".join(
            f"<urn:portal:p> <urn:holonic:ontology:sourceHolon> <urn:holon:s> ;"
            f" <urn:holonic:ontology:targetHolon> <{target}> ;"
            f" <urn:holonic:ontology:servesCapability> <urn:cap:c> .\n"
            for target in reversed(targets)
        ),
        "turtle",
    )
    for capability in (None, "urn:cap:c"):
        listed = ds.find_portals_from("urn:holon:s", capability=capability)
        pages = [
            ds.find_portals_from("urn:holon:s", capability=capability, limit=1, offset=n)
            for n in range(5)
        ]
        assert [p.target_iri for p in listed] == targets
        assert [p.target_iri for page in pages for p in page] == targets


def test_pages_follow_the_order_of_one_portals_sources(ds):
    """A portal another writer declared in the registry from several sources pages by source
    (holonic#72).
    """
    sources = [f"urn:holon:s{i}" for i in range(5)]
    ds.add_holon("urn:holon:t", "t")
    ds.backend.parse_into(
        ds.registry_iri,
        "".join(
            f"<urn:portal:p> <urn:holonic:ontology:sourceHolon> <{source}> ;"
            f" <urn:holonic:ontology:targetHolon> <urn:holon:t> .\n"
            for source in reversed(sources)
        ),
        "turtle",
    )
    assert [p.source_iri for p in ds.find_portals_to("urn:holon:t")] == sources
    pages = [ds.find_portals_to("urn:holon:t", limit=1, offset=n) for n in range(5)]
    assert [p.source_iri for page in pages for p in page] == sources


def test_a_blank_node_type_is_not_reported(ds):
    """``portal_type`` is a type IRI, never a blank node's identifier (holonic#72)."""
    for name in ("src", "a"):
        ds.add_holon(f"urn:holon:{name}", name)
    ds.add_portal(
        "urn:portal:p",
        "urn:holon:src",
        "urn:holon:a",
        COPY_ALL,
        portal_type="urn:ext:Mine",
        capabilities=["urn:cap:c"],
        extra_ttl=(
            "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
            "<urn:portal:p> a [ a owl:Restriction ] ."
        ),
    )
    found = discovered(ds, "urn:holon:src", "urn:holon:a")
    found["find_portals_from serving"] = ds.find_portals_from(
        "urn:holon:src", capability="urn:cap:c"
    )
    assert {method: [p.portal_type for p in portals] for method, portals in found.items()} == {
        method: ["urn:ext:Mine"] for method in found
    }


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
TEMPLATE_BOUNDARY = "urn:holon:review/boundary"
TEMPLATE_QUERY = "CONSTRUCT { ?r a <urn:ex:Input> } WHERE { ?r a <urn:ex:Record> }"
PROV = "http://www.w3.org/ns/prov#"
SUBCLASS_OF = "<http://www.w3.org/2000/01/rdf-schema#subClassOf>"
OFFERS = "urn:holonic:ontology:offersTemplate"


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


def all_quads(ds):
    rows = ds.backend.query("SELECT ?g ?s ?p ?o WHERE { GRAPH ?g { ?s ?p ?o } }")
    return {tuple(str(r[k]) for k in ("g", "s", "p", "o")) for r in rows}


DECLARATIONS = {
    "add_portal": lambda ds, **graph_iri: ds.add_portal(
        "urn:portal:p", "urn:holon:src", "urn:holon:dst", COPY_ALL, **graph_iri
    ),
    "add_portal_template": lambda ds, **graph_iri: ds.add_portal_template(
        "urn:template:t", "urn:holon:src", "urn:holon:dst", COPY_ALL, **graph_iri
    ),
}


class TestDeclarationWrittenToTheRegistryGraph:
    """``add_portal`` and ``add_portal_template`` refuse the registry as the graph they write to."""

    REGISTRY = "urn:holarchy:registry"

    @pytest.mark.parametrize("method", DECLARATIONS)
    @pytest.mark.parametrize(
        ("registry_iri", "graph_iri"),
        [
            (REGISTRY, REGISTRY),
            (REGISTRY, URIRef(REGISTRY)),
            (REGISTRY, Literal(REGISTRY)),
            (URIRef(REGISTRY), REGISTRY),
        ],
        ids=["str", "URIRef", "Literal", "URIRef-registry"],
    )
    def test_the_registry_as_graph_iri_is_refused(
        self, monkeypatch, method, registry_iri, graph_iri
    ):
        from holonic import HolonicDataset, RdflibBackend

        ds = HolonicDataset(RdflibBackend(), registry_iri=registry_iri)
        self.assert_declaration_is_refused(monkeypatch, ds, method, graph_iri=graph_iri)

    @pytest.mark.parametrize("method", DECLARATIONS)
    def test_the_registry_as_the_default_graph_is_refused(self, monkeypatch, method):
        from holonic import HolonicDataset, RdflibBackend

        ds = HolonicDataset(RdflibBackend(), registry_iri="urn:holon:src/boundary")
        self.assert_declaration_is_refused(monkeypatch, ds, method)

    @staticmethod
    def assert_declaration_is_refused(monkeypatch, ds, method, **graph_iri):
        for name in ("src", "dst"):
            ds.add_holon(f"urn:holon:{name}", name)
        before = all_quads(ds)

        def unexpected(*_args, **_kwargs):
            raise AssertionError("the store was read or written before the refusal")

        with monkeypatch.context() as patched:
            for operation in ("ask", "query", "update", "parse_into"):
                patched.setattr(ds.backend, operation, unexpected)
            with pytest.raises(ValueError, match="is the registry graph"):
                DECLARATIONS[method](ds, **graph_iri)

        assert all_quads(ds) == before
        assert ds.find_portals_from("urn:holon:src") == []
        assert ds.find_portal_templates() == []
        assert ds.get_portal_template("urn:template:t") is None


XSD_BOOLEAN = "<http://www.w3.org/2001/XMLSchema#boolean>"


def declare_traversability(ds, path, value, subject=None):
    """Declare a portal or template from ``records`` stating ``cga:isTraversable value``.

    ``path`` names the API that writes the declaration. The statement's
    subject is the Turtle term ``subject``, or the declared portal or template.
    """
    iri = TEMPLATE if path == "add_portal_template" else "urn:portal:p"
    extra_ttl = f"{subject or f'<{iri}>'} cga:isTraversable {value} ."
    if path == "add_portal":
        ds.add_portal(
            iri, "urn:holon:records", "urn:holon:run-1", TEMPLATE_QUERY, extra_ttl=extra_ttl
        )
    elif path == "bulk_load":
        ds.bulk_load(
            portals=[
                {
                    "iri": iri,
                    "source_iri": "urn:holon:records",
                    "target_iri": "urn:holon:run-1",
                    "construct_query": TEMPLATE_QUERY,
                    "extra_ttl": extra_ttl,
                }
            ]
        )
    else:
        ds.add_portal_template(
            iri, "urn:holon:review", "urn:holon:records", TEMPLATE_QUERY, extra_ttl=extra_ttl
        )


def records_and_runs(ds):
    """The holons of :func:`add_template_fixture`, without its template."""
    ds.add_holon("urn:holon:records", "Records")
    ds.add_interior("urn:holon:records", "<urn:rec:1> a <urn:ex:Record> .")
    ds.add_holon("urn:holon:review", "Review service")
    ds.add_holon("urn:holon:run-1", "run-1")
    return ds


class TestTraversabilityIsWrittenAsABoolean:
    """Three methods refuse a ``cga:isTraversable`` value other than an ``xsd:boolean``.

    ``add_portal``, ``bulk_load``, and ``add_portal_template`` check the
    value on write. The other writers, listed in D-0.9.0-13, do not.
    ``cga:IsTraversableShape`` reports a value of another datatype that
    they write, but not an ill-typed ``xsd:boolean`` written with
    ``HolonicDataset.update`` on the rdflib backend.
    """

    PATHS = ["add_portal", "bulk_load", "add_portal_template"]

    @pytest.mark.parametrize("path", PATHS)
    @pytest.mark.parametrize(
        "value",
        [
            '"false"',
            '"0"',
            "0",
            '"false"^^<http://www.w3.org/2001/XMLSchema#string>',
            '"false"@en',
            f'"no"^^{XSD_BOOLEAN}',
            "<urn:x:false>",
        ],
        ids=["string", "string-zero", "integer", "xsd-string", "language", "ill-typed", "iri"],
    )
    def test_a_value_that_is_not_a_boolean_is_refused(self, ds, path, value):
        records_and_runs(ds)
        before = all_quads(ds)

        with pytest.raises(ValueError, match="must be an xsd:boolean"):
            declare_traversability(ds, path, value)

        assert all_quads(ds) == before
        assert ds.find_portals_from("urn:holon:records") == []
        assert ds.find_portal_templates() == []

    @pytest.mark.parametrize("path", PATHS)
    def test_a_statement_about_another_subject_is_refused(self, ds, path):
        records_and_runs(ds)
        before = all_quads(ds)

        with pytest.raises(ValueError, match="<urn:portal:other>"):
            declare_traversability(ds, path, '"false"', subject="<urn:portal:other>")

        assert all_quads(ds) == before

    @pytest.mark.parametrize("path", PATHS)
    @pytest.mark.parametrize(
        ("subject", "value"),
        [
            ("[]", '"false"'),
            ("_:closed", f'"no"^^{XSD_BOOLEAN}'),
            (None, "[ <urn:ex:value> false ]"),
        ],
        ids=["anonymous-subject", "labeled-subject", "blank-node-value"],
    )
    def test_a_blank_node_subject_or_value_is_refused(self, ds, path, subject, value):
        records_and_runs(ds)
        before = all_quads(ds)

        with pytest.raises(ValueError, match="must be an xsd:boolean"):
            declare_traversability(ds, path, value, subject=subject)

        assert all_quads(ds) == before

    @pytest.mark.parametrize("path", PATHS)
    @pytest.mark.parametrize(
        ("value", "stated"),
        [
            *[
                (
                    f'"{lexical}"^^{XSD_BOOLEAN}',
                    "a literal typed xsd:boolean whose lexical form is not valid for it",
                )
                for lexical in ("yes", "FALSE", "true ")
            ],
            ('"0"', '"0"'),
            ("0", f'"0"^^<{XSD.integer}>'),
        ],
        ids=["yes", "upper-case-false", "trailing-space", "string-zero", "integer"],
    )
    def test_the_refusal_names_the_value_and_not_a_valid_boolean(self, ds, path, value, stated):
        records_and_runs(ds)
        iri = TEMPLATE if path == "add_portal_template" else "urn:portal:p"

        with pytest.raises(ValueError) as raised:
            declare_traversability(ds, path, value)

        assert str(raised.value) == (
            f"cga:isTraversable of <{iri}> must be an xsd:boolean, not {stated}; "
            "write false or true"
        )

    def test_bulk_load_keeps_what_it_wrote_before_a_refused_portal(self, ds):
        """holonic#98 tracks making ``bulk_load`` all or nothing."""
        portal = {
            "source_iri": "urn:holon:a",
            "target_iri": "urn:holon:b",
            "construct_query": TEMPLATE_QUERY,
        }
        before = all_quads(ds)

        with pytest.raises(ValueError, match="must be an xsd:boolean"):
            ds.bulk_load(
                holons=[
                    {"iri": "urn:holon:a", "label": "A"},
                    {"iri": "urn:holon:b", "label": "B"},
                ],
                portals=[
                    {**portal, "iri": "urn:portal:written"},
                    {
                        **portal,
                        "iri": "urn:portal:refused",
                        "extra_ttl": '<urn:portal:refused> cga:isTraversable "false" .',
                    },
                    {**portal, "iri": "urn:portal:after"},
                ],
            )

        assert all_quads(ds) != before
        assert {h.iri for h in ds.list_holons()} >= {"urn:holon:a", "urn:holon:b"}
        assert [p.iri for p in ds.find_portals_from("urn:holon:a")] == ["urn:portal:written"]
        assert not ds.backend.ask("ASK { GRAPH ?g { <urn:portal:refused> ?p ?o } }")
        assert not ds.backend.ask("ASK { GRAPH ?g { <urn:portal:after> ?p ?o } }")

    @pytest.mark.parametrize("path", ["add_portal", "bulk_load"])
    @pytest.mark.parametrize(
        ("value", "traversable"),
        [("false", False), ("true", True), (f'"0"^^{XSD_BOOLEAN}', False)],
        ids=["false", "true", "zero"],
    )
    def test_a_boolean_marks_a_portal(self, ds, path, value, traversable):
        records_and_runs(ds)

        declare_traversability(ds, path, value)

        (portal,) = ds.find_portals_from("urn:holon:records")
        assert portal.is_traversable is traversable

    @pytest.mark.parametrize(
        ("value", "traversable"),
        [("false", False), ("true", True), (f'"0"^^{XSD_BOOLEAN}', False)],
        ids=["false", "true", "zero"],
    )
    def test_a_boolean_marks_a_template(self, ds, value, traversable):
        records_and_runs(ds)

        declare_traversability(ds, "add_portal_template", value)

        if traversable:
            ds.traverse_template(TEMPLATE, "urn:holon:run-1", validate=False)
            assert graph_triples(ds, "urn:holon:run-1/interior")
        else:
            with pytest.raises(SealedPortalError) as raised:
                ds.traverse_template(TEMPLATE, "urn:holon:run-1", validate=False)
            assert raised.value.declared_not_traversable is True


def traversability_values(write):
    """Map a name to a ``cga:isTraversable`` term and whether it leaves a specification open.

    ``None`` stands for no value. rdflib rewrites a case variant of
    ``true`` typed ``xsd:boolean`` to ``true`` when it parses Turtle, so
    that value is open when ``write`` is ``"parse_into"``.
    """
    return {
        "absent": (None, True),
        "true": ("true", True),
        "one": (f'"1"^^{XSD_BOOLEAN}', True),
        "false": ("false", False),
        "zero": (f'"0"^^{XSD_BOOLEAN}', False),
        "string-false": ('"false"', False),
        "string-true": ('"true"', False),
        "string-zero": ('"0"', False),
        "integer-one": ("1", False),
        "ill-typed-yes": (f'"yes"^^{XSD_BOOLEAN}', False),
        "ill-typed-trailing-space": (f'"true "^^{XSD_BOOLEAN}', False),
        "ill-typed-upper-case": (f'"TRUE"^^{XSD_BOOLEAN}', write == "parse_into"),
        "ill-typed-leading-zero": (f'"01"^^{XSD_BOOLEAN}', False),
        "iri": ("<urn:x:true>", False),
        "blank-node": ("[ <urn:ex:value> true ]", False),
        "language": ('"true"@en', False),
    }


def write_traversability(ds, write, subject, term, graph_iri):
    """State ``<subject> cga:isTraversable term`` in ``graph_iri`` through ``write``.

    ``write`` is ``"parse_into"`` (the backend's Turtle load) or
    ``"update"`` (``HolonicDataset.update``), neither of which checks it.
    """
    statement = f"<{subject}> <{CGA}isTraversable> {term} ."
    if write == "parse_into":
        ds.backend.parse_into(graph_iri, statement, "turtle")
    else:
        ds.update(f"INSERT DATA {{ GRAPH <{graph_iri}> {{ {statement} }} }}")


def add_valued_portals(ds, write):
    """One open portal from ``src`` to a holon per name of :func:`traversability_values`.

    Each portal but ``absent`` is then marked with its value through
    ``write`` in the boundary graph that declares it.
    """
    ds.add_holon("urn:holon:src", "src")
    ds.add_interior("urn:holon:src", "<urn:y> a <urn:T> .")
    ds.register_layer("urn:holon:src", "urn:holon:src/boundary", "boundary")
    for name, (term, _) in traversability_values(write).items():
        ds.add_holon(f"urn:holon:{name}", name)
        ds.add_portal(f"urn:portal:{name}", "urn:holon:src", f"urn:holon:{name}", COPY_ALL)
        if term is not None:
            write_traversability(ds, write, f"urn:portal:{name}", term, "urn:holon:src/boundary")
    return ds


def jena_rows(ds, monkeypatch):
    """Make the backend read as ``FusekiBackend`` reads Jena.

    Bindings are substituted into the query text, each row value is the
    term's lexical form, and each result labels its blank nodes ``b0``,
    ``b1``, and so on afresh.
    """
    from rdflib import BNode

    from holonic.backends._bindings import substitute_bindings

    run = ds.backend._run
    ask = ds.backend.ask

    def query(sparql, **bindings):
        result = run(substitute_bindings(sparql, bindings), {})
        labels: dict = {}
        rows = []
        for row in result:
            values = {}
            for var in result.vars:
                value = getattr(row, str(var), None)
                if isinstance(value, BNode):
                    value = labels.setdefault(value, f"b{len(labels)}")
                if value is not None:
                    values[str(var)] = str(value)
            rows.append(values)
        return rows

    def substituted_ask(sparql, **bindings):
        return ask(substitute_bindings(sparql, bindings))

    monkeypatch.setattr(ds.backend, "query", query)
    monkeypatch.setattr(ds.backend, "ask", substituted_ask)


@pytest.mark.parametrize("binding", ["init-bindings", "substituted"])
@pytest.mark.parametrize("write", ["parse_into", "update"])
class TestTraversalFailsClosedOnAValueOtherThanTrue:
    """A portal or template with a ``cga:isTraversable`` value other than the
    ``xsd:boolean`` true is blocked (D-0.9.0-13).

    ``substituted`` reads as ``FusekiBackend`` does, with the bindings
    written into the query text.
    """

    @pytest.fixture
    def valued(self, ds, write, binding, monkeypatch):
        add_valued_portals(ds, write)
        if binding == "substituted":
            jena_rows(ds, monkeypatch)
        return ds

    @staticmethod
    def expected(write):
        return {
            f"urn:portal:{name}": traversable
            for name, (_, traversable) in traversability_values(write).items()
        }

    def test_discovery_reports_traversability(self, valued, write, either_read):
        found = valued.find_portals_from("urn:holon:src")
        assert {p.iri: p.is_traversable for p in found} == self.expected(write)

    def test_find_path_crosses_only_open_portals(self, valued, write):
        reached = {
            portal: valued.find_path("urn:holon:src", portal.replace("portal", "holon")) is not None
            for portal in self.expected(write)
        }
        assert reached == self.expected(write)

    @staticmethod
    def outcome(traverse):
        """Return True if ``traverse()`` projects one triple, False if a declaration blocks it."""
        try:
            projected = traverse()
        except SealedPortalError as raised:
            assert raised.declared_not_traversable is True
            return False
        projected = projected[0] if isinstance(projected, tuple) else projected
        assert len(projected) == 1
        return True

    def test_traversal_refuses_exactly_the_blocked_portals(self, valued, write):
        by_portal = {
            portal: self.outcome(lambda p=portal: valued.traverse_portal(p))
            for portal in self.expected(write)
        }
        by_pair = {
            portal: self.outcome(
                lambda p=portal: valued.traverse(
                    "urn:holon:src", p.replace("portal", "holon"), validate=False
                )
            )
            for portal in self.expected(write)
        }
        assert by_portal == self.expected(write)
        assert by_pair == self.expected(write)
        for portal, traversable in self.expected(write).items():
            target = portal.replace("portal", "holon")
            assert bool(graph_triples(valued, f"{target}/interior")) is traversable

    def test_template_traversal_refuses_exactly_the_blocked_templates(
        self, ds, write, binding, monkeypatch
    ):
        ds.add_holon("urn:holon:records", "Records")
        ds.add_interior("urn:holon:records", "<urn:rec:1> a <urn:ex:Record> .")
        ds.add_holon("urn:holon:review", "Review service")
        ds.register_layer("urn:holon:review", "urn:holon:review/boundary", "boundary")
        values = traversability_values(write)
        for name, (term, _) in values.items():
            ds.add_holon(f"urn:holon:run-{name}", name)
            template = f"urn:template:{name}"
            ds.add_portal_template(
                template, "urn:holon:review", "urn:holon:records", TEMPLATE_QUERY
            )
            if term is not None:
                write_traversability(ds, write, template, term, "urn:holon:review/boundary")
        if binding == "substituted":
            jena_rows(ds, monkeypatch)

        traversed = {
            name: self.outcome(
                lambda n=name: ds.traverse_template(
                    f"urn:template:{n}", f"urn:holon:run-{n}", validate=False
                )
            )
            for name in values
        }
        assert traversed == {name: traversable for name, (_, traversable) in values.items()}


def activity_into(ds, target_iri):
    rows = ds.backend.query(f"""
        PREFIX prov: <{PROV}>
        SELECT ?activity WHERE {{
            GRAPH ?g {{ ?activity a prov:Activity ; prov:generated <{target_iri}> }}
        }}
    """)
    assert len(rows) == 1
    return str(rows[0]["activity"])


def registry_shape_results(ds):
    """Return ``(focus node, result path, severity)`` for each result of validating the registry."""
    from pathlib import Path

    import pyshacl
    from rdflib import Graph

    import holonic.ontology

    shapes = Graph().parse(Path(holonic.ontology.__file__).parent / "cga-shapes.ttl")
    _conforms, report, _text = pyshacl.validate(
        ds.backend.get_graph(ds.registry_iri), shacl_graph=shapes
    )
    sh = "http://www.w3.org/ns/shacl#"
    return {
        (
            report.value(result, URIRef(f"{sh}focusNode")),
            report.value(result, URIRef(f"{sh}resultPath")),
            report.value(result, URIRef(f"{sh}resultSeverity")),
        )
        for result in report.subjects(RDF.type, URIRef(f"{sh}ValidationResult"))
    }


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

    def test_counts_and_neighbor_walks_skip_a_template(self, templated):
        from holonic import CustomSPARQL

        templated.add_portal_template(
            "urn:template:malformed",
            "urn:holon:review",
            "urn:holon:records",
            TEMPLATE_QUERY,
            extra_ttl="<urn:template:malformed> cga:targetHolon <urn:holon:run-1> .",
        )
        assert templated.holarchy_summary().portal_count == 0
        anything = CustomSPARQL("ASK { ?s ?p ?o }")
        for start, order in (
            ("urn:holon:records", "network"),
            ("urn:holon:run-1", "reverse-network"),
        ):
            reached = {m.iri for m in templated.resolve(anything, start, order=order)}
            assert reached <= {start}

    def test_adding_a_template_twice_raises(self, templated):
        with pytest.raises(ValueError, match="already declared"):
            templated.add_portal_template(
                TEMPLATE,
                "urn:holon:review",
                "urn:holon:records",
                "CONSTRUCT { ?r a <urn:ex:Other> } WHERE { ?r a <urn:ex:Record> }",
                source_layer="cga:InteriorRole",
            )
        rows = templated.backend.query(f"""
            PREFIX cga: <urn:holonic:ontology:>
            SELECT ?g ?q WHERE {{ GRAPH ?g {{ <{TEMPLATE}> cga:constructQuery ?q }} }}
        """)
        assert sorted(str(r["g"]) for r in rows) == sorted(
            [templated.registry_iri, "urn:holon:review/boundary"]
        )
        assert {str(r["q"]) for r in rows} == {TEMPLATE_QUERY}
        assert not templated.backend.ask(f"""
            ASK {{ GRAPH ?g {{ <{TEMPLATE}> <urn:holonic:ontology:sourceLayer> ?l }} }}
        """)

    def test_declaring_a_portal_as_a_template_raises(self, ds_with_holons):
        portal = "urn:portal:src-to-tgt"
        before = all_quads(ds_with_holons)
        with pytest.raises(ValueError, match=f"{portal} is already declared as a portal;"):
            ds_with_holons.add_portal_template(
                portal, "urn:holon:target", "urn:holon:source", TEMPLATE_QUERY
            )
        assert all_quads(ds_with_holons) == before
        assert ds_with_holons.holarchy_summary().portal_count == 1
        assert ds_with_holons.find_path("urn:holon:source", "urn:holon:target") is not None

    def test_a_source_statement_elsewhere_does_not_block_a_declaration(self, templated):
        templated.add_holon("urn:holon:notes", "Notes")
        templated.add_interior(
            "urn:holon:notes",
            "<urn:template:new> <urn:holonic:ontology:sourceHolon> <urn:holon:records> .",
        )

        templated.add_portal_template(
            "urn:template:new", "urn:holon:review", "urn:holon:records", TEMPLATE_QUERY
        )

        assert "urn:template:new" in [t.iri for t in templated.find_portal_templates()]

    def test_declaring_a_template_as_a_portal_raises(self, templated):
        before = all_quads(templated)
        with pytest.raises(
            ValueError, match=f"{TEMPLATE} is already declared as a portal template"
        ):
            templated.add_portal(TEMPLATE, "urn:holon:records", "urn:holon:run-1", TEMPLATE_QUERY)
        assert all_quads(templated) == before
        assert [t.iri for t in templated.find_portal_templates()] == [TEMPLATE]

    @pytest.mark.parametrize(
        "declaration,axiom,error,declared_not_traversable",
        [
            ("a cga:SealedPortal", None, SealedPortalError, False),
            (
                "a <urn:ext:Locked>",
                f"<urn:ext:Locked> {SUBCLASS_OF} cga:SealedPortal",
                SealedPortalError,
                False,
            ),
            ("cga:isTraversable false", None, SealedPortalError, True),
            ("a cga:IconPortal", None, ValueError, None),
            (
                "a <urn:ext:Badge>",
                f"<urn:ext:Badge> {SUBCLASS_OF} cga:IconPortal",
                ValueError,
                None,
            ),
        ],
    )
    @pytest.mark.parametrize("graph", ["registry", TEMPLATE_BOUNDARY])
    def test_blocking_declaration_stops_traversal(
        self, ds, graph, declaration, axiom, error, declared_not_traversable
    ):
        add_template_fixture(ds)
        prefix = "@prefix cga: <urn:holonic:ontology:> .\n"
        if graph == TEMPLATE_BOUNDARY:
            ds.register_layer("urn:holon:review", TEMPLATE_BOUNDARY, "boundary")
        ds.backend.parse_into(
            ds.registry_iri if graph == "registry" else graph,
            f"{prefix}<{TEMPLATE}> {declaration} .\n",
        )
        if axiom:
            ds.backend.parse_into(ds.registry_iri, f"{prefix}{axiom} .\n")
        with pytest.raises(error, match=TEMPLATE) as raised:
            ds.traverse_template(TEMPLATE, "urn:holon:run-1", agent_iri=self.AGENT)
        if declared_not_traversable is None:
            assert not isinstance(raised.value, SealedPortalError)
            assert f"{TEMPLATE} is a cga:IconPortal;" in str(raised.value)
        else:
            assert raised.value.declared_not_traversable is declared_not_traversable
        assert graph_triples(ds, "urn:holon:run-1/interior") == set()
        assert graph_triples(ds, "urn:holon:run-1/context") == set()

    @pytest.mark.parametrize("declaration", ["cga:isTraversable false", "a cga:SealedPortal"])
    @pytest.mark.parametrize("graph", [TEMPLATE_BOUNDARY, "urn:holon:run-1/interior"])
    def test_a_blocking_statement_outside_the_declaring_graphs_is_not_read(
        self, ds, declaration, graph
    ):
        """holonic#83, holonic#108: the registry does not bind the boundary ``add_portal_template``
        writes (R4.7), and the interior is the target's.
        """
        add_template_fixture(ds)
        ds.backend.parse_into(
            graph,
            f"@prefix cga: <urn:holonic:ontology:> .\n<{TEMPLATE}> {declaration} .\n",
        )
        ds.traverse_template(TEMPLATE, "urn:holon:run-1", agent_iri=self.AGENT)
        assert graph_triples(ds, "urn:holon:run-1/interior") != set()

    def test_a_string_false_suspends_a_template(self, ds):
        add_template_fixture(ds)
        ds.backend.parse_into(
            ds.registry_iri, f'<{TEMPLATE}> <{CGA}isTraversable> "false" .\n', "turtle"
        )

        with pytest.raises(SealedPortalError) as raised:
            ds.traverse_template(TEMPLATE, "urn:holon:run-1", agent_iri=self.AGENT)

        assert raised.value.declared_not_traversable is True
        assert graph_triples(ds, "urn:holon:run-1/interior") == set()
        report = registry_shape_results(ds)
        assert (
            URIRef(TEMPLATE),
            URIRef(f"{CGA}isTraversable"),
            URIRef("http://www.w3.org/ns/shacl#Violation"),
        ) in report

    def test_traverse_template_rejects_a_portal(self, ds_with_holons):
        with pytest.raises(ValueError, match="Portal template urn:portal:src-to-tgt not found"):
            ds_with_holons.traverse_template("urn:portal:src-to-tgt", "urn:holon:target")

    def test_remove_holon_removes_templates_reading_it(self, templated):
        templated.remove_holon("urn:holon:records")
        assert templated.find_portal_templates() == []

    def test_declaration_leaves_the_offering_holons_layers_unchanged(self, ds):
        add_template_fixture(ds)
        layers = ds.get_holon("urn:holon:review")
        ds.add_portal_template(
            "urn:template:other", "urn:holon:review", "urn:holon:records", TEMPLATE_QUERY
        )
        assert ds.get_holon("urn:holon:review") == layers
        assert not ds.backend.ask("""
            PREFIX cga: <urn:holonic:ontology:>
            ASK { GRAPH ?g { <urn:holon:review> cga:hasBoundary ?boundary } }
        """)
        result = ds.validate_membrane("urn:holon:review")
        assert result.report_text == "No boundary shapes defined."

    def test_declaration_records_the_offering_holon_in_the_registry(self, templated):
        rows = templated.backend.query(f"""
            SELECT ?g ?holon WHERE {{ GRAPH ?g {{ ?holon <{OFFERS}> <{TEMPLATE}> }} }}
        """)
        assert [(str(r["g"]), str(r["holon"])) for r in rows] == [
            (templated.registry_iri, "urn:holon:review")
        ]

    def test_remove_holon_removes_templates_it_offers(self, templated):
        assert templated.remove_holon("urn:holon:review")
        assert templated.find_portal_templates() == []
        assert not templated.backend.graph_exists("urn:holon:review/boundary")
        assert not templated.backend.ask(f"ASK {{ GRAPH ?g {{ <{TEMPLATE}> ?p ?o }} }}")
        assert templated.get_holon("urn:holon:records") is not None

    def test_remove_holon_leaves_no_metadata_about_a_graph_it_empties(self):
        from holonic import HolonicDataset, RdflibBackend

        templated = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        add_template_fixture(templated)
        boundary = "urn:holon:review/boundary"
        assert templated.get_graph_metadata(boundary).triple_count > 0

        assert templated.remove_holon("urn:holon:review")

        assert not templated.backend.graph_exists(boundary)
        assert not templated.backend.ask(f"""
            ASK {{ GRAPH <{templated.registry_iri}> {{
                {{ <{boundary}> ?p ?o }} UNION {{ ?record ?p <{boundary}> }}
            }} }}
        """)

    def test_remove_holon_removes_templates_declared_in_its_deleted_layer_graph(self, templated):
        boundary = "urn:holon:run-1/boundary"
        templated.add_boundary(
            "urn:holon:run-1",
            "<urn:shape:Input> a sh:NodeShape ; sh:targetClass <urn:ex:Input> .",
        )
        templated.add_portal_template(
            "urn:template:hosted",
            "urn:holon:review",
            "urn:holon:records",
            TEMPLATE_QUERY,
            graph_iri=boundary,
        )

        assert templated.remove_holon("urn:holon:run-1")

        assert [t.iri for t in templated.find_portal_templates()] == [TEMPLATE]
        assert not templated.backend.graph_exists(boundary)
        assert not templated.backend.ask("ASK { GRAPH ?g { <urn:template:hosted> ?p ?o } }")
        assert not templated.backend.ask(
            f"ASK {{ GRAPH ?g {{ ?holon <{OFFERS}> <urn:template:hosted> }} }}"
        )

    def test_remove_holon_removes_templates_reading_it_from_any_graph(self, templated):
        catalog = "urn:graph:catalog"
        templated.add_boundary(
            "urn:holon:review",
            "<urn:shape:Input> a sh:NodeShape ; sh:targetClass <urn:ex:Input> .",
            graph_iri=catalog,
        )
        templated.add_portal_template(
            "urn:template:catalogued",
            "urn:holon:review",
            "urn:holon:records",
            TEMPLATE_QUERY,
            graph_iri=catalog,
        )

        assert templated.remove_holon("urn:holon:records")

        assert templated.find_portal_templates() == []
        assert not templated.backend.ask("ASK { GRAPH ?g { <urn:template:catalogued> ?p ?o } }")
        assert not templated.backend.ask(f"ASK {{ GRAPH ?g {{ ?holon <{OFFERS}> ?t }} }}")
        remaining = len(templated.backend.get_graph(catalog))
        assert remaining > 0
        assert templated.get_graph_metadata(catalog).triple_count == remaining

    def test_remove_holon_refreshes_a_graph_that_held_a_template_it_offers(self, templated):
        catalog = "urn:graph:catalog"
        templated.add_boundary(
            "urn:holon:run-1",
            "<urn:shape:Input> a sh:NodeShape ; sh:targetClass <urn:ex:Input> .",
            graph_iri=catalog,
        )
        templated.add_portal_template(
            "urn:template:catalogued",
            "urn:holon:review",
            "urn:holon:records",
            TEMPLATE_QUERY,
            graph_iri=catalog,
        )

        assert templated.remove_holon("urn:holon:review")

        assert not templated.backend.ask("ASK { GRAPH ?g { <urn:template:catalogued> ?p ?o } }")
        remaining = len(templated.backend.get_graph(catalog))
        assert remaining > 0
        assert templated.get_graph_metadata(catalog).triple_count == remaining

    def test_remove_holon_ignores_an_offering_link_outside_the_registry(self, templated):
        templated.add_holon("urn:holon:a", "A")
        templated.add_holon("urn:holon:c", "C")
        templated.add_interior("urn:holon:c", f"<urn:holon:a> <{OFFERS}> <{TEMPLATE}> .")

        assert templated.remove_holon("urn:holon:a")

        assert [t.iri for t in templated.find_portal_templates()] == [TEMPLATE]
        assert graph_triples(templated, "urn:holon:review/boundary") != set()
        assert templated.backend.ask(f"""
            ASK {{
                GRAPH <{templated.registry_iri}> {{ <urn:holon:review> <{OFFERS}> <{TEMPLATE}> }}
            }}
        """)

    def test_remove_holon_ignores_a_blank_node_it_offers(self, templated):
        registry = templated.backend.dataset.graph(URIRef(templated.registry_iri))
        offered = BNode(TEMPLATE)
        templated.add_holon("urn:holon:c", "C")
        registry.add((URIRef("urn:holon:c"), URIRef(OFFERS), offered))
        registry.add((offered, RDF.type, URIRef("urn:holonic:ontology:PortalTemplate")))

        assert templated.remove_holon("urn:holon:c")

        assert [t.iri for t in templated.find_portal_templates()] == [TEMPLATE]
        assert graph_triples(templated, "urn:holon:review/boundary") != set()

    def test_remove_holon_keeps_an_iri_template_spelled_like_a_blank_node_it_offers(
        self, templated
    ):
        cga = "urn:holonic:ontology:"
        holon = URIRef("urn:holon:c")
        registry = templated.backend.dataset.graph(URIRef(templated.registry_iri))
        offered = BNode(TEMPLATE)
        templated.add_holon(str(holon), "C")
        registry.add((holon, URIRef(OFFERS), offered))
        registry.add((offered, RDF.type, URIRef(cga + "PortalTemplate")))
        registry.add((offered, URIRef(cga + "sourceHolon"), holon))
        assert [t.iri for t in templated.find_portal_templates()] == [TEMPLATE, TEMPLATE]

        assert templated.remove_holon(str(holon))

        kept = [
            (t.iri, str(t.source_iri), t.construct_query)
            for t in templated.find_portal_templates()
            if str(t.source_iri) == "urn:holon:records"
        ]
        assert kept == [(TEMPLATE, "urn:holon:records", TEMPLATE_QUERY)]
        assert templated.backend.ask(
            f"ASK {{ GRAPH <{templated.registry_iri}> "
            f"{{ <urn:holon:review> <{OFFERS}> <{TEMPLATE}> }} }}"
        )

    @pytest.mark.parametrize("unnameable", ["urn:t:a|b", "urn:t:a b", "urn:t:a>b"])
    def test_remove_holon_skips_an_offered_iri_no_query_can_name(self, ds, unnameable):
        cga = "urn:holonic:ontology:"
        for name in ("S", "O", "P"):
            ds.add_holon(f"urn:h:{name}", name)
        ds.add_portal_template("urn:t:good", "urn:h:O", "urn:h:S", TEMPLATE_QUERY)
        ds.add_portal("urn:p:op", "urn:h:O", "urn:h:P", TEMPLATE_QUERY)
        registry = ds.backend.dataset.graph(URIRef(ds.registry_iri))
        offered = URIRef(unnameable)
        registry.add((URIRef("urn:h:O"), URIRef(OFFERS), offered))
        registry.add((offered, RDF.type, URIRef(cga + "PortalTemplate")))
        registry.add((offered, URIRef(cga + "sourceHolon"), URIRef("urn:h:S")))

        assert ds.remove_holon("urn:h:O")

        assert "urn:h:O" not in {h.iri for h in ds.list_holons()}
        assert [t.iri for t in ds.find_portal_templates()] == [unnameable]
        assert not ds.backend.ask("ASK { GRAPH ?g { <urn:t:good> ?p ?o } }")
        assert not ds.backend.ask("ASK { GRAPH ?g { <urn:p:op> ?p ?o } }")
        assert not ds.backend.ask(f"ASK {{ GRAPH ?g {{ ?holon <{OFFERS}> ?template }} }}")

    @pytest.mark.parametrize(
        "declaration,advice",
        [
            ("a cga:SealedPortal", "Remove the type that makes it a cga:SealedPortal"),
            ("cga:isTraversable false", "Remove every cga:isTraversable value other than true"),
        ],
    )
    def test_blocking_error_names_a_template(self, ds, declaration, advice):
        add_template_fixture(ds)
        ds.backend.parse_into(
            ds.registry_iri,
            f"@prefix cga: <urn:holonic:ontology:> .\n<{TEMPLATE}> {declaration} .\n",
            "turtle",
        )
        with pytest.raises(SealedPortalError) as raised:
            ds.traverse_template(TEMPLATE, "urn:holon:run-1")
        message = str(raised.value)
        assert message.startswith(f"Portal template {TEMPLATE} ")
        assert advice in message
        assert "TransformPortal" not in message

    def test_remove_portal_template(self, templated):
        assert templated.remove_portal_template(TEMPLATE)
        assert templated.find_portal_templates() == []
        assert not templated.backend.ask(f"ASK {{ GRAPH ?g {{ ?holon <{OFFERS}> ?t }} }}")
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

    @pytest.mark.parametrize(
        "graph,matched", [("bound boundary", True), ("registry", True), ("unbound boundary", False)]
    )
    def test_capability_stated_later_matches_only_in_a_declaring_graph(
        self, templated, graph, matched
    ):
        if graph == "bound boundary":
            templated.register_layer("urn:holon:review", TEMPLATE_BOUNDARY, "boundary")
        templated.backend.parse_into(
            templated.registry_iri if graph == "registry" else TEMPLATE_BOUNDARY,
            f"<{TEMPLATE}> <urn:holonic:ontology:servesCapability> <urn:cap:late> .",
            "turtle",
        )
        serving = templated.find_portal_templates(capability="urn:cap:late")
        assert [t.iri for t in serving] == ([TEMPLATE] if matched else [])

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


SOURCE_AND_PLAN_OF_EACH_TRAVERSAL = """
PREFIX prov: <http://www.w3.org/ns/prov#>
SELECT ?activity ?source ?plan WHERE {
    GRAPH ?g {
        ?activity prov:used ?source ;
            prov:generated ?target .
        ?target prov:wasDerivedFrom ?source .
        OPTIONAL {
            ?activity prov:used ?plan ;
                prov:qualifiedAssociation/prov:hadPlan ?plan .
        }
    }
}
"""


class TestTraversalSpecificationProvenance:
    """A portal traversal names its portal, and old activities still roll back."""

    AGENT = "urn:agent:test"

    OTHER_QUERY = "CONSTRUCT { ?r <urn:ex:other> 'x' } WHERE { ?r a <urn:ex:Record> }"

    def _sources_and_plans(self, ds):
        rows = ds.backend.query(SOURCE_AND_PLAN_OF_EACH_TRAVERSAL)
        return sorted(
            (str(r["source"]), str(r["plan"]) if r.get("plan") is not None else None) for r in rows
        )

    def test_a_reader_tells_the_source_from_the_portal(self, ds_with_holons):
        ds_with_holons.traverse(
            "urn:holon:source", "urn:holon:target", validate=False, agent_iri=self.AGENT
        )
        assert self._sources_and_plans(ds_with_holons) == [
            ("urn:holon:source", "urn:portal:src-to-tgt")
        ]

    def test_a_reader_tells_the_source_from_the_template(self, ds):
        add_template_fixture(ds)
        ds.traverse_template(TEMPLATE, "urn:holon:run-1", agent_iri=self.AGENT)
        assert self._sources_and_plans(ds) == [("urn:holon:records", TEMPLATE)]

    def test_an_activity_recorded_before_0_9_0_has_no_plan(self, ds_with_holons):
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
        assert self._sources_and_plans(ds_with_holons) == [("urn:holon:source", None)]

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
        ds.backend.parse_into(ds.registry_iri, SUBCLASS_AXIOMS)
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

    ``urn:portal:closed-elsewhere`` is marked traversable in the graphs that
    declare it and not traversable in another holon's interior, which is not
    read, so it is open.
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
    "urn:portal:closed-elsewhere": True,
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
        """Record the store lookups by type or ``cga:isTraversable`` with no subject
        that ``Q.BLOCKED_AMONG_TEMPLATE`` makes.
        """
        from rdflib import RDF, URIRef

        from holonic import sparql as Q

        listed = Q.BLOCKED_AMONG_TEMPLATE.split("{portal_values}")[0].format()
        store = ds.backend.dataset.store
        original_triples = store.triples
        original_query = ds.backend.query
        predicates = {RDF.type, URIRef("urn:holonic:ontology:isTraversable")}
        reading: list[bool] = []
        unbound: list[tuple] = []

        def query(sparql, **bindings):
            reading.append(sparql.startswith(listed))
            try:
                return original_query(sparql, **bindings)
            finally:
                reading.pop()

        def triples(pattern, *args, **kwargs):
            if reading and reading[-1] and pattern[0] is None and pattern[1] in predicates:
                unbound.append(pattern)
            return original_triples(pattern, *args, **kwargs)

        monkeypatch.setattr(ds.backend, "query", query)
        monkeypatch.setattr(store, "triples", triples)
        return unbound

    def test_find_portals_from(self, blocked, either_read):
        found = blocked.find_portals_from("urn:holon:src")
        assert {str(p.iri): p.is_traversable for p in found} == DIFFERENTLY_BLOCKED

    @pytest.mark.parametrize("limit", [1, 7])
    def test_a_page_reads_no_other_portal(self, blocked, limit, monkeypatch):
        reads = traversability_reads(blocked, monkeypatch)
        unbound = self.portal_lookups(blocked, monkeypatch)
        page = list(blocked.iter_portals_from("urn:holon:src", limit=limit))
        assert len(page) == limit
        assert reads == ["listed"]
        assert unbound == []

    def test_the_store_wide_read_looks_up_portals_by_each_sealed_type(self, blocked, monkeypatch):
        from rdflib import RDF

        from holonic import sparql as Q

        store = blocked.backend.dataset.store
        original_triples = store.triples
        untyped: list[tuple] = []

        def triples(pattern, *args, **kwargs):
            if pattern[1] == RDF.type and pattern[2] is None:
                untyped.append(pattern)
            return original_triples(pattern, *args, **kwargs)

        monkeypatch.setattr(store, "triples", triples)
        blocked.backend.query(Q.BLOCKED_PORTALS)
        assert untyped == []

    def test_find_path_including_blocked_portals_reads_no_other_portal(self, blocked, monkeypatch):
        reads = traversability_reads(blocked, monkeypatch)
        unbound = self.portal_lookups(blocked, monkeypatch)
        path = blocked.find_path("urn:holon:src", "urn:holon:sealed", include_blocked=True)
        assert [(str(p.iri), p.is_traversable) for p in path] == [("urn:portal:sealed", False)]
        assert reads == ["listed"]
        assert unbound == []


@pytest.mark.usefixtures("either_read")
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


def add_unnameable_portals(ds, unnameable):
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


def serves_capability(ds, portal):
    from rdflib import URIRef

    registry = ds.backend.dataset.graph(URIRef(ds.registry_iri))
    registry.add((portal, URIRef("urn:holonic:ontology:servesCapability"), URIRef("urn:cap:c")))


@pytest.mark.usefixtures("either_read")
@pytest.mark.parametrize("unnameable", UNNAMEABLE_IRIS)
class TestIriThatSparqlCannotName:
    """An IRI a SPARQL ``IRIREF`` excludes (holonic#70).

    No query can name a portal with such an IRI, so ``traverse_portal``
    cannot run it.
    """

    @pytest.fixture
    def stored(self, ds, unnameable):
        add_unnameable_portals(ds, unnameable)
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

    def test_find_path_with_a_capability_including_blocked_portals_reports_it(
        self, stored, unnameable
    ):
        from rdflib import URIRef

        serves_capability(stored, URIRef(f"{unnameable}-u"))
        path = stored.find_path(
            "urn:holon:s", "urn:holon:u", capability="urn:cap:c", include_blocked=True
        )
        assert [(str(p.iri), p.is_traversable) for p in path] == [(f"{unnameable}-u", False)]

    def test_find_portal_reports_it_not_traversable(self, stored, unnameable):
        assert not stored.find_portal("urn:holon:s", "urn:holon:u").is_traversable

    def test_traverse_uses_the_open_portal(self, stored):
        stored.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert delivered_to_t(stored) == {("urn:y", "urn:via", "urn:portal:open")}

    def test_traverse_portal_refuses_it(self, stored, unnameable):
        with pytest.raises(ValueError, match="unsafe for RDF serialization"):
            stored.traverse_portal(f"{unnameable}-u")

    def test_find_traversable_portal_skips_it(self, stored):
        assert stored._portals.find_traversable_portal("urn:holon:s", "urn:holon:u") is None
        found = stored._portals.find_traversable_portal("urn:holon:s", "urn:holon:t")
        assert str(found.iri) == "urn:portal:open"

    def test_find_path_and_traverse_path_take_the_open_route_around_it(self, stored):
        stored.add_holon("urn:holon:v", "v")
        stored.add_interior("urn:holon:v", "")
        stored.add_portal("urn:portal:sv", "urn:holon:s", "urn:holon:v", COPY_ALL)
        stored.add_portal("urn:portal:vu", "urn:holon:v", "urn:holon:u", COPY_ALL)
        path = stored.find_path("urn:holon:s", "urn:holon:u")
        assert [(str(p.iri), p.is_traversable) for p in path] == [
            ("urn:portal:sv", True),
            ("urn:portal:vu", True),
        ]
        assert len(stored.traverse_path("urn:holon:s", "urn:holon:u", validate=False)) == 2


def add_template_portals(ds):
    """An open portal out of ``src``, a portal another graph also types
    ``cga:PortalTemplate``, and a plain, a sealed, and a closed template.
    """
    for name in ("src", "open", "also-template"):
        ds.add_holon(f"urn:holon:{name}", name)
    ds.add_portal("urn:portal:open", "urn:holon:src", "urn:holon:open", COPY_ALL)
    ds.add_portal("urn:portal:also-template", "urn:holon:src", "urn:holon:also-template", COPY_ALL)
    ds.add_interior(
        "urn:holon:open",
        "<urn:portal:also-template> a <urn:holonic:ontology:PortalTemplate> .",
    )
    statements = {
        "plain": None,
        "sealed": "a cga:SealedPortal",
        "closed": "cga:isTraversable false",
    }
    for name, statement in statements.items():
        ds.add_portal_template(
            f"urn:template:{name}",
            "urn:holon:src",
            "urn:holon:src",
            COPY_ALL,
            extra_ttl=f"<urn:template:{name}> {statement} ." if statement else None,
        )


def add_duplicated_portals(ds):
    """Portals out of ``src`` stated more than once.

    ``urn:portal:two-labels`` is declared in its boundary with one label
    and in ``src``'s interior with another, ``urn:portal:sealed-elsewhere``
    is typed ``cga:SealedPortal`` only in that interior,
    ``urn:portal:sealed-and-closed`` is both sealed and closed, and
    ``urn:portal:closed-twice`` is closed in its boundary and in that
    interior. Nothing in the interior is read.
    """
    for name in ("src", "two-labels", "sealed-elsewhere", "sealed-and-closed", "closed-twice"):
        ds.add_holon(f"urn:holon:{name}", name)
    ds.add_portal(
        "urn:portal:two-labels", "urn:holon:src", "urn:holon:two-labels", COPY_ALL, label="first"
    )
    ds.add_portal("urn:portal:sealed-elsewhere", "urn:holon:src", "urn:holon:sealed-elsewhere")
    ds.add_portal(
        "urn:portal:sealed-and-closed",
        "urn:holon:src",
        "urn:holon:sealed-and-closed",
        portal_type="cga:SealedPortal",
        extra_ttl="<urn:portal:sealed-and-closed> cga:isTraversable false .",
    )
    ds.add_portal(
        "urn:portal:closed-twice",
        "urn:holon:src",
        "urn:holon:closed-twice",
        COPY_ALL,
        extra_ttl="<urn:portal:closed-twice> cga:isTraversable false .",
    )
    ds.add_interior(
        "urn:holon:src",
        """
        @prefix cga: <urn:holonic:ontology:> .
        @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
        <urn:portal:two-labels> a cga:Portal ;
            cga:sourceHolon <urn:holon:src> ;
            cga:targetHolon <urn:holon:two-labels> ;
            rdfs:label "second" .
        <urn:portal:sealed-elsewhere> a cga:SealedPortal .
        <urn:portal:closed-twice> cga:isTraversable false .
        """,
    )


def add_blank_node_portals(ds):
    """``s`` reaches ``t`` through an open portal and a sealed blank-node
    portal, and reaches ``u`` only through an open blank-node portal.

    Another writer stored the blank-node portals.
    """
    for name in ("s", "t", "u"):
        ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior(f"urn:holon:{name}", "")
    ds.add_interior("urn:holon:s", "<urn:y> a <urn:T> .")
    ds.add_portal("urn:portal:open", "urn:holon:s", "urn:holon:t", VIA_OPEN)
    ds.backend.parse_into(
        ds.registry_iri,
        f"""
        @prefix cga: <urn:holonic:ontology:> .
        [] a cga:Portal, cga:SealedPortal ;
            cga:sourceHolon <urn:holon:s> ;
            cga:targetHolon <urn:holon:t> ;
            cga:constructQuery "{COPY_ALL}" .
        [] a cga:Portal ;
            cga:sourceHolon <urn:holon:s> ;
            cga:targetHolon <urn:holon:u> ;
            cga:constructQuery "{COPY_ALL}" .
        """,
    )


# ``Q.TRAVERSABLE_PORTALS`` as D-0.9.0-7 shipped it, before
# ``Q.BLOCKED_PORTALS`` replaced it.
TRAVERSABLE_BY_MINUS = """
PREFIX cga:  <urn:holonic:ontology:>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?portal ?source ?target ?label ?portalType
WHERE {
    graph ?g {
        ?portal cga:sourceHolon ?source ;
            cga:targetHolon ?target .
        OPTIONAL { ?portal rdfs:label ?label }
        OPTIONAL { ?portal a ?portalType . FILTER(?portalType != cga:Portal) }
    }
    MINUS {
        {
            SELECT DISTINCT ?sealedType
            WHERE { GRAPH ?sealedAxiomsIn { ?sealedType rdfs:subClassOf* cga:SealedPortal } }
        }
        GRAPH ?sealedIn { ?portal a ?sealedType }
    }
    MINUS {
        GRAPH ?closedIn { ?portal cga:isTraversable ?open . FILTER(?open = false) }
    }
    MINUS { GRAPH ?templateIn { ?portal a cga:PortalTemplate } }
}
"""

TRAVERSABILITY_FIXTURES = {
    "routes": add_traversability_fixture,
    "differently-blocked": add_differently_blocked_portals,
    "subclasses": add_subclass_fixture,
    "subclasses-in-the-registry": add_declared_portals,
    "split-sealed-chain": lambda ds: add_split_chain(ds, "SealedPortal"),
    "split-icon-chain": lambda ds: add_split_chain(ds, "IconPortal"),
    "templates": add_template_portals,
    "duplicates": add_duplicated_portals,
    "blank-nodes": add_blank_node_portals,
    "unnameable": lambda ds: add_unnameable_portals(ds, UNNAMEABLE_IRIS[0]),
}


# A blocking statement in an interior blocked these under the MINUS form
# and is not read now (holonic#83).
OPENED_BY_THE_DECLARING_GRAPH_RULE = {
    add_differently_blocked_portals: {"urn:portal:closed-elsewhere"},
    add_duplicated_portals: {"urn:portal:sealed-elsewhere"},
}


@pytest.mark.parametrize("build", TRAVERSABILITY_FIXTURES.values(), ids=TRAVERSABILITY_FIXTURES)
class TestBlockedPortalQueries:
    """``Q.BLOCKED_PORTALS`` and ``Q.BLOCKED_AMONG_TEMPLATE`` block the portals
    ``traverse_portal`` refuses, as the ``MINUS`` form did (holonic#70).
    """

    @pytest.fixture
    def built(self, ds, build):
        build(ds)
        return ds

    @staticmethod
    def portals(ds, query):
        return {str(r["portal"]) for r in ds.backend.query(query)}

    @staticmethod
    def blocked(ds):
        from rdflib import URIRef

        from holonic import sparql as Q

        rows = ds.backend.query(Q.BLOCKED_PORTALS, registry=URIRef(ds.registry_iri))
        return {str(r["portal"]) for r in rows}

    @staticmethod
    def all_portals(ds):
        from rdflib import URIRef

        from holonic import sparql as Q

        return ds.backend.query(Q.ALL_PORTALS, registry=URIRef(ds.registry_iri))

    def named(self, ds):
        """The discovered portals a query can name."""
        from holonic._portals import _names_an_iri

        return {str(r["portal"]) for r in self.all_portals(ds) if _names_an_iri(r)}

    @staticmethod
    def refused(ds, portals):
        from holonic import sparql as Q

        return {
            p
            for p in portals
            if ds._portals._asks(Q.IS_SEALED_PORTAL, p) or ds._portals._asks(Q.IS_CLOSED_PORTAL, p)
        }

    def test_blocked_portals_are_those_traversal_refuses(self, built):
        named = self.named(built)
        assert named & self.blocked(built) == self.refused(built, named)

    def test_a_list_of_the_portals_blocks_the_same_portals(self, built):
        named = self.named(built)
        assert blocked_among(built, named) == named & self.blocked(built)

    def test_the_other_portals_are_those_the_minus_form_returned(self, built, build):
        named = self.named(built)
        opened = self.portals(built, TRAVERSABLE_BY_MINUS) & named
        opened |= OPENED_BY_THE_DECLARING_GRAPH_RULE.get(build, set())
        assert named - self.blocked(built) == opened

    def test_discovery_reports_the_others_traversable(self, built, either_read):
        named = self.named(built)
        rows = self.all_portals(built)
        traversable = built._portals._traversable(_portal_infos(rows))
        assert traversable == named - self.refused(built, named)


@pytest.mark.usefixtures("either_read")
@pytest.mark.parametrize("rows", ["rdflib", "jena"])
class TestBlankNodePortal:
    """A portal that is a blank node, which another writer can store (holonic#70).

    No query can name it, so ``traverse_portal`` cannot run it.
    """

    @pytest.fixture
    def stored(self, ds, rows, monkeypatch):
        add_blank_node_portals(ds)
        if rows == "jena":
            jena_rows(ds, monkeypatch)
        return ds

    @staticmethod
    def reported(found):
        return sorted((p.target_iri, p.is_traversable) for p in found)

    @pytest.mark.parametrize("limit", [None, 3])
    def test_find_portals_from_reports_it_not_traversable(self, stored, limit):
        found = stored.find_portals_from("urn:holon:s", limit=limit)
        assert self.reported(found) == [
            ("urn:holon:t", False),
            ("urn:holon:t", True),
            ("urn:holon:u", False),
        ]
        assert [str(p.iri) for p in found if p.is_traversable] == ["urn:portal:open"]

    def test_find_portals_to_reports_it_not_traversable(self, stored):
        assert self.reported(stored.find_portals_to("urn:holon:u")) == [("urn:holon:u", False)]

    def test_find_path_does_not_cross_it(self, stored):
        assert stored.find_path("urn:holon:s", "urn:holon:u") is None

    def test_find_path_including_blocked_portals_reports_it(self, stored):
        path = stored.find_path("urn:holon:s", "urn:holon:u", include_blocked=True)
        assert [p.is_traversable for p in path] == [False]

    def test_find_path_with_a_capability_does_not_cross_it(self, stored):
        stored.backend.update(f"""
            PREFIX cga: <urn:holonic:ontology:>
            INSERT {{ GRAPH <{stored.registry_iri}> {{ ?p cga:servesCapability <urn:cap:c> }} }}
            WHERE {{ GRAPH <{stored.registry_iri}> {{ ?p cga:sourceHolon ?s }} }}
        """)
        found = stored.find_path(
            "urn:holon:s", "urn:holon:u", capability="urn:cap:c", include_blocked=True
        )
        assert found is None

    def test_find_portal_reports_it_not_traversable(self, stored):
        assert not stored.find_portal("urn:holon:s", "urn:holon:u").is_traversable

    def test_find_traversable_portal_skips_it(self, stored):
        assert stored._portals.find_traversable_portal("urn:holon:s", "urn:holon:u") is None

    @pytest.mark.parametrize("order", ["stored", "reversed"])
    def test_traverse_uses_the_open_portal(self, stored, order, monkeypatch):
        from holonic import sparql as Q

        query = stored.backend.query

        def ordered(sparql, **bindings):
            found = query(sparql, **bindings)
            return found[::-1] if order == "reversed" and sparql == Q.FIND_PORTALS_DIRECT else found

        monkeypatch.setattr(stored.backend, "query", ordered)
        stored.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert delivered_to_t(stored) == {("urn:y", "urn:via", "urn:portal:open")}


@pytest.mark.parametrize("rows", ["rdflib", "jena"])
@pytest.mark.parametrize("identifier", ["zzz", None])
class TestBlankNodePortalsFollowIris:
    """Discovery orders blank-node portals after every IRI portal (holonic#72).

    SPARQL ``ORDER BY ?portal`` puts every blank node before every IRI.
    ``identifier`` is the blank node's identifier, or None for one rdflib
    generates.
    """

    S = "urn:holon:s"
    T = "urn:holon:t"

    @pytest.fixture
    def stored(self, ds, rows, identifier, monkeypatch):
        """``urn:portal:a`` and a blank-node portal from ``s`` to ``t``, each serving ``urn:cap:c``.

        Another writer stored the blank-node portal.
        """
        for holon in (self.S, self.T):
            ds.add_holon(holon, holon)
        ds.add_portal("urn:portal:a", self.S, self.T, COPY_ALL, capabilities=["urn:cap:c"])
        blank = BNode() if identifier is None else BNode(identifier)
        registry = ds.backend.dataset.graph(URIRef(ds.registry_iri))
        for predicate, value in (
            (RDF.type, URIRef(CGA_PORTAL)),
            (URIRef(f"{CGA}sourceHolon"), URIRef(self.S)),
            (URIRef(f"{CGA}targetHolon"), URIRef(self.T)),
            (URIRef(f"{CGA}servesCapability"), URIRef("urn:cap:c")),
        ):
            registry.add((blank, predicate, value))
        if rows == "jena":
            jena_rows(ds, monkeypatch)
        return ds

    @staticmethod
    def named(found):
        return [p.iri if p.is_traversable else None for p in found]

    def pages(self, method, *args, **kwargs):
        return [self.named(method(*args, limit=1, offset=n, **kwargs)) for n in range(3)]

    def test_find_portal_returns_the_iri_portal(self, stored):
        found = stored.find_portal(self.S, self.T)
        assert (found.iri, found.is_traversable) == ("urn:portal:a", True)
        assert stored._portals.find_named_portal(self.S, self.T).iri == "urn:portal:a"

    def test_find_portals_from_lists_the_blank_node_last(self, stored):
        assert self.named(stored.find_portals_from(self.S)) == ["urn:portal:a", None]
        assert self.pages(stored.find_portals_from, self.S) == [["urn:portal:a"], [None], []]

    def test_find_portals_from_serving_lists_the_blank_node_last(self, stored):
        found = stored.find_portals_from(self.S, capability="urn:cap:c")
        assert self.named(found) == ["urn:portal:a", None]
        pages = self.pages(stored.find_portals_from, self.S, capability="urn:cap:c")
        assert pages == [["urn:portal:a"], [None], []]

    def test_find_portals_to_lists_the_blank_node_last(self, stored):
        assert self.named(stored.find_portals_to(self.T)) == ["urn:portal:a", None]
        assert self.pages(stored.find_portals_to, self.T) == [["urn:portal:a"], [None], []]


def add_open_iri_and_sealed_blank_node_spelled_alike(ds, blank_source, blank_target):
    """An open portal named by the relative IRI ``x1`` from ``a`` to ``b``, and a
    sealed blank-node portal with the identifier ``x1`` between the holons
    ``blank_source`` and ``blank_target`` of ``a``, ``b``, and ``c``.

    Another writer stored both.
    """
    from rdflib import RDF, BNode, URIRef

    cga = "urn:holonic:ontology:"
    for name in ("a", "b", "c"):
        ds.add_holon(f"urn:holon:{name}", name)
    registry = ds.backend.dataset.graph(URIRef(ds.registry_iri))
    for portal, source, target in (
        (URIRef("x1"), "a", "b"),
        (BNode("x1"), blank_source, blank_target),
    ):
        registry.add((portal, RDF.type, URIRef(cga + "Portal")))
        registry.add((portal, URIRef(cga + "sourceHolon"), URIRef(f"urn:holon:{source}")))
        registry.add((portal, URIRef(cga + "targetHolon"), URIRef(f"urn:holon:{target}")))
    registry.add((BNode("x1"), RDF.type, URIRef(cga + "SealedPortal")))


@pytest.mark.usefixtures("either_read")
class TestIriSpelledAsABlankNode:
    """A blank-node portal and an IRI portal with the same string are told apart (holonic#70)."""

    def test_find_portals_from(self, ds):
        add_open_iri_and_sealed_blank_node_spelled_alike(ds, "a", "c")
        found = ds.find_portals_from("urn:holon:a")
        assert sorted((str(p.target_iri), p.is_traversable) for p in found) == [
            ("urn:holon:b", True),
            ("urn:holon:c", False),
        ]

    def test_find_portals_to(self, ds):
        add_open_iri_and_sealed_blank_node_spelled_alike(ds, "c", "b")
        found = ds.find_portals_to("urn:holon:b")
        assert sorted((str(p.source_iri), p.is_traversable) for p in found) == [
            ("urn:holon:a", True),
            ("urn:holon:c", False),
        ]

    def test_find_path_crosses_the_iri_portal_only(self, ds):
        add_open_iri_and_sealed_blank_node_spelled_alike(ds, "a", "c")
        assert ds.find_path("urn:holon:a", "urn:holon:c") is None
        path = ds.find_path("urn:holon:a", "urn:holon:b")
        assert [(str(p.iri), p.is_traversable) for p in path] == [("x1", True)]

    def test_find_path_including_blocked_portals_marks_each_hop(self, ds):
        add_open_iri_and_sealed_blank_node_spelled_alike(ds, "b", "c")
        path = ds.find_path("urn:holon:a", "urn:holon:c", include_blocked=True)
        assert [(str(p.target_iri), p.is_traversable) for p in path] == [
            ("urn:holon:b", True),
            ("urn:holon:c", False),
        ]

    def test_find_path_with_a_capability_crosses_only_a_portal_serving_it(self, ds):
        from rdflib import BNode, URIRef

        add_open_iri_and_sealed_blank_node_spelled_alike(ds, "a", "c")
        serves_capability(ds, BNode("x1"))
        assert ds.find_path("urn:holon:a", "urn:holon:b", capability="urn:cap:c") is None
        assert ds.find_path("urn:holon:a", "urn:holon:c", capability="urn:cap:c") is None
        serves_capability(ds, URIRef("x1"))
        path = ds.find_path("urn:holon:a", "urn:holon:b", capability="urn:cap:c")
        assert [(str(p.iri), p.is_traversable) for p in path] == [("x1", True)]

    def test_find_path_including_blocked_portals_with_a_capability(self, ds):
        from rdflib import URIRef

        add_open_iri_and_sealed_blank_node_spelled_alike(ds, "a", "c")
        serves_capability(ds, URIRef("x1"))
        found = ds.find_path(
            "urn:holon:a", "urn:holon:c", capability="urn:cap:c", include_blocked=True
        )
        assert found is None

    @pytest.mark.parametrize("blank_first", [True, False])
    def test_a_blank_hop_beside_the_iri_takes_none_of_its_capabilities(
        self, ds, blank_first, monkeypatch
    ):
        import holonic._portals

        add_open_iri_and_sealed_blank_node_spelled_alike(ds, "a", "b")
        serves_capability(ds, URIRef("x1"))
        fold = holonic._portals._portal_infos

        def ordered(rows, **kwargs):
            found = fold(rows, **kwargs)
            return sorted(found, key=lambda p: p.is_traversable == blank_first)

        monkeypatch.setattr(holonic._portals, "_portal_infos", ordered)
        path = ds.find_path(
            "urn:holon:a", "urn:holon:b", capability="urn:cap:c", include_blocked=True
        )
        assert [(str(p.iri), p.is_traversable, p.capabilities) for p in path] == [
            ("x1", True, ("urn:cap:c",))
        ]

    @pytest.mark.parametrize("blank_first", [True, False])
    def test_find_traversable_portal_returns_the_iri_portal(self, ds, blank_first, monkeypatch):
        from holonic import sparql as Q

        add_open_iri_and_sealed_blank_node_spelled_alike(ds, "a", "b")
        query = ds.backend.query

        def ordered(sparql, **bindings):
            found = query(sparql, **bindings)
            if sparql == Q.FIND_PORTALS_DIRECT:
                found = sorted(found, key=lambda r: r["portalIsBlank"] != blank_first)
            return found

        monkeypatch.setattr(ds.backend, "query", ordered)
        found = ds._portals.find_traversable_portal("urn:holon:a", "urn:holon:b")
        assert (str(found.iri), found.is_traversable) == ("x1", True)

    def test_remove_holon_keeps_the_iri_portal(self, ds):
        add_open_iri_and_sealed_blank_node_spelled_alike(ds, "c", "b")
        ds.remove_holon("urn:holon:c")
        path = ds.find_path("urn:holon:a", "urn:holon:b")
        assert [(str(p.iri), p.is_traversable) for p in path] == [("x1", True)]

    def test_holon_neighborhood_has_an_edge_for_each(self, ds):
        add_open_iri_and_sealed_blank_node_spelled_alike(ds, "a", "c")
        edges = ds.holon_neighborhood("urn:holon:a", depth=1).edges
        assert sorted(str(e.target) for e in edges) == ["urn:holon:b", "urn:holon:c"]

    def test_find_portal_templates_returns_each(self, ds):
        from rdflib import RDF, RDFS, BNode, Literal, URIRef

        cga = "urn:holonic:ontology:"
        ds.add_holon("urn:holon:a", "a")
        registry = ds.backend.dataset.graph(URIRef(ds.registry_iri))
        for template, label in ((URIRef("t1"), "iri"), (BNode("t1"), "blank")):
            registry.add((template, RDF.type, URIRef(cga + "PortalTemplate")))
            registry.add((template, URIRef(cga + "sourceHolon"), URIRef("urn:holon:a")))
            registry.add((template, RDFS.label, Literal(label)))
        found = ds.find_portal_templates()
        assert sorted(t.label for t in found) == ["blank", "iri"]
        assert [t.iri for t in found if t.label == "iri"] == ["t1"]


def add_blank_node_spelling_another_pairs_portal(ds):
    """A blank-node portal with the identifier ``x1`` is the only portal from
    ``a`` to ``b``, and an open portal named by the relative IRI ``x1`` joins
    ``c`` to ``d``. Each copies its source's interior.

    Another writer stored both.
    """
    from rdflib import RDF, BNode, Literal, URIRef

    cga = "urn:holonic:ontology:"
    for name in ("a", "b", "c", "d"):
        ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior(f"urn:holon:{name}", "")
    ds.add_interior("urn:holon:c", "<urn:y> a <urn:T> .")
    registry = ds.backend.dataset.graph(URIRef(ds.registry_iri))
    for portal, source, target in ((BNode("x1"), "a", "b"), (URIRef("x1"), "c", "d")):
        registry.add((portal, RDF.type, URIRef(cga + "Portal")))
        registry.add((portal, URIRef(cga + "sourceHolon"), URIRef(f"urn:holon:{source}")))
        registry.add((portal, URIRef(cga + "targetHolon"), URIRef(f"urn:holon:{target}")))
        registry.add((portal, URIRef(cga + "constructQuery"), Literal(COPY_ALL)))


class TestBlankNodeSpellingAnotherPairsPortal:
    """Traversal between a pair joined only by a blank-node portal (holonic#70).

    The blank node's identifier spells the IRI of a portal between two
    other holons, which traversal must not run.
    """

    @pytest.fixture
    def stored(self, ds):
        add_blank_node_spelling_another_pairs_portal(ds)
        return ds

    def test_traverse_refuses_it(self, stored):
        with pytest.raises(ValueError, match="blank node"):
            stored.traverse("urn:holon:a", "urn:holon:b", validate=False)
        assert graph_triples(stored, "urn:holon:b/interior") == set()

    def test_dry_run_refuses_it(self, stored):
        with pytest.raises(ValueError, match="blank node"):
            stored.dry_run("urn:holon:a", "urn:holon:b")

    def test_rollback_of_an_activity_recorded_before_0_9_0_refuses_it(self, stored):
        stored.add_interior("urn:holon:b", "<urn:y> a <urn:T> .")
        stored.backend.update(f"""
            PREFIX prov: <{PROV}>
            INSERT DATA {{ GRAPH <urn:holon:b/context> {{
                <urn:prov:traversal:legacy> a prov:Activity ;
                    prov:used <urn:holon:a> ;
                    prov:generated <urn:holon:b> .
                <urn:holon:b> prov:wasDerivedFrom <urn:holon:a> .
            }} }}
        """)
        before = graph_triples(stored, "urn:holon:b/interior")
        with pytest.raises(ValueError, match="blank node"):
            stored.rollback_traversal("urn:prov:traversal:legacy")
        assert graph_triples(stored, "urn:holon:b/interior") == before
