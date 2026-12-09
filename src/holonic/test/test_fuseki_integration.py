"""End-to-end integration tests for the Fuseki backend against a live server.

These exercise :class:`holonic.backends.FusekiBackend` (and, through it, the
async ``FusekiClient``) against a **real Apache Jena Fuseki** — the coverage
the audit found entirely missing (the backend shipped at 0% because every
prior Fuseki test hit ``importorskip`` and skipped).

They are marked ``integration`` and thus deselected unless ``--integration``
is passed (see ``conftest.py``). Even with ``--integration``, the module
skips itself if aiohttp is absent or the server is unreachable, so a
developer without Docker running never sees a hard failure. With
``HOLONIC_FUSEKI_REQUIRED=1``, which ``scripts/run_fuseki_integration.py``
sets after starting the container, an unreachable server or dataset fails
the tests instead.

Bring a server up the easy way::

    pixi run test-integration      # docker compose up + pytest --integration + down

or point at your own::

    HOLONIC_FUSEKI_URL=http://localhost:3030 pytest --integration \
        src/holonic/test/test_fuseki_integration.py
"""

from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.integration

# aiohttp is only needed for the Fuseki backend; skip cleanly if it is not
# installed (mirrors the backend's own lazy import).
pytest.importorskip("aiohttp")

from holonic.backends import HolonicStore  # noqa: E402
from holonic.backends.fuseki_backend import FusekiBackend  # noqa: E402
from holonic.test.test_lifecycle import QUERY_STRING_GRAPH_IRIS  # noqa: E402

FUSEKI_URL = os.environ.get("HOLONIC_FUSEKI_URL", "http://localhost:3030")
# The docker-compose harness pre-creates this in-memory dataset via the
# container command (`--mem --update /holonic_itest`), so the suite needs no admin
# credentials — only anonymous data/query/update endpoints. Point at your
# own server by exporting HOLONIC_FUSEKI_URL / HOLONIC_FUSEKI_DATASET, but
# then you must have created the dataset yourself.
FUSEKI_DATASET = os.environ.get("HOLONIC_FUSEKI_DATASET", "holonic_itest")
FUSEKI_REQUIRED = os.environ.get("HOLONIC_FUSEKI_REQUIRED") == "1"


def _server_reachable(base_url: str) -> bool:
    """Return True if a Fuseki server answers at ``base_url`` quickly.

    Hits the root UI (always anonymous) rather than an admin endpoint, so
    reachability never depends on admin credentials.
    """
    import urllib.error
    import urllib.request

    try:
        with urllib.request.urlopen(base_url, timeout=3) as resp:  # noqa: S310
            return resp.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        return False


@pytest.fixture(scope="module")
def _live_dataset():
    """Skip the module unless the server AND the test dataset are live.

    Deliberately avoids the admin API (which Fuseki's default shiro.ini
    restricts to localhost); the dataset is expected to already exist.
    Verifies it by issuing an anonymous ASK against the data endpoint. With
    ``HOLONIC_FUSEKI_REQUIRED=1`` an unavailable server fails instead.
    """
    unavailable = pytest.fail if FUSEKI_REQUIRED else pytest.skip
    if not _server_reachable(FUSEKI_URL):
        unavailable(f"no Fuseki server reachable at {FUSEKI_URL}")

    probe = FusekiBackend(FUSEKI_URL, dataset=FUSEKI_DATASET)
    try:
        probe.ask("ASK { ?s ?p ?o }")
    except Exception as exc:  # noqa: BLE001 - any failure ⇒ dataset unusable
        unavailable(f"dataset {FUSEKI_DATASET!r} not reachable on {FUSEKI_URL}: {exc}")
    return FUSEKI_DATASET


@pytest.fixture
def backend(_live_dataset):
    """A FusekiBackend on a wiped test dataset (clean before each test)."""
    be = FusekiBackend(FUSEKI_URL, dataset=_live_dataset)
    be.update("DROP ALL")
    yield be
    be.update("DROP ALL")


class TestFusekiProtocolConformance:
    def test_backend_implements_store_protocol(self, backend):
        assert isinstance(backend, HolonicStore)


