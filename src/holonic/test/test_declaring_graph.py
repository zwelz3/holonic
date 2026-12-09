"""Portal and template statements are read only from the graph that declares them.

holonic#83, holonic#107, holonic#108 (D-0.9.0-16).
"""

import pytest

from holonic.model import SealedPortalError

CGA = "urn:holonic:ontology:"
COPY_ALL = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
INJECTED = "CONSTRUCT { <urn:injected> <urn:p> <urn:o> } WHERE {}"
TEMPLATE_QUERY = "CONSTRUCT { ?r a <urn:ex:Input> } WHERE { ?r a <urn:ex:Record> }"
RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
SUBCLASS_OF = "<http://www.w3.org/2000/01/rdf-schema#subClassOf>"


def delivered(ds, holon="urn:holon:t"):
    graph_iri = f"{holon}/interior"
    if not ds.backend.graph_exists(graph_iri):
        return set()
    return {tuple(map(str, triple)) for triple in ds.backend.get_graph(graph_iri)}


@pytest.fixture
def stores(ds):
    """``s`` reaches ``t`` through ``urn:portal:p``, declared in ``s``'s boundary.

    ``x`` holds a secret in its interior, and ``m`` is a holon whose interior
    the tests write statements about the portal into.
    """
    for name in ("s", "t", "x", "m"):
        ds.add_holon(f"urn:holon:{name}", name)
    ds.add_interior("urn:holon:s", "<urn:public> a <urn:T> .")
    ds.add_interior("urn:holon:x", "<urn:secret> a <urn:T> .")
    ds.add_interior("urn:holon:m", "<urn:note> a <urn:Note> .")
    ds.add_portal("urn:portal:p", "urn:holon:s", "urn:holon:t", COPY_ALL)
    return ds


def state_in(ds, graph, ttl):
    ds.backend.parse_into(graph, f"@prefix cga: <{CGA}> .\n{ttl}\n", "turtle")


DATA_LAYERS = {
    "interior": "urn:holon:m/interior",
    "projection": "urn:holon:m/projection",
    "context": "urn:holon:m/context",
}


def bind_data_layer(ds, layer):
    adders = {
        "interior": ds.add_interior,
        "projection": ds.add_projection,
        "context": ds.add_context,
    }
    if layer != "interior":
        adders[layer]("urn:holon:m", "<urn:note> a <urn:Note> .")
    return DATA_LAYERS[layer]


@pytest.mark.parametrize("layer", sorted(DATA_LAYERS))
class TestADataLayerDoesNotChangeAPortal:
    """Statements about a portal in a holon's interior, projection, or context."""

    def test_a_source_layer_does_not_widen_the_scope(self, stores, layer):
        """holonic#83: ``cga:DatasetRole`` stated elsewhere read every holon's interior."""
        state_in(
            stores,
            bind_data_layer(stores, layer),
            "<urn:portal:p> cga:sourceLayer cga:DatasetRole .",
        )

        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)

        assert ("urn:secret", RDF_TYPE, "urn:T") not in delivered(stores)
        assert ("urn:public", RDF_TYPE, "urn:T") in delivered(stores)

    def test_a_source_layer_does_not_replace_the_declared_one(self, stores, layer):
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
            bind_data_layer(stores, layer),
            "<urn:portal:q> cga:sourceLayer cga:DatasetRole .",
        )

        stores.traverse_portal("urn:portal:q", inject_into="urn:holon:u/interior")

        assert delivered(stores, "urn:holon:u") == {("urn:projected", RDF_TYPE, "urn:T")}

    def test_a_source_holon_does_not_redirect_the_portal(self, stores, layer):
        """holonic#83: a second ``cga:sourceHolon`` could make the portal read another holon."""
        state_in(
            stores, bind_data_layer(stores, layer), "<urn:portal:p> cga:sourceHolon <urn:holon:x> ."
        )

        stores.traverse_portal("urn:portal:p", inject_into="urn:holon:t/interior")

        assert ("urn:secret", RDF_TYPE, "urn:T") not in delivered(stores)
        assert ("urn:public", RDF_TYPE, "urn:T") in delivered(stores)
        assert stores.find_portals_from("urn:holon:x") == []

    def test_a_query_is_not_run(self, stores, layer):
        state_in(
            stores,
            bind_data_layer(stores, layer),
            f'<urn:portal:p> cga:constructQuery "{INJECTED}" .',
        )

        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)

        assert ("urn:injected", "urn:p", "urn:o") not in delivered(stores)
        [found] = stores.find_portals_from("urn:holon:s")
        assert found.construct_query == COPY_ALL

    @pytest.mark.parametrize(
        "ttl", ["<urn:portal:p> a cga:SealedPortal .", "<urn:portal:p> cga:isTraversable false ."]
    )
    def test_a_blocking_statement_does_not_block(self, stores, layer, ttl):
        state_in(stores, bind_data_layer(stores, layer), ttl)

        assert stores.find_portal("urn:holon:s", "urn:holon:t").is_traversable
        assert [p.is_traversable for p in stores.find_portals_from("urn:holon:s")] == [True]
        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert ("urn:public", RDF_TYPE, "urn:T") in delivered(stores)

    def test_a_capability_is_not_served(self, stores, layer):
        state_in(
            stores,
            bind_data_layer(stores, layer),
            "<urn:portal:p> cga:servesCapability <urn:cap:c> .",
        )

        assert stores.find_portals_from("urn:holon:s", capability="urn:cap:c") == []

    def test_a_declaration_is_not_discovered(self, stores, layer):
        state_in(
            stores,
            bind_data_layer(stores, layer),
            f"""<urn:portal:rogue> a cga:Portal ;
                cga:sourceHolon <urn:holon:x> ;
                cga:targetHolon <urn:holon:t> ;
                cga:constructQuery "{COPY_ALL}" .""",
        )

        assert stores.find_portals_from("urn:holon:x") == []
        assert [str(p.iri) for p in stores.find_portals_to("urn:holon:t")] == ["urn:portal:p"]
        assert stores.find_path("urn:holon:x", "urn:holon:t") is None
        with pytest.raises(ValueError, match="not found"):
            stores.traverse_portal("urn:portal:rogue")
        assert stores.holarchy_summary().portal_count == 1

    @pytest.mark.parametrize("order", ["network", "reverse-network"])
    def test_a_declaration_is_not_walked(self, stores, layer, order):
        from holonic.scope import HasClassInInterior

        state_in(
            stores,
            bind_data_layer(stores, layer),
            """<urn:portal:rogue> cga:sourceHolon <urn:holon:x> ;
                cga:targetHolon <urn:holon:t> .""",
        )

        found = stores.resolve(HasClassInInterior("urn:T"), "urn:holon:t", order=order)
        assert {m.iri for m in found} == {"urn:holon:s"}


