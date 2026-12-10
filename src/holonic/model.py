"""Lightweight result types for holonic operations."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

from .exceptions import HolonicError


class _DictMixin:
    """Adds ``to_dict()`` for JSON-ready serialization.

    All holonic dataclasses inherit this mixin so downstream
    consumers (web APIs, dashboards, serialization layers) can
    convert results to plain dicts without importing
    ``dataclasses.asdict`` themselves.
    """

    def to_dict(self) -> dict[str, Any]:
        """Return a plain-dict copy of this dataclass.

        Enum values are converted to their ``.value`` string.
        Nested dataclasses are recursively converted.
        """

        def _convert(obj: Any) -> Any:
            if isinstance(obj, Enum):
                return obj.value
            return obj

        return asdict(self, dict_factory=lambda pairs: {k: _convert(v) for k, v in pairs})


class MembraneHealth(Enum):
    """Classes of health for a Holon Membrane."""

    INTACT = "intact"
    WEAKENED = "weakened"
    COMPROMISED = "compromised"


@dataclass
class ShapeViolation(_DictMixin):
    """A single SHACL shape violation with structured detail.

    .. versionadded:: 0.7.0
    """

    shape_iri: str | None = None
    focus_node: str | None = None
    path: str | None = None
    value: str | None = None
    message: str = ""
    severity: str = "Violation"


@dataclass
class UntargetedNode(_DictMixin):
    """A typed interior node that no boundary shape targets.

    SHACL validates only the focus nodes its shapes target, so a node whose
    types no shape targets passes validation without being checked. Such a
    node is reported as a result of its own kind rather than as a SHACL
    result. Its ``severity`` comes from the holon's
    ``cga:untargetedTypeSeverity`` (see :meth:`HolonicDataset.validate_membrane`).

    .. versionadded:: 0.9.0
    """

    focus_node: str
    types: list[str] = field(default_factory=list)
    severity: str = "Info"


@dataclass
class MembraneResult(_DictMixin):
    """Result of SHACL membrane validation.

    ``infos`` holds the SHACL results at ``sh:Info`` severity, which never
    lower health. ``untargeted`` holds the typed interior nodes that no
    boundary shape targets.

    ``focus_node_counts`` gives the number of focus nodes each boundary node
    shape's targets select, keyed by the shape's IRI. A node shape named by
    an IRI has an entry when it has a target: a value of ``sh:targetClass``,
    ``sh:targetNode``, ``sh:targetSubjectsOf``, ``sh:targetObjectsOf`` or
    ``sh:target``, or an implicit class target because the shape is also an
    ``rdfs:Class`` or an ``owl:Class``. The entry is ``0`` when the targets
    select no node. A shape with ``sh:deactivated true``, a property shape,
    a blank-node shape, and a shape without a target have none.

    .. versionadded:: 0.9.0
       ``infos``, ``untargeted`` and ``focus_node_counts``.
    """

    holon_iri: str
    conforms: bool
    health: MembraneHealth
    report_text: str
    violations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    shape_violations: list[ShapeViolation] = field(default_factory=list)
    infos: list[str] = field(default_factory=list)
    untargeted: list[UntargetedNode] = field(default_factory=list)
    focus_node_counts: dict[str, int] = field(default_factory=dict)

    def summary(self) -> str:
        """Return a summary of the Holon's Membrane."""
        label = self.holon_iri.rsplit(":", 1)[-1] if ":" in self.holon_iri else self.holon_iri
        lines = [f"Membrane [{label}]: {self.health.value.upper()}"]
        lines.append(f"  conforms: {self.conforms}")
        if self.violations:
            lines.append(f"  violations ({len(self.violations)}):")
            for v in self.violations[:5]:
                lines.append(f"    - {v}")
        if self.warnings:
            lines.append(f"  warnings ({len(self.warnings)}):")
            for w in self.warnings[:5]:
                lines.append(f"    - {w}")
        if self.infos:
            lines.append(f"  infos ({len(self.infos)}):")
            for i in self.infos[:5]:
                lines.append(f"    - {i}")
        if self.untargeted:
            lines.append(f"  untargeted nodes ({len(self.untargeted)}):")
            for u in self.untargeted[:5]:
                lines.append(f"    - {u.severity}: {u.focus_node} a {', '.join(u.types)}")
        return "\n".join(lines)

    @property
    def is_healthy(self) -> bool:
        """True when the membrane is INTACT, False otherwise.

        Convenience property so callers don't need to import
        ``MembraneHealth`` for a simple boolean check.

        .. versionadded:: 0.6.0
        """
        return self.health == MembraneHealth.INTACT


