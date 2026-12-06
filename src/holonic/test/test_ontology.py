"""Smoke tests for the shipped CGA ontology and SHACL shapes.

Ensures the TTL files parse cleanly, the expected vocabulary is present,
and the shapes graph validates a minimal conformant holon registry.
"""

from pathlib import Path

import pytest
from rdflib import Graph, Namespace, URIRef

from holonic import HolonicDataset, RdflibBackend

CGA_GRAPH = "urn:holonic:ontology:cga"
CGA_SHAPES_GRAPH = "urn:holonic:ontology:cga-shapes"
SH = Namespace("http://www.w3.org/ns/shacl#")


@pytest.fixture
def loaded_ds():
    """A fresh dataset with the CGA ontology auto-loaded."""
    return HolonicDataset(RdflibBackend(), load_ontology=True)


class TestOntologyFilesExist:
    def test_cga_ttl_is_shipped(self):
        p = Path(__file__).parent.parent / "ontology" / "cga.ttl"
        assert p.exists(), f"Missing ontology file: {p}"

    def test_cga_shapes_ttl_is_shipped(self):
        p = Path(__file__).parent.parent / "ontology" / "cga-shapes.ttl"
        assert p.exists(), f"Missing shapes file: {p}"

    def test_cga_ttl_parses_standalone(self):
        p = Path(__file__).parent.parent / "ontology" / "cga.ttl"
        g = Graph()
        g.parse(str(p), format="turtle")
        assert len(g) > 0

    def test_cga_shapes_ttl_parses_standalone(self):
        p = Path(__file__).parent.parent / "ontology" / "cga-shapes.ttl"
        g = Graph()
        g.parse(str(p), format="turtle")
        assert len(g) > 0


class TestOntologyAutoLoaded:
    """HolonicDataset(load_ontology=True) should put the CGA in a known graph."""

    def test_cga_graph_created(self, loaded_ds):
        assert loaded_ds.backend.graph_exists(CGA_GRAPH)

    def test_cga_shapes_graph_created(self, loaded_ds):
        assert loaded_ds.backend.graph_exists(CGA_SHAPES_GRAPH)

    def test_holon_class_defined(self, loaded_ds):
        assert loaded_ds.backend.ask(f"""
            ASK {{
                GRAPH <{CGA_GRAPH}> {{
                    <urn:holonic:ontology:Holon>
                        a <http://www.w3.org/2002/07/owl#Class> .
                }}
            }}
        """)

    def test_portal_class_defined(self, loaded_ds):
        assert loaded_ds.backend.ask(f"""
            ASK {{
                GRAPH <{CGA_GRAPH}> {{
                    <urn:holonic:ontology:Portal>
                        a <http://www.w3.org/2002/07/owl#Class> .
                }}
            }}
        """)

    def test_transform_portal_class_defined(self, loaded_ds):
        assert loaded_ds.backend.ask(f"""
            ASK {{
                GRAPH <{CGA_GRAPH}> {{
                    <urn:holonic:ontology:TransformPortal>
                        a <http://www.w3.org/2002/07/owl#Class> .
                }}
            }}
        """)

    def test_icon_portal_class_defined(self, loaded_ds):
        assert loaded_ds.backend.ask(f"""
            ASK {{
                GRAPH <{CGA_GRAPH}> {{
                    <urn:holonic:ontology:IconPortal>
                        a <http://www.w3.org/2002/07/owl#Class> ;
                        <http://www.w3.org/2000/01/rdf-schema#subClassOf>
                            <urn:holonic:ontology:Portal> .
                }}
            }}
        """)

    def test_sealed_portal_class_defined(self, loaded_ds):
        assert loaded_ds.backend.ask(f"""
            ASK {{
                GRAPH <{CGA_GRAPH}> {{
                    <urn:holonic:ontology:SealedPortal>
                        a <http://www.w3.org/2002/07/owl#Class> ;
                        <http://www.w3.org/2000/01/rdf-schema#subClassOf>
                            <urn:holonic:ontology:Portal> .
                }}
            }}
        """)

    def test_holon_shape_defined(self, loaded_ds):
        assert loaded_ds.backend.ask(f"""
            ASK {{
                GRAPH <{CGA_SHAPES_GRAPH}> {{
                    <urn:holonic:ontology:HolonShape>
                        a <http://www.w3.org/ns/shacl#NodeShape> .
                }}
            }}
        """)

    def test_load_ontology_false_skips_load(self):
        ds = HolonicDataset(RdflibBackend(), load_ontology=False)
        assert not ds.backend.graph_exists(CGA_GRAPH)
        assert not ds.backend.graph_exists(CGA_SHAPES_GRAPH)


