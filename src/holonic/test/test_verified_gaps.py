"""Tests for desired behavior that holonic v0.5.0 does not yet provide.

Every test in this file FAILS under v0.5.0. Each describes the correct
behavior that a fix should produce. Once the fix lands, the test becomes
a regression guard.

Each test class corresponds to a numbered finding in the companion
report ``holonic_feature_recommendations_verified.md``.

Run:  pytest test_verified_gaps.py -v --tb=short
Expected:  ALL tests FAIL
"""

import pytest
from rdflib import RDF, Graph, URIRef

from holonic import (
    HolonicDataset,
    MembraneBreachError,
    MembraneHealth,
    MembraneResult,
    ProjectionPipeline,
    ProjectionPipelineSpec,
    ProjectionPipelineStep,
    RdflibBackend,
)

# ══════════════════════════════════════════════════════════
# Local fixtures
# ══════════════════════════════════════════════════════════


@pytest.fixture
def ds():
    return HolonicDataset(RdflibBackend())


@pytest.fixture
def ds_with_holons(ds):
    ds.add_holon("urn:holon:source", "Source Holon")
    ds.add_interior(
        "urn:holon:source",
        """
        @prefix src: <urn:src:> .
        <urn:data:001> a src:Record ; src:name "Alpha" ; src:value 42 .
        <urn:data:002> a src:Record ; src:name "Beta"  ; src:value 99 .
    """,
    )
    ds.add_holon("urn:holon:target", "Target Holon")
    ds.add_boundary(
        "urn:holon:target",
        """
        @prefix tgt: <urn:tgt:> .
        <urn:shapes:ItemShape> a sh:NodeShape ;
            sh:targetClass tgt:Item ;
            sh:property [
                sh:path tgt:label ; sh:minCount 1 ;
                sh:datatype xsd:string ; sh:severity sh:Violation
            ] ;
            sh:property [
                sh:path tgt:amount ; sh:minCount 1 ;
                sh:datatype xsd:integer ; sh:severity sh:Violation
            ] .
    """,
    )
    ds.add_portal(
        "urn:portal:src-to-tgt",
        "urn:holon:source",
        "urn:holon:target",
        """
        PREFIX src: <urn:src:> PREFIX tgt: <urn:tgt:>
        CONSTRUCT { ?s a tgt:Item ; tgt:label ?name ; tgt:amount ?val . }
        WHERE     { ?s a src:Record ; src:name ?name ; src:value ?val . }
        """,
        label="Source -> Target",
    )
    return ds


@pytest.fixture
def ds_three_hop(ds):
    ds.add_holon("urn:holon:a", "Holon A")
    ds.add_interior(
        "urn:holon:a",
        """
        @prefix va: <urn:vocab-a:> .
        <urn:entity:1> a va:Widget ; va:label "One" ; va:score 10 .
        <urn:entity:2> a va:Widget ; va:label "Two" ; va:score 20 .
    """,
    )
    ds.add_holon("urn:holon:b", "Holon B")
    ds.add_boundary(
        "urn:holon:b",
        """
        @prefix vb: <urn:vocab-b:> .
        <urn:shapes:GadgetShape> a sh:NodeShape ;
            sh:targetClass vb:Gadget ;
            sh:property [ sh:path vb:name ; sh:minCount 1 ; sh:severity sh:Violation ] .
    """,
    )
    ds.add_holon("urn:holon:c", "Holon C")
    ds.add_boundary(
        "urn:holon:c",
        """
        @prefix vc: <urn:vocab-c:> .
        <urn:shapes:ThingShape> a sh:NodeShape ;
            sh:targetClass vc:Thing ;
            sh:property [ sh:path vc:title ; sh:minCount 1 ; sh:severity sh:Violation ] .
    """,
    )
    ds.add_portal(
        "urn:portal:a-to-b",
        "urn:holon:a",
        "urn:holon:b",
        (
            "PREFIX va: <urn:vocab-a:> PREFIX vb: <urn:vocab-b:> "
            "CONSTRUCT { ?s a vb:Gadget ; vb:name ?l ; vb:rating ?sc . } "
            "WHERE { ?s a va:Widget ; va:label ?l ; va:score ?sc . }"
        ),
        label="A -> B",
    )
    ds.add_portal(
        "urn:portal:b-to-c",
        "urn:holon:b",
        "urn:holon:c",
        (
            "PREFIX vb: <urn:vocab-b:> PREFIX vc: <urn:vocab-c:> "
            "CONSTRUCT { ?s a vc:Thing ; vc:title ?nm . } "
            "WHERE { ?s a vb:Gadget ; vb:name ?nm . }"
        ),
        label="B -> C",
    )
    return ds


@pytest.fixture
def ds_with_projection(ds):
    ds.add_holon("urn:holon:hr", "HR Records")
    ds.add_interior(
        "urn:holon:hr",
        """
        @prefix ex: <urn:ex:> .
        <urn:person:alice> a ex:Employee ;
            ex:name "Alice" ; ex:email "alice@example.com" ;
            ex:ssn "123-45-6789" ; ex:salary 120000 .
    """,
    )
    ds.add_projection(
        "urn:holon:hr",
        """
        @prefix ex: <urn:ex:> .
        <urn:person:alice> a ex:Employee ;
            ex:name "Alice" ; ex:email "alice@example.com" .
    """,
        graph_iri="urn:holon:hr/projection/public",
    )
    ds.add_holon("urn:holon:directory", "Directory")
    ds.add_portal(
        "urn:portal:hr-to-dir",
        "urn:holon:hr",
        "urn:holon:directory",
        "PREFIX ex: <urn:ex:> "
        "CONSTRUCT { ?s a ex:Employee ; ?p ?o . } "
        "WHERE { ?s a ex:Employee ; ?p ?o . }",
        label="HR -> Directory",
    )
    return ds


# ══════════════════════════════════════════════════════════
# [1.1] traverse() should register injected interior
# ══════════════════════════════════════════════════════════


class TestTraverseInteriorRegistration:
    def test_injected_graph_is_registered_as_interior(self, ds_with_holons):
        ds_with_holons.traverse("urn:holon:source", "urn:holon:target", validate=False)
        from holonic import sparql as Q

        rows = ds_with_holons.backend.query(
            Q.GET_HOLON_INTERIORS.replace("?holon", "<urn:holon:target>")
        )
        assert len(rows) > 0, (
            "traverse() injected triples but did not register the graph "
            "as cga:hasInterior. validate_membrane() cannot see the data."
        )

    def test_validation_after_traversal_sees_injected_data(self, ds_with_holons):
        ds_with_holons.traverse("urn:holon:source", "urn:holon:target", validate=False)
        from holonic import sparql as Q

        rows = ds_with_holons.backend.query(
            Q.GET_HOLON_INTERIORS.replace("?holon", "<urn:holon:target>")
        )
        validated_count = sum(len(ds_with_holons.backend.get_graph(r["graph"])) for r in rows)
        injected_count = len(ds_with_holons.backend.get_graph("urn:holon:target/interior"))
        assert validated_count > 0, (
            f"Validator sees {validated_count} triples but {injected_count} "
            f"were injected. Interior not registered => vacuous INTACT false positive."
        )

    def test_traverse_validate_true_validates_injected_state(self, ds_with_holons):
        _, membrane = ds_with_holons.traverse("urn:holon:source", "urn:holon:target", validate=True)
        from holonic import sparql as Q

        rows = ds_with_holons.backend.query(
            Q.GET_HOLON_INTERIORS.replace("?holon", "<urn:holon:target>")
        )
        validated_count = sum(len(ds_with_holons.backend.get_graph(r["graph"])) for r in rows)
        assert validated_count > 0, (
            f"Membrane reports {membrane.health.value} but validated "
            f"{validated_count} triples (0 = vacuous false positive)."
        )

    def test_traverse_injects_into_registered_interior(self, ds):
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", "<urn:x> a <urn:T> ; <urn:p> 1 .")
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior("urn:holon:tgt", "", graph_iri="urn:holon:tgt/interior/custom")
        ds.add_portal(
            "urn:portal:test",
            "urn:holon:src",
            "urn:holon:tgt",
            (
                "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o . "
                "FILTER(?p != <http://www.w3.org/1999/02/22-rdf-syntax-ns#type>) }"
            ),
        )
        ds.traverse("urn:holon:src", "urn:holon:tgt", validate=False)
        registered = ds.backend.get_graph("urn:holon:tgt/interior/custom")
        assert len(registered) > 0, (
            "Triples should land in the registered interior "
            "'urn:holon:tgt/interior/custom', not the convention-named graph."
        )


