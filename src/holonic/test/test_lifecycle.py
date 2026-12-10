"""Tests for structural lifecycle methods added in 0.4.2.

Covers:

- ``HolonicDataset.remove_holon(iri)``
- ``HolonicDataset.remove_portal(portal_iri)``
- ``HolonicDataset.remove_layer(holon_iri, graph_iri)``
- Extended ``add_portal()`` signature (optional ``construct_query``,
  ``portal_type``, ``extra_ttl``)
"""

import itertools

import pytest
from rdflib import BNode, Graph, URIRef

from holonic import HolonicDataset, RdflibBackend
from holonic import sparql as Q
from holonic._metadata import _inventory_iri
from holonic.backends._bindings import substitute_bindings

# ══════════════════════════════════════════════════════════════
# Change 3 -- extensible add_portal()
# ══════════════════════════════════════════════════════════════


class TestAddPortalExtensibility:
    """Portal creation with optional query + custom type + extra triples."""

    def test_add_portal_without_construct_query(self, ds):
        """construct_query=None produces a portal with no cga:constructQuery."""
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_portal(
            "urn:portal:a-to-b",
            source_iri="urn:holon:a",
            target_iri="urn:holon:b",
            construct_query=None,
        )
        portals = ds.find_portals_from("urn:holon:a")
        assert len(portals) == 1
        assert portals[0].iri == "urn:portal:a-to-b"
        assert portals[0].construct_query is None

    def test_add_portal_with_sealed_type(self, ds):
        """portal_type overrides the default cga:TransformPortal."""
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_portal(
            "urn:portal:sealed",
            source_iri="urn:holon:a",
            target_iri="urn:holon:b",
            portal_type="cga:SealedPortal",
        )
        # Verify the type triple
        rows = list(
            ds.query(
                """
            PREFIX cga: <urn:holonic:ontology:>
            SELECT (COUNT(*) AS ?n) WHERE {
                GRAPH ?g {
                    <urn:portal:sealed> a cga:SealedPortal .
                }
            }
            """
            )
        )
        assert rows and int(rows[0]["n"]) > 0

    def test_add_portal_with_extra_ttl(self, ds):
        """extra_ttl predicates land in both the boundary graph and registry."""
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_portal(
            "urn:portal:custom",
            source_iri="urn:holon:a",
            target_iri="urn:holon:b",
            portal_type="ext:CustomPortal",
            extra_ttl="""
                @prefix ext: <urn:ext:> .
                <urn:portal:custom> ext:weight "0.87"^^<http://www.w3.org/2001/XMLSchema#decimal> ;
                    ext:transformRef <urn:model:v1> .
            """,
        )

        # Extra triples reachable via SPARQL in the boundary graph
        boundary_rows = list(
            ds.query(
                """
            PREFIX ext: <urn:ext:>
            SELECT ?ref WHERE {
                GRAPH <urn:holon:a/boundary> {
                    <urn:portal:custom> ext:transformRef ?ref .
                }
            }
            """
            )
        )
        assert len(boundary_rows) == 1
        assert str(boundary_rows[0]["ref"]) == "urn:model:v1"

        # Also mirrored in the registry
        registry_rows = list(
            ds.query(
                """
            PREFIX ext: <urn:ext:>
            SELECT ?ref WHERE {
                GRAPH <urn:holarchy:registry> {
                    <urn:portal:custom> ext:transformRef ?ref .
                }
            }
            """
            )
        )
        assert len(registry_rows) == 1

    def test_existing_positional_call_still_works(self, ds):
        """The 0.3.x/0.4.0 positional construct_query call is unchanged."""
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_portal(
            "urn:portal:legacy",
            "urn:holon:a",
            "urn:holon:b",
            "CONSTRUCT { ?s ?p ?o } WHERE { GRAPH ?g { ?s ?p ?o } }",
        )
        portals = ds.find_portals_from("urn:holon:a")
        assert len(portals) == 1
        assert portals[0].construct_query is not None


# ══════════════════════════════════════════════════════════════
# Change 2 -- remove_portal()
# ══════════════════════════════════════════════════════════════