class TestFusekiRoundTrip:
    def test_parse_query_roundtrip(self, backend):
        backend.parse_into(
            "urn:g:1",
            """
            @prefix ex: <urn:ex:> .
            ex:a ex:val 42 .
            ex:b ex:val 99 .
            """,
        )
        rows = backend.query(
            """
            SELECT ?s ?v WHERE {
                GRAPH <urn:g:1> { ?s <urn:ex:val> ?v }
            }
            ORDER BY ?v
            """
        )
        assert len(rows) == 2
        assert rows[0]["v"] == "42"
        assert rows[1]["v"] == "99"

    def test_graph_exists_true_and_false(self, backend):
        assert not backend.graph_exists("urn:g:missing")
        backend.parse_into("urn:g:present", "<urn:a> <urn:b> <urn:c> .")
        assert backend.graph_exists("urn:g:present")

    def test_query_with_binding(self, backend):
        # A2 end-to-end: a URIRef binding must filter server-side, proving
        # FusekiBackend honors **bindings against a real Jena (0.7.x
        # silently dropped them and returned every row).
        from rdflib import URIRef

        backend.parse_into(
            "urn:g:bind",
            """
            @prefix ex: <urn:ex:> .
            ex:alice ex:knows ex:bob .
            ex:carol ex:knows ex:dave .
            """,
        )
        rows = backend.query(
            "SELECT ?o WHERE { GRAPH <urn:g:bind> { ?s <urn:ex:knows> ?o } }",
            s=URIRef("urn:ex:alice"),
        )
        assert len(rows) == 1
        assert rows[0]["o"] == "urn:ex:bob"

    def test_construct(self, backend):
        backend.parse_into(
            "urn:g:1",
            '<urn:s> a <urn:T> ; <urn:name> "test" .',
        )
        g = backend.construct(
            """
            CONSTRUCT { ?s <urn:label> ?n }
            WHERE { GRAPH <urn:g:1> { ?s <urn:name> ?n } }
            """
        )
        assert len(g) == 1

    def test_ask_true_and_false(self, backend):
        backend.parse_into("urn:g:1", "<urn:a> <urn:b> <urn:c> .")
        assert backend.ask("ASK { GRAPH <urn:g:1> { <urn:a> <urn:b> <urn:c> } }")
        assert not backend.ask("ASK { GRAPH <urn:g:1> { <urn:x> <urn:y> <urn:z> } }")

    def test_update_then_query(self, backend):
        backend.update('INSERT DATA { GRAPH <urn:g:new> { <urn:a> <urn:b> "inserted" } }')
        assert backend.graph_exists("urn:g:new")
        rows = backend.query("SELECT ?o WHERE { GRAPH <urn:g:new> { <urn:a> <urn:b> ?o } }")
        assert len(rows) == 1
        assert rows[0]["o"] == "inserted"

    def test_put_replaces_and_delete(self, backend):
        from rdflib import Graph, URIRef

        backend.parse_into("urn:g:1", "<urn:a> <urn:b> <urn:c> .")
        g2 = Graph()
        g2.add((URIRef("urn:x"), URIRef("urn:y"), URIRef("urn:z")))
        backend.put_graph("urn:g:1", g2)
        got = backend.get_graph("urn:g:1")
        assert (URIRef("urn:x"), URIRef("urn:y"), URIRef("urn:z")) in got
        assert (URIRef("urn:a"), URIRef("urn:b"), URIRef("urn:c")) not in got

        backend.delete_graph("urn:g:1")
        assert not backend.graph_exists("urn:g:1")

    def test_list_named_graphs(self, backend):
        backend.parse_into("urn:g:alpha", "<urn:a> <urn:b> <urn:c> .")
        backend.parse_into("urn:g:beta", "<urn:x> <urn:y> <urn:z> .")
        graphs = backend.list_named_graphs()
        assert "urn:g:alpha" in graphs
        assert "urn:g:beta" in graphs


