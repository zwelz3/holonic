"""Membrane (SHACL boundary) validation (0.8.0).

Extracted from :class:`holonic.client.HolonicDataset` as part of the
0.8.0 god-class decomposition (AR1/CQ1). This module owns membrane
validation: collecting a holon's ``cga:hasInterior`` graphs as the data
graph and its ``cga:hasBoundary`` graphs as the shapes graph, running
pyshacl over the pair, and classifying the outcome into a
:class:`~holonic.model.MembraneHealth`.

The validator holds a back-reference to its owning ``HolonicDataset``
(``self._ds``) rather than a bare backend, because validation reaches
back into the facade for the shared layer-materialization helper
(``_safe_layer_graph``) and for the validation notification hooks
(``_on_validation``). This mirrors :class:`holonic._pipelines.PipelineManager`
and :class:`holonic._console.ConsoleReads`.

``HolonicDataset`` keeps thin delegating wrappers for the public methods
(``validate_membrane``, ``validate_all``), so the public API is unchanged.

:func:`no_shapes_report` is a module-level function rather than a method
because two clusters need it: validation itself, and the traversal
cluster's ``dry_run`` preflight. Keeping it at module scope avoids one
delegate reaching through the facade into another.

.. versionadded:: 0.8.0
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, Mapping
from typing import TYPE_CHECKING, Any

from rdflib import RDF, RDFS, Graph, Namespace, URIRef
from rdflib.query import Result
from rdflib.term import Node, Variable

from holonic import sparql as Q
from holonic.model import MembraneHealth, MembraneResult, ShapeTargetError, UntargetedNode

if TYPE_CHECKING:
    from holonic.client import HolonicDataset

log = logging.getLogger(__name__)

SH = Namespace("http://www.w3.org/ns/shacl#")
CGA = Namespace("urn:holonic:ontology:")


def no_shapes_report(missing: list[str]) -> str:
    """Explain an empty shapes graph, naming unmaterialized layers.

    "No boundary shapes defined" and "every boundary graph a holon
    registered is empty" are operationally different situations that
    produce an identical INTACT result; the report text is the only
    place the difference survives.
    """
    if not missing:
        return "No boundary shapes defined."
    return (
        f"No boundary shapes defined: {len(missing)} registered boundary "
        f"graph(s) hold no triples ({', '.join(sorted(missing))})."
    )


def _without_rules(shapes: Graph) -> Graph:
    """Return ``shapes`` without its ``sh:rule`` triples, logging the shapes that declare them."""
    rules = set(shapes.objects(None, SH.rule))
    if not rules:
        return shapes
    owners = sorted({str(shape) for shape in shapes.subjects(SH.rule, None)})
    log.warning(
        "Membrane validation does not run SHACL rules: %d sh:rule value(s) ignored, declared by %s",
        len(rules),
        ", ".join(owners),
    )
    active = Graph()
    for triple in shapes:
        if triple[1] != SH.rule:
            active.add(triple)
    return active


def run_shacl(data: Graph, shapes: Graph) -> tuple[bool, Graph, str]:
    """Run pyshacl the one way membrane validation and ``dry_run`` both use.

    ``allow_infos=True`` makes ``conforms`` false only for results above
    ``sh:Info``, matching membrane health, which Info results never lower
    (R3.6). Before 0.9.0 ``dry_run`` passed the flag and ``validate_membrane``
    did not, so the two disagreed on ``conforms`` for an Info-only report.

    pyshacl runs with SHACL Advanced Features (``advanced=True``), so a shape
    whose focus nodes an ``sh:target`` selects is applied. The ``sh:rule``
    triples of ``shapes`` are not passed to it, so no SHACL rule adds a
    triple to the graph the shapes are checked against; a warning is logged
    when ``shapes`` declares one (R3.4). With no rule to run, pyshacl
    validates ``data`` in place (``inplace=True``) instead of copying it,
    and ``data`` is not written.

    .. versionadded:: 0.9.0
    """
    import pyshacl

    conforms, report_graph, report_text = pyshacl.validate(
        data, shacl_graph=_without_rules(shapes), allow_infos=True, advanced=True, inplace=True
    )
    return bool(conforms), report_graph, str(report_text)


class _TargetQueryView(Graph):
    """A view of another graph's store whose SELECT results must project ``?this``."""

    def query(self, *args: Any, **kwargs: Any) -> Result:
        result = super().query(*args, **kwargs)
        if Variable("this") not in (result.vars or ()):
            raise ValueError("the target's SELECT query does not project ?this")
        return result


_TARGET_PREDICATES = (
    SH.targetClass,
    SH.targetNode,
    SH.targetSubjectsOf,
    SH.targetObjectsOf,
    SH.target,
)