class TestRemovePortal:
    """Portal lifecycle: safe removal without touching other portals."""

    def _setup_two_portals(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_holon("urn:holon:c", "C")
        # Two SHACL shapes in the source boundary graph, so we can
        # prove the boundary graph survives portal removal.
        ds.add_boundary(
            "urn:holon:a",
            """
            @prefix sh: <http://www.w3.org/ns/shacl#> .
            <urn:shapes:One> a sh:NodeShape ;
                sh:targetClass <urn:type:One> .
            """,
        )
        ds.add_portal(
            "urn:portal:a-to-b",
            source_iri="urn:holon:a",
            target_iri="urn:holon:b",
            construct_query="CONSTRUCT { ?s ?p ?o } WHERE { GRAPH ?g { ?s ?p ?o } }",
        )
        ds.add_portal(
            "urn:portal:a-to-c",
            source_iri="urn:holon:a",
            target_iri="urn:holon:c",
            construct_query="CONSTRUCT { ?s ?p ?o } WHERE { GRAPH ?g { ?s ?p ?o } }",
        )

    def test_remove_portal_returns_true_when_exists(self, ds):
        self._setup_two_portals(ds)
        result = ds.remove_portal("urn:portal:a-to-b")
        assert result is True

    def test_remove_portal_returns_false_when_missing(self, ds):
        """Idempotent: unknown portal IRI returns False, no error."""
        result = ds.remove_portal("urn:portal:does-not-exist")
        assert result is False

    def test_remove_portal_removes_only_that_portal(self, ds):
        """Sibling portal in the same boundary graph stays discoverable."""
        self._setup_two_portals(ds)
        ds.remove_portal("urn:portal:a-to-b")
        from_a = ds.find_portals_from("urn:holon:a")
        assert len(from_a) == 1
        assert from_a[0].iri == "urn:portal:a-to-c"

    def test_remove_portal_clears_incoming_discovery(self, ds):
        """find_portals_to no longer returns the removed portal."""
        self._setup_two_portals(ds)
        ds.remove_portal("urn:portal:a-to-b")
        assert ds.find_portals_to("urn:holon:b") == []
        # Unrelated target still has its portal
        to_c = ds.find_portals_to("urn:holon:c")
        assert len(to_c) == 1

    def test_remove_portal_preserves_boundary_graph(self, ds):
        """SHACL shapes in the shared boundary graph are untouched."""
        self._setup_two_portals(ds)
        ds.remove_portal("urn:portal:a-to-b")
        # SHACL shape still present
        shape_rows = list(
            ds.query(
                """
            PREFIX sh: <http://www.w3.org/ns/shacl#>
            SELECT ?s WHERE {
                GRAPH <urn:holon:a/boundary> {
                    ?s a sh:NodeShape .
                }
            }
            """
            )
        )
        assert len(shape_rows) == 1

    def test_remove_and_recreate_portal_is_clean(self, ds):
        """Removing then re-adding the same portal IRI produces clean state."""
        self._setup_two_portals(ds)
        ds.remove_portal("urn:portal:a-to-b")
        ds.add_portal(
            "urn:portal:a-to-b",
            source_iri="urn:holon:a",
            target_iri="urn:holon:b",
            construct_query="CONSTRUCT { ?s ?p ?o } WHERE { GRAPH ?g { ?s ?p ?o } }",
        )
        from_a = ds.find_portals_from("urn:holon:a")
        assert len(from_a) == 2


# ══════════════════════════════════════════════════════════════
# Change 1 -- remove_holon()
# ══════════════════════════════════════════════════════════════


def add_portals_copied_by_a_traversal_fixture(ds):
    """Copy the portals ``a -> b`` and ``c -> d`` into ``b``'s interior by traversing ``a -> b``."""
    for name in ("a", "b", "c", "d"):
        ds.add_holon(f"urn:holon:{name}", name)
    copy_everything = "CONSTRUCT { ?s ?p ?o } WHERE { GRAPH ?g { ?s ?p ?o } }"
    ds.add_portal("urn:portal:a-to-b", "urn:holon:a", "urn:holon:b", copy_everything)
    ds.add_portal("urn:portal:c-to-d", "urn:holon:c", "urn:holon:d", copy_everything)
    ds.traverse("urn:holon:a", "urn:holon:b", unscoped_portals_allowed=True)


class TestRemoveHolon:
    """Holon lifecycle: cascading cleanup of layers, portals, metadata."""

    def _setup_holarchy(self, ds):
        """Build a small holarchy for cleanup tests.

        Structure::

            root
            ├── child_a  (interior + boundary + context)
            └── child_b  (interior only)

            portal: child_a -> child_b
            portal: child_b -> child_a
        """
        ds.add_holon("urn:holon:root", "Root")
        ds.add_holon("urn:holon:child_a", "Child A", member_of="urn:holon:root")
        ds.add_holon("urn:holon:child_b", "Child B", member_of="urn:holon:root")

        ds.add_interior(
            "urn:holon:child_a",
            "<urn:x> a <urn:Thing> .",
        )
        ds.add_interior(
            "urn:holon:child_a",
            "<urn:y> a <urn:Thing> .",
            graph_iri="urn:holon:child_a/interior/fusion",
        )
        ds.add_boundary(
            "urn:holon:child_a",
            """
            @prefix sh: <http://www.w3.org/ns/shacl#> .
            <urn:shapes:S> a sh:NodeShape ;
                sh:targetClass <urn:Thing> .
            """,
        )
        ds.add_context("urn:holon:child_a", "<urn:e> <urn:p> <urn:o> .")

        ds.add_interior(
            "urn:holon:child_b",
            "<urn:z> a <urn:Thing> .",
        )

        ds.add_portal(
            "urn:portal:a-to-b",
            source_iri="urn:holon:child_a",
            target_iri="urn:holon:child_b",
            construct_query="CONSTRUCT { ?s ?p ?o } WHERE { GRAPH ?g { ?s ?p ?o } }",
        )
        ds.add_portal(
            "urn:portal:b-to-a",
            source_iri="urn:holon:child_b",
            target_iri="urn:holon:child_a",
            construct_query="CONSTRUCT { ?s ?p ?o } WHERE { GRAPH ?g { ?s ?p ?o } }",
        )

    def test_remove_holon_returns_true_when_exists(self, ds):
        self._setup_holarchy(ds)
        assert ds.remove_holon("urn:holon:child_a") is True

    def test_remove_holon_returns_false_when_missing(self, ds):
        """Idempotent: unknown holon IRI returns False, no error."""
        assert ds.remove_holon("urn:holon:does-not-exist") is False

    def test_remove_holon_deletes_all_layer_graphs(self, ds):
        """All four layer graphs for the removed holon are deleted."""
        self._setup_holarchy(ds)
        layer_graphs = [
            "urn:holon:child_a/interior",
            "urn:holon:child_a/interior/fusion",
            "urn:holon:child_a/boundary",
            "urn:holon:child_a/context",
        ]
        # Confirm they exist first
        for g in layer_graphs:
            assert ds.backend.graph_exists(g), f"{g} should exist before removal"

        ds.remove_holon("urn:holon:child_a")

        for g in layer_graphs:
            assert not ds.backend.graph_exists(g), f"{g} should be gone after removal"

    def test_remove_holon_removes_from_list_holons(self, ds):
        self._setup_holarchy(ds)
        ds.remove_holon("urn:holon:child_a")
        iris = [h.iri for h in ds.list_holons()]
        assert "urn:holon:child_a" not in iris
        # Other holons intact
        assert "urn:holon:root" in iris
        assert "urn:holon:child_b" in iris

    def test_remove_holon_orphans_children_not_deletes_them(self, ds):
        """Removing a parent leaves children alive with no memberOf."""
        self._setup_holarchy(ds)
        ds.remove_holon("urn:holon:root")
        iris = [h.iri for h in ds.list_holons()]
        # Root is gone
        assert "urn:holon:root" not in iris
        # Children survive
        assert "urn:holon:child_a" in iris
        assert "urn:holon:child_b" in iris
        # Their memberOf triples are gone
        rows = list(
            ds.query(
                """
            PREFIX cga: <urn:holonic:ontology:>
            SELECT ?child WHERE {
                GRAPH <urn:holarchy:registry> {
                    ?child cga:memberOf <urn:holon:root> .
                }
            }
            """
            )
        )
        assert rows == []

    def test_remove_holon_cascades_portals_outgoing_and_incoming(self, ds):
        """All portals incident to the holon are removed."""
        self._setup_holarchy(ds)
        ds.remove_holon("urn:holon:child_a")
        # Outgoing portal gone
        assert ds.find_portals_from("urn:holon:child_a") == []
        # Incoming portal gone
        assert ds.find_portals_to("urn:holon:child_a") == []
        # The remaining holon has neither side
        assert ds.find_portals_from("urn:holon:child_b") == []
        assert ds.find_portals_to("urn:holon:child_b") == []

    def test_remove_holon_clears_registry_bindings(self, ds):
        """No hasInterior / hasBoundary / hasContext residue in the registry."""
        self._setup_holarchy(ds)
        ds.remove_holon("urn:holon:child_a")
        rows = list(
            ds.query(
                """
            PREFIX cga: <urn:holonic:ontology:>
            SELECT ?p ?o WHERE {
                GRAPH <urn:holarchy:registry> {
                    <urn:holon:child_a> ?p ?o .
                }
            }
            """
            )
        )
        assert rows == []

    def test_remove_and_recreate_holon_is_clean(self, ds):
        """Re-adding a holon with the same IRI starts fresh."""
        self._setup_holarchy(ds)
        ds.remove_holon("urn:holon:child_a")
        ds.add_holon("urn:holon:child_a", "Child A (reborn)")
        ds.add_interior("urn:holon:child_a", "<urn:new> a <urn:Thing> .")

        # list_holons sees it
        iris = [h.iri for h in ds.list_holons()]
        assert "urn:holon:child_a" in iris

        # Only the new triple is in the interior
        rows = list(
            ds.query(
                """
            SELECT ?s WHERE {
                GRAPH <urn:holon:child_a/interior> { ?s a <urn:Thing> }
            }
            """
            )
        )
        subjects = {str(r["s"]) for r in rows}
        assert subjects == {"urn:new"}

    def test_a_portal_between_other_holons_declared_in_its_boundary_is_removed(self, ds):
        for name in ("a", "b", "c"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_boundary("urn:holon:a", "")
        ds.add_portal(
            "urn:portal:b-c",
            "urn:holon:b",
            "urn:holon:c",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
            graph_iri="urn:holon:a/boundary",
        )

        ds.remove_holon("urn:holon:a")

        assert ds.find_portals_from("urn:holon:b") == []
        assert not ds.backend.ask("ASK { GRAPH ?g { <urn:portal:b-c> ?p ?o } }")

    def test_a_copied_declaration_in_a_deleted_graph_leaves_the_portal_it_copies(self, ds):
        add_portals_copied_by_a_traversal_fixture(ds)
        boundary_before = len(ds.backend.get_graph("urn:holon:c/boundary"))

        ds.remove_holon("urn:holon:b")

        assert [p.iri for p in ds.find_portals_from("urn:holon:c")] == ["urn:portal:c-to-d"]
        assert len(ds.backend.get_graph("urn:holon:c/boundary")) == boundary_before


# ══════════════════════════════════════════════════════════════
# Eager metadata refresh behavior during cascade
# ══════════════════════════════════════════════════════════════


class TestRemoveHolonWithEagerMetadata:
    """Metadata invariants are preserved during cascading removal."""

    def test_eager_metadata_holds_after_remove(self):
        """After remove_holon with eager updates, registry metadata is consistent."""
        ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        ds.add_holon("urn:holon:a", "A")
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .")
        ds.remove_holon("urn:holon:a")
        # Registry metadata should reflect the absence of the layer graph.
        # Query the registry for any metadata records referencing the
        # removed graph -- there should be none.
        rows = list(
            ds.query(
                """
            PREFIX cga: <urn:holonic:ontology:>
            SELECT ?p ?o WHERE {
                GRAPH <urn:holarchy:registry> {
                    <urn:holon:a/interior> ?p ?o .
                }
            }
            """
            )
        )
        assert rows == []

    def test_class_inventory_of_a_deleted_graph_is_removed(self):
        ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        ds.add_holon("urn:holon:a", "A")
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .")
        ds.remove_holon("urn:holon:a")
        assert not ds.backend.ask("""
            ASK { GRAPH <urn:holarchy:registry> {
                ?record <urn:holonic:ontology:inGraph> <urn:holon:a/interior>
            } }
        """)

    @pytest.mark.parametrize("emptied", ["portal_in_shared", "permits_type", "portal_in_other"])
    def test_an_emptied_graph_another_holon_binds_keeps_its_metadata(self, emptied):
        ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        query = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
        if emptied == "portal_in_shared":
            graph, removed, role = "urn:g:shared", "urn:h:A", "BoundaryRole"
            for name in ("A", "B", "T"):
                ds.add_holon(f"urn:h:{name}", name)
            ds.add_boundary("urn:h:A", "", graph_iri=graph)
            ds.add_boundary("urn:h:B", "", graph_iri=graph)
            ds.add_portal("urn:p:at", "urn:h:A", "urn:h:T", query, graph_iri=graph)
        elif emptied == "permits_type":
            graph, removed, role = "urn:g:K", "urn:h:H", "BoundaryRole"
            for name in ("H", "Z"):
                ds.add_holon(f"urn:h:{name}", name)
            ds.add_boundary(
                "urn:h:H",
                "<urn:h:H> <urn:holonic:ontology:permitsType> <urn:ex:T> .",
                graph_iri=graph,
            )
            ds.add_boundary("urn:h:Z", "", graph_iri=graph)
        else:
            graph, removed, role = "urn:g:zi", "urn:h:H", "InteriorRole"
            for name in ("H", "Z"):
                ds.add_holon(f"urn:h:{name}", name)
            ds.add_interior("urn:h:Z", "", graph_iri=graph)
            ds.add_portal("urn:p:hz", "urn:h:H", "urn:h:Z", query, graph_iri=graph)

        assert ds.remove_holon(removed)

        assert not ds.backend.graph_exists(graph)
        assert ds.get_graph_metadata(graph).triple_count == 0
        assert ds.backend.ask(f"""
            PREFIX cga: <urn:holonic:ontology:>
            ASK {{ GRAPH <{ds.registry_iri}> {{
                <{graph}> a cga:HolonicGraph ; cga:graphRole cga:{role} .
            }} }}
        """)


class TestRemoveHolonSharedLayer:
    """A layer graph registered on several holons outlives one of them (#59)."""

    POLICY = "urn:graph:shared-policy"
    SHAPES = """
        @prefix sh: <http://www.w3.org/ns/shacl#> .
        <urn:shapes:FlowShape> a sh:NodeShape ;
            sh:targetSubjectsOf <urn:flow> ;
            sh:property [ sh:path <urn:flow> ; sh:maxCount 1 ] .
    """

    def _two_holons_sharing_a_boundary(self, ds):
        for name, flows in (("v1", "10"), ("v2", "20, 30")):
            holon = ds.add_holon(f"urn:holon:{name}", name)
            ds.add_interior(holon, f"<urn:pump> <urn:flow> {flows} .")
            ds.add_boundary(holon, self.SHAPES, graph_iri=self.POLICY)

    def _registry_rows(self, ds, subject):
        return ds.query(f"""
            SELECT ?p ?o WHERE {{ GRAPH <urn:holarchy:registry> {{ <{subject}> ?p ?o }} }}
        """)

    def test_removing_one_holon_keeps_the_shared_graph(self, ds):
        self._two_holons_sharing_a_boundary(ds)
        before = len(ds.backend.get_graph(self.POLICY))
        assert not ds.validate_membrane("urn:holon:v2").conforms

        ds.remove_holon("urn:holon:v1")

        assert len(ds.backend.get_graph(self.POLICY)) == before
        assert not ds.validate_membrane("urn:holon:v2").conforms
        assert self._registry_rows(ds, self.POLICY)

    def test_removing_one_holon_drops_its_binding(self, ds):
        self._two_holons_sharing_a_boundary(ds)
        ds.remove_holon("urn:holon:v1")
        assert not ds.backend.ask(f"""
            ASK {{ GRAPH ?g {{ <urn:holon:v1> ?p <{self.POLICY}> }} }}
        """)
        assert not ds.backend.graph_exists("urn:holon:v1/interior")

    def test_removing_the_last_holon_deletes_the_graph(self, ds):
        self._two_holons_sharing_a_boundary(ds)
        ds.remove_holon("urn:holon:v1")
        ds.remove_holon("urn:holon:v2")
        assert not ds.backend.graph_exists(self.POLICY)
        assert not self._registry_rows(ds, self.POLICY)

    def test_a_graph_shared_across_roles_is_kept(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .", graph_iri="urn:graph:x")
        ds.add_projection("urn:holon:b", "", graph_iri="urn:graph:x")
        ds.remove_holon("urn:holon:a")
        assert len(ds.backend.get_graph("urn:graph:x")) == 1

    def _graph_roles(self, ds, graph_iri):
        rows = ds.query(f"""
            SELECT ?o WHERE {{ GRAPH <urn:holarchy:registry> {{
                <{graph_iri}> <urn:holonic:ontology:graphRole> ?o
            }} }}
        """)
        return {str(r["o"]).removeprefix("urn:holonic:ontology:") for r in rows}

    def test_a_role_no_remaining_holon_binds_is_dropped(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .", graph_iri="urn:graph:x")
        ds.add_boundary("urn:holon:b", "", graph_iri="urn:graph:x")
        ds.backend.update("""
            INSERT DATA { GRAPH <urn:holarchy:registry> {
                <urn:graph:x> <urn:holonic:ontology:graphRole> <urn:custom:Role>
            } }
        """)
        assert self._graph_roles(ds, "urn:graph:x") == {
            "InteriorRole",
            "BoundaryRole",
            "urn:custom:Role",
        }

        ds.remove_holon("urn:holon:a")

        assert self._graph_roles(ds, "urn:graph:x") == {"BoundaryRole", "urn:custom:Role"}
        assert ds.backend.ask("""
            ASK { GRAPH <urn:holarchy:registry> {
                <urn:graph:x> a <urn:holonic:ontology:HolonicGraph>
            } }
        """)

    def test_a_role_another_holon_still_binds_is_kept(self, ds):
        self._two_holons_sharing_a_boundary(ds)
        ds.remove_holon("urn:holon:v1")
        assert self._graph_roles(ds, self.POLICY) == {"BoundaryRole"}

    def test_eager_metadata_of_a_kept_graph_follows_the_portal_cascade(self):
        ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        for name in ("a", "b", "c"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_boundary("urn:holon:a", self.SHAPES, graph_iri=self.POLICY)
        ds.add_boundary("urn:holon:b", self.SHAPES, graph_iri=self.POLICY)
        ds.add_portal(
            "urn:portal:a-c",
            "urn:holon:a",
            "urn:holon:c",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
            graph_iri=self.POLICY,
        )
        before = len(ds.backend.get_graph(self.POLICY))

        ds.remove_holon("urn:holon:a")

        actual = len(ds.backend.get_graph(self.POLICY))
        assert actual < before
        assert ds.get_graph_metadata(self.POLICY).triple_count == actual

    def test_eager_metadata_of_another_holons_graph_follows_the_portal_cascade(self):
        ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        ds.add_holon("urn:holon:a", "a")
        ds.add_holon("urn:holon:b", "b")
        ds.add_boundary("urn:holon:b", self.SHAPES)
        ds.add_portal(
            "urn:portal:b-a",
            "urn:holon:b",
            "urn:holon:a",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )

        ds.remove_holon("urn:holon:a")

        actual = len(ds.backend.get_graph("urn:holon:b/boundary"))
        assert ds.get_graph_metadata("urn:holon:b/boundary").triple_count == actual

    def test_metadata_of_a_kept_graph_is_not_refreshed_when_updates_are_off(self):
        ds = HolonicDataset(RdflibBackend(), metadata_updates="off")
        self._two_holons_sharing_a_boundary(ds)
        ds.remove_holon("urn:holon:v1")
        assert ds.get_graph_metadata(self.POLICY) is None


CGA = "urn:holonic:ontology:"
REGISTRY = "urn:holarchy:registry"


def add_stray_bindings_fixture(ds):
    """Two holons share a boundary that only they register in the registry.

    The shared boundary also holds a binding by an unregistered subject and
    a policy triple about ``urn:holon:v1``. A third holon's interior binds
    ``urn:holon:v1`` to the shared boundary, and ``urn:holon:v1`` binds an
    extra graph with ``cga:hasLayer``.
    """
    policy = TestRemoveHolonSharedLayer.POLICY
    for name in ("v1", "v2"):
        holon = ds.add_holon(f"urn:holon:{name}", name)
        ds.add_boundary(holon, TestRemoveHolonSharedLayer.SHAPES, graph_iri=policy)
    ds.backend.parse_into(
        policy,
        f"""
        <urn:holon:unregistered> <{CGA}hasBoundary> <{policy}> .
        <urn:holon:v1> <{CGA}permitsType> <urn:Aux> .
        <urn:holon:v2> <{CGA}permitsType> <urn:Kept> .
        """,
    )
    ds.add_holon("urn:holon:archive", "archive")
    ds.add_interior("urn:holon:archive", f"<urn:holon:v1> <{CGA}hasBoundary> <{policy}> .")
    ds.backend.parse_into(REGISTRY, f"<urn:holon:v1> <{CGA}hasLayer> <urn:graph:extra> .")
    ds.backend.parse_into("urn:graph:extra", "<urn:s> <urn:p> <urn:o> .")


def statements_about(ds, subject, graph_iri):
    rows = ds.query(f"SELECT ?p ?o WHERE {{ GRAPH <{graph_iri}> {{ <{subject}> ?p ?o }} }}")
    return {(str(r["p"]), str(r["o"])) for r in rows}


class TestRemoveHolonSharingScope:
    """Only a holon typed in the registry keeps a shared layer graph (#68)."""

    POLICY = TestRemoveHolonSharedLayer.POLICY

    def _binding(self, holon, predicate="hasBoundary", graph_iri=POLICY):
        return f"<{holon}> <{CGA}{predicate}> <{graph_iri}> ."

    def test_a_binding_in_another_holons_interior_does_not_keep_the_graph(self, ds):
        add_stray_bindings_fixture(ds)
        ds.remove_holon("urn:holon:v1")
        ds.remove_holon("urn:holon:v2")
        assert not ds.backend.graph_exists(self.POLICY)
        assert not statements_about(ds, self.POLICY, REGISTRY)

    def test_a_binding_in_the_graph_itself_does_not_keep_it(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_boundary("urn:holon:a", "", graph_iri=self.POLICY)
        ds.backend.parse_into(self.POLICY, self._binding(self.POLICY))
        ds.remove_holon("urn:holon:a")
        assert not ds.backend.graph_exists(self.POLICY)

    def test_a_registered_holons_binding_outside_the_registry_keeps_the_graph(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_boundary("urn:holon:a", TestRemoveHolonSharedLayer.SHAPES, graph_iri=self.POLICY)
        ds.add_interior("urn:holon:b", self._binding("urn:holon:b"))
        before = len(ds.backend.get_graph(self.POLICY))
        ds.remove_holon("urn:holon:a")
        assert len(ds.backend.get_graph(self.POLICY)) == before

    def test_a_role_only_an_unregistered_subject_binds_is_dropped(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .", graph_iri="urn:graph:x")
        ds.add_boundary("urn:holon:b", "", graph_iri="urn:graph:x")
        ds.backend.parse_into(
            "urn:graph:x", self._binding("urn:holon:gone", "hasInterior", "urn:graph:x")
        )
        ds.remove_holon("urn:holon:a")
        assert statements_about(ds, "urn:graph:x", REGISTRY) >= {
            (f"{CGA}graphRole", f"{CGA}BoundaryRole")
        }
        assert (f"{CGA}graphRole", f"{CGA}InteriorRole") not in statements_about(
            ds, "urn:graph:x", REGISTRY
        )

    def test_a_kept_graph_loses_the_removed_holons_statements(self, ds):
        add_stray_bindings_fixture(ds)
        ds.remove_holon("urn:holon:v1")
        assert not statements_about(ds, "urn:holon:v1", self.POLICY)
        assert statements_about(ds, "urn:holon:v2", self.POLICY) == {
            (f"{CGA}permitsType", "urn:Kept")
        }

    def test_a_recreated_holon_has_no_policy_from_the_removed_one(self, ds):
        add_stray_bindings_fixture(ds)
        ds.remove_holon("urn:holon:v1")
        ds.add_holon("urn:holon:v1", "v1 recreated")
        ds.add_interior("urn:holon:v1", "<urn:a> a <urn:Aux> .")
        ds.add_boundary("urn:holon:v1", "", graph_iri=self.POLICY)
        untargeted = ds.validate_membrane("urn:holon:v1").untargeted
        assert [node.focus_node for node in untargeted] == ["urn:a"]

    def test_eager_metadata_of_a_kept_graph_follows_the_statement_removal(self):
        ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        add_stray_bindings_fixture(ds)
        ds.refresh_all_metadata()
        before = len(ds.backend.get_graph(self.POLICY))

        ds.remove_holon("urn:holon:v1")

        actual = len(ds.backend.get_graph(self.POLICY))
        assert actual < before
        assert ds.get_graph_metadata(self.POLICY).triple_count == actual

    def test_a_has_layer_graph_only_the_removed_holon_registers_is_deleted(self, ds):
        add_stray_bindings_fixture(ds)
        ds.remove_holon("urn:holon:v1")
        assert not ds.backend.graph_exists("urn:graph:extra")
        assert not statements_about(ds, "urn:holon:v1", REGISTRY)

    def test_a_has_layer_graph_another_holon_registers_is_kept(self, ds):
        add_stray_bindings_fixture(ds)
        ds.add_interior("urn:holon:v2", "", graph_iri="urn:graph:extra")
        ds.remove_holon("urn:holon:v1")
        assert len(ds.backend.get_graph("urn:graph:extra")) == 1

    def test_a_has_layer_binding_of_another_holon_keeps_the_graph(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_interior("urn:holon:a", "<urn:s> <urn:p> <urn:o> .", graph_iri="urn:graph:x")
        ds.backend.parse_into(REGISTRY, self._binding("urn:holon:b", "hasLayer", "urn:graph:x"))
        ds.remove_holon("urn:holon:a")
        assert len(ds.backend.get_graph("urn:graph:x")) == 1

    def test_a_holon_typed_outside_the_registry_does_not_keep_the_graph(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_boundary("urn:holon:a", TestRemoveHolonSharedLayer.SHAPES, graph_iri=self.POLICY)
        ds.add_holon("urn:holon:c", "C")
        ds.add_interior(
            "urn:holon:c",
            f"<urn:holon:ghost> a <{CGA}Holon> . " + self._binding("urn:holon:ghost"),
        )
        ds.remove_holon("urn:holon:a")
        assert not ds.backend.graph_exists(self.POLICY)

    def test_the_outcome_does_not_depend_on_registration_order(self):
        def remove_after_registering(first, second):
            ds = HolonicDataset(RdflibBackend())
            ds.add_holon("urn:holon:a", "A")
            ds.add_holon("urn:holon:b", "B")
            binding = self._binding("urn:holon:b", graph_iri="urn:g2")
            layers = {
                "urn:g1": lambda: ds.add_interior("urn:holon:a", binding, graph_iri="urn:g1"),
                "urn:g2": lambda: ds.add_boundary(
                    "urn:holon:a", "<urn:s> <urn:p> <urn:o> .", graph_iri="urn:g2"
                ),
            }
            layers[first]()
            layers[second]()
            ds.remove_holon("urn:holon:a")
            return (
                ds.backend.graph_exists("urn:g1"),
                ds.backend.graph_exists("urn:g2"),
                {o for p, o in statements_about(ds, "urn:g2", REGISTRY) if p == f"{CGA}graphRole"},
            )

        outcome = remove_after_registering("urn:g1", "urn:g2")
        assert outcome == remove_after_registering("urn:g2", "urn:g1")
        assert outcome == (False, False, set())


def binding(holon, predicate, graph_iri):
    return f"<{holon}> <{CGA}{predicate}> <{graph_iri}> ."


def add_chained_layer_bindings_fixture(ds, order=(0, 1, 2)):
    """H1 binds ``urn:graph:D``, ``urn:graph:K``, and ``urn:graph:J``, registered in ``order``.

    D states H2's ``cga:hasContext`` binding to K, K states H3's
    ``cga:hasProjection`` binding to J, and no other graph binds K or J.
    """
    for name in ("H1", "H2", "H3"):
        ds.add_holon(f"urn:holon:{name}", name)
    layers = [
        lambda: ds.add_interior(
            "urn:holon:H1",
            binding("urn:holon:H2", "hasContext", "urn:graph:K"),
            graph_iri="urn:graph:D",
        ),
        lambda: ds.add_context(
            "urn:holon:H1",
            binding("urn:holon:H3", "hasProjection", "urn:graph:J"),
            graph_iri="urn:graph:K",
        ),
        lambda: ds.add_projection(
            "urn:holon:H1", "<urn:s> <urn:p> <urn:o> .", graph_iri="urn:graph:J"
        ),
    ]
    for index in order:
        layers[index]()


def add_mutual_layer_bindings_fixture(ds):
    """H1 binds ``urn:graph:K`` and ``urn:graph:J``, each stating a binding to the other.

    K states H2's ``cga:hasProjection`` binding to J, and J states H3's
    ``cga:hasContext`` binding to K.
    """
    for name in ("H1", "H2", "H3"):
        ds.add_holon(f"urn:holon:{name}", name)
    ds.add_context(
        "urn:holon:H1",
        binding("urn:holon:H2", "hasProjection", "urn:graph:J"),
        graph_iri="urn:graph:K",
    )
    ds.add_projection(
        "urn:holon:H1",
        binding("urn:holon:H3", "hasContext", "urn:graph:K"),
        graph_iri="urn:graph:J",
    )


class TestRemoveHolonIgnoresBindingsInDeletedLayers:
    """A binding stated in a layer graph the call deletes keeps no graph (#84)."""

    def test_a_graph_bound_only_in_a_deleted_layer_is_deleted(self, ds):
        for name in ("H1", "H2"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior(
            "urn:holon:H1",
            binding("urn:holon:H2", "hasProjection", "urn:graph:K"),
            graph_iri="urn:graph:D",
        )
        ds.add_projection("urn:holon:H1", "<urn:s> <urn:p> <urn:o> .", graph_iri="urn:graph:K")
        assert ds.get_holon("urn:holon:H2").projection_graphs == ["urn:graph:K"]

        ds.remove_holon("urn:holon:H1")

        assert not ds.backend.graph_exists("urn:graph:K")
        assert not statements_about(ds, "urn:graph:K", REGISTRY)
        assert ds.get_holon("urn:holon:H2").projection_graphs == []

    @pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
    def test_a_chain_of_bindings_through_deleted_layers_keeps_no_graph(self, order):
        ds = HolonicDataset(RdflibBackend())
        add_chained_layer_bindings_fixture(ds, order)

        ds.remove_holon("urn:holon:H1")

        for graph_iri in ("urn:graph:D", "urn:graph:K", "urn:graph:J"):
            assert not ds.backend.graph_exists(graph_iri)
            assert not statements_about(ds, graph_iri, REGISTRY)

    def test_a_binding_in_a_kept_layer_keeps_the_graph(self, ds):
        for name in ("H1", "H2", "H3"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_boundary(
            "urn:holon:H1",
            binding("urn:holon:H3", "hasProjection", "urn:graph:K"),
            graph_iri="urn:graph:S",
        )
        ds.add_boundary("urn:holon:H2", "", graph_iri="urn:graph:S")
        ds.add_projection("urn:holon:H1", "<urn:s> <urn:p> <urn:o> .", graph_iri="urn:graph:K")

        ds.remove_holon("urn:holon:H1")

        assert ds.backend.graph_exists("urn:graph:S")
        assert len(ds.backend.get_graph("urn:graph:K")) == 1
        assert ds.get_holon("urn:holon:H3").projection_graphs == ["urn:graph:K"]

    def test_graphs_that_bind_each_other_are_kept(self, ds):
        add_mutual_layer_bindings_fixture(ds)

        ds.remove_holon("urn:holon:H1")

        assert ds.get_holon("urn:holon:H2").projection_graphs == ["urn:graph:J"]
        assert ds.get_holon("urn:holon:H3").context_graphs == ["urn:graph:K"]

    def test_a_binding_in_a_kept_layer_keeps_the_graph_when_another_is_deleted(self, ds):
        for name in ("H1", "H2", "H3"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_boundary(
            "urn:holon:H1",
            binding("urn:holon:H3", "hasProjection", "urn:graph:K"),
            graph_iri="urn:graph:S",
        )
        ds.add_boundary("urn:holon:H2", "", graph_iri="urn:graph:S")
        ds.add_projection("urn:holon:H1", "<urn:s> <urn:p> <urn:o> .", graph_iri="urn:graph:K")
        ds.add_interior("urn:holon:H1", "<urn:s> <urn:p> <urn:o> .", graph_iri="urn:graph:D")

        ds.remove_holon("urn:holon:H1")

        assert not ds.backend.graph_exists("urn:graph:D")
        assert len(ds.backend.get_graph("urn:graph:K")) == 1
        assert ds.get_holon("urn:holon:H3").projection_graphs == ["urn:graph:K"]

    def test_an_unregistered_subject_keeps_no_graph_a_deleted_layer_bound(self, ds):
        for name in ("H1", "H2"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior(
            "urn:holon:H1",
            binding("urn:holon:H2", "hasProjection", "urn:graph:K"),
            graph_iri="urn:graph:D",
        )
        ds.add_projection("urn:holon:H1", "<urn:s> <urn:p> <urn:o> .", graph_iri="urn:graph:K")
        ds.backend.parse_into(
            "urn:graph:export", binding("urn:holon:unregistered", "hasProjection", "urn:graph:K")
        )

        ds.remove_holon("urn:holon:H1")

        assert not ds.backend.graph_exists("urn:graph:K")
        assert not statements_about(ds, "urn:graph:K", REGISTRY)

    def test_a_has_layer_binding_keeps_the_graph_when_another_is_deleted(self, ds):
        for name in ("H1", "H2"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_projection("urn:holon:H1", "<urn:s> <urn:p> <urn:o> .", graph_iri="urn:graph:K")
        ds.add_interior("urn:holon:H1", "<urn:s> <urn:p> <urn:o> .", graph_iri="urn:graph:D")
        ds.backend.parse_into("urn:graph:other", binding("urn:holon:H2", "hasLayer", "urn:graph:K"))

        ds.remove_holon("urn:holon:H1")

        assert not ds.backend.graph_exists("urn:graph:D")
        assert len(ds.backend.get_graph("urn:graph:K")) == 1

    @pytest.mark.parametrize("length", [1, 3, 8])
    def test_a_binding_chain_costs_one_sharing_query_per_graph_and_repetition(
        self, ds, monkeypatch, length
    ):
        ds.add_holon("urn:holon:H1", "H1")
        ds.add_holon("urn:holon:H2", "H2")
        graphs = [f"urn:graph:G{index}" for index in range(length)]
        ds.add_interior("urn:holon:H1", "<urn:s> <urn:p> <urn:o> .", graph_iri=graphs[0])
        for bound, binder in itertools.pairwise(graphs):
            ds.add_interior(
                "urn:holon:H1", binding("urn:holon:H2", "hasInterior", bound), graph_iri=binder
            )
        asked = []
        for method in ("ask", "query"):
            original = getattr(ds.backend, method)

            def record(sparql, _original=original, **bindings):
                asked.append(sparql)
                return _original(sparql, **bindings)

            monkeypatch.setattr(ds.backend, method, record)

        ds.remove_holon("urn:holon:H1")

        first_pass = [sparql for sparql in asked if sparql == Q.LAYER_GRAPH_REGISTERED_ELSEWHERE]
        repetitions = [sparql for sparql in asked if "FILTER(?g NOT IN (" in sparql]
        assert len(first_pass) == length
        assert len(repetitions) == length - 1
        assert not any(ds.backend.graph_exists(graph_iri) for graph_iri in graphs)

    def test_a_role_bound_only_in_a_deleted_layer_is_dropped(self, ds):
        for name in ("H1", "H2", "H3"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior("urn:holon:H1", "<urn:x> a <urn:T> .", graph_iri="urn:graph:K")
        ds.add_boundary("urn:holon:H2", "", graph_iri="urn:graph:K")
        ds.add_context(
            "urn:holon:H1",
            binding("urn:holon:H3", "hasInterior", "urn:graph:K"),
            graph_iri="urn:graph:D",
        )

        ds.remove_holon("urn:holon:H1")

        roles = {
            o for p, o in statements_about(ds, "urn:graph:K", REGISTRY) if p == f"{CGA}graphRole"
        }
        assert roles == {f"{CGA}BoundaryRole"}


def add_layer_graph_iri_with_a_query_string_fixture(ds, interior_iri):
    """``urn:h:A`` binds the interior ``interior_iri`` and a boundary ``urn:h:H2`` shares.

    A portal runs from ``urn:h:A`` to ``urn:h:H2``.
    """
    ds.add_holon("urn:h:A", "A")
    ds.add_holon("urn:h:H2", "H2")
    ds.add_interior("urn:h:A", "<urn:s> <urn:p> <urn:o> .", graph_iri=interior_iri)
    ds.add_boundary("urn:h:A", "<urn:s> <urn:p> <urn:o> .", graph_iri="urn:g:shared")
    ds.add_boundary("urn:h:H2", "", graph_iri="urn:g:shared")
    ds.add_portal(
        "urn:portal:A-H2", "urn:h:A", "urn:h:H2", "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
    )


QUERY_STRING_GRAPH_IRIS = [
    "http://example.org/data?graph=a",
    "http://example.org/data?holon=a",
    "http://example.org/data?registry=a",
]


class TestRemoveHolonWithAVariableNameInALayerGraphIri:
    """A layer graph IRI may contain a variable name of the sharing query.

    ``FusekiBackend`` substitutes a binding for each occurrence of its
    variable name in the query text, so both binding paths are checked.
    """

    @pytest.fixture(params=["init_bindings", "substitution"])
    def either_binding(self, request, ds, monkeypatch):
        if request.param == "substitution":
            for name in ("query", "ask", "construct"):
                original = getattr(ds.backend, name)

                def substituted(sparql, _original=original, **bindings):
                    return _original(substitute_bindings(sparql, bindings))

                monkeypatch.setattr(ds.backend, name, substituted)
        return ds

    @pytest.mark.parametrize("interior_iri", QUERY_STRING_GRAPH_IRIS)
    def test_the_holon_is_removed(self, either_binding, interior_iri):
        ds = either_binding
        add_layer_graph_iri_with_a_query_string_fixture(ds, interior_iri)

        assert ds.remove_holon("urn:h:A") is True

        assert ds.get_holon("urn:h:A") is None
        assert not ds.backend.graph_exists(interior_iri)
        assert ds.get_holon("urn:h:H2").boundary_graphs == ["urn:g:shared"]
        assert list(ds.find_portals_to("urn:h:H2")) == []


PROV = "http://www.w3.org/ns/prov#"


def substitute_bindings_as_fuseki_does(ds, monkeypatch):
    """Make ``ds.backend`` write each binding into the query text, as ``FusekiBackend`` does."""
    run = ds.backend._run
    monkeypatch.setattr(
        ds.backend,
        "_run",
        lambda sparql, bindings: run(substitute_bindings(sparql, bindings), {}),
    )


@pytest.fixture(params=["init_bindings", "substitution"])
def eager_ds(request, monkeypatch):
    """Return a dataset with eager metadata, binding as rdflib and as ``FusekiBackend`` do."""
    ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
    if request.param == "substitution":
        substitute_bindings_as_fuseki_does(ds, monkeypatch)
    return ds


def traverse_src_to_dst(ds):
    """Add a copy-everything portal from ``urn:holon:src`` to ``urn:holon:dst`` and traverse it."""
    ds.add_portal(
        "urn:portal:src-dst",
        "urn:holon:src",
        "urn:holon:dst",
        "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
    )
    ds.traverse("urn:holon:src", "urn:holon:dst", validate=False, agent_iri="urn:agent:a")


def add_traversal_from_src_to_dst_fixture(ds):
    """Record a traversal from ``urn:holon:src`` into ``urn:holon:dst``."""
    ds.add_holon("urn:holon:src", "src")
    ds.add_interior("urn:holon:src", "<urn:x> a <urn:T> .")
    ds.add_holon("urn:holon:dst", "dst")
    traverse_src_to_dst(ds)


def share_the_context_of_dst(ds):
    """Register ``urn:holon:dst/context`` as a context graph of ``urn:holon:peer`` too."""
    ds.add_holon("urn:holon:peer", "peer")
    ds.add_context("urn:holon:peer", "", graph_iri="urn:holon:dst/context")


SHARED_BOUNDARY = "urn:graph:shared-boundary"


def add_shared_boundary_fixture(ds):
    """Register one boundary graph on two holons, each with its own interior.

    The boundary declares ``cga:permitsType`` for ``urn:holon:v1`` and holds
    one shape that ``urn:holon:v2``'s interior violates.
    """
    shapes = f"""
        @prefix sh: <http://www.w3.org/ns/shacl#> .
        <urn:shapes:FlowShape> a sh:NodeShape ;
            sh:targetSubjectsOf <urn:flow> ;
            sh:property [ sh:path <urn:flow> ; sh:maxCount 1 ] .
        <urn:holon:v1> <{CGA}permitsType> <urn:Pump> .
    """
    for name, flows in (("v1", "10"), ("v2", "20, 30")):
        holon = ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior(holon, f"<urn:pump> <urn:flow> {flows} .")
        ds.add_boundary(holon, shapes, graph_iri=SHARED_BOUNDARY)


def add_boundary_with_only_provenance_about_v1_fixture(ds):
    """Register one boundary graph on two holons.

    The only triple whose subject is ``urn:holon:v1`` in the boundary is
    ``prov:wasAttributedTo``.
    """
    ds.add_holon("urn:holon:v1", "v1")
    ds.add_boundary(
        "urn:holon:v1",
        f"<urn:holon:v1> <{PROV}wasAttributedTo> <urn:agent:a> .",
        graph_iri=SHARED_BOUNDARY,
    )
    ds.add_holon("urn:holon:v2", "v2")
    ds.add_boundary("urn:holon:v2", "<urn:x> a <urn:T> .", graph_iri=SHARED_BOUNDARY)


class TestRemoveHolonProvenance:
    """A traversal activity lives in its target's context graph (#68).

    A context graph that another holon shares keeps the removed holon's
    PROV-O statements. Each test runs with rdflib ``initBindings`` and
    with the bindings substituted into the query text, as
    ``FusekiBackend`` binds them.
    """

    @pytest.fixture(params=["init_bindings", "substitution"])
    def ds(self, request, ds, monkeypatch):
        if request.param == "substitution":
            substitute_bindings_as_fuseki_does(ds, monkeypatch)
        return ds

    def _activity_graphs(self, ds):
        rows = ds.query("""
            SELECT ?g WHERE { GRAPH ?g {
                ?activity <http://www.w3.org/ns/prov#used> <urn:holon:src>
            } }
        """)
        return [str(r["g"]) for r in rows]

    def test_an_activity_in_the_removed_holons_context_is_deleted(self, ds):
        add_traversal_from_src_to_dst_fixture(ds)
        assert self._activity_graphs(ds) == ["urn:holon:dst/context"]
        ds.remove_holon("urn:holon:dst")
        assert self._activity_graphs(ds) == []

    def test_an_activity_in_another_holons_context_is_kept(self, ds):
        add_traversal_from_src_to_dst_fixture(ds)
        ds.remove_holon("urn:holon:src")
        assert self._activity_graphs(ds) == ["urn:holon:dst/context"]

    def test_a_shared_context_keeps_the_activity_and_the_holons_derivation(self, ds):
        add_traversal_from_src_to_dst_fixture(ds)
        share_the_context_of_dst(ds)
        assert {p for p, _ in statements_about(ds, "urn:holon:dst", "urn:holon:dst/context")} == {
            f"{PROV}wasDerivedFrom",
            f"{CGA}lastProjectionHash",
        }

        ds.remove_holon("urn:holon:dst")

        assert self._activity_graphs(ds) == ["urn:holon:dst/context"]
        assert ds.backend.ask("""
            ASK { GRAPH <urn:holon:dst/context> {
                ?activity <http://www.w3.org/ns/prov#generated> <urn:holon:dst>
            } }
        """)
        assert statements_about(ds, "urn:holon:dst", "urn:holon:dst/context") == {
            (f"{PROV}wasDerivedFrom", "urn:holon:src")
        }

    def test_a_shared_context_still_reports_the_traversal(self, ds):
        add_traversal_from_src_to_dst_fixture(ds)
        share_the_context_of_dst(ds)
        before = ds.collect_audit_trail().traversals
        assert [(str(t.source_iri), str(t.target_iri)) for t in before] == [
            ("urn:holon:src", "urn:holon:dst")
        ]

        ds.remove_holon("urn:holon:dst")

        assert ds.collect_audit_trail().traversals == before

    def test_a_holon_added_under_the_removed_iri_inherits_its_derivation(self, ds):
        add_traversal_from_src_to_dst_fixture(ds)
        share_the_context_of_dst(ds)
        ds.remove_holon("urn:holon:dst")

        ds.add_holon("urn:holon:dst", "dst again")

        assert ds.derivation_chain("urn:holon:dst") == ["urn:holon:src"]

    def test_the_first_traversal_into_a_holon_added_under_the_removed_iri_injects(self, ds):
        add_traversal_from_src_to_dst_fixture(ds)
        share_the_context_of_dst(ds)
        ds.remove_holon("urn:holon:dst")

        ds.add_holon("urn:holon:dst", "dst again")
        traverse_src_to_dst(ds)

        interiors = ds.get_holon("urn:holon:dst").interior_graphs
        assert ds.backend.ask(f"""
            ASK {{ GRAPH <{interiors[0]}> {{ <urn:x> a <urn:T> }} }}
        """)
        assert all("no-op" not in str(t.portal_label) for t in ds.collect_audit_trail().traversals)

    def test_a_kept_boundary_keeps_only_the_holons_provenance(self, ds):
        add_shared_boundary_fixture(ds)
        ds.backend.update(f"""
            INSERT DATA {{ GRAPH <{SHARED_BOUNDARY}> {{
                <urn:holon:v1> <{PROV}wasAttributedTo> <urn:agent:a> .
            }} }}
        """)

        ds.remove_holon("urn:holon:v1")

        assert statements_about(ds, "urn:holon:v1", SHARED_BOUNDARY) == {
            (f"{PROV}wasAttributedTo", "urn:agent:a")
        }

    def test_a_prov_entity_type_is_deleted_from_a_kept_boundary(self, ds):
        add_shared_boundary_fixture(ds)
        ds.backend.update(f"""
            INSERT DATA {{ GRAPH <{SHARED_BOUNDARY}> {{
                <urn:holon:v1> <{PROV}wasAttributedTo> <urn:agent:a> ;
                    a <{PROV}Entity> .
            }} }}
        """)

        ds.remove_holon("urn:holon:v1")

        assert statements_about(ds, "urn:holon:v1", SHARED_BOUNDARY) == {
            (f"{PROV}wasAttributedTo", "urn:agent:a")
        }

    def test_a_kept_graph_with_only_the_holons_provenance_is_not_refreshed(self, eager_ds):
        add_boundary_with_only_provenance_about_v1_fixture(eager_ds)
        before = eager_ds.get_graph_metadata(SHARED_BOUNDARY)

        eager_ds.remove_holon("urn:holon:v1")

        assert eager_ds.get_graph_metadata(SHARED_BOUNDARY) == before
        assert statements_about(eager_ds, "urn:holon:v1", SHARED_BOUNDARY) == {
            (f"{PROV}wasAttributedTo", "urn:agent:a")
        }


def registry_triples_about(ds, subject):
    """Return the registry's ``(predicate, object)`` pairs for ``subject``."""
    rows = ds.query(f"""
        SELECT ?p ?o WHERE {{ GRAPH <{ds.registry_iri}> {{ <{subject}> ?p ?o }} }}
    """)
    return {(str(r["p"]), str(r["o"])) for r in rows}


def binds(ds, holon_iri, graph_iri):
    """Return True when any graph states a triple from ``holon_iri`` to ``graph_iri``."""
    return ds.backend.ask(f"ASK {{ GRAPH ?g {{ <{holon_iri}> ?p <{graph_iri}> }} }}")


class TestRemoveLayer:
    """Unbinding one layer graph from a holon that stays (#74)."""

    def test_an_unshared_layer_is_deleted(self, ds):
        ds.add_holon("urn:holon:a", "A")
        kept = ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .")
        dropped = ds.add_interior(
            "urn:holon:a", "<urn:y> a <urn:T> .", graph_iri="urn:holon:a/interior/ontology"
        )

        assert ds.remove_layer("urn:holon:a", dropped) is True

        assert not ds.backend.graph_exists(dropped)
        assert not registry_triples_about(ds, dropped)
        assert ds.get_holon("urn:holon:a").interior_graphs == [kept]
        assert len(ds.backend.get_graph(kept)) == 1

    def test_a_shared_layer_is_kept_and_unbound(self, ds):
        add_shared_boundary_fixture(ds)
        before = len(ds.backend.get_graph(SHARED_BOUNDARY))
        assert not ds.validate_membrane("urn:holon:v2").conforms

        assert ds.remove_layer("urn:holon:v1", SHARED_BOUNDARY) is False

        assert not binds(ds, "urn:holon:v1", SHARED_BOUNDARY)
        assert binds(ds, "urn:holon:v2", SHARED_BOUNDARY)
        assert len(ds.backend.get_graph(SHARED_BOUNDARY)) == before - 1
        assert not ds.validate_membrane("urn:holon:v2").conforms
        assert ds.get_holon("urn:holon:v1").boundary_graphs == []
        assert ds.get_holon("urn:holon:v1").interior_graphs == ["urn:holon:v1/interior"]

    def test_the_holons_own_triples_leave_a_kept_graph(self, ds):
        add_shared_boundary_fixture(ds)
        ds.remove_layer("urn:holon:v1", SHARED_BOUNDARY)
        assert not ds.backend.ask(f"""
            ASK {{ GRAPH <{SHARED_BOUNDARY}> {{ <urn:holon:v1> ?p ?o }} }}
        """)
        assert ds.backend.ask(f"""
            ASK {{ GRAPH <{SHARED_BOUNDARY}> {{ <urn:shapes:FlowShape> ?p ?o }} }}
        """)

    def test_removing_the_last_binding_deletes_the_shared_graph(self, ds):
        add_shared_boundary_fixture(ds)
        ds.remove_layer("urn:holon:v1", SHARED_BOUNDARY)
        assert ds.remove_layer("urn:holon:v2", SHARED_BOUNDARY) is True
        assert not ds.backend.graph_exists(SHARED_BOUNDARY)
        assert not registry_triples_about(ds, SHARED_BOUNDARY)

    @pytest.mark.parametrize(
        "method", ["add_interior", "add_boundary", "add_projection", "add_context"]
    )
    def test_each_registration_method_is_undone(self, ds, method):
        ds.add_holon("urn:holon:a", "A")
        graph_iri = getattr(ds, method)(
            "urn:holon:a", "<urn:x> a <urn:T> .", graph_iri="urn:graph:g"
        )

        ds.remove_layer("urn:holon:a", graph_iri)

        assert not binds(ds, "urn:holon:a", graph_iri)
        assert not ds.backend.graph_exists(graph_iri)
        assert ("http://www.w3.org/2000/01/rdf-schema#label", "A") in registry_triples_about(
            ds, "urn:holon:a"
        )

    def test_a_has_layer_binding_is_removed(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.backend.parse_into("urn:graph:g", "<urn:x> a <urn:T> .", "turtle")
        ds.backend.update(f"""
            INSERT DATA {{ GRAPH <{ds.registry_iri}> {{
                <urn:holon:a> <{CGA}hasLayer> <urn:graph:g>
            }} }}
        """)

        assert ds.remove_layer("urn:holon:a", "urn:graph:g") is True

        assert not binds(ds, "urn:holon:a", "urn:graph:g")
        assert not ds.backend.graph_exists("urn:graph:g")

    def test_a_graph_bound_in_two_roles_loses_both_bindings(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .", graph_iri="urn:graph:g")
        ds.add_boundary("urn:holon:a", "", graph_iri="urn:graph:g")

        assert ds.remove_layer("urn:holon:a", "urn:graph:g") is True

        assert not binds(ds, "urn:holon:a", "urn:graph:g")
        assert not ds.backend.graph_exists("urn:graph:g")

    def _graph_roles(self, ds, graph_iri):
        return {
            o.removeprefix(CGA)
            for p, o in registry_triples_about(ds, graph_iri)
            if p == f"{CGA}graphRole"
        }

    def test_a_role_no_remaining_holon_binds_is_dropped(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .", graph_iri="urn:graph:x")
        ds.add_boundary("urn:holon:b", "", graph_iri="urn:graph:x")

        ds.remove_layer("urn:holon:a", "urn:graph:x")

        assert self._graph_roles(ds, "urn:graph:x") == {"BoundaryRole"}
        assert (
            "http://www.w3.org/1999/02/22-rdf-syntax-ns#type",
            f"{CGA}HolonicGraph",
        ) in registry_triples_about(ds, "urn:graph:x")

    def test_a_binding_from_an_unregistered_subject_does_not_keep_the_graph(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_boundary("urn:holon:a", "", graph_iri="urn:graph:x")
        ds.add_interior("urn:holon:b", f"<urn:holon:gone> <{CGA}hasBoundary> <urn:graph:x> .")

        assert ds.remove_layer("urn:holon:a", "urn:graph:x") is True

        assert not ds.backend.graph_exists("urn:graph:x")

    def test_a_graph_the_holon_does_not_bind_raises(self, ds):
        add_shared_boundary_fixture(ds)
        ds.add_holon("urn:holon:other", "Other")
        before = len(ds.backend.get_graph(SHARED_BOUNDARY))

        with pytest.raises(ValueError, match="does not bind"):
            ds.remove_layer("urn:holon:other", SHARED_BOUNDARY)
        with pytest.raises(ValueError, match="does not bind"):
            ds.remove_layer("urn:holon:unregistered", SHARED_BOUNDARY)

        assert len(ds.backend.get_graph(SHARED_BOUNDARY)) == before
        assert binds(ds, "urn:holon:v1", SHARED_BOUNDARY)

    def test_nothing_is_recorded_in_provenance(self, ds):
        add_shared_boundary_fixture(ds)
        graphs_before = set(ds.backend.list_named_graphs())

        ds.remove_layer("urn:holon:v1", SHARED_BOUNDARY)
        ds.remove_layer("urn:holon:v1", "urn:holon:v1/interior")

        assert set(ds.backend.list_named_graphs()) == graphs_before - {"urn:holon:v1/interior"}
        assert not ds.backend.ask("""
            PREFIX prov: <http://www.w3.org/ns/prov#>
            ASK { GRAPH ?g { ?activity a prov:Activity } }
        """)

    def test_eager_metadata_of_a_deleted_graph_is_removed(self):
        ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        ds.add_holon("urn:holon:a", "A")
        graph_iri = ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .")
        assert ds.get_graph_metadata(graph_iri).triple_count == 1

        ds.remove_layer("urn:holon:a", graph_iri)

        assert ds.get_graph_metadata(graph_iri) is None
        assert not ds.backend.ask(f"""
            ASK {{ GRAPH <{ds.registry_iri}> {{ ?record <{CGA}inGraph> <{graph_iri}> }} }}
        """)

    def test_eager_metadata_of_a_kept_graph_is_refreshed(self):
        ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        add_shared_boundary_fixture(ds)

        ds.remove_layer("urn:holon:v1", SHARED_BOUNDARY)

        actual = len(ds.backend.get_graph(SHARED_BOUNDARY))
        assert ds.get_graph_metadata(SHARED_BOUNDARY).triple_count == actual

    def _holons_with_a_portal(self, ds, graph_iri=None):
        for name in ("a", "b"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_boundary("urn:holon:a", "", graph_iri=graph_iri)
        ds.add_portal(
            "urn:portal:a-b",
            "urn:holon:a",
            "urn:holon:b",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
            graph_iri=graph_iri,
        )

    def test_a_portal_declared_in_a_deleted_graph_is_removed(self, ds):
        self._holons_with_a_portal(ds)

        ds.remove_layer("urn:holon:a", "urn:holon:a/boundary")

        assert ds.find_portals_from("urn:holon:a") == []
        assert ds.find_path("urn:holon:a", "urn:holon:b") is None
        assert not ds.backend.ask("ASK { GRAPH ?g { <urn:portal:a-b> ?p ?o } }")

    def test_a_portal_template_declared_in_a_deleted_graph_is_removed(self, ds):
        ds.add_holon("urn:holon:a", "a")
        ds.add_boundary("urn:holon:a", "")
        ds.add_portal_template(
            "urn:template:a",
            "urn:holon:a",
            "urn:holon:a",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )

        ds.remove_layer("urn:holon:a", "urn:holon:a/boundary")

        assert ds.find_portal_templates() == []
        assert not ds.backend.ask("ASK { GRAPH ?g { <urn:template:a> ?p ?o } }")

    def test_a_portal_declared_in_a_kept_graph_is_kept(self, ds):
        self._holons_with_a_portal(ds, graph_iri=SHARED_BOUNDARY)
        ds.add_boundary("urn:holon:b", "", graph_iri=SHARED_BOUNDARY)

        ds.remove_layer("urn:holon:a", SHARED_BOUNDARY)

        assert [p.iri for p in ds.find_portals_from("urn:holon:a")] == ["urn:portal:a-b"]
        assert ds.backend.ask(f"ASK {{ GRAPH <{SHARED_BOUNDARY}> {{ <urn:portal:a-b> ?p ?o }} }}")

    def test_the_registry_mirror_of_a_portal_declared_only_in_a_deleted_graph_is_removed(self, ds):
        self._holons_with_a_portal(ds)
        assert ds.backend.ask(f"ASK {{ GRAPH <{REGISTRY}> {{ <urn:portal:a-b> ?p ?o }} }}")

        ds.remove_layer("urn:holon:a", "urn:holon:a/boundary")

        assert not ds.backend.ask(f"ASK {{ GRAPH <{REGISTRY}> {{ <urn:portal:a-b> ?p ?o }} }}")
        assert ds.find_portals_from("urn:holon:a") == []

    def test_a_portal_also_declared_in_a_kept_graph_is_kept(self, ds):
        self._holons_with_a_portal(ds)
        ds.add_boundary("urn:holon:a", "", graph_iri="urn:graph:a-extra")
        ds.add_portal(
            "urn:portal:a-b",
            "urn:holon:a",
            "urn:holon:b",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
            graph_iri="urn:graph:a-extra",
        )

        ds.remove_layer("urn:holon:a", "urn:graph:a-extra")

        assert [p.iri for p in ds.find_portals_from("urn:holon:a")] == ["urn:portal:a-b"]
        assert ds.backend.ask("ASK { GRAPH <urn:holon:a/boundary> { <urn:portal:a-b> ?p ?o } }")
        assert ds.backend.ask(f"ASK {{ GRAPH <{REGISTRY}> {{ <urn:portal:a-b> ?p ?o }} }}")

    def test_a_portal_template_also_declared_in_a_kept_graph_is_kept(self, ds):
        ds.add_holon("urn:holon:a", "a")
        query = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
        for graph_iri in ("urn:holon:a/boundary", "urn:graph:a-extra"):
            ds.add_boundary("urn:holon:a", "", graph_iri=graph_iri)
        ds.add_portal_template(
            "urn:template:a", "urn:holon:a", "urn:holon:a", query, graph_iri="urn:holon:a/boundary"
        )
        ds.backend.update("""
            INSERT { GRAPH <urn:graph:a-extra> { <urn:template:a> ?p ?o } }
            WHERE { GRAPH <urn:holon:a/boundary> { <urn:template:a> ?p ?o } }
        """)

        ds.remove_layer("urn:holon:a", "urn:graph:a-extra")

        assert [t.iri for t in ds.find_portal_templates()] == ["urn:template:a"]
        assert ds.backend.ask("ASK { GRAPH <urn:holon:a/boundary> { <urn:template:a> ?p ?o } }")

    def test_a_copied_declaration_in_a_deleted_graph_leaves_the_portals_it_copies(self, ds):
        add_portals_copied_by_a_traversal_fixture(ds)
        boundary_before = len(ds.backend.get_graph("urn:holon:c/boundary"))

        ds.remove_layer("urn:holon:b", "urn:holon:b/interior")

        assert [p.iri for p in ds.find_portals_from("urn:holon:a")] == ["urn:portal:a-to-b"]
        assert [p.iri for p in ds.find_portals_from("urn:holon:c")] == ["urn:portal:c-to-d"]
        assert len(ds.backend.get_graph("urn:holon:c/boundary")) == boundary_before

    def test_a_graph_holding_other_triples_about_a_removed_portal_keeps_them(self, ds):
        self._holons_with_a_portal(ds)
        ds.backend.parse_into("urn:graph:copy", "<urn:portal:a-b> <urn:p> <urn:o> .")

        ds.remove_layer("urn:holon:a", "urn:holon:a/boundary")

        assert len(ds.backend.get_graph("urn:graph:copy")) == 1
        assert not ds.backend.ask(f"ASK {{ GRAPH <{REGISTRY}> {{ <urn:portal:a-b> ?p ?o }} }}")

    def test_a_kept_graph_loses_the_holons_binding_to_another_layer_stated_there(self, ds):
        ds.add_holon("urn:holon:h", "H")
        ds.add_holon("urn:holon:h2", "H2")
        ds.backend.parse_into("urn:graph:g3", "<urn:x> a <urn:T> .", "turtle")
        ds.add_context(
            "urn:holon:h",
            f"<urn:holon:h> <{CGA}hasInterior> <urn:graph:g3> .",
            graph_iri="urn:graph:k",
        )
        ds.add_context("urn:holon:h2", "", graph_iri="urn:graph:k")
        assert ds.get_holon("urn:holon:h").interior_graphs == ["urn:graph:g3"]

        assert ds.remove_layer("urn:holon:h", "urn:graph:k") is False

        assert ds.get_holon("urn:holon:h").interior_graphs == []
        assert ds.backend.graph_exists("urn:graph:g3")


RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
GRAPH_OWN_PREDICATES = {
    f"{CGA}graphRole",
    f"{CGA}tripleCount",
    f"{CGA}lastModified",
    f"{CGA}refreshedAt",
}


def without_graph_typing_and_metadata(pairs):
    """Return ``pairs`` without the ``(predicate, object)`` pairs that describe a graph."""
    return {
        (p, o)
        for p, o in pairs
        if p not in GRAPH_OWN_PREDICATES and (p, o) != (RDF_TYPE, f"{CGA}HolonicGraph")
    }


REMOVE_C_WITH_LAYER_GRAPH = {
    "remove_layer": lambda ds, graph_iri: ds.remove_layer("urn:holon:c", graph_iri),
    "remove_holon": lambda ds, graph_iri: ds.remove_holon("urn:holon:c"),
}


class TestADeletedLayerGraphLosesOnlyItsOwnRegistryTriples:
    """Releasing a graph keeps what its IRI also names in the registry (holonic#128, item 4).

    A deleted layer graph loses its typing (``rdf:type`` ``cga:HolonicGraph``
    and its ``cga:graphRole`` values), its metadata, and
    its ``cga:ClassInstanceCount`` records. Every other registry triple whose
    subject is the graph's IRI stays: the IRI can also name a holon or a
    portal.
    """

    def test_an_interior_named_by_the_holons_iri_leaves_the_holon_registered(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_boundary("urn:holon:a", "")
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .", graph_iri="urn:holon:a")
        expected = without_graph_typing_and_metadata(registry_triples_about(ds, "urn:holon:a"))
        expected.discard((f"{CGA}hasInterior", "urn:holon:a"))

        assert ds.remove_layer("urn:holon:a", "urn:holon:a") is True

        assert not ds.backend.graph_exists("urn:holon:a")
        assert registry_triples_about(ds, "urn:holon:a") == expected
        holon = ds.get_holon("urn:holon:a")
        assert holon is not None
        assert (holon.label, holon.interior_graphs) == ("A", [])
        assert holon.boundary_graphs == ["urn:holon:a/boundary"]
        assert ds.remove_holon("urn:holon:a") is True
        assert not ds.backend.graph_exists("urn:holon:a/boundary")

    @pytest.mark.parametrize(
        "remove", REMOVE_C_WITH_LAYER_GRAPH.values(), ids=REMOVE_C_WITH_LAYER_GRAPH
    )
    def test_a_context_named_by_another_holons_iri_leaves_that_holon_registered(self, ds, remove):
        ds.add_holon("urn:holon:b", "B")
        ds.add_holon("urn:holon:c", "C")
        ds.add_interior("urn:holon:b", "<urn:x> a <urn:T> .")
        ds.register_layer("urn:holon:c", "urn:holon:b", "context")
        expected = without_graph_typing_and_metadata(registry_triples_about(ds, "urn:holon:b"))

        remove(ds, "urn:holon:b")

        assert registry_triples_about(ds, "urn:holon:b") == expected
        holon = ds.get_holon("urn:holon:b")
        assert holon is not None
        assert holon.interior_graphs == ["urn:holon:b/interior"]
        assert ds.remove_holon("urn:holon:b") is True

    @pytest.mark.parametrize(
        "remove", REMOVE_C_WITH_LAYER_GRAPH.values(), ids=REMOVE_C_WITH_LAYER_GRAPH
    )
    def test_a_graph_named_by_a_portals_iri_leaves_the_portals_registry_mirror(self, ds, remove):
        for name in "abc":
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_boundary("urn:holon:a", "")
        ds.add_portal(
            "urn:portal:a-b",
            "urn:holon:a",
            "urn:holon:b",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )
        mirror = registry_triples_about(ds, "urn:portal:a-b")
        assert (f"{CGA}sourceHolon", "urn:holon:a") in mirror
        ds.add_context("urn:holon:c", "<urn:x> a <urn:T> .", graph_iri="urn:portal:a-b")

        remove(ds, "urn:portal:a-b")

        assert not ds.backend.graph_exists("urn:portal:a-b")
        assert registry_triples_about(ds, "urn:portal:a-b") == mirror
        assert [p.iri for p in ds.find_portals_from("urn:holon:a")] == ["urn:portal:a-b"]

    def test_the_graphs_typing_metadata_and_inventory_are_deleted(self):
        ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        ds.add_holon("urn:holon:a", "A")
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .", graph_iri="urn:holon:a")
        assert ds.get_graph_metadata("urn:holon:a").triple_count == 1

        ds.remove_layer("urn:holon:a", "urn:holon:a")

        assert ds.get_graph_metadata("urn:holon:a") is None
        remaining = registry_triples_about(ds, "urn:holon:a")
        assert remaining == without_graph_typing_and_metadata(remaining)
        assert (RDF_TYPE, f"{CGA}Holon") in remaining
        assert not ds.backend.ask(f"""
            ASK {{ GRAPH <{REGISTRY}> {{ ?record <{CGA}inGraph> <urn:holon:a> }} }}
        """)

    def test_a_kept_graph_named_by_the_removed_holons_iri_keeps_its_typing_and_metadata(self):
        ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .", graph_iri="urn:holon:a")
        ds.register_layer("urn:holon:b", "urn:holon:a", "interior")

        assert ds.remove_holon("urn:holon:a") is True

        remaining = registry_triples_about(ds, "urn:holon:a")
        assert (RDF_TYPE, f"{CGA}HolonicGraph") in remaining
        assert (f"{CGA}graphRole", f"{CGA}InteriorRole") in remaining
        assert without_graph_typing_and_metadata(remaining) == set()
        assert ds.get_holon("urn:holon:a") is None
        assert ds.get_graph_metadata("urn:holon:a").triple_count == 1
        assert ds.get_holon("urn:holon:b").interior_graphs == ["urn:holon:a"]

    def test_a_binding_stated_in_another_interior_keeps_the_graphs_typing_and_metadata(self):
        ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        for name in ("a", "b", "c"):
            ds.add_holon(f"urn:holon:{name}", name.upper())
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .", graph_iri="urn:holon:a")
        ds.add_interior("urn:holon:c", binding("urn:holon:b", "hasContext", "urn:holon:a"))

        assert ds.remove_holon("urn:holon:a") is True

        remaining = registry_triples_about(ds, "urn:holon:a")
        assert (RDF_TYPE, f"{CGA}HolonicGraph") in remaining
        assert without_graph_typing_and_metadata(remaining) == set()
        assert ds.backend.graph_exists("urn:holon:a")
        assert ds.get_holon("urn:holon:a") is None
        assert ds.get_graph_metadata("urn:holon:a").triple_count == 1

    def test_a_graph_named_by_an_inventory_record_leaves_the_records_refresh_time(self):
        ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .", graph_iri="urn:graph:one")
        record = _inventory_iri("urn:graph:one", "urn:T")
        ds.add_interior("urn:holon:b", "<urn:y> <urn:p> 1 .", graph_iri=record)
        before = registry_triples_about(ds, record)
        assert (RDF_TYPE, f"{CGA}ClassInstanceCount") in before

        ds.remove_layer("urn:holon:b", record)

        kept_predicates = GRAPH_OWN_PREDICATES - {f"{CGA}refreshedAt"}
        assert registry_triples_about(ds, record) == {
            (p, o)
            for p, o in before
            if p not in kept_predicates and (p, o) != (RDF_TYPE, f"{CGA}HolonicGraph")
        }

    def test_another_registry_statement_about_the_graph_stays(self, ds):
        ds.add_holon("urn:holon:a", "A")
        graph_iri = ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .")
        ds.backend.update(f"""
            INSERT DATA {{ GRAPH <{REGISTRY}> {{ <{graph_iri}> <urn:ex:note> "kept" }} }}
        """)

        ds.remove_layer("urn:holon:a", graph_iri)

        assert registry_triples_about(ds, graph_iri) == {("urn:ex:note", "kept")}


class TestRemoveLayerProvenance:
    """A kept graph keeps the unbinding holon's PROV-O statements, as on ``remove_holon``.

    Each test runs with rdflib ``initBindings`` and with the bindings
    substituted into the query text, as ``FusekiBackend`` binds them.
    """

    @pytest.fixture(params=["init_bindings", "substitution"])
    def ds(self, request, ds, monkeypatch):
        if request.param == "substitution":
            substitute_bindings_as_fuseki_does(ds, monkeypatch)
        return ds

    def test_a_shared_context_still_reports_the_traversal(self, ds):
        add_traversal_from_src_to_dst_fixture(ds)
        share_the_context_of_dst(ds)
        before = ds.collect_audit_trail().traversals
        assert [(str(t.source_iri), str(t.target_iri)) for t in before] == [
            ("urn:holon:src", "urn:holon:dst")
        ]

        assert ds.remove_layer("urn:holon:dst", "urn:holon:dst/context") is False

        assert ds.get_holon("urn:holon:dst").context_graphs == []
        assert ds.collect_audit_trail().traversals == before
        assert ds.derivation_chain("urn:holon:dst") == ["urn:holon:src"]

    def test_a_kept_graph_loses_every_other_statement_about_the_holon(self, ds):
        add_shared_boundary_fixture(ds)
        ds.backend.update(f"""
            INSERT DATA {{ GRAPH <{SHARED_BOUNDARY}> {{
                <urn:holon:v1> <{PROV}wasAttributedTo> <urn:agent:a> ;
                    a <{PROV}Entity> .
            }} }}
        """)

        assert ds.remove_layer("urn:holon:v1", SHARED_BOUNDARY) is False

        assert statements_about(ds, "urn:holon:v1", SHARED_BOUNDARY) == {
            (f"{PROV}wasAttributedTo", "urn:agent:a")
        }

    def test_the_next_traversal_injects_and_binds_the_context_again(self, ds):
        add_traversal_from_src_to_dst_fixture(ds)
        share_the_context_of_dst(ds)
        ds.remove_layer("urn:holon:dst", "urn:holon:dst/context")
        assert statements_about(ds, "urn:holon:dst", "urn:holon:dst/context") == {
            (f"{PROV}wasDerivedFrom", "urn:holon:src")
        }

        ds.traverse("urn:holon:src", "urn:holon:dst", validate=False, agent_iri="urn:agent:a")

        traversals = ds.collect_audit_trail().traversals
        assert len(traversals) == 2
        assert all("no-op" not in str(t.portal_label) for t in traversals)
        assert ds.get_holon("urn:holon:dst").context_graphs == ["urn:holon:dst/context"]
        assert {p for p, _ in statements_about(ds, "urn:holon:dst", "urn:holon:dst/context")} == {
            f"{PROV}wasDerivedFrom",
            f"{CGA}lastProjectionHash",
        }

    def test_a_kept_graph_with_only_the_holons_provenance_is_not_refreshed(self, eager_ds):
        add_boundary_with_only_provenance_about_v1_fixture(eager_ds)
        before = eager_ds.get_graph_metadata(SHARED_BOUNDARY)

        assert eager_ds.remove_layer("urn:holon:v1", SHARED_BOUNDARY) is False

        assert eager_ds.get_graph_metadata(SHARED_BOUNDARY) == before
        assert statements_about(eager_ds, "urn:holon:v1", SHARED_BOUNDARY) == {
            (f"{PROV}wasAttributedTo", "urn:agent:a")
        }


LONE_SOURCE_QUERY = "CONSTRUCT { ?r a <urn:Rec> } WHERE { ?r a <urn:Rec> }"


def add_lone_source_statements_fixture(ds, other_graph_ttl=None, notes_layer="boundary"):
    """Declare ``urn:portal:P`` (S to run) and ``urn:tmpl:T2`` (from S) in H1's ``urn:graph:D``.

    T's ``urn:graph:notes``, its boundary unless ``notes_layer`` is
    ``"interior"``, holds ``other_graph_ttl``, by default only the
    ``cga:sourceHolon`` of each.
    """
    for name in ("H1", "S", "O", "T", "run"):
        ds.add_holon(f"urn:holon:{name}", name)
    ds.add_interior("urn:holon:S", "<urn:r> a <urn:Rec> .")
    ds.add_interior("urn:holon:H1", "<urn:z> a <urn:Z> .", graph_iri="urn:graph:D")
    ds.add_portal(
        "urn:portal:P", "urn:holon:S", "urn:holon:run", LONE_SOURCE_QUERY, graph_iri="urn:graph:D"
    )
    ds.add_portal_template(
        "urn:tmpl:T2",
        "urn:holon:O",
        "urn:holon:S",
        LONE_SOURCE_QUERY,
        source_layer="cga:InteriorRole",
        graph_iri="urn:graph:D",
    )
    if other_graph_ttl is None:
        other_graph_ttl = (
            f"<urn:portal:P> <{CGA}sourceHolon> <urn:holon:S> .\n"
            f"<urn:tmpl:T2> <{CGA}sourceHolon> <urn:holon:S> ."
        )
    add_layer = ds.add_interior if notes_layer == "interior" else ds.add_boundary
    add_layer("urn:holon:T", other_graph_ttl, graph_iri="urn:graph:notes")


DELETED_GRAPHS = ["urn:graph:D1", "urn:graph:D2"]
THREE_DELETED_GRAPHS = [*DELETED_GRAPHS, "urn:graph:D3"]
SOURCE_AND_TARGET = (
    f"<urn:portal:P> <{CGA}sourceHolon> <urn:holon:S> ; <{CGA}targetHolon> <urn:holon:run> ."
)
TEMPLATE_TYPE_AND_SOURCE = (
    f"<urn:tmpl:T2> a <{CGA}PortalTemplate> ; <{CGA}sourceHolon> <urn:holon:S> ."
)


def add_two_deleted_graphs_fixture(ds, first, second_graph_ttl, other_graph_ttl=None):
    """Declare ``urn:portal:P`` (S to run) and ``urn:tmpl:T2`` (from S) in H1's ``urn:graph:D1``.

    H1 binds ``first`` of ``urn:graph:D1`` and ``urn:graph:D2`` before
    the other. ``urn:graph:D2`` holds ``second_graph_ttl``, and T's
    boundary ``urn:graph:notes`` holds ``other_graph_ttl`` when given.
    """
    for name in ("H1", "S", "O", "T", "run"):
        ds.add_holon(f"urn:holon:{name}", name)
    ds.add_interior("urn:holon:S", "<urn:r> a <urn:Rec> .")
    for graph_iri in sorted(DELETED_GRAPHS, key=lambda g: g != first):
        ds.add_interior("urn:holon:H1", "<urn:z> a <urn:Z> .", graph_iri=graph_iri)
    ds.add_portal(
        "urn:portal:P", "urn:holon:S", "urn:holon:run", LONE_SOURCE_QUERY, graph_iri="urn:graph:D1"
    )
    ds.add_portal_template(
        "urn:tmpl:T2",
        "urn:holon:O",
        "urn:holon:S",
        LONE_SOURCE_QUERY,
        source_layer="cga:InteriorRole",
        graph_iri="urn:graph:D1",
    )
    ds.backend.parse_into("urn:graph:D2", second_graph_ttl, "turtle")
    if other_graph_ttl is not None:
        ds.add_boundary("urn:holon:T", other_graph_ttl, graph_iri="urn:graph:notes")


class TestRegistryMirrorRule:
    """A registry mirror outlives its deleted graph only for a discoverable declaration (#74)."""

    REMOVALS = {
        "remove_holon": lambda ds: ds.remove_holon("urn:holon:H1"),
        "remove_layer": lambda ds: ds.remove_layer("urn:holon:H1", "urn:graph:D"),
    }

    @pytest.mark.parametrize("removal", sorted(REMOVALS))
    def test_a_lone_source_statement_does_not_keep_a_portal(self, ds, removal):
        add_lone_source_statements_fixture(ds)

        self.REMOVALS[removal](ds)

        assert ds.find_portals_from("urn:holon:S") == []
        assert ds.find_path("urn:holon:S", "urn:holon:run") is None
        assert not registry_triples_about(ds, "urn:portal:P")
        assert len(ds.backend.get_graph("urn:graph:notes")) == 2

    @pytest.mark.parametrize("removal", sorted(REMOVALS))
    def test_a_lone_source_statement_does_not_keep_a_template(self, ds, removal):
        add_lone_source_statements_fixture(ds)

        self.REMOVALS[removal](ds)

        assert ds.find_portal_templates() == []
        assert not registry_triples_about(ds, "urn:tmpl:T2")
        assert not ds.backend.ask(f"""
            ASK {{ GRAPH <{REGISTRY}> {{ ?holon <{CGA}offersTemplate> <urn:tmpl:T2> }} }}
        """)
        with pytest.raises(ValueError, match="not found"):
            ds.traverse_template("urn:tmpl:T2", "urn:holon:run", validate=False)
        assert not ds.backend.graph_exists("urn:holon:run/interior")

    def test_a_source_and_target_statement_keeps_a_portal(self, ds):
        add_lone_source_statements_fixture(
            ds,
            f"<urn:portal:P> <{CGA}sourceHolon> <urn:holon:S> ; "
            f"<{CGA}targetHolon> <urn:holon:run> .",
        )

        ds.remove_layer("urn:holon:H1", "urn:graph:D")

        assert {p.iri for p in ds.find_portals_from("urn:holon:S")} == {"urn:portal:P"}
        assert registry_triples_about(ds, "urn:portal:P")

    @pytest.mark.parametrize("removal", sorted(REMOVALS))
    def test_statements_in_an_interior_keep_no_mirror(self, ds, removal):
        """An interior declares no portal or template (holonic#108)."""
        add_lone_source_statements_fixture(
            ds,
            f"<urn:portal:P> <{CGA}sourceHolon> <urn:holon:S> ; "
            f"<{CGA}targetHolon> <urn:holon:run> .\n"
            f"<urn:tmpl:T2> a <{CGA}PortalTemplate> ; <{CGA}sourceHolon> <urn:holon:S> .",
            notes_layer="interior",
        )

        self.REMOVALS[removal](ds)

        assert ds.find_portals_from("urn:holon:S") == []
        assert ds.find_portal_templates() == []
        assert not registry_triples_about(ds, "urn:portal:P")
        assert not registry_triples_about(ds, "urn:tmpl:T2")
        assert len(ds.backend.get_graph("urn:graph:notes")) == 4

    @pytest.mark.parametrize("removal", sorted(REMOVALS))
    def test_a_typed_source_statement_keeps_a_template(self, ds, removal):
        add_lone_source_statements_fixture(
            ds,
            f"<urn:tmpl:T2> a <{CGA}PortalTemplate> ; <{CGA}sourceHolon> <urn:holon:S> ;\n"
            f'    <{CGA}constructQuery> "{LONE_SOURCE_QUERY}" .',
        )

        self.REMOVALS[removal](ds)

        assert [t.iri for t in ds.find_portal_templates()] == ["urn:tmpl:T2"]
        assert (f"{CGA}offersTemplate", "urn:tmpl:T2") in registry_triples_about(ds, "urn:holon:O")
        ds.traverse_template("urn:tmpl:T2", "urn:holon:run", validate=False)
        assert len(ds.backend.get_graph("urn:holon:run/interior")) == 1

    @pytest.mark.parametrize("removal", sorted(REMOVALS))
    def test_an_untyped_source_and_target_statement_does_not_keep_a_template(self, ds, removal):
        add_lone_source_statements_fixture(
            ds,
            f"<urn:tmpl:T2> <{CGA}sourceHolon> <urn:holon:S> ; "
            f"<{CGA}targetHolon> <urn:holon:run> .",
        )

        self.REMOVALS[removal](ds)

        assert ds.find_portal_templates() == []
        assert not registry_triples_about(ds, "urn:tmpl:T2")
        assert (f"{CGA}offersTemplate", "urn:tmpl:T2") not in registry_triples_about(
            ds, "urn:holon:O"
        )
        with pytest.raises(ValueError, match="not found"):
            ds.traverse_template("urn:tmpl:T2", "urn:holon:run", validate=False)
        assert ds.find_portals_from("urn:holon:S") == []

    @pytest.mark.parametrize("removal", sorted(REMOVALS))
    @pytest.mark.parametrize(
        "target", ["", f" ; <{CGA}targetHolon> <urn:holon:run>"], ids=["source", "with-target"]
    )
    def test_a_template_typed_statement_does_not_keep_a_portal(self, ds, removal, target):
        add_lone_source_statements_fixture(
            ds,
            f"<urn:portal:P> a <{CGA}PortalTemplate> ; <{CGA}sourceHolon> <urn:holon:S>{target} .",
        )

        self.REMOVALS[removal](ds)

        assert not registry_triples_about(ds, "urn:portal:P")
        assert ds.find_portals_from("urn:holon:S") == []

    def test_a_template_type_stated_in_the_deleted_graph_does_not_remove_a_portal(self, ds):
        add_lone_source_statements_fixture(
            ds,
            f"<urn:portal:P> <{CGA}sourceHolon> <urn:holon:S> ; "
            f"<{CGA}targetHolon> <urn:holon:run> .",
        )
        ds.backend.parse_into("urn:graph:D", f"<urn:portal:P> a <{CGA}PortalTemplate> .", "turtle")

        ds.remove_layer("urn:holon:H1", "urn:graph:D")

        assert (f"{CGA}targetHolon", "urn:holon:run") in registry_triples_about(ds, "urn:portal:P")
        assert {p.iri for p in ds.find_portals_from("urn:holon:S")} == {"urn:portal:P"}

    @pytest.mark.parametrize("first", DELETED_GRAPHS)
    @pytest.mark.parametrize(
        "source", [f" ; <{CGA}sourceHolon> <urn:holon:S>", ""], ids=["typed-source", "type"]
    )
    def test_a_template_type_in_another_deleted_graph_does_not_remove_a_portal(
        self, ds, first, source
    ):
        add_two_deleted_graphs_fixture(
            ds,
            first,
            f"<urn:portal:P> a <{CGA}PortalTemplate>{source} .",
            SOURCE_AND_TARGET,
        )

        ds.remove_holon("urn:holon:H1")

        assert (f"{CGA}targetHolon", "urn:holon:run") in registry_triples_about(ds, "urn:portal:P")
        assert {p.iri for p in ds.find_portals_from("urn:holon:S")} == {"urn:portal:P"}

    @pytest.mark.parametrize("first", DELETED_GRAPHS)
    def test_a_declaration_in_another_deleted_graph_does_not_keep_a_portal(self, ds, first):
        add_two_deleted_graphs_fixture(ds, first, SOURCE_AND_TARGET)

        ds.remove_holon("urn:holon:H1")

        assert not registry_triples_about(ds, "urn:portal:P")
        assert ds.find_portals_from("urn:holon:S") == []

    @pytest.mark.parametrize("first", DELETED_GRAPHS)
    def test_a_declaration_in_another_deleted_graph_does_not_keep_a_template(self, ds, first):
        add_two_deleted_graphs_fixture(ds, first, TEMPLATE_TYPE_AND_SOURCE)

        ds.remove_holon("urn:holon:H1")

        assert not registry_triples_about(ds, "urn:tmpl:T2")
        assert ds.find_portal_templates() == []
        assert (f"{CGA}offersTemplate", "urn:tmpl:T2") not in registry_triples_about(
            ds, "urn:holon:O"
        )

    @pytest.mark.parametrize("first", DELETED_GRAPHS)
    def test_a_typed_source_statement_in_a_remaining_graph_keeps_a_template(self, ds, first):
        add_two_deleted_graphs_fixture(
            ds, first, TEMPLATE_TYPE_AND_SOURCE, TEMPLATE_TYPE_AND_SOURCE
        )

        ds.remove_holon("urn:holon:H1")

        assert registry_triples_about(ds, "urn:tmpl:T2")
        assert [t.iri for t in ds.find_portal_templates()] == ["urn:tmpl:T2"]
        assert (f"{CGA}offersTemplate", "urn:tmpl:T2") in registry_triples_about(ds, "urn:holon:O")

    @pytest.mark.parametrize("removal", sorted(REMOVALS))
    def test_a_template_typed_in_a_remaining_graph_is_no_portal_without_its_mirror(
        self, ds, removal
    ):
        add_lone_source_statements_fixture(
            ds,
            f"<urn:tmpl:T2> <{CGA}sourceHolon> <urn:holon:S> ; "
            f"<{CGA}targetHolon> <urn:holon:run> .",
        )
        ds.add_context("urn:holon:T", f"<urn:tmpl:T2> a <{CGA}PortalTemplate> .")

        self.REMOVALS[removal](ds)

        assert not registry_triples_about(ds, "urn:tmpl:T2")
        assert (f"{CGA}offersTemplate", "urn:tmpl:T2") not in registry_triples_about(
            ds, "urn:holon:O"
        )
        assert ds.find_portal_templates() == []
        assert ds.find_portals_from("urn:holon:S") == []

    @pytest.mark.parametrize("removal", sorted(REMOVALS))
    @pytest.mark.parametrize(
        "character", [" ", "}", "|", "^"], ids=["space", "brace", "bar", "caret"]
    )
    def test_a_portal_iri_outside_sparql_iriref_is_removed_with_its_graph(
        self, ds, removal, character
    ):
        portal = URIRef(f"urn:portal:a{character}b")
        declaration = (
            f"<{portal}> <{CGA}sourceHolon> <urn:holon:S> ; <{CGA}targetHolon> <urn:holon:run> ."
        )
        for name in ("H1", "S", "run"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior("urn:holon:H1", declaration, graph_iri="urn:graph:D")
        ds.backend.parse_into(ds.registry_iri, declaration, "turtle")

        assert self.REMOVALS[removal](ds) is True

        assert not ds.backend.graph_exists("urn:graph:D")
        assert (portal, None, None) not in ds.backend.get_graph(ds.registry_iri)

    @pytest.mark.parametrize("removal", sorted(REMOVALS))
    def test_a_blank_node_keeps_its_registry_triples(self, ds, removal):
        for name in ("H1", "S", "run"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior("urn:holon:H1", "<urn:z> a <urn:Z> .", graph_iri="urn:graph:D")
        node = BNode()
        for graph_iri in ("urn:graph:D", ds.registry_iri):
            graph = ds.backend.dataset.graph(URIRef(graph_iri))
            graph.add((node, URIRef(f"{CGA}sourceHolon"), URIRef("urn:holon:S")))
            graph.add((node, URIRef(f"{CGA}targetHolon"), URIRef("urn:holon:run")))

        self.REMOVALS[removal](ds)

        assert (
            len(list(ds.backend.dataset.graph(URIRef(ds.registry_iri)).triples((node, None, None))))
            == 2
        )

    @pytest.mark.parametrize("removal", sorted(REMOVALS))
    @pytest.mark.parametrize(
        "declaration",
        [
            SOURCE_AND_TARGET,
            f"""<urn:portal:P> a <{CGA}Portal> ;
                <{CGA}sourceHolon> <urn:holon:S> ;
                <{CGA}targetHolon> <urn:holon:run> ;
                <http://www.w3.org/2000/01/rdf-schema#label> "P" ;
                <{CGA}constructQuery> "{LONE_SOURCE_QUERY}" .""",
        ],
        ids=["untyped", "typed"],
    )
    def test_a_portal_declared_only_in_the_registry_is_kept(self, ds, removal, declaration):
        for name in ("H1", "S", "run"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior("urn:holon:H1", "<urn:z> a <urn:Z> .", graph_iri="urn:graph:D")
        ds.backend.parse_into(ds.registry_iri, declaration, "turtle")

        self.REMOVALS[removal](ds)

        declared = Graph().parse(data=declaration, format="turtle")
        assert registry_triples_about(ds, "urn:portal:P") == {
            (str(p), str(o)) for _, p, o in declared
        }
        assert {p.iri for p in ds.find_portals_from("urn:holon:S")} == {"urn:portal:P"}

    @pytest.mark.parametrize(
        "removal",
        [
            lambda ds: ds.remove_holon("urn:holon:H1"),
            lambda ds: ds.remove_layer("urn:holon:H1", "urn:graph:K"),
        ],
        ids=["remove_holon", "remove_layer"],
    )
    def test_a_declaration_in_a_kept_graph_keeps_its_mirror(self, ds, removal):
        for name in ("H1", "H2", "S", "O", "run"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior("urn:holon:S", "<urn:r> a <urn:Rec> .")
        for holon in ("urn:holon:H1", "urn:holon:H2"):
            ds.add_boundary(holon, "<urn:z> a <urn:Z> .", graph_iri="urn:graph:K")
        ds.add_portal(
            "urn:portal:P",
            "urn:holon:S",
            "urn:holon:run",
            LONE_SOURCE_QUERY,
            graph_iri="urn:graph:K",
        )
        ds.add_portal_template(
            "urn:tmpl:T2",
            "urn:holon:O",
            "urn:holon:S",
            LONE_SOURCE_QUERY,
            source_layer="cga:InteriorRole",
            graph_iri="urn:graph:K",
        )

        removal(ds)

        assert ds.backend.graph_exists("urn:graph:K")
        assert (f"{CGA}targetHolon", "urn:holon:run") in registry_triples_about(ds, "urn:portal:P")
        assert (f"{CGA}sourceHolon", "urn:holon:S") in registry_triples_about(ds, "urn:tmpl:T2")
        assert [t.iri for t in ds.find_portal_templates()] == ["urn:tmpl:T2"]

    @pytest.mark.parametrize("order", list(itertools.permutations(THREE_DELETED_GRAPHS)))
    def test_the_rule_reads_three_deleted_graphs_as_absent(self, ds, order):
        for name in ("H1", "S", "O", "T", "run"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior("urn:holon:S", "<urn:r> a <urn:Rec> .")
        for graph_iri in order:
            ds.add_interior("urn:holon:H1", "<urn:z> a <urn:Z> .", graph_iri=graph_iri)
        ds.add_portal(
            "urn:portal:P",
            "urn:holon:S",
            "urn:holon:run",
            LONE_SOURCE_QUERY,
            graph_iri="urn:graph:D1",
        )
        ds.add_portal_template(
            "urn:tmpl:T2",
            "urn:holon:O",
            "urn:holon:S",
            LONE_SOURCE_QUERY,
            source_layer="cga:InteriorRole",
            graph_iri="urn:graph:D1",
        )
        ds.backend.parse_into(
            "urn:graph:D2", f"{SOURCE_AND_TARGET}\n{TEMPLATE_TYPE_AND_SOURCE}", "turtle"
        )
        ds.backend.parse_into("urn:graph:D3", f"<urn:portal:P> a <{CGA}PortalTemplate> .", "turtle")
        ds.add_boundary("urn:holon:T", SOURCE_AND_TARGET, graph_iri="urn:graph:notes")

        ds.remove_holon("urn:holon:H1")

        assert (f"{CGA}targetHolon", "urn:holon:run") in registry_triples_about(ds, "urn:portal:P")
        assert {p.iri for p in ds.find_portals_from("urn:holon:S")} == {"urn:portal:P"}
        assert not registry_triples_about(ds, "urn:tmpl:T2")
        assert ds.find_portal_templates() == []

    @pytest.mark.parametrize(
        "removal",
        [
            lambda ds: ds.remove_holon("urn:holon:H1"),
            lambda ds: ds.remove_layer("urn:holon:H1", "urn:graph:K"),
        ],
        ids=["remove_holon", "remove_layer"],
    )
    def test_a_template_in_a_kept_graph_goes_with_its_offering_holon(self, ds, removal):
        for name in ("H1", "H2", "O", "S"):
            ds.add_holon(f"urn:holon:{name}", name)
        for holon in ("urn:holon:H1", "urn:holon:H2"):
            ds.add_boundary(holon, "<urn:z> a <urn:Z> .", graph_iri="urn:graph:K")
        ds.add_portal_template(
            "urn:tmpl:T2", "urn:holon:O", "urn:holon:S", LONE_SOURCE_QUERY, graph_iri="urn:graph:K"
        )

        removal(ds)
        ds.remove_holon("urn:holon:O")

        assert ds.find_portal_templates() == []
        assert not ds.backend.ask("ASK { GRAPH ?g { <urn:tmpl:T2> ?p ?o } }")