# ══════════════════════════════════════════════════════════
# [1.2] traverse_path() -- multi-hop traversal
# ══════════════════════════════════════════════════════════


class TestTraversePath:
    def test_traverse_path_exists(self, ds_three_hop):
        assert hasattr(ds_three_hop, "traverse_path"), (
            "traverse_path() not implemented. find_path() discovers routes "
            "but nothing executes them."
        )

    def test_traverse_path_executes_chain(self, ds_three_hop):
        results = ds_three_hop.traverse_path("urn:holon:a", "urn:holon:c", validate=False)
        assert len(results) == 2
        assert len(results[0][0]) > 0
        assert len(results[1][0]) > 0

    def test_traverse_path_records_provenance_per_hop(self, ds_three_hop):
        ds_three_hop.traverse_path(
            "urn:holon:a", "urn:holon:c", validate=False, agent_iri="urn:agent:test"
        )
        trail = ds_three_hop.collect_audit_trail()
        assert len(trail.traversals) >= 2

    def test_traverse_path_raises_on_no_route(self, ds_three_hop):
        with pytest.raises(ValueError, match="[Nn]o path"):
            ds_three_hop.traverse_path("urn:holon:c", "urn:holon:a")


# ══════════════════════════════════════════════════════════
# [1.3] Portal CONSTRUCT scope
# ══════════════════════════════════════════════════════════


class TestPortalConstructScope:
    def test_portal_construct_does_not_leak_pii(self, ds_with_projection):
        projected = ds_with_projection.traverse_portal("urn:portal:hr-to-dir")
        ttl = projected.serialize(format="ntriples")
        assert "123-45-6789" not in ttl, "SSN leaked through unscoped CONSTRUCT."
        assert "120000" not in ttl, "Salary leaked through unscoped CONSTRUCT."

    def test_portal_supports_source_layer_scoping(self, ds_with_projection):
        ds_with_projection.add_portal(
            "urn:portal:scoped",
            "urn:holon:hr",
            "urn:holon:directory",
            "PREFIX ex: <urn:ex:> "
            "CONSTRUCT { ?s a ex:Employee ; ?p ?o . } "
            "WHERE { ?s a ex:Employee ; ?p ?o . }",
            extra_ttl=(
                "<urn:portal:scoped> "
                "<urn:holonic:ontology:sourceLayer> "
                "<urn:holonic:ontology:ProjectionRole> ."
            ),
        )
        rows = ds_with_projection.backend.query("""
            PREFIX cga: <urn:holonic:ontology:>
            SELECT ?layer WHERE { GRAPH ?g { <urn:portal:scoped> cga:sourceLayer ?layer . } }
        """)
        assert len(rows) > 0, "cga:sourceLayer should be stored on the portal."
        projected = ds_with_projection.traverse_portal("urn:portal:scoped")
        ttl = projected.serialize(format="ntriples")
        assert "123-45-6789" not in ttl, "Scoped portal should not see SSN."

    def test_no_projection_portal_does_not_leak_other_holon_pii(self, ds):
        # S5: a portal whose source has an interior but NO projection must
        # scope to that interior, not the whole dataset. Previously it ran
        # the CONSTRUCT against every graph, so an unrelated holon's PII
        # leaked through a broad WHERE clause.
        ds.add_holon("urn:holon:a", "A")
        ds.add_interior(
            "urn:holon:a",
            '@prefix ex: <urn:ex:> . <urn:person:pub> a ex:Employee ; ex:name "Pub" .',
        )
        ds.add_holon("urn:holon:secret", "Secret")
        ds.add_interior(
            "urn:holon:secret",
            '@prefix ex: <urn:ex:> . <urn:person:spy> a ex:Employee ; ex:ssn "999-99-9999" .',
        )
        ds.add_holon("urn:holon:dir", "Dir")
        ds.add_portal(
            "urn:portal:a-to-dir",
            "urn:holon:a",
            "urn:holon:dir",
            "PREFIX ex: <urn:ex:> CONSTRUCT { ?s ?p ?o } WHERE { ?s a ex:Employee ; ?p ?o }",
        )
        projected = ds.traverse_portal("urn:portal:a-to-dir")
        ttl = projected.serialize(format="ntriples")
        assert "999-99-9999" not in ttl, (
            "Other holon's SSN leaked through an unscoped whole-dataset CONSTRUCT."
        )
        assert "Pub" in ttl, "Source holon's own interior should still be visible."

    def test_source_with_nothing_to_scope_raises(self, ds):
        # Fail-closed: a source with neither projection nor interior must
        # not silently widen to the whole dataset.
        ds.add_holon("urn:holon:empty", "Empty")
        ds.add_holon("urn:holon:dir2", "Dir2")
        ds.add_portal(
            "urn:portal:empty",
            "urn:holon:empty",
            "urn:holon:dir2",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )
        with pytest.raises(ValueError, match="scoped"):
            ds.traverse_portal("urn:portal:empty")

    def test_unscoped_opt_in_allows_whole_dataset(self, ds):
        # The explicit opt-in restores the legacy whole-dataset behaviour.
        ds.add_holon("urn:holon:empty2", "Empty2")
        ds.add_holon("urn:holon:dir3", "Dir3")
        ds.add_interior(
            "urn:holon:dir3",
            "@prefix ex: <urn:ex:> . <urn:o> a ex:Thing .",
        )
        ds.add_portal(
            "urn:portal:opt",
            "urn:holon:empty2",
            "urn:holon:dir3",
            "PREFIX ex: <urn:ex:> CONSTRUCT { ?s ?p ?o } WHERE { ?s a ex:Thing ; ?p ?o }",
        )
        projected = ds.traverse_portal("urn:portal:opt", unscoped_portals_allowed=True)
        assert len(projected) >= 1, "Opt-in should run against the whole dataset."

    # ── Scoping must not change the query model ──────────────
    #
    # S5 narrows *which graphs* a portal CONSTRUCT can see. It must not
    # change *how* the CONSTRUCT is evaluated. Before 0.8.0 portals ran
    # against the whole dataset, so `WHERE { GRAPH ?g { ... } }` was the
    # natural idiom and is what the example notebooks and existing
    # downstream portals use. The first cut of S5 merged the scope into a
    # single rdflib Graph, which raises "requires a dataset (i.e.
    # ConjunctiveGraph)" for any GRAPH clause. Every test above uses a
    # GRAPH-less CONSTRUCT, which is exactly why that regression shipped.

    @pytest.fixture
    def ds_graph_clause_portal(self, ds):
        """Two holons with interiors; a scoped portal whose CONSTRUCT uses GRAPH."""
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior(
            "urn:holon:src",
            '@prefix ex: <urn:ex:> . <urn:person:pub> a ex:Employee ; ex:name "Pub" .',
        )
        ds.add_holon("urn:holon:other", "Other")
        ds.add_interior(
            "urn:holon:other",
            '@prefix ex: <urn:ex:> . <urn:person:spy> a ex:Employee ; ex:name "Spy" .',
        )
        ds.add_holon("urn:holon:dir", "Dir")
        ds.add_portal(
            "urn:portal:graph-clause",
            "urn:holon:src",
            "urn:holon:dir",
            "PREFIX ex: <urn:ex:> "
            "CONSTRUCT { ?s ex:name ?n } "
            "WHERE { GRAPH ?g { ?s a ex:Employee ; ex:name ?n } }",
        )
        return ds

    def test_scoped_portal_supports_graph_clause(self, ds_graph_clause_portal):
        projected = ds_graph_clause_portal.traverse_portal("urn:portal:graph-clause")
        ttl = projected.serialize(format="ntriples")
        assert "Pub" in ttl, (
            "A scoped portal CONSTRUCT using `GRAPH ?g { }` returned nothing. "
            "Scoping narrows which graphs are visible; it must not flatten "
            "them away, which makes any GRAPH clause unevaluable."
        )

    def test_graph_clause_does_not_widen_scope(self, ds_graph_clause_portal):
        # The GRAPH clause must bind only to in-scope graphs -- supporting it
        # must not reintroduce the whole-dataset leak S5 closed.
        projected = ds_graph_clause_portal.traverse_portal("urn:portal:graph-clause")
        ttl = projected.serialize(format="ntriples")
        assert "Spy" not in ttl, (
            "Another holon's interior leaked through `GRAPH ?g`; the scoped "
            "dataset must contain only the source holon's layers."
        )

    def test_scoped_dataset_binds_only_scope_graphs(self, ds_graph_clause_portal):
        # Asserted through SPARQL rather than rdflib's quads()/graphs() API:
        # what `?g` can bind to *is* the security property, and the internal
        # accessors changed shape across the supported rdflib 7.x range.
        # Layer scoping moved onto the TraversalEngine delegate in 0.8.0
        # (AR1/CQ1); it has no facade wrapper because it is internal to
        # portal crossing.
        scoped = ds_graph_clause_portal._traversal._scoped_dataset(["urn:holon:src/interior"])
        rows = scoped.query("SELECT DISTINCT ?g WHERE { GRAPH ?g { ?s ?p ?o } }")
        bound = {str(r[0]) for r in rows}
        assert bound == {"urn:holon:src/interior"}, (
            f"`?g` should bind only to the in-scope layer, got {bound}."
        )

    def test_scoped_dataset_tolerates_unmaterialized_layer(self, ds_graph_clause_portal):
        # A registered-but-empty layer answers 404 on Fuseki. Collecting it
        # must contribute nothing rather than abort the traversal.
        scoped = ds_graph_clause_portal._traversal._scoped_dataset(
            ["urn:holon:src/interior", "urn:holon:src/never-materialized"]
        )
        rows = scoped.query("SELECT DISTINCT ?g WHERE { GRAPH ?g { ?s ?p ?o } }")
        assert {str(r[0]) for r in rows} == {"urn:holon:src/interior"}