class TestShapesValidateRegistry:
    """The shapes graph should validate a minimal conformant holon registry."""

    def test_conformant_holon_passes_cga_shapes(self, loaded_ds):
        import pyshacl

        loaded_ds.add_holon("urn:holon:ok", "OK")
        loaded_ds.add_interior("urn:holon:ok", "<urn:x> a <urn:T> .")
        registry = loaded_ds.backend.get_graph(loaded_ds.registry_iri)
        shapes = loaded_ds.backend.get_graph(CGA_SHAPES_GRAPH)

        # allow_infos=True so advisory shapes (HolonStewardshipShape)
        # don't cause conforms=False.  Info severity is intentionally
        # non-blocking -- it nudges, it doesn't constrain.
        conforms, _, _ = pyshacl.validate(
            registry,
            shacl_graph=shapes,
            allow_infos=True,
        )
        assert conforms


class TestShapesAsBoundary:
    """The shipped shapes apply in a membrane, SPARQL-based target and constraints included."""

    INTERIOR = """
        @prefix cga: <urn:holonic:ontology:> .
        <urn:h:a> a cga:Holon ; cga:holonStatus cga:Archived ; cga:memberOf <urn:h:missing> .
        <urn:p:1> a cga:Portal ; cga:sourceHolon <urn:h:a> ; cga:targetHolon <urn:h:none> .
        """

    def test_the_shipped_shapes_validate_an_interior_without_raising(self):
        ds = HolonicDataset(RdflibBackend())
        ds.add_holon("urn:holon:reg", "Registry")
        ds.add_interior("urn:holon:reg", self.INTERIOR)
        ds.add_boundary(
            "urn:holon:reg",
            (Path(__file__).parent.parent / "ontology" / "cga-shapes.ttl").read_text(
                encoding="utf-8"
            ),
        )
        result = ds.validate_membrane("urn:holon:reg")
        assert result.focus_node_counts["urn:holonic:ontology:ArchivedHolonShape"] == 1
        found = {(v.focus_node, v.message) for v in result.shape_violations}
        assert ("urn:h:a", "Archived holon should declare its successor(s).") in found
        assert ("urn:h:a", "memberOf target is not a holon in the holarchy.") in found
        assert ("urn:p:1", "Portal target holon does not exist in the holarchy.") in found


class TestPortalSubtypeShapeSemantics:
    """SHACL shapes enforce the per-subtype constructQuery semantics:

    - TransformPortal MUST have exactly one constructQuery
    - IconPortal MUST NOT have a constructQuery (warning)
    - SealedPortal MUST NOT have a constructQuery (warning)
    """

    def _validate_registry(self, ds):
        import pyshacl

        registry = ds.backend.get_graph(ds.registry_iri)
        shapes = ds.backend.get_graph(CGA_SHAPES_GRAPH)
        conforms, _report_graph, report_text = pyshacl.validate(
            registry,
            shacl_graph=shapes,
            allow_infos=True,
        )
        return conforms, report_text

    def test_transform_portal_without_query_fails_validation(self, loaded_ds):
        """TransformPortal without cga:constructQuery triggers a violation."""
        loaded_ds.add_holon("urn:holon:a", "A")
        loaded_ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .")
        loaded_ds.add_holon("urn:holon:b", "B")
        loaded_ds.add_interior("urn:holon:b", "<urn:y> a <urn:T> .")
        # Transform portal with no query -- violates TransformPortalShape
        loaded_ds.add_portal(
            "urn:portal:incomplete",
            source_iri="urn:holon:a",
            target_iri="urn:holon:b",
            construct_query=None,  # missing query on a TransformPortal
            portal_type="cga:TransformPortal",
        )
        conforms, report = self._validate_registry(loaded_ds)
        assert not conforms
        assert "TransformPortal must have exactly one constructQuery" in report

    def test_sealed_portal_with_query_fails_validation(self, loaded_ds):
        """SealedPortal carrying a constructQuery triggers a warning."""
        loaded_ds.add_holon("urn:holon:a", "A")
        loaded_ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .")
        loaded_ds.add_holon("urn:holon:b", "B")
        loaded_ds.add_interior("urn:holon:b", "<urn:y> a <urn:T> .")
        loaded_ds.add_portal(
            "urn:portal:sealed-with-query",
            source_iri="urn:holon:a",
            target_iri="urn:holon:b",
            construct_query="CONSTRUCT { ?s ?p ?o } WHERE { GRAPH ?g { ?s ?p ?o } }",
            portal_type="cga:SealedPortal",
        )
        conforms, report = self._validate_registry(loaded_ds)
        assert not conforms
        assert "SealedPortal should not carry a constructQuery" in report

    def test_icon_portal_with_query_fails_validation(self, loaded_ds):
        """IconPortal carrying a constructQuery triggers a warning."""
        loaded_ds.add_holon("urn:holon:a", "A")
        loaded_ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .")
        loaded_ds.add_holon("urn:holon:b", "B")
        loaded_ds.add_interior("urn:holon:b", "<urn:y> a <urn:T> .")
        loaded_ds.add_portal(
            "urn:portal:icon-with-query",
            source_iri="urn:holon:a",
            target_iri="urn:holon:b",
            construct_query="CONSTRUCT { ?s ?p ?o } WHERE { GRAPH ?g { ?s ?p ?o } }",
            portal_type="cga:IconPortal",
        )
        conforms, report = self._validate_registry(loaded_ds)
        assert not conforms
        assert "IconPortal should not carry a constructQuery" in report

    def test_sealed_portal_without_query_passes_validation(self, loaded_ds):
        """Sealed portal without a query conforms to its shape."""
        loaded_ds.add_holon("urn:holon:a", "A")
        loaded_ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .")
        loaded_ds.add_holon("urn:holon:b", "B")
        loaded_ds.add_interior("urn:holon:b", "<urn:y> a <urn:T> .")
        loaded_ds.add_portal(
            "urn:portal:sealed-ok",
            source_iri="urn:holon:a",
            target_iri="urn:holon:b",
            portal_type="cga:SealedPortal",
        )
        conforms, _ = self._validate_registry(loaded_ds)
        assert conforms

    def test_icon_portal_without_query_passes_validation(self, loaded_ds):
        """Icon portal without a query conforms to its shape."""
        loaded_ds.add_holon("urn:holon:a", "A")
        loaded_ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .")
        loaded_ds.add_holon("urn:holon:b", "B")
        loaded_ds.add_interior("urn:holon:b", "<urn:y> a <urn:T> .")
        loaded_ds.add_portal(
            "urn:portal:icon-ok",
            source_iri="urn:holon:a",
            target_iri="urn:holon:b",
            portal_type="cga:IconPortal",
        )
        conforms, _ = self._validate_registry(loaded_ds)
        assert conforms


