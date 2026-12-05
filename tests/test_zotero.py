import json
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from paper_roulette.zotero import IntegrationError, ZoteroGateway, normalize_paper

KEY = "ABCD1234"


def response(data=None, *, error=None, code=0):
    envelope = {"ok": error is None, "data": data} if error is None else {"ok": False, "error": error}
    return SimpleNamespace(stdout=json.dumps(envelope), stderr="", returncode=code)


def metadata(abstract="Summary", library=None):
    return {"key": KEY, "library": library or {"type": "user", "id": 0}, "data": {"key": KEY, "title": "Paper", "abstractNote": abstract}}


def read_data(pages, total=2):
    return {"item_key": KEY, "text": f"**Total pages in PDF:** {total}\n\n" + "\n\n".join(f"## Page {n}\n\n{text}" for n, text in pages)}


def test_summary_normalization():
    p = normalize_paper({"key": KEY, "title": "Title", "date": "Spring 2025", "itemType": "book", "publication": "Journal", "creators": [{"type": "author", "first": "A", "last": "B"}, {"type": "editor", "last": "Ignored"}], "tags": ["a"], "collections": ["COLL1234"]})
    assert p["authors"] == ["A B"]
    assert p["year"] == 2025
    assert p["journal"] == "Journal"
    assert p["tags"] == ["a"]
    assert p["zotero_uri"] == f"zotero://select/library/items/{KEY}"


def test_full_metadata_normalization():
    p = normalize_paper({"data": {"key": KEY, "creators": [{"creatorType": "author", "name": "Org"}], "date": "undated", "DOI": "10.1234/x", "tags": [{"tag": "one"}], "dateAdded": "today"}, "library": {"type": "group", "id": 42}})
    assert p["authors"] == ["Org"]
    assert p["year"] is None
    assert p["doi"] == "10.1234/x"
    assert p["date_added"] == "today"
    assert p["zotero_uri"] == f"zotero://select/groups/42/items/{KEY}"


def test_items_cache_refresh_and_safe_argv():
    with patch("paper_roulette.zotero.subprocess.run", return_value=response({"count": 1, "items": [{"key": KEY, "title": "One"}]})) as run:
        g = ZoteroGateway(cli="cli")
        a = g.items()
        a[0]["title"] = "mutated"
        assert g.items()[0]["title"] == "One"
        assert run.call_count == 1
        g.items(refresh=True)
        assert run.call_count == 2
        argv = run.call_args.args[0]
        assert argv == ["cli", "--json", "get", "recent", "--limit", "1000"]
        assert run.call_args.kwargs["shell"] is False
        assert run.call_args.kwargs["env"]["ZOTERO_LIBRARY_ID"] == "0"


@pytest.mark.parametrize("extra", [{"count": 1000}, {"truncated": True}, {"has_more": True}, {"next_offset": 1000}, {"count": 2}])
def test_recent_truncation_is_error(extra):
    with patch("paper_roulette.zotero.subprocess.run", return_value=response({"count": 1, "items": [{"key": KEY}], **extra})):
        with pytest.raises(IntegrationError):
            ZoteroGateway().items()


def test_collections_and_count_validation():
    with patch("paper_roulette.zotero.subprocess.run", return_value=response({"count": 1, "collections": [{"key": "COLL1234", "name": "C", "parentCollection": None}]})):
        assert ZoteroGateway().collections()[0]["library"]["id"] == 0
    with patch("paper_roulette.zotero.subprocess.run", return_value=response({"count": 2, "collections": []})):
        with pytest.raises(IntegrationError):
            ZoteroGateway().collections()


def test_chinese_author_name_order():
    assert normalize_paper({"key": KEY, "creators": [{"first": "明", "last": "林"}]})["authors"] == ["林明"]


def test_collections_explicit_limit_and_full_limit_rejected():
    with patch("paper_roulette.zotero.subprocess.run", return_value=response({"count": 0, "collections": []})) as run:
        ZoteroGateway().collections()
        assert run.call_args.args[0][-2:] == ["--limit", "10000"]
    with patch("paper_roulette.zotero.subprocess.run", return_value=response({"count": 10000, "collections": [{"key": "COLL1234"}] * 10000})):
        with pytest.raises(IntegrationError):
            ZoteroGateway().collections()


def test_evidence_duplicate_pages_rejected():
    with patch("paper_roulette.zotero.subprocess.run", side_effect=[response(metadata()), response(read_data([(1, "original"), (1, "duplicate")]))]):
        with pytest.raises(IntegrationError, match="不连续"):
            ZoteroGateway().evidence(KEY)


