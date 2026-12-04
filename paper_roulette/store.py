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
            CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, kind TEXT, paper_keys TEXT, result TEXT, created TEXT);
            CREATE TABLE IF NOT EXISTS cache(id TEXT PRIMARY KEY, result TEXT, created TEXT);
            CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, kind TEXT, status TEXT, progress TEXT, result TEXT, error TEXT, created TEXT, updated TEXT);
            CREATE TABLE IF NOT EXISTS subscriptions(id TEXT PRIMARY KEY, name TEXT, url TEXT, issn TEXT, created TEXT);
            CREATE TABLE IF NOT EXISTS picks(id TEXT PRIMARY KEY, external_id TEXT, title TEXT, journal TEXT, doi TEXT, date TEXT, source TEXT, url TEXT, abstract TEXT, kept INTEGER DEFAULT 0, zotero_key TEXT, created TEXT);
            CREATE TABLE IF NOT EXISTS bridges(id TEXT PRIMARY KEY, title TEXT, hypothesis TEXT, source_domain TEXT, target_domain TEXT,
                                               source_keys TEXT, target_keys TEXT, mappings TEXT, status TEXT, notes TEXT, created TEXT, updated TEXT);
            ''')
            db.execute("UPDATE jobs SET status='interrupted',error='应用已重启，请重新运行任务。' WHERE status IN ('queued','running')")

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

    def report(self, kind, keys, result):
        report_id = uuid.uuid4().hex
        with self.db() as db:
            db.execute('INSERT INTO reports VALUES (?,?,?,?,?)', (report_id, kind, json.dumps(keys), json.dumps(result, ensure_ascii=False), now()))
        return report_id

    def reports(self, report_id=None):
        with self.db() as db:
            if report_id:
                row = db.execute('SELECT * FROM reports WHERE id=?', (report_id,)).fetchone()
                return dict(row) | {'result': json.loads(row['result']), 'paper_keys': json.loads(row['paper_keys'])} if row else None
            return [dict(x) | {'paper_keys': json.loads(x['paper_keys'])} for x in db.execute('SELECT id,kind,paper_keys,created FROM reports ORDER BY created DESC LIMIT 200')]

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
                   str(data.get('notes') or '')[:4000])
            if existing:
                db.execute('UPDATE bridges SET title=?,hypothesis=?,source_domain=?,target_domain=?,'
                           'source_keys=?,target_keys=?,mappings=?,status=?,notes=?,updated=? WHERE id=?',
                           row[1:] + (now(), bridge_id))
            else:
                db.execute('INSERT INTO bridges VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                           row + (now(), now()))
        return self.bridge(bridge_id)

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
