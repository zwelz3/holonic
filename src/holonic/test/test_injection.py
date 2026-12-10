"""Security regression tests: SPARQL / Turtle injection via provenance writes.

Covers the audit's S1 (critical) — ``record_traversal`` / ``record_validation``
interpolated caller-supplied IRIs and a portal IRI straight into a SPARQL
UPDATE template with no validation or escaping — and S4 — ``_escape_construct``
was backslash-blind, so a trailing backslash could escape the closing
long-string delimiter.

Each test drives a genuine injection payload and asserts it is rejected
(``ValueError``) rather than silently executed, plus round-trips through
rdflib's own parser to prove the escapes both *neutralise* breakouts and
*preserve* the original content.
"""

from __future__ import annotations

import pytest
from rdflib import Graph

from holonic import MembraneHealth
from holonic.client import (
    _escape_construct,
    _escape_ttl,
    _type_term,
    _xsd_datetime_literal,
)

# A payload that, unescaped/unvalidated, closes the <...> IRI slot and
# appends attacker-controlled triples to the UPDATE.
IRI_BREAKOUT = "urn:x> <urn:evil> <urn:evil2> . <urn:pwned"
# Payloads that break a quoted Turtle literal or smuggle structure.
QUOTE_BREAKOUT = 'urn:x" ; <urn:evil> "y'
NEWLINE_BREAKOUT = "urn:x\n<urn:evil> <urn:p> <urn:o> ."
CR_BREAKOUT = "urn:x\r<urn:evil> <urn:p> <urn:o> ."


class TestRecordTraversalInjection:
    @pytest.mark.parametrize(
        "payload", [IRI_BREAKOUT, QUOTE_BREAKOUT, NEWLINE_BREAKOUT, CR_BREAKOUT]
    )
    def test_agent_iri_injection_rejected(self, ds_with_holons, payload):
        with pytest.raises(ValueError, match="agent_iri"):
            ds_with_holons.record_traversal(
                portal_iri="urn:portal:src-to-tgt",
                source_iri="urn:holon:source",
                target_iri="urn:holon:target",
                agent_iri=payload,
            )

    @pytest.mark.parametrize("payload", [IRI_BREAKOUT, QUOTE_BREAKOUT])
    def test_portal_iri_injection_rejected(self, ds_with_holons, payload):
        # portal_iri is embedded in the activity's rdfs:label; a quote or
        # angle bracket there must be rejected before templating.
        with pytest.raises(ValueError, match="portal_iri"):
            ds_with_holons.record_traversal(
                portal_iri=payload,
                source_iri="urn:holon:source",
                target_iri="urn:holon:target",
                agent_iri="urn:agent:test",
            )

    def test_context_graph_injection_rejected(self, ds_with_holons):
        with pytest.raises(ValueError, match="context_graph"):
            ds_with_holons.record_traversal(
                portal_iri="urn:portal:src-to-tgt",
                source_iri="urn:holon:source",
                target_iri="urn:holon:target",
                agent_iri="urn:agent:test",
                context_graph=IRI_BREAKOUT,
            )

    def test_injection_does_not_insert_extra_triples(self, ds_with_holons):
        # The PoC: without the fix, the breakout payload would add an
        # <urn:evil> triple to the store. Confirm it raises AND leaves the
        # backend with no such triple.
        with pytest.raises(ValueError):
            ds_with_holons.record_traversal(
                portal_iri="urn:portal:src-to-tgt",
                source_iri="urn:holon:source",
                target_iri="urn:holon:target",
                agent_iri=IRI_BREAKOUT,
            )
        rows = ds_with_holons.backend.query(
            "SELECT ?s ?p ?o WHERE { GRAPH ?g { <urn:evil> ?p ?o } }"
        )
        assert rows == []

    def test_benign_iris_still_work(self, ds_with_holons):
        # No false positives: a clean call records normally.
        activity = ds_with_holons.record_traversal(
            portal_iri="urn:portal:src-to-tgt",
            source_iri="urn:holon:source",
            target_iri="urn:holon:target",
            agent_iri="urn:agent:test",
        )
        assert activity.startswith("urn:prov:traversal:")


class TestRecordValidationInjection:
    @pytest.mark.parametrize("payload", [IRI_BREAKOUT, QUOTE_BREAKOUT, NEWLINE_BREAKOUT])
    def test_holon_iri_injection_rejected(self, ds_with_holons, payload):
        with pytest.raises(ValueError, match="holon_iri"):
            ds_with_holons.record_validation(
                holon_iri=payload,
                health=MembraneHealth.INTACT,
                agent_iri="urn:agent:test",
            )

    def test_agent_iri_injection_rejected(self, ds_with_holons):
        with pytest.raises(ValueError, match="agent_iri"):
            ds_with_holons.record_validation(
                holon_iri="urn:holon:target",
                health=MembraneHealth.INTACT,
                agent_iri=IRI_BREAKOUT,
            )

    def test_benign_still_works(self, ds_with_holons):
        activity = ds_with_holons.record_validation(
            holon_iri="urn:holon:target",
            health=MembraneHealth.INTACT,
            agent_iri="urn:agent:test",
        )
        assert activity.startswith("urn:prov:validation:")


