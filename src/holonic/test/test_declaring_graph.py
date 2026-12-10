"""Portal and template statements are read only from the graphs that declare them.

holonic#83, holonic#107, holonic#108 (D-0.9.0-17).
"""

import pytest
from rdflib.plugins.parsers.notation3 import BadSyntax

from holonic.model import SealedPortalError

CGA = "urn:holonic:ontology:"
COPY_ALL = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
INJECTED = "CONSTRUCT { <urn:injected> <urn:p> <urn:o> } WHERE {}"
TEMPLATE_QUERY = "CONSTRUCT { ?r a <urn:ex:Input> } WHERE { ?r a <urn:ex:Record> }"
RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
SUBCLASS_OF = "<http://www.w3.org/2000/01/rdf-schema#subClassOf>"
SECRET = ("urn:secret", RDF_TYPE, "urn:T")
PUBLIC = ("urn:public", RDF_TYPE, "urn:T")


def delivered(ds, holon="urn:holon:t"):
    graph_iri = f"{holon}/interior"
    if not ds.backend.graph_exists(graph_iri):
        return set()
    return {tuple(map(str, triple)) for triple in ds.backend.get_graph(graph_iri)}


def state_in(ds, graph, ttl):
    ds.backend.parse_into(graph, f"@prefix cga: <{CGA}> .\n{ttl}\n", "turtle")


@pytest.fixture
def stores(ds):
    """``s`` reaches ``t`` through ``urn:portal:p``, declared in ``s``'s bound boundary.

    ``x`` holds a secret in its interior, and ``m`` is a holon with a
    boundary and an interior that declare nothing about ``s``'s portals.
    """
    for name in ("s", "t", "x", "m"):
        ds.add_holon(f"urn:holon:{name}", name)
    ds.add_interior("urn:holon:s", "<urn:public> a <urn:T> .")
    ds.add_interior("urn:holon:x", "<urn:secret> a <urn:T> .")
    ds.add_interior("urn:holon:m", "<urn:note> a <urn:Note> .")
    ds.add_boundary("urn:holon:m", "")
    ds.add_portal("urn:portal:p", "urn:holon:s", "urn:holon:t", COPY_ALL)
    ds.register_layer("urn:holon:s", "urn:holon:s/boundary", "boundary")
    return ds


NON_DECLARING_GRAPHS = {
    "interior": "urn:holon:m/interior",
    "projection": "urn:holon:m/projection",
    "context": "urn:holon:m/context",
    "another holon's boundary": "urn:holon:m/boundary",
    "an unbound graph": "urn:graph:loose",
}


def non_declaring_graph(ds, kind):
    if kind == "projection":
        ds.add_projection("urn:holon:m", "<urn:note> a <urn:Note> .")
    elif kind == "context":
        ds.add_context("urn:holon:m", "<urn:note> a <urn:Note> .")
    return NON_DECLARING_GRAPHS[kind]