class TestDerivationVocabulary:
    """R5.3 -- ``cga:derivedFrom`` is reserved, and distinct from PROV.

    The requirement is a reservation: ``cga:derivedFrom`` carries persistent
    holon-to-holon structural dependency, ``prov:wasDerivedFrom`` carries
    activity-produced graph-to-graph derivation, and neither replaces the
    other. What is asserted here is that the vocabulary says so -- that the
    term exists, is typed, is scoped Holon-to-Holon, and is not conflated
    with the PROV property by a subproperty axiom or an equivalence.
    """

    CGA_DERIVED = "urn:holonic:ontology:derivedFrom"
    PROV_DERIVED = "http://www.w3.org/ns/prov#wasDerivedFrom"

    def test_cga_derived_from_is_declared_holon_to_holon(self, loaded_ds):
        assert loaded_ds.backend.ask(f"""
            ASK {{
                GRAPH <{CGA_GRAPH}> {{
                    <{self.CGA_DERIVED}>
                        a <http://www.w3.org/2002/07/owl#ObjectProperty> ;
                        <http://www.w3.org/2000/01/rdf-schema#domain>
                            <urn:holonic:ontology:Holon> ;
                        <http://www.w3.org/2000/01/rdf-schema#range>
                            <urn:holonic:ontology:Holon> .
                }}
            }}
        """), "cga:derivedFrom must be an ObjectProperty scoped Holon -> Holon"

    def test_cga_derived_from_is_not_conflated_with_prov(self, loaded_ds):
        """The two properties coexist; neither is defined in terms of the other.

        A ``rdfs:subPropertyOf`` or ``owl:equivalentProperty`` axiom between
        them would collapse the distinction the requirement exists to draw --
        a reasoner would then infer structural dependency from every
        traversal, which is precisely the claim R5.2 and R5.3 keep apart.
        """
        assert not loaded_ds.backend.ask(f"""
            ASK {{
                GRAPH <{CGA_GRAPH}> {{
                    {{ <{self.CGA_DERIVED}>
                        <http://www.w3.org/2000/01/rdf-schema#subPropertyOf>
                        <{self.PROV_DERIVED}> }}
                    UNION
                    {{ <{self.CGA_DERIVED}>
                        <http://www.w3.org/2002/07/owl#equivalentProperty>
                        <{self.PROV_DERIVED}> }}
                    UNION
                    {{ <{self.PROV_DERIVED}>
                        <http://www.w3.org/2000/01/rdf-schema#subPropertyOf>
                        <{self.CGA_DERIVED}> }}
                }}
            }}
        """), "cga:derivedFrom and prov:wasDerivedFrom must stay distinct"


