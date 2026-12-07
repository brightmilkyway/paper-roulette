"""What each paper has: a PDF, and whether that PDF has readable text.

The capability check used to report `fulltext: False` for everything,
because nothing ever filled the field in. A reader looking at that would
conclude the library has no full texts, when in fact most of it does.

So the field says one of three things:

* **available** — there is a PDF attachment.
* **unavailable** — there is no PDF, and that is a fact about the library.
* **unknown** — it was not checked, which is different from "there is
  none" and must not be shown as "none".

The check is cheap: Zotero's database records which items have a PDF
attachment. Reading the files themselves would cost far more and would
answer a different question — whether the text layer is usable, which is a
separate matter and is reported separately when it comes up.

Reading Zotero's database while Zotero is running needs care. Zotero holds
an exclusive lock in WAL mode, so a plain read-only connection is refused.
`immutable=1` skips the lock but also skips the WAL file, so the copy has
to be made with the WAL's contents included — which is what the CLI's own
reader does, and the approach here follows it.
"""
from __future__ import annotations

import shutil
import sqlite3
import tempfile
from pathlib import Path

#: The three states a paper's full text can be in.
AVAILABLE = 'available'
UNAVAILABLE = 'unavailable'
UNKNOWN = 'unknown'


def _find_data_dir(explicit: str = '') -> Path | None:
    """Where Zotero keeps its database."""
    if explicit:
        candidate = Path(explicit)
        return candidate if (candidate / 'zotero.sqlite').exists() else None
    import os
    root = os.environ.get('PAPER_ROULETTE_ZOTERO_DATA_DIR')
    if root:
        candidate = Path(root)
        return candidate if (candidate / 'zotero.sqlite').exists() else None
    config = Path(os.environ.get('PAPER_ROULETTE_SEMANTIC_CONFIG')
                  or Path.home() / '.config' / 'zotero-mcp' / 'config.json')
    try:
        import yaml
        data = yaml.safe_load(config.read_text(encoding='utf-8')) or {}
        persist = (data.get('semantic_search') or {}).get('persist_directory')
        if persist:
            candidate = Path(persist)
            for parent in [candidate] + list(candidate.parents):
                if (parent / 'zotero.sqlite').exists():
                    return parent
    except Exception:
        pass
    home = Path.home() / 'Zotero'
    if (home / 'zotero.sqlite').exists():
        return home
    return None


def _open_readable(db_path: Path):
    """A connection that works while Zotero is running.

    Zotero holds an exclusive lock in WAL mode, so a plain read-only
    connection is refused with "database is locked". `immutable=1` skips
    the lock but also ignores the WAL file, so when the WAL holds changes
    the copy has to be made with the WAL's contents folded in.
    """
    wal = db_path.with_name(db_path.name + '-wal')
    try:
        has_wal_data = wal.exists() and wal.stat().st_size > 0
    except OSError:
        has_wal_data = False

    if not has_wal_data:
        uri = 'file:%s?immutable=1' % str(db_path).replace('\\', '/')
        try:
            connection = sqlite3.connect(uri, uri=True)
            connection.execute('SELECT COUNT(*) FROM items').fetchone()
            return connection, None
        except sqlite3.Error:
            pass

    # The WAL holds changes: make a copy that includes them.
    directory = Path(tempfile.mkdtemp(prefix='zotero-pdf-'))
    copy = directory / 'zotero.sqlite'
    try:
        shutil.copy2(db_path, copy)
        for suffix in ('-wal', '-shm'):
            side = db_path.with_name(db_path.name + suffix)
            if side.exists():
                shutil.copy2(side, copy.with_name(copy.name + suffix))
        connection = sqlite3.connect('file:%s?immutable=1' % str(copy).replace('\\', '/'), uri=True)
        connection.execute('SELECT COUNT(*) FROM items').fetchone()
        return connection, directory
    except (sqlite3.Error, OSError):
        shutil.rmtree(directory, ignore_errors=True)
        return None, None


class PdfCoverage:
    """Which items have a PDF attachment.

    One pass over Zotero's database for the whole library. Asking per item
    would be one process per item — several minutes for a library this
    size.
    """

    def __init__(self, data_dir: str = ''):
        self.data_dir = _find_data_dir(data_dir)
        self.last_error = ''

    def available(self) -> bool:
        return self.data_dir is not None and (self.data_dir / 'zotero.sqlite').exists()

    def read(self) -> dict:
        """{item_key: state} for every top-level item.

        A key with a PDF is `available`; one without is `unavailable`.
        Items that are not in the library at all are absent, so the caller
        can tell "no PDF" from "not in the library".
        """
        if not self.available():
            self.last_error = '找不到 Zotero 数据库。'
            return {}
        connection, temporary = _open_readable(self.data_dir / 'zotero.sqlite')
        if connection is None:
            self.last_error = '读不到 Zotero 数据库（可能被占用或无权限）。'
            return {}
        try:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                'SELECT parent.key AS key, ia.contentType AS contentType '
                'FROM itemAttachments ia '
                'JOIN items parent ON parent.itemID = ia.parentItemID '
                'JOIN items child ON child.itemID = ia.itemID '
                'JOIN itemTypes it ON it.itemTypeID = child.itemTypeID '
                'WHERE it.typeName = ? AND ia.parentItemID IS NOT NULL '
                'AND parent.itemID NOT IN (SELECT itemID FROM deletedItems)',
                ('attachment',)).fetchall()
        except sqlite3.Error as exc:
            self.last_error = '读取附件记录失败：%s' % str(exc)[:160]
            return {}
        finally:
            try:
                connection.close()
            except sqlite3.Error:
                pass
            if temporary:
                shutil.rmtree(temporary, ignore_errors=True)

        states: dict[str, str] = {}
        for row in rows:
            content = str(row['contentType'] or '')
            key = str(row['key'] or '')
            if not key:
                continue
            if content == 'application/pdf':
                states[key] = AVAILABLE
            elif states.get(key) != AVAILABLE:
                # Another file type is not a PDF, but it is a file.
                states[key] = UNAVAILABLE
        return states

    def states_for(self, keys) -> dict:
        """The state of each requested key.

        A key not in the library is `unknown`, not `unavailable`: "not
        checked" and "checked, there is none" are different answers.
        """
        known = self.read()
        out = {}
        for key in keys:
            out[key] = known.get(str(key), UNKNOWN)
        return out