def _target_queries(shape: Any) -> Iterator[str]:
    """Yield the ``sh:select`` text of each SPARQL-based target of ``shape``, prefixes applied.

    Raises:
        ShapeLoadError: When an ``sh:target`` value has no type that names a
            SPARQL target type.
        ValueError: When a target is an ``sh:JSTarget``.
    """
    for target in shape.advanced_target().values():
        if "qh" in target:
            helper = target["qh"]
        elif "qt" in target:
            helper = target["qt"].query_helper
        elif "type" not in target:
            raise ValueError("SHACL-JS targets are not supported")
        else:
            continue
        yield helper.apply_prefixes(helper.select_text)


def _called_functions(query: str, namespaces: Mapping[str, Any]) -> list[URIRef]:
    """Return the IRIs ``query`` calls as functions, in the order the algebra lists them."""
    from rdflib.plugins.sparql import prepareQuery
    from rdflib.plugins.sparql.algebra import traverse
    from rdflib.plugins.sparql.parserutils import CompValue

    calls: list[URIRef] = []

    def collect(node: Any) -> None:
        if not isinstance(node, CompValue):
            return
        if node.name == "Function":
            calls.append(node.iri)
        exists_pattern = vars(node).get("graph")
        if exists_pattern is not None:
            traverse(exists_pattern, visitPre=collect)

    traverse(prepareQuery(query, initNs=dict(namespaces)).algebra, visitPre=collect)
    return calls


def _check_targets(shape: Any, functions: set[URIRef], namespaces: Mapping[str, Any]) -> None:
    for query in _target_queries(shape):
        if not functions:
            continue
        for iri in _called_functions(query, namespaces):
            if iri in functions:
                raise ValueError(f"the target calls the SHACL function {iri}")


def target_focus_nodes(data: Graph, shapes: Graph) -> dict[Node, set[Node]]:
    """Return the focus nodes that each targeted shape in ``shapes`` selects in ``data``.

    A shape is targeted when it declares ``sh:targetClass``, ``sh:targetNode``,
    ``sh:targetSubjectsOf``, ``sh:targetObjectsOf``, or ``sh:target``, or is
    itself an ``rdfs:Class`` or an ``owl:Class`` (an implicit class target).
    Its focus nodes are the nodes pyshacl validates it against with SHACL
    Advanced Features, which evaluates the ``sh:select`` query of an
    ``sh:SPARQLTarget`` and of an ``sh:SPARQLTargetType``, with the prefixes
    their ``sh:prefixes`` declare and those ``data`` binds.
    A shape that declares no target is not a key, and neither is a shape with
    ``sh:deactivated true``, whose targets pyshacl does not evaluate.

    Like ``pyshacl.validate``, adds pyshacl's two system triples
    (``owl:Class rdfs:subClassOf rdfs:Class`` and
    ``owl:DatatypeProperty rdfs:subClassOf rdf:Property``) to ``shapes``.
    Binds no prefix in ``data``.

    Raises:
        ShapeTargetError: When the targets of a shape cannot be evaluated: an
            ``sh:target`` value with no type that names a SPARQL target type; an
            ``sh:JSTarget``, since SHACL-JS is not enabled; or an
            ``sh:select`` that does not parse, fails to evaluate, does not
            project ``?this`` (whether or not it returns a row), or calls a
            SHACL function ``shapes`` declares (a subject typed
            ``sh:Function``, ``sh:SPARQLFunction``, or ``sh:JSFunction``),
            which pyshacl registers only while it validates.

    .. versionadded:: 0.9.0
    """
    from pyshacl import ShapesGraph
    from pyshacl.target import apply_target_types, gather_target_types

    shapes_graph = ShapesGraph(shapes)
    apply_target_types(gather_target_types(shapes_graph))
    namespaces = dict(data.namespaces())
    view = _TargetQueryView(store=data.store, identifier=data.identifier, bind_namespaces="none")
    functions = {
        f
        for kind in (SH.Function, SH.SPARQLFunction, SH.JSFunction)
        for f in shapes.subjects(RDF.type, kind)
        if isinstance(f, URIRef)
    }
    selected: dict[Node, set[Node]] = {}
    for shape in shapes_graph.shapes:
        declares = any((shape.node, p, None) in shapes for p in _TARGET_PREDICATES)
        if shape.deactivated or not (declares or shape.implicit_class_targets()):
            continue
        shape.set_advanced(True)
        try:
            _check_targets(shape, functions, namespaces)
            selected[shape.node] = set(shape.focus_nodes(view))
        except Exception as exc:
            raise ShapeTargetError(str(shape.node), exc) from exc
    return selected