def test_library_mismatch_rejected():
    with patch("paper_roulette.zotero.subprocess.run", return_value=response(metadata(library={"type": "group", "id": 42}))):
        with pytest.raises(IntegrationError, match="其他文库"):
            ZoteroGateway().paper(KEY)


def test_evidence_pages_only_original_and_physical_labels():
    text = "Original words. " * 20
    data = read_data([(1, text), (2, text + '\n> **Garbled in this text:** Equation 1\n\n*Flagged pages have math, figures or tables that text extraction garbles.*')])
    with patch("paper_roulette.zotero.subprocess.run", side_effect=[response(metadata()), response(data)]):
        evidence = ZoteroGateway().evidence(KEY)
    assert evidence["coverage"] == "fulltext"
    assert evidence["total_pages"] == 2
    assert evidence["pages"][1]["text"] == text.strip()
    assert evidence["pages"][0]["label"] == "PDF 物理页 1"
    assert len(evidence["fingerprint"]) == 64
    assert any("公式" in warning for warning in evidence["warnings"])


def test_evidence_char_limit_is_partial():
    with patch("paper_roulette.zotero.subprocess.run", side_effect=[response(metadata()), response(read_data([(1, "abcdefghij")], total=10))]):
        e = ZoteroGateway().evidence(KEY, max_chars=5)
    assert e["coverage"] == "partial"
    assert e["pages"][0]["text"] == "abcde"
    assert any("截断" in w for w in e["warnings"])


def test_evidence_pages_are_batched_and_clamped():
    with patch("paper_roulette.zotero.subprocess.run", side_effect=[response(metadata()), response(read_data([(i, "word " * 50) for i in range(1, 41)], total=41)), response(read_data([(41, "word " * 50)], total=41))]) as run:
        e = ZoteroGateway().evidence(KEY, max_pages=60)
    assert len(e["pages"]) == 41
    assert e["coverage"] == "fulltext"
    assert run.call_args.args[0][-4:] == ["--start-page", "41", "--end-page", "60"]


@pytest.mark.parametrize("abstract, coverage", [("Summary", "abstract"), ("", "metadata")])
def test_missing_pdf_has_explicit_fallback(abstract, coverage):
    with patch("paper_roulette.zotero.subprocess.run", side_effect=[response(metadata(abstract)), response(error={"code": "no_pdf_attachment", "message": "No PDF"}, code=1)]):
        e = ZoteroGateway().evidence(KEY)
    assert e["coverage"] == coverage
    assert e["pages"] == []
    assert e["total_pages"] is None


def test_scanned_marker_is_not_source_text():
    with patch("paper_roulette.zotero.subprocess.run", side_effect=[response(metadata()), response(read_data([(1, "*[No text layer on this page — it is a scanned image]*")], total=1))]):
        e = ZoteroGateway().evidence(KEY)
    assert e["coverage"] == "abstract"
    assert e["pages"][0]["text"] == ""
    assert any("扫描" in w for w in e["warnings"])


@pytest.mark.parametrize("code", ["permission_denied", "pdf_unreadable", "module_missing"])
def test_evidence_operational_failures_do_not_become_missing_pdf(code):
    with patch("paper_roulette.zotero.subprocess.run", side_effect=[response(metadata()), response(error={"code": code, "message": code}, code=1)]):
        with pytest.raises(IntegrationError, match=code):
            ZoteroGateway().evidence(KEY)


@pytest.mark.parametrize("bad", ["ABCD1234; whoami", "--help", "../ABCD1234", "ABCD1234\n", "a" * 8])
def test_key_injection_rejected_before_subprocess(bad):
    with patch("paper_roulette.zotero.subprocess.run") as run:
        with pytest.raises(IntegrationError):
            ZoteroGateway().paper(bad)
        run.assert_not_called()


def test_doi_write_only_explicit_and_idempotent():
    with patch("paper_roulette.zotero.subprocess.run", return_value=response({"text": "Added"})) as run:
        g = ZoteroGateway(cli="cli")
        result = g.import_doi("https://doi.org/10.1234/test;$(hello)")
        assert run.call_args.args[0] == ["cli", "--json", "add", "doi", "10.1234/test;$(hello)", "--if-exists", "skip"]
        assert run.call_args.kwargs["shell"] is False
        assert result["indexed"] is False
        assert run.call_count == 1


