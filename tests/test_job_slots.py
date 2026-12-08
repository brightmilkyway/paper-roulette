"""The slots have to come back.

The semaphore that limits how many jobs run at once is taken when a job is
submitted. Only one kind of job gave it back, so every exploration or
challenge used one of the four slots for ever — and after four the tool
could not start any job at all: 「已有 4 个任务在运行或排队」.

That is a tool that works four times, and it is worth a test that runs
six jobs.
"""
import time

import pytest
from fastapi.testclient import TestClient

from paper_roulette.app import create_app
from paper_roulette.store import Store

PAPERS = [
    {'key': 'AAAA0001', 'title': 'One', 'authors': ['A'], 'abstract': 'First.',
     'year': 2024, 'date': '2024', 'journal': 'J', 'doi': '10.1/a', 'tags': [],
     'collections': [], 'item_type': 'journalArticle'},
    {'key': 'AAAA0002', 'title': 'Two', 'authors': ['B'], 'abstract': 'Second.',
     'year': 2024, 'date': '2024', 'journal': 'J', 'doi': '10.1/b', 'tags': [],
     'collections': [], 'item_type': 'journalArticle'},
]


class Gateway:
    def status(self):
        return {'ready': True}

    def items(self, refresh=False):
        return PAPERS

    def collections(self):
        return []

    def paper(self, key):
        return next(p for p in PAPERS if p['key'] == key)

    def evidence(self, key, max_pages=40, max_chars=90000):
        return {'key': key, 'coverage': 'abstract', 'pages': [],
                'abstract': 'The first paper argues about attribution.',
                'total_pages': 1, 'warnings': []}


class Analyzer:
    def status(self):
        return {'ready': True, 'model': 'test', 'provider': 'test'}

    def call_json(self, task, data, **kwargs):
        # The challenge prompt carries the material it is challenging
        # against; the explore prompt carries the two sides. That is the
        # reliable signal — the task wording is not.
        if 'material' in data:
            return {'findings': [{'kind': 'boundary', 'title': 'b', 'detail': 'd',
                                  'quotes': ['The first paper argues about attribution.'],
                                  'boundary': 'x'}],
                    'outcome': 'narrowed', 'summary': 's'}
        return {'suggestions': [{'kind': 'method_transfer', 'title': 't', 'detail': 'd',
                                 'evidence_status': 'analogy', 'quotes': [],
                                 'transformation': 'concept_substituted',
                                 'verdict': 'functional_analogy'}]}


@pytest.fixture
def client(tmp_path):
    analyzer = Analyzer()
    app = create_app(Gateway(), analyzer, Store(tmp_path / 'test.sqlite'))
    with TestClient(app) as client:
        client.headers['X-Paper-Token'] = client.get('/api/bootstrap').json()['token']
        yield client
    app.state.pool.shutdown(wait=True)


def test_six_challenges_in_a_row_all_get_a_slot(client):
    """Four would have been enough to show the bug."""
    session = client.post('/api/bridge-sessions',
                          json={'seeds': ['AAAA0001'], 'blank': True}).json()
    suggestion = client.post('/api/bridge-suggestions', json={
        'session_id': session['id'], 'kind': 'method_transfer', 'title': '一条',
        'source_refs': ['AAAA0001'], 'target_refs': ['AAAA0002'],
    }).json()

    for index in range(6):
        response = client.post('/api/bridge-suggestions/%s/challenge' % suggestion['id'],
                               json={'count': 1})
        assert response.status_code == 200, '第 %d 次：%s' % (index + 1, response.text[:120])
        # Let the job finish, so the slot comes back.
        time.sleep(0.6)


def test_a_partial_update_keeps_the_references(client):
    """The challenge settles three fields; the references are not its business."""
    session = client.post('/api/bridge-sessions',
                          json={'seeds': ['AAAA0001'], 'blank': True}).json()
    suggestion = client.post('/api/bridge-suggestions', json={
        'session_id': session['id'], 'kind': 'method_transfer', 'title': '一条',
        'source_refs': ['AAAA0001'], 'target_refs': ['AAAA0002'],
    }).json()
    client.post('/api/bridge-suggestions/%s/challenge' % suggestion['id'],
                json={'count': 1})
    time.sleep(0.8)

    detail = client.get('/api/bridge-sessions/%s' % session['id']).json()
    stored = detail['suggestions'][0]
    assert stored['source_refs'] == ['AAAA0001']
    assert stored['target_refs'] == ['AAAA0002']
    assert stored['challenged'] is True
    assert stored['challenge_outcome'] == 'narrowed'
