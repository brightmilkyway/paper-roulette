"""The library list kept on disk between runs.

Listing the library starts a separate process and queries Zotero's SQLite:
about three seconds whether it returns fifty rows or a thousand. The list only
changes when the user changes their library, so it is worth keeping — but a
stale list is not merely slower, it is a list of the wrong papers, and random
selection would draw from papers that are no longer there.
"""
import json

import pytest

from paper_roulette.library_cache import LibraryCache, library_fingerprint, zotero_data_dir


ITEMS = [
    {"key": "AAAA0001", "title": "乔伊斯《死者》中的嵌入式文本阐释", "year": 2024},
    {"key": "BBBB0002", "title": "A Book of Poetics", "year": 2022},
]


def test_a_round_trip_returns_the_same_items(tmp_path):
    cache = LibraryCache(tmp_path / "library-items.json")
    cache.put("user/0", ITEMS, fingerprint="fp-1")
    assert cache.get("user/0", fingerprint="fp-1") == ITEMS


def test_chinese_titles_survive_the_round_trip(tmp_path):
    """The file has to be written as text, not as bytes.

    NamedTemporaryFile opens in binary mode by default and json.dump insists
    on a text file. That failure was swallowed, so the cache never wrote
    anything and looked exactly like a cache that always missed.
    """
    cache = LibraryCache(tmp_path / "library-items.json")
    cache.put("user/0", ITEMS, fingerprint="fp-1")
    assert (tmp_path / "library-items.json").exists()
    stored = json.loads((tmp_path / "library-items.json").read_text(encoding="utf-8"))
    assert stored["items"][0]["title"] == "乔伊斯《死者》中的嵌入式文本阐释"
    assert cache.last_error == "", cache.last_error
    assert cache.get("user/0", fingerprint="fp-1")[0]["title"] == "乔伊斯《死者》中的嵌入式文本阐释"


def test_another_library_is_never_served_this_library_s_list(tmp_path):
    """The library identity is part of the file's identity.

    The personal library and a group library must not share a list; drawing
    from the wrong library would offer papers that are not there.
    """
    cache = LibraryCache(tmp_path / "library-items.json")
    cache.put("user/0", ITEMS, fingerprint="fp-1")
    assert cache.get("group/1234", fingerprint="fp-1") is None
    assert cache.get("user/1", fingerprint="fp-1") is None


def test_a_changed_library_makes_the_cache_a_miss(tmp_path):
    cache = LibraryCache(tmp_path / "library-items.json")
    cache.put("user/0", ITEMS, fingerprint="fp-1")
    assert cache.get("user/0", fingerprint="fp-2") is None


def test_a_missing_fingerprint_on_either_side_is_a_miss(tmp_path):
    """Half a fingerprint cannot prove anything, so it proves nothing."""
    cache = LibraryCache(tmp_path / "library-items.json")
    cache.put("user/0", ITEMS, fingerprint=None)
    assert cache.get("user/0", fingerprint="fp-1") is None
    cache.put("user/0", ITEMS, fingerprint="fp-1")
    # Reading without a fingerprint is allowed: it falls back to the time limit.
    assert cache.get("user/0") == ITEMS


def test_the_list_expires(tmp_path):
    cache = LibraryCache(tmp_path / "library-items.json", ttl=60)
    cache.put("user/0", ITEMS, fingerprint="fp-1")
    assert cache.get("user/0", fingerprint="fp-1", now=1_000_000_000) is not None
    later = json.loads((tmp_path / "library-items.json").read_text(encoding="utf-8"))
    assert cache.get("user/0", fingerprint="fp-1", now=later["saved_at"] + 61) is None


def test_an_empty_list_is_not_stored(tmp_path):
    """A cache of nothing would be read back as "this library is empty"."""
    cache = LibraryCache(tmp_path / "library-items.json")
    cache.put("user/0", [], fingerprint="fp-1")
    assert not (tmp_path / "library-items.json").exists()
    assert cache.get("user/0", fingerprint="fp-1") is None