@pytest.mark.parametrize("kind", sorted(NON_DECLARING_GRAPHS))
class TestAGraphThatDoesNotDeclareAPortalDoesNotChangeIt:
    """Statements about ``s``'s portal in a graph that is not ``s``'s boundary or the registry."""

    def test_a_source_layer_does_not_widen_the_scope(self, stores, kind):
        """holonic#83: ``cga:DatasetRole`` stated elsewhere read every holon's interior."""
        state_in(
            stores,
            non_declaring_graph(stores, kind),
            """<urn:portal:p> cga:sourceHolon <urn:holon:s> ;
                cga:targetHolon <urn:holon:t> ;
                cga:sourceLayer cga:DatasetRole .""",
        )

        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)

        assert SECRET not in delivered(stores)
        assert PUBLIC in delivered(stores)

    def test_a_source_layer_does_not_replace_the_declared_one(self, stores, kind):
        """holonic#83: the layer read depended on store order."""
        stores.add_holon("urn:holon:u", "u")
        stores.add_projection("urn:holon:s", "<urn:projected> a <urn:T> .")
        stores.add_portal(
            "urn:portal:q",
            "urn:holon:s",
            "urn:holon:u",
            COPY_ALL,
            extra_ttl=f"<urn:portal:q> <{CGA}sourceLayer> <{CGA}ProjectionRole> .",
        )
        state_in(
            stores,
            non_declaring_graph(stores, kind),
            "<urn:portal:q> cga:sourceLayer cga:DatasetRole .",
        )

        stores.traverse_portal("urn:portal:q", inject_into="urn:holon:u/interior")

        assert delivered(stores, "urn:holon:u") == {("urn:projected", RDF_TYPE, "urn:T")}

    def test_a_source_holon_does_not_redirect_the_portal(self, stores, kind):
        """holonic#83: a second ``cga:sourceHolon`` could make the portal read another holon."""
        state_in(
            stores,
            non_declaring_graph(stores, kind),
            "<urn:portal:p> cga:sourceHolon <urn:holon:x> ; cga:targetHolon <urn:holon:t> .",
        )

        stores.traverse_portal("urn:portal:p", inject_into="urn:holon:t/interior")

        assert SECRET not in delivered(stores)
        assert PUBLIC in delivered(stores)
        assert stores.find_portals_from("urn:holon:x") == []

    def test_a_query_is_not_run(self, stores, kind):
        state_in(
            stores,
            non_declaring_graph(stores, kind),
            f'<urn:portal:p> cga:constructQuery "{INJECTED}" .',
        )

        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)

        assert ("urn:injected", "urn:p", "urn:o") not in delivered(stores)
        [found] = stores.find_portals_from("urn:holon:s")
        assert found.construct_query == COPY_ALL

    @pytest.mark.parametrize("portals", [1, 12])
    @pytest.mark.parametrize(
        "ttl", ["<urn:portal:p> a cga:SealedPortal .", "<urn:portal:p> cga:isTraversable false ."]
    )
    def test_a_blocking_statement_does_not_block(self, stores, kind, ttl, portals):
        """Twelve portals make ``find_path`` read ``Q.BLOCKED_PORTALS``, one ``Q.BLOCKED_AMONG``."""
        for n in range(1, portals):
            stores.add_portal(f"urn:portal:other-{n}", "urn:holon:m", f"urn:holon:o{n}", COPY_ALL)
        state_in(stores, non_declaring_graph(stores, kind), ttl)

        assert stores.find_portal("urn:holon:s", "urn:holon:t").is_traversable
        assert [p.is_traversable for p in stores.find_portals_from("urn:holon:s")] == [True]
        assert [p.iri for p in stores.find_path("urn:holon:s", "urn:holon:t")] == ["urn:portal:p"]
        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert PUBLIC in delivered(stores)

    def test_an_icon_type_does_not_empty_the_traversal(self, stores, kind):
        state_in(stores, non_declaring_graph(stores, kind), "<urn:portal:p> a cga:IconPortal .")

        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)

        assert PUBLIC in delivered(stores)

    def test_a_capability_is_not_served(self, stores, kind):
        state_in(
            stores,
            non_declaring_graph(stores, kind),
            """<urn:portal:p> cga:sourceHolon <urn:holon:s> ;
                cga:targetHolon <urn:holon:t> ;
                cga:servesCapability <urn:cap:c> .""",
        )

        assert stores.find_portals_from("urn:holon:s", capability="urn:cap:c") == []
        assert stores.find_path("urn:holon:s", "urn:holon:t", capability="urn:cap:c") is None

    def test_a_declaration_is_not_discovered(self, stores, kind):
        state_in(
            stores,
            non_declaring_graph(stores, kind),
            f"""<urn:portal:rogue> a cga:Portal ;
                cga:sourceHolon <urn:holon:x> ;
                cga:targetHolon <urn:holon:t> ;
                cga:constructQuery "{COPY_ALL}" .""",
        )

        assert stores.find_portals_from("urn:holon:x") == []
        assert [str(p.iri) for p in stores.find_portals_to("urn:holon:t")] == ["urn:portal:p"]
        assert stores.find_portal("urn:holon:x", "urn:holon:t") is None
        assert stores.find_path("urn:holon:x", "urn:holon:t") is None
        assert stores.get_portal("urn:portal:rogue") is None
        assert [p.iri for p in stores.list_portals()] == ["urn:portal:p"]
        with pytest.raises(ValueError, match="not found"):
            stores.traverse_portal("urn:portal:rogue")
        assert stores.holarchy_summary().portal_count == 1

    def test_a_second_target_is_not_discovered(self, stores, kind):
        """The registry and ``s``'s boundary state ``p`` from ``s`` to ``t`` only."""
        state_in(
            stores,
            non_declaring_graph(stores, kind),
            "<urn:portal:p> cga:sourceHolon <urn:holon:s> ; cga:targetHolon <urn:holon:x> .",
        )

        assert stores.find_portal("urn:holon:s", "urn:holon:x") is None
        assert stores.find_portals_to("urn:holon:x") == []
        assert [(p.source_iri, p.target_iri) for p in stores.find_portals_from("urn:holon:s")] == [
            ("urn:holon:s", "urn:holon:t")
        ]
        assert stores.find_path("urn:holon:s", "urn:holon:x") is None
        assert stores.get_portal("urn:portal:p").target_iri == "urn:holon:t"

    def test_the_details_come_from_a_declaring_graph(self, stores, kind):
        state_in(
            stores, "urn:holon:s/boundary", "<urn:portal:p> cga:servesCapability <urn:cap:c> ."
        )
        label = stores.find_portal("urn:holon:s", "urn:holon:t").label
        state_in(
            stores,
            non_declaring_graph(stores, kind),
            f"""<urn:portal:p> cga:sourceHolon <urn:holon:s> ;
                cga:targetHolon <urn:holon:t> ;
                <http://www.w3.org/2000/01/rdf-schema#label> "a" ;
                cga:constructQuery "{INJECTED}" .""",
        )

        for found in [
            *stores.find_portals_from("urn:holon:s"),
            *stores.find_portals_from("urn:holon:s", capability="urn:cap:c"),
            *stores.find_portals_to("urn:holon:t"),
            stores.find_portal("urn:holon:s", "urn:holon:t"),
        ]:
            assert (found.label, found.construct_query) == (label, COPY_ALL)

    def test_a_declaration_does_not_take_a_page(self, stores, kind):
        """``urn:portal:a`` sorts before ``urn:portal:p``."""
        state_in(
            stores,
            non_declaring_graph(stores, kind),
            f"""<urn:portal:a> cga:sourceHolon <urn:holon:s> ;
                cga:targetHolon <urn:holon:t> ;
                cga:constructQuery "{COPY_ALL}" .""",
        )

        assert [p.iri for p in stores.find_portals_from("urn:holon:s", limit=1)] == ["urn:portal:p"]
        assert [p.iri for p in stores.find_portals_to("urn:holon:t", limit=1)] == ["urn:portal:p"]
        assert stores.find_portal("urn:holon:s", "urn:holon:t").iri == "urn:portal:p"

    @pytest.mark.parametrize(
        "start,rogue",
        [
            ("urn:holon:t", "cga:sourceHolon <urn:holon:x> ; cga:targetHolon <urn:holon:t>"),
            ("urn:holon:s", "cga:sourceHolon <urn:holon:s> ; cga:targetHolon <urn:holon:x>"),
        ],
        ids=["inbound", "outbound"],
    )
    def test_a_declaration_is_not_walked(self, stores, kind, start, rogue):
        from holonic.scope import HasClassInInterior

        state_in(stores, non_declaring_graph(stores, kind), f"<urn:portal:rogue> {rogue} .")

        for order in ("network", "reverse-network"):
            found = stores.resolve(HasClassInInterior("urn:T"), start, order=order)
            assert "urn:holon:x" not in {m.iri for m in found}