class TestSplitMergeActivities:
    """R5.4 -- ``HolonSplit`` and ``HolonMerge`` are PROV activities."""

    PROV_ACTIVITY = "http://www.w3.org/ns/prov#Activity"
    SUBCLASS_OF = "http://www.w3.org/2000/01/rdf-schema#subClassOf"

    @pytest.mark.parametrize("cls", ["HolonSplit", "HolonMerge"])
    def test_subclasses_prov_activity(self, loaded_ds, cls):
        assert loaded_ds.backend.ask(f"""
            ASK {{
                GRAPH <{CGA_GRAPH}> {{
                    <urn:holonic:ontology:{cls}>
                        a <http://www.w3.org/2002/07/owl#Class> ;
                        <{self.SUBCLASS_OF}>+ <{self.PROV_ACTIVITY}> .
                }}
            }}
        """), f"cga:{cls} must reach prov:Activity through rdfs:subClassOf"

    @pytest.mark.parametrize("cls", ["HolonSplit", "HolonMerge"])
    def test_instance_carries_used_and_generated(self, loaded_ds, cls):
        """An instance's type chain reaches prov:Activity and it declares both
        ``prov:used`` and ``prov:generated``.

        Asserted against a real instance rather than the class declaration:
        the requirement is about what a split or merge record looks like, and
        a class that subclasses Activity while nothing ever carries the two
        properties would satisfy the schema and none of the intent.
        """
        loaded_ds.add_holon("urn:holon:src", "Source")
        loaded_ds.add_holon("urn:holon:dst", "Result")
        activity = f"urn:activity:{cls.lower()}-1"
        loaded_ds.backend.parse_into(
            CGA_GRAPH,
            f"""
            @prefix prov: <http://www.w3.org/ns/prov#> .
            <{activity}> a <urn:holonic:ontology:{cls}> ;
                prov:used <urn:holon:src> ;
                prov:generated <urn:holon:dst> .
            """,
        )
        assert loaded_ds.backend.ask(f"""
            ASK {{
                GRAPH <{CGA_GRAPH}> {{
                    <{activity}> a ?cls ;
                        <http://www.w3.org/ns/prov#used> ?used ;
                        <http://www.w3.org/ns/prov#generated> ?generated .
                    ?cls <{self.SUBCLASS_OF}>+ <{self.PROV_ACTIVITY}> .
                }}
            }}
        """), f"a cga:{cls} instance must resolve to prov:Activity and declare used/generated"


class TestGraphMetadataVocabulary:
    """R9.2 -- the graph-level metadata vocabulary is declared.

    ``cga:refreshedAt`` is checked for range only. It deliberately declares no
    ``rdfs:domain`` because it applies to both LayerGraph and
    ClassInstanceCount, and ``rdfs:domain`` is an inference rule rather than a
    constraint -- naming one would make a reasoner conclude every refreshed
    inventory record is a layer graph. R9.2's acceptance criterion asks for
    "appropriate" domain and range, and for this term the appropriate domain
    is none.
    """

    OWL = "http://www.w3.org/2002/07/owl#"
    RDFS = "http://www.w3.org/2000/01/rdf-schema#"
    XSD = "http://www.w3.org/2001/XMLSchema#"

    def test_class_instance_count_is_declared(self, loaded_ds):
        assert loaded_ds.backend.ask(f"""
            ASK {{
                GRAPH <{CGA_GRAPH}> {{
                    <urn:holonic:ontology:ClassInstanceCount> a <{self.OWL}Class> .
                }}
            }}
        """), "cga:ClassInstanceCount must be declared"

    @pytest.mark.parametrize(
        "term,kind,domain,rng",
        [
            ("tripleCount", "DatatypeProperty", "LayerGraph", f"{XSD}integer"),
            ("lastModified", "DatatypeProperty", "LayerGraph", f"{XSD}dateTime"),
            ("refreshedAt", "DatatypeProperty", None, f"{XSD}dateTime"),
            ("inGraph", "ObjectProperty", "ClassInstanceCount", "urn:holonic:ontology:LayerGraph"),
            ("class", "ObjectProperty", "ClassInstanceCount", f"{RDFS}Class"),
            ("count", "DatatypeProperty", "ClassInstanceCount", f"{XSD}integer"),
            ("holonLastModified", "DatatypeProperty", "Holon", f"{XSD}dateTime"),
        ],
    )
    def test_metadata_property_declared_with_range(self, loaded_ds, term, kind, domain, rng):
        assert loaded_ds.backend.ask(f"""
            ASK {{
                GRAPH <{CGA_GRAPH}> {{
                    <urn:holonic:ontology:{term}>
                        a <{self.OWL}{kind}> ;
                        <{self.RDFS}range> <{rng}> .
                }}
            }}
        """), f"cga:{term} must be an owl:{kind} with rdfs:range <{rng}>"

        if domain is None:
            return
        assert loaded_ds.backend.ask(f"""
            ASK {{
                GRAPH <{CGA_GRAPH}> {{
                    <urn:holonic:ontology:{term}>
                        <{self.RDFS}domain> <urn:holonic:ontology:{domain}> .
                }}
            }}
        """), f"cga:{term} must declare rdfs:domain cga:{domain}"


