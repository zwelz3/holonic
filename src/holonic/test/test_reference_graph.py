"""Tests for a layer graph held by reference (``reference_graph``)."""

import pytest
from rdflib import Dataset, Graph, Literal, URIRef

from holonic import (
    AbstractHolonicStore,
    HolonicDataset,
    HolonicError,
    MembraneBreachError,
    RdflibBackend,
    ReadOnlyGraphError,
    UnsupportedOperationError,
)
from holonic.backends.fuseki_backend import FusekiBackend
from holonic.test.test_register_layer import all_quads, graph_of

HOLON, OTHER, TARGET = "urn:holon:h", "urn:holon:other", "urn:holon:target"
LAYER, PORTAL = "urn:graph:layer", "urn:portal:p"
INTERIOR = """
    @prefix ex: <urn:ex:> .
    ex:a a ex:Pump ; ex:flow 1 ; ex:feeds ex:b, [ a ex:Valve ; ex:flow 7 ] .
    ex:b a ex:Pump ; ex:flow 2, 3 ; ex:label "b"@en .
    ex:shared ex:flow 4 .
"""
OTHER_INTERIOR = "<urn:ex:shared> <urn:ex:flow> 4 . <urn:ex:c> a <urn:ex:Pump> ."
BOUNDARY = """
    @prefix sh: <http://www.w3.org/ns/shacl#> .
    <urn:shapes:Pump> a sh:NodeShape ; sh:targetClass <urn:ex:Pump> ;
        sh:property [ sh:path <urn:ex:flow> ; sh:minCount 1 ; sh:severity sh:Warning ] ,
                    [ sh:path <urn:ex:flow> ; sh:maxCount 1 ] .
"""
PORTAL_QUERY = "CONSTRUCT { ?s <urn:out:flow> ?o } WHERE { ?s <urn:ex:flow> ?o }"
QUERIES = {
    "one graph": f"SELECT ?s ?p ?o WHERE {{ GRAPH <{LAYER}> {{ ?s ?p ?o }} }}",
    "every graph": "SELECT ?g ?s ?o WHERE { GRAPH ?g { ?s <urn:ex:flow> ?o } }",
    "union": "SELECT ?s ?o WHERE { ?s <urn:ex:flow> ?o }",
    "union count": "SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }",
    "join of two graphs": f"""SELECT ?s ?g WHERE {{
        GRAPH <{LAYER}> {{ ?s <urn:ex:flow> ?o }} GRAPH ?g {{ ?s <urn:ex:flow> ?o }} }}""",
    "path": "SELECT ?s ?o WHERE { GRAPH ?g { ?s <urn:ex:feeds>/<urn:ex:flow> ?o } }",
    "graphs of a triple": "SELECT ?g WHERE { GRAPH ?g { <urn:ex:shared> <urn:ex:flow> 4 } }",
    "negation": "SELECT ?s WHERE { ?s a <urn:ex:Pump> FILTER NOT EXISTS { ?s <urn:ex:flow> 1 } }",
}


def holarchy_over(source, hold):
    """Return a holarchy whose first holon's interior is ``source``, held by ``hold``.

    ``hold`` is the name of the backend method that puts ``source`` in the store.
    """
    ds = HolonicDataset(RdflibBackend())
    for iri in (HOLON, OTHER, TARGET):
        ds.add_holon(iri, iri)
    getattr(ds.backend, hold)(LAYER, source)
    ds.register_layer(HOLON, LAYER, "interior")
    ds.add_interior(OTHER, OTHER_INTERIOR)
    ds.add_boundary(HOLON, BOUNDARY)
    ds.add_portal(PORTAL, HOLON, TARGET, PORTAL_QUERY)
    return ds


def rows(ds, query):
    """Return the rows of ``query`` as a sorted list, so that a repeated row is seen."""
    return sorted(sorted((k, str(v)) for k, v in row.items()) for row in ds.query(query))


@pytest.fixture
def source():
    return graph_of(INTERIOR)


@pytest.fixture
def copied(source):
    return holarchy_over(source, "put_graph")


@pytest.fixture
def referenced(source):
    return holarchy_over(source, "reference_graph")


