"""Keep the on-disk caches out of the directory the application uses.

Both the library list and the item vectors are cached on disk, and both
default to the repository's runtime-data directory. Without this, a test can
read what an earlier test — or a run of the application — left behind. The
symptom is a test that expects the gateway to fail while a cached success sits
on disk, which is how this was noticed: eight tests that assert an error went
from passing to "DID NOT RAISE".

The environment also points the Zotero database lookup at a path that does not
exist, so no test depends on the machine's real library for a cache decision.
"""
import pytest


@pytest.fixture(autouse=True)
def isolated_caches(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPER_ROULETTE_DATA_DIR", str(tmp_path / "runtime-data"))
    monkeypatch.setenv("PAPER_ROULETTE_ZOTERO_DATA_DIR", str(tmp_path / "no-zotero-here"))
    monkeypatch.setenv("PAPER_ROULETTE_SEMANTIC_CONFIG", str(tmp_path / "no-config.json"))
    yield