# ══════════════════════════════════════════════════════════
# [1.4] Fail-closed traversal
# ══════════════════════════════════════════════════════════


class TestFailClosedTraversal:
    _RAISING_SHAPE = (
        "<urn:shapes:S> a sh:NodeShape ; sh:target [ <urn:p> 1 ] ;"
        " sh:property [ sh:path <urn:p> ; sh:minCount 1 ] ."
    )
    _BREACHED_SHAPE = (
        "<urn:shapes:T> a sh:NodeShape ; sh:targetClass <urn:T> ;"
        " sh:property [ sh:path <urn:r> ; sh:minCount 1 ; sh:severity sh:Violation ] ."
    )

    _SHARED_GRAPH_SHAPE = (
        "<urn:shapes:T> a sh:NodeShape ; sh:targetClass <urn:T> ;"
        " sh:property [ sh:path <urn:r> ; sh:minCount 1 ] ."
    )

    def test_traverse_accepts_fail_on_breach(self, ds_with_holons):
        import inspect

        sig = inspect.signature(ds_with_holons.traverse)
        assert "fail_on_breach" in sig.parameters, "traverse() has no fail_on_breach parameter."

    def test_fail_on_breach_raises_on_compromised(self, ds):
        # SHACL passes bad:Wrong because no shape targets it; the untargeted-
        # type check (R3.7, holonic#50) is what turns the injection into a breach.
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", '<urn:x> a <urn:bad:Wrong> ; <urn:bad:junk> "y" .')
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_boundary(
            "urn:holon:tgt",
            """
            @prefix good: <urn:good:> .
            <urn:shapes:S> a sh:NodeShape ; sh:targetClass good:Required ;
                sh:property [ sh:path good:mandatory ; sh:minCount 1 ; sh:severity sh:Violation ] .
        """,
        )
        ds.add_portal(
            "urn:portal:bad",
            "urn:holon:src",
            "urn:holon:tgt",
            "PREFIX bad: <urn:bad:> "
            "CONSTRUCT { ?s a bad:Wrong ; bad:junk ?o . } "
            "WHERE { ?s a bad:Wrong ; bad:junk ?o . }",
        )
        with pytest.raises(MembraneBreachError):
            ds.traverse("urn:holon:src", "urn:holon:tgt", validate=True, fail_on_breach=True)

    def test_fail_on_breach_rolls_back(self, ds):
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", "<urn:x> a <urn:T> ; <urn:p> 1 .")
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior("urn:holon:tgt", "", graph_iri="urn:holon:tgt/interior")
        ds.add_boundary(
            "urn:holon:tgt",
            """
            @prefix req: <urn:req:> .
            <urn:shapes:S> a sh:NodeShape ; sh:targetClass req:Must ;
                sh:property [ sh:path req:field ; sh:minCount 1 ; sh:severity sh:Violation ] .
        """,
        )
        ds.add_portal(
            "urn:portal:bad",
            "urn:holon:src",
            "urn:holon:tgt",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )
        before = len(ds.backend.get_graph("urn:holon:tgt/interior"))
        try:
            ds.traverse("urn:holon:src", "urn:holon:tgt", validate=True, fail_on_breach=True)
        except MembraneBreachError:
            pass
        after = len(ds.backend.get_graph("urn:holon:tgt/interior"))
        assert after == before, f"Rollback failed. Before: {before}, After: {after}."

    # ── E1: genuine SHACL Violation drives fail-closed (passing) ──
    #
    # The two tests above exercise SPEC OQ11: sh:targetClass reports
    # conformant when the *target class has no instances*, and the
    # untargeted-type check (R3.7) closes that gap. These tests avoid
    # that gap by projecting an actual instance of the targeted class that
    # violates a sh:minCount, so SHACL reports a real Violation -- exercising
    # the advertised restore-and-raise guarantee end to end.

    @staticmethod
    def _setup_breaching_traversal(ds):
        """Source projects a req:Widget instance missing its mandatory serial."""
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior(
            "urn:holon:src",
            "@prefix req: <urn:req:> . <urn:thing:1> a req:Widget .",
        )
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior(
            "urn:holon:tgt",
            '@prefix req: <urn:req:> . <urn:existing> a req:Widget ; req:serial "ok" .',
            graph_iri="urn:holon:tgt/interior",
        )
        ds.add_boundary(
            "urn:holon:tgt",
            """
            @prefix req: <urn:req:> .
            <urn:shapes:Widget> a sh:NodeShape ; sh:targetClass req:Widget ;
                sh:property [ sh:path req:serial ; sh:minCount 1 ; sh:severity sh:Violation ] .
        """,
        )
        # Portal copies req:Widget instances (which lack req:serial) into the
        # target interior -- a genuine minCount violation once injected.
        ds.add_portal(
            "urn:portal:widget",
            "urn:holon:src",
            "urn:holon:tgt",
            "PREFIX req: <urn:req:> CONSTRUCT { ?s a req:Widget . } WHERE { ?s a req:Widget . }",
        )

    def test_fail_on_breach_raises_on_genuine_violation(self, ds):
        self._setup_breaching_traversal(ds)
        with pytest.raises(MembraneBreachError):
            ds.traverse("urn:holon:src", "urn:holon:tgt", validate=True, fail_on_breach=True)

    def test_fail_on_breach_leaves_interior_byte_identical(self, ds):
        self._setup_breaching_traversal(ds)
        before = self.backend_nt(ds, "urn:holon:tgt/interior")
        with pytest.raises(MembraneBreachError):
            ds.traverse("urn:holon:src", "urn:holon:tgt", validate=True, fail_on_breach=True)
        after = self.backend_nt(ds, "urn:holon:tgt/interior")
        assert after == before, "Breach rollback must leave the interior unchanged."

    def test_rollback_preserves_concurrent_write(self, ds):
        # C2: rollback removes only the injected delta, not a triple another
        # writer added to the same interior between snapshot and restore.
        self._setup_breaching_traversal(ds)
        ds.backend.parse_into(
            "urn:holon:tgt/interior",
            '@prefix req: <urn:req:> . <urn:concurrent> a req:Widget ; req:serial "z" .',
            "turtle",
        )
        with pytest.raises(MembraneBreachError):
            ds.traverse("urn:holon:src", "urn:holon:tgt", validate=True, fail_on_breach=True)
        interior = ds.backend.get_graph("urn:holon:tgt/interior")
        assert any(s == URIRef("urn:concurrent") for s, _, _ in interior), (
            "Concurrently-added triple must survive a delta rollback "
            "(a whole-graph put_graph rollback would clobber it)."
        )

    @staticmethod
    def _setup_traversal_whose_validation_raises(ds):
        """Target boundary holds a shape whose ``sh:target`` has no type (holonic#101)."""
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", "<urn:thing:1> a <urn:T> ; <urn:p> 1 .")
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior("urn:holon:tgt", "<urn:existing> <urn:p> 2 .")
        ds.add_boundary(
            "urn:holon:tgt",
            "<urn:shapes:S> a sh:NodeShape ; sh:target [ <urn:p> 1 ] ;"
            " sh:property [ sh:path <urn:p> ; sh:minCount 1 ] .",
        )
        ds.add_portal(
            "urn:portal:all",
            "urn:holon:src",
            "urn:holon:tgt",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )
        ds.add_portal_template(
            "urn:template:all",
            "urn:holon:src",
            "urn:holon:src",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )

    @pytest.mark.parametrize("by", ["portal", "template"])
    def test_fail_on_breach_rolls_back_when_validation_raises(self, ds, by):
        from holonic import ShapeTargetError

        self._setup_traversal_whose_validation_raises(ds)
        before = self.backend_nt(ds, "urn:holon:tgt/interior")
        with pytest.raises(ShapeTargetError):
            if by == "portal":
                ds.traverse("urn:holon:src", "urn:holon:tgt", fail_on_breach=True)
            else:
                ds.traverse_template("urn:template:all", "urn:holon:tgt", fail_on_breach=True)
        assert self.backend_nt(ds, "urn:holon:tgt/interior") == before

    def test_fail_on_breach_rolls_back_when_validation_raises_any_error(self, ds, monkeypatch):
        self._setup_traversal_whose_validation_raises(ds)
        before = self.backend_nt(ds, "urn:holon:tgt/interior")

        def raise_runtime_error(*args, **kwargs):
            raise RuntimeError("validation failed to run")

        monkeypatch.setattr(ds._membrane, "validate_membrane", raise_runtime_error)
        with pytest.raises(RuntimeError, match="validation failed to run"):
            ds.traverse("urn:holon:src", "urn:holon:tgt", fail_on_breach=True)
        assert self.backend_nt(ds, "urn:holon:tgt/interior") == before

    def test_fail_on_breach_rolls_back_when_validation_is_interrupted(self, ds, monkeypatch):
        self._setup_traversal_whose_validation_raises(ds)
        before = self.backend_nt(ds, "urn:holon:tgt/interior")

        def interrupt(*args, **kwargs):
            raise KeyboardInterrupt

        monkeypatch.setattr(ds._membrane, "validate_membrane", interrupt)
        with pytest.raises(KeyboardInterrupt):
            ds.traverse("urn:holon:src", "urn:holon:tgt", fail_on_breach=True)
        assert self.backend_nt(ds, "urn:holon:tgt/interior") == before

    @classmethod
    def _setup_blank_node_traversal(cls, ds, path, target_interior):
        """Source projects ``<urn:thing:1>`` with a blank-node value (holonic#118).

        ``path`` is ``"raise"`` for a boundary whose targets cannot be
        evaluated and ``"breach"`` for one the projection violates.
        """
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", "<urn:thing:1> a <urn:T> ; <urn:q> [ <urn:p> 1 ] .")
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior("urn:holon:tgt", target_interior)
        ds.add_boundary(
            "urn:holon:tgt", cls._RAISING_SHAPE if path == "raise" else cls._BREACHED_SHAPE
        )
        query = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
        ds.add_portal("urn:portal:all", "urn:holon:src", "urn:holon:tgt", query)
        ds.add_portal_template("urn:template:all", "urn:holon:src", "urn:holon:src", query)

    @pytest.mark.parametrize(
        "target_interior",
        [
            "<urn:existing> <urn:p> 2 .",
            "<urn:existing> <urn:p> 2 . <urn:thing:1> <urn:q> [ <urn:p> 1 ] .",
        ],
        ids=["ground", "holding-an-equal-blank-node-subgraph"],
    )
    @pytest.mark.parametrize("by", ["portal", "template"])
    @pytest.mark.parametrize("path", ["raise", "breach"])
    def test_fail_on_breach_writes_no_blank_node_triple_when_validation_fails(
        self, ds, path, by, target_interior
    ):
        from holonic import ShapeTargetError

        self._setup_blank_node_traversal(ds, path, target_interior)
        before = self.backend_nt(ds, "urn:holon:tgt/interior")
        expected = ShapeTargetError if path == "raise" else MembraneBreachError
        with pytest.raises(expected):
            if by == "portal":
                ds.traverse("urn:holon:src", "urn:holon:tgt", fail_on_breach=True)
            else:
                ds.traverse_template("urn:template:all", "urn:holon:tgt", fail_on_breach=True)
        assert self.backend_nt(ds, "urn:holon:tgt/interior") == before

    def test_on_validation_hooks_see_the_interior_before_the_write(self, ds):
        self._setup_blank_node_traversal(ds, "breach", "<urn:existing> <urn:p> 2 .")
        ds.backend.update(
            "PREFIX sh: <http://www.w3.org/ns/shacl#> "
            "DELETE { GRAPH <urn:holon:tgt/boundary> { ?prop sh:path <urn:r> } } "
            "INSERT { GRAPH <urn:holon:tgt/boundary> { ?prop sh:path <urn:q> } } "
            "WHERE { GRAPH <urn:holon:tgt/boundary> { ?prop sh:path <urn:r> } }"
        )
        seen = []
        ds.on_validation(
            lambda holon, result: seen.append(len(ds.backend.get_graph("urn:holon:tgt/interior")))
        )

        ds.traverse("urn:holon:src", "urn:holon:tgt", fail_on_breach=True)

        assert seen == [1]
        assert len(ds.backend.get_graph("urn:holon:tgt/interior")) == 4

    @classmethod
    def _setup_shared_interior_and_boundary(cls, ds, permits, projected):
        """Target binds ``urn:g:tgt`` as its interior and its boundary (D-0.9.0-11)."""
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", projected)
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior("urn:holon:tgt", "", graph_iri="urn:g:tgt")
        ds.add_boundary("urn:holon:tgt", cls._SHARED_GRAPH_SHAPE + permits, graph_iri="urn:g:tgt")
        query = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
        ds.add_portal("urn:portal:all", "urn:holon:src", "urn:holon:tgt", query)
        ds.add_portal_template("urn:template:all", "urn:holon:src", "urn:holon:src", query)

    @staticmethod
    def _traverse_by(ds, by):
        if by == "portal":
            return ds.traverse("urn:holon:src", "urn:holon:tgt", fail_on_breach=True)
        return ds.traverse_template("urn:template:all", "urn:holon:tgt", fail_on_breach=True)

    @pytest.mark.parametrize("by", ["portal", "template"])
    def test_a_projected_shape_joins_a_boundary_that_is_also_the_receiving_interior(self, ds, by):
        self._setup_shared_interior_and_boundary(
            ds,
            permits=(
                " <urn:holon:tgt> <urn:holonic:ontology:permitsType>"
                " <urn:U>, sh:NodeShape, sh:PropertyShape ."
            ),
            projected=(
                "<urn:x> a <urn:U> . <urn:shapes:U> a sh:NodeShape ; sh:targetClass <urn:U> ;"
                " sh:property [ sh:path <urn:r> ; sh:minCount 1 ] ."
            ),
        )
        before = self.backend_nt(ds, "urn:g:tgt")
        with pytest.raises(MembraneBreachError):
            self._traverse_by(ds, by)
        assert self.backend_nt(ds, "urn:g:tgt") == before

    @pytest.mark.parametrize("by", ["portal", "template"])
    def test_a_projected_permit_joins_a_boundary_that_is_also_the_receiving_interior(self, ds, by):
        self._setup_shared_interior_and_boundary(
            ds,
            permits="",
            projected=(
                "<urn:x> a <urn:V> . <urn:holon:tgt> <urn:holonic:ontology:permitsType> <urn:V> ."
            ),
        )
        _, result = self._traverse_by(ds, by)
        assert result.health != MembraneHealth.COMPROMISED
        assert (URIRef("urn:x"), RDF.type, URIRef("urn:V")) in ds.backend.get_graph("urn:g:tgt")
        assert ds.validate_membrane("urn:holon:tgt").health == result.health

    @pytest.mark.parametrize("given", ["pending", "pending_graph"])
    def test_validate_membrane_takes_pending_and_its_graph_together(self, ds, given):
        ds.add_holon("urn:holon:tgt", "Tgt")
        kwargs = {"pending": Graph()} if given == "pending" else {"pending_graph": "urn:g:tgt"}
        with pytest.raises(ValueError, match="together"):
            ds._membrane.validate_membrane("urn:holon:tgt", **kwargs)

    def test_validate_membrane_refuses_pending_for_a_graph_the_holon_does_not_bind(self, ds):
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior("urn:holon:tgt", "")
        ds.add_boundary("urn:holon:tgt", self._BREACHED_SHAPE)
        pending = Graph()
        pending.add((URIRef("urn:x"), RDF.type, URIRef("urn:T")))
        with pytest.raises(ValueError, match="neither an interior nor a boundary"):
            ds._membrane.validate_membrane(
                "urn:holon:tgt", pending=pending, pending_graph="urn:g:unrelated"
            )

    @pytest.mark.parametrize("by", ["portal", "template"])
    def test_a_projected_permit_into_an_interior_that_is_not_a_boundary_exempts_nothing(
        self, ds, by
    ):
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior(
            "urn:holon:src",
            "<urn:x> a <urn:V> . <urn:holon:tgt> <urn:holonic:ontology:permitsType> <urn:V> .",
        )
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior("urn:holon:tgt", "", graph_iri="urn:g:tgt")
        ds.add_boundary("urn:holon:tgt", self._SHARED_GRAPH_SHAPE)
        query = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
        ds.add_portal("urn:portal:all", "urn:holon:src", "urn:holon:tgt", query)
        ds.add_portal_template("urn:template:all", "urn:holon:src", "urn:holon:src", query)
        before = self.backend_nt(ds, "urn:g:tgt")
        with pytest.raises(MembraneBreachError):
            self._traverse_by(ds, by)
        assert self.backend_nt(ds, "urn:g:tgt") == before

    def test_fail_on_breach_validates_the_projection_with_the_interior_it_joins(self, ds):
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", "<urn:x> <urn:ref> <urn:e> .")
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior("urn:holon:tgt", "<urn:e> <urn:ok> true .")
        ds.add_boundary(
            "urn:holon:tgt",
            "<urn:shapes:Ref> a sh:NodeShape ; sh:targetSubjectsOf <urn:ref> ;"
            " sh:property [ sh:path ( <urn:ref> <urn:ok> ) ; sh:minCount 1 ] .",
        )
        ds.add_portal(
            "urn:portal:all",
            "urn:holon:src",
            "urn:holon:tgt",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )

        _, result = ds.traverse("urn:holon:src", "urn:holon:tgt", fail_on_breach=True)

        assert result.health == MembraneHealth.INTACT
        assert len(ds.backend.get_graph("urn:holon:tgt/interior")) == 2

    def test_fail_on_breach_checks_only_nodes_the_projection_adds_for_targeting(self, ds):
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", "<urn:old> a <urn:U> .")
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior("urn:holon:tgt", "<urn:old> a <urn:U> .")
        ds.add_boundary("urn:holon:tgt", self._BREACHED_SHAPE)
        ds.add_portal(
            "urn:portal:all",
            "urn:holon:src",
            "urn:holon:tgt",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )

        _, result = ds.traverse("urn:holon:src", "urn:holon:tgt", fail_on_breach=True)

        assert result.untargeted == []
        assert result.health == MembraneHealth.INTACT

    def test_fail_on_breach_refreshes_eager_metadata_after_the_write(self):
        from holonic import HolonicDataset, RdflibBackend

        ds = HolonicDataset(RdflibBackend(), metadata_updates="eager")
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", "<urn:x> <urn:p> 1 . <urn:y> <urn:p> 2 .")
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior("urn:holon:tgt", "<urn:existing> <urn:p> 3 .")
        ds.add_boundary("urn:holon:tgt", self._BREACHED_SHAPE)
        ds.add_portal(
            "urn:portal:all",
            "urn:holon:src",
            "urn:holon:tgt",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )

        ds.traverse("urn:holon:src", "urn:holon:tgt", fail_on_breach=True)

        assert ds.get_graph_metadata("urn:holon:tgt/interior").triple_count == 3

    def test_a_raise_without_fail_on_breach_keeps_the_injection(self, ds):
        from holonic import ShapeTargetError

        self._setup_traversal_whose_validation_raises(ds)
        with pytest.raises(ShapeTargetError):
            ds.traverse("urn:holon:src", "urn:holon:tgt")
        interior = ds.backend.get_graph("urn:holon:tgt/interior")
        assert any(s == URIRef("urn:thing:1") for s, _, _ in interior)

    def test_breach_does_not_poison_noop_cache(self, ds):
        # E2: a rolled-back breach must NOT persist the projection hash, so a
        # retry (after fixing the boundary) re-injects instead of no-op'ing.
        self._setup_breaching_traversal(ds)
        with pytest.raises(MembraneBreachError):
            ds.traverse(
                "urn:holon:src",
                "urn:holon:tgt",
                validate=True,
                fail_on_breach=True,
                agent_iri="urn:agent:e2",
            )
        hash_rows = ds.backend.query("""
            PREFIX cga: <urn:holonic:ontology:>
            SELECT ?hash WHERE { GRAPH ?g { ?s cga:lastProjectionHash ?hash . } }
        """)
        assert not hash_rows, "Rolled-back breach must not persist a projection hash."

        # Relax the boundary, then retry: the projection must actually inject.
        ds.backend.update("""
            PREFIX req: <urn:req:>
            DELETE WHERE { GRAPH <urn:holon:tgt/boundary> { ?s ?p ?o } }
        """)
        projected, result = ds.traverse(
            "urn:holon:src",
            "urn:holon:tgt",
            validate=True,
            fail_on_breach=False,
            agent_iri="urn:agent:e2",
        )
        interior = ds.backend.get_graph("urn:holon:tgt/interior")
        assert any(s == URIRef("urn:thing:1") for s, _, _ in interior), (
            "Retry after a breach must re-inject, not report a phantom no-op."
        )

    @staticmethod
    def backend_nt(ds, graph_iri):
        return sorted(ds.backend.get_graph(graph_iri).serialize(format="nt").splitlines())