class TestAReferencedGraphReadsAsACopy:
    """Reads, traversal, projection, and validation return what a copy returns."""

    @pytest.mark.parametrize("query", QUERIES.values(), ids=QUERIES)
    def test_a_query_returns_the_same_rows(self, copied, referenced, query):
        expected = rows(copied, query)

        assert expected
        assert rows(referenced, query) == expected

    def test_the_store_methods_agree(self, copied, referenced):
        for ds in (copied, referenced):
            assert ds.backend.graph_exists(LAYER)
        assert set(referenced.backend.get_graph(LAYER)) == set(copied.backend.get_graph(LAYER))
        assert sorted(referenced.backend.list_named_graphs()) == sorted(
            copied.backend.list_named_graphs()
        )

    def test_the_rdflib_dataset_agrees(self, copied, referenced):
        by_copy, by_reference = copied.backend.ds, referenced.backend.ds

        def interior_quads(dataset):
            interiors = (URIRef(LAYER), URIRef(f"{OTHER}/interior"))
            return sorted((q for q in dataset.quads() if q[3] in interiors), key=str)

        assert interior_quads(by_reference) == interior_quads(by_copy)
        assert len(by_reference.graph(URIRef(LAYER))) == len(by_copy.graph(URIRef(LAYER)))
        assert len(by_reference) == len(set(by_reference.triples((None, None, None))))

    def test_validation_returns_the_same_result(self, copied, referenced):
        by_copy = copied.validate_membrane(HOLON)
        by_reference = referenced.validate_membrane(HOLON)

        assert by_copy.violations
        assert by_reference.health == by_copy.health
        assert sorted(by_reference.violations) == sorted(by_copy.violations)
        assert sorted(by_reference.warnings) == sorted(by_copy.warnings)
        assert by_reference.focus_node_counts == by_copy.focus_node_counts

    def test_traversal_delivers_the_same_projection(self, copied, referenced):
        by_copy, _ = copied.traverse(HOLON, TARGET, validate=False)
        by_reference, _ = referenced.traverse(HOLON, TARGET, validate=False)

        assert len(by_copy)
        assert set(by_reference) == set(by_copy)
        assert set(referenced.compose([TARGET])) == set(copied.compose([TARGET]))

    def test_projection_returns_the_same_nodes(self, copied, referenced):
        by_copy, by_reference = copied.project_holon(HOLON), referenced.project_holon(HOLON)

        assert by_copy.nodes
        assert by_reference.to_dict() == by_copy.to_dict()

    def test_metadata_agrees(self, copied, referenced):
        by_copy = copied.get_graph_metadata(LAYER)
        by_reference = referenced.get_graph_metadata(LAYER)

        assert by_reference.triple_count == by_copy.triple_count == len(graph_of(INTERIOR))
        assert {(c.class_iri, c.count) for c in by_reference.class_inventory} == {
            (c.class_iri, c.count) for c in by_copy.class_inventory
        }


class TestReferencing:
    """``reference_graph`` holds the caller's graph itself."""

    def test_a_change_the_caller_makes_is_read(self, referenced, source):
        source.add((URIRef("urn:ex:new"), URIRef("urn:ex:flow"), Literal(9)))

        assert rows(referenced, "SELECT ?g WHERE { GRAPH ?g { <urn:ex:new> ?p ?o } }") == [
            [("g", LAYER)]
        ]

    def test_two_holons_reference_one_graph(self, source):
        ds = HolonicDataset(RdflibBackend())
        for name in ("v1", "v2"):
            holon = ds.add_holon(f"urn:holon:{name}", name)
            ds.backend.reference_graph(f"{holon}/interior", source)
            ds.register_layer(holon, f"{holon}/interior", "interior")

        assert ds.remove_holon("urn:holon:v1")

        assert set(ds.compose(["urn:holon:v2"])) == set(source)
        assert ds.backend.read_only_graphs() == {"urn:holon:v2/interior"}
        assert len(rows(ds, "SELECT ?s ?o WHERE { ?s <urn:ex:flow> ?o }")) == 5

    def test_two_references_to_one_graph_give_each_triple_once_in_the_union(self, source):
        backend = RdflibBackend()
        backend.reference_graph("urn:graph:one", source)
        backend.reference_graph("urn:graph:two", source)

        assert backend.query("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }") == [{"n": len(source)}]
        assert len(backend.ds) == len(source)

    def test_the_same_reference_twice_changes_nothing(self, referenced, source):
        before = all_quads(referenced)

        referenced.backend.reference_graph(LAYER, source)

        assert all_quads(referenced) == before

    def test_an_iri_that_holds_a_graph_is_refused(self, referenced, copied):
        for ds in (referenced, copied):
            before = all_quads(ds)
            with pytest.raises(ValueError, match="already held"):
                ds.backend.reference_graph(LAYER, Graph())
            assert all_quads(ds) == before

    def test_a_graph_of_the_same_dataset_is_refused(self, copied):
        with pytest.raises(ValueError, match="same dataset"):
            copied.backend.reference_graph("urn:graph:alias", copied.backend.ds.graph(LAYER))

    @pytest.mark.parametrize("term", [str, URIRef])
    def test_deleting_the_graph_frees_its_iri(self, referenced, source, term):
        content = set(source)

        referenced.backend.delete_graph(term(LAYER))

        assert not referenced.backend.graph_exists(LAYER)
        assert referenced.backend.read_only_graphs() == frozenset()
        referenced.backend.put_graph(LAYER, graph_of("<urn:x> <urn:y> <urn:z> ."))
        assert len(referenced.backend.get_graph(LAYER)) == 1
        assert set(source) == content