class TestServesCapabilityShape:
    """``cga:ServesCapabilityShape`` checks the range of ``cga:servesCapability`` (holonic#57)."""

    def _registry_report(self, ds, extra_ttl):
        import pyshacl

        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_portal(
            "urn:portal:p",
            source_iri="urn:holon:a",
            target_iri="urn:holon:b",
            portal_type="cga:IconPortal",
        )
        ds.backend.parse_into(
            ds.registry_iri,
            "@prefix cga: <urn:holonic:ontology:> .\n"
            "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n" + extra_ttl,
            "turtle",
        )
        conforms, _graph, text = pyshacl.validate(
            ds.backend.get_graph(ds.registry_iri),
            shacl_graph=ds.backend.get_graph(CGA_SHAPES_GRAPH),
            allow_infos=True,
            allow_warnings=True,
        )
        return conforms, text

    def test_capability_iri_typed_capability_conforms(self, loaded_ds):
        conforms, text = self._registry_report(
            loaded_ds,
            "<urn:portal:p> cga:servesCapability <urn:cap:x> .\n"
            '<urn:cap:x> a cga:Capability ; rdfs:label "X" .',
        )
        assert conforms, text
        assert "servesCapability" not in text

    def test_literal_capability_is_a_violation(self, loaded_ds):
        conforms, text = self._registry_report(
            loaded_ds, '<urn:portal:p> cga:servesCapability "urn:cap:x" .'
        )
        assert not conforms
        assert "servesCapability must name a capability by IRI" in text

    def test_untyped_capability_is_a_warning(self, loaded_ds):
        conforms, text = self._registry_report(
            loaded_ds, "<urn:portal:p> cga:servesCapability <urn:cap:x> ."
        )
        assert conforms
        assert "servesCapability should name a node typed cga:Capability" in text

    def test_ontology_declares_the_range(self, loaded_ds):
        assert loaded_ds.backend.ask(f"""
            PREFIX cga: <urn:holonic:ontology:>
            PREFIX owl: <http://www.w3.org/2002/07/owl#>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
            ASK {{ GRAPH <{CGA_GRAPH}> {{
                cga:servesCapability a owl:ObjectProperty ;
                    rdfs:domain cga:TraversalSpecification ;
                    rdfs:range cga:Capability .
            }} }}
        """)