@dataclass
class PortalInfo(_DictMixin):
    """Descriptor for a discovered portal.

    ``is_traversable`` is False for a portal that
    :meth:`HolonicDataset.traverse_portal` refuses: one that a graph
    declaring it types ``cga:SealedPortal`` or a subclass of it, or marks with
    a ``cga:isTraversable`` value other than ``true``, or that is a blank node, or whose IRI
    :func:`holonic.client.validate_iri` rejects.

    ``capabilities`` holds the IRIs the portal declares with
    ``cga:servesCapability`` in a declaring graph that states this
    source and target, sorted. Every field is read from the graphs that declare the
    portal. ``portal_type`` is the smallest type IRI, other than
    ``cga:Portal``, that the registry or the ontology graph states as a
    subclass of ``cga:Portal``; else the smallest type IRI other than ``cga:Portal``;
    and None for a portal typed only ``cga:Portal``. Where a portal has
    several labels or queries, ``label`` and ``construct_query`` are the
    smallest of those the declaring graphs state. Traversal runs that query
    when every declaring graph that states a query states the same set. When
    two declaring graphs state different sets, traversal raises ``ValueError``
    and runs nothing, while ``construct_query`` still reports the smallest
    and ``is_traversable`` stays True.

    .. versionchanged:: 0.9.0
       Added ``is_traversable`` and ``capabilities``.
    """

    iri: str
    source_iri: str
    target_iri: str
    label: str | None = None
    construct_query: str | None = None
    portal_type: str | None = None
    is_traversable: bool = True
    capabilities: tuple[str, ...] = ()

    def __repr__(self) -> str:
        lbl = self.label or self.iri.rsplit(":", 1)[-1]
        ptype = self.portal_type.rsplit(":", 1)[-1] if self.portal_type else "Portal"
        return f"{ptype}({lbl}: {self.source_iri} -> {self.target_iri})"


@dataclass
class PortalTemplateInfo(_DictMixin):
    """Descriptor for a discovered portal template.

    A template names its source holon and CONSTRUCT query but no target;
    :meth:`HolonicDataset.traverse_template` binds the target.

    .. versionadded:: 0.9.0
    """

    iri: str
    source_iri: str
    label: str | None = None
    construct_query: str | None = None
    source_layer: str | None = None

    def __repr__(self) -> str:
        lbl = self.label or self.iri.rsplit(":", 1)[-1]
        return f"PortalTemplate({lbl}: {self.source_iri} -> ?)"


@dataclass
class HolonInfo(_DictMixin):
    """Descriptor for a discovered holon."""

    iri: str
    label: str | None = None
    interior_graphs: list[str] = field(default_factory=list)
    boundary_graphs: list[str] = field(default_factory=list)
    projection_graphs: list[str] = field(default_factory=list)
    context_graphs: list[str] = field(default_factory=list)


@dataclass
class HolarchyTree(_DictMixin):
    """Holarchy structure with depth, parentage, and labels.

    Returned by ``HolonicDataset.compute_depth()``.  Can be used
    as a dict (``tree[iri]`` returns depth) or printed as a tree.
    """

    depths: dict[str, int] = field(default_factory=dict)
    parents: dict[str, str] = field(default_factory=dict)
    children: dict[str, list[str]] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)

    @property
    def roots(self) -> list[str]:
        """Holons with no parent (depth 0)."""
        return sorted(
            [iri for iri, d in self.depths.items() if d == 0],
            key=lambda iri: self.labels.get(iri, iri),
        )

    def items(self):
        """Helper to get items from depths."""
        return self.depths.items()

    def get(self, iri: str, default: int | None = None) -> int | None:
        """Return depth for the IRI."""
        return self.depths.get(iri, default)

    def _render(
        self,
        iri: str,
        prefix: str,
        is_last: bool,
        lines: list[str],
    ) -> None:
        connector = "└── " if is_last else "├── "
        label = self.labels.get(iri, iri.rsplit(":", 1)[-1])
        if not prefix:
            # Root node -- no connector
            lines.append(label)
        else:
            lines.append(f"{prefix}{connector}{label}")

        kids = self.children.get(iri, [])
        kids_sorted = sorted(kids, key=lambda k: self.labels.get(k, k))
        child_prefix = prefix + ("    " if is_last else "│   ")
        for i, child in enumerate(kids_sorted):
            self._render(child, child_prefix, i == len(kids_sorted) - 1, lines)

    # ── Dict-like access for backward compat ──

    def __getitem__(self, iri: str) -> int:
        return self.depths[iri]

    def __iter__(self):
        return iter(self.depths)

    def __contains__(self, iri: str) -> bool:
        return iri in self.depths

    def __len__(self) -> int:
        return len(self.depths)

    def __repr__(self) -> str:
        return f"HolarchyTree({len(self.depths)} holons, {len(self.roots)} roots)"

    # ── Tree rendering ──

    def __str__(self) -> str:
        lines: list[str] = []
        for root in self.roots:
            self._render(root, "", True, lines)
        return "\n".join(lines)