STATED = "<urn:ex:a> <urn:ex:flow> 1"
WRITES = {
    "put_graph": lambda ds: ds.backend.put_graph(LAYER, Graph()),
    "post_graph": lambda ds: ds.backend.post_graph(LAYER, Graph()),
    "parse_into": lambda ds: ds.backend.parse_into(LAYER, ""),
    "insert data": lambda ds: ds.update(
        f"INSERT DATA {{ GRAPH <{LAYER}> {{ <urn:x> a <urn:y> }} }}"
    ),
    "delete data": lambda ds: ds.update(f"DELETE DATA {{ GRAPH <{LAYER}> {{ {STATED} }} }}"),
    "delete where": lambda ds: ds.update(
        "DELETE { GRAPH ?g { <urn:ex:b> ?p ?o } } WHERE { GRAPH ?g { <urn:ex:b> ?p ?o } }"
    ),
    "delete from every graph": lambda ds: ds.update(f"DELETE DATA {{ {STATED} }}"),
    "clear": lambda ds: ds.update(f"CLEAR GRAPH <{LAYER}>"),
    "rdflib add": lambda ds: ds.backend.ds.graph(URIRef(LAYER)).add((URIRef("urn:x"),) * 3),
    "rdflib remove": lambda ds: ds.backend.ds.graph(URIRef(LAYER)).remove((None, None, None)),
    "add_interior": lambda ds: ds.add_interior(OTHER, "<urn:x> a <urn:y> .", graph_iri=LAYER),
    "add_portal": lambda ds: ds.add_portal(
        "urn:portal:new", HOLON, OTHER, PORTAL_QUERY, graph_iri=LAYER
    ),
    "project_holon": lambda ds: ds.project_holon(OTHER, store_as=LAYER),
    "traverse_portal": lambda ds: ds.traverse_portal(PORTAL, inject_into=LAYER),
}


class TestWritesAreRefused:
    """No write reaches a referenced graph, and a refused call changes nothing."""

    @pytest.mark.parametrize("write", WRITES.values(), ids=WRITES)
    def test_a_write_raises_and_changes_nothing(self, referenced, source, write):
        before, content = all_quads(referenced), set(source)

        with pytest.raises(ReadOnlyGraphError, match=LAYER):
            write(referenced)

        assert all_quads(referenced) == before
        assert set(source) == content

    @pytest.mark.parametrize("fail_on_breach", [False, True])
    def test_a_traversal_into_a_referenced_interior(self, source, fail_on_breach):
        ds = holarchy_over(source, "reference_graph")
        ds.add_portal("urn:portal:in", OTHER, HOLON, PORTAL_QUERY)
        ds.remove_layer(HOLON, f"{HOLON}/boundary")
        before = all_quads(ds)

        with pytest.raises(ReadOnlyGraphError):
            ds.traverse(OTHER, HOLON, fail_on_breach=fail_on_breach, agent_iri="urn:agent:a")

        assert all_quads(ds) == before

    def test_a_breach_is_still_reported_as_a_breach(self, referenced):
        referenced.add_portal(
            "urn:portal:in", OTHER, HOLON, "CONSTRUCT { ?s a <urn:ex:Pump> } WHERE { ?s ?p ?o }"
        )

        with pytest.raises(MembraneBreachError):
            referenced.traverse(OTHER, HOLON, fail_on_breach=True)

    def test_a_write_to_another_graph_is_not_refused(self, referenced):
        referenced.update(
            "DELETE { GRAPH ?g { <urn:ex:c> ?p ?o } } WHERE { GRAPH ?g { <urn:ex:c> ?p ?o } }"
        )

        assert not rows(referenced, "SELECT ?g WHERE { GRAPH ?g { <urn:ex:c> ?p ?o } }")

    def test_drop_graph_drops_the_reference(self, referenced, source):
        size = len(source)

        referenced.update(f"DROP GRAPH <{LAYER}>")

        assert not referenced.backend.graph_exists(LAYER)
        assert len(source) == size