# S2: holon_type / portal_type were spliced raw into the Turtle body when
# they contained a ':' (the old ``":" in holon_type`` discriminator), and
# merely wrapped in <...> without validation otherwise. Both let a crafted
# type term inject triples or break out of the <...> slot.
TYPE_PNAME_BREAKOUT = "cga:Holon . <urn:evil> a cga:Evil"  # old ':' raw path
TYPE_ANGLE_BREAKOUT = "foo> a cga:X . <urn:evil"  # old no-colon <...> path
TYPE_QUOTE_BREAKOUT = 'cga:X" . <urn:evil'


class TestTypeTermHelper:
    def test_bare_pname_emitted_verbatim(self):
        assert _type_term("cga:TransformPortal") == "cga:TransformPortal"
        assert _type_term("ext:NeuralPortal") == "ext:NeuralPortal"

    def test_full_iri_wrapped_in_angle_brackets(self):
        assert _type_term("http://example.org/Foo") == "<http://example.org/Foo>"
        # A multi-colon URN is not a single-colon PNAME -> treated as an IRI.
        assert _type_term("urn:holonic:ontology:Data") == "<urn:holonic:ontology:Data>"

    @pytest.mark.parametrize(
        "payload", [TYPE_PNAME_BREAKOUT, TYPE_ANGLE_BREAKOUT, TYPE_QUOTE_BREAKOUT]
    )
    def test_injection_payloads_rejected(self, payload):
        with pytest.raises(ValueError):
            _type_term(payload, "holon_type")


class TestHolonTypeInjection:
    @pytest.mark.parametrize(
        "payload", [TYPE_PNAME_BREAKOUT, TYPE_ANGLE_BREAKOUT, TYPE_QUOTE_BREAKOUT]
    )
    def test_add_holon_type_injection_rejected(self, ds, payload):
        with pytest.raises(ValueError, match="holon_type"):
            ds.add_holon("urn:holon:x", "X", holon_type=payload)

    def test_injection_inserts_no_extra_triples(self, ds):
        with pytest.raises(ValueError):
            ds.add_holon("urn:holon:x", "X", holon_type=TYPE_PNAME_BREAKOUT)
        rows = ds.backend.query("SELECT ?p ?o WHERE { GRAPH ?g { <urn:evil> ?p ?o } }")
        assert rows == []

    def test_benign_pname_and_iri_still_work(self, ds):
        ds.add_holon("urn:holon:a", "A", holon_type="cga:DataHolon")
        ds.add_holon("urn:holon:b", "B", holon_type="http://example.org/Custom")
        # Both types land as rdf:type triples in the registry.
        rows = ds.backend.query(
            "SELECT ?h ?t WHERE { GRAPH ?g { ?h a ?t } FILTER(?h IN "
            "(<urn:holon:a>, <urn:holon:b>)) }"
        )
        types = {(r["h"], r["t"]) for r in rows}
        assert ("urn:holon:a", "urn:holonic:ontology:DataHolon") in types
        assert ("urn:holon:b", "http://example.org/Custom") in types


class TestPortalTypeInjection:
    @pytest.mark.parametrize(
        "payload", [TYPE_PNAME_BREAKOUT, TYPE_ANGLE_BREAKOUT, TYPE_QUOTE_BREAKOUT]
    )
    def test_add_portal_type_injection_rejected(self, ds, payload):
        with pytest.raises(ValueError, match="portal_type"):
            ds.add_portal(
                "urn:portal:p",
                "urn:holon:source",
                "urn:holon:target",
                portal_type=payload,
            )


class TestEscapeHelpers:
    def test_escape_ttl_round_trips_control_chars(self):
        # A string with every character _escape_ttl must neutralise. After
        # escaping and embedding in a Turtle literal, rdflib must parse it
        # back to exactly the original value — proving no breakout and no
        # data loss.
        raw = 'quote " backslash \\ newline \n cr \r tab \t end'
        ttl = f'<urn:s> <urn:p> "{_escape_ttl(raw)}" .'
        g = Graph()
        g.parse(data=ttl, format="turtle")
        (value,) = [str(o) for _, _, o in g]
        assert value == raw

    def test_escape_ttl_escapes_carriage_return(self):
        # Regression: the old helper escaped \n but not \r, leaving a bare
        # CR inside the serialized literal.
        assert "\r" not in _escape_ttl("a\rb")
        assert _escape_ttl("a\rb") == "a\\rb"

    def test_escape_construct_round_trips_backslash(self):
        # S4: a backslash in a CONSTRUCT body stored as a triple-quoted
        # literal must survive; the old helper left backslashes untouched,
        # so a trailing one could escape the closing delimiter.
        raw = 'FILTER(regex(?x, "a\\\\b")) # trailing backslash \\'
        ttl = f'<urn:s> <urn:p> """{_escape_construct(raw)}""" .'
        g = Graph()
        g.parse(data=ttl, format="turtle")
        (value,) = [str(o) for _, _, o in g]
        assert value == raw

    def test_escape_construct_neutralises_triple_quote(self):
        raw = 'a """ b'
        ttl = f'<urn:s> <urn:p> """{_escape_construct(raw)}""" .'
        g = Graph()
        g.parse(data=ttl, format="turtle")
        (value,) = [str(o) for _, _, o in g]
        assert value == raw