class MembraneBreachError(HolonicError):
    """Raised when a portal traversal would produce membrane-invalid data."""

    def __init__(self, result: MembraneResult):
        self.result = result
        untargeted = sum(1 for u in result.untargeted if u.severity == "Violation")
        detail = f"{len(result.violations)} violation(s)"
        if untargeted:
            detail += f", {untargeted} untargeted node(s)"
        super().__init__(f"Membrane COMPROMISED for {result.holon_iri}: {detail}")


class ShapeTargetError(HolonicError):
    """Raised when the targets of a boundary shape cannot be evaluated.

    A target whose focus nodes cannot be computed leaves membrane validation
    unable to apply the shape or to say which nodes it leaves untargeted.
    The causes are:

    - an ``sh:target`` value with no type, or with no type that names a
      SPARQL target type (pyshacl's ``ShapeLoadError``), which includes an
      ``sh:JSTargetType`` instance;
    - an ``sh:JSTarget``, because SHACL-JS is not enabled;
    - an ``sh:select`` that does not parse or fails to evaluate;
    - an ``sh:select`` that does not project ``?this``, whether or not it
      returns a row;
    - an ``sh:select`` that calls a SHACL function the boundary declares (a
      subject typed ``sh:Function``, ``sh:SPARQLFunction``, or
      ``sh:JSFunction``), which pyshacl registers only while it validates.

    ``shape_iri`` names the shape (a blank-node label for an unnamed one) and
    ``__cause__`` holds the error pyshacl, rdflib, or holonic raised.

    .. versionadded:: 0.9.0
    """

    def __init__(self, shape_iri: str, cause: BaseException):
        self.shape_iri = shape_iri
        super().__init__(f"Cannot evaluate the targets of shape {shape_iri}: {cause!r}")


class SealedPortalError(HolonicError, ValueError):
    """Raised when traversal is attempted on a ``cga:SealedPortal`` or an instance of a subclass.

    Subclasses both :class:`HolonicError` and ``ValueError``: the latter is
    retained for backward compatibility with code that catches ``ValueError``
    from traverse_portal().

    Also raised for a portal of any type that declares a
    ``cga:isTraversable`` value other than the ``xsd:boolean`` true;
    ``declared_not_traversable`` is then True.
    Raised by ``traverse_template`` with ``template=True``, which names the
    IRI a portal template in the message; ``portal_iri`` then holds the
    template's IRI.

    .. versionadded:: 0.6.0
    .. versionchanged:: 0.8.0
       Also derives from :class:`HolonicError`; existing ``except ValueError``
       handlers are unaffected.
    .. versionchanged:: 0.9.0
       Raised for a ``cga:isTraversable`` value other than the
       ``xsd:boolean`` true and for a subclass of ``cga:SealedPortal``.
       Added ``template``.
    """

    def __init__(
        self,
        portal_iri: str,
        *,
        declared_not_traversable: bool = False,
        template: bool = False,
    ):
        self.portal_iri = portal_iri
        self.declared_not_traversable = declared_not_traversable
        self.template = template
        subject = f"Portal template {portal_iri}" if template else f"Portal {portal_iri}"
        if declared_not_traversable:
            message = (
                f"{subject} declares a cga:isTraversable value other than true -- "
                f"traversal is blocked. Remove every cga:isTraversable value other "
                f"than true to enable traversal."
            )
        elif template:
            message = (
                f"{subject} is sealed -- traversal is explicitly blocked. "
                f"Remove the type that makes it a cga:SealedPortal to enable traversal."
            )
        else:
            message = (
                f"{subject} is sealed -- traversal is explicitly blocked. "
                f"Reclassify to TransformPortal to enable traversal."
            )
        super().__init__(message)