@pytest.mark.parametrize("doi", ["--help", "10.1234/x --all", "10.1234/x\n--help", "bad"])
def test_bad_doi_rejected(doi):
    with patch("paper_roulette.zotero.subprocess.run") as run:
        with pytest.raises(IntegrationError):
            ZoteroGateway().import_doi(doi)
        run.assert_not_called()


def test_cli_error_and_secret_redaction():
    with patch("paper_roulette.zotero.subprocess.run", return_value=response(error={"message": "402 key sk-SUPERSECRET123", "code": "quota"}, code=1)):
        with pytest.raises(IntegrationError) as caught:
            ZoteroGateway().paper(KEY)
    assert "402" in caught.value.message
    assert "SUPERSECRET" not in str(caught.value)


@pytest.mark.parametrize("failure", [subprocess.TimeoutExpired("cli", 1), FileNotFoundError("missing cli")])
def test_subprocess_failures_are_integration_errors(failure):
    with patch("paper_roulette.zotero.subprocess.run", side_effect=failure):
        with pytest.raises(IntegrationError):
            ZoteroGateway().items()


def test_invalid_json_not_empty_library():
    with patch("paper_roulette.zotero.subprocess.run", return_value=SimpleNamespace(stdout="not json", stderr="failure", returncode=1)):
        with pytest.raises(IntegrationError):
            ZoteroGateway().items()


def test_semantic_payload_preserves_query_without_shell_interpretation(tmp_path, monkeypatch):
    """The query text reaches the worker as data, never as shell syntax.

    The scoring now happens in two steps -- the item vectors and the query's
    own embedding -- and each is one JSON payload on stdin. The query must
    survive that unchanged, including the parts a shell would have acted on.
    """
    import base64

    import numpy as np

    # An isolated cache, so the test always goes to the worker.
    monkeypatch.setenv("PAPER_ROULETTE_DATA_DIR", str(tmp_path))

    vectors = base64.b64encode(np.asarray([[1.0, 0.0]], dtype=np.float32).tobytes()).decode()
    query_vector = base64.b64encode(np.asarray([[1.0, 0.0]], dtype=np.float32).tobytes()).decode()

    responses = [
        response({"count": 1, "items": [{"key": KEY}]}),
        response({"vectors": vectors, "vector_keys": [KEY], "dimensions": 2}),
        response({"query_vector": query_vector, "query_dimensions": 2}),
    ]
    with patch("paper_roulette.zotero.subprocess.run", side_effect=responses) as run:
        result = ZoteroGateway(tool_python="python").semantic(query="--help; $(whoami)", allowed_keys=[KEY])
        assert result["items"][0]["distance"] == pytest.approx(0.0, abs=1e-6)
        assert "whoami" not in " ".join(run.call_args.args[0])
        # The last call is the one that carries the query.
        payload = json.loads(run.call_args.kwargs["input"])
        assert payload["query"] == "--help; $(whoami)"
        assert payload["encode_query_only"] is True


def test_semantic_cross_library_keys_rejected():
    with patch.object(ZoteroGateway, "items", return_value=[{"key": KEY}]):
        with pytest.raises(IntegrationError, match="跨库"):
            ZoteroGateway().semantic(seed_key=KEY, allowed_keys=["ZZZZ1234"])


def test_item_vector_scoring_is_cosine_to_the_query():
    """Scoring is the cosine distance from the query to each paper's vector.

    The papers are represented by the mean of their chunk vectors, the same
    representation the library map uses, so the distance reported here and the
    position on the map describe one geometry.
    """
    pytest.importorskip("numpy")
    import numpy as np
    from paper_roulette.semantic_worker import score_item_vectors
    matrix = np.asarray([[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0]], dtype=np.float32)
    keys = ["AAAA1234", "BBBB1234", "CCCC1234"]
    scores = score_item_vectors(matrix, keys, [1.0, 0.0])
    assert scores["AAAA1234"] == pytest.approx(0.0, abs=1e-6)
    assert scores["BBBB1234"] == pytest.approx(1.0, abs=1e-6)
    assert scores["CCCC1234"] == pytest.approx(2.0, abs=1e-6)


def test_item_vector_scoring_rejects_a_mismatched_matrix():
    pytest.importorskip("numpy")
    import numpy as np
    from paper_roulette.semantic_worker import score_item_vectors
    with pytest.raises(Exception):
        score_item_vectors(np.zeros((2, 3), dtype=np.float32), ["AAAA1234"], [1.0, 0.0])
    with pytest.raises(Exception):
        score_item_vectors(np.zeros((2, 2), dtype=np.float32), ["AAAA1234"], [0.0, 0.0])