class TestSecondOrderInjection:
    """S3: store-derived IRIs re-interpolated into fresh queries.

    The read path used to splice result-row IRIs straight back into new
    query text (``f"<{iri}>"``), so an IRI that reached the store via raw
    ingestion (bypassing the validating ``add_*`` methods, e.g. a ``\\u003E``
    UCHAR escape yielding a stored URIRef holding a literal ``>``) became a
    delayed injection primitive. Those sites now bind the IRI as a validated
    ``rdflib`` term at a single chokepoint (``_bind_iri``); the write-only
    metadata path, which cannot use ``initBindings``, validates at entry.
    """

    @pytest.mark.parametrize(
        "payload", [IRI_BREAKOUT, QUOTE_BREAKOUT, NEWLINE_BREAKOUT, CR_BREAKOUT]
    )
    def test_bind_iri_rejects_breakout(self, payload):
        from holonic.client import _bind_iri

        with pytest.raises(ValueError):
            _bind_iri(payload, "iri")

    def test_bind_iri_wraps_valid_iri_as_uriref(self):
        from rdflib import URIRef

        from holonic.client import _bind_iri

        # An ordinary http:// IRI binds as a URIRef -- not a Literal, which
        # was the 0.7.x urn:-only heuristic's mistake (A1).
        assert _bind_iri("http://example.org/x") == URIRef("http://example.org/x")

    @pytest.mark.parametrize("payload", [IRI_BREAKOUT, QUOTE_BREAKOUT])
    def test_scope_neighbors_rejects_hostile_frontier(self, ds, payload):
        # In a real BFS the frontier IRI is a store-derived result row from
        # the previous hop. Binding it means a hostile value raises here
        # instead of re-interpolating into the neighbour walk query.
        from holonic.scope import ScopeResolver

        resolver = ScopeResolver(backend=ds.backend, registry_iri=ds.registry_iri)
        with pytest.raises(ValueError):
            resolver._neighbors(payload, "network")

    @pytest.mark.parametrize("payload", [IRI_BREAKOUT, QUOTE_BREAKOUT])
    def test_metadata_read_rejects_hostile_graph_iri(self, ds, payload):
        # The metadata clear/insert writes are SPARQL UPDATE (no
        # initBindings), so graph IRIs are validated at the single
        # read+write chokepoint before any splice.
        with pytest.raises(ValueError):
            ds.get_graph_metadata(payload)


# A Turtle UCHAR escape for '>': caller Turtle stores an IRI holding a
# literal '>' that validate_iri never sees (holonic#128, item 1).
STORED_GT = "\\u003E"
CGA = "urn:holonic:ontology:"


SHAPE_ON_T = """
@prefix sh: <http://www.w3.org/ns/shacl#> .
<urn:shape:t> a sh:NodeShape ; sh:targetClass <urn:T> .
"""


def _traversed(ds):
    """Holons a and b, with one traversal from a to b recorded."""
    ds.add_holon("urn:holon:a", "A")
    ds.add_holon("urn:holon:b", "B")
    ds.add_interior("urn:holon:a", "<urn:s> a <urn:T> .")
    ds.add_boundary("urn:holon:b", SHAPE_ON_T)
    ds.add_portal(
        "urn:portal:p",
        "urn:holon:a",
        "urn:holon:b",
        "CONSTRUCT { ?s a <urn:T> } WHERE { ?s a <urn:T> }",
    )
    ds.traverse("urn:holon:a", "urn:holon:b", agent_iri="urn:agent:x", validate=False)


def _types_of(ds, subject):
    rows = ds.backend.query(f"SELECT ?t WHERE {{ GRAPH ?g {{ <{subject}> a ?t }} }}")
    return {str(r["t"]) for r in rows}


