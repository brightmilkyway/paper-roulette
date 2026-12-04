import time
import pytest
from fastapi.testclient import TestClient

from paper_roulette.app import create_app
from paper_roulette.store import Store
from paper_roulette.analysis import Analyzer


PAPERS = [{'key': 'AAAA0001', 'title': 'Paper One', 'authors': ['A'], 'abstract': 'First abstract.', 'year': 2024,
           'date': '2024', 'journal': 'Journal', 'tags': [], 'collections': [], 'item_type': 'journalArticle'},
          {'key': 'AAAA0002', 'title': 'Paper Two', 'authors': ['B'], 'abstract': 'Second abstract.', 'year': 2025,
           'date': '2025', 'journal': 'Journal', 'tags': [], 'collections': [], 'item_type': 'journalArticle'}]


class Gateway:
    def status(self): return {'ready': True}
    def items(self, refresh=False): return PAPERS
    def collections(self): return []
    def paper(self, key): return next(p for p in PAPERS if p['key'] == key)
    def evidence(self, key): return {'key': key, 'coverage': 'abstract', 'abstract': '', 'pages': [], 'fingerprint': key}
    def semantic(self, **kwargs): return {'items': [], 'warnings': []}


class Translator:
    def __init__(self): self.calls = 0
    def status(self): return {'ready': True, 'model': 'test-model', 'provider': 'test'}
    def analyze(self, *a, **k): raise AssertionError('not used')
    def synthesize(self, *a, **k): raise AssertionError('not used')
    def translate(self, items, target_language='简体中文'):
        self.calls += 1
        return {'kind': 'translation', 'target_language': target_language,
                'items': [{'external_id': i['external_id'], 'title': '译文 ' + i['title'],
                           'abstract': '摘要译文', 'status': 'translated', 'has_abstract': bool(i['abstract'])}
                          for i in items],
                'warnings': [], 'model': 'test-model', 'provider': 'test', 'usage': {'requests': 1}}


@pytest.fixture
def client(tmp_path):
    analyzer = Translator()
    app = create_app(Gateway(), analyzer, Store(tmp_path / 'test.sqlite'))
    with TestClient(app) as client:
        client.headers['X-Paper-Token'] = client.get('/api/bootstrap').json()['token']
        client.analyzer = analyzer
        yield client
    app.state.pool.shutdown(wait=True)


def seed(client):
    client.post('/api/draw', json={'mode': 'random'})
    client.post('/api/papers/AAAA0001/feedback', json={'favorite': True, 'note': '一条笔记'})
    client.post('/api/topics', json={'name': '专题', 'keys': ['AAAA0001']})


def test_delete_single_history_event(client):
    seed(client)
    history = client.get('/api/discoveries').json()['history']
    draw = [h for h in history if h['kind'] == 'draw'][0]
    assert client.delete('/api/history/%d' % draw['id']).status_code == 200
    remaining = client.get('/api/discoveries').json()['history']
    assert all(h['id'] != draw['id'] for h in remaining)
    assert client.delete('/api/history/%d' % draw['id']).status_code == 404


def test_delete_feedback_removes_favorite_and_note(client):
    seed(client)
    assert client.delete('/api/feedback/AAAA0001').status_code == 200
    feedback = client.get('/api/discoveries').json()['feedback']
    assert all(f['paper_key'] != 'AAAA0001' for f in feedback)
    assert client.delete('/api/feedback/AAAA0001').status_code == 404


def test_delete_topic_report_and_job(client):
    seed(client)
    topic = client.get('/api/discoveries').json()['topics'][0]
    assert client.delete('/api/topics/' + topic['id']).status_code == 200
    assert client.get('/api/discoveries').json()['topics'] == []
    assert client.delete('/api/topics/' + topic['id']).status_code == 404
    response = client.post('/api/analyze', json={'keys': ['AAAA0001'], 'allow_cloud': True})
    assert response.status_code == 200
    job_id = response.json()['job_id']
    for _ in range(100):
        job = client.get('/api/jobs/' + job_id).json()
        if job['status'] not in ('queued', 'running'):
            break
        time.sleep(0.01)
    assert job['status'] == 'failed'
    assert client.delete('/api/jobs/' + job_id).status_code == 200
    assert all(j['id'] != job_id for j in client.get('/api/jobs').json()['jobs'])


def test_clear_history_keeps_notes_and_reports(client):
    seed(client)
    client.post('/api/analyze', json={'keys': ['AAAA0001'], 'allow_cloud': True})
    before = client.get('/api/discoveries').json()
    response = client.delete('/api/history')
    assert response.status_code == 200
    after = client.get('/api/discoveries').json()
    assert after['history'] == []
    assert len(after['feedback']) == len(before['feedback'])
    assert len(after['topics']) == len(before['topics'])


def test_delete_requires_token_and_valid_key(client):
    assert client.delete('/api/feedback/AAAA0001', headers={'X-Paper-Token': 'wrong'}).status_code == 403
    assert client.delete('/api/feedback/not-a-key').status_code == 422


def test_translate_requires_consent_and_returns_rows(client):
    payload = {'items': [{'external_id': 'x1', 'title': 'A Title', 'abstract': 'An abstract.'}]}
    assert client.post('/api/translate', json=payload).status_code == 422
    response = client.post('/api/translate', json=dict(payload, allow_cloud=True))
    assert response.status_code == 200
    data = response.json()
    assert data['items'][0]['external_id'] == 'x1'
    assert data['items'][0]['status'] == 'translated'
    assert data['items'][0]['title'].startswith('译文')
    assert client.analyzer.calls == 1


def test_translation_is_cached_per_item(client):
    payload = {'items': [{'external_id': 'x1', 'title': 'A Title', 'abstract': 'An abstract.'}], 'allow_cloud': True}
    first = client.post('/api/translate', json=payload).json()
    second = client.post('/api/translate', json=payload).json()
    assert second['cached'] == 1
    assert second['items'][0]['title'] == first['items'][0]['title']
    assert client.analyzer.calls == 1


def test_translate_rejects_empty_and_oversized_payloads(client):
    assert client.post('/api/translate', json={'items': [], 'allow_cloud': True}).status_code == 422
    oversized = {'items': [{'external_id': str(i), 'title': 't', 'abstract': 'a'} for i in range(41)],
                 'allow_cloud': True}
    assert client.post('/api/translate', json=oversized).status_code == 422