class TestRemovalLeavesTheSourceIntact:
    """Removal drops the reference, and refuses first when it would edit the graph."""

    @pytest.mark.parametrize(
        "remove",
        [lambda ds: ds.remove_holon(HOLON), lambda ds: ds.remove_layer(HOLON, LAYER)],
        ids=["remove_holon", "remove_layer"],
    )
    def test_the_same_dataset_remains_as_with_a_copy(self, source, remove):
        content = set(source)
        by_copy, by_reference = (
            HolonicDataset(RdflibBackend(), metadata_updates="off") for _ in range(2)
        )
        for ds, hold in ((by_copy, "put_graph"), (by_reference, "reference_graph")):
            ds.add_holon(HOLON, HOLON)
            getattr(ds.backend, hold)(LAYER, source)
            ds.register_layer(HOLON, LAYER, "interior")
            assert remove(ds)

        assert all_quads(by_reference) == all_quads(by_copy)
        assert by_reference.backend.read_only_graphs() == frozenset()
        assert set(source) == content

    def test_a_shared_graph_that_states_nothing_about_the_holon_stays(self, referenced, source):
        referenced.register_layer(OTHER, LAYER, "interior")

        assert referenced.remove_layer(HOLON, LAYER) is False

        assert set(referenced.backend.get_graph(LAYER)) == set(source)

    def test_a_shared_graph_that_states_the_holon_refuses_first(self, referenced, source):
        source.add((URIRef(HOLON), URIRef("urn:ex:note"), Literal("kept")))
        referenced.register_layer(OTHER, LAYER, "interior")
        before = all_quads(referenced)

        for remove in (
            lambda: referenced.remove_layer(HOLON, LAYER),
            lambda: referenced.remove_holon(HOLON),
        ):
            with pytest.raises(ReadOnlyGraphError, match="nothing was changed"):
                remove()
            assert all_quads(referenced) == before

    @pytest.mark.parametrize(
        "change",
        [
            lambda ds: ds.remove_portal("urn:portal:q"),
            lambda ds: ds.update_portal("urn:portal:q", label="new"),
            lambda ds: ds.remove_holon(HOLON),
        ],
        ids=["remove_portal", "update_portal", "remove_holon"],
    )
    def test_a_portal_a_referenced_boundary_declares(self, change):
        declaring = HolonicDataset(RdflibBackend())
        declaring.add_portal("urn:portal:q", HOLON, TARGET, PORTAL_QUERY)
        boundary = declaring.backend.get_graph(f"{HOLON}/boundary")
        ds = holarchy_over(graph_of(INTERIOR), "put_graph")
        ds.backend.reference_graph("urn:graph:boundary", boundary)
        ds.register_layer(HOLON, "urn:graph:boundary", "boundary")
        assert "urn:portal:q" in {p.iri for p in ds.find_portals_from(HOLON)}
        before, content = all_quads(ds), set(boundary)

        with pytest.raises(ReadOnlyGraphError):
            change(ds)

        assert all_quads(ds) == before
        assert ds.remove_layer(HOLON, "urn:graph:boundary")
        assert "urn:portal:q" not in {p.iri for p in ds.find_portals_from(HOLON)}
        assert ds.remove_holon(HOLON)
        assert set(boundary) == content

    def test_a_rollback_that_would_edit_a_referenced_interior(self, copied):
        copied.traverse(HOLON, TARGET, validate=False, agent_iri="urn:agent:a")
        activity = copied.last_traversal(TARGET).activity_iri
        delivered = copied.backend.get_graph(f"{TARGET}/interior")
        copied.backend.reference_graph("urn:graph:second", delivered)
        copied.register_layer(TARGET, "urn:graph:second", "interior")
        before = all_quads(copied)

        with pytest.raises(ReadOnlyGraphError):
            copied.rollback_traversal(activity)

        assert all_quads(copied) == before


class MinimalStore(RdflibBackend):
    """A backend that does not override the optional methods."""

    reference_graph = AbstractHolonicStore.reference_graph
    read_only_graphs = AbstractHolonicStore.read_only_graphs


class TestABackendThatCannotReference:
    """A store that cannot hold a graph in place says so and names the alternative."""

    @pytest.mark.parametrize(
        "construct",
        [
            lambda: FusekiBackend("http://localhost:1", dataset="d"),
            MinimalStore,
            lambda: RdflibBackend(Dataset(default_union=True)),
        ],
        ids=["fuseki", "default", "caller's dataset"],
    )
    def test_refuses(self, construct):
        backend = construct()

        with pytest.raises(UnsupportedOperationError, match="put_graph"):
            backend.reference_graph(LAYER, Graph())
        assert backend.read_only_graphs() == frozenset()

    def test_a_backend_of_the_protocol_alone_still_removes(self):
        class ProtocolOnly:
            """Forwards the mandatory store methods and no other."""

            def __init__(self):
                self._store = RdflibBackend()

            def __getattr__(self, name):
                if name in ("read_only_graphs", "reference_graph"):
                    raise AttributeError(name)
                return getattr(self._store, name)

        ds = HolonicDataset(ProtocolOnly())
        ds.add_holon(HOLON, "h")
        ds.add_interior(HOLON, INTERIOR)

        assert ds.remove_holon(HOLON)

    def test_both_errors_are_holonic_errors(self):
        assert issubclass(ReadOnlyGraphError, HolonicError)
        assert issubclass(UnsupportedOperationError, HolonicError)
        assert issubclass(UnsupportedOperationError, NotImplementedError)