class TestStoredIriSplices:
    """holonic#128 item 1: an IRI read back from the store is not spliced into
    query, update, or Turtle text unless :func:`validate_iri` accepts it.
    """

    @pytest.fixture
    def textual(self, ds, monkeypatch):
        """``ds`` with bindings substituted into the query text, as ``FusekiBackend`` does."""
        from holonic.backends._bindings import substitute_bindings

        for name in ("query", "ask"):
            original = getattr(ds.backend, name)

            def substituted(sparql, _original=original, **bindings):
                return _original(substitute_bindings(sparql, bindings))

            monkeypatch.setattr(ds.backend, name, substituted)
        return ds

    def test_metadata_refresh_leaves_an_unsafe_class_out_of_the_inventory(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_interior(
            "urn:holon:a",
            f"<urn:s:1> a <urn:class:bad{STORED_GT}x> .\n<urn:s:2> a <urn:class:good> .",
        )

        metadata = ds.get_graph_metadata("urn:holon:a/interior")
        assert metadata.triple_count == 2
        assert [c.class_iri for c in metadata.class_inventory] == ["urn:class:good"]

    def test_remove_holon_skips_an_unsafe_portal_iri(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.backend.parse_into(
            "urn:holon:b/interior",
            f"<urn:portal:bad{STORED_GT}x> <{CGA}sourceHolon> <urn:holon:a> .",
            "turtle",
        )

        assert ds.remove_holon("urn:holon:a") is True
        assert ds.get_holon("urn:holon:a") is None
        assert ds.get_holon("urn:holon:b") is not None

    @pytest.mark.parametrize("payload", [IRI_BREAKOUT, QUOTE_BREAKOUT])
    def test_remove_traversal_specification_refuses_an_unsafe_iri(self, ds, payload):
        with pytest.raises(ValueError):
            ds._portals.remove_traversal_specification(payload)

    @pytest.mark.parametrize("payload", [IRI_BREAKOUT, QUOTE_BREAKOUT])
    def test_remove_holon_refuses_an_unsafe_iri(self, ds, payload):
        with pytest.raises(ValueError):
            ds.remove_holon(payload)

    def test_update_portal_keeps_a_stated_cga_portal_type(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_portal("urn:portal:p", "urn:holon:a", "urn:holon:b")
        ds.backend.parse_into("urn:holon:a/boundary", f"<urn:portal:p> a <{CGA}Portal> .", "turtle")

        ds.update_portal("urn:portal:p", portal_type="cga:SealedPortal")

        assert _types_of(ds, "urn:portal:p") == {f"{CGA}Portal", f"{CGA}SealedPortal"}

    def test_update_portal_removes_a_stored_type_with_an_unsafe_iri(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_portal("urn:portal:p", "urn:holon:a", "urn:holon:b")
        ds.backend.parse_into(
            "urn:holon:b/interior", f"<urn:portal:p> a <urn:type:bad{STORED_GT}x> .", "turtle"
        )

        ds.update_portal("urn:portal:p", portal_type="cga:SealedPortal")

        assert _types_of(ds, "urn:portal:p") == {f"{CGA}SealedPortal"}

    def test_surface_report_leaves_out_an_unsafe_boundary_graph(self, textual):
        ds = textual
        ds.add_holon("urn:holon:a", "A")
        ds.add_boundary("urn:holon:a", SHAPE_ON_T)
        ds.backend.parse_into(
            "urn:holon:a/interior",
            f"<urn:holon:a> <{CGA}hasBoundary> <urn:graph:bad{STORED_GT}x> .",
            "turtle",
        )

        report = ds._build_surface_report("urn:holon:a")
        assert report.target_classes == ["urn:T"]

    def test_audit_trail_leaves_out_an_unsafe_boundary_graph(self, textual):
        ds = textual
        _traversed(ds)
        ds.backend.parse_into(
            "urn:holon:a/interior",
            f"<urn:holon:b> <{CGA}hasBoundary> <urn:graph:bad{STORED_GT}x> .",
            "turtle",
        )

        trail = ds.collect_audit_trail()
        assert sorted(trail.surfaces) == ["urn:holon:b"]

    def test_audit_trail_leaves_out_an_unsafe_participating_holon(self, ds):
        _traversed(ds)
        ds.backend.parse_into(
            "urn:holon:b/context",
            "<urn:activity:x> a <http://www.w3.org/ns/prov#Activity> ;\n"
            f"    <http://www.w3.org/ns/prov#used> <urn:holon:bad{STORED_GT}x> ;\n"
            "    <http://www.w3.org/ns/prov#generated> <urn:holon:b> .\n"
            "<urn:holon:b> <http://www.w3.org/ns/prov#wasDerivedFrom> "
            f"<urn:holon:bad{STORED_GT}x> .",
            "turtle",
        )

        trail = ds.collect_audit_trail()
        assert sorted(trail.surfaces) == ["urn:holon:b"]

    def test_expanded_holarchy_view_leaves_out_an_unsafe_holon(self, ds):
        from holonic.viz.graph_builder import holarchy_to_yfiles

        ds.add_holon("urn:holon:a", "A")
        ds.backend.parse_into(
            "urn:holon:a/interior", f"<urn:holon:bad{STORED_GT}x> a <{CGA}Holon> .", "turtle"
        )

        nodes, _ = holarchy_to_yfiles(ds, show_internals=True)
        assert {n["id"] for n in nodes if n["properties"].get("type") == "holon"} == {"urn:holon:a"}

    def test_derivation_chain_refuses_an_unsafe_source(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.backend.parse_into(
            "urn:holon:a/context",
            "<urn:holon:a> <http://www.w3.org/ns/prov#wasDerivedFrom> "
            f"<urn:holon:bad{STORED_GT}x> .",
            "turtle",
        )

        with pytest.raises(ValueError):
            ds.derivation_chain("urn:holon:a")

    def test_portal_traversal_history_refuses_an_unsafe_source(self, ds):
        ds.add_holon("urn:holon:t", "T")
        ds.register_pipeline_ttl(
            f"@prefix cga: <{CGA}> .\n<urn:portal:r> a cga:TransformPortal ;\n"
            f"    cga:sourceHolon <urn:holon:bad{STORED_GT}x> ; cga:targetHolon <urn:holon:t> ."
        )
        assert ds.get_portal("urn:portal:r").source_iri == "urn:holon:bad>x"

        with pytest.raises(ValueError):
            ds.portal_traversal_history("urn:portal:r")

    def test_portal_traversal_history_refuses_an_unsafe_target(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_boundary(
            "urn:holon:a",
            f"@prefix cga: <{CGA}> .\n<urn:portal:p> a cga:TransformPortal ;\n"
            f"    cga:sourceHolon <urn:holon:a> ; cga:targetHolon <urn:holon:bad{STORED_GT}x> .",
        )

        with pytest.raises(ValueError):
            ds.portal_traversal_history("urn:portal:p")

    @pytest.mark.parametrize("payload", [IRI_BREAKOUT, QUOTE_BREAKOUT])
    def test_custom_sparql_refuses_an_unsafe_candidate(self, ds, payload):
        from holonic import CustomSPARQL

        predicate = CustomSPARQL("ASK { GRAPH ?g { <{holon_iri}> ?p ?o } }")
        with pytest.raises(ValueError):
            predicate.matches(ds.backend, payload, ds.registry_iri)

    def test_get_holon_refuses_an_unsafe_holon_that_list_holons_returns(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.backend.parse_into(
            "urn:holon:a/interior", f"<urn:holon:bad{STORED_GT}x> a <{CGA}Holon> .", "turtle"
        )

        [unsafe] = [h.iri for h in ds.list_holons() if h.iri != "urn:holon:a"]
        with pytest.raises(ValueError):
            ds.get_holon(unsafe)

    def test_traverse_refuses_an_unsafe_interior_binding_before_writing(self):
        from holonic import HolonicDataset, RdflibBackend

        ds = HolonicDataset(RdflibBackend(), metadata_updates="off")
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_interior("urn:holon:a", "<urn:s> a <urn:T> .")
        ds.add_portal(
            "urn:portal:p",
            "urn:holon:a",
            "urn:holon:b",
            "CONSTRUCT { ?s a <urn:T> } WHERE { ?s a <urn:T> }",
        )
        ds.backend.parse_into(
            "urn:holon:a/interior",
            f"<urn:holon:b> <{CGA}hasInterior> <urn:graph:bad{STORED_GT}x> .",
            "turtle",
        )
        registry_before = len(ds.backend.get_graph(ds.registry_iri))

        with pytest.raises(ValueError):
            ds.traverse("urn:holon:a", "urn:holon:b", validate=False)
        assert len(ds.backend.get_graph(ds.registry_iri)) == registry_before
        assert not ds.backend.graph_exists("urn:graph:bad>x")

    @pytest.mark.parametrize("payload", [IRI_BREAKOUT, QUOTE_BREAKOUT])
    def test_register_layer_refuses_an_unsafe_graph(self, ds, payload):
        with pytest.raises(ValueError):
            ds._register_layer("urn:holon:a", payload, "hasProjection")
        assert len(ds.backend.get_graph(ds.registry_iri)) == 0

    def test_fuseki_graph_exists_refuses_an_unsafe_graph(self):
        pytest.importorskip("aiohttp")
        from unittest.mock import patch

        from holonic.backends._fuseki_client import FusekiClient
        from holonic.backends.fuseki_backend import FusekiBackend

        sent = []

        async def fake_query(self, query, *, accept="application/sparql-results+json"):
            sent.append(query)
            return {"boolean": False}

        with patch.object(FusekiClient, "query_sparql", fake_query):
            backend = FusekiBackend("http://localhost:3030", dataset="ds")
            try:
                with pytest.raises(ValueError):
                    backend.graph_exists("urn:graph:bad>x")
            finally:
                backend.close()
        assert sent == []


# A control from U+007F to U+009F: legal in a SPARQL and Turtle IRIREF, and
# accepted by validate_iri before 0.9.0, so a store written by 0.8.x can hold it.
C1 = "\u0085"
C1_TTL = "\\u0085"
REGISTERED_C1_HOLON = (
    f"<urn:holon:x{C1_TTL}y> a <{CGA}Holon> ;\n"
    '    <http://www.w3.org/2000/01/rdf-schema#label> "X" .'
)


class TestStoredIriWithAC1Control:
    """The read-back sites handle an IRI holding a C1 control as ``main`` at
    ``c06a056`` does, except where ``main`` raised for a whole bulk read
    (holonic#142 review).
    """

    def test_remove_holon_removes_an_incident_portal(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        declaration = (
            f"@prefix cga: <{CGA}> .\n<urn:portal:p{C1_TTL}q> a cga:TransformPortal ;\n"
            "    cga:sourceHolon <urn:holon:a> ; cga:targetHolon <urn:holon:b> ."
        )
        for graph in (ds.registry_iri, "urn:holon:a/boundary"):
            ds.backend.parse_into(graph, declaration, "turtle")

        assert ds.remove_holon("urn:holon:a") is True
        assert _types_of(ds, f"urn:portal:p{C1}q") == set()

    def test_remove_traversal_specification_removes_it(self, ds):
        ds.backend.parse_into(
            "urn:holon:a/boundary", f"<urn:portal:p{C1_TTL}q> a <{CGA}TransformPortal> .", "turtle"
        )

        assert ds._portals.remove_traversal_specification(f"urn:portal:p{C1}q") is True
        assert _types_of(ds, f"urn:portal:p{C1}q") == set()

    def test_remove_holon_of_an_unknown_holon_returns_false(self, ds):
        assert ds.remove_holon(f"urn:holon:x{C1}y") is False

    def test_the_class_inventory_records_the_class(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_interior("urn:holon:a", f"<urn:s> a <urn:class:x{C1_TTL}y> .")

        metadata = ds.get_graph_metadata("urn:holon:a/interior")
        assert [c.class_iri for c in metadata.class_inventory] == [f"urn:class:x{C1}y"]

    def test_derivation_chain_returns_the_source(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.backend.parse_into(
            "urn:holon:a/context",
            f"<urn:holon:a> <http://www.w3.org/ns/prov#wasDerivedFrom> <urn:holon:b{C1_TTL}c> .",
            "turtle",
        )

        assert ds.derivation_chain("urn:holon:a") == [f"urn:holon:b{C1}c"]

    def test_the_surface_report_reads_the_boundary_graph(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.backend.parse_into(f"urn:graph:b{C1}c", SHAPE_ON_T, "turtle")
        ds.backend.parse_into(
            ds.registry_iri,
            f"<urn:holon:a> <{CGA}hasBoundary> <urn:graph:b{C1_TTL}c> .",
            "turtle",
        )

        assert ds._build_surface_report("urn:holon:a").target_classes == ["urn:T"]

    def test_portal_traversal_history_reads_the_target(self, ds):
        ds.add_holon("urn:holon:a", "A")
        ds.add_boundary(
            "urn:holon:a",
            f"@prefix cga: <{CGA}> .\n<urn:portal:p> a cga:TransformPortal ;\n"
            f"    cga:sourceHolon <urn:holon:a> ; cga:targetHolon <urn:holon:b{C1_TTL}c> .",
        )

        assert ds.portal_traversal_history("urn:portal:p") == []

    def test_get_holon_of_an_unknown_holon_returns_none(self, ds):
        assert ds.get_holon(f"urn:holon:x{C1}y") is None

    @pytest.mark.parametrize(
        "call",
        [
            lambda ds, iri: ds.get_holon(iri),
            lambda ds, iri: ds._build_surface_report(iri),
            lambda ds, iri: ds.remove_holon(iri),
        ],
        ids=["get_holon", "surface_report", "remove_holon"],
    )
    def test_a_registered_holon_is_refused_as_on_main(self, ds, call):
        ds.backend.parse_into(
            ds.registry_iri,
            REGISTERED_C1_HOLON,
            "turtle",
        )

        with pytest.raises(ValueError):
            call(ds, f"urn:holon:x{C1}y")
        assert _types_of(ds, f"urn:holon:x{C1}y") == {f"{CGA}Holon"}

    def test_the_audit_trail_leaves_out_a_participating_holon(self, ds):
        """``main`` raised ``ValueError`` for the whole trail."""
        _traversed(ds)
        ds.backend.parse_into(
            "urn:holon:b/context",
            "<urn:activity:x> a <http://www.w3.org/ns/prov#Activity> ;\n"
            f"    <http://www.w3.org/ns/prov#used> <urn:holon:x{C1_TTL}y> ;\n"
            "    <http://www.w3.org/ns/prov#generated> <urn:holon:b> .\n"
            "<urn:holon:b> <http://www.w3.org/ns/prov#wasDerivedFrom> "
            f"<urn:holon:x{C1_TTL}y> .",
            "turtle",
        )

        trail = ds.collect_audit_trail()
        assert f"urn:holon:x{C1}y" in {t.source_iri for t in trail.traversals}
        assert sorted(trail.surfaces) == ["urn:holon:b"]

    def test_the_expanded_holarchy_view_leaves_out_a_registered_holon(self, ds):
        """``main`` raised ``ValueError`` for the whole view."""
        from holonic.viz.graph_builder import holarchy_to_yfiles

        ds.add_holon("urn:holon:a", "A")
        ds.backend.parse_into(
            ds.registry_iri,
            REGISTERED_C1_HOLON,
            "turtle",
        )

        nodes, _ = holarchy_to_yfiles(ds, show_internals=True)
        assert {n["id"] for n in nodes if n["properties"].get("type") == "holon"} == {"urn:holon:a"}

    def test_custom_sparql_evaluates_the_candidate(self, ds):
        from holonic import CustomSPARQL

        predicate = CustomSPARQL("ASK { GRAPH ?g { <{holon_iri}> ?p ?o } }")
        assert predicate.matches(ds.backend, f"urn:holon:x{C1}y", ds.registry_iri) is False

    def test_traverse_writes_into_the_stored_interior(self):
        from holonic import HolonicDataset, RdflibBackend

        ds = HolonicDataset(RdflibBackend(), metadata_updates="off")
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_interior("urn:holon:a", "<urn:s> a <urn:T> .")
        ds.add_portal(
            "urn:portal:p",
            "urn:holon:a",
            "urn:holon:b",
            "CONSTRUCT { ?s a <urn:T> } WHERE { ?s a <urn:T> }",
        )
        ds.backend.parse_into(
            "urn:holon:a/interior",
            f"<urn:holon:b> <{CGA}hasInterior> <urn:graph:b{C1_TTL}c> .",
            "turtle",
        )

        ds.traverse("urn:holon:a", "urn:holon:b", validate=False)

        assert len(ds.backend.get_graph(f"urn:graph:b{C1}c")) == 1
        rows = ds.backend.query(
            f"SELECT ?g WHERE {{ GRAPH <{ds.registry_iri}> "
            f"{{ <urn:holon:b> <{CGA}hasInterior> ?g }} }}"
        )
        assert [str(r["g"]) for r in rows] == [f"urn:graph:b{C1}c"]

    def test_fuseki_graph_exists_asks_the_server(self):
        pytest.importorskip("aiohttp")
        from unittest.mock import patch

        from holonic.backends._fuseki_client import FusekiClient
        from holonic.backends.fuseki_backend import FusekiBackend

        sent = []

        async def fake_query(self, query, *, accept="application/sparql-results+json"):
            sent.append(query)
            return {"boolean": True}

        with patch.object(FusekiClient, "query_sparql", fake_query):
            backend = FusekiBackend("http://localhost:3030", dataset="ds")
            try:
                assert backend.graph_exists(f"urn:graph:b{C1}c") is True
            finally:
                backend.close()
        assert len(sent) == 1
        assert f"<urn:graph:b{C1}c>" in sent[0]


class TestPipelineIriValidation:
    """holonic#128: the pipeline methods validate every IRI at entry."""

    @pytest.mark.parametrize("payload", [IRI_BREAKOUT, QUOTE_BREAKOUT, NEWLINE_BREAKOUT])
    @pytest.mark.parametrize("position", ["holon", "spec"])
    def test_attach_pipeline_refuses_an_unsafe_iri(self, ds, payload, position):
        holon, spec = ("urn:holon:a", "urn:pipeline:p")
        if position == "holon":
            holon = payload
        else:
            spec = payload

        with pytest.raises(ValueError):
            ds.attach_pipeline(holon, spec)
        assert len(ds.backend.get_graph(ds.registry_iri)) == 0

    @pytest.mark.parametrize("payload", [IRI_BREAKOUT, QUOTE_BREAKOUT])
    def test_register_pipeline_refuses_an_unsafe_iri(self, ds, payload):
        from holonic import ProjectionPipelineSpec

        with pytest.raises(ValueError):
            ds.register_pipeline(ProjectionPipelineSpec(iri=payload, name="p"))
        assert len(ds.backend.get_graph(ds.registry_iri)) == 0

    @pytest.mark.parametrize("payload", [IRI_BREAKOUT, QUOTE_BREAKOUT])
    def test_pipeline_reads_refuse_an_unsafe_iri(self, ds, payload):
        with pytest.raises(ValueError):
            ds.list_pipelines(payload)
        with pytest.raises(ValueError):
            ds.get_pipeline(payload)

    @pytest.mark.parametrize("argument", ["holon_iri", "spec_iri", "store_as", "agent_iri"])
    def test_run_projection_refuses_an_unsafe_iri_before_writing(self, ds, argument):
        from holonic import ProjectionPipelineSpec

        ds.add_holon("urn:holon:a", "A")
        ds.add_interior("urn:holon:a", "<urn:s> a <urn:T> .")
        ds.register_pipeline(ProjectionPipelineSpec(iri="urn:pipeline:p", name="p"))
        graphs_before = set(ds.backend.list_named_graphs())
        registry_before = len(ds.backend.get_graph(ds.registry_iri))
        arguments = {
            "holon_iri": "urn:holon:a",
            "spec_iri": "urn:pipeline:p",
            "store_as": "urn:holon:a/projection",
            "agent_iri": "urn:agent:x",
        }
        arguments[argument] = IRI_BREAKOUT

        with pytest.raises(ValueError):
            ds.run_projection(
                arguments["holon_iri"],
                arguments["spec_iri"],
                store_as=arguments["store_as"],
                agent_iri=arguments["agent_iri"],
            )
        assert set(ds.backend.list_named_graphs()) == graphs_before
        assert len(ds.backend.get_graph(ds.registry_iri)) == registry_before

    @pytest.mark.parametrize("method", ["project_holon", "apply_pipeline"])
    def test_store_as_is_refused_before_the_graph_is_written(self, ds, method):
        from holonic.projections import ProjectionPipeline

        ds.add_holon("urn:holon:a", "A")
        ds.add_interior("urn:holon:a", "<urn:s> a <urn:T> .")
        registry_before = len(ds.backend.get_graph(ds.registry_iri))

        with pytest.raises(ValueError):
            if method == "project_holon":
                ds.project_holon("urn:holon:a", store_as=IRI_BREAKOUT)
            else:
                ds.apply_pipeline("urn:holon:a", ProjectionPipeline("p"), store_as=IRI_BREAKOUT)
        assert not ds.backend.graph_exists(IRI_BREAKOUT)
        assert len(ds.backend.get_graph(ds.registry_iri)) == registry_before


class TestAuditTrailSinceInjection:
    """The ``since`` filter on ``collect_audit_trail``.

    ``collect_audit_trail`` assembles its query textually (strip
    ``ORDER BY``, splice a ``FILTER``, append ``LIMIT``/``OFFSET``), and
    ``limit``/``offset`` were already ``int()``-cast. ``since`` was not:
    it went into the ``FILTER`` raw, so a value carrying a quote closed
    the literal and appended attacker-chosen patterns to a query the
    caller believed was a timestamp filter.
    """

    # Closes the typed literal, drops the intended comparison, and
    # re-opens a literal so the remaining template text still parses.
    SINCE_BREAKOUT = (
        '2026-01-01T00:00:00"^^<http://www.w3.org/2001/XMLSchema#dateTime>)'
        ' UNION { ?activity ?p ?o } FILTER("x'
    )

    @pytest.mark.parametrize(
        "payload",
        [
            SINCE_BREAKOUT,
            '2026-01-01T00:00:00" ',
            "not-a-timestamp",
            "2026-01-01",  # date only: no time component
            "",
            "2026-01-01T00:00:00Z\n} INSERT DATA { <urn:evil> <urn:p> <urn:o> } #",
            # A trailing newline only: '$'-anchored patterns accept this,
            # so the validator is anchored with \A/\Z instead.
            "2026-01-01T00:00:00Z\n",
        ],
    )
    def test_malformed_since_rejected(self, ds, payload):
        with pytest.raises(ValueError):
            ds.collect_audit_trail(since=payload)

    def test_rejected_before_any_query(self, ds, monkeypatch):
        # Validation happens once, up front -- a bad value must not reach
        # the store even for the first of the two collected activity kinds.
        def explode(*args, **kwargs):
            raise AssertionError("backend.query called with an invalid `since`")

        monkeypatch.setattr(ds.backend, "query", explode)
        with pytest.raises(ValueError):
            ds.collect_audit_trail(since='2026-01-01T00:00:00" ) (')

    def test_canonical_since_emits_typed_literal(self):
        assert _xsd_datetime_literal("2026-01-31T12:00:00") == (
            '"2026-01-31T12:00:00"^^<http://www.w3.org/2001/XMLSchema#dateTime>'
        )

    def test_timezone_is_normalized_by_rdflib(self):
        # rdflib canonicalizes the lexical form on the way out, so the
        # emitted literal is not always byte-identical to the caller's
        # string. 'Z' and '+00:00' denote the same instant, so this is a
        # serialization detail -- pinned here so a future rdflib change
        # that alters it shows up as a test failure rather than a silently
        # different query.
        assert _xsd_datetime_literal("2026-01-31T12:00:00Z") == (
            '"2026-01-31T12:00:00+00:00"^^<http://www.w3.org/2001/XMLSchema#dateTime>'
        )

    @pytest.mark.parametrize(
        "value",
        [
            "2026-01-31T12:00:00",
            "2026-01-31T12:00:00Z",
            "2026-01-31T12:00:00.123456",
            "2026-01-31T12:00:00+05:30",
            "2026-01-31T12:00:00-08:00",
            "-0044-03-15T12:00:00Z",  # negative year: legal xsd:dateTime
        ],
    )
    def test_well_formed_since_accepted(self, value):
        # Asserted on shape rather than exact text: rdflib owns the
        # lexical form, and the security property is that the result is
        # a single closed, typed literal with no bare quote inside it.
        n3 = _xsd_datetime_literal(value)
        assert n3.startswith('"')
        assert n3.endswith('"^^<http://www.w3.org/2001/XMLSchema#dateTime>')
        assert '"' not in n3[1 : n3.index('"^^')]

    def test_since_filters_the_real_trail(self, ds_with_holons):
        # End-to-end: the emitted FILTER is valid SPARQL and actually
        # filters, so the escaping did not merely make the query inert.
        ds_with_holons.traverse(
            "urn:holon:source",
            "urn:holon:target",
            validate=False,
            agent_iri="urn:agent:test",
        )
        assert len(ds_with_holons.collect_audit_trail().traversals) >= 1

        past = ds_with_holons.collect_audit_trail(since="2000-01-01T00:00:00Z")
        future = ds_with_holons.collect_audit_trail(since="2999-01-01T00:00:00Z")
        assert len(past.traversals) >= 1
        assert future.traversals == []