class TestSealingBySubclassAxioms:
    """holonic#107: a subclass axiom outside the registry and the ontology graph seals nothing."""

    @pytest.mark.parametrize("graph", ["urn:holon:m/interior", "urn:graph:elsewhere"])
    def test_an_axiom_elsewhere_does_not_seal_every_portal_of_a_type(self, stores, graph):
        state_in(stores, graph, f"cga:TransformPortal {SUBCLASS_OF} cga:SealedPortal .")

        assert stores.find_portal("urn:holon:s", "urn:holon:t").is_traversable
        assert stores.find_path("urn:holon:s", "urn:holon:t") is not None
        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert ("urn:public", RDF_TYPE, "urn:T") in delivered(stores)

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


class TestTheRegistryMirror:
    """The registry is read for a portal or template only when no other graph declares it."""

    def test_a_statement_added_to_the_mirror_is_not_read(self, stores):
        state_in(
            stores,
            stores.registry_iri,
            f"""<urn:portal:p> cga:isTraversable false ;
                cga:sourceLayer cga:DatasetRole ;
                cga:constructQuery "{INJECTED}" .""",
        )

        assert stores.find_portal("urn:holon:s", "urn:holon:t").is_traversable
        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert delivered(stores) == {("urn:public", RDF_TYPE, "urn:T")}

    def test_a_portal_only_the_registry_declares_is_read_from_it(self, stores):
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
        assert ("urn:public", RDF_TYPE, "urn:T") in delivered(stores, "urn:holon:x")

    def test_a_template_statement_added_to_the_mirror_is_not_read(self, ds):
        for name in ("records", "review", "run"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior("urn:holon:records", "<urn:rec:1> a <urn:ex:Record> .")
        ds.add_portal_template(
            "urn:template:t", "urn:holon:review", "urn:holon:records", TEMPLATE_QUERY
        )
        state_in(ds, ds.registry_iri, "<urn:template:t> cga:sourceHolon <urn:holon:run> .")

        ds.traverse_template("urn:template:t", "urn:holon:run", validate=False)

        assert delivered(ds, "urn:holon:run") == {("urn:rec:1", RDF_TYPE, "urn:ex:Input")}


class TestConflictingDeclarations:
    """The declaring graphs state more than one source holon or source layer."""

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
    def test_traversal_raises_and_runs_nothing(self, stores, ttl, named):
        state_in(stores, "urn:holon:s/boundary", ttl)

        with pytest.raises(ValueError, match=f"more than one {named}"):
            stores.traverse_portal("urn:portal:p", inject_into="urn:holon:t/interior")
        assert delivered(stores) == set()


class TestUpdatePortal:
    def test_the_new_query_is_written_to_the_declaring_graph(self, stores):
        stores.update_portal("urn:portal:p", construct_query=INJECTED)

        [found] = stores.find_portals_from("urn:holon:s")
        assert found.construct_query == INJECTED
        stores.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert delivered(stores) == {("urn:injected", "urn:p", "urn:o")}