# ══════════════════════════════════════════════════════════
# [2.1] Incremental / delta traversal
# ══════════════════════════════════════════════════════════


class TestIncrementalTraversal:
    def test_traversal_stores_projection_hash(self, ds_with_holons):
        ds_with_holons.traverse(
            "urn:holon:source", "urn:holon:target", validate=False, agent_iri="urn:agent:test"
        )
        rows = ds_with_holons.backend.query("""
            PREFIX cga: <urn:holonic:ontology:>
            SELECT ?hash WHERE { GRAPH ?g { ?s cga:lastProjectionHash ?hash . } }
        """)
        assert len(rows) > 0, "No projection hash stored after traversal."

    def test_noop_traversal_when_source_unchanged(self, ds_with_holons):
        ds_with_holons.traverse(
            "urn:holon:source", "urn:holon:target", validate=False, agent_iri="urn:agent:test"
        )
        ds_with_holons.traverse(
            "urn:holon:source", "urn:holon:target", validate=False, agent_iri="urn:agent:test"
        )
        trail = ds_with_holons.collect_audit_trail()
        labels = [t.portal_label or "" for t in trail.traversals]
        assert any("no-op" in lbl.lower() or "skip" in lbl.lower() for lbl in labels), (
            "No traversal marked as no-op despite identical source data."
        )