class TestPortalTemplateShape:
    """``cga:PortalTemplateShape`` fires on templates as the library writes them (holonic#60)."""

    QUERY = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"

    MESSAGE = "PortalTemplate sourceLayer must be at most one of"

    SUBCLASS_MESSAGE = (
        "PortalTemplate must not be typed a subclass of cga:SealedPortal or cga:IconPortal"
    )

    SUBCLASS_AXIOMS = {
        "direct": "<urn:ext:Kind> rdfs:subClassOf cga:{superclass} .",
        "two-level": "<urn:ext:Kind> rdfs:subClassOf <urn:ext:Middle> . "
        "<urn:ext:Middle> rdfs:subClassOf cga:{superclass} .",
    }

    def _registry_report(self, ds):
        import pyshacl

        return pyshacl.validate(
            ds.backend.get_graph(ds.registry_iri),
            shacl_graph=ds.backend.get_graph(CGA_SHAPES_GRAPH),
            allow_infos=True,
            allow_warnings=True,
        )

    def _add_template(self, ds, extra_ttl=None):
        ds.add_holon("urn:holon:src", "Source")
        ds.add_holon("urn:holon:offer", "Offering holon")
        ds.add_portal_template(
            "urn:template:t",
            "urn:holon:offer",
            "urn:holon:src",
            self.QUERY,
            extra_ttl=extra_ttl,
        )

    def test_template_from_add_portal_template_conforms(self, loaded_ds):
        self._add_template(loaded_ds)
        conforms, _graph, text = self._registry_report(loaded_ds)
        assert conforms, text
        assert "PortalTemplate" not in text

    def test_template_with_a_target_is_a_violation(self, loaded_ds):
        self._add_template(
            loaded_ds, extra_ttl="<urn:template:t> cga:targetHolon <urn:holon:src> ."
        )
        conforms, report, text = self._registry_report(loaded_ds)
        assert not conforms
        assert "PortalTemplate must not have a targetHolon" in text
        assert (None, SH.focusNode, URIRef("urn:template:t")) in report

    def test_template_without_query_or_with_two_sources_is_a_violation(self, loaded_ds):
        loaded_ds.backend.parse_into(
            loaded_ds.registry_iri,
            "@prefix cga: <urn:holonic:ontology:> .\n"
            "<urn:template:bad> a cga:PortalTemplate ;\n"
            "    cga:sourceHolon <urn:holon:a> , <urn:holon:b> .\n",
            "turtle",
        )
        conforms, _graph, text = self._registry_report(loaded_ds)
        assert not conforms
        assert "PortalTemplate must have exactly one constructQuery" in text
        assert "PortalTemplate must have exactly one sourceHolon" in text

    @pytest.mark.parametrize(
        "source_layer", [None, "cga:ProjectionRole", "cga:InteriorRole", "cga:DatasetRole"]
    )
    def test_template_with_a_documented_source_layer_conforms(self, loaded_ds, source_layer):
        loaded_ds.add_holon("urn:holon:src", "Source")
        loaded_ds.add_holon("urn:holon:offer", "Offering holon")
        loaded_ds.add_portal_template(
            "urn:template:t",
            "urn:holon:offer",
            "urn:holon:src",
            self.QUERY,
            source_layer=source_layer,
        )
        conforms, _graph, text = self._registry_report(loaded_ds)
        assert conforms, text
        assert "PortalTemplate" not in text

    @pytest.mark.parametrize(
        "source_layers,component",
        [
            ('"InteriorRole"', SH.NodeKindConstraintComponent),
            ("cga:ContextRole", SH.InConstraintComponent),
            ("<urn:x:NotALayer>", SH.InConstraintComponent),
            ("cga:InteriorRole , cga:DatasetRole", SH.MaxCountConstraintComponent),
        ],
    )
    def test_template_source_layer_outside_the_documented_values_is_a_violation(
        self, loaded_ds, source_layers, component
    ):
        self._add_template(
            loaded_ds, extra_ttl=f"<urn:template:t> cga:sourceLayer {source_layers} ."
        )
        conforms, report, text = self._registry_report(loaded_ds)
        assert not conforms
        assert self.MESSAGE in text
        results = set(report.subjects(SH.sourceConstraintComponent, component))
        assert results
        for result in results:
            assert report.value(result, SH.focusNode) == URIRef("urn:template:t")
            assert report.value(result, SH.resultSeverity) == SH.Violation

    def test_portal_shape_does_not_fire_on_a_template(self, loaded_ds):
        self._add_template(loaded_ds)
        _conforms, _graph, text = self._registry_report(loaded_ds)
        assert "Portal must have exactly one targetHolon" not in text

    def _violations_on_template(self, report, component):
        results = set(report.subjects(SH.sourceConstraintComponent, component))
        return {
            result
            for result in results
            if report.value(result, SH.focusNode) == URIRef("urn:template:t")
            and report.value(result, SH.resultSeverity) == SH.Violation
        }

    def test_template_with_two_queries_is_a_violation(self, loaded_ds):
        second = "CONSTRUCT { ?s a ?o } WHERE { ?s a ?o }"
        self._add_template(loaded_ds, extra_ttl=f'<urn:template:t> cga:constructQuery "{second}" .')
        conforms, report, text = self._registry_report(loaded_ds)
        assert not conforms
        assert "PortalTemplate must have exactly one constructQuery" in text
        assert self._violations_on_template(report, SH.MaxCountConstraintComponent)

    @pytest.mark.parametrize(
        "portal_type", ["Portal", "TransformPortal", "IconPortal", "SealedPortal"]
    )
    def test_template_typed_a_portal_is_a_violation(self, loaded_ds, portal_type):
        self._add_template(loaded_ds, extra_ttl=f"<urn:template:t> a cga:{portal_type} .")
        conforms, report, text = self._registry_report(loaded_ds)
        assert not conforms
        assert "PortalTemplate must not be typed a portal" in text
        assert self._violations_on_template(report, SH.NotConstraintComponent)

    def _add_template_of_a_subclass(self, ds, superclass, chain):
        axioms = self.SUBCLASS_AXIOMS[chain].format(superclass=superclass)
        self._add_template(ds, extra_ttl=f"<urn:template:t> a <urn:ext:Kind> . {axioms}")

    def _template_shape_results(self, ds, report):
        """Return the results of ``cga:PortalTemplateShape``'s properties on the template."""
        properties = set(
            ds.backend.get_graph(CGA_SHAPES_GRAPH).objects(
                URIRef("urn:holonic:ontology:PortalTemplateShape"), SH.property
            )
        )
        assert properties
        return {
            result
            for result in report.subjects(SH.focusNode, URIRef("urn:template:t"))
            if report.value(result, SH.sourceShape) in properties
        }

    @pytest.mark.parametrize("chain", SUBCLASS_AXIOMS)
    @pytest.mark.parametrize("superclass", ["SealedPortal", "IconPortal"])
    def test_template_typed_a_refused_subclass_is_a_violation(self, loaded_ds, superclass, chain):
        self._add_template_of_a_subclass(loaded_ds, superclass, chain)
        conforms, report, text = self._registry_report(loaded_ds)
        assert not conforms
        assert self.SUBCLASS_MESSAGE in text
        results = self._template_shape_results(loaded_ds, report)
        assert results
        assert results <= self._violations_on_template(report, SH.NotConstraintComponent)

    @pytest.mark.parametrize("chain", SUBCLASS_AXIOMS)
    @pytest.mark.parametrize("superclass", ["Portal", "TransformPortal"])
    def test_template_typed_a_traversable_portal_subclass_is_not_reported(
        self, loaded_ds, superclass, chain
    ):
        self._add_template_of_a_subclass(loaded_ds, superclass, chain)
        _conforms, report, _text = self._registry_report(loaded_ds)
        assert self._template_shape_results(loaded_ds, report) == set()

    def test_sealed_subclass_axiom_outside_the_validated_graph_is_not_read(self, loaded_ds):
        self._add_template(loaded_ds, extra_ttl="<urn:template:t> a <urn:ext:Locked> .")
        loaded_ds.backend.parse_into(
            "urn:graph:ext-ontology",
            "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
            "<urn:ext:Locked> rdfs:subClassOf <urn:holonic:ontology:SealedPortal> .\n",
            "turtle",
        )
        conforms, _report, text = self._registry_report(loaded_ds)
        assert conforms, text

    @pytest.mark.parametrize("portal_type", ["SealedPortal", "IconPortal"])
    def test_template_typed_a_refused_class_is_reported_once(self, loaded_ds, portal_type):
        self._add_template(loaded_ds, extra_ttl=f"<urn:template:t> a cga:{portal_type} .")
        _conforms, report, text = self._registry_report(loaded_ds)
        assert "PortalTemplate must not be typed a portal" in text
        assert self.SUBCLASS_MESSAGE not in text
        assert len(self._violations_on_template(report, SH.NotConstraintComponent)) == 1

    @pytest.mark.parametrize(
        "value",
        [
            '"urn:template:t"',
            "<urn:template:missing>",
            "[ a <urn:holonic:ontology:PortalTemplate> ]",
        ],
    )
    def test_offering_a_non_template_is_a_violation(self, loaded_ds, value):
        self._add_template(loaded_ds)
        loaded_ds.backend.parse_into(
            loaded_ds.registry_iri,
            f"<urn:holon:offer> <urn:holonic:ontology:offersTemplate> {value} .",
            "turtle",
        )
        conforms, report, text = self._registry_report(loaded_ds)
        assert not conforms
        assert "offersTemplate must name a node typed cga:PortalTemplate" in text
        results = set(report.subjects(SH.focusNode, URIRef("urn:holon:offer")))
        assert {report.value(r, SH.resultSeverity) for r in results} == {SH.Violation}

    def test_template_whose_source_is_not_a_holon_is_a_violation(self, loaded_ds):
        loaded_ds.add_holon("urn:holon:offer", "Offering holon")
        loaded_ds.add_portal_template(
            "urn:template:t", "urn:holon:offer", "urn:holon:missing", self.QUERY
        )
        conforms, report, text = self._registry_report(loaded_ds)
        assert not conforms
        assert "source holon does not exist in the holarchy" in text
        assert self._violations_on_template(report, SH.SPARQLConstraintComponent)