# ══════════════════════════════════════════════════════════════
# Audit trail types
# ══════════════════════════════════════════════════════════════


@dataclass
class TraversalRecord(_DictMixin):
    """A single portal traversal event from the provenance trail."""

    activity_iri: str
    source_iri: str
    target_iri: str
    agent_iri: str | None = None
    portal_label: str | None = None
    timestamp: str | None = None

    @property
    def source_label(self) -> str:
        """Opinionated iri-derived source label."""
        return self.source_iri.rsplit(":", 1)[-1]

    @property
    def target_label(self) -> str:
        """Opinionated iri-derived target label."""
        return self.target_iri.rsplit(":", 1)[-1]


@dataclass
class ValidationRecord(_DictMixin):
    """A membrane validation event from the provenance trail."""

    activity_iri: str
    holon_iri: str
    health: str
    agent_iri: str | None = None
    timestamp: str | None = None

    @property
    def health_label(self) -> str:
        """Return holon health label."""
        h = self.health.rsplit(":", 1)[-1] if ":" in self.health else self.health
        return h.upper()

    @property
    def holon_label(self) -> str:
        """Return opinionated label based on holon iri."""
        return self.holon_iri.rsplit(":", 1)[-1]


@dataclass
class SurfaceReport(_DictMixin):
    """Summary of what a holon's boundary requires (from SHACL shapes)."""

    holon_iri: str
    target_classes: list[str] = field(default_factory=list)
    required_fields: list[str] = field(default_factory=list)
    optional_fields: list[str] = field(default_factory=list)
    violations: int = 0
    warnings: int = 0


@dataclass
class AuditTrail(_DictMixin):
    """Complete provenance audit of all traversals and validations."""

    traversals: list[TraversalRecord] = field(default_factory=list)
    validations: list[ValidationRecord] = field(default_factory=list)
    derivation_chain: list[tuple[str, str]] = field(default_factory=list)
    surfaces: dict[str, SurfaceReport] = field(default_factory=dict)

    @property
    def participating_holons(self) -> set[str]:
        """All holon IRIs involved in the audit trail."""
        holons = set()
        for t in self.traversals:
            holons.add(t.source_iri)
            holons.add(t.target_iri)
        for v in self.validations:
            holons.add(v.holon_iri)
        return holons

    def validation_for(self, holon_iri: str) -> ValidationRecord | None:
        """Find the most recent validation for a holon."""
        matches = [v for v in self.validations if v.holon_iri == holon_iri]
        return matches[-1] if matches else None

    def summary(self) -> str:
        """Return a summary report for the AuditTrail."""
        lines = [
            "AuditTrail",
            f"  Traversals:  {len(self.traversals)}",
            f"  Validations: {len(self.validations)}",
            f"  Holons:      {len(self.participating_holons)}",
            f"  Derivations: {len(self.derivation_chain)}",
        ]
        if self.traversals:
            lines.append("\n  Pipeline:")
            for i, t in enumerate(self.traversals):
                arrow = "->"
                v = self.validation_for(t.target_iri)
                health = f" [{v.health_label}]" if v else ""
                lines.append(f"    {i + 1}. {t.source_label} {arrow} {t.target_label}{health}")
                if t.portal_label:
                    lines.append(f"       portal: {t.portal_label}")
                if t.timestamp:
                    # Timestamp may be a datetime (from rdflib xsd:dateTime
                    # Literal.toPython()) or a str (when constructed directly).
                    ts = (
                        t.timestamp.isoformat()
                        if hasattr(t.timestamp, "isoformat")
                        else str(t.timestamp)
                    )
                    lines.append(f"       time:   {ts[:19]}")
        if self.surfaces:
            lines.append("\n  Surfaces:")
            for iri, s in self.surfaces.items():
                label = iri.rsplit(":", 1)[-1]
                lines.append(
                    f"    {label}: {len(s.required_fields)} required, "
                    f"{len(s.optional_fields)} optional"
                )
        return "\n".join(lines)