# ══════════════════════════════════════════════════════════
# Arguments checked before the first write (holonic#128, item 7)
# ══════════════════════════════════════════════════════════


INVALID_IRI = "urn:not valid"
COPY_ALL = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"


def dataset_state(ds):
    """Return every named graph of ``ds`` with its triples as sorted N-Triples lines."""
    return {
        str(graph_iri): sorted(ds.backend.get_graph(graph_iri).serialize(format="nt").splitlines())
        for graph_iri in ds.backend.list_named_graphs()
    }


def traversal_labels(ds):
    return sorted(t.portal_label for t in ds.collect_audit_trail().traversals)


class TestTraversalArgumentsAreCheckedBeforeAnyWrite:
    """An argument a writer refuses changes nothing in the store (R4.4, R5.1)."""

    TRAVERSALS = {
        "traverse": lambda ds, **kw: ds.traverse("urn:holon:src", "urn:holon:tgt", **kw),
        "traverse_template": lambda ds, **kw: ds.traverse_template(
            "urn:template:src", "urn:holon:tgt", **kw
        ),
        "traverse_path": lambda ds, **kw: ds.traverse_path("urn:holon:src", "urn:holon:tgt", **kw),
    }

    STORE_AS_WRITERS = {
        "project_holon": lambda ds, **kw: ds.project_holon("urn:holon:src", **kw),
        "apply_pipeline": lambda ds, **kw: ds.apply_pipeline(
            "urn:holon:src", ProjectionPipeline("copy").add_construct("copy", COPY_ALL), **kw
        ),
        "run_projection": lambda ds, **kw: ds.run_projection(
            "urn:holon:src", "urn:pipeline:copy", **kw
        ),
    }

    @pytest.fixture
    def ds(self):
        ds = HolonicDataset(RdflibBackend())
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", "<urn:thing:1> a <urn:ex:Thing> .")
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_portal("urn:portal:src-tgt", "urn:holon:src", "urn:holon:tgt", COPY_ALL)
        ds.add_portal_template("urn:template:src", "urn:holon:src", "urn:holon:src", COPY_ALL)
        return ds

    @pytest.mark.parametrize("fail_on_breach", [False, True])
    @pytest.mark.parametrize("run", TRAVERSALS.values(), ids=TRAVERSALS)
    def test_an_invalid_agent_writes_nothing(self, ds, run, fail_on_breach):
        before = dataset_state(ds)

        with pytest.raises(ValueError, match="agent_iri"):
            run(ds, fail_on_breach=fail_on_breach, agent_iri=INVALID_IRI)

        assert dataset_state(ds) == before

    @pytest.mark.parametrize("fail_on_breach", [False, True])
    @pytest.mark.parametrize("run", TRAVERSALS.values(), ids=TRAVERSALS)
    def test_a_retry_with_a_valid_agent_delivers_and_records(self, ds, run, fail_on_breach):
        with pytest.raises(ValueError, match="agent_iri"):
            run(ds, fail_on_breach=fail_on_breach, agent_iri=INVALID_IRI)

        run(ds, fail_on_breach=fail_on_breach, agent_iri="urn:agent:a")

        interior = ds.backend.get_graph("urn:holon:tgt/interior")
        assert (URIRef("urn:thing:1"), RDF.type, URIRef("urn:ex:Thing")) in interior
        labels = traversal_labels(ds)
        assert len(labels) == 1
        assert not labels[0].startswith("no-op")

    @pytest.mark.parametrize(
        "call",
        [
            lambda ds: ds.traverse(INVALID_IRI, "urn:holon:tgt"),
            lambda ds: ds.traverse("urn:holon:src", INVALID_IRI),
            lambda ds: ds.traverse_template(INVALID_IRI, "urn:holon:tgt"),
            lambda ds: ds.traverse_template("urn:template:src", INVALID_IRI),
            lambda ds: ds.traverse_path(INVALID_IRI, "urn:holon:tgt"),
            lambda ds: ds.traverse_path("urn:holon:src", INVALID_IRI),
        ],
        ids=[
            "traverse-source",
            "traverse-target",
            "traverse_template-template",
            "traverse_template-target",
            "traverse_path-source",
            "traverse_path-target",
        ],
    )
    def test_an_invalid_holon_or_template_writes_nothing(self, ds, call):
        before = dataset_state(ds)

        with pytest.raises(ValueError):
            call(ds)

        assert dataset_state(ds) == before

    def test_traverse_portal_refuses_an_invalid_inject_into_before_writing(self, ds):
        eager = HolonicDataset(ds.backend, metadata_updates="eager")
        before = dataset_state(eager)

        with pytest.raises(ValueError, match="inject_into"):
            eager.traverse_portal("urn:portal:src-tgt", inject_into=INVALID_IRI)

        assert dataset_state(eager) == before

    @staticmethod
    def _register_copy_pipeline(ds):
        ds.register_pipeline(
            ProjectionPipelineSpec(
                iri="urn:pipeline:copy",
                name="Copy",
                steps=[ProjectionPipelineStep(name="copy", construct_query=COPY_ALL)],
            )
        )

    @pytest.mark.parametrize("write", STORE_AS_WRITERS.values(), ids=STORE_AS_WRITERS)
    def test_an_invalid_store_as_writes_nothing(self, ds, write):
        self._register_copy_pipeline(ds)
        before = dataset_state(ds)

        with pytest.raises(ValueError, match="store_as"):
            write(ds, store_as=INVALID_IRI)

        assert dataset_state(ds) == before

    @pytest.mark.parametrize("run", TRAVERSALS.values(), ids=TRAVERSALS)
    def test_an_empty_agent_means_none(self, ds, run):
        run(ds, agent_iri="")

        interior = ds.backend.get_graph("urn:holon:tgt/interior")
        assert (URIRef("urn:thing:1"), RDF.type, URIRef("urn:ex:Thing")) in interior
        assert traversal_labels(ds) == []
        assert not ds.backend.ask(
            "ASK { GRAPH ?g { ?s <urn:holonic:ontology:lastProjectionHash> ?h } }"
        )

    def test_an_empty_inject_into_means_none(self, ds):
        before = dataset_state(ds)

        projected = ds.traverse_portal("urn:portal:src-tgt", inject_into="")

        assert len(projected) == 1
        assert dataset_state(ds) == before

    @pytest.mark.parametrize("write", STORE_AS_WRITERS.values(), ids=STORE_AS_WRITERS)
    def test_an_empty_store_as_means_none(self, ds, write):
        self._register_copy_pipeline(ds)
        graphs_before = set(ds.backend.list_named_graphs())
        projections_before = ds.get_holon("urn:holon:src").projection_graphs

        write(ds, store_as="")

        assert set(ds.backend.list_named_graphs()) - graphs_before <= {"urn:holon:src/context"}
        assert ds.get_holon("urn:holon:src").projection_graphs == projections_before

    def test_run_projection_refuses_an_invalid_agent_before_writing(self, ds):
        self._register_copy_pipeline(ds)
        before = dataset_state(ds)

        with pytest.raises(ValueError, match="agent_iri"):
            ds.run_projection(
                "urn:holon:src",
                "urn:pipeline:copy",
                store_as="urn:holon:src/projection/copy",
                agent_iri=INVALID_IRI,
            )

        assert dataset_state(ds) == before