XSD_BOOLEAN = "http://www.w3.org/2001/XMLSchema#boolean"


class TestIsTraversableShape:
    """``cga:isTraversable`` takes an ``xsd:boolean`` (holonic#71)."""

    MESSAGE = "isTraversable must be an xsd:boolean"

    def _registry_report(self, ds, value, *, through_add_portal):
        """Validate the registry after ``cga:isTraversable value`` is stated for a portal.

        ``add_portal`` refuses a value that is not an ``xsd:boolean``, so
        ``through_add_portal`` False writes the statement around it.
        """
        import pyshacl

        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        statement = f"<urn:portal:p> <urn:holonic:ontology:isTraversable> {value} ."
        ds.add_portal(
            "urn:portal:p",
            source_iri="urn:holon:a",
            target_iri="urn:holon:b",
            construct_query="CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
            extra_ttl=statement if through_add_portal else None,
        )
        if not through_add_portal:
            ds.backend.parse_into(ds.registry_iri, statement, "turtle")
        return pyshacl.validate(
            ds.backend.get_graph(ds.registry_iri),
            shacl_graph=ds.backend.get_graph(CGA_SHAPES_GRAPH),
            allow_infos=True,
            allow_warnings=True,
        )

    @pytest.mark.parametrize("value", ["true", "false", f'"0"^^<{XSD_BOOLEAN}>'])
    def test_boolean_conforms(self, loaded_ds, value):
        conforms, _graph, text = self._registry_report(loaded_ds, value, through_add_portal=True)
        assert conforms, text
        assert self.MESSAGE not in text

    @pytest.mark.parametrize("value", ['"false"', "0", f'"no"^^<{XSD_BOOLEAN}>'])
    def test_non_boolean_is_a_violation(self, loaded_ds, value):
        conforms, report, text = self._registry_report(loaded_ds, value, through_add_portal=False)
        assert not conforms
        assert self.MESSAGE in text
        results = set(report.subjects(SH.sourceConstraintComponent, SH.DatatypeConstraintComponent))
        assert results
        for result in results:
            assert report.value(result, SH.focusNode) == URIRef("urn:portal:p")
            assert report.value(result, SH.resultSeverity) == SH.Violation