class TestTheDeclaringGraphsCombine:
    """The registry and the boundaries the registry binds to the source holon."""

    @pytest.mark.parametrize("portals", [1, 12])
    @pytest.mark.parametrize(
        "ttl", ["<urn:portal:p> a cga:SealedPortal .", "<urn:portal:p> cga:isTraversable false ."]
    )
    @pytest.mark.parametrize("graph", ["registry", "urn:holon:s/boundary"])
    def test_a_blocking_statement_in_either_blocks(self, stores, graph, ttl, portals):
        """R9.46 and 0.6.0's ``update_portal``, which typed a portal sealed in the registry only."""
        for n in range(1, portals):
            stores.add_portal(f"urn:portal:other-{n}", "urn:holon:m", f"urn:holon:o{n}", COPY_ALL)
        state_in(stores, stores.registry_iri if graph == "registry" else graph, ttl)

        assert not stores.find_portal("urn:holon:s", "urn:holon:t").is_traversable
        assert [p.is_traversable for p in stores.find_portals_from("urn:holon:s")] == [False]
        assert stores.find_path("urn:holon:s", "urn:holon:t") is None
        with pytest.raises(SealedPortalError):
            stores.traverse_portal("urn:portal:p")
        assert delivered(stores) == set()

    @pytest.mark.parametrize("graph", ["registry", "urn:holon:s/boundary"])
    def test_different_queries_raise_and_run_nothing(self, stores, graph):
        state_in(
            stores,
            stores.registry_iri if graph == "registry" else graph,
            f'<urn:portal:p> cga:constructQuery "{INJECTED}" .',
        )

        with pytest.raises(ValueError, match="different CONSTRUCT queries"):
            stores.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert delivered(stores) == set()

    def test_the_same_queries_run_the_smallest(self, stores):
        for graph in (stores.registry_iri, "urn:holon:s/boundary"):
            state_in(stores, graph, f'<urn:portal:p> cga:constructQuery "{INJECTED}" .')

        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)

        assert delivered(stores) == {("urn:injected", "urn:p", "urn:o")}

    def test_a_query_only_the_registry_states_runs(self, stores):
        """0.6.0 to 0.8.x ``update_portal`` wrote the new query to the registry only."""
        stores.update(
            "DELETE WHERE { GRAPH <urn:holon:s/boundary> "
            f"{{ <urn:portal:p> <{CGA}constructQuery> ?q }} }}"
        )

        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)

        assert delivered(stores) == {PUBLIC}

    @pytest.mark.parametrize(
        "ttl,named",
        [
            ("<urn:portal:p> cga:sourceHolon <urn:holon:x> .", "source holon"),
            (
                "<urn:portal:p> cga:sourceLayer cga:InteriorRole, cga:DatasetRole .",
                "cga:sourceLayer",
            ),
        ],
    )
    @pytest.mark.parametrize("graph", ["registry", "urn:holon:s/boundary"])
    def test_several_sources_or_layers_raise_and_run_nothing(self, stores, graph, ttl, named):
        state_in(stores, stores.registry_iri if graph == "registry" else graph, ttl)

        with pytest.raises(ValueError, match=f"more than one {named}"):
            stores.traverse_portal("urn:portal:p", inject_into="urn:holon:t/interior")
        assert delivered(stores) == set()

    def test_a_capability_in_the_boundary_is_served(self, stores):
        state_in(
            stores, "urn:holon:s/boundary", "<urn:portal:p> cga:servesCapability <urn:cap:c> ."
        )

        assert [p.iri for p in stores.find_portals_from("urn:holon:s", capability="urn:cap:c")] == [
            "urn:portal:p"
        ]
        path = stores.find_path("urn:holon:s", "urn:holon:t", capability="urn:cap:c")
        assert [p.iri for p in path] == ["urn:portal:p"]

    def test_a_portal_only_the_registry_states_is_read_from_it(self, stores):
        state_in(
            stores,
            stores.registry_iri,
            f"""<urn:portal:mirror-only> a cga:Portal ;
                cga:sourceHolon <urn:holon:s> ;
                cga:targetHolon <urn:holon:x> ;
                cga:constructQuery "{COPY_ALL}" .""",
        )

        found = stores.find_portals_from("urn:holon:s")
        assert sorted(str(p.iri) for p in found) == ["urn:portal:mirror-only", "urn:portal:p"]
        stores.traverse("urn:holon:s", "urn:holon:x", validate=False)
        assert PUBLIC in delivered(stores, "urn:holon:x")

    def test_a_portal_only_the_boundary_states_is_read_from_it(self, stores):
        state_in(
            stores,
            "urn:holon:s/boundary",
            f"""<urn:portal:boundary-only> a cga:Portal ;
                cga:sourceHolon <urn:holon:s> ;
                cga:targetHolon <urn:holon:x> ;
                cga:constructQuery "{COPY_ALL}" .""",
        )

        assert stores.find_portal("urn:holon:s", "urn:holon:x").iri == "urn:portal:boundary-only"
        assert [p.iri for p in stores.find_portals_to("urn:holon:x")] == [
            "urn:portal:boundary-only"
        ]
        stores.traverse("urn:holon:s", "urn:holon:x", validate=False)
        assert PUBLIC in delivered(stores, "urn:holon:x")

    def test_an_unbound_boundary_is_not_read(self, ds):
        """``add_portal`` writes ``<source>/boundary`` without binding it."""
        for name in ("s", "t"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior("urn:holon:s", "<urn:public> a <urn:T> .")
        ds.add_portal("urn:portal:p", "urn:holon:s", "urn:holon:t", COPY_ALL)
        state_in(ds, "urn:holon:s/boundary", "<urn:portal:p> cga:isTraversable false .")

        assert ds.find_portal("urn:holon:s", "urn:holon:t").is_traversable
        ds.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert delivered(ds) == {PUBLIC}

    def test_a_sealed_type_in_another_bound_boundary_of_a_self_named_source_blocks(self, stores):
        """The registry states nothing about ``r``; ``m``'s two bound boundaries split it."""
        for graph in ("urn:g:a", "urn:g:b"):
            stores.register_layer("urn:holon:m", graph, "boundary")
        state_in(
            stores,
            "urn:g:a",
            f"""<urn:portal:r> a cga:Portal ;
                cga:sourceHolon <urn:holon:m> ;
                cga:targetHolon <urn:holon:t> ;
                cga:constructQuery "{COPY_ALL}" .""",
        )
        state_in(stores, "urn:g:b", "<urn:portal:r> a cga:SealedPortal .")

        assert stores.find_path("urn:holon:m", "urn:holon:t") is None
        with pytest.raises(SealedPortalError):
            stores.traverse_portal("urn:portal:r")


class TestAnotherHolonsBoundaryNamingItselfAsSource:
    """``m``'s bound boundary states ``p`` with ``m`` as its source; the registry names ``s``."""

    ROGUE = "<urn:portal:p> cga:sourceHolon <urn:holon:m> ; cga:targetHolon <urn:holon:t> ."

    @pytest.mark.parametrize(
        "extra",
        [
            "",
            "<urn:portal:p> a cga:SealedPortal .",
            "<urn:portal:p> cga:isTraversable false .",
            f'<urn:portal:p> cga:constructQuery "{INJECTED}" .',
        ],
        ids=["declaration", "sealed", "closed", "query"],
    )
    def test_it_decides_nothing(self, stores, extra):
        state_in(stores, "urn:holon:m/boundary", f"{self.ROGUE}\n{extra}")

        assert stores.find_portals_from("urn:holon:m") == []
        assert stores.get_portal("urn:portal:p").source_iri == "urn:holon:s"
        assert stores.find_portal("urn:holon:s", "urn:holon:t").is_traversable
        assert [p.iri for p in stores.find_path("urn:holon:s", "urn:holon:t")] == ["urn:portal:p"]
        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert delivered(stores) == {PUBLIC}


@pytest.mark.parametrize("role", ["interior", "projection", "context"])
class TestABoundaryAlsoBoundAsADataLayer:
    """A boundary also bound as a data layer declares nothing and makes no holon an owner."""

    def test_its_statements_are_not_read(self, stores, role):
        stores.register_layer("urn:holon:m", "urn:holon:s/boundary", role)
        state_in(
            stores,
            "urn:holon:s/boundary",
            """<urn:portal:p> cga:sourceLayer cga:DatasetRole ;
                cga:isTraversable false .""",
        )

        assert stores.find_portal("urn:holon:s", "urn:holon:t").is_traversable
        projected = stores.traverse_portal("urn:portal:p")
        assert SECRET not in {tuple(map(str, triple)) for triple in projected}

    def test_a_portal_only_it_states_is_not_declared(self, stores, role):
        stores.register_layer("urn:holon:m", "urn:holon:s/boundary", role)
        state_in(
            stores,
            "urn:holon:s/boundary",
            f"""<urn:portal:boundary-only> cga:sourceHolon <urn:holon:s> ;
                cga:targetHolon <urn:holon:x> ;
                cga:constructQuery "{COPY_ALL}" .""",
        )

        assert stores.find_portal("urn:holon:s", "urn:holon:x") is None
        with pytest.raises(ValueError):
            stores.traverse_portal("urn:portal:boundary-only")

    def test_it_does_not_make_its_holon_an_owner_for_traversal(self, stores, role):
        """``urn:g:b1`` names ``m`` as ``r``'s source; ``m``'s other boundary has its query."""
        stores.add_holon("urn:holon:k", "k")
        stores.register_layer("urn:holon:m", "urn:g:b1", "boundary")
        stores.register_layer("urn:holon:k", "urn:g:b1", role)
        state_in(
            stores,
            "urn:g:b1",
            "<urn:portal:r> cga:sourceHolon <urn:holon:m> ; cga:targetHolon <urn:holon:t> .",
        )
        state_in(
            stores,
            "urn:holon:m/boundary",
            f"""<urn:portal:r> cga:constructQuery "{COPY_ALL}" ;
                cga:sourceLayer cga:DatasetRole .""",
        )

        with pytest.raises(ValueError):
            stores.traverse_portal("urn:portal:r", inject_into="urn:holon:t/interior")
        assert delivered(stores) == set()

    def test_it_does_not_make_its_holon_an_owner_for_discovery(self, stores, role):
        """``urn:g:b1`` names ``m`` as ``r``'s source; ``m``'s other boundary states ``r``."""
        for name in ("s2", "t2"):
            stores.add_holon(f"urn:holon:{name}", name)
        stores.add_holon("urn:holon:k", "k")
        stores.register_layer("urn:holon:m", "urn:g:b1", "boundary")
        stores.register_layer("urn:holon:k", "urn:g:b1", role)
        state_in(stores, "urn:g:b1", "<urn:portal:r> cga:sourceHolon <urn:holon:m> .")
        state_in(
            stores,
            "urn:holon:m/boundary",
            f"""<urn:portal:r> a cga:Portal ;
                cga:sourceHolon <urn:holon:s2> ;
                cga:targetHolon <urn:holon:t2> ;
                cga:constructQuery "{COPY_ALL}" .""",
        )

        assert stores.find_portals_from("urn:holon:s2") == []


class TestTraversalOutputDeclaresNothing:
    def test_inject_into_an_unbound_graph_does_not_widen_a_portal(self, stores):
        """``inject_into`` names a graph no holon binds."""
        stores.add_holon("urn:holon:u", "u")
        stores.add_projection("urn:holon:u", "<urn:uproj> a <urn:T> .")
        stores.add_portal(
            "urn:portal:q",
            "urn:holon:u",
            "urn:holon:t",
            COPY_ALL,
            extra_ttl=f"<urn:portal:q> <{CGA}sourceLayer> <{CGA}ProjectionRole> .",
        )
        state_in(
            stores,
            "urn:holon:s/interior",
            """<urn:portal:q> cga:sourceHolon <urn:holon:u> ;
                cga:targetHolon <urn:holon:t> ;
                cga:sourceLayer cga:DatasetRole .""",
        )

        stores.traverse_portal("urn:portal:p", inject_into="urn:graph:staging")

        projected = stores.traverse_portal("urn:portal:q")
        assert {str(s) for s, _, _ in projected} == {"urn:uproj"}


class TestTemplates:
    """A template is declared by the registry and the boundaries of the holon that offers it."""

    @pytest.fixture
    def offered(self, ds):
        for name in ("records", "review", "run"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior("urn:holon:records", "<urn:rec:1> a <urn:ex:Record> .")
        ds.add_interior("urn:holon:review", "<urn:secret> a <urn:ex:Record> .")
        ds.add_boundary("urn:holon:records", "")
        ds.add_portal_template(
            "urn:template:t", "urn:holon:review", "urn:holon:records", TEMPLATE_QUERY
        )
        ds.register_layer("urn:holon:review", "urn:holon:review/boundary", "boundary")
        return ds

    @pytest.mark.parametrize("graph", ["registry", "urn:holon:review/boundary"])
    def test_a_blocking_statement_in_a_declaring_graph_blocks(self, offered, graph):
        state_in(
            offered,
            offered.registry_iri if graph == "registry" else graph,
            "<urn:template:t> cga:isTraversable false .",
        )

        with pytest.raises(SealedPortalError):
            offered.traverse_template("urn:template:t", "urn:holon:run", validate=False)

    @pytest.mark.parametrize("graph", ["urn:holon:records/boundary", "urn:graph:loose"])
    def test_a_statement_in_another_graph_is_not_read(self, offered, graph):
        state_in(
            offered,
            graph,
            """<urn:template:t> a cga:PortalTemplate ;
                cga:sourceHolon <urn:holon:records> ;
                cga:isTraversable false ;
                cga:sourceLayer cga:DatasetRole .""",
        )

        offered.traverse_template("urn:template:t", "urn:holon:run", validate=False)

        assert delivered(offered, "urn:holon:run") == {("urn:rec:1", RDF_TYPE, "urn:ex:Input")}

    def test_the_details_come_from_a_declaring_graph(self, offered):
        state_in(
            offered, offered.registry_iri, "<urn:template:t> cga:servesCapability <urn:cap:c> ."
        )
        state_in(
            offered,
            "urn:holon:records/boundary",
            f"""<urn:template:t> a cga:PortalTemplate ;
                cga:sourceHolon <urn:holon:records> ;
                cga:servesCapability <urn:cap:c>, <urn:cap:d> ;
                cga:constructQuery "{INJECTED}" .""",
        )

        assert offered.find_portal_templates(capability="urn:cap:d") == []
        for found in [
            *offered.find_portal_templates(),
            *offered.find_portal_templates(capability="urn:cap:c"),
            offered.get_portal_template("urn:template:t"),
        ]:
            assert found.construct_query == TEMPLATE_QUERY

    def test_a_template_another_holons_boundary_declares_is_not_discovered(self, offered):
        offered.add_holon("urn:holon:other", "other")
        offered.add_boundary("urn:holon:other", "")
        state_in(
            offered,
            "urn:holon:other/boundary",
            f"""<urn:template:rogue> a cga:PortalTemplate ;
                cga:sourceHolon <urn:holon:records> ;
                cga:constructQuery "{TEMPLATE_QUERY}" .""",
        )

        assert [t.iri for t in offered.find_portal_templates()] == ["urn:template:t"]
        assert offered.get_portal_template("urn:template:rogue") is None

    def test_a_second_source_in_the_registry_raises(self, offered):
        state_in(
            offered, offered.registry_iri, "<urn:template:t> cga:sourceHolon <urn:holon:run> ."
        )

        with pytest.raises(ValueError, match="more than one source holon"):
            offered.traverse_template("urn:template:t", "urn:holon:run", validate=False)
        assert delivered(offered, "urn:holon:run") == set()


class TestSealingBySubclassAxioms:
    """holonic#107: a subclass axiom outside the registry and the ontology graph seals nothing."""

    @pytest.mark.parametrize(
        "graph", ["urn:holon:m/interior", "urn:holon:s/boundary", "urn:graph:elsewhere"]
    )
    def test_an_axiom_elsewhere_does_not_seal_every_portal_of_a_type(self, stores, graph):
        state_in(stores, graph, f"cga:TransformPortal {SUBCLASS_OF} cga:SealedPortal .")

        assert stores.find_portal("urn:holon:s", "urn:holon:t").is_traversable
        assert stores.find_path("urn:holon:s", "urn:holon:t") is not None
        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert PUBLIC in delivered(stores)

    def test_an_icon_axiom_elsewhere_does_not_empty_a_traversal(self, stores):
        state_in(
            stores,
            "urn:holon:m/interior",
            f"cga:TransformPortal {SUBCLASS_OF} cga:IconPortal .",
        )

        projected, _ = stores.traverse("urn:holon:s", "urn:holon:t", validate=False)

        assert len(projected) > 0

    def test_an_axiom_in_the_registry_seals(self, stores):
        state_in(
            stores,
            stores.registry_iri,
            f"cga:TransformPortal {SUBCLASS_OF} cga:SealedPortal .",
        )

        assert not stores.find_portal("urn:holon:s", "urn:holon:t").is_traversable
        with pytest.raises(SealedPortalError):
            stores.traverse("urn:holon:s", "urn:holon:t")
        assert delivered(stores) == set()


class TestPortalTypeAxioms:
    """R4.2: ``portal_type`` counts a subclass axiom of the registry or the ontology graph.

    ``urn:ex:B`` sorts before ``cga:TransformPortal``, the type ``add_portal`` writes.
    """

    @pytest.mark.parametrize(
        "graph,expected",
        [("urn:holon:m/interior", f"{CGA}TransformPortal"), ("registry", "urn:ex:B")],
    )
    def test_the_reported_type(self, stores, graph, expected):
        state_in(stores, stores.registry_iri, "<urn:portal:p> a <urn:ex:B> .")
        state_in(
            stores,
            stores.registry_iri if graph == "registry" else graph,
            f"<urn:ex:B> {SUBCLASS_OF} cga:Portal .",
        )

        [found] = stores.find_portals_from("urn:holon:s")
        assert found.portal_type == expected

    def test_an_axiom_in_the_ontology_graph_seals(self, stores):
        state_in(
            stores,
            "urn:holonic:ontology:cga",
            f"cga:TransformPortal {SUBCLASS_OF} cga:SealedPortal .",
        )

        assert not stores.find_portal("urn:holon:s", "urn:holon:t").is_traversable
        with pytest.raises(SealedPortalError):
            stores.traverse_portal("urn:portal:p")


class TestUpdatePortal:
    def test_the_new_query_is_written_where_the_declaration_is(self, stores):
        state_in(
            stores,
            "urn:holon:m/interior",
            "<urn:portal:p> cga:sourceHolon <urn:holon:s> ; cga:targetHolon <urn:holon:t> .",
        )

        stores.update_portal("urn:portal:p", construct_query=INJECTED)

        def queries_in(graph):
            rows = stores.backend.query(
                f"SELECT ?q WHERE {{ GRAPH <{graph}> "
                f"{{ <urn:portal:p> <{CGA}constructQuery> ?q }} }}"
            )
            return [str(r["q"]) for r in rows]

        assert queries_in(stores.registry_iri) == [INJECTED]
        assert queries_in("urn:holon:s/boundary") == [INJECTED]
        assert queries_in("urn:holon:m/interior") == []
        [found] = stores.find_portals_from("urn:holon:s")
        assert found.construct_query == INJECTED
        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert delivered(stores) == {("urn:injected", "urn:p", "urn:o")}

    def test_an_unbound_graph_that_states_the_pair_receives_the_new_query(self, stores):
        state_in(
            stores,
            "urn:graph:loose",
            "<urn:portal:p> cga:sourceHolon <urn:holon:s> ; cga:targetHolon <urn:holon:t> .",
        )

        stores.update_portal("urn:portal:p", construct_query=INJECTED)

        rows = stores.backend.query(
            "SELECT ?q WHERE { GRAPH <urn:graph:loose> "
            f"{{ <urn:portal:p> <{CGA}constructQuery> ?q }} }}"
        )
        assert [str(r["q"]) for r in rows] == [INJECTED]

    def test_a_sealed_type_written_to_the_registry_only_still_blocks(self, stores):
        """``update_portal`` in 0.6.0 wrote a new type to the registry and nowhere else."""
        stores.backend.update(
            "DELETE WHERE { GRAPH <urn:holon:s/boundary> { <urn:portal:p> a ?type } }"
        )
        state_in(stores, stores.registry_iri, "<urn:portal:p> a cga:SealedPortal .")

        assert not stores.find_portal("urn:holon:s", "urn:holon:t").is_traversable
        with pytest.raises(SealedPortalError):
            stores.traverse_portal("urn:portal:p")
        assert delivered(stores) == set()

    def test_update_portal_sealing_blocks(self, stores):
        stores.update_portal("urn:portal:p", portal_type="cga:SealedPortal")

        with pytest.raises(SealedPortalError):
            stores.traverse_portal("urn:portal:p")

    @pytest.mark.parametrize(
        ("portal_type", "error"),
        [("ext:NeuralPortal", BadSyntax), ("not a type", ValueError)],
    )
    def test_a_refused_type_leaves_a_sealed_portal_unchanged(self, stores, portal_type, error):
        """holonic#128 item 3: the old type was deleted before the new one was checked."""
        stores.update_portal("urn:portal:p", portal_type="cga:SealedPortal")

        with pytest.raises(error):
            stores.update_portal(
                "urn:portal:p",
                construct_query=INJECTED,
                label="relabelled",
                portal_type=portal_type,
            )

        assert not stores.find_portal("urn:holon:s", "urn:holon:t").is_traversable
        with pytest.raises(SealedPortalError):
            stores.traverse_portal("urn:portal:p")
        assert delivered(stores) == set()
        detail = stores.get_portal("urn:portal:p")
        assert detail.construct_query == COPY_ALL
        assert detail.label != "relabelled"


class TestGetPortal:
    def test_an_iri_that_cannot_be_bound_raises(self, stores):
        with pytest.raises(ValueError):
            stores.get_portal("urn:portal:p> <urn:x")

    def test_the_details_come_from_a_declaring_graph(self, stores):
        state_in(
            stores,
            "urn:holon:m/interior",
            f'<urn:portal:p> cga:targetHolon <urn:holon:x> ; cga:constructQuery "{INJECTED}" .',
        )

        detail = stores.get_portal("urn:portal:p")
        assert (detail.source_iri, detail.target_iri) == ("urn:holon:s", "urn:holon:t")
        assert detail.construct_query == COPY_ALL