def test_a_damaged_file_is_a_miss_not_a_crash(tmp_path):
    cache = LibraryCache(tmp_path / "library-items.json")
    target = tmp_path / "library-items.json"
    for content in (b"not json", b"[]", b'{"key":"v1:user/0"}', b'{"key":"v1:user/0","items":"nope"}',
                    b'{"key":"v1:user/0","items":[],"saved_at":1}'):
        target.write_bytes(content)
        assert cache.get("user/0", fingerprint="fp-1") is None


def test_a_file_from_an_older_schema_is_a_miss(tmp_path):
    """Bumping the schema has to invalidate, or old shapes get read as new."""
    import paper_roulette.library_cache as module
    cache = LibraryCache(tmp_path / "library-items.json")
    cache.put("user/0", ITEMS, fingerprint="fp-1")
    original = module.SCHEMA
    try:
        module.SCHEMA = original + 1
        assert cache.get("user/0", fingerprint="fp-1") is None
    finally:
        module.SCHEMA = original


def test_clear_removes_the_file(tmp_path):
    cache = LibraryCache(tmp_path / "library-items.json")
    cache.put("user/0", ITEMS, fingerprint="fp-1")
    cache.clear()
    assert not (tmp_path / "library-items.json").exists()
    assert cache.get("user/0", fingerprint="fp-1") is None


def test_the_file_is_written_where_it_was_told(tmp_path):
    """Not in the system temporary directory: those get swept."""
    nested = tmp_path / "nested"
    cache = LibraryCache(nested / "library-items.json")
    cache.put("user/0", ITEMS, fingerprint="fp-1")
    written = list(nested.iterdir())
    assert written, "nothing was written"
    assert all(path.parent == nested for path in written)
    # And no leftover temporary file beside the result.
    assert [path.name for path in written] == ["library-items.json"]


def test_a_failed_write_is_recorded_rather_than_swallowed(tmp_path):
    cache = LibraryCache(tmp_path / "library-items.json")
    # A directory where the file should go: the write cannot succeed.
    (tmp_path / "library-items.json").mkdir()
    cache.put("user/0", ITEMS, fingerprint="fp-1")
    assert cache.last_error, "a failed write was not recorded"
    assert cache.describe()["writable"] is False


def test_no_network_traffic():
    import paper_roulette.library_cache as module
    text = open(module.__file__, encoding="utf-8").read()
    for forbidden in ("httpx", "requests", "urllib", "socket"):
        assert forbidden not in text


def test_the_fingerprint_is_cheap_and_reads_the_database_file(tmp_path, monkeypatch):
    """The invalidation signal must not start a process."""
    monkeypatch.setenv("PAPER_ROULETTE_ZOTERO_DATA_DIR", str(tmp_path))
    (tmp_path / "zotero.sqlite").write_bytes(b"x" * 10)
    first = library_fingerprint()
    assert first and first.startswith("zotero.sqlite:")
    (tmp_path / "zotero.sqlite").write_bytes(b"x" * 20)
    assert library_fingerprint() != first


def test_the_fingerprint_is_absent_when_the_directory_is_unknown(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPER_ROULETTE_ZOTERO_DATA_DIR", str(tmp_path / "nothing-here"))
    monkeypatch.setenv("PAPER_ROULETTE_SEMANTIC_CONFIG", str(tmp_path / "no-config.json"))
    assert zotero_data_dir() is None
    assert library_fingerprint() is None


def test_the_data_directory_can_be_found_from_the_index_configuration(tmp_path, monkeypatch):
    """The index is written beside the library it was built from."""
    monkeypatch.delenv("PAPER_ROULETTE_ZOTERO_DATA_DIR", raising=False)
    data = tmp_path / "zotero-data"
    (data / "chroma_db").mkdir(parents=True)
    (data / "zotero.sqlite").write_bytes(b"x")
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"semantic_search": {"persist_directory": str(data / "chroma_db")}}),
                      encoding="utf-8")
    monkeypatch.setenv("PAPER_ROULETTE_SEMANTIC_CONFIG", str(config))
    assert zotero_data_dir() == data