def node_shape_counts(selected: Mapping[Node, set[Node]], shapes: Graph) -> dict[str, int]:
    """Count the focus nodes of each node shape named by an IRI in ``selected``.

    ``selected`` is a result of :func:`target_focus_nodes`. A property shape
    (a shape with ``sh:path``) and a shape that is a blank node get no entry.

    .. versionadded:: 0.9.0
    """
    return {
        str(shape): len(nodes)
        for shape, nodes in selected.items()
        if isinstance(shape, URIRef) and (shape, SH.path, None) not in shapes
    }


def find_untargeted(
    data: Graph,
    shapes: Graph,
    permitted: set[URIRef],
    candidates: set[Node] | None = None,
    *,
    selected: Mapping[Node, set[Node]] | None = None,
) -> list[tuple[Node, list[str]]]:
    """Return the typed nodes in ``data`` that no shape in ``shapes`` targets.

    A node is targeted when it is a focus node of some shape, as
    :func:`target_focus_nodes` computes them: SHACL Core targets, implicit
    class targets, and SPARQL-based targets. A node that is an instance of a
    class in ``permitted`` (``rdf:type`` followed by ``rdfs:subClassOf*`` in
    the data graph) is treated as targeted.

    ``candidates`` restricts the check to those nodes; by default every
    subject of an ``rdf:type`` triple in ``data`` is checked. ``selected`` is
    the result of :func:`target_focus_nodes` for the same two graphs, which
    is computed when omitted.

    Raises:
        ShapeTargetError: When ``selected`` is omitted and the targets of a
            shape cannot be evaluated.

    .. versionadded:: 0.9.0
    """
    if selected is None:
        selected = target_focus_nodes(data, shapes)
    targeted: set[Node] = set().union(*selected.values())

    superclass_cache: dict[Node, set[Node]] = {}

    def superclasses(cls: Node) -> set[Node]:
        if cls not in superclass_cache:
            superclass_cache[cls] = set(data.transitive_objects(cls, RDFS.subClassOf))
        return superclass_cache[cls]

    nodes = candidates if candidates is not None else set(data.subjects(RDF.type, None))
    found: list[tuple[Node, list[str]]] = []
    for node in sorted(nodes, key=str):
        types = set(data.objects(node, RDF.type))
        if not types or node in targeted:
            continue
        if any(superclasses(t) & permitted for t in types):
            continue
        found.append((node, sorted(str(t) for t in types)))
    return found


def untargeted_policy(shapes: Graph, holon: URIRef) -> tuple[set[URIRef], Node | None]:
    """Read a holon's permitted types and untargeted-node severity.

    Both are declared in the holon's boundary graphs, with the holon as
    subject: ``cga:permitsType`` names a class whose instances need no
    targeting shape, and ``cga:untargetedTypeSeverity`` names the
    severity (``sh:Violation``, ``sh:Warning``, or ``sh:Info``) at which an
    untargeted node is reported. The severity is ``None`` when none is
    declared.

    Raises:
        ValueError: When ``shapes`` holds two or more distinct values of
            ``cga:untargetedTypeSeverity`` for ``holon``.

    .. versionadded:: 0.9.0
    """
    permitted = {t for t in shapes.objects(holon, CGA.permitsType) if isinstance(t, URIRef)}
    declared = sorted(
        set(shapes.objects(holon, CGA.untargetedTypeSeverity)), key=lambda value: value.n3()
    )
    if len(declared) > 1:
        values = ", ".join(value.n3() for value in declared)
        raise ValueError(
            f"{holon} declares {len(declared)} values of cga:untargetedTypeSeverity in its "
            f"boundary graphs ({values}); declare one"
        )
    return permitted, declared[0] if declared else None


def untargeted_severity_label(declared: Node | None, default: str) -> str:
    """Resolve a declared severity, failing closed as R3.6 does for SHACL results."""
    from holonic.client import _SEVERITY_LABELS

    if declared is None:
        return default
    return (
        _SEVERITY_LABELS.get(declared, "Violation") if isinstance(declared, URIRef) else "Violation"
    )


