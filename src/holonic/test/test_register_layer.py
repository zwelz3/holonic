"""Tests for ``HolonicDataset.register_layer`` (zwelz3/weft#101)."""

import contextlib

import pytest
from rdflib import RDF, Graph, Literal, URIRef

from holonic import HolonicDataset, RdflibBackend
from holonic.model import SealedPortalError
from holonic.test.test_lifecycle import (
    CGA,
    PROV,
    add_traversal_from_src_to_dst_fixture,
    binds,
    registry_triples_about,
    statements_about,
)

ROLES = ("interior", "boundary", "projection", "context")
LAYER = "urn:graph:layer"
SHAPES = """
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    <urn:shapes:FlowShape> a sh:NodeShape ;
        sh:targetSubjectsOf <urn:flow> ;
        sh:property [ sh:path <urn:flow> ; sh:maxCount 1 ] .
"""


def graph_of(ttl):
    """Return an rdflib ``Graph`` parsed from ``ttl``."""
    return Graph().parse(data=ttl, format="turtle")


def all_quads(ds):
    """Return every quad in every named graph of ``ds``."""
    rows = ds.query("SELECT ?g ?s ?p ?o WHERE { GRAPH ?g { ?s ?p ?o } }")
    return {(str(r["g"]), str(r["s"]), str(r["p"]), str(r["o"])) for r in rows}


def layer_graphs(ds, holon_iri, role):
    """Return the graphs ``get_holon`` lists for ``holon_iri`` in ``role``."""
    return getattr(ds.get_holon(holon_iri), f"{role}_graphs")


def layer_binding_typing_and_content(ds):
    """Return ``urn:holon:h``'s bindings of ``LAYER``, its typing, and its triples."""
    bindings = {pair for pair in registry_triples_about(ds, "urn:holon:h") if pair[1] == LAYER}
    typing = {
        pair
        for pair in registry_triples_about(ds, LAYER)
        if pair[0] in (str(RDF.type), f"{CGA}graphRole")
    }
    return bindings, typing, set(ds.backend.get_graph(LAYER))


def add_shared_boundary_written_with_put_graph_fixture(ds):
    """Write one boundary graph with ``put_graph`` and register it on two holons.

    ``urn:holon:v2``'s interior violates the boundary's one shape.
    """
    ds.backend.put_graph(LAYER, graph_of(SHAPES))
    for name, flows in (("v1", "10"), ("v2", "20, 30")):
        holon = ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior(holon, f"<urn:pump> <urn:flow> {flows} .")
        ds.register_layer(holon, LAYER, "boundary")


@pytest.fixture
def quiet():
    """A dataset that writes no graph metadata, so the registry holds only what a call writes."""
    return HolonicDataset(RdflibBackend(), metadata_updates="off")


