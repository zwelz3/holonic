"""End-to-end integration tests for the Fuseki backend against a live server.

These exercise :class:`holonic.backends.FusekiBackend` (and, through it, the
async ``FusekiClient``) against a **real Apache Jena Fuseki** — the coverage
the audit found entirely missing (the backend shipped at 0% because every
prior Fuseki test hit ``importorskip`` and skipped).

They are marked ``integration`` and thus deselected unless ``--integration``
is passed (see ``conftest.py``). Even with ``--integration``, the module
skips itself if aiohttp is absent or the server is unreachable, so a
developer without Docker running never sees a hard failure.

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

FUSEKI_URL = os.environ.get("HOLONIC_FUSEKI_URL", "http://localhost:3030")
# The docker-compose harness pre-creates this in-memory dataset via the
# container command (`--mem /holonic_itest`), so the suite needs no admin
# credentials — only anonymous data/query/update endpoints. Point at your
# own server by exporting HOLONIC_FUSEKI_URL / HOLONIC_FUSEKI_DATASET, but
# then you must have created the dataset yourself.
FUSEKI_DATASET = os.environ.get("HOLONIC_FUSEKI_DATASET", "holonic_itest")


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

    Deliberately avoids the admin API (which requires credentials on the
    official image); the dataset is expected to already exist. Verifies it
    by issuing an anonymous ASK against the data endpoint.
    """
    if not _server_reachable(FUSEKI_URL):
        pytest.skip(f"no Fuseki server reachable at {FUSEKI_URL}")

    probe = FusekiBackend(FUSEKI_URL, dataset=FUSEKI_DATASET)
    try:
        probe.ask("ASK { ?s ?p ?o }")
    except Exception as exc:  # noqa: BLE001 - any failure ⇒ dataset unusable
        pytest.skip(f"dataset {FUSEKI_DATASET!r} not reachable on {FUSEKI_URL}: {exc}")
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