class MembraneValidator:
    """SHACL validation of holon interiors against their boundaries.

    Constructed once per :class:`~holonic.client.HolonicDataset` and
    reached via ``ds._membrane``. Public dataset methods delegate here.
    """

    def __init__(self, ds: HolonicDataset):
        self._ds = ds

    def validate_membrane(
        self,
        holon_iri: str,
        *,
        injected: Graph | None = None,
        pending: Graph | None = None,
        pending_graph: str | None = None,
    ) -> MembraneResult:
        """Validate a holon's interior(s) against its boundary shape(s).

        Collects all cga:hasInterior graphs as data and all cga:hasBoundary
        graphs as shapes, then runs pyshacl with SHACL Advanced Features and
        without SHACL rules (:func:`run_shacl`). Typed interior nodes that no
        boundary shape targets are reported in ``result.untargeted``
        (:func:`find_untargeted`), at the holon's declared
        ``cga:untargetedTypeSeverity`` or ``sh:Info`` by default.
        ``result.focus_node_counts`` gives each targeted node shape the number
        of focus nodes its targets select (:func:`node_shape_counts`).

        ``injected`` is the triples a fail-closed traversal just added. When
        given, only the typed subjects of those triples are checked for
        targeting, and the default severity is ``sh:Violation``, so a portal
        that injects a type no shape covers breaches the membrane while nodes
        already in the interior do not.

        ``pending`` is triples not yet written to ``pending_graph``, validated
        as if they were: they join the data graph when ``pending_graph`` is an
        interior of the holon, and the shapes graph when it is a boundary of
        the holon, so a graph bound in both roles contributes them to both.
        The store is not changed, and the ``on_validation`` hooks receive the
        result before the caller writes them.

        Raises:
            ShapeTargetError: When the targets of a boundary shape cannot be
                evaluated.
            ValueError: When the holon's boundary graphs state two or more
                distinct values of ``cga:untargetedTypeSeverity`` for it
                (:func:`untargeted_policy`).
            ValueError: When only one of ``pending`` and ``pending_graph`` is
                given, or when ``pending_graph`` is neither an interior nor a
                boundary of the holon.
        """
        from holonic.client import _bind_iri, _health_from_report, _parse_shacl_report

        log.debug("validate_membrane(%s)", holon_iri)
        if (pending is None) != (pending_graph is None):
            raise ValueError("pending and pending_graph are given together or not at all")

        def receives_pending(graph_iri: object) -> bool:
            return pending is not None and str(graph_iri) == pending_graph

        # Collect interior graphs (union)
        interior_rows = self._ds.backend.query(Q.GET_HOLON_INTERIORS, holon=_bind_iri(holon_iri))
        data_graph = Graph()
        for row in interior_rows:
            g = self._ds._safe_layer_graph(row["graph"])
            for triple in g:
                data_graph.add(triple)
            if receives_pending(row["graph"]):
                data_graph += pending

        # Collect boundary graphs (union)
        boundary_rows = self._ds.backend.query(Q.GET_HOLON_BOUNDARIES, holon=_bind_iri(holon_iri))
        shapes_graph = Graph()
        missing_boundaries: list[str] = []
        for row in boundary_rows:
            g = self._ds._safe_layer_graph(row["graph"], missing=missing_boundaries)
            for triple in g:
                shapes_graph.add(triple)
            if receives_pending(row["graph"]):
                shapes_graph += pending
        if pending_graph is not None and not any(
            receives_pending(row["graph"]) for row in (*interior_rows, *boundary_rows)
        ):
            raise ValueError(
                f"{pending_graph} is neither an interior nor a boundary of {holon_iri}"
            )

        if len(shapes_graph) == 0:
            return MembraneResult(
                holon_iri=holon_iri,
                conforms=True,
                health=MembraneHealth.INTACT,
                report_text=no_shapes_report(missing_boundaries),
            )

        selected = target_focus_nodes(data_graph, shapes_graph)
        conforms, report_graph, report_text = run_shacl(data_graph, shapes_graph)

        # Parse violations and warnings from the structured report graph
        report = _parse_shacl_report(report_graph)

        permitted, declared = untargeted_policy(shapes_graph, _bind_iri(holon_iri))
        severity = untargeted_severity_label(
            declared, "Violation" if injected is not None else "Info"
        )
        candidates = set(injected.subjects(RDF.type, None)) if injected is not None else None
        found = find_untargeted(data_graph, shapes_graph, permitted, candidates, selected=selected)
        untargeted = [UntargetedNode(str(n), types, severity) for n, types in found]
        health = _health_from_report(report, untargeted)

        result = MembraneResult(
            holon_iri=holon_iri,
            conforms=conforms,
            health=health,
            report_text=report_text,
            violations=report.violations,
            warnings=report.warnings,
            infos=report.infos,
            shape_violations=report.shape_violations,
            untargeted=untargeted,
            focus_node_counts=node_shape_counts(selected, shapes_graph),
        )

        # Fire notification hooks
        for hook in self._ds._on_validation:
            hook(holon_iri, result)

        return result

    def validate_all(self) -> dict[str, MembraneResult]:
        """Validate membranes for all holons in the holarchy.

        Returns a dict mapping holon IRI to its
        :class:`MembraneResult`. Holons without boundary shapes
        still appear in the result (they will be INTACT with
        ``conforms=True``).

        .. versionadded:: 0.6.0
        """
        results = {}
        for holon in self._ds.iter_holons():
            results[holon.iri] = self.validate_membrane(holon.iri)
        return results


__all__ = [
    "MembraneValidator",
    "find_untargeted",
    "no_shapes_report",
    "node_shape_counts",
    "run_shacl",
    "target_focus_nodes",
    "untargeted_policy",
    "untargeted_severity_label",
]
