"""Exploration state only. Zotero remains the bibliographic source of truth."""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


def now():
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript('''
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, paper_key TEXT, kind TEXT, created TEXT, payload TEXT);
            CREATE TABLE IF NOT EXISTS feedback(paper_key TEXT PRIMARY KEY, favorite INTEGER DEFAULT 0, read INTEGER DEFAULT 0, note TEXT DEFAULT '', updated TEXT);
            CREATE TABLE IF NOT EXISTS topics(id TEXT PRIMARY KEY, name TEXT, paper_keys TEXT, updated TEXT);
            CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, kind TEXT, paper_keys TEXT, result TEXT, created TEXT, snapshot TEXT, corpus_id TEXT);
            CREATE TABLE IF NOT EXISTS cache(id TEXT PRIMARY KEY, result TEXT, created TEXT);
            CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, kind TEXT, status TEXT, progress TEXT, result TEXT, error TEXT, created TEXT, updated TEXT);
            CREATE TABLE IF NOT EXISTS subscriptions(id TEXT PRIMARY KEY, name TEXT, url TEXT, issn TEXT, created TEXT);
            CREATE TABLE IF NOT EXISTS picks(id TEXT PRIMARY KEY, external_id TEXT, title TEXT, journal TEXT, doi TEXT, date TEXT, source TEXT, url TEXT, abstract TEXT, kept INTEGER DEFAULT 0, zotero_key TEXT, created TEXT);
            CREATE TABLE IF NOT EXISTS bridges(id TEXT PRIMARY KEY, title TEXT, hypothesis TEXT, source_domain TEXT, target_domain TEXT,
                                               source_keys TEXT, target_keys TEXT, mappings TEXT, status TEXT, notes TEXT, session_id TEXT, created TEXT, updated TEXT);
            CREATE TABLE IF NOT EXISTS bridge_sessions(id TEXT PRIMARY KEY, title TEXT, seeds TEXT, corpus_ids TEXT,
            nodes TEXT, edges TEXT, branches TEXT, suggestions TEXT,
            annotations TEXT, evidence TEXT, created TEXT, updated TEXT);
            CREATE TABLE IF NOT EXISTS bridge_suggestions(id TEXT PRIMARY KEY, session_id TEXT, kind TEXT, title TEXT,
            detail TEXT, evidence_status TEXT, transformation TEXT,
            source_refs TEXT, target_refs TEXT, verdict TEXT,
            notes TEXT, status_source TEXT, status_note TEXT,
            challenge_outcome TEXT, challenge_summary TEXT, challenged INTEGER,
            created TEXT, updated TEXT);
            CREATE TABLE IF NOT EXISTS bridge_findings(id TEXT PRIMARY KEY, suggestion_id TEXT, session_id TEXT,
            kind TEXT, title TEXT, detail TEXT, quotes TEXT, established INTEGER,
            boundary TEXT, source_refs TEXT, created TEXT, updated TEXT);
            CREATE TABLE IF NOT EXISTS corpora(id TEXT PRIMARY KEY, name TEXT, description TEXT, membership_mode TEXT,
                                               sources TEXT, filters TEXT, operations TEXT,
                                               corpus_version INTEGER, corpus_fingerprint TEXT,
                                               warnings TEXT, complete INTEGER,
                                               manual_keys TEXT,
                                               created TEXT, updated TEXT);
            CREATE TABLE IF NOT EXISTS corpus_items(corpus_id TEXT, work_id TEXT, zotero_key TEXT, doi TEXT,
                                                   title TEXT, provenance TEXT, availability TEXT, aliases TEXT,
                                                   PRIMARY KEY(corpus_id, work_id));
            ''')
            db.execute("UPDATE jobs SET status='interrupted',error='应用已重启，请重新运行任务。' WHERE status IN ('queued','running')")
            # Older databases have no snapshot column. Adding one is safe:
            # the old rows keep working, they just have no snapshot.
            for table, column, definition in (('bridge_suggestions', 'challenge_outcome', 'TEXT'),
                                              ('bridge_suggestions', 'challenge_summary', 'TEXT'),
                                              ('bridge_suggestions', 'challenged', 'INTEGER'),
                                              ('corpora', 'warnings', 'TEXT'),
                                              ('corpora', 'complete', 'INTEGER'),
                                              ('corpus_items', 'aliases', 'TEXT'),
                                              ('bridges', 'session_id', 'TEXT'),
                                              ('bridge_suggestions', 'status_source', 'TEXT'),
                                              ('bridge_suggestions', 'status_note', 'TEXT'),
                                              ('reports', 'snapshot', 'TEXT'),
                                              ('reports', 'corpus_id', 'TEXT'),
                                              ('reports', 'zotero_notes', 'TEXT')):
                columns = {row['name'] for row in db.execute('PRAGMA table_info(%s)' % table)}
                if column not in columns:
                    db.execute('ALTER TABLE %s ADD COLUMN %s %s' % (table, column, definition))
            # The refresh history of a corpus. A corpus whose members change
            # silently is the thing this makes visible.
            db.execute('CREATE TABLE IF NOT EXISTS corpus_versions('
                       'corpus_id TEXT, version INTEGER, fingerprint TEXT, '
                       'previous_fingerprint TEXT, created TEXT, '
                       'PRIMARY KEY(corpus_id, version))')
            columns = {row['name'] for row in db.execute('PRAGMA table_info(corpora)')}
            if 'manual_keys' not in columns:
                db.execute('ALTER TABLE corpora ADD COLUMN manual_keys TEXT')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        finally:
            db.close()

    def event(self, key, kind, payload=None):
        with self.db() as db:
            db.execute('INSERT INTO events(paper_key,kind,created,payload) VALUES (?,?,?,?)', (key, kind, now(), json.dumps(payload or {}, ensure_ascii=False)))

    def history(self, limit=200):
        with self.db() as db:
            return [dict(x) | {'payload': json.loads(x['payload'])} for x in db.execute('SELECT * FROM events ORDER BY id DESC LIMIT ?', (limit,))]

    def last_seen(self):
        with self.db() as db:
            return {x['paper_key']: x['last'] for x in db.execute("SELECT paper_key,MAX(created) AS last FROM events WHERE kind IN ('draw','visit') GROUP BY paper_key")}

    def feedback(self, key=None):
        with self.db() as db:
            if key:
                row = db.execute('SELECT * FROM feedback WHERE paper_key=?', (key,)).fetchone()
                return dict(row) if row else {'paper_key': key, 'favorite': 0, 'read': 0, 'note': ''}
            return [dict(x) for x in db.execute('SELECT * FROM feedback ORDER BY updated DESC')]

    def save_feedback(self, key, changes):
        value = self.feedback(key)
        value.update({k: v for k, v in changes.items() if k in ('favorite', 'read', 'note')})
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO feedback VALUES (?,?,?,?,?)', (key, int(bool(value['favorite'])), int(bool(value['read'])), value['note'], now()))
        return self.feedback(key)

    def topics(self):
        with self.db() as db:
            return [dict(x) | {'paper_keys': json.loads(x['paper_keys'])} for x in db.execute('SELECT * FROM topics ORDER BY updated DESC')]

    def save_topic(self, name, keys, topic_id=None):
        topic_id = topic_id or uuid.uuid4().hex
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO topics VALUES (?,?,?,?)', (topic_id, name, json.dumps(list(dict.fromkeys(keys))), now()))
        return {'id': topic_id, 'name': name, 'paper_keys': keys}

    def report(self, kind, keys, result, snapshot=None, corpus_id=''):
        """Save a report together with the material it was made from.

        The snapshot is what makes the report answerable later: it says
        which papers were in it, not only how many.
        """
        report_id = uuid.uuid4().hex
        with self.db() as db:
            db.execute('INSERT INTO reports(id,kind,paper_keys,result,created,snapshot,corpus_id) '
                       'VALUES (?,?,?,?,?,?,?)',
                       (report_id, kind, json.dumps(keys),
                        json.dumps(result, ensure_ascii=False), now(),
                        json.dumps(snapshot, ensure_ascii=False) if snapshot else '',
                        str(corpus_id or '')))
        return report_id

    def report_notes(self, report_id):
        """Which Zotero notes this report was written to, if any.

        A dict: `child` for a single-paper note, `standalone` for a
        multi-paper one, and `pointers` mapping a paper key to its note.
        Empty when the report has never been attached.
        """
        with self.db() as db:
            row = db.execute('SELECT zotero_notes FROM reports WHERE id=?',
                             (report_id,)).fetchone()
        if not row or not row['zotero_notes']:
            return {}
        try:
            stored = json.loads(row['zotero_notes'])
        except (ValueError, TypeError):
            return {}
        return stored if isinstance(stored, dict) else {}

    def save_report_notes(self, report_id, notes):
        """Record the notes a report lives in, replacing what was there."""
        with self.db() as db:
            db.execute('UPDATE reports SET zotero_notes=? WHERE id=?',
                       (json.dumps(notes or {}, ensure_ascii=False), report_id))
        return notes or {}

    def report_by_marker(self):
        """Reports that have been attached, as {report_id: notes}.

        The tool only needs its own records here; finding a note whose key
        was lost is done by searching Zotero for the marker.
        """
        with self.db() as db:
            rows = db.execute('SELECT id, zotero_notes FROM reports '
                              'WHERE zotero_notes IS NOT NULL AND zotero_notes != ""').fetchall()
        out = {}
        for row in rows:
            try:
                out[row['id']] = json.loads(row['zotero_notes'])
            except (ValueError, TypeError):
                continue
        return out

    def reports(self, report_id=None):
        with self.db() as db:
            if report_id:
                row = db.execute('SELECT * FROM reports WHERE id=?', (report_id,)).fetchone()
                if not row:
                    return None
                data = dict(row)
                data['result'] = json.loads(row['result'])
                data['paper_keys'] = json.loads(row['paper_keys'])
                try:
                    data['snapshot'] = json.loads(row['snapshot']) if row['snapshot'] else {}
                except (ValueError, IndexError):
                    data['snapshot'] = {}
                try:
                    data['zotero_notes'] = json.loads(row['zotero_notes']) if row['zotero_notes'] else {}
                except (ValueError, IndexError):
                    data['zotero_notes'] = {}
                return data
            rows = db.execute('SELECT id,kind,paper_keys,created,snapshot,corpus_id,zotero_notes '
                              'FROM reports ORDER BY created DESC LIMIT 200').fetchall()
        out = []
        for row in rows:
            data = dict(row)
            data['paper_keys'] = json.loads(row['paper_keys'])
            try:
                data['snapshot'] = json.loads(row['snapshot']) if row['snapshot'] else {}
            except (ValueError, IndexError):
                data['snapshot'] = {}
            try:
                data['zotero_notes'] = json.loads(row['zotero_notes']) if row['zotero_notes'] else {}
            except (ValueError, IndexError):
                data['zotero_notes'] = {}
            out.append(data)
        return out

    def delete_event(self, event_id):
        with self.db() as db:
            cursor = db.execute('DELETE FROM events WHERE id=?', (event_id,))
        return cursor.rowcount > 0

    def clear_events(self, kinds=None):
        with self.db() as db:
            if kinds:
                marks = ','.join('?' * len(kinds))
                cursor = db.execute(f'DELETE FROM events WHERE kind IN ({marks})', tuple(kinds))
            else:
                cursor = db.execute('DELETE FROM events')
        return cursor.rowcount

    def delete_feedback(self, paper_key):
        with self.db() as db:
            cursor = db.execute('DELETE FROM feedback WHERE paper_key=?', (paper_key,))
        return cursor.rowcount > 0

    def delete_topic(self, topic_id):
        with self.db() as db:
            cursor = db.execute('DELETE FROM topics WHERE id=?', (topic_id,))
        return cursor.rowcount > 0

    def delete_report(self, report_id):
        with self.db() as db:
            cursor = db.execute('DELETE FROM reports WHERE id=?', (report_id,))
        return cursor.rowcount > 0

    def delete_job(self, job_id):
        with self.db() as db:
            cursor = db.execute('DELETE FROM jobs WHERE id=?', (job_id,))
        return cursor.rowcount > 0

    def cached(self, cache_id):
        with self.db() as db:
            row = db.execute('SELECT result FROM cache WHERE id=?', (cache_id,)).fetchone()
            return json.loads(row['result']) if row else None

    def cache(self, cache_id, result):
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?)', (cache_id, json.dumps(result, ensure_ascii=False), now()))

    def create_job(self, kind):
        job_id = uuid.uuid4().hex
        with self.db() as db:
            db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?)', (job_id, kind, 'queued', '', '{}', '', now(), now()))
        return job_id

    def job_update(self, job_id, **changes):
        allowed = {'status', 'progress', 'result', 'error'}
        values = {k: json.dumps(v, ensure_ascii=False) if k == 'result' else v for k, v in changes.items() if k in allowed}
        values['updated'] = now()
        with self.db() as db:
            db.execute('UPDATE jobs SET ' + ','.join(k + '=?' for k in values) + ' WHERE id=?', (*values.values(), job_id))

    def job(self, job_id):
        with self.db() as db:
            row = db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
            return dict(row) | {'result': json.loads(row['result'])} if row else None

    def jobs(self, limit=30):
        with self.db() as db:
            return [dict(x) for x in db.execute('SELECT id,kind,status,progress,error,created,updated FROM jobs ORDER BY created DESC LIMIT ?', (limit,))]

    def subscriptions(self):
        with self.db() as db:
            return [dict(x) for x in db.execute('SELECT * FROM subscriptions ORDER BY created DESC')]

    def save_pick(self, item, kept=1, zotero_key=''):
        """Remember a journal-feed entry the user chose to keep."""
        external_id = str(item.get('external_id') or '')[:120]
        if not external_id:
            raise ValueError('missing external_id')
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO picks VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', (
                external_id, external_id,
                str(item.get('title', ''))[:1000], str(item.get('journal', ''))[:300],
                str(item.get('doi', ''))[:300], str(item.get('date', ''))[:60],
                str(item.get('source', ''))[:60], str(item.get('url', ''))[:1000],
                str(item.get('abstract', ''))[:20000],
                int(bool(kept)), str(zotero_key or '')[:20], now()))
        return self.pick(external_id)

    def pick(self, external_id):
        with self.db() as db:
            row = db.execute('SELECT * FROM picks WHERE id=?', (external_id,)).fetchone()
            return dict(row) if row else None

    def picks(self):
        with self.db() as db:
            return [dict(x) for x in db.execute('SELECT * FROM picks ORDER BY created DESC')]

    def set_pick_zotero_key(self, external_id, zotero_key):
        with self.db() as db:
            db.execute('UPDATE picks SET zotero_key=? WHERE id=?', (zotero_key, external_id))

    def subscribe(self, name, url='', issn=''):
        sub_id = uuid.uuid4().hex
        with self.db() as db:
            db.execute('INSERT INTO subscriptions VALUES (?,?,?,?,?)', (sub_id, name, url, issn, now()))
        return {'id': sub_id, 'name': name, 'url': url, 'issn': issn}

    # --- Corpora: the research material a task runs on -----------------------
    #
    # A corpus holds references, not copies: Zotero stays the source of truth
    # and a paper deleted from Zotero disappears from the corpus rather than
    # lingering as a duplicate of itself.

    def save_corpus(self, data, members=None):
        """Create or update a corpus. Returns the stored row."""
        name = str(data.get('name') or '').strip()
        if not name:
            raise ValueError('研究集合需要名字。')
        corpus_id = str(data.get('corpus_id') or '') or uuid.uuid4().hex
        mode = str(data.get('membership_mode') or 'live')
        if mode not in ('live', 'snapshot'):
            raise ValueError('未知的成员模式：%s' % mode)
        row = (corpus_id, name[:300], str(data.get('description') or '')[:2000], mode,
               json.dumps(data.get('sources') or [], ensure_ascii=False),
               json.dumps(data.get('filters') or {}, ensure_ascii=False),
               json.dumps(data.get('operations') or [], ensure_ascii=False),
               int(data.get('corpus_version') or 1),
               str(data.get('corpus_fingerprint') or ''),
               json.dumps(data.get('manual_keys') or [], ensure_ascii=False),
               # What the sources could not see, and whether they saw
               # everything. A collection keeps the warning it was built
               # with.
               json.dumps(data.get('warnings') or [], ensure_ascii=False),
               1 if data.get('complete', True) else 0)
        #: Named, so that adding a column later does not break the insert.
        #: `created` and `updated` are set by this method and are not part
        #: of the row above, so they are added here.
        columns = ('id', 'name', 'description', 'membership_mode', 'sources', 'filters',
                   'operations', 'corpus_version', 'corpus_fingerprint', 'manual_keys',
                   'warnings', 'complete', 'created', 'updated')
        with self.db() as db:
            existing = db.execute('SELECT id FROM corpora WHERE id=?', (corpus_id,)).fetchone()
            if existing:
                db.execute('UPDATE corpora SET name=?,description=?,membership_mode=?,sources=?,filters=?,'
                           'operations=?,corpus_version=?,corpus_fingerprint=?,manual_keys=?,'
                           'warnings=?,complete=?,updated=? WHERE id=?',
                           row[1:] + (now(), corpus_id))
                if members is not None:
                    db.execute('DELETE FROM corpus_items WHERE corpus_id=?', (corpus_id,))
            else:
                db.execute('INSERT INTO corpora (%s) VALUES (%s)'
                           % (','.join(columns), ','.join('?' * len(columns))),
                           row + (now(), now()))
            if members is not None:
                for member in members:
                    # Named, so that adding a column later does not break
                    # the insert. The corpora table above does it the same
                    # way, because the same mistake was made there first.
                    db.execute('INSERT OR REPLACE INTO corpus_items'
                               '(corpus_id,work_id,zotero_key,doi,title,provenance,availability,aliases)'
                               ' VALUES (?,?,?,?,?,?,?,?)', (
                                   corpus_id, member.get('work_id'), member.get('zotero_key', ''),
                                   member.get('doi', ''), str(member.get('title') or '')[:1000],
                                   json.dumps(member.get('provenance') or [], ensure_ascii=False),
                                   json.dumps(member.get('availability') or {}, ensure_ascii=False),
                                   json.dumps(member.get('aliases') or [], ensure_ascii=False)))
        return self.corpus(corpus_id)

    def corpus(self, corpus_id):
        with self.db() as db:
            row = db.execute('SELECT * FROM corpora WHERE id=?', (corpus_id,)).fetchone()
            if not row:
                return None
            members = [dict(item) for item in db.execute(
                'SELECT work_id, zotero_key, doi, title, provenance, availability, aliases '
                'FROM corpus_items WHERE corpus_id=?', (corpus_id,))]
            for member in members:
                try:
                    member['aliases'] = json.loads(member.get('aliases') or '[]')
                except (ValueError, TypeError):
                    member['aliases'] = []
        data = dict(row)
        for field in ('sources', 'filters', 'operations', 'manual_keys', 'warnings'):
            try:
                data[field] = json.loads(data.get(field) or ('[]' if field != 'filters' else '{}'))
            except (ValueError, TypeError):
                data[field] = [] if field != 'filters' else {}
        data['complete'] = bool(data.get('complete', 1))
        # Each field has its own default, and the conditional belongs
        # outside the `or`: `a or '[]' if x else '{}'` parses as
        # `(a or '[]') if x else '{}'`, which made availability always come
        # back as an empty dict no matter what was stored.
        defaults = {'provenance': [], 'availability': {}}
        for member in members:
            for field, default in defaults.items():
                try:
                    member[field] = json.loads(member.get(field) or json.dumps(default))
                except (ValueError, TypeError):
                    member[field] = default
        data['members'] = members
        return data

    def corpora(self):
        with self.db() as db:
            rows = [dict(row) for row in db.execute(
                'SELECT id, name, description, membership_mode, corpus_version, corpus_fingerprint, '
                'created, updated FROM corpora ORDER BY updated DESC')]
        counts = {}
        with self.db() as db:
            for row in db.execute('SELECT corpus_id, COUNT(*) AS n FROM corpus_items GROUP BY corpus_id'):
                counts[row['corpus_id']] = row['n']
        for row in rows:
            row['member_count'] = counts.get(row['id'], 0)
        return rows

    def corpus_versions(self, corpus_id: str) -> list:
        """The refresh history of a corpus, newest first.

        Each entry says what changed: the version, the new and previous
        fingerprints, and when. A corpus whose members change silently is
        the thing this makes visible.
        """
        with self.db() as db:
            rows = db.execute('SELECT version, fingerprint, previous_fingerprint, created '
                              'FROM corpus_versions WHERE corpus_id=? ORDER BY version DESC',
                              (corpus_id,)).fetchall()
        return [dict(row) for row in rows]

    def record_corpus_version(self, corpus_id: str, version: int, fingerprint: str,
                              previous_fingerprint: str = '') -> None:
        """Note that a corpus's members changed."""
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO corpus_versions '
                       '(corpus_id, version, fingerprint, previous_fingerprint, created) '
                       'VALUES (?,?,?,?,?)',
                       (corpus_id, int(version), str(fingerprint),
                        str(previous_fingerprint or ''), now()))

    def sweep_temporary_corpora(self, keep: int = 20) -> int:
        """Remove unnamed corpora that nothing refers to.

        A temporary corpus has no name the user chose, and no report
        points at it. Named corpora and corpora a report used are left
        alone: those are the user's.

        The newest few are kept as well, so a corpus created a moment ago
        by a still-open page is not swept from under it.
        """
        with self.db() as db:
            rows = db.execute('SELECT id, name FROM corpora ORDER BY updated DESC').fetchall()
            referenced = set()
            for row in db.execute('SELECT corpus_id FROM reports WHERE corpus_id IS NOT NULL '
                                  'AND corpus_id != ""').fetchall():
                referenced.add(row['corpus_id'])
        removed = 0
        temporary = [row['id'] for row in rows
                     if not str(row['name'] or '').strip()
                     and row['id'] not in referenced]
        # Keep the newest ones regardless of name: they may be in use by a
        # page that has just been opened.
        for corpus_id in temporary[max(0, len(temporary) - keep):]:
            if self.delete_corpus(corpus_id):
                removed += 1
        return removed

    def delete_corpus(self, corpus_id):
        with self.db() as db:
            db.execute('DELETE FROM corpus_items WHERE corpus_id=?', (corpus_id,))
            cursor = db.execute('DELETE FROM corpora WHERE id=?', (corpus_id,))
        return cursor.rowcount > 0

    # --- Bridge Lab: cross-disciplinary transfer hypotheses -------------------
    #
    # A bridge is something the user writes themselves: "the method from A
    # might work on B, because ...". The store keeps it, with both sides'
    # papers and the mapping verdicts, so the hypothesis can be checked later
    # and can be refuted without disappearing.

    def save_bridge(self, data):
        """Create or update a bridge hypothesis. Returns the stored row."""
        title = str(data.get('title') or '').strip()
        hypothesis = str(data.get('hypothesis') or '').strip()
        if not title or not hypothesis:
            raise ValueError('跨界线索需要标题和假设陈述。')
        bridge_id = str(data.get('id') or '') or uuid.uuid4().hex
        with self.db() as db:
            existing = db.execute('SELECT id FROM bridges WHERE id=?', (bridge_id,)).fetchone()
            row = (bridge_id, title[:300], hypothesis[:4000],
                   str(data.get('source_domain') or '')[:300],
                   str(data.get('target_domain') or '')[:300],
                   json.dumps(list(data.get('source_keys') or [])[:40], ensure_ascii=False),
                   json.dumps(list(data.get('target_keys') or [])[:40], ensure_ascii=False),
                   json.dumps(data.get('mappings') or [], ensure_ascii=False),
                   str(data.get('status') or 'pending')[:40],
                   str(data.get('notes') or '')[:4000],
                   str(data.get('session_id') or '')[:64])
            if existing:
                db.execute('UPDATE bridges SET title=?,hypothesis=?,source_domain=?,target_domain=?,'
                           'source_keys=?,target_keys=?,mappings=?,status=?,notes=?,session_id=?,'
                           'updated=? WHERE id=?',
                           row[1:] + (now(), bridge_id))
            else:
                #: Named, so that adding a column later does not break the
                #: insert. `created` and `updated` are set here and are not
                #: part of the row above.
                db.execute('INSERT INTO bridges(id,title,hypothesis,source_domain,target_domain,'
                           'source_keys,target_keys,mappings,status,notes,session_id,created,updated) '
                           'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           row + (now(), now()))
        return self.bridge(bridge_id)

    # --- exploration sessions (ADR-011) -------------------------------------

    def save_session(self, data):
        """Create or update an exploration session. Returns the stored row."""
        session_id = str(data.get('id') or '') or uuid.uuid4().hex
        title = str(data.get('title') or '').strip() or '未命名探索'
        with self.db() as db:
            existing = db.execute('SELECT id FROM bridge_sessions WHERE id=?',
                                  (session_id,)).fetchone()
            row = (session_id, title[:300],
                   json.dumps(data.get('seeds') or [], ensure_ascii=False),
                   json.dumps(data.get('corpus_ids') or [], ensure_ascii=False),
                   json.dumps(data.get('nodes') or [], ensure_ascii=False),
                   json.dumps(data.get('edges') or [], ensure_ascii=False),
                   json.dumps(data.get('branches') or [], ensure_ascii=False),
                   json.dumps(data.get('suggestions') or [], ensure_ascii=False),
                   json.dumps(data.get('annotations') or [], ensure_ascii=False),
                   json.dumps(data.get('evidence') or [], ensure_ascii=False))
            if existing:
                db.execute('UPDATE bridge_sessions SET title=?,seeds=?,corpus_ids=?,nodes=?,edges=?,'
                           'branches=?,suggestions=?,annotations=?,evidence=?,updated=? WHERE id=?',
                           row[1:] + (now(), session_id))
            else:
                db.execute('INSERT INTO bridge_sessions(id,title,seeds,corpus_ids,nodes,edges,branches,'
                           'suggestions,annotations,evidence,created,updated) '
                           'VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                           row + (now(), now()))
        return self.session(session_id)

    def migrate_member_identities(self, doi_by_key=None):
        """Bring stored member identities up to the current scheme.

        The identities are recomputed from the paper's DOI where there is
        one, and from its Zotero key otherwise. A member whose identity is
        already current is left alone.

        Returns how many rows changed.
        """
        from .corpus import aliases_for, work_id_for
        lookup = dict(doi_by_key or {})
        changed = 0
        with self.db() as db:
            rows = db.execute('SELECT corpus_id, work_id, zotero_key, doi FROM corpus_items').fetchall()
            for row in rows:
                zotero_key = str(row['zotero_key'] or '')
                doi = str(row['doi'] or '') or str(lookup.get(zotero_key, '') or '')
                current = work_id_for(zotero_key=zotero_key, doi=doi)
                if not current or current == row['work_id']:
                    continue
                db.execute('UPDATE corpus_items SET work_id=?, doi=?, aliases=? '
                           'WHERE corpus_id=? AND work_id=?',
                           (current, doi, json.dumps(aliases_for(zotero_key=zotero_key, doi=doi),
                                                    ensure_ascii=False),
                            row['corpus_id'], row['work_id']))
                changed += 1
        return changed

    def session(self, session_id):
        with self.db() as db:
            row = db.execute('SELECT * FROM bridge_sessions WHERE id=?', (session_id,)).fetchone()
        return self._session_row(row) if row else None

    def sessions(self):
        with self.db() as db:
            rows = list(db.execute('SELECT * FROM bridge_sessions ORDER BY updated DESC'))
        return [self._session_row(row) for row in rows]

    @staticmethod
    def _session_row(row):
        data = dict(row)
        for field in ('seeds', 'corpus_ids', 'nodes', 'edges', 'branches',
                      'suggestions', 'annotations', 'evidence'):
            try:
                value = json.loads(data.get(field) or '[]')
            except ValueError:
                value = []
            data[field] = value if isinstance(value, list) else []
        return data

    def delete_session(self, session_id):
        with self.db() as db:
            db.execute('DELETE FROM bridge_suggestions WHERE session_id=?', (session_id,))
            db.execute('DELETE FROM bridge_sessions WHERE id=?', (session_id,))

    # --- the suggestions a session produced ----------------------------------

    def save_suggestion(self, data, only=None):
        """Create or update one suggestion. Returns the stored row.

        `only` names the fields to write. Without it the whole row is
        written, which is what a create wants. With it, the fields that
        are not named keep the values they had — so a caller that means
        to change one thing does not have to say everything else.
        """
        suggestion_id = str(data.get('id') or '') or uuid.uuid4().hex
        with self.db() as db:
            existing = db.execute('SELECT id FROM bridge_suggestions WHERE id=?',
                                  (suggestion_id,)).fetchone()
            if existing and only:
                stored = db.execute('SELECT * FROM bridge_suggestions WHERE id=?',
                                    (suggestion_id,)).fetchone()
                current = dict(stored)
                # The stored row holds the list fields as JSON strings.
                # They are turned back into lists before the row is written
                # again, or `json.dumps` encodes the string a second time
                # and the field comes back as text rather than a list —
                # which left a suggestion with no references at all.
                for field in ('source_refs', 'target_refs'):
                    try:
                        value = json.loads(current.get(field) or '[]')
                    except ValueError:
                        value = []
                    current[field] = value if isinstance(value, list) else []
                for field, value in data.items():
                    if field in ('id', 'only'):
                        continue
                    current[field] = value
                data = current
            # Read after the branch: a partial update does not carry a
            # session id, and taking it from before the branch wrote an
            # empty one — which took the suggestion out of its session's
            # own list while it was still reachable by id.
            session_id = str(data.get('session_id') or '')
            row = (suggestion_id, session_id,
                   str(data.get('kind') or '')[:80],
                   str(data.get('title') or '')[:600],
                   str(data.get('detail') or '')[:8000],
                   str(data.get('evidence_status') or '')[:40],
                   str(data.get('transformation') or '')[:80],
                   json.dumps(data.get('source_refs') or [], ensure_ascii=False),
                   json.dumps(data.get('target_refs') or [], ensure_ascii=False),
                   str(data.get('verdict') or '')[:80],
                   str(data.get('notes') or '')[:4000],
                   str(data.get('status_source') or '')[:40],
                   str(data.get('status_note') or '')[:400],
                   # The outcome of the challenge this suggestion was put
                   # through, and whether it has been through one.
                   str(data.get('challenge_outcome') or '')[:80],
                   str(data.get('challenge_summary') or '')[:4000],
                   1 if data.get('challenged') else 0)
            if existing:
                db.execute('UPDATE bridge_suggestions SET session_id=?,kind=?,title=?,detail=?,'
                           'evidence_status=?,transformation=?,source_refs=?,target_refs=?,verdict=?,'
                           'notes=?,status_source=?,status_note=?,challenge_outcome=?,challenge_summary=?,'
                           'challenged=?,updated=? WHERE id=?',
                           row[1:] + (now(), suggestion_id))
            else:
                db.execute('INSERT INTO bridge_suggestions(id,session_id,kind,title,detail,evidence_status,'
                           'transformation,source_refs,target_refs,verdict,notes,status_source,status_note,'
                           'challenge_outcome,challenge_summary,challenged,created,updated) '
                           'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           row + (now(), now()))
        return self.suggestion(suggestion_id)

    def suggestion(self, suggestion_id):
        with self.db() as db:
            row = db.execute('SELECT * FROM bridge_suggestions WHERE id=?',
                             (suggestion_id,)).fetchone()
        return self._suggestion_row(row) if row else None

    def suggestions(self, session_id=None):
        with self.db() as db:
            if session_id:
                rows = list(db.execute('SELECT * FROM bridge_suggestions WHERE session_id=? '
                                       'ORDER BY created DESC', (session_id,)))
            else:
                rows = list(db.execute('SELECT * FROM bridge_suggestions ORDER BY created DESC'))
        return [self._suggestion_row(row) for row in rows]

    @staticmethod
    def _suggestion_row(row):
        data = dict(row)
        for field in ('source_refs', 'target_refs'):
            try:
                value = json.loads(data.get(field) or '[]')
            except ValueError:
                value = []
            data[field] = value if isinstance(value, list) else []
        # The flag is a boolean. The column was added as TEXT, so it holds
        # '0' and '1' — and a non-empty string is true in the browser, so
        # every suggestion looked as if it had been challenged. The string
        # is read as the number it stands for: `bool('0')` is true.
        value = data.get('challenged')
        if isinstance(value, str):
            value = value.strip() not in ('', '0', 'false', 'False', 'no')
        data['challenged'] = bool(value)
        return data

    # --- the findings of a challenge ------------------------------------------

    def save_finding(self, data):
        """Create or update one finding. Returns the stored row."""
        finding_id = str(data.get('id') or '') or uuid.uuid4().hex
        with self.db() as db:
            existing = db.execute('SELECT id FROM bridge_findings WHERE id=?',
                                  (finding_id,)).fetchone()
            row = (finding_id,
                   str(data.get('suggestion_id') or ''),
                   str(data.get('session_id') or ''),
                   str(data.get('kind') or '')[:80],
                   str(data.get('title') or '')[:600],
                   str(data.get('detail') or '')[:8000],
                   json.dumps(data.get('quotes') or [], ensure_ascii=False),
                   1 if data.get('established') else 0,
                   str(data.get('boundary') or '')[:1000],
                   json.dumps(data.get('source_refs') or [], ensure_ascii=False))
            if existing:
                db.execute('UPDATE bridge_findings SET suggestion_id=?,session_id=?,kind=?,title=?,'
                           'detail=?,quotes=?,established=?,boundary=?,source_refs=?,updated=? WHERE id=?',
                           row[1:] + (now(), finding_id))
            else:
                db.execute('INSERT INTO bridge_findings(id,suggestion_id,session_id,kind,title,detail,'
                           'quotes,established,boundary,source_refs,created,updated) '
                           'VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                           row + (now(), now()))
        return self.finding(finding_id)

    def finding(self, finding_id):
        with self.db() as db:
            row = db.execute('SELECT * FROM bridge_findings WHERE id=?', (finding_id,)).fetchone()
        return self._finding_row(row) if row else None

    def findings(self, suggestion_id=None):
        with self.db() as db:
            if suggestion_id:
                rows = list(db.execute('SELECT * FROM bridge_findings WHERE suggestion_id=? '
                                       'ORDER BY created DESC', (suggestion_id,)))
            else:
                rows = list(db.execute('SELECT * FROM bridge_findings ORDER BY created DESC'))
        return [self._finding_row(row) for row in rows]

    @staticmethod
    def _finding_row(row):
        data = dict(row)
        for field in ('quotes', 'source_refs'):
            try:
                value = json.loads(data.get(field) or '[]')
            except ValueError:
                value = []
            data[field] = value if isinstance(value, list) else []
        data['established'] = bool(data.get('established'))
        return data

    def delete_suggestion(self, suggestion_id):
        with self.db() as db:
            # The findings go with it: they point at a suggestion that is
            # no longer there.
            db.execute('DELETE FROM bridge_findings WHERE suggestion_id=?', (suggestion_id,))
            db.execute('DELETE FROM bridge_suggestions WHERE id=?', (suggestion_id,))

    def bridge(self, bridge_id):
        with self.db() as db:
            row = db.execute('SELECT * FROM bridges WHERE id=?', (bridge_id,)).fetchone()
        return self._bridge_row(row) if row else None

    def bridges(self):
        with self.db() as db:
            rows = list(db.execute('SELECT * FROM bridges ORDER BY updated DESC'))
        return [self._bridge_row(row) for row in rows]

    @staticmethod
    def _bridge_row(row):
        data = dict(row)
        for field in ('source_keys', 'target_keys', 'mappings'):
            try:
                data[field] = json.loads(data.get(field) or '[]')
            except ValueError:
                data[field] = []
        return data

    def delete_bridge(self, bridge_id):
        with self.db() as db:
            db.execute('DELETE FROM bridges WHERE id=?', (bridge_id,))