class TestTraversalSpecificationVocabulary:
    """Portals and templates share a superclass and its properties (holonic#60)."""

    @pytest.mark.parametrize(
        "subject,predicate,obj",
        [
            ("TraversalSpecification", "subClassOf", "http://www.w3.org/ns/prov#Plan"),
            ("Portal", "subClassOf", "urn:holonic:ontology:TraversalSpecification"),
            ("PortalTemplate", "subClassOf", "urn:holonic:ontology:TraversalSpecification"),
            ("sourceHolon", "domain", "urn:holonic:ontology:TraversalSpecification"),
            ("sourceLayer", "domain", "urn:holonic:ontology:TraversalSpecification"),
            ("servesCapability", "domain", "urn:holonic:ontology:TraversalSpecification"),
            ("isTraversable", "domain", "urn:holonic:ontology:TraversalSpecification"),
            ("offersTemplate", "domain", "urn:holonic:ontology:Holon"),
            ("offersTemplate", "range", "urn:holonic:ontology:PortalTemplate"),
        ],
    )
    def test_axiom(self, loaded_ds, subject, predicate, obj):
        assert loaded_ds.backend.ask(f"""
            ASK {{ GRAPH <{CGA_GRAPH}> {{
                <urn:holonic:ontology:{subject}>
                    <http://www.w3.org/2000/01/rdf-schema#{predicate}> <{obj}> .
            }} }}
        """)

    def test_portal_and_template_are_disjoint(self, loaded_ds):
        assert loaded_ds.backend.ask(f"""
            ASK {{ GRAPH <{CGA_GRAPH}> {{
                <urn:holonic:ontology:Portal>
                    <http://www.w3.org/2002/07/owl#disjointWith>
                    <urn:holonic:ontology:PortalTemplate> .
            }} }}
        """)

    def test_template_is_not_a_portal(self, loaded_ds):
        assert not loaded_ds.backend.ask(f"""
            ASK {{ GRAPH <{CGA_GRAPH}> {{
                <urn:holonic:ontology:PortalTemplate>
                    <http://www.w3.org/2000/01/rdf-schema#subClassOf>
                    <urn:holonic:ontology:Portal> .
            }} }}
        """)

    def test_construct_query_domain_covers_specifications_and_pipeline_steps(self, loaded_ds):
        assert loaded_ds.backend.ask(f"""
            PREFIX cga: <urn:holonic:ontology:>
            PREFIX owl: <http://www.w3.org/2002/07/owl#>
            PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
            ASK {{ GRAPH <{CGA_GRAPH}> {{
                cga:constructQuery rdfs:domain ?union .
                ?union owl:unionOf ?list .
                ?list rdf:rest*/rdf:first cga:TraversalSpecification .
                ?list rdf:rest*/rdf:first cga:ProjectionPipelineStep .
            }} }}
        """)