class TestFusekiPortalTraversability:
    """Portal declarations hold on Fuseki as on rdflib (holonic#58)."""

    def test_find_path_and_traverse_honor_portal_declarations(self, backend):
        from holonic import HolonicDataset
        from holonic.model import SealedPortalError
        from holonic.test.test_portal import add_traversability_fixture

        ds = HolonicDataset(backend)
        add_traversability_fixture(ds)

        path = ds.find_path("urn:holon:src", "urn:holon:dst")
        assert [str(p.iri) for p in path] == [
            "urn:portal:open-1",
            "urn:portal:open-2",
            "urn:portal:open-3",
        ]
        with pytest.raises(SealedPortalError):
            ds.traverse("urn:holon:src", "urn:holon:dst")
        with pytest.raises(SealedPortalError):
            ds.traverse("urn:holon:src", "urn:holon:closed-hop")
        projected, _ = ds.traverse("urn:holon:src", "urn:holon:icon-target")
        assert len(projected) == 0
        projected, _ = ds.traverse("urn:holon:src", "urn:holon:a")
        assert len(projected) == 1

    def test_subclass_declarations_hold(self, backend):
        """Subclasses of sealed and icon portals, read through property paths (holonic#71)."""
        from holonic import HolonicDataset
        from holonic.model import SealedPortalError
        from holonic.test.test_portal import add_subclass_fixture

        ds = HolonicDataset(backend)
        add_subclass_fixture(ds)

        for name in ("sealed-direct", "sealed-indirect"):
            assert ds.find_path("urn:holon:src", f"urn:holon:{name}") is None
            with pytest.raises(SealedPortalError):
                ds.traverse("urn:holon:src", f"urn:holon:{name}")
        for name in ("icon-direct", "icon-indirect"):
            path = ds.find_path("urn:holon:src", f"urn:holon:{name}")
            assert [str(p.iri) for p in path] == [f"urn:portal:{name}"]
            projected, _ = ds.traverse("urn:holon:src", f"urn:holon:{name}")
            assert len(projected) == 0

    @pytest.mark.parametrize("listed", [0, 10**6])
    def test_discovery_reports_traversability(self, backend, listed, monkeypatch):
        """Each query that sets ``is_traversable`` gives rdflib's result (holonic#70)."""
        import holonic._portals
        from holonic import HolonicDataset
        from holonic.test.test_portal import (
            DIFFERENTLY_BLOCKED,
            add_differently_blocked_portals,
        )

        monkeypatch.setattr(holonic._portals, "_MAX_LISTED_PORTALS", listed)
        ds = HolonicDataset(backend)
        add_differently_blocked_portals(ds)

        for limit in (None, len(DIFFERENTLY_BLOCKED)):
            found = ds.find_portals_from("urn:holon:src", limit=limit)
            assert {str(p.iri): p.is_traversable for p in found} == DIFFERENTLY_BLOCKED
        path = ds.find_path("urn:holon:src", "urn:holon:sealed-indirect", include_blocked=True)
        assert [(str(p.iri), p.is_traversable) for p in path] == [
            ("urn:portal:sealed-indirect", False)
        ]
        assert [str(p.iri) for p in ds.find_path("urn:holon:src", "urn:holon:open")] == [
            "urn:portal:open"
        ]
        for portal, traversable in DIFFERENTLY_BLOCKED.items():
            found = ds.find_portal("urn:holon:src", portal.replace("portal", "holon"))
            assert found.is_traversable == traversable

    @pytest.mark.parametrize("listed", [0, 10**6])
    def test_a_blank_node_portal_is_not_traversable(self, backend, listed, monkeypatch):
        """Jena labels a blank node afresh in each result (holonic#70)."""
        import holonic._portals
        from holonic import HolonicDataset
        from holonic.test.test_portal import add_blank_node_portals, delivered_to_t

        monkeypatch.setattr(holonic._portals, "_MAX_LISTED_PORTALS", listed)
        ds = HolonicDataset(backend)
        add_blank_node_portals(ds)

        for limit in (None, 3):
            found = ds.find_portals_from("urn:holon:s", limit=limit)
            assert sorted((p.target_iri, p.is_traversable) for p in found) == [
                ("urn:holon:t", False),
                ("urn:holon:t", True),
                ("urn:holon:u", False),
            ]
        assert ds.find_path("urn:holon:s", "urn:holon:u") is None
        path = ds.find_path("urn:holon:s", "urn:holon:u", include_blocked=True)
        assert [p.is_traversable for p in path] == [False]
        assert not ds.find_portal("urn:holon:s", "urn:holon:u").is_traversable
        ds.traverse("urn:holon:s", "urn:holon:t", validate=False)
        assert delivered_to_t(ds) == {("urn:y", "urn:via", "urn:portal:open")}

    @pytest.mark.parametrize("write", ["parse_into", "update"])
    @pytest.mark.parametrize("listed", [0, 10**6])
    def test_a_value_other_than_true_blocks(self, backend, write, listed, monkeypatch):
        """Jena blocks on each value as rdflib does, including one ``update`` wrote
        with its lexical form unchanged (D-0.9.0-13).
        """
        import holonic._portals
        from holonic import HolonicDataset
        from holonic.model import SealedPortalError
        from holonic.test.test_portal import (
            TEMPLATE_QUERY,
            add_valued_portals,
            traversability_values,
            write_traversability,
        )

        monkeypatch.setattr(holonic._portals, "_MAX_LISTED_PORTALS", listed)
        ds = HolonicDataset(backend)
        add_valued_portals(ds, write)
        ds.add_holon("urn:holon:records", "Records")
        ds.add_interior("urn:holon:records", "<urn:rec:1> a <urn:ex:Record> .")
        ds.add_holon("urn:holon:review", "Review service")
        ds.register_layer("urn:holon:review", "urn:holon:review/boundary", "boundary")
        values = traversability_values(write)
        for name, (term, _) in values.items():
            template = f"urn:template:{name}"
            ds.add_portal_template(
                template, "urn:holon:review", "urn:holon:records", TEMPLATE_QUERY
            )
            if term is not None:
                write_traversability(ds, write, template, term, "urn:holon:review/boundary")
        expected = {name: traversable for name, (_, traversable) in values.items()}

        found = ds.find_portals_from("urn:holon:src")
        assert {p.iri.removeprefix("urn:portal:"): p.is_traversable for p in found} == expected
        for name, traversable in expected.items():
            if traversable:
                assert len(ds.traverse_portal(f"urn:portal:{name}")) == 1
                ds.traverse_template(f"urn:template:{name}", f"urn:holon:{name}", validate=False)
                continue
            with pytest.raises(SealedPortalError):
                ds.traverse_portal(f"urn:portal:{name}")
            with pytest.raises(SealedPortalError):
                ds.traverse_template(f"urn:template:{name}", f"urn:holon:{name}", validate=False)


