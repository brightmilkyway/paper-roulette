"""Integration contracts using only local fakes; never call cloud or Zotero."""
import time

import pytest
from fastapi.testclient import TestClient

from paper_roulette.app import Draw, create_app, select_candidate
from paper_roulette.store import Store
from paper_roulette.zotero import IntegrationError

PARENT, CHILD, GRANDCHILD = "PARENT01", "CHILD001", "GRAND001"
PAPERS = [
    {"key": "AAAA0001", "title": "Root", "authors": [], "abstract": "Root evidence", "collections": [PARENT], "item_type": "journalArticle"},
    {"key": "AAAA0002", "title": "Child", "authors": [], "abstract": "Child evidence", "collections": [CHILD], "item_type": "journalArticle"},
    {"key": "AAAA0003", "title": "Grandchild", "authors": [], "abstract": "Grandchild evidence", "collections": [GRANDCHILD], "item_type": "book"},
    {"key": "AAAA0004", "title": "Outside", "authors": [], "abstract": "Other evidence", "collections": [], "item_type": "journalArticle"},
]


class FakeGateway:
    def __init__(self):
        self.semantic_calls = []
        self.semantic_error = False

    def items(self, refresh=False):
        return [dict(p) for p in PAPERS]

    def collections(self):
        return [{"key": PARENT, "name": "Root", "parentCollection": None},
                {"key": CHILD, "name": "Child", "parentCollection": PARENT},
                {"key": GRANDCHILD, "name": "Grandchild", "parentCollection": CHILD}]

    def paper(self, key):
        return next(dict(p) for p in PAPERS if p["key"] == key)

    def evidence(self, key):
        return {"key": key, "coverage": "abstract", "pages": [], "abstract": self.paper(key)["abstract"], "fingerprint": key}

    def semantic(self, **kwargs):
        self.semantic_calls.append(kwargs)
        if self.semantic_error:
            raise IntegrationError("test semantic unavailable")
        return {"items": [{"key": key, "distance": .4} for key in kwargs.get("allowed_keys", []) if key != kwargs.get("seed_key")],
                "warnings": [], "metric": "cosine_distance"}


class FakeAnalyzer:
    def __init__(self):
        self.calls = []
        self.fail_synthesis = False

    def status(self):
        return {"ready": True, "model": "fake", "provider": "fake"}

    def analyze(self, paper, evidence, question="", related=None):
        self.calls.append({"paper": paper, "related": related})
        return {"title": paper["title"], "coverage": evidence["coverage"], "source_keys": [paper["key"]], "sections": [], "warnings": []}

    def synthesize(self, cards, **kwargs):
        if self.fail_synthesis:
            raise RuntimeError("test synthesis failure")
        return {"title": "Synthesis", "cards": cards, "source_keys": [k for c in cards for k in c["source_keys"]], "sections": []}


@pytest.fixture
def harness(tmp_path):
    gateway, analyzer = FakeGateway(), FakeAnalyzer()
    store = Store(tmp_path / "edges.sqlite")
    app = create_app(gateway, analyzer, store)
    with TestClient(app) as client:
        client.headers["X-Paper-Token"] = client.get("/api/bootstrap").json()["token"]
        yield client, gateway, analyzer, store
    app.state.pool.shutdown(wait=True)


def finish(client, job_id):
    for _ in range(200):
        result = client.get("/api/jobs/" + job_id).json()
        if result["status"] not in ("queued", "running"):
            return result
        time.sleep(.005)
    raise AssertionError("fake job did not complete")


def start(client, **body):
    response = client.post("/api/analyze", json={"allow_cloud": True, **body})
    assert response.status_code == 200, response.text
    return finish(client, response.json()["job_id"])


def test_random_passes_entire_population_to_uniform_choice():
    class InspectRandom:
        def choice(self, values):
            assert [p["key"] for p in values] == [p["key"] for p in PAPERS]
            return values[-1]
    chosen, count = select_candidate(PAPERS, Draw(mode="random"), {}, InspectRandom())
    assert chosen["key"] == "AAAA0004" and count == 4


def test_library_completeness_error_never_falls_back_to_biased_draw(harness):
    client, gateway, _, store = harness
    def incomplete(refresh=False):
        raise IntegrationError("文库列表可能被 1000 条上限截断。", "incomplete_library")
    gateway.items = incomplete
    response = client.post("/api/draw", json={"mode": "random"})
    assert response.status_code == 503
    assert "截断" in response.json()["detail"]
    assert store.history() == []