class TestRegisterLayer:
    """``register_layer`` binds a graph the store holds and writes nothing to it."""

    @pytest.mark.parametrize("role", ROLES)
    def test_writes_to_the_registry_what_the_add_method_writes(self, quiet, role):
        by_add = HolonicDataset(RdflibBackend(), metadata_updates="off")
        for ds in (quiet, by_add):
            ds.add_holon("urn:holon:h", "h")
        before = all_quads(quiet)

        assert quiet.register_layer("urn:holon:h", LAYER, role) == LAYER
        getattr(by_add, f"add_{role}")("urn:holon:h", "", graph_iri=LAYER)

        assert all_quads(quiet) == all_quads(by_add)
        assert all_quads(quiet) - before == {
            (quiet.registry_iri, "urn:holon:h", f"{CGA}{quiet._ROLE_PREDICATE_MAP[role]}", LAYER),
            (
                quiet.registry_iri,
                LAYER,
                "http://www.w3.org/1999/02/22-rdf-syntax-ns#type",
                f"{CGA}HolonicGraph",
            ),
            (quiet.registry_iri, LAYER, f"{CGA}graphRole", f"{CGA}{role.capitalize()}Role"),
        }
        assert layer_graphs(quiet, "urn:holon:h", role) == [LAYER]

    def test_the_graph_keeps_exactly_its_triples(self, quiet):
        quiet.add_holon("urn:holon:h", "h")
        quiet.backend.put_graph(LAYER, graph_of("<urn:a> <urn:p> 1 . <urn:b> <urn:p> 2 ."))
        before = set(quiet.backend.get_graph(LAYER))

        quiet.register_layer("urn:holon:h", LAYER, "interior")

        assert set(quiet.backend.get_graph(LAYER)) == before

    def test_an_absent_graph_is_registered_and_takes_later_content(self, ds):
        ds.add_holon("urn:holon:h", "h")

        ds.register_layer("urn:holon:h", LAYER, "interior")

        assert not ds.backend.graph_exists(LAYER)
        assert layer_graphs(ds, "urn:holon:h", "interior") == [LAYER]
        assert ds.get_graph_metadata(LAYER).triple_count == 0
        ds.backend.post_graph(LAYER, graph_of("<urn:a> <urn:p> 1 ."))
        assert set(ds.compose(["urn:holon:h"])) == {(URIRef("urn:a"), URIRef("urn:p"), Literal(1))}

    def test_eager_metadata_counts_the_registered_graph(self, ds):
        ds.add_holon("urn:holon:h", "h")
        ds.backend.put_graph(LAYER, graph_of("<urn:a> a <urn:T> . <urn:b> a <urn:T> ."))

        ds.register_layer("urn:holon:h", LAYER, "interior")

        assert ds.get_graph_metadata(LAYER).triple_count == 2

    def test_a_second_registration_changes_nothing(self, quiet):
        quiet.add_holon("urn:holon:h", "h")
        quiet.backend.put_graph(LAYER, graph_of("<urn:a> <urn:p> 1 ."))
        quiet.register_layer("urn:holon:h", LAYER, "interior")
        before = all_quads(quiet)

        assert quiet.register_layer("urn:holon:h", LAYER, "interior") == LAYER

        assert all_quads(quiet) == before

    def test_a_second_eager_registration_keeps_the_binding_typing_and_graph(self, ds):
        ds.add_holon("urn:holon:h", "h")
        ds.backend.put_graph(LAYER, graph_of("<urn:a> <urn:p> 1 ."))
        ds.register_layer("urn:holon:h", LAYER, "interior")
        before = layer_binding_typing_and_content(ds)

        assert ds.register_layer("urn:holon:h", LAYER, "interior") == LAYER

        assert layer_binding_typing_and_content(ds) == before

    def test_put_graph_then_register_replaces_the_layer_content(self, ds):
        ds.add_holon("urn:holon:h", "h")
        for value in (1, 2):
            ds.backend.put_graph(LAYER, graph_of(f"<urn:a> <urn:p> {value} ."))
            ds.register_layer("urn:holon:h", LAYER, "interior")

        assert set(ds.compose(["urn:holon:h"])) == {(URIRef("urn:a"), URIRef("urn:p"), Literal(2))}
        assert layer_graphs(ds, "urn:holon:h", "interior") == [LAYER]

    def test_one_graph_in_two_roles_is_released_from_both(self, ds):
        ds.add_holon("urn:holon:h", "h")
        ds.backend.put_graph(LAYER, graph_of("<urn:a> <urn:p> 1 ."))
        ds.register_layer("urn:holon:h", LAYER, "interior")
        ds.register_layer("urn:holon:h", LAYER, "boundary")
        assert layer_graphs(ds, "urn:holon:h", "interior") == [LAYER]
        assert layer_graphs(ds, "urn:holon:h", "boundary") == [LAYER]

        assert ds.remove_layer("urn:holon:h", LAYER) is True

        assert not ds.backend.graph_exists(LAYER)
        assert not registry_triples_about(ds, LAYER)

    @pytest.mark.parametrize(
        "role",
        [
            "layer",
            "Interior",
            "hasInterior",
            "cga:InteriorRole",
            f"{CGA}InteriorRole",
            "",
            None,
            1,
            ["interior"],
        ],
    )
    def test_an_unknown_role_is_refused_and_nothing_is_written(self, ds, role):
        ds.add_holon("urn:holon:h", "h")
        before = all_quads(ds)

        with pytest.raises(ValueError, match="role must be one of"):
            ds.register_layer("urn:holon:h", LAYER, role)

        assert all_quads(ds) == before

    @pytest.mark.parametrize(
        ("holon_iri", "graph_iri"),
        [("urn:holon:h", "urn:graph:a b"), ("urn:holon:h>", LAYER), ("", LAYER), ("urn:h", "")],
    )
    def test_an_unsafe_iri_is_refused_and_nothing_is_written(self, ds, holon_iri, graph_iri):
        before = all_quads(ds)

        with pytest.raises(ValueError):
            ds.register_layer(holon_iri, graph_iri, "interior")

        assert all_quads(ds) == before


