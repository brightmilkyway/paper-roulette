"""Keep the on-disk caches out of the directory the application uses.

Both the library list and the item vectors are cached on disk, and both
default to the repository's runtime-data directory. Without this, a test can
read what an earlier test — or a run of the application — left behind. The
symptom is a test that expects the gateway to fail while a cached success sits
on disk, which is how this was noticed: eight tests that assert an error went
from passing to "DID NOT RAISE".

The environment also points the Zotero database lookup at a path that does not
exist, so no test depends on the machine's real library for a cache decision.

The home directory is redirected as well: a test that reads the developer's
real ``~/.dsh`` credentials can pass on their machine and fail on a clean one.
"""
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_caches(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPER_ROULETTE_DATA_DIR", str(tmp_path / "runtime-data"))
    monkeypatch.setenv("PAPER_ROULETTE_ZOTERO_DATA_DIR", str(tmp_path / "no-zotero-here"))
    monkeypatch.setenv("PAPER_ROULETTE_SEMANTIC_CONFIG", str(tmp_path / "no-config.json"))
    yield


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """No test may read the machine's real home directory.

    Several modules look in ``~`` for configuration: the AI settings resolve a
    DeepSeek Harness profile at ``~/.dsh``, the vector source and the item
    vectors read ``~/.config/zotero-mcp/config.json``, and the Zotero gateway
    looks for its CLI under the user's AppData.

    Two ways that hurts. A test can pass on a developer's machine and fail on
    a clean one, because the code found configuration that only exists there —
    which is exactly what happened to `test_structure.py`: it hands the
    analyzer an empty environment, the analyzer fell back to the developer's
    own provider profile, and four of its tests failed in CI while passing
    locally. And a test can quietly use a real API key instead of the mock.

    ``Path.home`` is pointed at the test's own directory, so anything that
    looks for configuration there finds nothing unless the test put it there.
    """
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    # `expanduser` is a separate path to the same place and does not consult
    # `Path.home`, so it is redirected too.
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    yield home
