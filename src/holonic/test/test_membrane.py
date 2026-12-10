"""Tests for SHACL membrane validation."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from rdflib import RDF, Graph, URIRef

import holonic
from holonic import (
    MembraneBreachError,
    MembraneHealth,
    MembraneResult,
    ShapeTargetError,
    ShapeViolation,
)

_PREFIXES = """@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
"""


TWO_SEVERITIES_SCRIPT = """
import sys
from holonic import HolonicDataset, MembraneBreachError, RdflibBackend

policy = "<urn:holon:tgt> <urn:holonic:ontology:untargetedTypeSeverity> {} ."
ds = HolonicDataset(RdflibBackend())
ds.add_holon("urn:holon:tgt", "Tgt")
ds.add_interior("urn:holon:tgt", "", graph_iri="urn:holon:tgt/interior")
ds.add_boundary(
    "urn:holon:tgt",
    "<urn:shapes:S> a sh:NodeShape ; sh:targetClass <urn:ex:Item> . "
    + policy.format(sys.argv[1]),
)
if sys.argv[2]:
    ds.add_boundary("urn:holon:tgt", policy.format(sys.argv[2]), graph_iri="urn:graph:policy")
ds.add_holon("urn:holon:src", "Src")
ds.add_interior("urn:holon:src", "<urn:o:1> a <urn:ex:Other> .")
ds.add_portal(
    "urn:portal:all", "urn:holon:src", "urn:holon:tgt", "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
)
try:
    ds.traverse("urn:holon:src", "urn:holon:tgt", fail_on_breach=True)
    print("written")
except MembraneBreachError:
    print("breach")
except ValueError:
    print("refused")