class TestRegisterLayerRemoval:
    """A registered graph is released by the rules of holonic#59, #84, and #96."""

    def test_remove_holon_keeps_a_shared_graph_until_its_last_holon_goes(self, ds):
        add_shared_boundary_written_with_put_graph_fixture(ds)
        before = set(ds.backend.get_graph(LAYER))
        assert not ds.validate_membrane("urn:holon:v2").conforms

        assert ds.remove_holon("urn:holon:v1")

        assert set(ds.backend.get_graph(LAYER)) == before
        assert not binds(ds, "urn:holon:v1", LAYER)
        assert not ds.validate_membrane("urn:holon:v2").conforms

        assert ds.remove_holon("urn:holon:v2")

        assert not ds.backend.graph_exists(LAYER)
        assert not registry_triples_about(ds, LAYER)

    def test_remove_layer_keeps_a_shared_graph_and_deletes_an_unshared_one(self, ds):
        add_shared_boundary_written_with_put_graph_fixture(ds)

        assert ds.remove_layer("urn:holon:v1", LAYER) is False
        assert ds.backend.graph_exists(LAYER)
        assert not ds.validate_membrane("urn:holon:v2").conforms
        assert ds.remove_layer("urn:holon:v2", LAYER) is True
        assert not ds.backend.graph_exists(LAYER)

    def test_a_kept_graph_loses_statements_about_the_removed_holon(self, ds):
        add_shared_boundary_written_with_put_graph_fixture(ds)
        ds.backend.post_graph(
            LAYER,
            graph_of(f"<urn:holon:v1> <{CGA}permitsType> <urn:Pump> ."),
        )

        ds.remove_holon("urn:holon:v1")

        assert statements_about(ds, "urn:holon:v1", LAYER) == set()

    def test_a_shared_context_keeps_the_removed_holons_provenance(self, ds):
        add_traversal_from_src_to_dst_fixture(ds)
        ds.add_holon("urn:holon:peer", "peer")
        ds.register_layer("urn:holon:peer", "urn:holon:dst/context", "context")
        before = ds.collect_audit_trail().traversals
        assert len(before) == 1

        ds.remove_holon("urn:holon:dst")

        assert ds.collect_audit_trail().traversals == before
        assert statements_about(ds, "urn:holon:dst", "urn:holon:dst/context") == {
            (f"{PROV}wasDerivedFrom", "urn:holon:src")
        }


DATASET_GRAPHS = (
    "urn:holarchy:registry",
    "urn:holonic:ontology:cga",
    "urn:holonic:ontology:cga-shapes",
)


def holons(ds):
    """Return the IRIs the registry types ``cga:Holon``."""
    rows = ds.query(f"SELECT ?h WHERE {{ GRAPH <{ds.registry_iri}> {{ ?h a <{CGA}Holon> }} }}")
    return {str(row["h"]) for row in rows}


