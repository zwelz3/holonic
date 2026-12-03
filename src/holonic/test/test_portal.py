"""Tests for portal discovery, traversal, and path finding."""

import pytest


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

    def test_unknown_capability_finds_nothing(self, capabilities):
        assert capabilities.find_portals_from("urn:holon:src", capability="urn:cap:none") == []
        assert (
            capabilities.find_path("urn:holon:src", "urn:holon:work", capability="urn:cap:none")
            is None
        )
