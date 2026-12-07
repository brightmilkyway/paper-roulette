"""Reading abstracts that the list commands do not return.

Zotero's own database holds the abstracts, and reading them from there costs
nothing: one read-only query returns every item in about eight milliseconds.
The list commands (`get recent`, `get collection-items`) do not include the
field, and asking for it one item at a time costs about two seconds each,
which would be twenty-five minutes for the whole library.

So this reads the database directly, read-only, and only ever through the
key the application already uses. It writes nothing: Zotero's database is
Zotero's, and the rule that governs this project is that every change to the
library goes through zotero-cli.

If the database cannot be found, this returns nothing and says so. The
caller falls back to titles and tags alone, which is what the application
had before, rather than failing.
"""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

#: Abstract lengths below this are treated as absent. A one-word abstract is
#: a formatting artefact rather than something to reason from.
MIN_ABSTRACT_LENGTH = 20

#: The fields worth reading in one pass. Everything else needs a join that
#: costs time and gives nothing this project uses.
_FIELDS = ("title", "abstractNote", "date", "DOI", "publicationTitle", "itemType")


def zotero_data_dir() -> Path | None:
    """Where Zotero keeps its database, if it can be found cheaply.

    Two sources, neither of which starts a process: an environment variable
    for the case where the guess is wrong, and the semantic index's own
    configuration, which sits next to the library it indexes.
    """
    explicit = os.environ.get("PAPER_ROULETTE_ZOTERO_DATA_DIR")
    if explicit:
        candidate = Path(explicit)
        return candidate if (candidate / "zotero.sqlite").exists() else None
    config_path = Path(os.environ.get("PAPER_ROULETTE_SEMANTIC_CONFIG")
                       or Path.home() / ".config/zotero-mcp/config.json")
    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    persist = (config.get("semantic_search") or {}).get("persist_directory")
    if not persist:
        return None
    parent = Path(persist).parent
    return parent if (parent / "zotero.sqlite").exists() else None


def _open_readable(db_path: Path):
    """A connection that works while Zotero is running.

    Zotero holds an exclusive lock in WAL mode, so a plain read-only
    connection is refused with "database is locked" — and the reader used
    to catch that and return nothing, which is why the abstracts were
    empty whenever Zotero was open.

    `immutable=1` skips the lock but ignores the WAL file, so when the
    WAL holds changes the database is copied with the WAL's contents
    included. This is the approach the CLI's own reader takes.
    """
    from .pdf_coverage import _open_readable as open_readable
    connection, _temporary = open_readable(db_path)
    if connection is None:
        raise sqlite3.OperationalError("database is locked")
    return connection


class AbstractReader:
    """Abstracts, read from Zotero's database without writing to it."""

    def __init__(self, data_dir=None):
        self.data_dir = Path(data_dir) if data_dir else zotero_data_dir()
        self.last_error = ""

    def available(self) -> bool:
        return self.data_dir is not None and (self.data_dir / "zotero.sqlite").exists()

    def read(self, keys=None) -> dict:
        """Abstracts by item key.

        `keys` narrows the result to the items the caller cares about; the
        query is the same either way, because SQLite reads the whole table
        in one pass regardless and the filtering happens in Python.
        """
        if not self.available():
            self.last_error = "找不到 Zotero 数据库。"
            return {}
        wanted = set(keys) if keys is not None else None
        try:
            connection = _open_readable(self.data_dir / "zotero.sqlite")
            connection.row_factory = sqlite3.Row
            try:
                rows = connection.execute(
                    "SELECT i.key AS key, f.fieldName AS field, v.value AS value "
                    "FROM items i "
                    "JOIN itemData id ON id.itemID = i.itemID "
                    "JOIN itemDataValues v ON v.valueID = id.valueID "
                    "JOIN fields f ON f.fieldID = id.fieldID "
                    "WHERE i.itemID NOT IN (SELECT itemID FROM deletedItems) "
                    "AND f.fieldName IN (%s)" % ",".join("?" * len(_FIELDS)),
                    _FIELDS).fetchall()
            finally:
                connection.close()
        except (sqlite3.Error, OSError) as exc:
            self.last_error = "%s: %s" % (type(exc).__name__, str(exc)[:160])
            return {}

        collected: dict[str, dict] = {}
        for row in rows:
            key = row["key"]
            if wanted is not None and key not in wanted:
                continue
            entry = collected.setdefault(key, {})
            # A field may appear more than once; the first non-empty wins.
            if not entry.get(row["field"]) and row["value"]:
                entry[row["field"]] = row["value"]
        self.last_error = ""

        result: dict[str, str] = {}
        for key, entry in collected.items():
            abstract = (entry.get("abstractNote") or "").strip()
            if len(abstract) >= MIN_ABSTRACT_LENGTH:
                result[key] = abstract
        return result

    def describe(self) -> dict:
        """What this reader can do, for the status panel."""
        return {"available": self.available(),
                "data_dir": str(self.data_dir or ""),
                "min_length": MIN_ABSTRACT_LENGTH,
                "last_error": self.last_error}
