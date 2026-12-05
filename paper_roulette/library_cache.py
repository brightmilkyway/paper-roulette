"""The library's item list, kept on disk between runs.

Listing the library starts a separate process and queries Zotero's SQLite. It
costs about three seconds whether it returns fifty rows or a thousand, so the
cost is in starting up rather than in the work. The list also only changes
when the user changes their library, which makes it worth keeping.

Whether the library changed is answered by the database file itself: its
modification time and size. That is a cheap check, and a real one — a stale
list is not merely slower, it is a list of the wrong papers, and random
selection would draw from papers the user has deleted.

If the database file cannot be located, the cache still works but falls back
to a time limit, and says so.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

SCHEMA = 1
DEFAULT_TTL = 180.0


def zotero_data_dir() -> Path | None:
    """Where Zotero keeps its database, if it can be found cheaply.

    Two sources, neither of which starts a process: an environment variable
    for the case where the guess is wrong, and the semantic index's own
    configuration, which sits next to the library it indexes.
    """
    explicit = os.environ.get("PAPER_ROULETTE_ZOTERO_DATA_DIR")
    if explicit:
        candidate = Path(explicit)
        return candidate if candidate.is_dir() else None
    config_path = Path(os.environ.get("PAPER_ROULETTE_SEMANTIC_CONFIG")
                       or Path.home() / ".config/zotero-mcp/config.json")
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    persist = (config.get("semantic_search") or {}).get("persist_directory")
    if not persist:
        return None
    # The index is written beside the library it was built from.
    parent = Path(persist).parent
    return parent if (parent / "zotero.sqlite").exists() else None


def library_fingerprint() -> str | None:
    """A fingerprint of the Zotero database, or None if it cannot be read."""
    base = zotero_data_dir()
    if base is None:
        return None
    for name in ("zotero.sqlite", "zotero.sqlite-wal"):
        path = base / name
        try:
            stat = path.stat()
        except OSError:
            continue
        # The write-ahead log matters as much as the database: Zotero appends
        # changes there before folding them back, so a changed log means a
        # changed library even while the database file itself is untouched.
        # Nanoseconds, not seconds: a library edit and a re-read can land in
        # the same second, and at one-second resolution that change is invisible.
        return "%s:%d:%d" % (name, stat.st_mtime_ns, stat.st_size)
    return None


class LibraryCache:
    """The item list on disk, keyed by which library it belongs to."""

    def __init__(self, path, *, ttl: float = DEFAULT_TTL):
        self.path = Path(path)
        self.ttl = float(ttl)
        #: Why the last write failed, if it did.
        self.last_error = ""

    def _key(self, scope: str) -> str:
        # The library identity has to be part of the file's identity: the
        # personal library and a group library must never share a list.
        return "v%d:%s" % (SCHEMA, scope)

    def get(self, scope: str, *, fingerprint: str | None = None, now: float | None = None):
        """The stored list, or None when there is nothing usable."""
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(payload, dict) or payload.get("key") != self._key(scope):
            return None
        items = payload.get("items")
        if not isinstance(items, list) or not items:
            return None
        stored = payload.get("fingerprint")
        if fingerprint and stored:
            # The database is readable on both sides, so a difference is a
            # decision rather than a guess.
            if stored != fingerprint:
                return None
        elif fingerprint and not stored:
            return None
        current = time.time() if now is None else now
        saved = payload.get("saved_at")
        if not isinstance(saved, (int, float)):
            return None
        if self.ttl and current - saved > self.ttl:
            return None
        return items

    def put(self, scope: str, items, *, fingerprint: str | None = None) -> None:
        """Store the list.

        Not being able to write is a performance problem rather than a
        failure, so the caller is not told. It is not silent either: the
        reason is kept, because a cache that never writes looks exactly like a
        cache that always misses, and that is hard to notice from outside.
        """
        if not items:
            return
        payload = {"key": self._key(scope), "saved_at": time.time(),
                   "fingerprint": fingerprint, "count": len(items), "items": list(items)}
        temporary = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # Text mode on purpose: json.dump needs a text file, and the
            # records carry Chinese titles. NamedTemporaryFile defaults to
            # binary, which is how this failed without saying so.
            temporary = tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", dir=str(self.path.parent),
                delete=False, suffix=".tmp", prefix=self.path.stem + "-")
            with temporary:
                json.dump(payload, temporary, ensure_ascii=False)
                temporary.flush()
                os.fsync(temporary.fileno())
            name = temporary.name
            temporary = None
            os.replace(name, self.path)
        except (OSError, ValueError, TypeError) as exc:
            self.last_error = "%s: %s" % (type(exc).__name__, str(exc)[:200])
            if temporary is not None:
                try:
                    temporary.close()
                except OSError:
                    pass
                try:
                    os.unlink(temporary.name)
                except (OSError, AttributeError):
                    pass
            return
        self.last_error = ""

    def clear(self) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass

    def describe(self) -> dict:
        """What the cache is doing, for the status panel."""
        return {"path": str(self.path), "ttl_seconds": self.ttl,
                "data_dir": str(zotero_data_dir() or ""),
                "fingerprint": library_fingerprint() or "",
                "writable": not self.last_error,
                "last_error": self.last_error}