class TestFusekiPortalTemplates:
    """Template traversal, its provenance, and rollback hold on Fuseki (holonic#60)."""

    def test_template_traversals_inject_record_and_roll_back(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_portal import (
            TEMPLATE,
            activity_into,
            add_template_fixture,
            graph_triples,
        )

        ds = HolonicDataset(backend)
        add_template_fixture(ds)
        assert [t.iri for t in ds.find_portal_templates(capability="urn:cap:review")] == [TEMPLATE]

        for target in ("urn:holon:run-1", "urn:holon:run-2"):
            ds.traverse_template(TEMPLATE, target, agent_iri="urn:agent:run")
            assert len(graph_triples(ds, f"{target}/interior")) == 2
        assert not ds.backend.graph_exists("urn:holon:records/boundary")
        assert ds.find_path("urn:holon:records", "urn:holon:run-1") is None
        assert ds.backend.ask(f"""
            PREFIX prov: <http://www.w3.org/ns/prov#>
            ASK {{ GRAPH <urn:holon:run-1/context> {{
                ?activity prov:used <{TEMPLATE}> ;
                    prov:qualifiedAssociation ?association .
                ?association prov:hadPlan <{TEMPLATE}> .
            }} }}
        """)
        assert ds.last_traversal("urn:holon:run-1").source_iri == "urn:holon:records"

        assert ds.rollback_traversal(activity_into(ds, "urn:holon:run-1")) == 2
        assert graph_triples(ds, "urn:holon:run-1/interior") == set()
        assert len(graph_triples(ds, "urn:holon:run-2/interior")) == 2


class TestFusekiSharedLayerRemoval:
    """remove_holon keeps a layer graph another holon registers on Fuseki (holonic#59)."""

    POLICY = "urn:graph:shared-policy"
    SHAPES = """
        @prefix sh: <http://www.w3.org/ns/shacl#> .
        <urn:shapes:FlowShape> a sh:NodeShape ;
            sh:targetSubjectsOf <urn:flow> ;
            sh:property [ sh:path <urn:flow> ; sh:maxCount 1 ] .
    """

    @pytest.fixture
    def shared(self, backend):
        from holonic import HolonicDataset

        ds = HolonicDataset(backend)
        for name, flows in (("v1", "10"), ("v2", "20, 30")):
            holon = ds.add_holon(f"urn:holon:{name}", name)
            ds.add_interior(holon, f"<urn:pump> <urn:flow> {flows} .")
            ds.add_boundary(holon, self.SHAPES, graph_iri=self.POLICY)
        return ds

    @staticmethod
    def _graph_roles(ds, graph_iri):
        rows = ds.query(f"""
            SELECT ?o WHERE {{ GRAPH <urn:holarchy:registry> {{
                <{graph_iri}> <urn:holonic:ontology:graphRole> ?o
            }} }}
        """)
        return {str(r["o"]).removeprefix("urn:holonic:ontology:") for r in rows}

    def test_removing_one_holon_keeps_the_shared_boundary(self, shared):
        before = len(shared.backend.get_graph(self.POLICY))
        assert not shared.validate_membrane("urn:holon:v2").conforms

        assert shared.remove_holon("urn:holon:v1")

        assert len(shared.backend.get_graph(self.POLICY)) == before
        assert not shared.validate_membrane("urn:holon:v2").conforms
        assert not shared.backend.ask(f"""
            ASK {{ GRAPH ?g {{ <urn:holon:v1> ?p <{self.POLICY}> }} }}
        """)
        assert not shared.backend.graph_exists("urn:holon:v1/interior")
        assert self._graph_roles(shared, self.POLICY) == {"BoundaryRole"}
        assert shared.get_graph_metadata(self.POLICY).triple_count == before

    def test_removing_the_last_holon_deletes_the_boundary(self, shared):
        shared.remove_holon("urn:holon:v1")
        shared.remove_holon("urn:holon:v2")

        assert not shared.backend.graph_exists(self.POLICY)
        assert not shared.backend.ask(f"""
            ASK {{ GRAPH <urn:holarchy:registry> {{ <{self.POLICY}> ?p ?o }} }}
        """)

    def test_a_role_no_remaining_holon_binds_is_dropped(self, backend):
        from holonic import HolonicDataset

        ds = HolonicDataset(backend)
        ds.add_holon("urn:holon:a", "A")
        ds.add_holon("urn:holon:b", "B")
        ds.add_interior("urn:holon:a", "<urn:x> a <urn:T> .", graph_iri="urn:graph:x")
        ds.add_boundary("urn:holon:b", "", graph_iri="urn:graph:x")
        assert self._graph_roles(ds, "urn:graph:x") == {"InteriorRole", "BoundaryRole"}

        ds.remove_holon("urn:holon:a")

        assert len(ds.backend.get_graph("urn:graph:x")) == 1
        assert self._graph_roles(ds, "urn:graph:x") == {"BoundaryRole"}


class TestFusekiCapabilityPortals:
    """Capability filters on portal discovery and find_path hold on Fuseki (holonic#57)."""

    COPY_ALL = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"

    @pytest.fixture
    def capabilities(self, backend):
        """Two capabilities read from one source holon.

        Review reaches ``work`` in one hop. Assess reaches it in two, through
        ``hop``, and alone reaches ``side``.
        """
        from holonic import HolonicDataset

        ds = HolonicDataset(backend)
        for name in ("src", "hop", "work", "side"):
            ds.add_holon(f"urn:holon:{name}", name)
        for iri, source, target, capability in (
            ("urn:portal:review", "src", "work", "review"),
            ("urn:portal:assess-1", "src", "hop", "assess"),
            ("urn:portal:assess-2", "hop", "work", "assess"),
            ("urn:portal:assess-side", "src", "side", "assess"),
        ):
            ds.add_portal(
                iri,
                f"urn:holon:{source}",
                f"urn:holon:{target}",
                self.COPY_ALL,
                extra_ttl=f"<{iri}> cga:servesCapability <urn:cap:{capability}> .",
            )
        return ds

    def test_portal_discovery_filters_by_capability(self, capabilities):
        review = capabilities.find_portals_from("urn:holon:src", capability="urn:cap:review")
        assess = capabilities.find_portals_from("urn:holon:src", capability="urn:cap:assess")
        iterated = capabilities.iter_portals_from("urn:holon:src", capability="urn:cap:assess")
        page = capabilities.find_portals_from(
            "urn:holon:src", capability="urn:cap:assess", limit=1, offset=1
        )

        assert [str(p.iri) for p in review] == ["urn:portal:review"]
        assert sorted(str(p.iri) for p in assess) == [
            "urn:portal:assess-1",
            "urn:portal:assess-side",
        ]
        assert sorted(str(p.iri) for p in iterated) == [
            "urn:portal:assess-1",
            "urn:portal:assess-side",
        ]
        assert len(page) == 1
        assert str(page[0].iri) in {"urn:portal:assess-1", "urn:portal:assess-side"}
        assert capabilities.find_portals_from("urn:holon:src", capability="urn:cap:none") == []

    def test_find_path_keeps_only_the_capability_portals(self, capabilities):
        shortest = capabilities.find_path("urn:holon:src", "urn:holon:work")
        assessed = capabilities.find_path(
            "urn:holon:src", "urn:holon:work", capability="urn:cap:assess"
        )

        assert [str(p.iri) for p in shortest] == ["urn:portal:review"]
        assert [str(p.iri) for p in assessed] == ["urn:portal:assess-1", "urn:portal:assess-2"]
        assert (
            capabilities.find_path("urn:holon:src", "urn:holon:side", capability="urn:cap:review")
            is None
        )
        assert (
            capabilities.find_path("urn:holon:src", "urn:holon:work", capability="urn:cap:none")
            is None
        )

    def test_serving_stated_outside_the_declaring_graph_is_ignored(self, capabilities):
        capabilities.add_interior(
            "urn:holon:side",
            "<urn:portal:review> <urn:holonic:ontology:servesCapability> <urn:cap:assess> .",
        )
        found = capabilities.find_portals_from("urn:holon:src", capability="urn:cap:assess")
        path = capabilities.find_path(
            "urn:holon:src", "urn:holon:work", capability="urn:cap:assess"
        )

        assert sorted(str(p.iri) for p in found) == [
            "urn:portal:assess-1",
            "urn:portal:assess-side",
        ]
        assert [str(p.iri) for p in path] == ["urn:portal:assess-1", "urn:portal:assess-2"]


class TestFusekiOnePortalIriOnePair:
    """``add_portal`` refuses a second pair for a portal IRI on Fuseki (holonic#72)."""

    COPY_ALL = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"

    @pytest.fixture
    def declared(self, backend):
        """``urn:portal:p`` declared from ``src`` to ``a`` in ``urn:graph:1``."""
        from holonic import HolonicDataset

        ds = HolonicDataset(backend)
        for name in ("src", "a", "b"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_portal(
            "urn:portal:p", "urn:holon:src", "urn:holon:a", self.COPY_ALL, graph_iri="urn:graph:1"
        )
        return ds

    def test_a_second_target_in_another_graph_is_refused(self, declared):
        with pytest.raises(ValueError, match="already declared"):
            declared.add_portal(
                "urn:portal:p",
                "urn:holon:src",
                "urn:holon:b",
                self.COPY_ALL,
                graph_iri="urn:graph:2",
            )
        assert not declared.backend.graph_exists("urn:graph:2")
        assert declared.find_path("urn:holon:src", "urn:holon:b") is None

    def test_extra_ttl_giving_another_portal_a_second_target_is_refused(self, declared):
        with pytest.raises(ValueError, match="already declared"):
            declared.add_portal(
                "urn:portal:q",
                "urn:holon:src",
                "urn:holon:a",
                self.COPY_ALL,
                extra_ttl="<urn:portal:p> cga:targetHolon <urn:holon:b> .",
            )
        assert declared.find_path("urn:holon:src", "urn:holon:b") is None

    def test_the_same_pair_again_is_accepted(self, declared):
        declared.add_portal(
            "urn:portal:p", "urn:holon:src", "urn:holon:a", self.COPY_ALL, label="again"
        )
        assert [str(p.target_iri) for p in declared.find_portals_from("urn:holon:src")] == [
            "urn:holon:a"
        ]


class TestFusekiTraversalNamedSpecifications:
    """rollback_traversal reads the specifications an activity names on Fuseki.

    Rolling back an activity whose portal or template is no longer declared
    runs ``TRAVERSAL_NAMED_SPECIFICATIONS``, as does rolling back an
    activity recorded before 0.9.0, for which the query returns no row.
    """

    AGENT = "urn:agent:test"
    OTHER_QUERY = "CONSTRUCT { ?r <urn:ex:other> 'x' } WHERE { ?r a <urn:ex:Record> }"

    @pytest.fixture
    def templated(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_portal import add_template_fixture

        ds = HolonicDataset(backend)
        add_template_fixture(ds)
        return ds

    def test_rollback_of_a_removed_portal_removes_nothing(self, templated):
        from holonic.test.test_portal import TEMPLATE_QUERY, activity_into, graph_triples

        templated.add_portal(
            "urn:portal:p1", "urn:holon:records", "urn:holon:run-1", TEMPLATE_QUERY
        )
        templated.traverse(
            "urn:holon:records", "urn:holon:run-1", validate=False, agent_iri=self.AGENT
        )
        activity = activity_into(templated, "urn:holon:run-1")
        templated.remove_portal("urn:portal:p1")
        templated.add_portal(
            "urn:portal:p2", "urn:holon:records", "urn:holon:run-1", self.OTHER_QUERY
        )
        templated.traverse_portal("urn:portal:p2", inject_into="urn:holon:run-1/interior")
        before = graph_triples(templated, "urn:holon:run-1/interior")
        assert len(before) == 4

        with pytest.raises(ValueError, match=f"{activity} names specification urn:portal:p1"):
            templated.rollback_traversal(activity)
        assert graph_triples(templated, "urn:holon:run-1/interior") == before

    def test_rollback_of_a_removed_template_removes_nothing(self, templated):
        from holonic.test.test_portal import TEMPLATE, activity_into, graph_triples

        templated.add_portal(
            "urn:portal:other", "urn:holon:records", "urn:holon:run-1", self.OTHER_QUERY
        )
        templated.traverse_template(
            TEMPLATE, "urn:holon:run-1", validate=False, agent_iri=self.AGENT
        )
        activity = activity_into(templated, "urn:holon:run-1")
        templated.traverse_portal("urn:portal:other", inject_into="urn:holon:run-1/interior")
        before = graph_triples(templated, "urn:holon:run-1/interior")
        assert len(before) == 4
        templated.remove_portal_template(TEMPLATE)

        with pytest.raises(ValueError, match=f"{activity} names specification {TEMPLATE}"):
            templated.rollback_traversal(activity)
        assert graph_triples(templated, "urn:holon:run-1/interior") == before

    def test_rollback_of_an_activity_recorded_before_0_9_0(self, templated):
        from holonic.test.test_portal import PROV, TEMPLATE_QUERY, graph_triples

        templated.add_portal(
            "urn:portal:p1", "urn:holon:records", "urn:holon:run-1", TEMPLATE_QUERY
        )
        templated.traverse("urn:holon:records", "urn:holon:run-1", validate=False)
        assert len(graph_triples(templated, "urn:holon:run-1/interior")) == 2
        templated.backend.update(f"""
            PREFIX prov: <{PROV}>
            INSERT DATA {{ GRAPH <urn:holon:run-1/context> {{
                <urn:prov:traversal:legacy> a prov:Activity ;
                    prov:wasAssociatedWith <{self.AGENT}> ;
                    prov:used <urn:holon:records> ;
                    prov:generated <urn:holon:run-1> .
                <urn:holon:run-1> prov:wasDerivedFrom <urn:holon:records> .
            }} }}
        """)

        assert templated.rollback_traversal("urn:prov:traversal:legacy") == 2
        assert graph_triples(templated, "urn:holon:run-1/interior") == set()


class TestFusekiRemoveHolonSharingScope:
    """Only a holon typed in the registry keeps a shared layer graph on Fuseki (holonic#68)."""

    def test_stray_bindings_keep_nothing_and_policy_goes_with_the_holon(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_lifecycle import (
            CGA,
            REGISTRY,
            TestRemoveHolonSharedLayer,
            add_stray_bindings_fixture,
            statements_about,
        )

        policy = TestRemoveHolonSharedLayer.POLICY
        ds = HolonicDataset(backend)
        add_stray_bindings_fixture(ds)

        ds.remove_holon("urn:holon:v1")
        assert not statements_about(ds, "urn:holon:v1", policy)
        assert statements_about(ds, "urn:holon:v2", policy) == {(f"{CGA}permitsType", "urn:Kept")}
        assert not ds.backend.graph_exists("urn:graph:extra")

        ds.remove_holon("urn:holon:v2")
        assert not ds.backend.graph_exists(policy)
        assert not statements_about(ds, policy, REGISTRY)


class TestFusekiRemoveHolonProvenance:
    """A shared context graph keeps the removed holon's PROV-O statements on Fuseki."""

    def test_the_audit_trail_keeps_the_traversal_and_a_new_holon_inherits_it(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_lifecycle import (
            add_traversal_from_src_to_dst_fixture,
            share_the_context_of_dst,
            traverse_src_to_dst,
        )

        ds = HolonicDataset(backend)
        add_traversal_from_src_to_dst_fixture(ds)
        share_the_context_of_dst(ds)
        before = ds.collect_audit_trail().traversals
        assert len(before) == 1

        ds.remove_holon("urn:holon:dst")

        assert ds.collect_audit_trail().traversals == before
        ds.add_holon("urn:holon:dst", "dst again")
        assert ds.derivation_chain("urn:holon:dst") == ["urn:holon:src"]
        traverse_src_to_dst(ds)
        assert ds.backend.ask("""
            ASK { GRAPH <urn:holon:dst/interior> { <urn:x> a <urn:T> } }
        """)


class TestFusekiRemoveLayerProvenance:
    """A shared context graph keeps the unbinding holon's PROV-O statements on Fuseki."""

    def test_the_audit_trail_keeps_the_traversal_and_the_next_traversal_injects(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_lifecycle import (
            PROV,
            add_traversal_from_src_to_dst_fixture,
            share_the_context_of_dst,
            statements_about,
        )

        ds = HolonicDataset(backend)
        add_traversal_from_src_to_dst_fixture(ds)
        share_the_context_of_dst(ds)
        before = ds.collect_audit_trail().traversals
        assert len(before) == 1

        assert ds.remove_layer("urn:holon:dst", "urn:holon:dst/context") is False

        assert ds.collect_audit_trail().traversals == before
        assert statements_about(ds, "urn:holon:dst", "urn:holon:dst/context") == {
            (f"{PROV}wasDerivedFrom", "urn:holon:src")
        }
        ds.traverse("urn:holon:src", "urn:holon:dst", validate=False, agent_iri="urn:agent:a")
        traversals = ds.collect_audit_trail().traversals
        assert len(traversals) == 2
        assert all("no-op" not in str(t.portal_label) for t in traversals)
        assert ds.get_holon("urn:holon:dst").context_graphs == ["urn:holon:dst/context"]


class TestFusekiRemoveHolonBindingsInDeletedLayers:
    """A binding stated in a layer graph the call deletes keeps no graph on Fuseki (holonic#84)."""

    def test_a_chain_through_deleted_layers_keeps_no_graph(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_lifecycle import (
            REGISTRY,
            add_chained_layer_bindings_fixture,
            statements_about,
        )

        ds = HolonicDataset(backend)
        add_chained_layer_bindings_fixture(ds)

        ds.remove_holon("urn:holon:H1")

        for graph_iri in ("urn:graph:D", "urn:graph:K", "urn:graph:J"):
            assert not ds.backend.graph_exists(graph_iri)
            assert not statements_about(ds, graph_iri, REGISTRY)

    def test_graphs_that_bind_each_other_are_kept(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_lifecycle import add_mutual_layer_bindings_fixture

        ds = HolonicDataset(backend)
        add_mutual_layer_bindings_fixture(ds)

        ds.remove_holon("urn:holon:H1")

        assert ds.get_holon("urn:holon:H2").projection_graphs == ["urn:graph:J"]
        assert ds.get_holon("urn:holon:H3").context_graphs == ["urn:graph:K"]

    @pytest.mark.parametrize("interior_iri", QUERY_STRING_GRAPH_IRIS)
    def test_a_variable_name_in_a_layer_graph_iri(self, backend, interior_iri):
        from holonic import HolonicDataset
        from holonic.test.test_lifecycle import add_layer_graph_iri_with_a_query_string_fixture

        ds = HolonicDataset(backend)
        add_layer_graph_iri_with_a_query_string_fixture(ds, interior_iri)

        assert ds.remove_holon("urn:h:A") is True

        assert ds.get_holon("urn:h:A") is None
        assert not ds.backend.graph_exists(interior_iri)
        assert ds.get_holon("urn:h:H2").boundary_graphs == ["urn:g:shared"]


class TestFusekiRegisterLayer:
    """register_layer binds a graph the store holds and writes nothing to it on Fuseki."""

    def test_a_graph_written_with_put_graph_keeps_its_triples(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_register_layer import LAYER, graph_of, layer_graphs

        ds = HolonicDataset(backend)
        ds.add_holon("urn:holon:h", "h")
        ds.backend.put_graph(LAYER, graph_of("<urn:a> a <urn:T> . <urn:b> a <urn:T> ."))
        before = set(ds.backend.get_graph(LAYER))

        assert ds.register_layer("urn:holon:h", LAYER, "interior") == LAYER

        assert set(ds.backend.get_graph(LAYER)) == before
        assert layer_graphs(ds, "urn:holon:h", "interior") == [LAYER]
        assert ds.get_graph_metadata(LAYER).triple_count == 2
        assert ds.backend.ask(f"""
            ASK {{ GRAPH <{ds.registry_iri}> {{
                <{LAYER}> a <urn:holonic:ontology:HolonicGraph> ;
                    <urn:holonic:ontology:graphRole> <urn:holonic:ontology:InteriorRole>
            }} }}
        """)

    def test_an_absent_graph_is_registered_and_takes_later_content(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_register_layer import LAYER, graph_of, layer_graphs

        ds = HolonicDataset(backend)
        ds.add_holon("urn:holon:h", "h")

        ds.register_layer("urn:holon:h", LAYER, "interior")

        assert not ds.backend.graph_exists(LAYER)
        assert layer_graphs(ds, "urn:holon:h", "interior") == [LAYER]
        ds.backend.post_graph(LAYER, graph_of("<urn:a> a <urn:T> ."))
        assert len(ds.compose(["urn:holon:h"])) == 1

    def test_a_shared_graph_is_kept_until_its_last_holon_is_removed(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_register_layer import (
            LAYER,
            add_shared_boundary_written_with_put_graph_fixture,
        )

        ds = HolonicDataset(backend)
        add_shared_boundary_written_with_put_graph_fixture(ds)
        before = len(ds.backend.get_graph(LAYER))

        assert ds.remove_holon("urn:holon:v1")
        assert len(ds.backend.get_graph(LAYER)) == before
        assert not ds.validate_membrane("urn:holon:v2").conforms
        assert ds.remove_layer("urn:holon:v2", LAYER) is True
        assert not ds.backend.graph_exists(LAYER)

    def test_an_unknown_role_is_refused(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_register_layer import LAYER

        ds = HolonicDataset(backend)
        ds.add_holon("urn:holon:h", "h")
        registry_before = set(ds.backend.get_graph(ds.registry_iri))

        with pytest.raises(ValueError, match="role must be one of"):
            ds.register_layer("urn:holon:h", LAYER, "layer")

        assert set(ds.backend.get_graph(ds.registry_iri)) == registry_before
        assert not ds.backend.graph_exists(LAYER)
        assert not ds.backend.ask(f"ASK {{ GRAPH ?g {{ ?s ?p <{LAYER}> }} }}")


class TestFusekiRemoveLayer:
    """Layer removal keeps a shared graph and deletes an unshared one on Fuseki (holonic#74)."""

    def test_remove_layer_keeps_a_shared_graph_and_deletes_an_unshared_one(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_lifecycle import SHARED_BOUNDARY, add_shared_boundary_fixture, binds

        ds = HolonicDataset(backend)
        add_shared_boundary_fixture(ds)
        ds.add_holon("urn:holon:ghost-holder", "Holder")
        ds.add_interior(
            "urn:holon:ghost-holder",
            "<urn:holon:gone> <urn:holonic:ontology:hasBoundary> <urn:graph:x> .",
        )
        ds.add_boundary("urn:holon:v2", "", graph_iri="urn:graph:x")
        query = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
        ds.add_portal(
            "urn:portal:kept", "urn:holon:v1", "urn:holon:v2", query, graph_iri=SHARED_BOUNDARY
        )
        ds.add_portal(
            "urn:portal:gone", "urn:holon:v2", "urn:holon:v1", query, graph_iri="urn:graph:x"
        )

        assert ds.remove_layer("urn:holon:v1", SHARED_BOUNDARY) is False
        assert [p.iri for p in ds.find_portals_from("urn:holon:v1")] == ["urn:portal:kept"]
        assert not binds(ds, "urn:holon:v1", SHARED_BOUNDARY)
        assert not ds.backend.ask(f"ASK {{ GRAPH <{SHARED_BOUNDARY}> {{ <urn:holon:v1> ?p ?o }} }}")
        assert not ds.validate_membrane("urn:holon:v2").conforms

        assert ds.remove_layer("urn:holon:v2", SHARED_BOUNDARY) is True
        assert not ds.backend.graph_exists(SHARED_BOUNDARY)
        assert ds.remove_layer("urn:holon:v2", "urn:graph:x") is True
        assert not ds.backend.graph_exists("urn:graph:x")
        assert ds.find_portals_from("urn:holon:v2") == []
        assert not ds.backend.ask("ASK { GRAPH ?g { <urn:portal:gone> ?p ?o } }")
        with pytest.raises(ValueError, match="does not bind"):
            ds.remove_layer("urn:holon:v2", "urn:graph:x")

    def test_remove_layer_keeps_a_portal_another_graph_declares(self, backend):
        from holonic import HolonicDataset

        ds = HolonicDataset(backend)
        for name in ("a", "b"):
            ds.add_holon(f"urn:holon:{name}", name)
        query = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"
        for graph_iri in ("urn:holon:a/boundary", "urn:graph:a-extra"):
            ds.add_boundary("urn:holon:a", "", graph_iri=graph_iri)
            ds.add_portal(
                "urn:portal:twice", "urn:holon:a", "urn:holon:b", query, graph_iri=graph_iri
            )
        ds.add_portal(
            "urn:portal:once", "urn:holon:a", "urn:holon:b", query, graph_iri="urn:graph:a-extra"
        )

        assert ds.remove_layer("urn:holon:a", "urn:graph:a-extra") is True
        assert [p.iri for p in ds.find_portals_from("urn:holon:a")] == ["urn:portal:twice"]
        assert not ds.backend.ask("ASK { GRAPH ?g { <urn:portal:once> ?p ?o } }")

    def test_a_lone_source_statement_keeps_no_registry_mirror(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_lifecycle import add_lone_source_statements_fixture

        ds = HolonicDataset(backend)
        add_lone_source_statements_fixture(ds)

        assert ds.remove_layer("urn:holon:H1", "urn:graph:D") is True
        assert ds.find_portals_from("urn:holon:S") == []
        assert ds.find_portal_templates() == []
        with pytest.raises(ValueError, match="not found"):
            ds.traverse_template("urn:tmpl:T2", "urn:holon:run", validate=False)

    def test_an_untyped_source_and_target_statement_keeps_no_template_mirror(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_lifecycle import CGA, add_lone_source_statements_fixture

        ds = HolonicDataset(backend)
        add_lone_source_statements_fixture(
            ds,
            f"<urn:tmpl:T2> <{CGA}sourceHolon> <urn:holon:S> ; "
            f"<{CGA}targetHolon> <urn:holon:run> .",
        )

        assert ds.remove_layer("urn:holon:H1", "urn:graph:D") is True
        assert ds.find_portal_templates() == []
        assert not ds.backend.ask(f"ASK {{ GRAPH <{ds.registry_iri}> {{ <urn:tmpl:T2> ?p ?o }} }}")

    def test_removing_a_layer_graph_removes_the_offering_link_of_its_template(self, backend):
        from holonic import HolonicDataset

        ds = HolonicDataset(backend)
        for name in ("A", "O", "S"):
            ds.add_holon(f"urn:holon:{name}", name)
        ds.add_interior("urn:holon:A", "<urn:z> a <urn:Z> .", graph_iri="urn:graph:D")
        ds.add_portal_template(
            "urn:tmpl:T",
            "urn:holon:O",
            "urn:holon:S",
            "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
            graph_iri="urn:graph:D",
        )
        offers = (
            f"ASK {{ GRAPH <{ds.registry_iri}> "
            "{ ?holon <urn:holonic:ontology:offersTemplate> <urn:tmpl:T> } }"
        )
        assert ds.backend.ask(offers)

        assert ds.remove_layer("urn:holon:A", "urn:graph:D") is True
        assert not ds.backend.ask(offers)
        assert not ds.backend.ask("ASK { GRAPH ?g { <urn:tmpl:T> ?p ?o } }")
        assert ds.find_portal_templates() == []

    def test_a_template_type_in_another_deleted_graph_keeps_a_portal_mirror(self, backend):
        from holonic import HolonicDataset
        from holonic.test.test_lifecycle import (
            CGA,
            SOURCE_AND_TARGET,
            add_two_deleted_graphs_fixture,
        )

        ds = HolonicDataset(backend)
        add_two_deleted_graphs_fixture(
            ds,
            "urn:graph:D1",
            f"<urn:portal:P> a <{CGA}PortalTemplate> ; <{CGA}sourceHolon> <urn:holon:S> .",
            SOURCE_AND_TARGET,
        )

        assert ds.remove_holon("urn:holon:H1") is True
        assert not ds.backend.graph_exists("urn:graph:D2")
        assert ds.backend.ask(f"ASK {{ GRAPH <{ds.registry_iri}> {{ <urn:portal:P> ?p ?o }} }}")
        assert {p.iri for p in ds.find_portals_from("urn:holon:S")} == {"urn:portal:P"}