# ══════════════════════════════════════════════════════════
# [2.2] Staleness tracking
# ══════════════════════════════════════════════════════════


class TestStalenessTracking:
    def test_freshness_returns_timedelta(self, ds_with_holons):
        ds_with_holons.traverse(
            "urn:holon:source", "urn:holon:target", validate=False, agent_iri="urn:agent:test"
        )
        from datetime import timedelta

        result = ds_with_holons.freshness("urn:holon:target")
        assert isinstance(result, timedelta), f"Expected timedelta, got {type(result)}"

    def test_is_stale_exists(self, ds):
        assert hasattr(ds, "is_stale"), "is_stale() not implemented."

    def test_stale_holons_exists(self, ds):
        assert hasattr(ds, "stale_holons"), "stale_holons() not implemented."


# ══════════════════════════════════════════════════════════
# [2.3] SealedPortal enforcement
# ══════════════════════════════════════════════════════════


class TestSealedPortalEnforcement:
    def test_sealed_portal_raises_specific_error(self, ds):
        ds.add_holon("urn:holon:s", "S")
        ds.add_interior("urn:holon:s", "<urn:x> a <urn:T> .")
        ds.add_holon("urn:holon:t", "T")
        ds.add_portal(
            "urn:portal:blocked", "urn:holon:s", "urn:holon:t", portal_type="cga:SealedPortal"
        )
        with pytest.raises(Exception, match="(?i)seal"):
            ds.traverse_portal("urn:portal:blocked")

    def test_sealed_with_construct_still_blocked(self, ds):
        ds.add_holon("urn:holon:s", "S")
        ds.add_interior("urn:holon:s", "<urn:x> a <urn:T> .")
        ds.add_holon("urn:holon:t", "T")
        ds.add_portal(
            "urn:portal:sealed-q",
            "urn:holon:s",
            "urn:holon:t",
            portal_type="cga:SealedPortal",
            construct_query="CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )
        with pytest.raises(Exception, match="(?i)sealed"):
            ds.traverse_portal("urn:portal:sealed-q")

    def test_sealed_via_high_level_traverse(self, ds):
        ds.add_holon("urn:holon:s", "S")
        ds.add_interior("urn:holon:s", "<urn:x> a <urn:T> .")
        ds.add_holon("urn:holon:t", "T")
        ds.add_portal(
            "urn:portal:blocked", "urn:holon:s", "urn:holon:t", portal_type="cga:SealedPortal"
        )
        with pytest.raises(Exception, match="(?i)seal"):
            ds.traverse("urn:holon:s", "urn:holon:t", validate=False)

    def test_dual_typed_sealed_portal_fails_closed(self, ds):
        # S6: a portal typed as BOTH cga:SealedPortal and another portal
        # type must still be blocked. The old check did SELECT ?type ...
        # LIMIT 1 and a substring test, so whichever type row the store
        # returned first decided the seal -- letting a dual-typed portal
        # be traversed nondeterministically. The fail-closed ASK catches
        # the seal regardless of what else the portal is typed as.
        ds.add_holon("urn:holon:s", "S")
        ds.add_interior("urn:holon:s", "<urn:x> a <urn:T> .")
        ds.add_holon("urn:holon:t", "T")
        ds.add_portal(
            "urn:portal:dual",
            "urn:holon:s",
            "urn:holon:t",
            portal_type="cga:SealedPortal",
            construct_query="CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )
        # Add a competing type in a *separate* graph, so a LIMIT 1 could
        # return it instead of the seal.
        ds.backend.update("""
            PREFIX cga: <urn:holonic:ontology:>
            INSERT DATA {
                GRAPH <urn:extra:types> {
                    <urn:portal:dual> a cga:TransformPortal
                }
            }
        """)
        with pytest.raises(Exception, match="(?i)seal"):
            ds.traverse_portal("urn:portal:dual")


# ══════════════════════════════════════════════════════════
# [2.4] get_holon() efficiency
# ══════════════════════════════════════════════════════════


class TestGetHolonEfficiency:
    def test_get_holon_uses_direct_query(self, ds):
        for i in range(20):
            ds.add_holon(f"urn:holon:h{i}", f"Holon {i}")
        import inspect

        source = inspect.getsource(ds.get_holon)
        assert "iter_holons" not in source, (
            "get_holon() iterates iter_holons() => O(N) queries. "
            "Should use direct SPARQL FILTER instead."
        )


# ══════════════════════════════════════════════════════════
# [3.1] Multi-holon composition views
# ══════════════════════════════════════════════════════════


class TestCompositionViews:
    def test_compose_exists(self, ds_three_hop):
        assert hasattr(ds_three_hop, "compose"), "compose() not implemented."

    def test_compose_returns_union(self, ds_three_hop):
        ds_three_hop.traverse("urn:holon:a", "urn:holon:b", validate=False)
        composed = ds_three_hop.compose(["urn:holon:a", "urn:holon:b"])
        ttl = composed.serialize(format="ntriples")
        assert "vocab-a" in ttl and "vocab-b" in ttl


# ══════════════════════════════════════════════════════════
# [3.3] Portal dry-run
# ══════════════════════════════════════════════════════════


class TestPortalDryRun:
    def test_dry_run_exists(self, ds_with_holons):
        assert hasattr(ds_with_holons, "dry_run"), "dry_run() not implemented."

    def test_dry_run_does_not_mutate(self, ds_with_holons):
        projected, membrane = ds_with_holons.dry_run("urn:holon:source", "urn:holon:target")
        assert len(projected) > 0
        assert membrane is not None
        g = ds_with_holons.backend.get_graph("urn:holon:target/interior")
        assert len(g) == 0, "dry_run() must not mutate the target."


# ══════════════════════════════════════════════════════════
# [3.4] Per-holon provenance helpers
# ══════════════════════════════════════════════════════════


class TestPerHolonProvenanceHelpers:
    def test_last_traversal_for_holon(self, ds_with_holons):
        ds_with_holons.traverse(
            "urn:holon:source", "urn:holon:target", validate=False, agent_iri="urn:agent:test"
        )
        result = ds_with_holons.last_traversal("urn:holon:target")
        assert result is not None, "last_traversal() not implemented."
        assert result.target_iri == "urn:holon:target"

    def test_derivation_chain_for_holon(self, ds_three_hop):
        ds_three_hop.traverse(
            "urn:holon:a", "urn:holon:b", validate=False, agent_iri="urn:agent:test"
        )
        ds_three_hop.traverse(
            "urn:holon:b", "urn:holon:c", validate=False, agent_iri="urn:agent:test"
        )
        chain = ds_three_hop.derivation_chain("urn:holon:c")
        assert "urn:holon:b" in chain and "urn:holon:a" in chain


# ══════════════════════════════════════════════════════════
# [4.2] MembraneResult.is_healthy
# ══════════════════════════════════════════════════════════


class TestMembraneResultIsHealthy:
    def test_is_healthy_true_for_intact(self):
        r = MembraneResult(
            holon_iri="urn:h", conforms=True, health=MembraneHealth.INTACT, report_text="OK"
        )
        assert hasattr(r, "is_healthy"), "is_healthy property missing."
        assert r.is_healthy is True

    def test_is_healthy_false_for_compromised(self):
        r = MembraneResult(
            holon_iri="urn:h",
            conforms=False,
            health=MembraneHealth.COMPROMISED,
            report_text="Bad",
            violations=["v1"],
        )
        assert hasattr(r, "is_healthy"), "is_healthy property missing."
        assert r.is_healthy is False


# ══════════════════════════════════════════════════════════
# [4.3] Portal update
# ══════════════════════════════════════════════════════════


class TestPortalUpdate:
    def test_update_portal_exists(self, ds_with_holons):
        assert hasattr(ds_with_holons, "update_portal"), "update_portal() not implemented."

    def test_update_portal_changes_construct(self, ds_with_holons):
        ds_with_holons.update_portal(
            "urn:portal:src-to-tgt",
            construct_query=(
                "PREFIX tgt: <urn:tgt:> CONSTRUCT { ?s a tgt:Item . } WHERE { ?s ?p ?o }"
            ),
        )
        detail = ds_with_holons.get_portal("urn:portal:src-to-tgt")
        assert "tgt:amount" not in (detail.construct_query or "")


# ══════════════════════════════════════════════════════════
# [4.4] validate_all()
# ══════════════════════════════════════════════════════════


class TestValidateAll:
    def test_validate_all_exists(self, ds_with_holons):
        assert hasattr(ds_with_holons, "validate_all"), "validate_all() not implemented."

    def test_validate_all_returns_dict(self, ds_with_holons):
        results = ds_with_holons.validate_all()
        assert isinstance(results, dict)
        assert len(results) == 2
        assert all(isinstance(v, MembraneResult) for v in results.values())


# ══════════════════════════════════════════════════════════
# [4.5] Portal type in data model
# ══════════════════════════════════════════════════════════


class TestPortalTypeInDataModel:
    def test_portal_info_has_type(self, ds_with_holons):
        portals = ds_with_holons.find_portals_from("urn:holon:source")
        assert hasattr(portals[0], "portal_type"), "PortalInfo has no portal_type."
        assert "TransformPortal" in (portals[0].portal_type or "")

    def test_portal_summary_has_type(self, ds_with_holons):
        summaries = ds_with_holons.list_portals()
        assert hasattr(summaries[0], "portal_type"), "PortalSummary has no portal_type."

    def test_portal_detail_has_type(self, ds_with_holons):
        detail = ds_with_holons.get_portal("urn:portal:src-to-tgt")
        assert hasattr(detail, "portal_type"), "PortalDetail has no portal_type."

    def test_sealed_type_visible_via_api(self, ds):
        ds.add_holon("urn:holon:x", "X")
        ds.add_holon("urn:holon:y", "Y")
        ds.add_portal(
            "urn:portal:sealed", "urn:holon:x", "urn:holon:y", portal_type="cga:SealedPortal"
        )
        detail = ds.get_portal("urn:portal:sealed")
        assert hasattr(detail, "portal_type"), "portal_type field missing"
        assert "SealedPortal" in (detail.portal_type or "")


# ══════════════════════════════════════════════════════════
# [3.5] Rollback
# ══════════════════════════════════════════════════════════


class TestRollback:
    def test_rollback_exists(self, ds):
        assert hasattr(ds, "rollback_traversal"), "rollback_traversal() not implemented."

    def test_rollback_removes_injected_triples(self, ds_with_holons):
        ds_with_holons.traverse(
            "urn:holon:source", "urn:holon:target", validate=False, agent_iri="urn:agent:test"
        )
        trail = ds_with_holons.collect_audit_trail()
        activity_iri = trail.traversals[0].activity_iri
        ds_with_holons.rollback_traversal(activity_iri)
        g = ds_with_holons.backend.get_graph("urn:holon:target/interior")
        assert len(g) == 0, "Rollback should remove all injected triples."
