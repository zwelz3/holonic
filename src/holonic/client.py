"""Graph-native holonic dataset client.

HolonicDataset is a thin Python wrapper around a HolonicStore.
All state lives in the store as named graphs.  All discovery,
traversal, and validation use SPARQL against the store.
Python methods are convenience, not architecture.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Collection, Iterable
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple
from uuid import uuid4

from rdflib import Dataset, Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS, XSD

from holonic import sparql as Q
from holonic.backends.rdflib_backend import RdflibBackend
from holonic.backends.store import GraphNotFoundError, HolonicStore, ReadOnlyGraphError
from holonic.console_model import (
    ClassInstanceCount,
    GraphMetadata,
    HolonDetail,
    HolonSummary,
    NeighborhoodGraph,
    PortalDetail,
    PortalSummary,
    ProjectionPipelineSpec,
    ProjectionPipelineSummary,
)
from holonic.model import (
    AuditTrail,
    HolonInfo,
    MembraneHealth,
    MembraneResult,
    PortalInfo,
    PortalTemplateInfo,
    ShapeViolation,
    SurfaceReport,
    TraversalRecord,
    UntargetedNode,
    ValidationRecord,
)

log = logging.getLogger(__name__)

CGA = Namespace("urn:holonic:ontology:")
PROJ = Namespace("urn:holonic:projection:")
REGISTRY_GRAPH = "urn:holarchy:registry"
SH = Namespace("http://www.w3.org/ns/shacl#")

# TODO replace with namespace manager?
_KNOWN_PREFIX_STR = f"""@prefix rdf: <{RDF}> .
@prefix sh: <{SH}> .
@prefix rdfs: <{RDFS}> .
@prefix xsd: <{XSD}> .
"""

# Sentinel for distinguishing "not passed" from "passed as None"
_SENTINEL = object()


# ══════════════════════════════════════════════════════════════
# Module-level helpers for 0.3.5
# ══════════════════════════════════════════════════════════════


def classify_sparql(
    query: str,
) -> str:
    """Classify a SPARQL query by its form.

    Returns one of ``'select'``, ``'ask'``, ``'construct'``,
    ``'describe'``, or ``'update'``.

    Strips comments and string literals before matching the first
    keyword. Raises ``ValueError`` if the form cannot be determined.

    .. versionadded:: 0.7.0
    """
    import re

    # Strip comments and string literals
    cleaned = re.sub(r"#[^\n]*", "", query)
    cleaned = re.sub(r'""".*?"""', "", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"'''.*?'''", "", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r'"[^"]*"', "", cleaned)
    cleaned = re.sub(r"'[^']*'", "", cleaned)
    cleaned = cleaned.strip()

    upper = cleaned.upper()
    for form in ("SELECT", "ASK", "CONSTRUCT", "DESCRIBE"):
        if form in upper.split():
            return form.lower()
    for kw in ("INSERT", "DELETE", "LOAD", "CLEAR", "DROP", "CREATE", "COPY", "MOVE", "ADD"):
        if kw in upper.split():
            return "update"
    raise ValueError(f"Cannot classify SPARQL query: {query[:80]!r}")


# The characters a SPARQL or Turtle IRIREF excludes.
_IRIREF_EXCLUDED = frozenset('<>"{}|\\^`' + "".join(map(chr, range(0x21))))
# Those, and the controls U+007F to U+009F.
_IRI_UNSAFE = _IRIREF_EXCLUDED | frozenset(map(chr, range(0x7F, 0xA0)))


def _is_safe_iri(iri: str) -> bool:
    """Return True if :func:`_validate_iri` accepts *iri*."""
    return bool(iri) and not _IRI_UNSAFE.intersection(iri)


def _is_iriref(iri: str) -> bool:
    """Return True if *iri* is non-empty and can stand between ``<`` and ``>``
    in SPARQL or Turtle text.

    Unlike :func:`_is_safe_iri`, it accepts the controls U+007F to U+009F,
    which an IRIREF admits. It is the check for an IRI read back from the
    store, which a store written before 0.9.0 can hold with those controls.
    """
    return bool(iri) and not _IRIREF_EXCLUDED.intersection(iri)


def _bind_stored_iri(iri: str, param_name: str = "iri") -> URIRef:
    """Return an IRI read back from the store as an ``rdflib.URIRef`` binding value.

    Raises ``ValueError`` if :func:`_is_iriref` rejects *iri*.
    """
    if not _is_iriref(iri):
        raise ValueError(f"{param_name} cannot be written as a SPARQL IRI: {iri!r}")
    return URIRef(iri)


def _validate_iri(iri: str, param_name: str = "iri") -> None:
    """Raise ``ValueError`` if *iri* contains characters that would
    break Turtle/SPARQL interpolation or is empty.
    """
    if not iri:
        raise ValueError(f"{param_name} must be a non-empty string")
    bad = _IRI_UNSAFE.intersection(iri)
    if bad:
        escaped = ", ".join(repr(c) for c in sorted(bad))
        raise ValueError(
            f"{param_name} contains characters unsafe for RDF serialization: {escaped}"
        )


def validate_iri(iri: str) -> None:
    r"""Validate an IRI for safe use in SPARQL/Turtle interpolation.

    Raises ``ValueError`` if the IRI is empty or contains a character
    that a SPARQL or Turtle ``IRIREF`` excludes (U+0000 to U+0020, ``<``,
    ``>``, ``"``, ``{``, ``}``, ``|``, ``\``, ``^``, and the backtick)
    or a control character from U+007F to U+009F. It accepts every other
    character, including some that RFC 3987 excludes from IRIs.

    This is the public interface to the library's IRI validation.
    All ``add_*`` methods call this internally.

    .. versionadded:: 0.7.0
    .. versionchanged:: 0.9.0
       Also rejects ``|``, ``^``, a backtick, and the control characters
       other than NUL, tab, newline, and carriage return.
    """
    _validate_iri(iri, "iri")


def _bind_iri(iri: str, param_name: str = "iri") -> URIRef:
    """Validate *iri* and return it as an ``rdflib.URIRef`` binding value.

    The backends' ``**bindings`` contract binds any ``rdflib`` term
    verbatim and wraps every other value as a literal, so an IRI must
    arrive as a ``URIRef`` -- a bare string would bind as a string literal
    and match nothing. Passing the term routes the value through
    ``initBindings`` (rdflib) / ``n3()`` substitution (Fuseki) instead of
    string-splicing ``?var`` -> ``<iri>`` into the template; that is the
    parameterized path the prepared-query cache (P1) and the
    injection-safe contract depend on.

    Validation is retained as defense-in-depth: it rejects empty or
    structurally unsafe IRIs -- including second-order, store-derived ones
    on the read path -- with a clear ``ValueError`` before they reach the
    store (closes S3).
    """
    _validate_iri(iri, param_name)
    return URIRef(iri)


def _escape_ttl(s: str) -> str:
    r"""Escape a string for use inside a Turtle ``"..."`` literal.

    Backslash is escaped first so the subsequent replacements are not
    themselves doubled. A bare carriage return or tab inside a quoted
    literal is both a Turtle parse error and an injection vector, so
    ``\r`` and ``\t`` are escaped alongside ``\n`` -- escaping only
    newline (the previous behaviour) left CR/TAB as a way to smuggle
    structure into a serialized literal.
    """
    return (
        s.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


# An xsd:dateTime lexical form: optional leading '-', a date, 'T', a time,
# then an optional fraction and an optional timezone. Deliberately strict --
# the value is destined for SPARQL query text, and this shape cannot contain
# the quotes, angle brackets, braces, or whitespace an injection needs.
# Anchored with \A/\Z, not ^/$: '$' also matches immediately before a
# trailing newline, which would admit "...T00:00:00Z\n<payload is next>".
_XSD_DATETIME_RE = re.compile(
    r"\A-?\d{4,}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?\Z"
)


def _xsd_datetime_literal(value: str, param_name: str = "since") -> str:
    """Validate *value* as an ``xsd:dateTime`` and return its N3 form.

    ``collect_audit_trail`` assembles its query by string surgery (it
    strips ``ORDER BY``, splices a ``FILTER``, then appends ``LIMIT`` /
    ``OFFSET``), so the timestamp bound in that ``FILTER`` reaches the
    engine as query *text* rather than as a binding. Two defences, in
    order: reject anything that is not a well-formed ``xsd:dateTime``,
    then serialize through rdflib's own ``n3()`` so the emitted literal
    is escaped and typed by the same code path the ``**bindings``
    contract uses.

    Prior to 0.8.0 the caller's string was interpolated raw, so a value
    carrying a quote could close the literal and append arbitrary
    patterns to the query -- the read-path twin of S1.

    .. versionadded:: 0.8.0
    """
    if not _XSD_DATETIME_RE.match(value):
        raise ValueError(
            f"{param_name} must be an ISO-8601 xsd:dateTime "
            f"(e.g. '2026-01-31T12:00:00Z'), got {value!r}"
        )
    return Literal(value, datatype=XSD.dateTime).n3()


def _escape_construct(s: str) -> str:
    """Escape a string for use inside a Turtle triple-quoted literal.

    Backslash must be escaped FIRST -- otherwise the triple-quote escape
    below is silently corrupted, and a lone trailing backslash in the
    body could escape the closing long-string delimiter and let the
    remainder of the string break out of the literal. After that, any
    run of three double-quotes that would close the long-string literal
    early is neutralised.
    """
    return s.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')


# A prefixed name (PNAME): a prefix label, a single colon, and a local name,
# each restricted to word characters plus '.'/'-'. This shape CANNOT contain
# the whitespace, angle brackets, quotes, or statement terminators an
# injection needs, so a matching value is safe to emit verbatim into an
# ``rdf:type`` slot where the document's ``@prefix`` declarations resolve it.
_PNAME_RE = re.compile(r"^[A-Za-z_][\w.-]*:[A-Za-z_][\w.-]*$")


def _type_term(type_str: str, param_name: str = "holon_type") -> str:
    """Return a safe Turtle term for an ``rdf:type`` object.

    Accepts either a prefixed name (``prefix:Local`` -- emitted verbatim so
    the document's ``@prefix`` declarations resolve it) or a full IRI
    (validated with :func:`_validate_iri` and wrapped in ``<...>``). Any
    other value raises ``ValueError``.

    This closes the injection vector where a ``':'``-containing ``type_str``
    was previously spliced raw into the Turtle body: a payload such as
    ``cga:Holon . <urn:evil> a cga:Holon`` no longer matches the strict
    PNAME shape, and a would-be full IRI carrying angle brackets or quotes
    is rejected by :func:`_validate_iri` before it can reach the serializer.
    """
    if _PNAME_RE.match(type_str):
        return type_str
    _validate_iri(type_str, param_name)
    return f"<{type_str}>"


def _run_construct_on_graph(graph: Graph | Dataset, construct_query: str) -> Graph:
    """Run a SPARQL CONSTRUCT against an in-memory Graph or Dataset.

    Used by run_projection when a step carries an inline CONSTRUCT, and by
    ``traverse_portal`` for the scoped path. Isolated from the dataset
    backend so intermediate results stay ephemeral and don't pollute
    named-graph state.

    A ``Dataset`` may be passed when the CONSTRUCT needs to see named
    graphs -- a query containing ``GRAPH ?g { ... }`` cannot run against a
    plain ``Graph``, which raises from rdflib's ``QueryContext.dataset``.
    See :meth:`HolonicDataset._scoped_dataset`.

    Raises :class:`ValueError` if ``construct_query`` is not a CONSTRUCT or
    DESCRIBE query (rdflib returns ``None`` for ``.graph`` on a SELECT/ASK,
    which would otherwise surface downstream as an opaque ``TypeError``).
    """
    result = graph.query(construct_query)
    if result.graph is None:
        raise ValueError(
            "expected a CONSTRUCT or DESCRIBE query (result has no graph); "
            "portal / pipeline steps must carry a CONSTRUCT query"
        )
    return result.graph


_SEVERITY_LABELS: dict[URIRef, str] = {
    SH.Violation: "Violation",
    SH.Warning: "Warning",
    SH.Info: "Info",
}


_GRAPH_DESCRIPTION = (
    "?p IN (cga:graphRole, cga:tripleCount, cga:lastModified, cga:refreshedAt)"
    " || (?p = rdf:type && ?o = cga:HolonicGraph)"
)
"""SPARQL condition on ``?p`` and ``?o`` that holds for a registry triple describing a graph."""


class _LayerRelease(NamedTuple):
    """Outcome of releasing one layer graph from a holon."""

    deleted: bool
    kept_graph_changed: bool


class ParsedShaclReport(NamedTuple):
    """Results of a SHACL report graph, sorted by severity.

    ``violations``, ``warnings``, and ``infos`` are human-readable summary
    strings. ``shape_violations`` holds a :class:`ShapeViolation` for each
    violation and warning; Info results appear only in ``infos``.
    """

    violations: list[str]
    warnings: list[str]
    infos: list[str]
    shape_violations: list[ShapeViolation]


def _parse_shacl_report(report_graph: Graph) -> ParsedShaclReport:
    """Extract results from a SHACL validation report graph, failing closed.

    Parses the structured ``sh:ValidationResult`` entries rather than
    scanning the human-readable text, making the result independent
    of pyshacl's text-formatting choices.

    A result is classified by comparing its ``sh:resultSeverity`` with
    ``sh:Violation``, ``sh:Warning``, and ``sh:Info``. A result whose
    severity is absent or is any other term (a custom severity IRI, a
    literal) is counted as a violation, so a report the parser does not
    recognize can never make a membrane healthier than its shapes
    found it. Before 0.9.0 such results were dropped, which let
    ``fail_on_breach`` pass a breach (issue #30).
    """
    violations: list[str] = []
    warnings: list[str] = []
    infos: list[str] = []
    structured: list[ShapeViolation] = []

    for result in report_graph.objects(predicate=SH.result):
        severity = report_graph.value(result, SH.resultSeverity)
        message = report_graph.value(result, SH.resultMessage)
        focus = report_graph.value(result, SH.focusNode)
        path = report_graph.value(result, SH.resultPath)
        source_shape = report_graph.value(result, SH.sourceShape)
        value = report_graph.value(result, SH.value)

        msg = str(message) if message else "No message"
        focus_str = str(focus) if focus else ""
        path_str = str(path) if path else ""

        detail_parts = [msg]
        if focus_str:
            detail_parts.append(f"focus={focus_str}")
        if path_str:
            detail_parts.append(f"path={path_str}")

        sev_label = _SEVERITY_LABELS.get(severity) if isinstance(severity, URIRef) else None
        if sev_label is None:
            shown = severity.n3() if severity is not None else "none"
            detail_parts.append(f"unrecognized severity {shown}, counted as Violation")
            sev_label = "Violation"
        detail = "; ".join(detail_parts)

        if sev_label == "Info":
            infos.append(f"Info: {detail}")
            continue
        if sev_label == "Violation":
            violations.append(f"Violation: {detail}")
        else:
            warnings.append(f"Warning: {detail}")

        structured.append(
            ShapeViolation(
                shape_iri=str(source_shape) if source_shape else None,
                focus_node=focus_str or None,
                path=path_str or None,
                value=str(value) if value else None,
                message=msg,
                severity=sev_label,
            )
        )

    return ParsedShaclReport(violations, warnings, infos, structured)


def _health_from_report(
    report: ParsedShaclReport,
    untargeted: Iterable[UntargetedNode] = (),
) -> MembraneHealth:
    """Map a parsed report and untargeted nodes to membrane health.

    Info results and untargeted nodes at Info severity never lower it.
    """
    severities = {u.severity for u in untargeted}
    if report.violations or "Violation" in severities:
        return MembraneHealth.COMPROMISED
    if report.warnings or "Warning" in severities:
        return MembraneHealth.WEAKENED
    return MembraneHealth.INTACT


_ONTOLOGY_GRAPH_FILES = {
    "urn:holonic:ontology:cga": "cga.ttl",
    "urn:holonic:ontology:cga-shapes": "cga-shapes.ttl",
}


@lru_cache(maxsize=1)
def _ontology_graphs() -> tuple[tuple[str, Graph], ...]:
    """Parse the bundled CGA ontology + shapes once, process-wide.

    The Turtle sources never change at runtime, so parsing them on every
    :class:`HolonicDataset` construction re-does identical work (audit P6).
    This caches the parsed :class:`rdflib.Graph` objects keyed by their
    target graph IRI; callers only copy triples into their backend. The
    returned graphs are treated as read-only and must not be mutated.
    """
    ontology_dir = Path(__file__).parent / "ontology"
    graphs: list[tuple[str, Graph]] = []
    for graph_iri, file_name in _ONTOLOGY_GRAPH_FILES.items():
        path = ontology_dir / file_name
        if not path.exists():
            continue
        g = Graph()
        g.parse(source=str(path), format="turtle")
        graphs.append((graph_iri, g))
    return tuple(graphs)


class HolonicDataset:
    """A holonic system backed by an RDF quad store.

    Parameters
    ----------
    backend :
        A HolonicStore implementation. Defaults to RdflibBackend
        (in-memory rdflib.Dataset). Any duck-typed object satisfying
        the protocol works; ``AbstractHolonicStore`` is the
        recommended base class for custom implementations.
    registry_iri :
        IRI of the named graph holding holon/portal declarations and
        graph-level metadata. Default: ``urn:holarchy:registry``.
        ``registry_iri`` parameter configures the registry graph IRI.
    load_ontology :
        If True (default), load the CGA ontology and shapes into
        the dataset on construction.
    metadata_updates :
        One of ``"eager"`` (default) or ``"off"``. See § D-0.3.3-2.
    """

    class _BatchContext:
        """Internal helper returned by :meth:`HolonicDataset.batch`."""

        __slots__ = ("_ds", "_saved_mode")

        def __init__(self, ds: HolonicDataset):
            self._ds = ds
            self._saved_mode: str | None = None

        def __enter__(self) -> HolonicDataset:
            self._saved_mode = self._ds._metadata_updates
            self._ds._metadata_updates = "off"
            return self._ds

        def __exit__(
            self,
            exc_type: type | None,
            exc_val: BaseException | None,
            exc_tb: Any,
        ) -> None:
            self._ds._metadata_updates = self._saved_mode or "eager"
            if exc_type is None and self._saved_mode == "eager":
                self._ds._metadata.refresh_graph(self._ds.registry_iri)
            return None

    # Map the _register_layer predicate shortcut to the cga:LayerRole
    # individual for graph typing. Added 0.3.4.
    _PREDICATE_ROLE_MAP: dict[str, str] = {
        "hasInterior": "InteriorRole",
        "hasBoundary": "BoundaryRole",
        "hasProjection": "ProjectionRole",
        "hasContext": "ContextRole",
    }

    _ROLE_PREDICATE_MAP: dict[str, str] = {
        predicate.removeprefix("has").lower(): predicate for predicate in _PREDICATE_ROLE_MAP
    }

    _LAYER_PRED_SUFFIXES = tuple(_PREDICATE_ROLE_MAP)

    # ══════════════════════════════════════════════════════════
    # Ontology loading
    # ══════════════════════════════════════════════════════════

    def _load_ontology(self) -> None:
        """Load the CGA ontology and shapes into the dataset.

        The Turtle sources are parsed once per process (see
        :func:`_ontology_graphs`) and their triples copied into the
        backend. For a persistent backend (e.g. Fuseki) that already holds
        the ontology graph, the upload is skipped -- ``graph_exists``
        guards against re-sending identical data on every reconnect (P6).
        """
        for graph_iri, graph in _ontology_graphs():
            if self.backend.graph_exists(graph_iri):
                continue
            self.backend.put_graph(graph_iri, graph)

    def __init__(
        self,
        backend: HolonicStore | None = None,
        *,
        registry_iri: str = REGISTRY_GRAPH,
        load_ontology: bool = True,
        metadata_updates: str = "eager",
    ):
        """Construct a HolonicDataset.

        Parameters
        ----------
        backend :
            A HolonicStore instance. Defaults to RdflibBackend().
        registry_iri :
            IRI of the registry graph (holon/portal declarations
            and graph-level metadata). Default: urn:holarchy:registry.
        load_ontology :
            Whether to auto-load the CGA ontology into the store.
        metadata_updates :
            One of ``"eager"`` or ``"off"``. When ``"eager"`` (default),
            graph-level metadata is refreshed on every library-mediated
            write to a layer graph. When ``"off"``, callers refresh
            explicitly via ``refresh_metadata()``. See
            docs/DECISIONS.md § D-0.3.3-2.
        """
        if metadata_updates not in ("eager", "off"):
            raise ValueError(f"metadata_updates must be 'eager' or 'off', got {metadata_updates!r}")

        self.backend: HolonicStore = backend or RdflibBackend()
        self.registry_iri = registry_iri
        self._metadata_updates = metadata_updates

        if load_ontology:
            self._load_ontology()

        # Metadata refresher is always constructed; `metadata_updates`
        # controls whether it runs automatically, not whether it exists.
        from holonic._metadata import MetadataRefresher

        self._metadata = MetadataRefresher(backend=self.backend, registry_iri=self.registry_iri)

        # Scope resolver (0.3.4). Delegated to by HolonicDataset.resolve().
        from holonic.scope import ScopeResolver

        self._scope = ScopeResolver(backend=self.backend, registry_iri=self.registry_iri)

        # Pipeline manager (0.8.0, AR1/CQ1 decomposition). Owns the
        # projection-pipeline registry + execution; delegated to by the
        # public register_pipeline/run_projection/... facade methods.
        from holonic._pipelines import PipelineManager

        self._pipelines = PipelineManager(self)

        # Console-read projections (0.8.0, AR1/CQ1 decomposition). Owns
        # the presentation-shaped read queries (summaries, detail,
        # neighborhood, portal browsing) that back operator tooling.
        from holonic._console import ConsoleReads

        self._console = ConsoleReads(self)

        # Membrane validation (0.8.0, AR1/CQ1 decomposition). Owns the
        # interior-vs-boundary SHACL run and its health classification;
        # delegated to by validate_membrane/validate_all.
        from holonic._membrane import MembraneValidator

        self._membrane = MembraneValidator(self)

        # Provenance log (0.8.0, AR1/CQ1 decomposition). Owns PROV-O
        # activity recording plus the audit/derivation/rollback reads
        # over those records.
        from holonic._provenance import ProvenanceLog

        self._provenance = ProvenanceLog(self)

        # Portal registry (0.8.0, AR1/CQ1 decomposition). Owns portal
        # declaration/mutation/removal and the discovery surface over
        # the registry (portals from/to a holon, lookup, path search).
        from holonic._portals import PortalRegistry

        self._portals = PortalRegistry(self)

        # Traversal engine (0.8.0, AR1/CQ1 decomposition). Owns portal
        # crossing: layer scoping, CONSTRUCT execution, projection
        # injection, and traversal outcome recording.
        from holonic._traversal import TraversalEngine

        self._traversal = TraversalEngine(self)

        # Notification hooks (0.7.0). Callbacks fire synchronously
        # after traversal/validation within the calling thread.
        self._on_traversal: list = []
        self._on_validation: list = []

    def on_traversal(self, callback) -> None:
        """Register a callback fired after each ``traverse()``.

        The callback receives ``(source_iri, target_iri, projected,
        membrane_result)`` as arguments.

        .. versionadded:: 0.7.0
        """
        self._on_traversal.append(callback)

    def on_validation(self, callback) -> None:
        """Register a callback fired after each ``validate_membrane()``.

        The callback receives ``(holon_iri, membrane_result)``.

        .. versionadded:: 0.7.0
        """
        self._on_validation.append(callback)

    # ══════════════════════════════════════════════════════════
    # Holon management
    # ══════════════════════════════════════════════════════════

    def add_holon(
        self,
        iri: str,
        label: str,
        *,
        member_of: str | None = None,
        holon_type: str | None = None,
    ) -> str:
        """Declare a holon in the registry.  Returns the holon IRI.

        Parameters
        ----------
        iri :
            The holon's IRI.
        label :
            Human-readable label.
        member_of :
            IRI of the parent holon (holarchy containment).
        holon_type :
            Functional subtype to assert (e.g. ``"cga:DataHolon"``,
            ``"cga:AgentHolon"``). Must be a prefixed CGA name or a
            full IRI. The holon always carries ``a cga:Holon``; this
            adds a second ``rdf:type`` assertion.

        Note:
        ----
        Depth is not stored -- it is derivable from the cga:memberOf
        chain via ``compute_depth()``.
        """
        _validate_iri(iri, "iri")
        if member_of:
            _validate_iri(member_of, "member_of")
        ttl = f"""
            @prefix cga:  <urn:holonic:ontology:> .
            @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

            <{iri}> a cga:Holon ;
                rdfs:label "{_escape_ttl(label)}" .
        """
        if member_of:
            ttl += f"    <{iri}> cga:memberOf <{member_of}> .\n"
        if holon_type:
            ttl += f"    <{iri}> a {_type_term(holon_type, 'holon_type')} .\n"

        ttl = _KNOWN_PREFIX_STR + ttl
        self.backend.parse_into(self.registry_iri, ttl, "turtle")
        return iri

    # TODO move predicate to arg[1] position
    def _register_layer(self, holon_iri: str, graph_iri: str, predicate: str) -> None:
        """Register a layer graph with the holon and type it in the registry.

        Writes three triples into the registry graph:
        - ``<holon_iri> cga:<predicate> <graph_iri>`` (the layer binding)
        - ``<graph_iri> a cga:HolonicGraph`` (the graph-type declaration, 0.3.4)
        - ``<graph_iri> cga:graphRole <role>`` (the role individual, 0.3.4)

        ``predicate`` is the bare suffix like ``"hasInterior"``; the
        corresponding role is derived (``hasInterior -> InteriorRole``,
        etc.) per the 0.3.4 graph-type vocabulary. See D-0.3.4-1 and
        D-0.3.4-2 in docs/DECISIONS.md. Raises ``ValueError`` if
        ``graph_iri`` holds a character a SPARQL IRIREF excludes; nothing is
        written. Every caller validates or binds ``holon_iri`` first.
        """
        _bind_stored_iri(graph_iri, "graph_iri")
        role = self._PREDICATE_ROLE_MAP.get(predicate)
        ttl = f"""
            @prefix cga: <urn:holonic:ontology:> .
            <{holon_iri}> cga:{predicate} <{graph_iri}> .
        """
        if role:
            ttl += f"""
            <{graph_iri}> a cga:HolonicGraph ;
                cga:graphRole cga:{role} .
            """
        self.backend.parse_into(self.registry_iri, ttl, "turtle")

    def _maybe_refresh(self, graph_iri: str) -> None:
        """Trigger automatic metadata refresh if eager mode is active.

        Called after every library-mediated write to a layer graph.
        No-op when ``metadata_updates="off"``. See D-0.3.3-5 in
        docs/DECISIONS.md for the trigger list.
        """
        if self._metadata_updates == "eager":
            self._metadata.refresh_graph(graph_iri)

    def batch(self) -> _BatchContext:
        """Context manager that suppresses per-write metadata refresh.

        Metadata refresh is deferred until the block exits, avoiding
        redundant computation during bulk writes. On normal exit, a
        single consolidated refresh runs for the registry. On
        exception, the original mode is restored without refreshing.

        Nests safely: inner ``batch()`` blocks are no-ops when an
        outer batch is already active.

        Example::

            with ds.batch():
                for row in data:
                    ds.add_holon(row["iri"], row["label"])
                    ds.add_interior(row["iri"], row["ttl"])
            # metadata refreshed once here

        .. versionadded:: 0.6.0
        """
        return self._BatchContext(self)

    def add_interior(
        self,
        holon_iri: str,
        ttl: str,
        *,
        graph_iri: str | None = None,
    ) -> str:
        """Parse TTL into a named graph and register it as a holon's interior."""
        _validate_iri(holon_iri, "holon_iri")
        if graph_iri:
            _validate_iri(graph_iri, "graph_iri")
        graph_iri = graph_iri or f"{holon_iri}/interior"
        ttl = _KNOWN_PREFIX_STR + ttl
        self.backend.parse_into(graph_iri, ttl, "turtle")
        self._register_layer(holon_iri, graph_iri, "hasInterior")
        self._maybe_refresh(graph_iri)
        return graph_iri

    def add_boundary(
        self,
        holon_iri: str,
        ttl: str,
        *,
        graph_iri: str | None = None,
    ) -> str:
        """Parse TTL into a named graph and register it as a holon's boundary."""
        _validate_iri(holon_iri, "holon_iri")
        if graph_iri:
            _validate_iri(graph_iri, "graph_iri")
        graph_iri = graph_iri or f"{holon_iri}/boundary"
        ttl = _KNOWN_PREFIX_STR + ttl
        self.backend.parse_into(graph_iri, ttl, "turtle")
        self._register_layer(holon_iri, graph_iri, "hasBoundary")
        self._maybe_refresh(graph_iri)
        return graph_iri

    def add_projection(
        self,
        holon_iri: str,
        ttl: str,
        *,
        graph_iri: str | None = None,
    ) -> str:
        """Parse TTL into a named graph and register it as a holon's projection."""
        _validate_iri(holon_iri, "holon_iri")
        if graph_iri:
            _validate_iri(graph_iri, "graph_iri")
        graph_iri = graph_iri or f"{holon_iri}/projection"
        ttl = _KNOWN_PREFIX_STR + ttl
        self.backend.parse_into(graph_iri, ttl, "turtle")
        self._register_layer(holon_iri, graph_iri, "hasProjection")
        self._maybe_refresh(graph_iri)
        return graph_iri

    def add_context(
        self,
        holon_iri: str,
        ttl: str,
        *,
        graph_iri: str | None = None,
    ) -> str:
        """Parse TTL into a named graph and register it as a holon's context."""
        _validate_iri(holon_iri, "holon_iri")
        if graph_iri:
            _validate_iri(graph_iri, "graph_iri")
        graph_iri = graph_iri or f"{holon_iri}/context"
        ttl = _KNOWN_PREFIX_STR + ttl
        self.backend.parse_into(graph_iri, ttl, "turtle")
        self._register_layer(holon_iri, graph_iri, "hasContext")
        self._maybe_refresh(graph_iri)
        return graph_iri

    def _read_only_graphs(self) -> frozenset[str]:
        """Return the graphs the backend refuses to write; none for a store that cannot say."""
        read_only_graphs = getattr(self.backend, "read_only_graphs", None)
        return frozenset() if read_only_graphs is None else read_only_graphs()

    def _refuse_read_only(self, graph_iris: Collection[str], operation: str) -> None:
        """Raise ``ReadOnlyGraphError`` if the backend refuses to write one of ``graph_iris``.

        Called before the first write of an operation that writes to several
        graphs, so that a refusal changes nothing.
        """
        refused = sorted(self._read_only_graphs().intersection(map(str, graph_iris)))
        if refused:
            raise ReadOnlyGraphError(
                f"{operation} would delete or change statements in {', '.join(refused)}, "
                "which the backend holds read-only; nothing was changed"
            )

    def _layer_graph_registered_elsewhere(self, holon_iri: str, graph_iri: str) -> bool:
        """Return whether a registered holon other than ``holon_iri`` binds ``graph_iri``.

        A binding counts only when its subject is typed ``cga:Holon`` in
        the registry; the binding triple may be stated in any graph.
        """
        return self.backend.ask(
            Q.LAYER_GRAPH_REGISTERED_ELSEWHERE,
            registry=_bind_iri(self.registry_iri, "registry_iri"),
            holon=_bind_iri(holon_iri, "holon_iri"),
            graph=_bind_iri(graph_iri, "graph_iri"),
        )

    def _layer_graphs_a_release_would_edit(
        self, holon_iri: str, graph_iris: Collection[str]
    ) -> list[str]:
        """Return the read-only graphs of ``graph_iris`` that releasing the holon would edit.

        A graph another registered holon binds is kept, and
        :meth:`_release_layer_graph` deletes the holon's statements from it.
        """
        return [
            graph_iri
            for graph_iri in sorted(self._read_only_graphs().intersection(map(str, graph_iris)))
            if self._layer_graph_registered_elsewhere(holon_iri, graph_iri)
            and self.backend.ask(
                Q.HOLON_STATED_OUTSIDE_PROV_IN_GRAPH_TEMPLATE.format(
                    holon_iri=_bind_iri(holon_iri, "holon_iri"),
                    graph_iri=_bind_iri(graph_iri, "graph_iri"),
                )
            )
        ]

    def _refuse_a_dataset_graph(self, graph_iri: str) -> None:
        """Raise ``ValueError`` if ``graph_iri`` names the registry or an ontology graph."""
        # Either IRI may be an rdflib URIRef or Literal, which never equals a str.
        if str(graph_iri) == str(self.registry_iri):
            kind = "the registry graph"
        elif str(graph_iri) in _ONTOLOGY_GRAPH_FILES:
            kind = "an ontology graph"
        else:
            return
        raise ValueError(
            f"{graph_iri} is {kind} of the dataset, which register_layer does not bind "
            "and remove_layer does not release"
        )

    def register_layer(self, holon_iri: str, graph_iri: str, role: str) -> str:
        """Register a named graph as one of a holon's layers without writing to it.

        Writes to the registry the triples that :meth:`add_interior`,
        :meth:`add_boundary`, :meth:`add_projection`, and
        :meth:`add_context` write for the role: the binding
        ``<holon_iri> cga:hasInterior <graph_iri>`` (or ``cga:hasBoundary``,
        ``cga:hasProjection``, ``cga:hasContext``), ``<graph_iri> a
        cga:HolonicGraph``, and ``<graph_iri> cga:graphRole`` with the role's
        ``cga:LayerRole`` individual. Writes nothing to ``graph_iri``, so the
        graph holds the same triples after the call as before. A caller
        writes the content through the backend, with ``put_graph`` to replace
        it, ``post_graph`` to append to it, or ``reference_graph`` to hold an
        rdflib graph in place, read-only, before or after the call.

        The graph may be empty or absent from the store. It is registered
        either way, and the triples written to it later are the layer's. A
        second call with the same arguments adds no binding or typing triple.
        A holon may bind one graph in several roles, and several holons may
        bind one graph. :meth:`remove_holon` and :meth:`remove_layer` release
        a graph registered by this method as they release one registered by
        an ``add_*`` method. The registry need not type ``holon_iri``
        ``cga:Holon``, as for the ``add_*`` methods.

        Args:
            holon_iri: IRI of the holon.
            graph_iri: IRI of the named graph to register.
            role: ``"interior"``, ``"boundary"``, ``"projection"``, or
                ``"context"``.

        Returns:
            ``graph_iri``.

        Raises:
            ValueError: If either IRI is invalid, ``role`` is not one of
                the four roles, or ``graph_iri`` is the registry graph or one
                of the ontology graphs ``urn:holonic:ontology:cga`` and
                ``urn:holonic:ontology:cga-shapes``. Nothing is written.

        When ``metadata_updates="eager"``, the metadata of ``graph_iri`` is
        refreshed.

        .. versionadded:: 0.9.0
        """
        _validate_iri(holon_iri, "holon_iri")
        _validate_iri(graph_iri, "graph_iri")
        self._refuse_a_dataset_graph(graph_iri)
        predicate = self._ROLE_PREDICATE_MAP.get(role) if isinstance(role, str) else None
        if predicate is None:
            roles = ", ".join(map(repr, self._ROLE_PREDICATE_MAP))
            raise ValueError(f"role must be one of {roles}, got {role!r}")
        self._register_layer(holon_iri, graph_iri, predicate)
        self._maybe_refresh(graph_iri)
        return graph_iri

    def _layer_graphs_registered_outside(
        self, holon_iri: str, graph_iris: Collection[str], ignoring: Collection[str]
    ) -> set[str]:
        """Return the graphs of ``graph_iris`` a registered holon other than ``holon_iri`` binds.

        A binding counts only when its subject is typed ``cga:Holon`` in
        the registry and the binding triple is stated in a graph outside
        ``ignoring``.
        """
        rows = self.backend.query(
            Q.LAYER_GRAPHS_REGISTERED_OUTSIDE_GRAPHS_TEMPLATE.format(
                registry_iri=_bind_iri(self.registry_iri, "registry_iri"),
                holon_iri=_bind_iri(holon_iri, "holon_iri"),
                graph_values=" ".join(_bind_iri(g, "graph_iri").n3() for g in sorted(graph_iris)),
                graphs=", ".join(_bind_iri(g, "graph_iri").n3() for g in sorted(ignoring)),
            )
        )
        return {str(row["graph"]) for row in rows}

    def _layer_graphs_kept_on_removal(self, holon_iri: str, layer_graphs: list[str]) -> set[str]:
        """Return the layer graphs of ``holon_iri`` that its removal keeps.

        A graph is kept when another registered holon binds it through a
        binding triple stated in a graph the removal keeps: one outside
        ``layer_graphs``, or a layer graph this method returns. The
        result is the largest such set, so graphs that bind one another
        are kept, and it does not depend on the order of ``layer_graphs``.
        """
        kept = {g for g in layer_graphs if self._layer_graph_registered_elsewhere(holon_iri, g)}
        while True:
            deleted = set(layer_graphs) - kept
            if not deleted or not kept:
                return kept
            still_kept = self._layer_graphs_registered_outside(holon_iri, kept, ignoring=deleted)
            if still_kept == kept:
                return kept
            kept = still_kept

    def _remove_registry_mirrors_declared_only_in(self, graph_iris: Collection[str]) -> None:
        """Remove the registry mirrors that only the graphs ``graph_iris`` back.

        ``graph_iris`` are every graph one removal deletes, read before
        any of them is deleted. Each portal or portal template named by an
        IRI that states its ``cga:sourceHolon`` in one of them loses its
        registry mirror and the registry's ``cga:offersTemplate`` triples
        naming it, unless one graph that is not the registry, not in
        ``graph_iris``, and not bound in the registry as a holon's
        interior, projection, or context states what discovery reads for
        the mirror's kind:
        the type ``cga:PortalTemplate`` with the ``cga:sourceHolon`` for a
        mirror the registry types ``cga:PortalTemplate``, and otherwise
        the ``cga:sourceHolon`` with the ``cga:targetHolon``, provided no
        graph outside ``graph_iris`` types the portal
        ``cga:PortalTemplate``. No graph other than the registry changes.
        """
        if not graph_iris:
            return
        graphs = ", ".join(_bind_iri(graph_iri, "graph_iri").n3() for graph_iri in graph_iris)
        self.backend.update(
            Q.REMOVE_REGISTRY_MIRRORS_DECLARED_ONLY_IN_GRAPHS_TEMPLATE.format(
                graphs=graphs,
                registry_iri=_bind_iri(self.registry_iri, "registry_iri"),
            )
        )

    def _release_layer_graph(self, holon_iri: str, graph_iri: str, *, keep: bool) -> _LayerRelease:
        """Remove the holon's layer bindings to a graph, and the graph unless ``keep``.

        ``keep`` says whether the removal keeps the graph, as
        :meth:`_layer_graphs_kept_on_removal` decides it. A deleted graph
        loses its registry typing (``rdf:type`` ``cga:HolonicGraph`` and
        every ``cga:graphRole`` value), its metadata
        (``cga:tripleCount``, ``cga:lastModified``, ``cga:refreshedAt``), and
        its ``cga:ClassInstanceCount`` records. Every other registry triple
        whose subject is ``graph_iri`` stays, such as the registration of a
        holon or the mirror of a portal named by the same IRI, and so does
        the ``cga:refreshedAt`` of a ``cga:ClassInstanceCount`` record named
        by that IRI. The caller
        removes the registry mirrors the graph backs first, with
        :meth:`_remove_registry_mirrors_declared_only_in`. No graph other
        than the registry and ``graph_iri`` changes. A kept graph loses
        the triples whose subject is ``holon_iri`` and whose predicate is
        not in the PROV-O namespace, which include the holon's bindings
        stated in it. It also loses each layer-registration
        ``cga:graphRole`` value no other registered holon backs.
        """
        registry = self.registry_iri
        layer_predicates = ", ".join(
            f"cga:{predicate}" for predicate in (*self._LAYER_PRED_SUFFIXES, "hasLayer")
        )
        self.backend.update(
            f"""
            PREFIX cga: <urn:holonic:ontology:>
            DELETE {{
                GRAPH <{registry}> {{ <{holon_iri}> ?pred <{graph_iri}> . }}
            }}
            WHERE {{
                GRAPH <{registry}> {{
                    <{holon_iri}> ?pred <{graph_iri}> .
                    FILTER(?pred IN ({layer_predicates}))
                }}
            }}
            """
        )
        if not keep:
            if self.backend.graph_exists(graph_iri):
                self.backend.delete_graph(graph_iri)
            self.backend.update(
                f"""
                PREFIX cga: <urn:holonic:ontology:>
                PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
                DELETE {{
                    GRAPH <{registry}> {{ <{graph_iri}> ?p ?o . }}
                }}
                WHERE {{
                    GRAPH <{registry}> {{
                        <{graph_iri}> ?p ?o .
                        FILTER({_GRAPH_DESCRIPTION})
                        FILTER(
                            ?p != cga:refreshedAt
                            || NOT EXISTS {{ <{graph_iri}> a cga:ClassInstanceCount }}
                        )
                    }}
                }} ;
                DELETE WHERE {{
                    GRAPH <{registry}> {{
                        ?record a cga:ClassInstanceCount ;
                            cga:inGraph <{graph_iri}> ;
                            ?p ?o .
                    }}
                }}
                """
            )
            return _LayerRelease(deleted=True, kept_graph_changed=False)
        statement = {
            "holon_iri": _bind_iri(holon_iri, "holon_iri"),
            "graph_iri": _bind_iri(graph_iri, "graph_iri"),
        }
        kept_graph_changed = self.backend.ask(
            Q.HOLON_STATED_OUTSIDE_PROV_IN_GRAPH_TEMPLATE.format(**statement)
        )
        if kept_graph_changed:
            self.backend.update(Q.DELETE_HOLON_STATEMENTS_OUTSIDE_PROV_TEMPLATE.format(**statement))
        role_of_predicate = " ".join(
            f"(cga:{predicate} cga:{role})" for predicate, role in self._PREDICATE_ROLE_MAP.items()
        )
        self.backend.update(
            f"""
            PREFIX cga: <urn:holonic:ontology:>
            DELETE {{
                GRAPH <{registry}> {{ <{graph_iri}> cga:graphRole ?role . }}
            }}
            WHERE {{
                VALUES (?pred ?role) {{ {role_of_predicate} }}
                GRAPH <{registry}> {{ <{graph_iri}> cga:graphRole ?role . }}
                FILTER NOT EXISTS {{
                    GRAPH <{registry}> {{ ?other a cga:Holon . }}
                    GRAPH ?g {{ ?other ?pred <{graph_iri}> . }}
                    FILTER(?other != <{holon_iri}>)
                }}
            }}
            """
        )
        return _LayerRelease(deleted=False, kept_graph_changed=kept_graph_changed)

    def remove_holon(self, iri: str) -> bool:
        """Remove a holon and all its associated state from the dataset.

        Completes the CRUD lifecycle started by :meth:`add_holon`. Cleans
        up the holon's registry entry, all layer graphs, graph-level
        metadata records, and any portals incident to the holon.

        Parameters
        ----------
        iri :
            The holon's IRI.

        Returns:
        -------
        bool
            ``True`` if the holon existed and was removed. ``False`` if
            the IRI was not found in the registry (idempotent -- not an
            error).

        Raises:
        ------
        ValueError
            If ``iri`` holds a character a SPARQL IRIREF excludes.
            Nothing is changed.
        ReadOnlyGraphError
            If the backend holds read-only a graph that states a portal or
            template this call removes, or a kept layer graph that states a
            triple this call deletes. Nothing is changed. A layer graph no
            other holon binds can be released first with
            :meth:`remove_layer`.

        Notes:
        -----
        What is removed:

        - The holon's registry entry (``cga:Holon`` type triple,
          ``rdfs:label``, ``cga:memberOf``)
        - All ``cga:hasInterior`` / ``hasBoundary`` / ``hasProjection``
          / ``hasContext`` / ``hasLayer`` bindings in the registry
        - The layer graphs themselves (via ``backend.delete_graph``),
          except a graph another holon also registers as a layer. For a
          layer held by reference, the reference is dropped and the
          caller's graph is unchanged
        - Provenance activities stored in the holon's own context
          graph, which include every traversal that targeted it
        - Triples whose subject is this holon in each layer graph that
          is kept, except those whose predicate is in the PROV-O
          namespace (``http://www.w3.org/ns/prov#``), such as a
          ``cga:permitsType`` policy in a shared boundary, or the
          ``cga:lastProjectionHash`` of a traversal into this holon in a
          shared context graph
        - Graph-typing triples for the deleted layer graphs
          (``cga:HolonicGraph``, ``cga:graphRole`` -- added by 0.3.4
          eager typing)
        - Graph-level metadata records of the deleted layer graphs
          (``cga:tripleCount``, ``cga:lastModified``,
          ``cga:ClassInstanceCount`` inventory records -- added by 0.3.3)
        - The per-holon rollup (``cga:holonLastModified``)
        - ``cga:memberOf`` triples where OTHER holons reference this
          holon as parent (those children become root-level; they are
          NOT themselves deleted)
        - Any portals named by an IRI where this holon is the source or
          target (delegated to :meth:`remove_portal`). A portal IRI holding
          a character a SPARQL IRIREF excludes is skipped and its triples
          kept.
        - Any portal templates named by an IRI whose source is this
          holon, and any IRI the registry records it as offering
          (``cga:offersTemplate``), from every graph that holds their
          triples. An offered IRI that :func:`validate_iri` rejects is
          skipped and its template kept.
        - Each other portal and portal template declared in a deleted
          layer graph, such as a portal between two other holons written
          into this holon's boundary: its triples go with the graph, and
          its registry mirror and the registry's ``cga:offersTemplate``
          triples naming it go unless one remaining graph other than the
          registry, an interior, a projection, or a context states what
          discovery reads for the mirror's kind: the
          type ``cga:PortalTemplate`` with the ``cga:sourceHolon`` for a
          template's mirror, and the ``cga:sourceHolon`` with the
          ``cga:targetHolon`` for a portal's, while no remaining graph
          types the portal ``cga:PortalTemplate``. A remaining graph is
          one this call does not delete, so the outcome does not depend on
          the order in which the holon bound its layer graphs

        What is preserved:

        - Child holons (they become parentless, not deleted -- matches
          the semantic that the containment relationship is dissolved,
          not the child)
        - Provenance activities in other holons' graphs that reference
          this holon, such as a traversal from it into another holon
        - A layer graph that another holon also registers, for example a
          boundary passed by IRI to :meth:`add_boundary` on several
          holons. Its contents, ``cga:HolonicGraph`` typing, and
          metadata stay, and this holon's binding to it is removed. A
          ``cga:graphRole`` value written by layer registration is
          removed from the kept graph when no other holon binds the
          graph under the predicate of that role.
        - The registry typing (``cga:HolonicGraph``, ``cga:graphRole``) and
          metadata of a graph named by this holon's IRI that another
          registered holon binds.
        - In a layer graph that is kept, the triples whose subject is
          this holon and whose predicate is in the PROV-O namespace, such
          as the ``prov:wasDerivedFrom`` triple of a traversal into this
          holon in a shared context graph, so ``collect_audit_trail``
          still reports that traversal. A holon later added under this
          IRI inherits them, and :meth:`derivation_chain` reports this
          holon's sources as its own.

        Another holon registers a graph when a binding triple with that
        holon as subject is stated in a named graph this call does not
        delete and the registry types that subject ``cga:Holon``. A
        binding triple stated in a layer graph this call deletes, or
        whose subject is not a registered holon, keeps no graph. Layer
        graphs whose bindings keep one another are all kept.

        .. versionchanged:: 0.9.0
           Keeps a layer graph that another holon also registers,
           removes this holon's statements other than its PROV-O
           statements from it, and collects ``cga:hasLayer`` bindings.
           Removes each template IRI the registry records the holon as
           offering.
           Raises ``ValueError`` for an IRI holding a character a SPARQL
           IRIREF excludes, and skips a portal IRI holding one.

        When ``metadata_updates="eager"``, metadata refresh fires once
        after the full removal: for the registry, for each graph that
        held a removed portal and still exists, and for each kept layer
        graph that lost statements about this holon. The metadata of a
        graph that held a removed portal or template is deleted instead
        when the removal leaves the graph with no triples and no
        registered holon binds it as a layer.
        """
        _bind_stored_iri(iri, "iri")
        # Existence check. SELECT COUNT and backend.ask() give the same
        # answer on every backend (D-0.9.0-6).
        count_rows = list(
            self.backend.query(
                f"""
            PREFIX cga: <urn:holonic:ontology:>
            SELECT (COUNT(*) AS ?n) WHERE {{
                GRAPH <{self.registry_iri}> {{
                    <{iri}> a cga:Holon .
                }}
            }}
            """
            )
        )
        exists = bool(count_rows) and int(count_rows[0]["n"]) > 0
        if not exists:
            return False

        # 1. Collect layer graph IRIs for this holon
        layer_rows = list(
            self.backend.query(
                f"""
            PREFIX cga: <urn:holonic:ontology:>
            SELECT DISTINCT ?graph WHERE {{
                GRAPH <{self.registry_iri}> {{
                    <{iri}> ?pred ?graph .
                    FILTER(?pred IN (cga:hasInterior, cga:hasBoundary,
                                     cga:hasProjection, cga:hasContext,
                                     cga:hasLayer))
                }}
            }}
            """
            )
        )
        layer_graphs = [str(r["graph"]) for r in layer_rows]

        # 2. Collect portals where this holon is source or target
        portal_rows = list(
            self.backend.query(
                f"""
            PREFIX cga: <urn:holonic:ontology:>
            SELECT DISTINCT ?portal ?g WHERE {{
                GRAPH ?g {{
                    ?portal ?pred <{iri}> .
                    FILTER(?pred IN (cga:sourceHolon, cga:targetHolon))
                }}
                FILTER(isIRI(?portal))
            }}
            """
            )
        )
        template_rows = [
            row
            for row in self.backend.query(
                Q.TEMPLATES_OFFERED_BY,
                registry=_bind_iri(self.registry_iri, "registry_iri"),
                holon=_bind_iri(iri),
            )
            if _is_safe_iri(str(row["template"]))
        ]
        portal_rows = [row for row in portal_rows if _is_iriref(str(row["portal"]))]
        portal_iris = list(
            dict.fromkeys(
                [str(r["portal"]) for r in portal_rows]
                + [str(r["template"]) for r in template_rows]
            )
        )
        stale_graphs = {str(r["g"]) for r in portal_rows + template_rows} - {self.registry_iri}
        if self._read_only_graphs():
            self._refuse_read_only(
                {g for portal in portal_iris for g in self._portals.graphs_stating(portal)}
                | set(self._layer_graphs_a_release_would_edit(iri, layer_graphs)),
                f"removing holon {iri}",
            )

        # Suppress per-step metadata refresh during cascading cleanup --
        # we'll fire one consolidated refresh at the end.
        original_mode = self._metadata_updates
        self._metadata_updates = "off"
        try:
            # 3. Remove each portal incident to the holon
            for portal_iri in portal_iris:
                self._portals.remove_traversal_specification(portal_iri)

            # 4. Decide keep or delete for every layer graph before deleting
            # any: a binding that keeps one graph may be stated in another.
            kept_graphs = self._layer_graphs_kept_on_removal(iri, layer_graphs)
            self._remove_registry_mirrors_declared_only_in(
                [graph_iri for graph_iri in layer_graphs if graph_iri not in kept_graphs]
            )

            # 5. Delete the unkept layer graphs, then release the kept ones,
            # so the role rule for a kept graph does not read a binding
            # stated in a deleted graph.
            for graph_iri in sorted(layer_graphs, key=lambda g: g in kept_graphs):
                release = self._release_layer_graph(iri, graph_iri, keep=graph_iri in kept_graphs)
                if release.deleted:
                    stale_graphs.discard(graph_iri)
                elif release.kept_graph_changed:
                    stale_graphs.add(graph_iri)

            # 6. Remove cga:memberOf triples where OTHER holons reference
            # this holon as parent. Children become root-level; they are
            # not themselves deleted.
            self.backend.update(
                f"""
                PREFIX cga: <urn:holonic:ontology:>
                DELETE WHERE {{
                    GRAPH <{self.registry_iri}> {{
                        ?child cga:memberOf <{iri}> .
                    }}
                }}
                """
            )

            # 7. Remove the holon's own registry entry (type, label,
            # memberOf outgoing, per-holon rollup metadata, any other
            # registry-level triples about the holon), keeping the typing
            # and metadata of a graph named by the same IRI that another
            # registered holon still binds.
            self.backend.update(
                f"""
                PREFIX cga: <urn:holonic:ontology:>
                PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
                DELETE {{
                    GRAPH <{self.registry_iri}> {{ <{iri}> ?p ?o . }}
                }}
                WHERE {{
                    GRAPH <{self.registry_iri}> {{ <{iri}> ?p ?o . }}
                    FILTER(
                        !({_GRAPH_DESCRIPTION})
                        || NOT EXISTS {{
                            GRAPH ?g {{
                                ?other ?binds <{iri}> .
                                FILTER(?binds IN (cga:hasInterior, cga:hasBoundary,
                                                  cga:hasProjection, cga:hasContext,
                                                  cga:hasLayer))
                                FILTER(?other != <{iri}>)
                            }}
                            GRAPH <{self.registry_iri}> {{ ?other a cga:Holon . }}
                        }}
                    )
                }}
                """
            )
        finally:
            self._metadata_updates = original_mode

        # 8. One consolidated metadata refresh after the cascade
        if self._metadata_updates == "eager":
            for graph_iri in sorted(stale_graphs):
                if self.backend.graph_exists(graph_iri) or self._layer_graph_registered_elsewhere(
                    iri, graph_iri
                ):
                    self._metadata.refresh_graph(graph_iri)
                else:
                    self._metadata.forget_graph(graph_iri)
            self._metadata.refresh_graph(self.registry_iri)

        return True

    def remove_layer(self, holon_iri: str, graph_iri: str) -> bool:
        """Unbind one layer graph from a holon that stays in the dataset.

        Removes every ``cga:hasInterior``, ``cga:hasBoundary``,
        ``cga:hasProjection``, ``cga:hasContext``, and ``cga:hasLayer``
        binding from the holon to the graph in the registry. The graph,
        with its typing and metadata, is deleted when no other registered
        holon binds it, by the rule :meth:`remove_holon` applies to each
        layer graph. The registry triples about ``graph_iri`` that are not
        its typing or metadata stay, so a holon or a portal named by the
        same IRI keeps its registration or registry mirror. A portal or
        portal template that states its
        ``cga:sourceHolon`` in the deleted graph loses its triples there
        with the graph. It loses its registry mirror, and the registry's
        ``cga:offersTemplate`` triples naming it, unless one remaining graph
        other than the registry, an interior, a projection, or a context
        states what discovery reads for the mirror's kind: the type
        ``cga:PortalTemplate`` with the
        ``cga:sourceHolon`` for a template's mirror, which the registry
        types ``cga:PortalTemplate``, and the ``cga:sourceHolon`` with the
        ``cga:targetHolon`` for a portal's, while no remaining graph types
        the portal ``cga:PortalTemplate``. A remaining graph is one other
        than ``graph_iri``. Its triples in other graphs stay. A graph
        another registered holon binds keeps its contents except the
        triples whose subject is ``holon_iri`` and whose predicate is not
        in the PROV-O namespace (``http://www.w3.org/ns/prov#``), and
        loses each ``cga:graphRole`` value that no remaining binding
        backs. The deleted triples include each binding of ``holon_iri``
        stated in that graph, so the holon can lose a layer other than
        ``graph_iri``; that layer's graph stays. When ``graph_iri`` is
        ``<holon_iri>/context``, they also include the holon's
        ``cga:lastProjectionHash``, so the next traversal into the holon
        with an ``agent_iri`` injects its projection even when it is
        unchanged, and binds the graph to the holon again. The kept
        triples include the ``prov:wasDerivedFrom`` triple of a traversal
        into the holon recorded in that graph, so
        :meth:`collect_audit_trail` still reports the traversal. Nothing
        is recorded in provenance.

        Args:
            holon_iri: IRI of the holon that keeps existing.
            graph_iri: IRI of the layer graph to unbind.

        Returns:
            ``True`` if the graph was deleted, ``False`` if another
            registered holon binds it and it was kept.

        Raises:
            ValueError: If either IRI is invalid, if the registry holds
                no layer binding from ``holon_iri`` to ``graph_iri``, or if
                ``graph_iri`` is the registry graph or one of the ontology
                graphs ``urn:holonic:ontology:cga`` and
                ``urn:holonic:ontology:cga-shapes``. Nothing is changed. The
                registry need not type ``holon_iri`` ``cga:Holon``.
            ReadOnlyGraphError: If another registered holon binds the graph,
                the backend holds it read-only, and it states a triple this
                call deletes. Nothing is changed.

        When ``metadata_updates="eager"``, the metadata of the registry
        is refreshed, and that of a kept graph that lost statements about
        the holon.

        .. versionadded:: 0.9.0
        """
        self._refuse_a_dataset_graph(graph_iri)
        bound = self.backend.ask(
            Q.HOLON_BINDS_LAYER_GRAPH,
            registry=_bind_iri(self.registry_iri, "registry_iri"),
            holon=_bind_iri(holon_iri, "holon_iri"),
            graph=_bind_iri(graph_iri, "graph_iri"),
        )
        if not bound:
            raise ValueError(f"holon {holon_iri!r} does not bind layer graph {graph_iri!r}")
        self._refuse_read_only(
            self._layer_graphs_a_release_would_edit(holon_iri, [graph_iri]),
            f"removing layer {graph_iri} from {holon_iri}",
        )
        original_mode = self._metadata_updates
        self._metadata_updates = "off"
        try:
            keep = self._layer_graph_registered_elsewhere(holon_iri, graph_iri)
            if not keep:
                self._remove_registry_mirrors_declared_only_in([graph_iri])
            release = self._release_layer_graph(holon_iri, graph_iri, keep=keep)
        finally:
            self._metadata_updates = original_mode
        if self._metadata_updates == "eager":
            if release.kept_graph_changed:
                self._metadata.refresh_graph(graph_iri)
            self._metadata.refresh_graph(self.registry_iri)
        return release.deleted

    def update_portal(
        self,
        portal_iri: str,
        *,
        construct_query: str | None = _SENTINEL,
        label: str | None = _SENTINEL,
        portal_type: str | None = _SENTINEL,
    ) -> None:
        """Update a portal's properties in-place.

        Only the provided keyword arguments are changed; unspecified
        properties are preserved. The portal IRI and source/target
        holons are immutable (use remove + add to change those).

        Parameters
        ----------
        portal_iri :
            IRI of the portal to update.
        construct_query :
            New CONSTRUCT query string, or None to remove it.
        label :
            New label, or None to remove it.
        portal_type :
            New RDF type (e.g. ``"cga:SealedPortal"``).

        Raises:
        ------
        ValueError
            If the portal does not exist.

        .. versionadded:: 0.6.0
        """
        return self._portals.update_portal(
            portal_iri,
            construct_query=construct_query,
            label=label,
            portal_type=portal_type,
        )

    # ══════════════════════════════════════════════════════════
    # Bulk loading
    # ══════════════════════════════════════════════════════════

    def bulk_load(
        self,
        holons: list[dict] | None = None,
        portals: list[dict] | None = None,
    ) -> tuple[int, int]:
        """Create multiple holons and portals in a single batch.

        Suppresses per-write metadata refresh during the batch and
        fires one consolidated refresh at the end.  For holarchies
        with hundreds of holons, this is significantly faster than
        calling ``add_holon`` and ``add_portal`` in a loop.

        Parameters
        ----------
        holons :
            List of dicts, each with keys matching ``add_holon()``
            parameters: ``iri`` (required), ``label`` (required),
            and optionally ``member_of``, ``holon_type``.
        portals :
            List of dicts, each with keys matching ``add_portal()``
            parameters: ``iri`` (required), ``source_iri`` (required),
            ``target_iri`` (required), and optionally
            ``construct_query``, ``portal_type``, ``extra_ttl``,
            ``label``.

        Returns:
        -------
        tuple[int, int]
            (holons_added, portals_added)

        Example:
        -------
        ::

            ds.bulk_load(
                holons=[
                    {"iri": "urn:holon:a", "label": "A",
                     "holon_type": "cga:DataHolon"},
                    {"iri": "urn:holon:b", "label": "B",
                     "member_of": "urn:holon:a"},
                ],
                portals=[
                    {"iri": "urn:portal:ab",
                     "source_iri": "urn:holon:a",
                     "target_iri": "urn:holon:b",
                     "construct_query": "CONSTRUCT ..."},
                ],
            )

        .. versionadded:: 0.5.0
        """
        holons = holons or []
        portals = portals or []

        # Suppress per-write metadata refresh during the batch.
        original_mode = self._metadata_updates
        self._metadata_updates = "off"

        try:
            for h in holons:
                self.add_holon(
                    h["iri"],
                    h["label"],
                    member_of=h.get("member_of"),
                    holon_type=h.get("holon_type"),
                )

            for p in portals:
                self.add_portal(
                    p["iri"],
                    p["source_iri"],
                    p["target_iri"],
                    p.get("construct_query"),
                    portal_type=p.get("portal_type", "cga:TransformPortal"),
                    extra_ttl=p.get("extra_ttl"),
                    label=p.get("label"),
                )
        finally:
            self._metadata_updates = original_mode

        # One consolidated refresh for the entire batch.
        if self._metadata_updates == "eager":
            self._metadata.refresh_graph(self.registry_iri)

        return len(holons), len(portals)

    def _layers_by_holon(
        self, holon_iris: set[str] | None = None
    ) -> dict[str, dict[str, list[str]]]:
        """Return ``{holon_iri: {predicate_suffix: [graph_iri, ...]}}``.

        Single scan of the registry for all four ``cga:has*`` layer
        predicates (P3). When ``holon_iris`` is given, rows for other holons
        are dropped so a paged ``iter_holons`` doesn't materialize the whole
        holarchy's layers.
        """
        cga = "urn:holonic:ontology:"
        out: dict[str, dict[str, list[str]]] = {}
        for row in self.backend.query(Q.LIST_HOLON_LAYERS):
            holon = row["holon"]
            if holon_iris is not None and holon not in holon_iris:
                continue
            pred = row["pred"]
            suffix = pred[len(cga) :] if pred.startswith(cga) else pred
            if suffix not in self._LAYER_PRED_SUFFIXES:
                continue
            out.setdefault(holon, {}).setdefault(suffix, []).append(row["graph"])
        return out

    # ══════════════════════════════════════════════════════════
    # Holon discovery (SPARQL-driven)
    # ══════════════════════════════════════════════════════════

    def iter_holons(
        self,
        *,
        limit: int | None = None,
        offset: int | None = None,
    ):
        """Yield holons via SPARQL against the registry.

        Each holon is a fully-populated :class:`HolonInfo` with layer
        graph IRIs resolved. Use this instead of ``list_holons()`` when
        iterating over large holarchies to avoid materializing the full
        list in memory.

        Parameters
        ----------
        limit :
            Maximum number of holons to yield. None means no limit.
        offset :
            Number of holons to skip before yielding. None means 0.

        Yields:
        ------
        HolonInfo

        .. versionadded:: 0.5.0
        """
        q = Q.LIST_HOLONS
        if limit is not None:
            q += f"\nLIMIT {int(limit)}"
        if offset is not None:
            q += f"\nOFFSET {int(offset)}"
        rows = self.backend.query(q)

        # P3: resolve every holon's layer graphs in ONE query (grouped in
        # Python) instead of four queries per holon. Turns the historical
        # 1+4N fan-out into 2 queries regardless of holarchy size.
        page_iris = {row["holon"] for row in rows}
        layers = self._layers_by_holon(page_iris)

        for row in rows:
            iri = row["holon"]
            info = HolonInfo(iri=iri, label=row.get("label"))
            holon_layers = layers.get(iri, {})
            info.interior_graphs = holon_layers.get("hasInterior", [])
            info.boundary_graphs = holon_layers.get("hasBoundary", [])
            info.projection_graphs = holon_layers.get("hasProjection", [])
            info.context_graphs = holon_layers.get("hasContext", [])
            yield info

    def list_holons(
        self,
        *,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[HolonInfo]:
        """Discover holons via SPARQL against the registry.

        Returns a materialized list. For lazy iteration over large
        holarchies, use :meth:`iter_holons` instead.

        Parameters
        ----------
        limit :
            Maximum number of holons to return. None means all.
        offset :
            Number of holons to skip. None means 0.
        """
        return list(self.iter_holons(limit=limit, offset=offset))

    def get_holon(self, holon_iri: str) -> HolonInfo | None:
        """Get info for a single holon, or None if not found.

        Uses a direct filtered SPARQL query (5 queries total).
        O(1) in holarchy size. Raises ``ValueError`` if ``holon_iri``
        holds a character a SPARQL IRIREF excludes, or if the holon exists
        and :func:`validate_iri` rejects its IRI.

        .. versionchanged:: 0.6.0
            Rewritten from linear scan to direct query.
        .. versionchanged:: 0.9.0
            Raises ``ValueError`` for an IRI holding a character a SPARQL
            IRIREF excludes, where it placed the IRI in the query text.
        """
        # Check existence + get label in one query
        rows = self.backend.query(
            """
            PREFIX cga:  <urn:holonic:ontology:>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
            SELECT ?label WHERE {
                GRAPH ?g {
                    ?holon a cga:Holon .
                    OPTIONAL { ?holon rdfs:label ?label }
                }
            } LIMIT 1
            """,
            holon=_bind_stored_iri(holon_iri, "holon_iri"),
        )
        if not rows:
            return None

        info = HolonInfo(iri=holon_iri, label=rows[0].get("label"))

        # Fetch layers (4 targeted queries)
        holon = _bind_iri(holon_iri)
        info.interior_graphs = [
            r["graph"] for r in self.backend.query(Q.GET_HOLON_INTERIORS, holon=holon)
        ]
        info.boundary_graphs = [
            r["graph"] for r in self.backend.query(Q.GET_HOLON_BOUNDARIES, holon=holon)
        ]
        info.projection_graphs = [
            r["graph"] for r in self.backend.query(Q.GET_HOLON_PROJECTIONS, holon=holon)
        ]
        info.context_graphs = [
            r["graph"] for r in self.backend.query(Q.GET_HOLON_CONTEXTS, holon=holon)
        ]
        return info

    # ══════════════════════════════════════════════════════════
    # Portal management
    # ══════════════════════════════════════════════════════════

    def add_portal(
        self,
        portal_iri: str,
        source_iri: str,
        target_iri: str,
        construct_query: str | None = None,
        *,
        portal_type: str = "cga:TransformPortal",
        capabilities: Iterable[str] = (),
        extra_ttl: str | None = None,
        label: str | None = None,
        graph_iri: str | None = None,
    ) -> str:
        """Register a portal in the source holon's boundary graph.

        The portal definition IS RDF in the boundary named graph.
        Discovery uses SPARQL, not Python lookups.

        Parameters
        ----------
        portal_iri :
            IRI for the portal resource.
        source_iri :
            IRI of the source holon.
        target_iri :
            IRI of the target holon.
        construct_query :
            Optional SPARQL CONSTRUCT query that produces the target
            interior from the source. Omit for portal subtypes that do
            not carry a SPARQL transformation (e.g. ``cga:IconPortal``,
            ``cga:SealedPortal``, or downstream subclasses whose
            transformation is specified by a different predicate).
        portal_type :
            RDF type for the portal. Defaults to ``"cga:TransformPortal"``.
            Accepts a prefixed name (``"cga:SealedPortal"``,
            ``"ext:NeuralPortal"``) or a full IRI. The caller is
            responsible for ensuring the type resolves to a declared
            class.
        capabilities :
            Capability IRIs the portal serves, each written as
            ``cga:servesCapability``. :meth:`find_path` and
            :meth:`find_portals_from` take ``capability`` to restrict
            discovery to the portals serving one.
        extra_ttl :
            Additional Turtle triples appended verbatim to the portal
            block before parsing. Useful for portal subclasses that
            carry extra predicates. Applied to both the boundary graph
            and the registry mirror. The string should NOT include
            ``@prefix`` declarations -- the method prepends the
            standard prefix block.
        label :
            Human-readable label. Defaults to "<source> -> <target>".
        graph_iri :
            Explicit boundary graph IRI, other than the registry
            graph's. Defaults to ``"<source_iri>/boundary"``.

        Returns:
        -------
        str
            The portal's IRI (same as the input, returned for chaining).

        Raises:
        ------
        TypeError
            If ``capabilities`` is a single string.
        ValueError
            If an IRI is unsafe, ``graph_iri`` or its default is the
            registry graph's IRI, any graph types ``portal_iri``
            ``cga:PortalTemplate``, a capability is an rdflib ``Literal``
            or ``BNode``, ``extra_ttl`` states ``cga:servesCapability``
            with a literal or blank node, ``extra_ttl`` or a graph
            already declares ``portal_iri`` with a ``cga:sourceHolon``
            other than ``source_iri`` or a ``cga:targetHolon`` other than
            ``target_iri``, ``extra_ttl`` states for another subject more
            than one ``cga:sourceHolon`` or ``cga:targetHolon`` or one
            that is not an IRI, or a graph already declares a subject IRI
            of ``extra_ttl`` with a ``cga:sourceHolon`` or
            ``cga:targetHolon`` other than ``extra_ttl`` states, or
            ``extra_ttl`` states ``cga:isTraversable`` with a value that is
            not a valid ``xsd:boolean``, such as ``"false"`` or ``0``.
            Nothing is written.

        A portal already declared between the same two holons gains the
        triples of the new declaration beside its existing ones.

        .. versionchanged:: 0.9.0
           Added ``capabilities``. Refuses a ``cga:servesCapability``
           value that is not an IRI, a portal IRI already declared
           between other holons, a second pair that ``extra_ttl`` states
           for any subject, an IRI declared as a portal template, the
           registry graph as ``graph_iri`` or as the
           ``<source_iri>/boundary`` default when ``graph_iri`` is
           omitted, and a ``cga:isTraversable`` value in ``extra_ttl``
           that is not an ``xsd:boolean``.

        Examples:
        --------
        Minimal TransformPortal with CONSTRUCT (the 0.3.x/0.4.0 form,
        unchanged)::

            ds.add_portal(
                "urn:portal:a-to-b",
                source_iri="urn:holon:a",
                target_iri="urn:holon:b",
                construct_query="CONSTRUCT { ?s ?p ?o } WHERE { GRAPH ?g { ?s ?p ?o } }",
            )

        SealedPortal with no CONSTRUCT query::

            ds.add_portal(
                "urn:portal:sealed",
                source_iri="urn:holon:a",
                target_iri="urn:holon:b",
                portal_type="cga:SealedPortal",
            )

        Downstream portal subclass carrying extra predicates::

            ds.add_portal(
                "urn:portal:neural",
                source_iri="urn:holon:a",
                target_iri="urn:holon:b",
                portal_type="ext:NeuralPortal",
                extra_ttl='''
                    @prefix ext: <urn:ext:> .
                    <urn:portal:neural> ext:transformRef <urn:model:v1> ;
                        ext:portalWeight 0.87 .
                ''',
            )
        """
        return self._portals.add_portal(
            portal_iri,
            source_iri,
            target_iri,
            construct_query,
            portal_type=portal_type,
            capabilities=capabilities,
            extra_ttl=extra_ttl,
            label=label,
            graph_iri=graph_iri,
        )

    def remove_portal(self, portal_iri: str) -> bool:
        """Remove a portal from the dataset.

        Cleans up all triples with ``portal_iri`` as subject across every
        named graph that contains them (typically the source holon's
        boundary graph and the registry mirror). The boundary graph
        itself is preserved; only the triples about this specific
        portal are deleted.

        Parameters
        ----------
        portal_iri :
            The portal's IRI.

        Returns:
        -------
        bool
            ``True`` if the portal existed and was removed. ``False`` if
            the IRI was not found in any graph (idempotent -- not an
            error).

        Notes:
        -----
        Does NOT remove:

        - The source or target holons
        - The boundary graph itself (other portals or SHACL shapes may
          live there)
        - Provenance activities referencing this portal

        When ``metadata_updates="eager"``, metadata for each affected
        graph is refreshed after the removal.

        .. versionchanged:: 0.9.0
           Returns ``False`` and removes nothing for an IRI that any
           graph types ``cga:PortalTemplate``; see
           :meth:`remove_portal_template`.
        """
        return self._portals.remove_portal(portal_iri)

    # ══════════════════════════════════════════════════════════
    # Portal templates (0.9.0)
    # ══════════════════════════════════════════════════════════

    def add_portal_template(
        self,
        template_iri: str,
        holon_iri: str,
        source_iri: str,
        construct_query: str,
        *,
        source_layer: str | None = None,
        capabilities: Iterable[str] = (),
        extra_ttl: str | None = None,
        label: str | None = None,
        graph_iri: str | None = None,
    ) -> str:
        """Declare a portal template in the boundary graph of ``holon_iri``.

        A template is a ``cga:PortalTemplate``: it names its source holon
        and CONSTRUCT query and leaves the target unbound.
        :meth:`traverse_template` binds a target for each traversal and
        writes nothing to the source holon's boundary graph. Templates are
        not portals; :meth:`find_path` and the ``find_portals_*`` methods
        never return them.

        The registry records ``<holon_iri> cga:offersTemplate <template>``.
        The graph the template is written to is not registered as a layer
        of ``holon_iri``, as for :meth:`add_portal`. :meth:`remove_holon`
        removes the template with its source holon or with ``holon_iri``.
        To change a template, remove it with :meth:`remove_portal_template`
        and declare it again.

        Parameters
        ----------
        template_iri :
            IRI for the template resource.
        holon_iri :
            The holon that offers the template, typically the holon that
            provides the capability it serves. The template is written to
            this holon's boundary graph and mirrored into the registry.
        source_iri :
            IRI of the source holon whose data the query reads.
        construct_query :
            SPARQL CONSTRUCT query run against the source on each traversal.
        source_layer :
            ``cga:sourceLayer`` value as a prefixed name or IRI:
            ``"cga:ProjectionRole"``, ``"cga:InteriorRole"``, or
            ``"cga:DatasetRole"``. Without it the query reads the source's
            projection graphs if any, else its interior graphs, as for a
            portal.
        capabilities :
            Capability IRIs the template serves, each written as
            ``cga:servesCapability``.
        extra_ttl :
            Additional Turtle appended to the template block, as for
            :meth:`add_portal`. ``<template> cga:isTraversable false``
            stated in it suspends the template. Beyond its
            ``cga:servesCapability`` and ``cga:isTraversable`` values, what
            it states about the template is not checked, so a second
            ``cga:constructQuery`` stated in it is written with the
            template.
        label :
            Human-readable label. Defaults to ``"<source> -> ?"``.
        graph_iri :
            Explicit graph to write to, other than the registry graph's.
            Defaults to ``"<holon_iri>/boundary"``.

        Returns:
        -------
        str
            The template's IRI.

        Raises:
        ------
        TypeError
            If ``capabilities`` is a single string.
        ValueError
            If an IRI is unsafe, ``source_layer`` is neither a prefixed
            name nor a safe IRI, ``graph_iri`` or its default is the
            registry graph's IRI, any graph already types
            ``template_iri`` ``cga:PortalTemplate``, any graph states
            ``template_iri`` with ``cga:sourceHolon`` and
            ``cga:targetHolon``, as for a portal, a capability is an
            rdflib ``Literal`` or ``BNode``, ``extra_ttl`` states
            ``cga:servesCapability`` with a literal or blank node,
            ``extra_ttl`` states a second pair for another subject, or
            ``extra_ttl`` states ``cga:isTraversable`` with a value that is
            not a valid ``xsd:boolean``, as :meth:`add_portal` refuses.
            Nothing is written.

        .. versionadded:: 0.9.0
        """
        return self._portals.add_portal_template(
            template_iri,
            holon_iri,
            source_iri,
            construct_query,
            source_layer=source_layer,
            capabilities=capabilities,
            extra_ttl=extra_ttl,
            label=label,
            graph_iri=graph_iri,
        )

    def remove_portal_template(self, template_iri: str) -> bool:
        """Remove a portal template's triples from every graph that holds them.

        Returns ``True`` if the template existed. Returns ``False`` and
        removes nothing when no graph types ``template_iri``
        ``cga:PortalTemplate``, which includes a portal's IRI. The
        ``cga:offersTemplate`` triples naming the template are removed.
        Provenance activities that used the template are kept.

        .. versionadded:: 0.9.0
        """
        return self._portals.remove_portal_template(template_iri)

    def find_portal_templates(self, *, capability: str | None = None) -> list[PortalTemplateInfo]:
        """Discover portal templates.  Pure SPARQL.

        Parameters
        ----------
        capability :
            If given, return only templates declaring
            ``cga:servesCapability`` this capability IRI.

        Returns:
        -------
        list[PortalTemplateInfo]
            One entry per template, ordered by IRI.

        .. versionadded:: 0.9.0
        """
        return self._portals.find_portal_templates(capability=capability)

    def get_portal_template(self, template_iri: str) -> PortalTemplateInfo | None:
        """Return the portal template at ``template_iri``, or None.

        .. versionadded:: 0.9.0
        """
        return self._portals.get_portal_template(template_iri)

    # ══════════════════════════════════════════════════════════
    # Portal discovery (SPARQL-driven)
    # ══════════════════════════════════════════════════════════

    def iter_portals_from(
        self,
        source_iri: str,
        *,
        limit: int | None = None,
        offset: int | None = None,
        capability: str | None = None,
    ):
        """Yield portals originating from a holon.

        Portals are yielded once per portal and target, ordered by portal
        IRI and then target IRI, with every blank-node portal after every
        IRI portal. ``limit`` and ``offset`` count those portals, not
        query rows. A target that is not an IRI, which only another writer
        can store, has no specified place among a portal's targets, so a
        page can place it differently from the unpaged listing.
        ``portal_type``, ``label``, and ``construct_query`` are chosen as
        :class:`~holonic.model.PortalInfo` states.

        Parameters
        ----------
        limit :
            Maximum number of portals to yield.
        offset :
            Number of portals to skip.
        capability :
            If given, yield only portals declaring
            ``cga:servesCapability`` this capability IRI in a graph that
            states the source and target.

        Yields:
        ------
        PortalInfo

        .. versionadded:: 0.5.0
        .. versionchanged:: 0.9.0
           Added ``capability``. Pages by portal and orders by IRI; a
           portal with several types or labels was yielded once per
           combination.
        """
        return self._portals.iter_portals_from(
            source_iri, limit=limit, offset=offset, capability=capability
        )

    def find_portals_from(
        self,
        source_iri: str,
        *,
        limit: int | None = None,
        offset: int | None = None,
        capability: str | None = None,
    ) -> list[PortalInfo]:
        """Discover portals originating from a holon.  Pure SPARQL.

        Returns a materialized list. For lazy iteration, use
        :meth:`iter_portals_from`, whose ordering and paging this
        follows. With ``capability``, only portals declaring
        ``cga:servesCapability`` that capability IRI are returned.

        .. versionchanged:: 0.9.0
           Added ``capability``. Pages by portal rather than by query row.
        """
        return self._portals.find_portals_from(
            source_iri, limit=limit, offset=offset, capability=capability
        )

    def iter_portals_to(
        self,
        target_iri: str,
        *,
        limit: int | None = None,
        offset: int | None = None,
    ):
        """Yield portals targeting a holon.

        Portals are yielded once per portal and source, ordered by portal
        IRI and then source IRI, with every blank-node portal after every
        IRI portal. ``limit`` and ``offset`` count those portals, not
        query rows. A source that is not an IRI, which only another writer
        can store, has no specified place among a portal's sources, so a
        page can place it differently from the unpaged listing.
        ``portal_type``, ``label``, and ``construct_query`` are chosen as
        :class:`~holonic.model.PortalInfo` states.

        Parameters
        ----------
        limit :
            Maximum number of portals to yield.
        offset :
            Number of portals to skip.

        Yields:
        ------
        PortalInfo

        .. versionadded:: 0.5.0
        .. versionchanged:: 0.9.0
           Pages by portal and orders by IRI; a portal with several types
           or labels was yielded once per combination.
        """
        return self._portals.iter_portals_to(target_iri, limit=limit, offset=offset)

    def find_portals_to(
        self,
        target_iri: str,
        *,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[PortalInfo]:
        """Discover portals targeting a holon.  Pure SPARQL.

        Returns a materialized list. For lazy iteration, use
        :meth:`iter_portals_to`, whose ordering and paging this follows.

        .. versionchanged:: 0.9.0
           Pages by portal rather than by query row.
        """
        return self._portals.find_portals_to(target_iri, limit=limit, offset=offset)

    def find_portal(self, source_iri: str, target_iri: str) -> PortalInfo | None:
        """Find a direct portal between two holons.  Returns None if none exists."""
        return self._portals.find_portal(source_iri, target_iri)

    def find_path(
        self,
        source_iri: str,
        target_iri: str,
        *,
        include_blocked: bool = False,
        capability: str | None = None,
    ) -> list[PortalInfo] | None:
        """Find a portal chain via BFS over the SPARQL-discovered portal graph.

        Returns a list of PortalInfo forming a path, or None if unreachable.

        Parameters
        ----------
        source_iri, target_iri :
            Source and target holon IRIs.
        include_blocked :
            If True, the path may cross a portal typed ``cga:SealedPortal``
            or a subclass of it, or a portal declaring
            a ``cga:isTraversable`` value other than ``true``, which :meth:`traverse` refuses. Use
            it to discover a route rather than to follow one.
        capability :
            If given, every portal on the path is named by an IRI and
            declares ``cga:servesCapability`` this capability IRI in a
            graph that states the source and target the path uses.

        Each portal's ``is_traversable`` is False where ``include_blocked``
        let the path cross a blocked portal.

        .. versionchanged:: 0.9.0
           Skips sealed and non-traversable portals by default. Added
           ``include_blocked`` and ``capability``.
        """
        return self._portals.find_path(
            source_iri, target_iri, include_blocked=include_blocked, capability=capability
        )

    # ══════════════════════════════════════════════════════════
    # Layer collection
    #
    # Shared by portal traversal (which scopes a CONSTRUCT to a subset
    # of a holon's layers) and membrane validation (which unions a
    # holon's interiors and boundaries). Both assemble a queryable view
    # out of registered layer graphs, and both have to tolerate a layer
    # that is registered but not yet materialized.
    # ══════════════════════════════════════════════════════════

    def _safe_layer_graph(
        self,
        graph_iri: str,
        *,
        missing: list[str] | None = None,
    ) -> Graph:
        """Fetch a registered layer graph, treating "absent" as empty.

        A layer can be registered (``cga:hasInterior`` /
        ``cga:hasBoundary``) before it holds any triples. On Fuseki that
        layer answers 404 to a Graph Store Protocol read, so collecting
        it raised and aborted validation -- and because
        :meth:`validate_all` walks every holon in one loop, a single
        unmaterialized layer anywhere took down validation for the whole
        holarchy.

        For a *union* collection an absent layer contributes no triples,
        so the two cases are equivalent and it is returned as empty.
        Only :class:`~holonic.backends.store.GraphNotFoundError` is
        absorbed: auth failures, connectivity errors, and malformed
        responses still propagate, so this cannot mask a store that is
        merely unreachable. In-memory backends already return an empty
        graph for an unknown IRI, so this is a no-op there.

        Parameters
        ----------
        missing :
            If given, the IRI of each absent graph is appended. Callers
            collecting *shapes* pass this so an empty shapes graph can
            report why it is empty instead of silently reading as "no
            constraints defined" -- see :meth:`validate_membrane`.

        .. versionadded:: 0.8.0
        """
        try:
            return self.backend.get_graph(graph_iri)
        except GraphNotFoundError:
            log.debug("layer graph %s is registered but not materialized", graph_iri)
            if missing is not None:
                missing.append(graph_iri)
            return Graph()

    # ══════════════════════════════════════════════════════════
    # Portal traversal
    # ══════════════════════════════════════════════════════════

    def traverse_portal(
        self,
        portal_iri: str,
        *,
        inject_into: str | None = None,
        unscoped_portals_allowed: bool = False,
    ) -> Graph:
        """Execute a portal's CONSTRUCT query against the dataset.

        The CONSTRUCT query is read FROM the dataset (not passed as arg).
        This is the graph-native pattern: the portal definition IS the
        traversal specification.

        Raises :class:`SealedPortalError` if the portal is typed
        ``cga:SealedPortal`` or a subclass of it, or declares
        a ``cga:isTraversable`` value other than ``true`` -- traversal is explicitly blocked
        regardless of whether the portal carries a CONSTRUCT query. A portal
        typed ``cga:IconPortal`` or a subclass of it returns an empty graph
        and injects nothing. The type and ``cga:isTraversable`` are read
        from the graphs that declare the portal, and a subclass is
        recognized when the registry or the ontology graph states its
        ``rdfs:subClassOf`` chain.

        Raises :class:`ValueError` if any graph types ``portal_iri``
        ``cga:PortalTemplate``. A template is traversed with
        :meth:`traverse_template`.

        The CONSTRUCT is **scoped to the source holon** (its projections if
        any, else its raw interior). Running against the whole dataset --
        which can expose other holons' interiors and leak PII -- is
        fail-closed: it requires an explicit opt-in (see
        ``unscoped_portals_allowed``). A portal whose source has neither
        projections nor interiors raises :class:`ValueError` rather than
        silently widening to the whole dataset.

        Parameters
        ----------
        portal_iri :
            IRI of the portal to traverse.
        inject_into :
            If provided, the resulting triples are also appended into
            this named graph in the dataset. Raises :class:`ValueError`,
            before anything is written, if :func:`validate_iri` rejects it.
        unscoped_portals_allowed :
            Opt in to the legacy behaviour of running the CONSTRUCT against
            the entire dataset. Equivalent to declaring
            ``cga:sourceLayer cga:DatasetRole`` on the portal. Off by
            default (fail-closed).

        Returns:
        -------
        rdflib.Graph
            The projected triples.
        """
        return self._traversal.traverse_portal(
            portal_iri,
            inject_into=inject_into,
            unscoped_portals_allowed=unscoped_portals_allowed,
        )

    # ── traverse() helpers (CQ2 decomposition) ───────────────────

    def traverse(
        self,
        source_iri: str,
        target_iri: str,
        *,
        inject: bool = True,
        validate: bool = True,
        fail_on_breach: bool = False,
        agent_iri: str | None = None,
        unscoped_portals_allowed: bool = False,
    ) -> tuple[Graph, MembraneResult | None]:
        """High-level: find a portal, traverse it, optionally validate and record.

        Parameters
        ----------
        source_iri, target_iri :
            Source and target holon IRIs.
        inject :
            If True, inject projected triples into the target's first interior.
        validate :
            If True, validate the target membrane: after injection, or
            before it when ``fail_on_breach`` is True.
        fail_on_breach :
            If True, validate the projection together with the target's
            interiors before writing it, and write it only when the
            membrane is not COMPROMISED. When validation returns
            COMPROMISED, raise :class:`MembraneBreachError`; when it raises,
            such as :class:`ShapeTargetError`, propagate the exception. In
            both cases nothing is written to the target interior; a
            target with no registered interior still gets
            ``<target>/interior`` bound in the registry. The
            ``on_validation`` hooks run before the write.
            Implies ``validate=True``.
        agent_iri :
            If provided, record PROV-O provenance.
        unscoped_portals_allowed :
            Forwarded to :meth:`traverse_portal`; opt in to running the
            portal CONSTRUCT against the whole dataset (fail-closed off by
            default).

        A portal typed ``cga:IconPortal`` or a subclass of it yields an
        empty graph: nothing is injected or registered on the target, and no
        traversal activity is recorded.
        Validation still runs when requested.

        A direct portal that is neither sealed nor marked with
        a ``cga:isTraversable`` value other than ``true`` is chosen over a blocked one.

        Returns:
        -------
        (projected_graph, membrane_result_or_none)

        Raises:
        ------
        SealedPortalError
            If every direct portal between the two holons is blocked, a
            blank node, or named by an IRI that :func:`validate_iri`
            rejects, and the one ``find_portal`` returns is typed
            ``cga:SealedPortal`` or a subclass of it, or declares
            a ``cga:isTraversable`` value other than ``true``.
        ValueError
            If no direct portal exists, or if every direct portal is
            blocked, a blank node, or named by such an IRI and the one
            ``find_portal`` returns is a blank node or named by such an IRI.
            Also if :func:`validate_iri` rejects ``source_iri``,
            ``target_iri``, or a non-empty ``agent_iri``; these are checked
            before anything is written.
        """
        return self._traversal.traverse(
            source_iri,
            target_iri,
            inject=inject,
            validate=validate,
            fail_on_breach=fail_on_breach,
            agent_iri=agent_iri,
            unscoped_portals_allowed=unscoped_portals_allowed,
        )

    def traverse_template(
        self,
        template_iri: str,
        target_iri: str,
        *,
        inject: bool = True,
        validate: bool = True,
        fail_on_breach: bool = False,
        agent_iri: str | None = None,
        unscoped_portals_allowed: bool = False,
    ) -> tuple[Graph, MembraneResult | None]:
        """Traverse a portal template into a target bound for this call.

        Runs the template's CONSTRUCT against its source holon, scoped as
        :meth:`traverse_portal` scopes a portal's (``cga:sourceLayer``,
        else the source's projections, else its interiors), then injects,
        validates, and records as :meth:`traverse` does. Nothing is
        written to the source holon's graphs or to the template's
        declaration, so traversals of one template into different targets
        leave no state behind them but their own target's.

        A template that a graph declaring it types ``cga:SealedPortal`` or
        marks with a ``cga:isTraversable`` value other than ``true`` is not
        traversed, as for a portal. A
        template typed ``cga:IconPortal`` is rejected, because a template
        carries a CONSTRUCT query. The target is not required to be a
        registered holon. For an unregistered target IRI the projection is
        injected into ``<target_iri>/interior`` and that graph is
        registered with ``cga:hasInterior``.

        Parameters
        ----------
        template_iri :
            IRI of a ``cga:PortalTemplate``.
        target_iri :
            The holon to inject into.
        inject :
            If True, inject projected triples into the target's first interior.
        validate :
            If True, validate the target membrane: after injection, or
            before it when ``fail_on_breach`` is True.
        fail_on_breach :
            If True, validate the projection together with the target's
            interiors before writing it, and write it only when the
            membrane is not COMPROMISED. When validation returns
            COMPROMISED, raise :class:`MembraneBreachError`; when it raises,
            such as :class:`ShapeTargetError`, propagate the exception. In
            both cases nothing is written to the target interior; a
            target with no registered interior still gets
            ``<target>/interior`` bound in the registry. The
            ``on_validation`` hooks run before the write.
            Implies ``validate=True``.
        agent_iri :
            If provided, record a PROV-O traversal activity in the target's
            context graph that names the template with ``prov:used`` and
            with ``prov:qualifiedAssociation`` / ``prov:hadPlan``, and
            enable the projection-hash no-op check.
        unscoped_portals_allowed :
            Run the CONSTRUCT against the whole dataset, as for
            :meth:`traverse_portal`.

        Returns:
        -------
        (projected_graph, membrane_result_or_none)

        Raises:
        ------
        SealedPortalError
            If a graph declaring the template types it ``cga:SealedPortal`` or
            marks it with a ``cga:isTraversable`` value other than ``true``
            (``declared_not_traversable`` is then True). Nothing is injected or recorded.
        ValueError
            If ``template_iri`` is not a ``cga:PortalTemplate`` with a
            ``cga:sourceHolon``, is typed ``cga:IconPortal``, carries no
            CONSTRUCT query, or cannot be scoped, or if :func:`validate_iri`
            rejects ``template_iri``, ``target_iri``, or a non-empty
            ``agent_iri``. An argument is checked before anything is written.
        MembraneBreachError
            If ``fail_on_breach=True`` and the target is COMPROMISED.

        .. versionadded:: 0.9.0
        """
        return self._traversal.traverse_template(
            template_iri,
            target_iri,
            inject=inject,
            validate=validate,
            fail_on_breach=fail_on_breach,
            agent_iri=agent_iri,
            unscoped_portals_allowed=unscoped_portals_allowed,
        )

    def traverse_path(
        self,
        source_iri: str,
        target_iri: str,
        *,
        validate: bool = True,
        fail_on_breach: bool = False,
        agent_iri: str | None = None,
        capability: str | None = None,
        unscoped_portals_allowed: bool = False,
    ) -> list[tuple[Graph, MembraneResult | None]]:
        """Execute a multi-hop traversal along the shortest portal path.

        Calls :meth:`find_path` to discover the route, then traverses each
        portal of that route in sequence, with the behavior of
        :meth:`traverse` for that portal. Each hop's projected graph and
        membrane result are collected and returned.

        Parameters
        ----------
        source_iri, target_iri :
            Source and ultimate target holon IRIs.
        validate :
            If True, validate the membrane at each hop.
        fail_on_breach :
            If True and any hop produces COMPROMISED, raise
            :class:`MembraneBreachError` immediately (remaining
            hops are not executed).
        agent_iri :
            If provided, record PROV-O provenance per hop.
        capability :
            Passed to :meth:`find_path`; every portal on the path declares
            ``cga:servesCapability`` this capability IRI.
        unscoped_portals_allowed :
            Passed to :meth:`traverse_portal` for each hop; opt in to
            running each portal CONSTRUCT against the whole dataset
            (fail-closed off by default).

        Returns:
        -------
        list[tuple[Graph, MembraneResult | None]]
            One entry per hop in the path.

        Raises:
        ------
        ValueError
            If no path exists between source and target, or if
            :func:`validate_iri` rejects a non-empty ``agent_iri``, which is
            checked before the first hop.
        MembraneBreachError
            If ``fail_on_breach=True`` and a hop produces COMPROMISED.

        .. versionadded:: 0.6.0
        .. versionchanged:: 0.9.0
           Added ``capability`` and ``unscoped_portals_allowed``.
        """
        return self._traversal.traverse_path(
            source_iri,
            target_iri,
            validate=validate,
            fail_on_breach=fail_on_breach,
            agent_iri=agent_iri,
            capability=capability,
            unscoped_portals_allowed=unscoped_portals_allowed,
        )

    # ══════════════════════════════════════════════════════════
    # Membrane validation
    # ══════════════════════════════════════════════════════════

    @staticmethod
    def _no_shapes_report(missing: list[str]) -> str:
        """Explain an empty shapes graph, naming unmaterialized layers.

        Delegates to :func:`holonic._membrane.no_shapes_report`, which is
        module-level there because both validation and the ``dry_run``
        preflight need it.
        """
        from holonic._membrane import no_shapes_report

        return no_shapes_report(missing)

    def dry_run(
        self,
        source_iri: str,
        target_iri: str,
    ) -> tuple[Graph, MembraneResult]:
        """Simulate a traversal without mutating any state.

        Runs the portal's CONSTRUCT query, merges the result with the
        target's existing interior(s) in a temporary graph, and validates
        against the target's boundary shapes. Nothing is written to the
        dataset.

        Validation applies SPARQL-based targets and runs no SHACL rules, as
        :meth:`validate_membrane` does, and ``result.focus_node_counts``
        counts focus nodes in the merged graph.

        Useful for CI/CD validation of CONSTRUCT query changes, mapping
        updates, and interactive development.

        The portal is chosen as :meth:`traverse` chooses it.

        Parameters
        ----------
        source_iri, target_iri :
            Source and target holon IRIs.

        Returns:
        -------
        (projected_graph, membrane_result)
            The projected triples and what-if membrane validation.

        Raises:
        ------
        SealedPortalError
            If every direct portal between the two holons is blocked, a
            blank node, or named by an IRI that :func:`validate_iri`
            rejects, and the one ``find_portal`` returns is typed
            ``cga:SealedPortal`` or a subclass of it, or declares
            a ``cga:isTraversable`` value other than ``true``.
        ValueError
            If no direct portal exists, or if every direct portal is
            blocked, a blank node, or named by such an IRI and the one
            ``find_portal`` returns is a blank node or named by such an IRI.
            Also if the target's boundary graphs state two or more distinct
            values of ``cga:untargetedTypeSeverity`` for the target.
        ShapeTargetError
            If the targets of one of the target's boundary shapes cannot be
            evaluated.

        .. versionadded:: 0.6.0
        """
        return self._traversal.dry_run(source_iri, target_iri)

    def validate_membrane(self, holon_iri: str) -> MembraneResult:
        """Validate a holon's interior(s) against its boundary shape(s).

        Collects all cga:hasInterior graphs as data and all cga:hasBoundary
        graphs as shapes, then runs pyshacl with SHACL Advanced Features, so
        that shapes with SPARQL-based targets (``sh:target``) apply, and
        without SHACL rules (``sh:rule``), which are ignored with a logged
        warning. ``result.untargeted`` lists typed interior nodes no shape
        targets, and ``result.focus_node_counts`` gives each targeted node
        shape the number of focus nodes its targets select.

        Raises:
            ShapeTargetError: When the targets of a boundary shape cannot be
                evaluated.
            ValueError: When the holon's boundary graphs state two or more
                distinct values of ``cga:untargetedTypeSeverity`` for it.

        .. versionchanged:: 0.9.0
           Applies SPARQL-based targets, ignores SHACL rules, and fills
           ``focus_node_counts``.
        """
        return self._membrane.validate_membrane(holon_iri)

    def validate_all(self) -> dict[str, MembraneResult]:
        """Validate membranes for all holons in the holarchy.

        Returns a dict mapping holon IRI to its
        :class:`MembraneResult`. Holons without boundary shapes
        still appear in the result (they will be INTACT with
        ``conforms=True``).

        .. versionadded:: 0.6.0
        """
        return self._membrane.validate_all()

    # ══════════════════════════════════════════════════════════
    # Provenance (SPARQL UPDATE)
    # ══════════════════════════════════════════════════════════

    def record_traversal(
        self,
        portal_iri: str,
        source_iri: str,
        target_iri: str,
        agent_iri: str,
        *,
        context_graph: str | None = None,
    ) -> str:
        """Record a portal traversal as a PROV-O Activity via SPARQL UPDATE.

        The activity uses both ``source_iri`` and ``portal_iri``
        (``prov:used``), generates ``target_iri``, and carries a
        ``prov:qualifiedAssociation`` whose ``prov:agent`` is ``agent_iri``
        and whose ``prov:hadPlan`` is ``portal_iri``. Returns the activity
        IRI. Of the two ``prov:used`` values, the portal is the one the
        association names with ``prov:hadPlan``, and the source is the one
        ``target_iri`` ``prov:wasDerivedFrom``.

        .. versionchanged:: 0.9.0
           Also records ``prov:used`` the portal and the qualified
           association.
        """
        return self._provenance.record_traversal(
            portal_iri,
            source_iri,
            target_iri,
            agent_iri,
            context_graph=context_graph,
        )

    def record_validation(
        self,
        holon_iri: str,
        health: MembraneHealth,
        agent_iri: str,
        *,
        context_graph: str | None = None,
    ) -> str:
        """Record a membrane validation as a PROV-O Activity."""
        return self._provenance.record_validation(
            holon_iri,
            health,
            agent_iri,
            context_graph=context_graph,
        )

    def _build_surface_report(self, holon_iri: str) -> SurfaceReport | None:
        """Build a surface report from a holon's boundary shapes."""
        return self._provenance._build_surface_report(holon_iri)

    def collect_audit_trail(
        self,
        *,
        limit: int | None = None,
        offset: int | None = None,
        since: str | None = None,
        kind: str | None = None,
    ) -> AuditTrail:
        """Collect the provenance audit trail from context graphs.

        Queries all PROV-O activities across every context graph in the
        dataset, correlates traversals with validations, and builds
        surface reports from boundary shapes.

        Parameters
        ----------
        limit :
            Maximum number of activities to return. None means all.
        offset :
            Number of activities to skip. None means 0.
        since :
            ISO-8601 timestamp. Only return activities started after
            this time. Pushed to the SPARQL engine via FILTER.
        kind :
            Filter by activity type: ``'traversal'`` or
            ``'validation'``. None means both.

        Returns:
        -------
        AuditTrail

        Raises:
        ------
        ValueError
            If ``since`` is not a well-formed ``xsd:dateTime``.

        .. versionchanged:: 0.7.0
            Added ``limit``, ``offset``, ``since``, ``kind``.

        .. versionchanged:: 0.8.0
            ``since`` is validated as an ``xsd:dateTime`` and emitted
            through rdflib's ``n3()`` instead of being interpolated raw
            into the ``FILTER``. A malformed value now raises
            ``ValueError`` rather than reaching the SPARQL engine.
        """
        return self._provenance.collect_audit_trail(
            limit=limit,
            offset=offset,
            since=since,
            kind=kind,
        )

    # ══════════════════════════════════════════════════════════
    # RDFS entailment (proposed extension)
    # ══════════════════════════════════════════════════════════

    def materialize_rdfs(
        self,
        holon_iri: str,
        alignment_iris: list[str] | None = None,
    ) -> str:
        """Materialize RDFS entailment for a holon using alignment axioms.

        Creates an /interior/inferred named graph containing the delta
        (new triples from RDFS closure not in the original interiors).

        Returns the IRI of the inferred graph.
        """
        try:
            import owlrl
        except ImportError:
            raise ImportError("owlrl is required for RDFS materialization: pip install owlrl")

        # Collect original interior triples
        interior_rows = self.backend.query(Q.GET_HOLON_INTERIORS, holon=_bind_iri(holon_iri))
        originals = Graph()
        for row in interior_rows:
            g = self.backend.get_graph(row["graph"])
            for triple in g:
                originals.add(triple)

        # Merge with alignment axioms
        temp = Graph()
        for triple in originals:
            temp.add(triple)
        for align_iri in alignment_iris or []:
            align_rows = self.backend.query(Q.GET_HOLON_INTERIORS, holon=_bind_iri(align_iri))
            for row in align_rows:
                g = self.backend.get_graph(row["graph"])
                for triple in g:
                    temp.add(triple)

        # Apply RDFS closure
        owlrl.DeductiveClosure(owlrl.RDFS_Semantics).expand(temp)

        # Compute delta
        inferred = Graph()
        original_set = set(originals)
        for triple in temp:
            if triple not in original_set:
                inferred.add(triple)

        # Store in named graph
        inferred_iri = f"{holon_iri}/interior/inferred"
        self.backend.put_graph(inferred_iri, inferred)
        self._register_layer(holon_iri, inferred_iri, "hasInterior")

        return inferred_iri

    # ══════════════════════════════════════════════════════════
    # Raw SPARQL access
    # ══════════════════════════════════════════════════════════

    def query(self, sparql: str, **bindings) -> list[dict[str, Any]]:
        """Run a SELECT query against the full dataset."""
        return self.backend.query(sparql, **bindings)

    def construct(self, sparql: str, **bindings) -> Graph:
        """Run a CONSTRUCT query against the full dataset."""
        return self.backend.construct(sparql, **bindings)

    def update(self, sparql: str) -> None:
        """Run a SPARQL UPDATE against the dataset."""
        self.backend.update(sparql)

    # ══════════════════════════════════════════════════════════
    # Projections
    #
    # Three projection methods serve different purposes:
    #
    #   project_holon(holon_iri)
    #       Ad-hoc LPG projection of a single holon's interiors.
    #       Merges interior graphs, runs structural collapse
    #       (types, literals, blank nodes), returns a ProjectedGraph.
    #       No pipeline, no provenance, no PROV-O activity recorded.
    #       Use for interactive exploration and visualization.
    #
    #   project_holarchy()
    #       Topology projection of the entire holarchy. Nodes are
    #       holons; edges are cga:memberOf and portal connections.
    #       Returns a ProjectedGraph for NetworkX/graphology export.
    #
    #   run_projection(holon_iri, spec_iri)
    #       Execute a registered ProjectionPipelineSpec against a
    #       holon.  Runs each step in declared order (Python
    #       transforms + inline CONSTRUCT). Records a full PROV-O
    #       activity in the context graph with transform versions,
    #       host metadata, and timing. Use for governed, auditable
    #       projection workflows.
    #
    # Despite the similar names, project_holon and run_projection
    # are not aliases.  project_holon is a quick structural tool;
    # run_projection is a governed pipeline executor with provenance.
    # ══════════════════════════════════════════════════════════

    def project_holon(
        self,
        holon_iri: str,
        *,
        store_as: str | None = None,
        **lpg_kwargs,
    ):
        """Project a holon's interior(s) into an LPG-style structure.

        Ad-hoc structural projection: merges all interior graphs, runs
        ``project_to_lpg()`` for type/literal/blank-node collapse, and
        returns a :class:`ProjectedGraph`. No pipeline spec is needed
        and no PROV-O activity is recorded.

        For governed, auditable projections with provenance, use
        :meth:`run_projection` with a registered
        :class:`ProjectionPipelineSpec` instead.

        Parameters
        ----------
        holon_iri :
            The holon to project.
        store_as :
            If provided, serialize the LPG back to triples and store
            in this named graph (registered as a projection layer).
            Raises :class:`ValueError`, before anything is written, if
            :func:`validate_iri` rejects it.
        **lpg_kwargs :
            Forwarded to project_to_lpg() -- collapse_types, resolve_blanks, etc.

        Returns:
        -------
        ProjectedGraph
        """
        from holonic.projections import project_to_lpg

        if store_as:
            _validate_iri(store_as, "store_as")
        interior_rows = self.backend.query(Q.GET_HOLON_INTERIORS, holon=_bind_iri(holon_iri))
        graphs = [self.backend.get_graph(r["graph"]) for r in interior_rows]

        if not graphs:
            from holonic.projections import ProjectedGraph

            return ProjectedGraph()

        lpg = project_to_lpg(sum(graphs, Graph()), **lpg_kwargs)

        if store_as:
            # Serialize back to triples for storage
            result_graph = Graph(identifier=PROJ + str(uuid4()))
            from rdflib import Literal as Lit
            from rdflib import URIRef as URef
            from rdflib.namespace import RDF as _RDF
            from rdflib.namespace import RDFS as _RDFS

            for iri, node in lpg.nodes.items():
                subj = URef(iri)
                for t in node.types:
                    result_graph.add((subj, _RDF.type, URef(t)))
                if node.label:
                    result_graph.add((subj, _RDFS.label, Lit(node.label)))
            for edge in lpg.edges:
                result_graph.add(
                    (
                        URef(edge.source),
                        URef(edge.predicate),
                        URef(edge.target),
                    )
                )
            self.backend.put_graph(store_as, result_graph)
            self._register_layer(holon_iri, store_as, "hasProjection")
            self._maybe_refresh(store_as)

        return lpg

    def project_holarchy(self, **lpg_kwargs):
        """Project the entire holarchy structure into an LPG.

        Nodes are holons; edges are cga:memberOf and portal connections.
        Useful for visualizing the holarchy topology.

        Returns:
        -------
        ProjectedGraph
        """
        from holonic.projections import project_to_lpg

        # Build a graph of holarchy structure from the registry
        structure = self.backend.construct("""
            PREFIX cga:  <urn:holonic:ontology:>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

            CONSTRUCT {
                ?holon a cga:Holon ;
                    rdfs:label ?label ;
                    cga:memberOf ?parent .
                ?portal cga:sourceHolon ?src ;
                    cga:targetHolon ?tgt ;
                    rdfs:label ?plabel .
            }
            WHERE {
                {
                    graph ?g {
                        ?holon a cga:Holon .
                        OPTIONAL { ?holon rdfs:label ?label }
                        OPTIONAL { ?holon cga:memberOf ?parent }
                    }
                }
                UNION
                {
                    graph ?g {
                        ?portal cga:sourceHolon ?src ;
                            cga:targetHolon ?tgt .
                        OPTIONAL { ?portal rdfs:label ?plabel }
                    }
                }
            }
        """)

        return project_to_lpg(structure, **lpg_kwargs)

    def apply_pipeline(
        self,
        holon_iri: str,
        pipeline,
        *,
        store_as: str | None = None,
    ) -> Graph:
        """Apply a ProjectionPipeline to a holon's merged interior(s).

        Parameters
        ----------
        holon_iri :
            The holon whose interiors to project.
        pipeline :
            A ProjectionPipeline instance.
        store_as :
            If provided, store the result as a named graph. Raises
            :class:`ValueError`, before anything is written, if
            :func:`validate_iri` rejects it.

        Returns:
        -------
        rdflib.Graph
        """
        if store_as:
            _validate_iri(store_as, "store_as")
        interior_rows = self.backend.query(Q.GET_HOLON_INTERIORS, holon=_bind_iri(holon_iri))
        graphs = [self.backend.get_graph(r["graph"]) for r in interior_rows]
        merged = sum(graphs, Graph()) if graphs else Graph()

        result = pipeline.apply(merged)

        if store_as:
            self.backend.put_graph(store_as, result)
            self._register_layer(holon_iri, store_as, "hasProjection")
            self._maybe_refresh(store_as)

        return result

    # ══════════════════════════════════════════════════════════
    # Export / serialization
    # ══════════════════════════════════════════════════════════

    def compose(
        self,
        holon_iris: list[str],
        *,
        layers: list[str] | None = None,
    ) -> Graph:
        """Union interior graphs across multiple holons into one view.

        Returns a merged :class:`rdflib.Graph` containing all triples
        from the requested layers of the specified holons. Does not
        persist the result; callers can serialize or query it directly.

        Parameters
        ----------
        holon_iris :
            List of holon IRIs to compose.
        layers :
            Which layer types to include. Defaults to ``["interior"]``.
            Valid values: ``"interior"``, ``"projection"``, ``"boundary"``,
            ``"context"``.

        Returns:
        -------
        rdflib.Graph
            Merged graph.

        .. versionadded:: 0.6.0
        """
        if layers is None:
            layers = ["interior"]

        layer_query_map = {
            "interior": Q.GET_HOLON_INTERIORS,
            "boundary": Q.GET_HOLON_BOUNDARIES,
            "projection": Q.GET_HOLON_PROJECTIONS,
            "context": Q.GET_HOLON_CONTEXTS,
        }

        merged = Graph()
        for holon_iri in holon_iris:
            for layer_name in layers:
                query = layer_query_map.get(layer_name)
                if query is None:
                    continue
                rows = self.backend.query(query, holon=_bind_iri(holon_iri))
                for r in rows:
                    g = self.backend.get_graph(r["graph"])
                    merged += g

        return merged

    @staticmethod
    def _empty_health_distribution() -> dict[str, int]:
        return {"intact": 0, "weakened": 0, "compromised": 0}

    def _persisted_health_distribution(self) -> dict[str, int]:
        """Health distribution from the latest persisted record per holon.

        Reads ``cga:membraneHealth`` at each holon's most-recent validation
        timestamp in one aggregate query (P4). Holons never validated are
        absent from the result and so do not contribute to any bucket.
        """
        dist = self._empty_health_distribution()
        seen: set[str] = set()
        for row in self.backend.query(Q.LATEST_HEALTH):
            holon = row.get("holon")
            if holon is None or holon in seen:
                # A tie on the max timestamp can yield two rows for one
                # holon; count the first deterministically.
                continue
            seen.add(holon)
            # ?health is a urn:holonic:ontology:{Intact,...} IRI.
            key = str(row["health"]).rsplit(":", 1)[-1].lower()
            if key in dist:
                dist[key] += 1
        return dist

    def _live_health_distribution(self, holon_iris: Iterable[str]) -> dict[str, int]:
        """Health distribution by re-validating every membrane (opt-in)."""
        dist = self._empty_health_distribution()
        for iri in holon_iris:
            result = self.validate_membrane(iri)
            dist[result.health.value] += 1
        return dist

    def _stale_holon_iris(self, max_age: timedelta) -> set[str]:
        """IRIs of holons stale beyond ``max_age`` in a single aggregate query.

        A holon is stale if it has never been traversed or its most recent
        traversal is older than the cutoff (P7: one ``MAX(?timestamp)``
        aggregate instead of a per-holon freshness query).
        """
        from datetime import datetime as dt

        cutoff = datetime.now(UTC) - max_age
        stale: set[str] = set()
        for row in self.backend.query(Q.LATEST_TRAVERSALS):
            latest = row.get("latest")
            if not latest:
                stale.add(row["holon"])
                continue
            try:
                last_time = dt.fromisoformat(str(latest))
                if last_time.tzinfo is None:
                    last_time = last_time.replace(tzinfo=UTC)
            except (ValueError, TypeError):
                # Unparseable timestamp -> treat as stale (conservative).
                stale.add(row["holon"])
                continue
            if last_time < cutoff:
                stale.add(row["holon"])
        return stale

    def holarchy_summary(
        self,
        *,
        max_age: timedelta | None = None,
        recent_limit: int = 10,
        live_health: bool = False,
    ):
        """Return an aggregated health snapshot of the holarchy.

        Collects holon/portal counts, root count, membrane health
        distribution, staleness count, and recent activities for
        dashboards that need a consolidated overview.

        Parameters
        ----------
        max_age :
            Staleness threshold. Defaults to 1 hour.
        recent_limit :
            Number of recent activities to include.
        live_health :
            When ``False`` (the default) the health distribution is read
            from the most recent persisted :class:`ValidationRecord` per
            holon in a single aggregate query. Holons that have never been
            validated do not contribute to the distribution. When ``True``
            every holon's membrane is re-validated with pyshacl on the
            spot -- accurate but O(N) round-trips; use only for small
            holarchies or when freshness matters more than latency.

        Returns:
        -------
        HolarchySummary

        .. versionadded:: 0.7.0
        .. versionchanged:: 0.8.0
            Reduced from ~4+N round-trips to a handful of aggregate
            queries. Health is now read from persisted validation records
            by default; pass ``live_health=True`` for the old
            re-validate-every-holon behaviour (audit P4).
        """
        from holonic.console_model import HolarchySummary

        if max_age is None:
            max_age = timedelta(hours=1)

        summaries = self.list_holons_summary()
        holon_count = len(summaries)
        root_count = sum(1 for s in summaries if not s.member_of)

        portal_rows = self.backend.query(Q.COUNT_PORTALS, registry=self._portals._registry())
        portal_count = int(portal_rows[0]["n"]) if portal_rows else 0

        if live_health:
            health_dist = self._live_health_distribution(s.iri for s in summaries)
        else:
            health_dist = self._persisted_health_distribution()

        stale_count = len(self._stale_holon_iris(max_age))

        trail = self.collect_audit_trail(limit=recent_limit)

        return HolarchySummary(
            holon_count=holon_count,
            portal_count=portal_count,
            root_count=root_count,
            health_distribution=health_dist,
            stale_count=stale_count,
            recent_activities=(trail.traversals[:recent_limit]),
        )

    def export_graph(
        self,
        graph_iri: str,
        format: str = "turtle",
    ) -> str:
        """Serialize a single named graph to a string.

        Parameters
        ----------
        graph_iri :
            IRI of the named graph to export.
        format :
            RDF serialization format. Common values: ``"turtle"``,
            ``"xml"``, ``"json-ld"``, ``"nt"`` (N-Triples).
            Passed directly to rdflib's ``Graph.serialize()``.

        Returns:
        -------
        str
            The serialized graph content.

        Raises:
        ------
        ValueError
            If the graph does not exist.

        .. versionadded:: 0.5.0
        """
        if not self.backend.graph_exists(graph_iri):
            raise ValueError(f"Graph {graph_iri!r} does not exist")
        g = self.backend.get_graph(graph_iri)
        return g.serialize(format=format)

    def export(self, format: str = "trig") -> str:
        """Serialize the entire dataset (all named graphs) to a string.

        Parameters
        ----------
        format :
            RDF serialization format that supports named graphs.
            Common values: ``"trig"`` (default), ``"nquads"``.
            Single-graph formats like ``"turtle"`` will lose graph
            boundaries.

        Returns:
        -------
        str
            The serialized dataset content.

        Example:
        -------
        ::

            # Save to file
            with open("holarchy.trig", "w") as f:
                f.write(ds.export())

            # Or export as N-Quads
            nquads = ds.export(format="nquads")

        .. versionadded:: 0.5.0
        """
        from rdflib import Dataset as RdflibDataset

        ds = RdflibDataset()
        for graph_iri in self.backend.list_named_graphs():
            g = self.backend.get_graph(graph_iri)
            ctx = ds.graph(URIRef(graph_iri))
            for s, p, o in g:
                ctx.add((s, p, o))
        return ds.serialize(format=format)

    # ══════════════════════════════════════════════════════════
    # Summary / inspection
    # ══════════════════════════════════════════════════════════

    def summary(self) -> str:
        """Human-readable summary of the holarchy state."""
        holons = self.list_holons()
        portals_rows = self.backend.query(Q.ALL_PORTALS, registry=self._portals._registry())
        graphs = self.backend.list_named_graphs()

        lines = [
            "HolonicDataset",
            f"  Backend: {type(self.backend).__name__}",
            f"  Named graphs: {len(graphs)}",
            f"  Holons: {len(holons)}",
        ]
        for h in holons:
            lines.append(f"    {h.label or h.iri}")
            lines.append(
                f"      interiors: {len(h.interior_graphs)}, boundaries: {len(h.boundary_graphs)}"
            )

        lines.append(f"  Portals: {len(portals_rows)}")
        for r in portals_rows:
            src = r["source"].rsplit("/", 1)[-1].rsplit(":", 1)[-1]
            tgt = r["target"].rsplit("/", 1)[-1].rsplit(":", 1)[-1]
            lbl = r.get("label")
            if lbl:
                lines.append(f"    {lbl} ({src} -> {tgt})")
            else:
                lines.append(f"    {src} -> {tgt}")

        return "\n".join(lines)

    def compute_depth(self, holon_iri: str | None = None):
        """Compute nesting depth from the cga:memberOf chain.

        Depth is not stored -- it is derived from structure.  A root
        holon (no memberOf) has depth 0.  Each memberOf hop adds 1.

        Uses a simple SPARQL query to fetch direct memberOf pairs from
        the registry graph, then walks the parent chain in Python.
        This avoids SPARQL property path limitations in named-graph
        contexts across different engines.

        Parameters
        ----------
        holon_iri :
            If provided, compute depth for a single holon.
            If None, compute for all holons.

        Returns:
        -------
        HolarchyTree
            Dict-like object (``tree[iri]`` -> depth) that also carries
            parent/child relationships and labels.  ``print(tree)``
            renders the holarchy as an indented tree.
        """
        from collections import defaultdict

        from holonic.model import HolarchyTree

        # Fetch all holons with labels and direct parents from the registry
        rows = self.backend.query(f"""
            PREFIX cga:  <urn:holonic:ontology:>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
            SELECT ?holon ?label ?parent
            WHERE {{
                GRAPH <{self.registry_iri}> {{
                    ?holon a cga:Holon .
                    OPTIONAL {{ ?holon rdfs:label ?label }}
                    OPTIONAL {{ ?holon cga:memberOf ?parent }}
                }}
            }}
        """)

        # Build parent map and labels
        parents: dict[str, str] = {}
        labels: dict[str, str] = {}
        all_holons: set[str] = set()
        for r in rows:
            iri = r["holon"]
            all_holons.add(iri)
            if r.get("label"):
                labels[iri] = r["label"]
            if r.get("parent"):
                parents[iri] = r["parent"]

        # Build children map (inverse of parents)
        children: dict[str, list[str]] = defaultdict(list)
        for child, parent in parents.items():
            children[parent].append(child)

        # Walk parent chains to compute depth
        def _depth_of(iri: str) -> int:
            depth = 0
            current = iri
            visited: set[str] = set()
            while current in parents and current not in visited:
                visited.add(current)
                current = parents[current]
                depth += 1
            return depth

        depths = {h: _depth_of(h) for h in all_holons}

        tree = HolarchyTree(
            depths=depths,
            parents=parents,
            children=dict(children),
            labels=labels,
        )

        if holon_iri:
            # Still return the full tree, but ensure the requested holon is present
            if holon_iri not in tree.depths:
                tree.depths[holon_iri] = 0
            return tree

        return tree

    # ══════════════════════════════════════════════════════════
    # Console-friendly summary / detail / neighborhood (0.3.1)
    #
    # These methods support operator-tool browsers that need cheaper
    # listing queries and graph-shaped neighborhood payloads. They
    # are additive -- the existing list_holons/get_holon return the
    # richer HolonInfo type and remain unchanged.
    # ══════════════════════════════════════════════════════════

    def list_holons_summary(self) -> list[HolonSummary]:
        """Return lightweight holon summaries for browser/list views.

        Single SPARQL query -- no per-holon layer fan-out. Use
        ``get_holon_detail()`` for the full picture of one holon.
        """
        return self._console.list_holons_summary()

    def get_holon_detail(self, holon_iri: str) -> HolonDetail | None:
        """Return the full holon descriptor including layer graph IRIs.

        Returns None if the holon is not registered.
        """
        return self._console.get_holon_detail(holon_iri)

    def holon_interior_classes(self, holon_iri: str) -> list[ClassInstanceCount]:
        """Return (rdf:type, instance count) pairs across a holon's interior.

        Empty list if the holon has no interior graphs or no typed
        instances. Counts are DISTINCT subject counts per class.
        """
        return self._console.holon_interior_classes(holon_iri)

    def holon_neighborhood(
        self,
        holon_iri: str,
        depth: int = 1,
    ) -> NeighborhoodGraph:
        """Return a portal-bounded subgraph around a holon, depth-limited.

        BFS over portals from the source holon; each hop adds the
        portal's other endpoint to the node set and the portal itself
        to the edge set. Depth is the maximum number of portal hops
        from the source.

        The result is shaped for direct serialization to graphology
        JSON via ``NeighborhoodGraph.to_graphology()``. Edge keys are
        deterministic (``edge-NNNN``) so re-fetches with the same
        backing data produce stable IDs for diffing.
        """
        return self._console.holon_neighborhood(holon_iri, depth)

    # ══════════════════════════════════════════════════════════
    # Portal browsing (0.3.1)
    # ══════════════════════════════════════════════════════════

    def list_portals(self) -> list[PortalSummary]:
        """Return a flat list of all portals across the dataset."""
        return self._console.list_portals()

    def get_portal(self, portal_iri: str) -> PortalDetail | None:
        """Return the full portal descriptor including the CONSTRUCT body.

        Returns None if no graph declares a portal with that IRI (R4.8).
        Raises ``ValueError`` if ``portal_iri`` is not a valid IRI.
        """
        return self._console.get_portal(portal_iri)

    def portal_traversal_history(
        self,
        portal_iri: str,
        limit: int = 50,
    ) -> list[TraversalRecord]:
        """Return recorded traversals attributable to a single portal.

        See note in ``sparql.py`` PORTAL_TRAVERSAL_HISTORY_TEMPLATE --
        scoped by (source, target) pair, since the current provenance
        schema does not store the portal IRI as a structured triple.
        Returns an empty list if the portal is not registered. Raises
        ``ValueError`` if :func:`validate_iri` rejects the portal's IRI, or
        its source or target holds a character a SPARQL IRIREF excludes.
        """
        return self._provenance.portal_traversal_history(portal_iri, limit)

    def get_activity(
        self,
        activity_iri: str,
    ) -> TraversalRecord | ValidationRecord | None:
        """Look up a single provenance activity by IRI.

        Returns a :class:`TraversalRecord` if the activity has
        ``prov:used`` and ``prov:generated`` predicates (indicating
        a portal traversal), a :class:`ValidationRecord` if it has
        ``cga:validatedHolon``, or None if not found.

        .. versionadded:: 0.7.0
        """
        return self._provenance.get_activity(activity_iri)

    def last_traversal(self, holon_iri: str) -> TraversalRecord | None:
        """Return the most recent traversal targeting a given holon.

        Unlike ``portal_traversal_history()`` (which requires knowing
        the portal IRI), this finds the latest traversal into
        ``holon_iri`` regardless of which portal was used.

        Returns None if no traversal has been recorded.

        .. versionadded:: 0.6.0
        """
        return self._provenance.last_traversal(holon_iri)

    def freshness(self, holon_iri: str) -> timedelta | None:
        """Return time since the most recent traversal into this holon.

        Returns None if no traversal has been recorded.

        .. versionadded:: 0.6.0
        """
        record = self.last_traversal(holon_iri)
        if record is None or record.timestamp is None:
            return None
        from datetime import datetime as dt

        try:
            last_time = dt.fromisoformat(str(record.timestamp))
            if last_time.tzinfo is None:
                last_time = last_time.replace(tzinfo=UTC)
            return datetime.now(UTC) - last_time
        except (ValueError, TypeError):
            return None

    def is_stale(
        self,
        holon_iri: str,
        max_age: timedelta | None = None,
    ) -> bool:
        """Check whether a holon's data is stale.

        Parameters
        ----------
        holon_iri :
            The holon to check.
        max_age :
            Maximum acceptable age. Defaults to 1 hour.

        Returns True if the holon has never been traversed or if
        ``freshness()`` exceeds ``max_age``.

        .. versionadded:: 0.6.0
        """
        if max_age is None:
            max_age = timedelta(hours=1)
        age = self.freshness(holon_iri)
        if age is None:
            return True
        return age > max_age

    def stale_holons(
        self,
        max_age: timedelta | None = None,
    ) -> list[HolonInfo]:
        """Return all holons whose data is stale.

        Parameters
        ----------
        max_age :
            Maximum acceptable age. Defaults to 1 hour.

        .. versionadded:: 0.6.0
        .. versionchanged:: 0.8.0
            Staleness is now computed with a single aggregate query plus the
            2-query :meth:`iter_holons` (was ~5N queries). See audit P7.
        """
        if max_age is None:
            max_age = timedelta(hours=1)
        stale_iris = self._stale_holon_iris(max_age)
        return [h for h in self.iter_holons() if h.iri in stale_iris]

    def derivation_chain(self, holon_iri: str) -> list[str]:
        """Return upstream holon IRIs in derivation order.

        Walks the ``prov:wasDerivedFrom`` chain backward from
        ``holon_iri`` to find all holons that contributed data
        (directly or transitively) via portal traversals. Returns
        a list of holon IRIs (most direct source first). Raises
        ``ValueError`` if ``holon_iri`` or an IRI on the chain holds a
        character a SPARQL IRIREF excludes.

        .. versionadded:: 0.6.0
        """
        return self._provenance.derivation_chain(holon_iri)

    def rollback_traversal(self, activity_iri: str) -> int:
        """Undo a traversal by removing the triples it injected.

        Reads the portal or portal template the activity followed from its
        ``prov:used`` value that declares ``cga:sourceHolon``, re-runs
        that specification's CONSTRUCT query to reconstruct what was
        injected, and removes those triples from the interior of the
        activity's ``prov:generated`` target. An activity recorded before
        0.9.0 names no specification; its portal is the direct portal from
        its source holon to its target. An activity that names a portal or
        template since removed is not rolled back through another portal.

        Parameters
        ----------
        activity_iri :
            IRI of the prov:Activity to roll back.

        Returns:
        -------
        int
            Number of triples removed.

        Raises:
        ------
        ValueError
            If the activity is not found, if the specification it names is
            no longer declared (nothing is removed), or if it names none
            and no direct portal joins its source and target or the one
            :meth:`find_portal` returns is a blank node (nothing is
            removed).

        .. versionadded:: 0.6.0
        .. versionchanged:: 0.9.0
           Rolls back template traversals and reads the portal from the
           activity rather than from its source and target.
        """
        return self._provenance.rollback_traversal(activity_iri)

    # ══════════════════════════════════════════════════════════
    # Graph-level metadata (0.3.3)
    # ══════════════════════════════════════════════════════════

    def refresh_metadata(self, holon_iri: str) -> list[GraphMetadata]:
        """Recompute and persist metadata for all of a holon's layer graphs.

        Writes per-graph metadata (triple count, last-modified, class
        inventory) and the per-holon rollup to the registry graph.
        Use after out-of-band writes via ``backend.put_graph()`` or
        ``backend.update()``. The class inventory leaves out a class
        whose IRI holds a character a SPARQL IRIREF excludes.

        Returns the refreshed per-graph metadata in the order
        returned by the registry's ``cga:hasLayer`` enumeration.

        .. versionchanged:: 0.9.0
           Leaves out a class whose IRI holds a character a SPARQL IRIREF
           excludes, where it placed the IRI in the update text.
        """
        return self._metadata.refresh_holon(holon_iri)

    def refresh_all_metadata(self) -> int:
        """Refresh metadata for every holon in the registry.

        Returns the number of holons refreshed. Use after bulk data
        loads that bypass the library's mutation API.
        """
        n = 0
        for h in self.list_holons_summary():
            self._metadata.refresh_holon(h.iri)
            n += 1
        return n

    def get_graph_metadata(self, graph_iri: str) -> GraphMetadata | None:
        """Return currently-materialized metadata for a graph.

        Returns ``None`` if no metadata has been written. Use
        ``refresh_metadata()`` to materialize it.
        """
        return self._metadata.read(graph_iri)

    # ══════════════════════════════════════════════════════════
    # Scoped discovery (0.3.4)
    # ══════════════════════════════════════════════════════════

    def resolve(
        self,
        predicate,
        from_holon: str,
        *,
        max_depth: int = 3,
        order: str = "network",
        limit: int = 50,
    ):
        """Walk the holarchy in BFS order and return predicate matches.

        Parameters
        ----------
        predicate :
            A ``ResolvePredicate`` instance (``HasClassInInterior``,
            ``CustomSPARQL``, or any object with the predicate
            protocol from ``holonic.scope``).
        from_holon :
            IRI of the starting holon.
        max_depth :
            BFS depth limit. Clamped to ``[0, 100]``.
        order :
            ``"network"`` (outbound+inbound portals, default),
            ``"reverse-network"`` (inbound only), or
            ``"containment"`` (``cga:memberOf`` walk).
        limit :
            Maximum number of matches. Clamped to ``[1, 10_000]``.

        Returns:
        -------
        list[ResolveMatch]
            Matches in BFS depth order. See ``holonic.scope`` for
            the dataclass and predicate types.
        """
        return self._scope.resolve(
            predicate=predicate,
            from_holon=from_holon,
            max_depth=max_depth,
            order=order,
            limit=limit,
        )

    # ══════════════════════════════════════════════════════════
    # Projection pipelines (0.3.5) — delegated to PipelineManager (0.8.0)
    # ══════════════════════════════════════════════════════════

    def register_pipeline(self, spec: ProjectionPipelineSpec) -> str:
        """Register a projection pipeline in the registry.

        Validates that every step's ``transform_name`` (if any) is
        known to the plugin registry. Raises ``TransformNotFoundError``
        at registration time rather than later at run time, and
        ``ValueError`` if :func:`validate_iri` rejects ``spec.iri``.

        Returns the pipeline's IRI.
        """
        return self._pipelines.register_pipeline(spec)

    def register_pipeline_ttl(self, ttl: str) -> None:
        """Escape hatch: register a pipeline from caller-supplied Turtle.

        Parses the Turtle into the registry graph without validation.
        Caller is responsible for conforming to the
        ``cga:ProjectionPipelineSpec`` + ``cga:ProjectionPipelineStep``
        vocabulary and for valid rdf:List ordering.
        """
        self._pipelines.register_pipeline_ttl(ttl)

    def attach_pipeline(self, holon_iri: str, spec_iri: str) -> None:
        """Declare that a holon has access to a registered pipeline.

        Writes ``<holon_iri> cga:hasPipeline <spec_iri>`` into the
        registry graph. Idempotent at the RDF level (duplicate
        triples in the same graph are coalesced). Raises ``ValueError``
        if :func:`validate_iri` rejects either IRI; nothing is written.
        """
        self._pipelines.attach_pipeline(holon_iri, spec_iri)

    def list_pipelines(self, holon_iri: str) -> list[ProjectionPipelineSummary]:
        """Return projection pipelines attached to a holon.

        Each summary carries just iri, name, description, and step
        count -- use ``get_pipeline(iri)`` for full step content.
        Raises ``ValueError`` if :func:`validate_iri` rejects
        ``holon_iri``.
        """
        return self._pipelines.list_pipelines(holon_iri)

    def get_pipeline(self, spec_iri: str) -> ProjectionPipelineSpec | None:
        """Return the full pipeline spec as a ``ProjectionPipelineSpec``.

        Returns ``None`` if no pipeline with the given IRI is registered.
        Steps are returned in their declared rdf:List order. Raises
        ``ValueError`` if :func:`validate_iri` rejects ``spec_iri``.
        """
        return self._pipelines.get_pipeline(spec_iri)

    def run_projection(
        self,
        holon_iri: str,
        spec_iri: str,
        *,
        store_as: str | None = None,
        agent_iri: str | None = None,
    ) -> Graph:
        """Execute a registered pipeline against a holon's interiors.

        Governed projection: merges the holon's interior graphs, runs
        each step of the referenced :class:`ProjectionPipelineSpec` in
        declared order (Python transform first, then inline CONSTRUCT
        if present), and optionally stores the result as a named graph
        registered as a projection layer. Records a full ``prov:Activity``
        in the holon's context graph with transform versions, host
        metadata, and timing.

        This is distinct from :meth:`project_holon`, which is an ad-hoc
        structural projection with no pipeline spec and no provenance.
        Use ``project_holon`` for quick interactive exploration; use
        ``run_projection`` for governed, auditable workflows.

        Parameters
        ----------
        holon_iri :
            The holon whose interiors are projected.
        spec_iri :
            IRI of a registered ``ProjectionPipelineSpec``.
        store_as :
            Named graph IRI to store the projection result in.
        agent_iri :
            Agent to associate with the provenance activity.

        Provenance recorded
        -------------------
        - ``prov:used <spec_iri>``
        - ``prov:generated <output_graph_iri>`` (if ``store_as``)
        - ``prov:startedAtTime`` / ``prov:endedAtTime``
        - ``prov:wasAssociatedWith <agent_iri>`` (if provided)
        - ``cga:transformVersion`` for each transform used
        - ``cga:runHost``, ``cga:runPlatform``, ``cga:runPythonVersion``,
          ``cga:runHolonicVersion``

        Raises:
        ------
        ValueError
            If ``spec_iri`` is not registered, or :func:`validate_iri`
            rejects ``holon_iri``, ``spec_iri``, ``store_as``, or
            ``agent_iri``. A rejected IRI changes nothing.
        TransformNotFoundError
            If a step references an unknown transform.
        """
        return self._pipelines.run_projection(
            holon_iri,
            spec_iri,
            store_as=store_as,
            agent_iri=agent_iri,
        )

    def __repr__(self) -> str:
        backend_name = type(self.backend).__name__
        try:
            rows = self.backend.query(
                "SELECT (COUNT(DISTINCT ?h) AS ?n) WHERE "
                "{ GRAPH ?g { ?h a <urn:holonic:ontology:Holon> } }"
            )
            n_holons = int(rows[0]["n"]) if rows else 0
        except Exception:
            n_holons = "?"
        return (
            f"HolonicDataset(backend={backend_name}, "
            f"holons={n_holons}, "
            f"registry='{self.registry_iri}')"
        )
