"""rdflib.Dataset backend for holonic.

This is the default backend -- zero infrastructure, pure Python.
Uses rdflib.Dataset (a ConjunctiveGraph with explicit named-graph support)
as the quad store.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from functools import lru_cache
from typing import Any, cast

from rdflib import Dataset, Graph, Literal, URIRef
from rdflib.plugins.sparql import prepareQuery
from rdflib.plugins.sparql.sparql import Query
from rdflib.plugins.stores.memory import Memory
from rdflib.term import Node

from holonic.backends._bindings import as_init_bindings
from holonic.backends.store import (
    AbstractHolonicStore,
    ReadOnlyGraphError,
    UnsupportedOperationError,
)

log = logging.getLogger(__name__)


def _node_to_value(node: Node) -> Any:
    """Convert an rdflib term to a Python value for query results."""
    if isinstance(node, URIRef):
        return str(node)
    if isinstance(node, Literal):
        return node.toPython()
    return str(node)


@lru_cache(maxsize=256)
def _prepare(sparql: str) -> Query:
    """Parse a SPARQL SELECT/ASK/CONSTRUCT once and cache the algebra.

    Callers that reuse a constant template string (the parameterized
    ``**bindings`` path) reparse it exactly once; before parameterization
    every string-spliced query was unique and reparsed on each call. This
    cache is the P1 reparse win the audit measured.
    """
    return prepareQuery(sparql)


class _ReferencingStore(Memory):
    """An rdflib in-memory store that reads some of its contexts from other graphs.

    ``refer`` binds a context to a graph the store does not own. A read of
    that context, and a read of all contexts at once, reads the graph in
    place. A write to it raises :class:`ReadOnlyGraphError`. Removing the
    context drops the binding only.
    """

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self._referenced: dict[Node, tuple[Graph, Graph]] = {}

    def refer(self, context: Graph, graph: Graph) -> None:
        """Bind ``context``, a graph of this store, to ``graph``."""
        self._referenced[context.identifier] = (context, graph)
        self.add_graph(context)

    def reference(self, identifier: Node) -> Graph | None:
        """Return the graph the context named ``identifier`` is bound to, if any."""
        held = self._referenced.get(identifier)
        return held[1] if held is not None else None

    def referenced(self) -> frozenset[str]:
        """Return the names of the contexts held by reference."""
        return frozenset(map(str, self._referenced))

    def refuse_write(self, identifier: Node) -> None:
        """Raise ``ReadOnlyGraphError`` if ``identifier`` names a context held by reference."""
        if identifier in self._referenced:
            raise ReadOnlyGraphError(f"{identifier} is held by reference and is read-only")

    def add(self, triple: Any, context: Any, quoted: bool = False) -> None:
        if self._referenced and context is not None:
            self.refuse_write(context.identifier)
        super().add(triple, context, quoted)

    def remove(self, triple_pattern: Any, context: Any = None) -> None:
        if self._referenced:
            if context is not None:
                self.refuse_write(context.identifier)
            else:
                for identifier, (_, graph) in self._referenced.items():
                    if triple_pattern in graph:
                        self.refuse_write(identifier)
        super().remove(triple_pattern, context)

    def remove_graph(self, graph: Graph) -> None:
        self._referenced.pop(graph.identifier, None)
        super().remove_graph(graph)

    def _triples_of_all_contexts(self, triple_pattern: Any) -> Iterator[Any]:
        """Yield each matching triple once, with every context that holds it."""
        for triple, _ in super().triples(triple_pattern, None):
            yield triple, self.contexts(triple)
        earlier: list[Graph] = []
        for _, graph in list(self._referenced.values()):
            for triple in graph.triples(triple_pattern):
                if any(super().triples(triple, None)) or any(triple in g for g in earlier):
                    continue
                yield triple, self.contexts(triple)
            earlier.append(graph)

    def triples(self, triple_pattern: Any, context: Any = None) -> Any:
        if not self._referenced:
            return super().triples(triple_pattern, context)
        if context is None:
            return self._triples_of_all_contexts(triple_pattern)
        if context.identifier not in self._referenced:
            return super().triples(triple_pattern, context)
        held, graph = self._referenced[context.identifier]
        return ((triple, iter((held,))) for triple in graph.triples(triple_pattern))

    def _contexts_of(self, triple: Any) -> Iterator[Any]:
        yield from super().contexts(triple)
        for context, graph in list(self._referenced.values()):
            if triple in graph:
                yield context

    def contexts(self, triple: Any = None) -> Any:
        if not self._referenced or triple is None or triple == (None, None, None):
            return super().contexts(triple)
        return self._contexts_of(triple)

    def __len__(self, context: Any = None) -> int:
        if not self._referenced:
            return super().__len__(context)
        if context is None:
            return sum(1 for _ in self._triples_of_all_contexts((None, None, None)))
        if context.identifier in self._referenced:
            return len(self._referenced[context.identifier][1])
        return super().__len__(context)


class RdflibBackend(AbstractHolonicStore):
    """HolonicStore implementation backed by an rdflib.Dataset.

    Parameters
    ----------
    dataset :
        An existing rdflib.Dataset instance.  If None, a fresh
        in-memory dataset is created. :meth:`reference_graph` needs the
        dataset the backend creates.
    """

    def __init__(self, dataset: Dataset | None = None):
        # default_union=True so CONSTRUCT/SELECT queries without an explicit
        # GRAPH clause operate over the union of all named graphs. Portal
        # traversal stores user-supplied CONSTRUCTs that don't scope to a
        # graph, and pyshacl-style reports expect whole-dataset semantics.
        self.ds: Dataset = (
            dataset
            if dataset is not None
            else Dataset(store=_ReferencingStore(), default_union=True)
        )

    # ── Named-graph CRUD ──────────────────────────────────────

    def graph_exists(self, graph_iri: str) -> bool:
        """Check if graph exists in the dataset."""
        g = self.ds.graph(URIRef(graph_iri))
        return len(g) > 0

    def get_graph(self, graph_iri: str) -> Graph:
        """Return a *copy* of the named graph for local processing.

        Mutations to the returned graph do NOT affect the backing
        dataset.  Use ``put_graph`` / ``post_graph`` to persist
        changes.
        """
        source = self.ds.graph(URIRef(graph_iri))
        copy = Graph()
        for prefix, ns in source.namespaces():
            copy.bind(prefix, ns, override=False)
        for triple in source:
            copy.add(triple)
        return copy

    def _references(self) -> _ReferencingStore | None:
        store = self.ds.store
        return store if isinstance(store, _ReferencingStore) else None

    def _refuse_read_only(self, graph_iri: str) -> None:
        references = self._references()
        if references is not None:
            references.refuse_write(URIRef(graph_iri))

    def reference_graph(self, graph_iri: str, graph: Graph) -> None:
        """Hold ``graph`` as the named graph ``graph_iri`` in place, read-only.

        No triple is copied. Reads and queries return what they would return
        after ``put_graph(graph_iri, graph)``. ``graph`` stays the caller's:
        a triple the caller adds to it or removes from it is seen by the next
        read, and graph metadata is recomputed only when the caller asks for
        it (:meth:`holonic.client.HolonicDataset.refresh_metadata`). One
        graph may be referenced under several IRIs.

        ``put_graph``, ``post_graph``, and ``parse_into`` to ``graph_iri``
        raise :class:`~holonic.backends.store.ReadOnlyGraphError`, whatever
        they would write, and so does an ``update`` that would add a triple
        to it, remove one, or clear it. As after any other error rdflib
        raises during an update, changes the update made to other graphs
        before the refusal stay. ``delete_graph``, or ``DROP GRAPH`` in an
        update, drops the reference and leaves ``graph`` as it is.

        Args:
            graph_iri: IRI of the named graph.
            graph: The graph to read.

        Raises:
            ValueError: If the dataset holds triples in ``graph_iri``, if
                ``graph_iri`` already references another graph, or if
                ``graph`` is a graph of this dataset. Nothing is changed.
            UnsupportedOperationError: If the backend was constructed with
                a ``dataset``. Nothing is changed.

        .. versionadded:: 0.10.0
        """
        references = self._references()
        if references is None:
            raise UnsupportedOperationError(
                f"RdflibBackend cannot hold {graph_iri} by reference in a dataset passed to "
                "its constructor; construct the backend without one, or write a copy with "
                "put_graph"
            )
        if graph.store is references:
            raise ValueError(f"cannot reference a graph of the same dataset as {graph_iri}")
        identifier = URIRef(graph_iri)
        held = references.reference(identifier)
        if held is graph:
            return
        if held is not None or self.graph_exists(graph_iri):
            raise ValueError(
                f"{graph_iri} is already held by the dataset; delete it with delete_graph "
                "before referencing a graph under that IRI"
            )
        references.refer(Graph(store=references, identifier=identifier), graph)

    def read_only_graphs(self) -> frozenset[str]:
        """Return the IRIs of the graphs held by reference."""
        references = self._references()
        return references.referenced() if references is not None else frozenset()

    def put_graph(self, graph_iri: str, g: Graph) -> None:
        """Replace graph data in the dataset named graph."""
        self._refuse_read_only(graph_iri)
        target = self.ds.graph(URIRef(graph_iri))
        target.remove((None, None, None))
        for triple in g:
            target.add(triple)

    def post_graph(self, graph_iri: str, g: Graph) -> None:
        """Add graph data to the dataset named graph."""
        self._refuse_read_only(graph_iri)
        target = self.ds.graph(URIRef(graph_iri))
        for triple in g:
            target.add(triple)

    def delete_graph(self, graph_iri: str) -> None:
        """Remove named graph from the dataset.

        A graph held by reference is dropped from the dataset and keeps its
        triples.
        """
        g = self.ds.graph(URIRef(graph_iri))
        references = self._references()
        if references is None or references.reference(URIRef(graph_iri)) is None:
            g.remove((None, None, None))
        self.ds.remove_graph(g)

    def parse_into(self, graph_iri: str, data: str, format: str = "turtle") -> None:
        """Parse data into dataset named graph."""
        self._refuse_read_only(graph_iri)
        g = self.ds.graph(URIRef(graph_iri))
        g.parse(data=data, format=format)

    # ── SPARQL ────────────────────────────────────────────────

    def _run(self, sparql: str, bindings: dict[str, Any]) -> Any:
        """Prepare (cached) and execute a read query with rdflib bindings.

        Binding values follow the shared explicit-wrapper contract
        (``_bindings.as_init_bindings``): rdflib terms pass through, bare
        Python values become literals, so IRIs must arrive as ``URIRef``.
        """
        return self.ds.query(_prepare(sparql), initBindings=as_init_bindings(bindings))

    def query(self, sparql: str, **bindings: Any) -> list[dict[str, Any]]:
        """Execute query against the dataset."""
        result = self._run(sparql, bindings)
        if result.vars is None:
            raise ValueError(
                "query() expects a SELECT query (result has no bindings); "
                "use construct() for CONSTRUCT/DESCRIBE or ask() for ASK"
            )
        rows = []
        for row in result:
            d = {}
            for var in result.vars:
                val = getattr(row, str(var), None)
                if val is not None:
                    d[str(var)] = _node_to_value(val)
            rows.append(d)
        return rows

    def construct(self, sparql: str, **bindings: Any) -> Graph:
        """Execute CONSTRUCT query on the dataset."""
        result = self._run(sparql, bindings)
        if result.graph is None:
            raise ValueError(
                "construct() expects a CONSTRUCT or DESCRIBE query "
                "(result has no graph); use query() for SELECT or ask() for ASK"
            )
        return cast(Graph, result.graph)

    def ask(self, sparql: str, **bindings: Any) -> bool:
        """Execute ASK query on the dataset."""
        result = self._run(sparql, bindings)
        if result.askAnswer is None:
            raise ValueError(
                "ask() expects an ASK query (result has no boolean answer); "
                "use query() for SELECT or construct() for CONSTRUCT/DESCRIBE"
            )
        return bool(result.askAnswer)

    def update(self, sparql: str) -> None:
        """Update the dataset using SPARQL string."""
        self.ds.update(sparql)

    # ── Utility ───────────────────────────────────────────────

    def list_named_graphs(self) -> list[str]:
        """Return each graph idendifier in the dataset."""
        q = "SELECT DISTINCT ?g WHERE { GRAPH ?g { ?s ?p ?o } }"
        return [row["g"] for row in self.query(q)]

    # ── Dataset access (rdflib-specific, not in protocol) ─────

    # TODO __getattr__ to avoid superfluous docstring?
    @property
    def dataset(self) -> Dataset:
        """Returns dataset."""
        return self.ds