def test_parent_collection_library_includes_complete_subtree(harness):
    client, _, _, _ = harness
    data = client.get("/api/library", params={"collection": PARENT}).json()
    assert {p["key"] for p in data["items"]} == {"AAAA0001", "AAAA0002", "AAAA0003"}


def test_parent_collection_draw_population_includes_subtree(harness):
    client, _, _, _ = harness
    response = client.post("/api/draw", json={"mode": "collection", "collection": PARENT})
    assert response.status_code == 200, response.text
    assert response.json()["candidates"] == 3


def test_semantic_receives_full_collection_subtree(harness):
    client, gateway, _, _ = harness
    response = client.get("/api/semantic", params={"q": "fake topic", "collection": PARENT})
    assert response.status_code == 200, response.text
    assert set(gateway.semantic_calls[-1]["allowed_keys"]) == {"AAAA0001", "AAAA0002", "AAAA0003"}


def test_analysis_related_dimension_receives_real_library_metadata(harness):
    client, gateway, analyzer, _ = harness
    result = start(client, keys=["AAAA0001"])
    assert result["status"] == "completed", result
    assert gateway.semantic_calls
    related = analyzer.calls[0]["related"]
    assert related
    assert all(p["key"] != "AAAA0001" for p in related)
    assert {p["key"] for p in related}.issubset({p["key"] for p in PAPERS})


def test_related_lookup_failure_does_not_discard_primary_analysis(harness):
    client, gateway, analyzer, _ = harness
    gateway.semantic_error = True
    result = start(client, keys=["AAAA0001"])
    assert result["status"] == "completed", result
    assert analyzer.calls
    report = result["result"]["report"]
    assert any("关联" in warning or "semantic" in warning for warning in report.get("warnings", [])), report


def test_related_changes_invalidate_analysis_cache(harness):
    client, gateway, analyzer, _ = harness
    first = start(client, keys=["AAAA0001"])
    assert first["status"] == "completed"
    original = gateway.semantic
    def changed(**kwargs):
        data = original(**kwargs)
        data["items"] = data["items"][:1]
        return data
    gateway.semantic = changed
    second = start(client, keys=["AAAA0001"])
    assert second["status"] == "completed"
    assert len(analyzer.calls) == 2


def test_failed_synthesis_cards_stay_discoverable_in_job_list(harness):
    client, _, analyzer, _ = harness
    analyzer.fail_synthesis = True
    failed = start(client, keys=["AAAA0001", "AAAA0002"])
    assert failed["status"] == "failed"
    assert len(failed["result"]["cards"]) == 2
    response = client.get("/api/jobs")
    assert response.status_code == 200, response.text
    payload = response.json()
    rows = payload["jobs"] if isinstance(payload, dict) else payload
    recovered = next(row for row in rows if row["id"] == failed["id"])
    # A list may carry the result itself or provide an id for the detail endpoint.
    detail = recovered if "result" in recovered else client.get("/api/jobs/" + recovered["id"]).json()
    assert len(detail["result"]["cards"]) == 2


def test_interrupted_job_retains_successful_cards_after_store_reopen(tmp_path):
    path = tmp_path / "restart.sqlite"
    before = Store(path)
    job_id = before.create_job("batch")
    before.job_update(job_id, status="running", result={"cards": [{"title": "Preserved"}], "failures": []})
    after = Store(path)
    interrupted = after.job(job_id)
    assert interrupted["status"] == "interrupted"
    assert interrupted["result"]["cards"] == [{"title": "Preserved"}]


def test_external_report_uses_same_canonical_keys_as_evidence(harness):
    client, _, analyzer, _ = harness
    result = start(client, external=[{"external_id": "rss-entry-id", "title": "External", "abstract": "External evidence", "doi": "10.1234/fake"}])
    assert result["status"] == "completed", result
    report_id = result["result"]["report_id"]
    saved = client.get("/api/reports/" + report_id).json()
    canonical = analyzer.calls[0]["paper"]["key"]
    assert canonical.startswith("external:")
    assert saved["paper_keys"] == [canonical]
    assert saved["result"]["source_keys"] == [canonical]