class TestDatasetGraphsAreNeverLayers:
    """``register_layer`` does not bind, and ``remove_layer`` does not release, a dataset graph.

    A dataset graph is the registry or an ontology graph (holonic#106). The
    layer writers still bind them (holonic#112).
    """

    @pytest.mark.parametrize("graph_iri", DATASET_GRAPHS)
    @pytest.mark.parametrize("role", ROLES)
    def test_register_layer_refuses_a_dataset_graph_and_writes_nothing(self, ds, graph_iri, role):
        ds.add_holon("urn:holon:h", "h")
        before = all_quads(ds)

        with pytest.raises(ValueError, match="register_layer does not bind"):
            ds.register_layer("urn:holon:h", graph_iri, role)

        assert all_quads(ds) == before

    @pytest.mark.parametrize("graph_iri", DATASET_GRAPHS[1:])
    def test_register_layer_refuses_an_ontology_graph_given_as_a_uriref(self, ds, graph_iri):
        ds.add_holon("urn:holon:h", "h")
        before = all_quads(ds)

        with pytest.raises(ValueError, match="an ontology graph"):
            ds.register_layer("urn:holon:h", URIRef(graph_iri), "boundary")

        assert all_quads(ds) == before

    def test_register_layer_refuses_a_configured_registry(self):
        ds = HolonicDataset(RdflibBackend(), registry_iri="urn:my:registry")
        ds.add_holon("urn:holon:h", "h")
        before = all_quads(ds)

        with pytest.raises(ValueError, match="registry graph"):
            ds.register_layer("urn:holon:h", URIRef("urn:my:registry"), "interior")

        assert all_quads(ds) == before

    def test_registering_and_removing_the_registry_keeps_every_holon(self, ds):
        ds.add_holon("urn:holon:h", "h")
        ds.add_holon("urn:holon:other", "other")

        with contextlib.suppress(ValueError):
            ds.register_layer("urn:holon:h", ds.registry_iri, "interior")
        with contextlib.suppress(ValueError):
            ds.remove_layer("urn:holon:h", ds.registry_iri)

        assert holons(ds) == {"urn:holon:h", "urn:holon:other"}

    @pytest.mark.parametrize("graph_iri", DATASET_GRAPHS)
    def test_remove_layer_refuses_a_dataset_graph_a_layer_writer_bound(self, ds, graph_iri):
        ds.add_holon("urn:holon:h", "h")
        ds.add_holon("urn:holon:other", "other")
        ds.add_boundary("urn:holon:h", "", graph_iri=graph_iri)
        before = all_quads(ds)

        with pytest.raises(ValueError, match="register_layer does not bind"):
            ds.remove_layer("urn:holon:h", graph_iri)

        assert all_quads(ds) == before
        assert holons(ds) == {"urn:holon:h", "urn:holon:other"}


class TestRegisterLayerTraversability:
    """A ``cga:isTraversable`` value in a registered graph that declares the
    portal blocks traversal (holonic#97, holonic#108).
    """

    @staticmethod
    def add_portal_and_layer(ds, layer_ttl):
        for name in ("src", "dst"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior("urn:holon:src", "<urn:x> a <urn:T> .")
        ds.add_portal(
            "urn:portal:p",
            "urn:holon:src",
            "urn:holon:dst",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )
        ds.backend.put_graph(LAYER, graph_of(layer_ttl))
        ds.register_layer("urn:holon:src", LAYER, "boundary")

    def test_a_false_value_in_a_registered_boundary_blocks_the_portal(self, ds):
        self.add_portal_and_layer(
            ds,
            f"<urn:portal:p> <{CGA}sourceHolon> <urn:holon:src> ;\n"
            f"    <{CGA}targetHolon> <urn:holon:dst> ;\n"
            f'    <{CGA}isTraversable> "false" .',
        )

        assert [p.is_traversable for p in ds.find_portals_from("urn:holon:src")] == [False]
        with pytest.raises(SealedPortalError) as raised:
            ds.traverse("urn:holon:src", "urn:holon:dst")
        assert raised.value.declared_not_traversable
        assert not ds.backend.graph_exists("urn:holon:dst/interior")

    def test_a_false_value_in_a_boundary_that_does_not_declare_the_portal_is_not_read(self, ds):
        self.add_portal_and_layer(ds, f'<urn:portal:p> <{CGA}isTraversable> "false" .')

        assert [p.is_traversable for p in ds.find_portals_from("urn:holon:src")] == [True]
        ds.traverse("urn:holon:src", "urn:holon:dst", validate=False)
        assert ds.backend.graph_exists("urn:holon:dst/interior")
