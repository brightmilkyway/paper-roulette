"""The gateway's use of the library cache.

The point of the cache is that listing the library happens once, not once per
question, and not once per run of the application. These tests count the
calls rather than trusting the timings.
"""
import json

import pytest

from paper_roulette.zotero import ZoteroGateway


ROWS = [
    {"key": "AAAA0001", "itemType": "journalArticle", "title": "第一篇", "date": "2024",
     "creators": [{"type": "author", "firstName": "A", "lastName": "B"}], "tags": [], "collections": []},
    {"key": "BBBB0002", "itemType": "book", "title": "第二本", "date": "2022",
     "creators": [], "tags": [], "collections": []},
]


class CountingCLI:
    """A stand-in for zotero-cli that reports how often it was started."""

    def __init__(self, rows=None):
        self.rows = ROWS if rows is None else rows
        self.calls = 0

    def __call__(self, *args):
        self.calls += 1
        return {"count": len(self.rows), "items": self.rows}


@pytest.fixture
def gateway(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPER_ROULETTE_DATA_DIR", str(tmp_path))
    # No Zotero database to fingerprint, so the cache falls back to its time
    # limit; the tests below that care about invalidation set one explicitly.
    monkeypatch.setenv("PAPER_ROULETTE_ZOTERO_DATA_DIR", str(tmp_path / "absent"))
    monkeypatch.setenv("PAPER_ROULETTE_SEMANTIC_CONFIG", str(tmp_path / "absent.json"))
    built = ZoteroGateway(cli="zotero-cli")
    built.fake = CountingCLI()
    monkeypatch.setattr(built, "_cli", built.fake)
    return built


def test_the_library_is_listed_once_and_then_reused(gateway):
    assert len(gateway.items()) == 2
    assert gateway.fake.calls == 1
    for _ in range(5):
        assert len(gateway.items()) == 2
    assert gateway.fake.calls == 1


def test_the_cache_survives_a_restart_of_the_application(tmp_path, monkeypatch):
    """A new gateway in the same directory reads the list from disk."""
    monkeypatch.setenv("PAPER_ROULETTE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PAPER_ROULETTE_ZOTERO_DATA_DIR", str(tmp_path / "absent"))
    monkeypatch.setenv("PAPER_ROULETTE_SEMANTIC_CONFIG", str(tmp_path / "absent.json"))

    first = ZoteroGateway(cli="zotero-cli")
    first.fake = CountingCLI()
    monkeypatch.setattr(first, "_cli", first.fake)
    first.items()
    assert first.fake.calls == 1

    second = ZoteroGateway(cli="zotero-cli")
    second.fake = CountingCLI()
    monkeypatch.setattr(second, "_cli", second.fake)
    items = second.items()
    assert len(items) == 2
    assert second.fake.calls == 0, "a restart re-listed the library"


def test_refresh_re_lists_the_library(gateway):
    gateway.items()
    gateway.items(refresh=True)
    assert gateway.fake.calls == 2


def test_a_second_library_gets_its_own_list(tmp_path, monkeypatch):
    """A group library must never be handed the personal library's papers."""
    monkeypatch.setenv("PAPER_ROULETTE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PAPER_ROULETTE_ZOTERO_DATA_DIR", str(tmp_path / "absent"))
    monkeypatch.setenv("PAPER_ROULETTE_SEMANTIC_CONFIG", str(tmp_path / "absent.json"))

    personal = ZoteroGateway(cli="zotero-cli")
    personal.fake = CountingCLI()
    monkeypatch.setattr(personal, "_cli", personal.fake)
    personal.items()

    group = ZoteroGateway(cli="zotero-cli", library={"type": "group", "id": 1234})
    group.fake = CountingCLI(rows=[ROWS[0]])
    monkeypatch.setattr(group, "_cli", group.fake)
    assert len(group.items()) == 1
    assert group.fake.calls == 1, "the group library was served the personal list"


def test_a_changed_library_database_makes_the_cache_stale(tmp_path, monkeypatch):
    """The fingerprint is the invalidation signal, so a change must be seen."""
    monkeypatch.setenv("PAPER_ROULETTE_DATA_DIR", str(tmp_path))
    database = tmp_path / "zotero-data"
    database.mkdir()
    (database / "zotero.sqlite").write_bytes(b"x" * 10)
    monkeypatch.setenv("PAPER_ROULETTE_ZOTERO_DATA_DIR", str(database))

    gateway = ZoteroGateway(cli="zotero-cli")
    gateway.fake = CountingCLI()
    monkeypatch.setattr(gateway, "_cli", gateway.fake)
    gateway.items()
    assert gateway.fake.calls == 1

    # A second gateway in the same state is served from disk.
    second = ZoteroGateway(cli="zotero-cli")
    second.fake = CountingCLI()
    monkeypatch.setattr(second, "_cli", second.fake)
    second.items()
    assert second.fake.calls == 0

    # The database changed, so the stored list no longer describes the library.
    (database / "zotero.sqlite").write_bytes(b"x" * 40)
    third = ZoteroGateway(cli="zotero-cli")
    third.fake = CountingCLI()
    monkeypatch.setattr(third, "_cli", third.fake)
    assert len(third.items()) == 2
    assert third.fake.calls == 1, "a changed database did not invalidate the cache"


def test_forgetting_the_library_forces_a_re_list(gateway):
    gateway.items()
    gateway.forget_library()
    gateway.items()
    assert gateway.fake.calls == 2


def test_the_status_reports_where_the_cache_lives(gateway):
    status = gateway.library_cache_status()
    assert status["path"].endswith("library-items.json")
    assert status["ttl_seconds"] > 0
    assert status["writable"] is True


def test_the_stored_list_is_the_normalized_shape(gateway):
    """What is stored is what the app uses, not the CLI's raw rows."""
    gateway.items()
    stored = json.loads((gateway._disk.path).read_text(encoding="utf-8"))
    assert stored["items"][0]["title"] == "第一篇"
    assert stored["items"][0]["authors"] == ["A B"]
    assert stored["items"][0]["year"] == 2024