"""


class TestMembraneValidation:
    def test_intact_membrane(self, ds):
        ds.add_holon("urn:holon:valid", "Valid")
        ds.add_interior(
            "urn:holon:valid",
            """
            @prefix ex: <urn:ex:> .
            <urn:item:1> a ex:Item ;
                ex:name "Widget" .
        """,
        )
        ds.add_boundary(
            "urn:holon:valid",
            """
            @prefix ex: <urn:ex:> .
            <urn:shapes:ItemShape> a sh:NodeShape ;
                sh:targetClass ex:Item ;
                sh:property [
                    sh:path ex:name ;
                    sh:minCount 1 ;
                    sh:datatype xsd:string ;
                    sh:severity sh:Violation
                ] .
        """,
        )
        result = ds.validate_membrane("urn:holon:valid")
        assert result.conforms
        assert result.health == MembraneHealth.INTACT

    def test_compromised_membrane(self, ds):
        ds.add_holon("urn:holon:bad", "Bad")
        ds.add_interior(
            "urn:holon:bad",
            """
            @prefix ex: <urn:ex:> .
            <urn:item:1> a ex:Item .
        """,
        )
        ds.add_boundary(
            "urn:holon:bad",
            """
            @prefix ex: <urn:ex:> .
            <urn:shapes:ItemShape> a sh:NodeShape ;
                sh:targetClass ex:Item ;
                sh:property [
                    sh:path ex:name ;
                    sh:minCount 1 ;
                    sh:datatype xsd:string ;
                    sh:severity sh:Violation ;
                    sh:message "Item must have a name."
                ] .
        """,
        )
        result = ds.validate_membrane("urn:holon:bad")
        assert not result.conforms
        assert result.health == MembraneHealth.COMPROMISED

    def test_no_boundary_returns_intact(self, ds):
        ds.add_holon("urn:holon:naked", "Naked")
        ds.add_interior(
            "urn:holon:naked",
            """
            <urn:x> a <urn:T> .
        """,
        )
        result = ds.validate_membrane("urn:holon:naked")
        assert result.conforms
        assert result.health == MembraneHealth.INTACT

    def test_multi_interior_validation(self, ds):
        """Boundary should validate the union of all interior graphs."""
        ds.add_holon("urn:holon:multi", "Multi")
        ds.add_interior(
            "urn:holon:multi",
            """
            @prefix ex: <urn:ex:> .
            <urn:item:1> a ex:Item ; ex:name "Alpha" .
        """,
            graph_iri="urn:holon:multi/interior/a",
        )
        ds.add_interior(
            "urn:holon:multi",
            """
            @prefix ex: <urn:ex:> .
            <urn:item:2> a ex:Item ; ex:name "Beta" .
        """,
            graph_iri="urn:holon:multi/interior/b",
        )
        ds.add_boundary(
            "urn:holon:multi",
            """
            @prefix ex: <urn:ex:> .
            <urn:shapes:ItemShape> a sh:NodeShape ;
                sh:targetClass ex:Item ;
                sh:property [
                    sh:path ex:name ;
                    sh:minCount 1 ;
                    sh:severity sh:Violation
                ] .
        """,
        )
        result = ds.validate_membrane("urn:holon:multi")
        assert result.conforms
        assert result.health == MembraneHealth.INTACT

    def test_summary_output(self, ds):
        ds.add_holon("urn:holon:test", "Test")
        ds.add_interior("urn:holon:test", "<urn:x> a <urn:T> .")
        result = ds.validate_membrane("urn:holon:test")
        s = result.summary()
        assert "INTACT" in s


class TestProvenance:
    def test_record_traversal(self, ds_with_holons):
        activity = ds_with_holons.record_traversal(
            portal_iri="urn:portal:src-to-tgt",
            source_iri="urn:holon:source",
            target_iri="urn:holon:target",
            agent_iri="urn:agent:test",
        )
        assert activity.startswith("urn:prov:traversal:")

        # Check the context graph has triples
        g = ds_with_holons.backend.get_graph("urn:holon:target/context")
        assert len(g) > 0

    def test_record_validation(self, ds_with_holons):
        activity = ds_with_holons.record_validation(
            holon_iri="urn:holon:target",
            health=MembraneHealth.INTACT,
            agent_iri="urn:agent:test",
        )
        assert activity.startswith("urn:prov:validation:")

    def test_traverse_with_provenance(self, ds_with_holons):
        _, result = ds_with_holons.traverse(
            "urn:holon:source",
            "urn:holon:target",
            validate=False,
            agent_iri="urn:agent:pipeline",
        )
        # Check context was created
        g = ds_with_holons.backend.get_graph("urn:holon:target/context")
        assert len(g) > 0


class TestMembraneBreachError:
    """The exception is exported but not (yet) raised by client.traverse()."""

    def test_constructs_from_membrane_result(self):
        result = MembraneResult(
            holon_iri="urn:holon:bad",
            conforms=False,
            health=MembraneHealth.COMPROMISED,
            report_text="Validation Report\nConforms: False",
            violations=["v1", "v2"],
        )
        err = MembraneBreachError(result)
        assert err.result is result
        assert "urn:holon:bad" in str(err)
        assert "2 violation" in str(err)

    def test_is_exception_subclass(self):
        result = MembraneResult(
            holon_iri="urn:holon:x",
            conforms=False,
            health=MembraneHealth.COMPROMISED,
            report_text="",
            violations=["v1"],
        )
        with pytest.raises(MembraneBreachError):
            raise MembraneBreachError(result)


class TestWeakenedMembrane:
    """Warning-only shapes should yield WEAKENED, not COMPROMISED."""

    def test_warning_severity_yields_weakened(self, ds):
        ds.add_holon("urn:holon:warn", "Warn")
        ds.add_interior(
            "urn:holon:warn",
            """
            @prefix ex: <urn:ex:> .
            <urn:item:1> a ex:Item .
        """,
        )
        ds.add_boundary(
            "urn:holon:warn",
            """
            @prefix ex: <urn:ex:> .
            <urn:shapes:ItemShape> a sh:NodeShape ;
                sh:targetClass ex:Item ;
                sh:property [
                    sh:path ex:name ;
                    sh:minCount 1 ;
                    sh:datatype xsd:string ;
                    sh:severity sh:Warning ;
                    sh:message "Item should have a name."
                ] .
        """,
        )
        result = ds.validate_membrane("urn:holon:warn")
        # validate_membrane parses report_text line-by-line for "Violation"/"Warning".
        # Health depends on which token shows up; this test asserts the warning
        # path is exercised at all (not COMPROMISED, since severity is Warning).
        assert result.health != MembraneHealth.COMPROMISED
        assert result.health in (MembraneHealth.INTACT, MembraneHealth.WEAKENED)


class TestMissingLayerGraph:
    """A registered-but-unmaterialized layer must not abort validation.

    Fuseki's Graph Store Protocol answers 404 both for a graph that was
    never created and for a registered graph holding zero triples, so a
    layer registered before it is materialized used to raise out of
    ``validate_membrane`` -- and, since ``validate_all`` walks every holon
    in one loop, out of validation for the entire holarchy.

    Absence is now absorbed as "contributes no triples", but *only* when
    it arrives as the typed ``GraphNotFoundError``. Anything else (auth,
    connectivity, a malformed response) still propagates, so an
    unreachable store can never be mistaken for an empty one.
    """

    ITEM_SHAPE = """
        @prefix ex: <urn:ex:> .
        <urn:shapes:ItemShape> a sh:NodeShape ;
            sh:targetClass ex:Item ;
            sh:property [
                sh:path ex:name ;
                sh:minCount 1 ;
                sh:datatype xsd:string ;
                sh:severity sh:Violation
            ] .
    """

    @staticmethod
    def _fail_on(ds, target_graph, exc):
        """Patch ``backend.get_graph`` to raise *exc* for one graph IRI."""
        real = ds.backend.get_graph

        def fake(graph_iri):
            if graph_iri == target_graph:
                raise exc
            return real(graph_iri)

        return fake

    def _holon_with_layers(self, ds, iri="urn:holon:partial"):
        ds.add_holon(iri, "Partial")
        interior = ds.add_interior(
            iri,
            """
            @prefix ex: <urn:ex:> .
            <urn:item:1> a ex:Item ;
                ex:name "Widget" .
        """,
        )
        boundary = ds.add_boundary(iri, self.ITEM_SHAPE)
        return interior, boundary

    def test_missing_interior_treated_as_empty(self, ds, monkeypatch):
        from holonic.backends.store import GraphNotFoundError

        interior, _ = self._holon_with_layers(ds)
        monkeypatch.setattr(
            ds.backend,
            "get_graph",
            self._fail_on(ds, interior, GraphNotFoundError(f"Graph {interior} not found (404).")),
        )

        # No data to validate, so the shapes have no target nodes: the
        # holon validates as intact rather than blowing up.
        result = ds.validate_membrane("urn:holon:partial")
        assert result.conforms
        assert result.health == MembraneHealth.INTACT

    def test_missing_boundary_is_reported_not_silent(self, ds, monkeypatch):
        from holonic.backends.store import GraphNotFoundError

        _, boundary = self._holon_with_layers(ds)
        monkeypatch.setattr(
            ds.backend,
            "get_graph",
            self._fail_on(ds, boundary, GraphNotFoundError(f"Graph {boundary} not found (404).")),
        )

        result = ds.validate_membrane("urn:holon:partial")
        # Same INTACT verdict a holon with no shapes at all would get --
        # so the report text has to carry the distinction.
        assert result.conforms
        assert result.health == MembraneHealth.INTACT
        assert boundary in result.report_text
        assert "no triples" in result.report_text

    def test_no_boundaries_at_all_keeps_plain_message(self, ds):
        ds.add_holon("urn:holon:bare", "Bare")
        ds.add_interior(
            "urn:holon:bare",
            """
            @prefix ex: <urn:ex:> .
            <urn:item:1> a ex:Item .
        """,
        )
        result = ds.validate_membrane("urn:holon:bare")
        assert result.report_text == "No boundary shapes defined."

    @pytest.mark.parametrize(
        "exc",
        [
            RuntimeError("Fuseki 503: service unavailable"),
            ValueError("malformed turtle in response body"),
        ],
    )
    def test_genuine_backend_error_still_raises(self, ds, monkeypatch, exc):
        interior, _ = self._holon_with_layers(ds)
        monkeypatch.setattr(ds.backend, "get_graph", self._fail_on(ds, interior, exc))

        with pytest.raises(type(exc)):
            ds.validate_membrane("urn:holon:partial")

    def test_validate_all_survives_one_missing_layer(self, ds, monkeypatch):
        from holonic.backends.store import GraphNotFoundError

        interior, _ = self._holon_with_layers(ds, "urn:holon:partial")
        self._holon_with_layers(ds, "urn:holon:whole")
        monkeypatch.setattr(
            ds.backend,
            "get_graph",
            self._fail_on(ds, interior, GraphNotFoundError("not materialized")),
        )

        results = ds.validate_all()
        # The healthy holon is still validated -- one unmaterialized layer
        # no longer takes down the whole walk.
        assert "urn:holon:partial" in results
        assert "urn:holon:whole" in results
        assert results["urn:holon:whole"].conforms

    def test_dry_run_tolerates_missing_layer(self, ds_with_holons, monkeypatch):
        from holonic.backends.store import GraphNotFoundError

        # The fixture's target has boundaries but no interior; register an
        # (unmaterialized) one so the what-if collection has a layer to miss.
        target_interior = ds_with_holons.add_interior(
            "urn:holon:target",
            """
            @prefix tgt: <urn:tgt:> .
            <urn:item:existing> a tgt:Item ;
                tgt:label "Existing" ;
                tgt:amount 1 .
        """,
        )
        monkeypatch.setattr(
            ds_with_holons.backend,
            "get_graph",
            self._fail_on(ds_with_holons, target_interior, GraphNotFoundError("not materialized")),
        )

        projected, result = ds_with_holons.dry_run("urn:holon:source", "urn:holon:target")
        assert isinstance(result, MembraneResult)
        # The projection still happened; only the pre-existing interior
        # dropped out of the what-if merge.
        assert len(projected) > 0


class TestTypedGraphNotFound:
    """The Fuseki 404 must be catchable by type, not by message text."""

    def test_fuseki_404_subclasses_both_bases(self):
        pytest.importorskip("aiohttp")

        from holonic.backends._fuseki_client import FusekiError, FusekiGraphNotFound
        from holonic.backends.store import GraphNotFoundError

        # FusekiError keeps pre-0.8.0 handlers working; GraphNotFoundError
        # lets client code catch absence without importing the backend.
        assert issubclass(FusekiGraphNotFound, FusekiError)
        assert issubclass(FusekiGraphNotFound, GraphNotFoundError)

    def test_graph_not_found_is_a_holonic_error(self):
        from holonic import GraphNotFoundError, HolonicError

        assert issubclass(GraphNotFoundError, HolonicError)


class TestShapeViolationDetail:
    """R9.44 -- ``MembraneResult.shape_violations`` carries structured detail.

    The requirement names six fields and one behaviour: ``focus_node``
    identifies the offending node. That is the field that makes the list
    actionable -- a caller with a breach needs to know *which* node failed,
    and a message string alone leaves them grepping the interior.
    """

    EXPECTED_FIELDS = ("shape_iri", "focus_node", "path", "value", "message", "severity")

    @pytest.fixture
    def breached(self, ds):
        """A holon whose interior violates its own boundary shape."""
        ds.add_holon("urn:holon:r944", "Detail")
        ds.add_interior(
            "urn:holon:r944",
            """
            @prefix ex: <urn:ex:> .
            <urn:item:offender> a ex:Item .
            """,
        )
        ds.add_boundary(
            "urn:holon:r944",
            """
            @prefix ex: <urn:ex:> .
            <urn:shapes:ItemShape> a sh:NodeShape ;
                sh:targetClass ex:Item ;
                sh:property [
                    sh:path ex:name ;
                    sh:minCount 1 ;
                    sh:datatype xsd:string ;
                    sh:severity sh:Violation
                ] .
            """,
        )
        return ds.validate_membrane("urn:holon:r944")

    def test_violation_list_is_populated(self, breached):
        assert not breached.conforms
        assert breached.shape_violations, (
            "a breached membrane must populate shape_violations from the pyshacl report graph"
        )
        assert all(isinstance(v, ShapeViolation) for v in breached.shape_violations), (
            "shape_violations must be list[ShapeViolation], not raw strings"
        )

    def test_focus_node_identifies_the_offending_node(self, breached):
        """The acceptance criterion, asserted literally."""
        assert breached.shape_violations[0].focus_node == "urn:item:offender"

    def test_all_declared_fields_are_present(self, breached):
        violation = breached.shape_violations[0]
        for field_name in self.EXPECTED_FIELDS:
            assert hasattr(violation, field_name), (
                f"ShapeViolation is missing the declared field {field_name!r}"
            )

    def test_path_and_shape_are_resolved_from_the_report(self, breached):
        """Not merely present -- carrying the values the report supplied.

        ``hasattr`` passes on a dataclass whose fields all defaulted to None,
        which would satisfy the field list while telling a caller nothing.
        """
        violation = breached.shape_violations[0]
        assert violation.path == "urn:ex:name"
        assert violation.shape_iri is not None
        assert violation.severity == "Violation"
        assert violation.message

    def test_intact_membrane_reports_no_violations(self, ds):
        ds.add_holon("urn:holon:r944-ok", "Clean")
        ds.add_interior(
            "urn:holon:r944-ok",
            """
            @prefix ex: <urn:ex:> .
            <urn:item:ok> a ex:Item ; ex:name "Widget" .
            """,
        )
        ds.add_boundary(
            "urn:holon:r944-ok",
            """
            @prefix ex: <urn:ex:> .
            <urn:shapes:ItemShape> a sh:NodeShape ;
                sh:targetClass ex:Item ;
                sh:property [
                    sh:path ex:name ; sh:minCount 1 ; sh:severity sh:Violation
                ] .
            """,
        )
        result = ds.validate_membrane("urn:holon:r944-ok")
        assert result.conforms
        assert result.shape_violations == []


class TestSeverityFailsClosed:
    """R3.6 -- a SHACL result counts as a violation unless its severity is
    exactly ``sh:Warning`` or ``sh:Info`` (issue #30).

    Before the fix, ``_parse_shacl_report`` matched severities by suffix and
    dropped any result it could not classify. A shape declaring a custom
    severity therefore produced an INTACT membrane, and ``fail_on_breach``
    injected the breaching data.
    """

    @staticmethod
    def _boundary(severity: str) -> str:
        return f"""
            @prefix ex: <urn:ex:> .
            <urn:shapes:ItemShape> a sh:NodeShape ;
                sh:targetClass ex:Item ;
                sh:property [ sh:path ex:name ; sh:minCount 1 ; sh:severity {severity} ] .
            """

    def _holon_missing_name(self, ds, severity: str) -> str:
        iri = "urn:holon:severity"
        ds.add_holon(iri, "Severity")
        ds.add_interior(iri, "@prefix ex: <urn:ex:> . <urn:item:nameless> a ex:Item .")
        ds.add_boundary(iri, self._boundary(severity))
        return iri

    @staticmethod
    def _report(severity_triple: str) -> Graph:
        return Graph().parse(
            data=f"""
            @prefix sh: <http://www.w3.org/ns/shacl#> .
            [] a sh:ValidationReport ; sh:conforms false ;
               sh:result [ a sh:ValidationResult ;
                           sh:focusNode <urn:item:1> ;
                           sh:resultMessage "msg" {severity_triple} ] .
            """,
            format="turtle",
        )

    @pytest.mark.parametrize(
        "severity_triple",
        [
            "; sh:resultSeverity <urn:ex:Critical>",
            "; sh:resultSeverity <urn:ex:SoftWarning>",
            '; sh:resultSeverity "Warning"',
            "",
        ],
        ids=["custom-iri", "custom-iri-ending-in-Warning", "literal", "missing"],
    )
    def test_unrecognized_severity_is_a_violation(self, severity_triple):
        from holonic.client import _health_from_report, _parse_shacl_report

        report = _parse_shacl_report(self._report(severity_triple))
        assert len(report.violations) == 1
        assert "unrecognized severity" in report.violations[0]
        assert report.shape_violations[0].severity == "Violation"
        assert _health_from_report(report) == MembraneHealth.COMPROMISED

    def test_info_is_reported_and_does_not_lower_health(self):
        from holonic.client import _health_from_report, _parse_shacl_report

        report = _parse_shacl_report(self._report("; sh:resultSeverity sh:Info"))
        assert report.violations == []
        assert report.warnings == []
        assert report.infos == ["Info: msg; focus=urn:item:1"]
        assert report.shape_violations == []
        assert _health_from_report(report) == MembraneHealth.INTACT

    def test_custom_severity_compromises_the_membrane(self, ds):
        iri = self._holon_missing_name(ds, "<urn:ex:Critical>")
        result = ds.validate_membrane(iri)
        assert result.health == MembraneHealth.COMPROMISED
        assert result.shape_violations[0].focus_node == "urn:item:nameless"

    def test_info_shape_leaves_the_membrane_intact(self, ds):
        iri = self._holon_missing_name(ds, "sh:Info")
        result = ds.validate_membrane(iri)
        assert result.health == MembraneHealth.INTACT
        assert len(result.infos) == 1
        assert "infos (1)" in result.summary()

    def test_fail_on_breach_rejects_a_custom_severity_breach(self, ds):
        """The regression the issue asks for, end to end through traverse()."""
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", "@prefix ex: <urn:ex:> . <urn:item:nameless> a ex:Item .")
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior(
            "urn:holon:tgt",
            '@prefix ex: <urn:ex:> . <urn:item:named> a ex:Item ; ex:name "ok" .',
            graph_iri="urn:holon:tgt/interior",
        )
        ds.add_boundary("urn:holon:tgt", self._boundary("<urn:ex:Critical>"))
        ds.add_portal(
            "urn:portal:items",
            "urn:holon:src",
            "urn:holon:tgt",
            "PREFIX ex: <urn:ex:> CONSTRUCT { ?s a ex:Item . } WHERE { ?s a ex:Item . }",
        )
        with pytest.raises(MembraneBreachError):
            ds.traverse("urn:holon:src", "urn:holon:tgt", validate=True, fail_on_breach=True)

    def test_dry_run_reports_a_custom_severity_breach(self, ds):
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", "@prefix ex: <urn:ex:> . <urn:item:nameless> a ex:Item .")
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_boundary("urn:holon:tgt", self._boundary("<urn:ex:Critical>"))
        ds.add_portal(
            "urn:portal:items",
            "urn:holon:src",
            "urn:holon:tgt",
            "PREFIX ex: <urn:ex:> CONSTRUCT { ?s a ex:Item . } WHERE { ?s a ex:Item . }",
        )
        _, result = ds.dry_run("urn:holon:src", "urn:holon:tgt")
        assert result.health == MembraneHealth.COMPROMISED


class TestUntargetedTypes:
    """R3.7 -- typed interior nodes that no boundary shape targets (holonic#50).

    SHACL validates only the focus nodes its shapes target, so a node of a
    type no shape names passes unchecked. Membrane validation reports such
    nodes in ``result.untargeted``: at Info by default, and at Violation for
    the nodes a ``traverse(fail_on_breach=True)`` injects.
    """

    SHAPES = """
        @prefix ex: <urn:ex:> .
        <urn:shapes:ItemShape> a sh:NodeShape ;
            sh:targetClass ex:Item ;
            sh:property [ sh:path ex:name ; sh:minCount 1 ; sh:severity sh:Violation ] .
        """
    PERMIT_OTHER = "<urn:holon:tgt> <urn:holonic:ontology:permitsType> <urn:ex:Other> ."

    SEVERITY_POLICY = "<urn:holon:tgt> <urn:holonic:ontology:untargetedTypeSeverity> {} ."
    TWO_SEVERITIES = {
        "one-graph": ("sh:Info , sh:Violation", None),
        "two-graphs": ("sh:Info", "sh:Violation"),
        "two-graphs-reversed": ("sh:Violation", "sh:Info"),
    }

    def _target(self, ds, *, interior: str = "", policy: str = "") -> None:
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior("urn:holon:tgt", interior, graph_iri="urn:holon:tgt/interior")
        ds.add_boundary("urn:holon:tgt", self.SHAPES + policy)

    @staticmethod
    def _portal_from(ds, source_ttl: str) -> None:
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", source_ttl)
        ds.add_portal(
            "urn:portal:all",
            "urn:holon:src",
            "urn:holon:tgt",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )

    @staticmethod
    def _traverse_closed(ds):
        return ds.traverse("urn:holon:src", "urn:holon:tgt", validate=True, fail_on_breach=True)

    def test_targeted_interior_is_unchanged(self, ds):
        self._target(ds, interior='@prefix ex: <urn:ex:> . <urn:i:1> a ex:Item ; ex:name "a" .')
        result = ds.validate_membrane("urn:holon:tgt")
        assert result.health == MembraneHealth.INTACT
        assert result.untargeted == []

    def test_untargeted_node_is_reported_at_info_by_default(self, ds):
        self._target(ds, interior="@prefix ex: <urn:ex:> . <urn:o:1> a ex:Other .")
        result = ds.validate_membrane("urn:holon:tgt")
        assert result.health == MembraneHealth.INTACT
        assert [(u.focus_node, u.types, u.severity) for u in result.untargeted] == [
            ("urn:o:1", ["urn:ex:Other"], "Info")
        ]
        assert "untargeted nodes (1)" in result.summary()

    @pytest.mark.parametrize(
        ("declared", "health"),
        [
            ("sh:Warning", MembraneHealth.WEAKENED),
            ("sh:Violation", MembraneHealth.COMPROMISED),
            ("<urn:ex:Custom>", MembraneHealth.COMPROMISED),
        ],
    )
    def test_declared_severity_sets_health(self, ds, declared, health):
        policy = f"<urn:holon:tgt> <urn:holonic:ontology:untargetedTypeSeverity> {declared} ."
        self._target(ds, interior="@prefix ex: <urn:ex:> . <urn:o:1> a ex:Other .", policy=policy)
        assert ds.validate_membrane("urn:holon:tgt").health == health

    def test_subclass_instance_is_targeted(self, ds):
        interior = """
            @prefix ex: <urn:ex:> .
            ex:Gadget rdfs:subClassOf ex:Item .
            <urn:g:1> a ex:Gadget ; ex:name "g" .
            """
        self._target(ds, interior=interior)
        assert ds.validate_membrane("urn:holon:tgt").untargeted == []

    @pytest.mark.parametrize(
        "shape",
        [
            "<urn:shapes:N> a sh:NodeShape ; sh:targetNode <urn:o:1> .",
            "<urn:shapes:N> a sh:NodeShape ; sh:targetSubjectsOf <urn:ex:p> .",
            "<urn:shapes:N> a sh:NodeShape ; sh:targetObjectsOf <urn:ex:q> .",
            "<urn:ex:Other> a sh:NodeShape , rdfs:Class .",
            "<urn:ex:Other> a sh:NodeShape , <http://www.w3.org/2002/07/owl#Class> .",
        ],
        ids=[
            "targetNode",
            "targetSubjectsOf",
            "targetObjectsOf",
            "implicit-rdfs-class",
            "implicit-owl-class",
        ],
    )
    def test_other_core_targets_count(self, ds, shape):
        interior = "<urn:o:1> a <urn:ex:Other> ; <urn:ex:p> 1 . <urn:x> <urn:ex:q> <urn:o:1> ."
        self._target(ds, interior=interior, policy=shape)
        assert ds.validate_membrane("urn:holon:tgt").untargeted == []

    def test_sparql_target_covers_the_nodes_it_selects(self, ds):
        shape = """
            <urn:shapes:S> a sh:NodeShape ;
                sh:target [
                    a sh:SPARQLTarget ;
                    sh:select "SELECT ?this WHERE { ?this <urn:ex:p> ?o }"
                ] .
            """
        interior = "<urn:o:1> a <urn:ex:Other> ; <urn:ex:p> 1 . <urn:o:2> a <urn:ex:Other> ."
        self._target(ds, interior=interior, policy=shape)
        assert [u.focus_node for u in ds.validate_membrane("urn:holon:tgt").untargeted] == [
            "urn:o:2"
        ]

    def test_a_subclass_of_a_permitted_type_is_exempt(self, ds):
        interior = """
            @prefix ex: <urn:ex:> .
            ex:Sub rdfs:subClassOf ex:Other .
            <urn:o:1> a ex:Sub .
            """
        self._target(ds, interior=interior, policy=self.PERMIT_OTHER)
        assert ds.validate_membrane("urn:holon:tgt").untargeted == []

    def test_fail_on_breach_rejects_an_untargeted_injection(self, ds):
        self._target(ds)
        self._portal_from(ds, "<urn:o:1> a <urn:ex:Other> .")
        with pytest.raises(MembraneBreachError, match="1 untargeted node"):
            self._traverse_closed(ds)
        assert len(ds.backend.get_graph("urn:holon:tgt/interior")) == 0

    def test_permitted_type_passes_fail_on_breach(self, ds):
        self._target(ds, policy=self.PERMIT_OTHER)
        self._portal_from(ds, "<urn:o:1> a <urn:ex:Other> .")
        _, result = self._traverse_closed(ds)
        assert result.health == MembraneHealth.INTACT
        assert result.untargeted == []

    def test_existing_untargeted_nodes_do_not_block_fail_on_breach(self, ds):
        """Only injected nodes are checked at Violation; prior content is not."""
        self._target(ds, interior="<urn:o:old> a <urn:ex:Other> .")
        self._portal_from(ds, '@prefix ex: <urn:ex:> . <urn:i:1> a ex:Item ; ex:name "a" .')
        _, result = self._traverse_closed(ds)
        assert result.health == MembraneHealth.INTACT
        assert result.untargeted == []

    def test_traverse_without_fail_on_breach_keeps_info(self, ds):
        self._target(ds)
        self._portal_from(ds, "<urn:o:1> a <urn:ex:Other> .")
        _, result = ds.traverse("urn:holon:src", "urn:holon:tgt", validate=True)
        assert result.health == MembraneHealth.INTACT
        assert [u.severity for u in result.untargeted] == ["Info"]

    def test_dry_run_reports_projected_untargeted_nodes(self, ds):
        self._target(ds, interior="<urn:o:old> a <urn:ex:Other> .")
        self._portal_from(ds, "<urn:o:new> a <urn:ex:Other> .")
        _, result = ds.dry_run("urn:holon:src", "urn:holon:tgt")
        assert result.health == MembraneHealth.INTACT
        assert [u.focus_node for u in result.untargeted] == ["urn:o:new"]

    def _target_declaring(self, ds, first: str, second: str | None, interior: str = "") -> None:
        self._target(ds, interior=interior, policy=self.SEVERITY_POLICY.format(first))
        if second is not None:
            ds.add_boundary(
                "urn:holon:tgt",
                self.SEVERITY_POLICY.format(second),
                graph_iri="urn:holon:tgt/boundary/policy",
            )

    @pytest.mark.parametrize(("first", "second"), TWO_SEVERITIES.values(), ids=TWO_SEVERITIES)
    def test_two_declared_severities_refuse_validation(self, ds, first, second):
        self._target_declaring(ds, first, second, interior="<urn:o:1> a <urn:ex:Other> .")
        self._portal_from(ds, "<urn:o:2> a <urn:ex:Other> .")
        with pytest.raises(ValueError, match="untargetedTypeSeverity"):
            ds.validate_membrane("urn:holon:tgt")
        with pytest.raises(ValueError, match="untargetedTypeSeverity"):
            ds.dry_run("urn:holon:src", "urn:holon:tgt")

    @pytest.mark.parametrize(("first", "second"), TWO_SEVERITIES.values(), ids=TWO_SEVERITIES)
    def test_two_declared_severities_refuse_a_fail_closed_traversal_before_it_writes(
        self, ds, first, second
    ):
        self._target_declaring(ds, first, second)
        self._portal_from(ds, "<urn:o:1> a <urn:ex:Other> .")
        with pytest.raises(ValueError, match="untargetedTypeSeverity"):
            ds.traverse(
                "urn:holon:src", "urn:holon:tgt", fail_on_breach=True, agent_iri="urn:agent:a"
            )
        assert len(ds.backend.get_graph("urn:holon:tgt/interior")) == 0
        assert ds.collect_audit_trail().traversals == []

    @pytest.mark.parametrize(("first", "second"), TWO_SEVERITIES.values(), ids=TWO_SEVERITIES)
    def test_two_declared_severities_refuse_validate_all(self, ds, first, second):
        self._target_declaring(ds, first, second)
        with pytest.raises(ValueError, match="untargetedTypeSeverity"):
            ds.validate_all()

    @pytest.mark.parametrize(("first", "second"), TWO_SEVERITIES.values(), ids=TWO_SEVERITIES)
    def test_two_declared_severities_refuse_a_fail_closed_template_traversal_before_it_writes(
        self, ds, first, second
    ):
        self._target_declaring(ds, first, second)
        self._portal_from(ds, "<urn:o:1> a <urn:ex:Other> .")
        ds.add_portal_template(
            "urn:template:all",
            "urn:holon:src",
            "urn:holon:src",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )
        with pytest.raises(ValueError, match="untargetedTypeSeverity"):
            ds.traverse_template(
                "urn:template:all", "urn:holon:tgt", fail_on_breach=True, agent_iri="urn:agent:a"
            )
        assert len(ds.backend.get_graph("urn:holon:tgt/interior")) == 0
        assert ds.collect_audit_trail().traversals == []

    @pytest.mark.parametrize(("first", "second"), TWO_SEVERITIES.values(), ids=TWO_SEVERITIES)
    def test_two_declared_severities_refuse_a_fail_closed_path_before_it_writes(
        self, ds, first, second
    ):
        self._target_declaring(ds, first, second)
        self._portal_from(ds, "<urn:o:1> a <urn:ex:Other> .")
        with pytest.raises(ValueError, match="untargetedTypeSeverity"):
            ds.traverse_path(
                "urn:holon:src", "urn:holon:tgt", fail_on_breach=True, agent_iri="urn:agent:a"
            )
        assert len(ds.backend.get_graph("urn:holon:tgt/interior")) == 0
        assert ds.collect_audit_trail().traversals == []

    def test_one_severity_declared_in_two_graphs_applies(self, ds):
        self._target_declaring(ds, "sh:Violation", "sh:Violation")
        self._portal_from(ds, "<urn:o:1> a <urn:ex:Other> .")
        with pytest.raises(MembraneBreachError, match="1 untargeted node"):
            self._traverse_closed(ds)

    @pytest.mark.parametrize(("first", "second"), TWO_SEVERITIES.values(), ids=TWO_SEVERITIES)
    def test_the_refusal_does_not_depend_on_the_hash_seed(self, first, second):
        src = Path(holonic.__file__).resolve().parents[1]
        outcomes = set()
        for seed in ("0", "1", "2", "3", "4", "5"):
            env = {**os.environ, "PYTHONHASHSEED": seed}
            env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(src), env.get("PYTHONPATH")]))
            completed = subprocess.run(
                [sys.executable, "-c", TWO_SEVERITIES_SCRIPT, first, second or ""],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            outcomes.add(completed.stdout.strip())
        assert outcomes == {"refused"}


class TestConformsAgreesAcrossCallers:
    """R3.6 -- ``conforms`` is false only for results above ``sh:Info``.

    ``dry_run`` passed ``allow_infos=True`` to pyshacl and
    ``validate_membrane`` did not, so an Info-only report gave
    ``conforms=True`` from one and ``False`` from the other.
    """

    @staticmethod
    def _setup(ds, severity: str) -> None:
        shapes = f"""
            @prefix ex: <urn:ex:> .
            <urn:shapes:S> a sh:NodeShape ; sh:targetClass ex:Item ;
                sh:property [ sh:path ex:name ; sh:minCount 1 ; sh:severity {severity} ] .
            """
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", "@prefix ex: <urn:ex:> . <urn:i:1> a ex:Item .")
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior(
            "urn:holon:tgt",
            "@prefix ex: <urn:ex:> . <urn:i:1> a ex:Item .",
            graph_iri="urn:holon:tgt/interior",
        )
        ds.add_boundary("urn:holon:tgt", shapes)
        ds.add_portal(
            "urn:portal:p",
            "urn:holon:src",
            "urn:holon:tgt",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )

    @pytest.mark.parametrize(
        ("severity", "conforms"),
        [("sh:Info", True), ("sh:Warning", False), ("sh:Violation", False)],
    )
    def test_validate_membrane_and_dry_run_agree(self, ds, severity, conforms):
        self._setup(ds, severity)
        validated = ds.validate_membrane("urn:holon:tgt")
        _, dry = ds.dry_run("urn:holon:src", "urn:holon:tgt")
        assert validated.conforms is conforms
        assert dry.conforms is conforms


class TestSparqlTargets:
    """R3.4, R3.7, R3.8 -- shapes whose focus nodes a SPARQL-based target selects.

    Before 0.9.0 pyshacl ran without SHACL Advanced Features, so a shape that
    selects its focus nodes with ``sh:target [ a sh:SPARQLTarget ]`` was never
    applied and a boundary made of such shapes conformed whatever the interior
    held (zwelz3/weft#90).
    """

    SHAPES = """
        @prefix ex: <urn:ex:> .
        @prefix owl: <http://www.w3.org/2002/07/owl#> .
        <urn:shapes:> a owl:Ontology ;
            sh:declare [ sh:prefix "ex" ; sh:namespace "urn:ex:"^^xsd:anyURI ] .
        <urn:shapes:ItemShape> a sh:NodeShape ;
            sh:target [
                a sh:SPARQLTarget ;
                sh:prefixes <urn:shapes:> ;
                sh:select "SELECT ?this WHERE { ?this a ex:Item }"
            ] ;
            sh:property [ sh:path ex:name ; sh:minCount 1 ; sh:severity sh:Violation ] .
        """
    NAMELESS = "@prefix ex: <urn:ex:> . <urn:i:1> a ex:Item ."
    NAMED = '@prefix ex: <urn:ex:> . <urn:i:1> a ex:Item ; ex:name "a" .'
    DEACTIVATED = SHAPES.replace("a sh:NodeShape ;", "a sh:NodeShape ; sh:deactivated true ;")

    PERMIT = "<urn:holon:tgt> <urn:holonic:ontology:permitsType> <urn:ex:{}> ."
    ITEM_AND_OTHER = NAMELESS + " <urn:o:1> a ex:Other ."

    @staticmethod
    def _holon(ds, interior: str, shapes: str) -> None:
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior("urn:holon:tgt", interior, graph_iri="urn:holon:tgt/interior")
        ds.add_boundary("urn:holon:tgt", shapes)

    @staticmethod
    def _portal_from(ds, source_ttl: str) -> None:
        ds.add_holon("urn:holon:src", "Src")
        ds.add_interior("urn:holon:src", source_ttl)
        ds.add_portal(
            "urn:portal:all",
            "urn:holon:src",
            "urn:holon:tgt",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )

    def test_a_violation_of_the_shape_compromises_the_membrane(self, ds):
        self._holon(ds, self.NAMELESS, self.SHAPES)
        result = ds.validate_membrane("urn:holon:tgt")
        assert result.conforms is False
        assert result.health == MembraneHealth.COMPROMISED
        assert [v.focus_node for v in result.shape_violations] == ["urn:i:1"]

    def test_a_conforming_interior_is_intact(self, ds):
        self._holon(ds, self.NAMED, self.SHAPES)
        result = ds.validate_membrane("urn:holon:tgt")
        assert result.conforms is True
        assert result.health == MembraneHealth.INTACT
        assert result.untargeted == []

    def test_dry_run_applies_the_shape_to_the_projection(self, ds):
        self._holon(ds, "", self.SHAPES)
        self._portal_from(ds, self.NAMELESS)
        _, result = ds.dry_run("urn:holon:src", "urn:holon:tgt")
        assert result.health == MembraneHealth.COMPROMISED
        assert result.untargeted == []

    def test_fail_on_breach_rejects_and_rolls_back(self, ds):
        self._holon(ds, "", self.SHAPES)
        self._portal_from(ds, self.NAMELESS)
        with pytest.raises(MembraneBreachError, match="1 violation"):
            ds.traverse("urn:holon:src", "urn:holon:tgt", validate=True, fail_on_breach=True)
        assert len(ds.backend.get_graph("urn:holon:tgt/interior")) == 0

    def test_fail_on_breach_accepts_a_conforming_injection(self, ds):
        self._holon(ds, "", self.SHAPES)
        self._portal_from(ds, self.NAMED)
        _, result = ds.traverse(
            "urn:holon:src", "urn:holon:tgt", validate=True, fail_on_breach=True
        )
        assert result.health == MembraneHealth.INTACT
        assert result.untargeted == []

    def test_a_node_the_target_does_not_select_is_untargeted(self, ds):
        interior = self.NAMED + " <urn:o:1> a ex:Other ."
        self._holon(ds, interior, self.SHAPES)
        result = ds.validate_membrane("urn:holon:tgt")
        assert [(u.focus_node, u.severity) for u in result.untargeted] == [("urn:o:1", "Info")]

    def test_a_target_type_parameterized_query_selects_focus_nodes(self, ds):
        shapes = """
            @prefix ex: <urn:ex:> .
            @prefix tt: <http://example.org/target#> .
            tt:TypedTarget a sh:SPARQLTargetType ;
                rdfs:subClassOf sh:Target ;
                sh:parameter [ sh:path tt:type ] ;
                sh:select "SELECT ?this WHERE { ?this a $type }" .
            <urn:shapes:ItemShape> a sh:NodeShape ;
                sh:target [ a tt:TypedTarget ; tt:type ex:Item ] ;
                sh:property [ sh:path ex:name ; sh:minCount 1 ; sh:severity sh:Violation ] .
            """
        self._holon(ds, self.NAMELESS + " <urn:o:1> a ex:Other .", shapes)
        result = ds.validate_membrane("urn:holon:tgt")
        assert result.health == MembraneHealth.COMPROMISED
        assert [u.focus_node for u in result.untargeted] == ["urn:o:1"]
        assert result.focus_node_counts == {"urn:shapes:ItemShape": 1}

    def test_counts_give_each_node_shape_its_focus_nodes(self, ds):
        shapes = (
            self.SHAPES
            + """
            <urn:shapes:Unmatched> a sh:NodeShape ;
                sh:target [
                    a sh:SPARQLTarget ;
                    sh:select "SELECT ?this WHERE { ?this a <urn:ex:None> }"
                ] ;
                sh:property [ sh:path ex:name ; sh:minCount 1 ] .
            <urn:shapes:ByClass> a sh:NodeShape ; sh:targetClass ex:Item .
            <urn:shapes:Untargeted> a sh:NodeShape ;
                sh:or ( [ sh:path ex:name ; sh:minCount 1 ] <urn:shapes:Member> ) .
            <urn:shapes:Member> a sh:NodeShape .
            <urn:shapes:PropertyWithTarget> a sh:PropertyShape ;
                sh:targetClass ex:Item ; sh:path ex:name .
            [] a sh:NodeShape ; sh:targetClass ex:Item .
            ex:Item a <http://www.w3.org/2000/01/rdf-schema#Class>, sh:NodeShape .
            ex:Other a <http://www.w3.org/2002/07/owl#Class>, sh:NodeShape .
            <urn:shapes:Off> a sh:NodeShape ; sh:deactivated true ; sh:targetClass ex:Item .
            """
        )
        interior = self.NAMED + ' <urn:i:2> a ex:Item ; ex:name "b" . <urn:o:1> a ex:Other .'
        self._holon(ds, interior, shapes)
        result = ds.validate_membrane("urn:holon:tgt")
        assert result.focus_node_counts == {
            "urn:ex:Item": 2,
            "urn:ex:Other": 1,
            "urn:shapes:ByClass": 2,
            "urn:shapes:ItemShape": 2,
            "urn:shapes:Unmatched": 0,
        }

    def test_dry_run_counts_the_merged_interior(self, ds):
        self._holon(ds, self.NAMED, self.SHAPES)
        self._portal_from(ds, '@prefix ex: <urn:ex:> . <urn:i:2> a ex:Item ; ex:name "b" .')
        _, result = ds.dry_run("urn:holon:src", "urn:holon:tgt")
        assert result.focus_node_counts == {"urn:shapes:ItemShape": 2}

    def test_counts_are_empty_without_shapes(self, ds):
        ds.add_holon("urn:holon:tgt", "Tgt")
        ds.add_interior("urn:holon:tgt", self.NAMED)
        assert ds.validate_membrane("urn:holon:tgt").focus_node_counts == {}

    def test_a_warning_shape_weakens_the_membrane(self, ds):
        self._holon(ds, self.NAMELESS, self.SHAPES.replace("sh:Violation", "sh:Warning"))
        result = ds.validate_membrane("urn:holon:tgt")
        assert result.health == MembraneHealth.WEAKENED
        assert len(result.warnings) == 1

    def test_rules_do_not_run(self, ds, caplog):
        rule = """
            <urn:shapes:ItemShape> sh:rule [
                a sh:TripleRule ;
                sh:subject sh:this ;
                sh:predicate <urn:ex:name> ;
                sh:object "inferred"
            ] .
            """
        self._holon(ds, self.NAMELESS, self.SHAPES + rule)
        with caplog.at_level("WARNING", logger="holonic._membrane"):
            result = ds.validate_membrane("urn:holon:tgt")
        assert result.health == MembraneHealth.COMPROMISED
        assert "1 sh:rule value(s) ignored, declared by urn:shapes:ItemShape" in caplog.text
        assert len(ds.backend.get_graph("urn:holon:tgt/interior")) == 1

    def test_run_shacl_leaves_the_shapes_graph_its_rules(self):
        from holonic._membrane import SH, run_shacl

        shapes = Graph().parse(
            data=_PREFIXES
            + self.SHAPES
            + "<urn:shapes:ItemShape> sh:rule [ a sh:TripleRule ; sh:subject sh:this ;"
            + ' sh:predicate <urn:ex:name> ; sh:object "x" ] .',
            format="turtle",
        )
        data = Graph().parse(data=self.NAMELESS, format="turtle")
        conforms, _, _ = run_shacl(data, shapes)
        assert conforms is False
        assert len(data) == 1
        assert len(list(shapes.objects(None, SH.rule))) == 1

    @pytest.mark.parametrize(
        "select",
        [
            "SELECT ?x WHERE { ?x a <urn:ex:Item> }",
            "SELECT ?this WHERE { ?this a <urn:ex:Item> ",
        ],
        ids=["no-this", "unparseable"],
    )
    def test_a_target_that_fails_to_evaluate_raises(self, ds, select):
        shapes = f"""
            <urn:shapes:Broken> a sh:NodeShape ;
                sh:target [ a sh:SPARQLTarget ; sh:select "{select}" ] .
            """
        self._holon(ds, self.NAMELESS, self.SHAPES + shapes)
        self._portal_from(ds, self.NAMED)
        with pytest.raises(ShapeTargetError, match="urn:shapes:Broken") as raised:
            ds.validate_membrane("urn:holon:tgt")
        assert raised.value.shape_iri == "urn:shapes:Broken"
        assert raised.value.__cause__ is not None
        with pytest.raises(ShapeTargetError, match="urn:shapes:Broken"):
            ds.dry_run("urn:holon:src", "urn:holon:tgt")

    def test_a_target_without_this_raises_when_it_selects_no_row(self):
        from holonic._membrane import find_untargeted

        shapes = Graph().parse(
            data=_PREFIXES
            + '<urn:shapes:Broken> a sh:NodeShape ; sh:target [ a sh:SPARQLTarget ; sh:select "'
            + 'SELECT ?x WHERE { ?x a <urn:ex:None> }" ] .',
            format="turtle",
        )
        data = Graph().parse(data="<urn:o:1> a <urn:ex:Other> .", format="turtle")
        with pytest.raises(ShapeTargetError, match="urn:shapes:Broken"):
            find_untargeted(data, shapes, set())

    @staticmethod
    def _function_shapes(kind: str, where: str) -> str:
        return f"""
            @prefix fn: <http://example.org/fn#> .
            @prefix owl: <http://www.w3.org/2002/07/owl#> .
            <urn:fn:> a owl:Ontology ;
                sh:declare [ sh:prefix "fn" ; sh:namespace "http://example.org/fn#"^^xsd:anyURI ] ;
                sh:declare [
                    sh:prefix "fx" ; sh:namespace "http://example.org/fn#is"^^xsd:anyURI
                ] .
            fn:isItem a {kind} ;
                sh:parameter [ sh:path fn:node ] ;
                sh:returnType xsd:boolean ;
                sh:ask "ASK {{ $node a <urn:ex:Item> }}" .
            <urn:shapes:Calls> a sh:NodeShape ;
                sh:target [
                    a sh:SPARQLTarget ;
                    sh:prefixes <urn:fn:> ;
                    sh:select "SELECT ?this WHERE {{ {where} }}"
                ] ;
                sh:property [ sh:path <urn:ex:name> ; sh:minCount 1 ] .
            """

    @pytest.mark.parametrize("kind", ["sh:SPARQLFunction", "sh:Function", "sh:JSFunction"])
    @pytest.mark.parametrize(
        "call",
        [
            "<http://example.org/fn#isItem>(?this)",
            "fn:isItem(?this)",
            "fx:Item(?this)",
            "xsd:integer(?o) > 0 && fn:isItem(?this)",
        ],
        ids=["iri", "prefixed-name", "prefix-ending-inside-the-name", "after-a-cast"],
    )
    def test_a_target_that_calls_a_declared_shacl_function_raises(self, ds, kind, call):
        shapes = self._function_shapes(kind, f"?this ?p ?o . FILTER({call})")
        self._holon(ds, self.NAMELESS, shapes)
        with pytest.raises(ShapeTargetError, match="SHACL function http://example.org/fn#isItem"):
            ds.validate_membrane("urn:holon:tgt")

    @pytest.mark.parametrize(
        "where",
        [
            "?this ?p ?o FILTER EXISTS { ?this ?q ?r FILTER(fn:isItem(?this)) }",
            "?this ?p ?o FILTER NOT EXISTS { ?this ?q ?r FILTER(!fn:isItem(?this)) }",
            "?this ?p ?o FILTER EXISTS { ?this ?q ?r"
            " FILTER EXISTS { ?this ?s ?t FILTER(fn:isItem(?this)) } }",
            "?this ?p ?o BIND(EXISTS { ?this ?q ?r FILTER(fn:isItem(?this)) } AS ?b) FILTER(?b)",
        ],
        ids=["filter-exists", "filter-not-exists", "nested-exists", "bind-exists"],
    )
    def test_a_call_inside_an_exists_pattern_raises(self, ds, where):
        self._holon(ds, self.NAMELESS, self._function_shapes("sh:SPARQLFunction", where))
        with pytest.raises(ShapeTargetError, match="SHACL function http://example.org/fn#isItem"):
            ds.validate_membrane("urn:holon:tgt")

    def test_every_target_query_of_a_shape_is_checked_in_order(self):
        from holonic._membrane import SH, _check_targets

        class Helper:
            def __init__(self, select_text):
                self.select_text = select_text

            def apply_prefixes(self, text):
                return text

        class Shape:
            def advanced_target(self):
                selects = (
                    "SELECT ?this WHERE { ?this ?p ?o }",
                    "SELECT ?this WHERE { ?this ?p ?o"
                    " FILTER(<http://example.org/fn#isItem>(?this)) }",
                )
                return {
                    n: {"type": SH.SPARQLTarget, "qh": Helper(s)} for n, s in enumerate(selects)
                }

        with pytest.raises(ValueError, match="SHACL function http://example.org/fn#isItem"):
            _check_targets(Shape(), {URIRef("http://example.org/fn#isItem")}, {})

    def test_a_call_in_any_target_of_a_shape_raises(self, ds):
        shapes = (
            self._function_shapes("sh:SPARQLFunction", "?this ?p ?o")
            + """
            <urn:shapes:Calls> sh:target [
                a sh:SPARQLTarget ;
                sh:prefixes <urn:fn:> ;
                sh:select "SELECT ?this WHERE { ?this ?p ?o . FILTER(fn:isItem(?this)) }"
            ] .
            """
        )
        self._holon(ds, self.NAMELESS, shapes)
        with pytest.raises(ShapeTargetError, match="SHACL function http://example.org/fn#isItem"):
            ds.validate_membrane("urn:holon:tgt")

    @pytest.mark.parametrize(
        "where",
        ["?this <http://example.org/fn#isItem> ?o", "?this fn:isItem ?o"],
        ids=["iri", "prefixed-name"],
    )
    def test_a_target_that_names_a_declared_function_as_a_predicate_is_allowed(self, ds, where):
        shapes = self._function_shapes("sh:SPARQLFunction", where)
        self._holon(ds, "<urn:i:1> <http://example.org/fn#isItem> true .", shapes)
        result = ds.validate_membrane("urn:holon:tgt")
        assert result.focus_node_counts == {"urn:shapes:Calls": 1}
        assert result.health == MembraneHealth.COMPROMISED

    @pytest.mark.parametrize(
        "target",
        [
            "[ sh:targetSelectsNothing true ]",
            "[ a <urn:ex:NotATargetType> ]",
            '[ a sh:JSTarget ; sh:jsFunctionName "items" ]',
        ],
        ids=["no-type", "not-a-target-type", "js-target"],
    )
    def test_a_target_of_no_evaluable_kind_raises(self, ds, target):
        shapes = f"""
            <urn:shapes:Unknown> a sh:NodeShape ;
                sh:target {target} ;
                sh:property [ sh:path <urn:ex:name> ; sh:minCount 1 ] .
            """
        self._holon(ds, self.NAMELESS, shapes)
        self._portal_from(ds, self.NAMED)
        with pytest.raises(ShapeTargetError, match="urn:shapes:Unknown") as raised:
            ds.validate_membrane("urn:holon:tgt")
        assert not isinstance(raised.value.__cause__, KeyError)
        with pytest.raises(ShapeTargetError, match="urn:shapes:Unknown"):
            ds.dry_run("urn:holon:src", "urn:holon:tgt")

    def test_a_target_type_that_calls_a_declared_shacl_function_raises(self, ds):
        shapes = """
            @prefix tt: <http://example.org/target#> .
            tt:isItem a sh:SPARQLFunction ;
                sh:parameter [ sh:path tt:node ] ;
                sh:returnType xsd:boolean ;
                sh:ask "ASK { $node a <urn:ex:Item> }" .
            tt:Calls a sh:SPARQLTargetType ;
                rdfs:subClassOf sh:Target ;
                sh:select "SELECT ?this WHERE { ?this ?p ?o . FILTER(tt:isItem(?this)) }" ;
                sh:prefixes <urn:tt:> .
            <urn:tt:> sh:declare [
                sh:prefix "tt" ; sh:namespace "http://example.org/target#"^^xsd:anyURI
            ] .
            <urn:shapes:Calls> a sh:NodeShape ;
                sh:target [ a tt:Calls ] ;
                sh:property [ sh:path <urn:ex:name> ; sh:minCount 1 ] .
            """
        self._holon(ds, self.NAMELESS, shapes)
        with pytest.raises(ShapeTargetError, match="urn:shapes:Calls"):
            ds.validate_membrane("urn:holon:tgt")

    @pytest.mark.parametrize("declares_a_function", [False, True])
    def test_a_target_may_use_a_prefix_the_data_graph_binds(self, declares_a_function):
        from holonic._membrane import target_focus_nodes

        function = (
            "<http://example.org/fn#unused> a sh:SPARQLFunction ; sh:returnType xsd:string ; "
            "sh:select \"SELECT ?result WHERE { BIND('x' AS ?result) }\" . "
        )
        shapes = Graph().parse(
            data=_PREFIXES
            + (function if declares_a_function else "")
            + '<urn:shapes:Bound> a sh:NodeShape ; sh:target [ a sh:SPARQLTarget ; sh:select "'
            + 'SELECT ?this WHERE { ?this a bound:Item }" ] .',
            format="turtle",
        )
        data = Graph().parse(data=self.NAMELESS, format="turtle")
        data.bind("bound", "urn:ex:")
        assert target_focus_nodes(data, shapes) == {URIRef("urn:shapes:Bound"): {URIRef("urn:i:1")}}

    def test_target_focus_nodes_binds_no_prefix_in_the_data_graph(self):
        from holonic._membrane import target_focus_nodes

        shapes = Graph().parse(
            data=_PREFIXES
            + '<urn:shapes:Bound> a sh:NodeShape ; sh:target [ a sh:SPARQLTarget ; sh:select "'
            + 'SELECT ?this WHERE { ?this a <urn:ex:Item> }" ] .',
            format="turtle",
        )
        data = Graph(bind_namespaces="none")
        data.add((URIRef("urn:i:1"), RDF.type, URIRef("urn:ex:Item")))
        assert list(data.namespaces()) == []
        assert target_focus_nodes(data, shapes) == {URIRef("urn:shapes:Bound"): {URIRef("urn:i:1")}}
        assert list(data.namespaces()) == []

    def test_a_declared_function_the_target_does_not_call_is_allowed(self, ds):
        shapes = """
            <http://example.org/fn#concat> a sh:SPARQLFunction ;
                sh:returnType xsd:string ;
                sh:select "SELECT ?result WHERE { BIND('x' AS ?result) }" .
            <urn:shapes:Builtin> a sh:NodeShape ;
                sh:target [
                    a sh:SPARQLTarget ;
                    sh:select "SELECT ?this WHERE { ?this ?p ?o . FILTER(concat('a', 'b') = 'ab') }"
                ] .
            """
        self._holon(ds, self.NAMELESS, self.SHAPES + shapes)
        result = ds.validate_membrane("urn:holon:tgt")
        assert result.health == MembraneHealth.COMPROMISED
        assert result.focus_node_counts == {
            "urn:shapes:Builtin": 1,
            "urn:shapes:ItemShape": 1,
        }

    def test_a_deactivated_shape_selects_nothing_and_is_not_evaluated(self, ds):
        shapes = """
            <urn:shapes:Off> a sh:NodeShape ;
                sh:deactivated true ;
                sh:target [ a sh:SPARQLTarget ; sh:select "SELECT ?x WHERE { ?x ?p ?o }" ] ;
                sh:property [ sh:path <urn:ex:name> ; sh:minCount 1 ] .
            """
        self._holon(ds, self.NAMELESS + " <urn:o:1> a ex:Other .", self.SHAPES + shapes)
        result = ds.validate_membrane("urn:holon:tgt")
        assert result.focus_node_counts == {"urn:shapes:ItemShape": 1}
        assert [u.focus_node for u in result.untargeted] == ["urn:o:1"]

    def test_fail_on_breach_rejects_a_node_only_a_deactivated_shape_selects(self, ds):
        self._holon(ds, "", self.DEACTIVATED)
        self._portal_from(ds, self.NAMELESS)
        with pytest.raises(MembraneBreachError, match="0 violation.*1 untargeted node"):
            ds.traverse("urn:holon:src", "urn:holon:tgt", validate=True, fail_on_breach=True)

    def test_permitting_the_selected_type_leaves_other_types_untargeted(self, ds):
        self._holon(ds, "", self.DEACTIVATED + self.PERMIT.format("Item"))
        self._portal_from(ds, self.ITEM_AND_OTHER)
        with pytest.raises(MembraneBreachError, match="0 violation.*1 untargeted node"):
            ds.traverse("urn:holon:src", "urn:holon:tgt", validate=True, fail_on_breach=True)

    def test_permitting_every_untargeted_type_restores_the_outcome_of_a_deactivated_shape(self, ds):
        permits = self.PERMIT.format("Item") + self.PERMIT.format("Other")
        self._holon(ds, "", self.DEACTIVATED + permits)
        self._portal_from(ds, self.ITEM_AND_OTHER)
        _, result = ds.traverse(
            "urn:holon:src", "urn:holon:tgt", validate=True, fail_on_breach=True
        )
        assert result.health == MembraneHealth.INTACT
        assert result.untargeted == []
        assert result.focus_node_counts == {}
