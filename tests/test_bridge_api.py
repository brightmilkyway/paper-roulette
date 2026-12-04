"""Bridge Lab API: saving, listing, and handing a hypothesis to a review."""
import time

import pytest
from fastapi.testclient import TestClient

from paper_roulette.app import create_app
from paper_roulette.store import Store

PAPERS = [{'key': 'AAAA0001', 'title': 'Narrative Perspective', 'authors': ['A'],
           'abstract': 'On perspective.', 'year': 2024, 'date': '2024', 'journal': 'J',
           'tags': [], 'collections': [], 'item_type': 'journalArticle'},
          {'key': 'BBBB0002', 'title': 'Machine Narration', 'authors': ['B'],
           'abstract': 'On generated narration.', 'year': 2025, 'date': '2025', 'journal': 'J',
           'tags': [], 'collections': [], 'item_type': 'journalArticle'}]


class Gateway:
    def status(self): return {'ready': True}
    def items(self, refresh=False): return PAPERS
    def collections(self): return []
    def paper(self, key): return next(p for p in PAPERS if p['key'] == key)
    def evidence(self, key):
        return {'key': key, 'coverage': 'abstract', 'abstract': self.paper(key)['abstract'],
                'pages': [], 'fingerprint': key}
    def semantic(self, **kwargs):
        return {'items': [{'key': k, 'distance': .9} for k in kwargs.get('allowed_keys', [])], 'warnings': []}


class Analyzer:
    def __init__(self): self.synthesize_calls = []
    def status(self): return {'ready': True, 'model': 'test', 'provider': 'test'}
    def analyze(self, paper, evidence, **kwargs):
        return {'title': paper['title'], 'coverage': 'abstract', 'source_keys': [paper['key']],
                'sections': [{'heading': '核心问题', 'claims': [
                    {'text': 'a statement', 'kind': 'source',
                     'evidence': [{'key': paper['key'], 'page': None,
                                   'quote': paper['abstract'], 'source': 'abstract'}]}]}]}
    def synthesize(self, cards, **kwargs):
        self.synthesize_calls.append(kwargs)
        return {'title': 'Synthesis', 'cards': cards, 'sections': [],
                'source_keys': [k for c in cards for k in c.get('source_keys', [])]}


@pytest.fixture
def client(tmp_path):
    analyzer = Analyzer()
    app = create_app(Gateway(), analyzer, Store(tmp_path / 'test.sqlite'))
    with TestClient(app) as client:
        client.headers['X-Paper-Token'] = client.get('/api/bootstrap').json()['token']
        client.analyzer = analyzer
        yield client
    app.state.pool.shutdown(wait=True)


def body(**overrides):
    data = {
        'title': '从叙事学的视角到机器生成的叙述',
        'hypothesis': '叙事学分析叙述者视角的框架，也许可以用来分析大模型生成文本的叙述结构。',
        'source_domain': '叙事学',
        'target_domain': '计算文学',
        'source_keys': ['AAAA0001'],
        'target_keys': ['BBBB0002'],
        'mappings': [{'source_slot': 'agent', 'target_slot': 'agent',
                      'verdict': 'functional_analogy', 'transformation': 'concept_substituted',
                      'rationale': '说话者的来源不同。'}],
    }
    data.update(overrides)
    return data


def await_job(client, job_id):
    for _ in range(200):
        job = client.get('/api/jobs/' + job_id).json()
        if job.get('status') not in ('queued', 'running'):
            return job
        time.sleep(.01)
    raise AssertionError('job did not finish')


def test_saving_and_listing_a_bridge(client):
    response = client.post('/api/bridges', json=body())
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved['title'].startswith('从叙事学')
    assert saved['status'] == 'pending'

    listing = client.get('/api/bridges').json()['bridges']
    assert len(listing) == 1
    assert listing[0]['source_titles'] == ['Narrative Perspective']
    assert listing[0]['target_titles'] == ['Machine Narration']
    assert listing[0]['status_label'] == '待验证'


def test_an_incomplete_bridge_is_rejected(client):
    response = client.post('/api/bridges', json=body(target_keys=[]))
    assert response.status_code == 422
    assert '目标领域' in response.json()['detail']


def test_a_mapping_without_a_transformation_is_rejected(client):
    response = client.post('/api/bridges', json=body(mappings=[
        {'verdict': 'structural_correspondence'}]))
    assert response.status_code == 422


def test_detail_carries_the_review_question(client):
    bridge_id = client.post('/api/bridges', json=body()).json()['id']
    detail = client.get('/api/bridges/' + bridge_id).json()
    assert detail['mappings'][0]['verdict'] == 'functional_analogy'
    assert '检验' in detail['question']
    assert '功能类比' in detail['question']


def test_a_bridge_can_be_sent_to_a_batch_review(client):
    bridge_id = client.post('/api/bridges', json=body()).json()['id']
    response = client.post('/api/bridges/%s/review' % bridge_id, json={'allow_cloud': True})
    assert response.status_code == 200, response.text
    job = await_job(client, response.json()['job_id'])
    assert job['status'] in ('completed', 'partial')
    # The synthesis was asked the bridge's question, with both sides' papers.
    call = client.analyzer.synthesize_calls[-1]
    assert '检验' in call['question']
    assert 'AAAA0001' in call['question'] or '叙事学' in call['question']


def test_deleting_a_bridge(client):
    bridge_id = client.post('/api/bridges', json=body()).json()['id']
    assert client.delete('/api/bridges/' + bridge_id).status_code == 200
    assert client.get('/api/bridges').json()['bridges'] == []
    assert client.delete('/api/bridges/' + bridge_id).status_code == 404


def test_a_refuted_bridge_stays_in_the_listing(client):
    client.post('/api/bridges', json=body(status='refuted'))
    listing = client.get('/api/bridges').json()['bridges']
    assert len(listing) == 1
    assert listing[0]['status'] == 'refuted'
    assert listing[0]['status_label'] == '已否定'


def test_the_synthesis_call_carries_the_original_evidence(client):
    """The batch review must hand the synthesis stage the source text."""
    client.post('/api/bridges', json=body())
    response = client.post('/api/bridges/%s/review' % client.get('/api/bridges').json()['bridges'][0]['id'],
                            json={'allow_cloud': True})
    await_job(client, response.json()['job_id'])
    call = client.analyzer.synthesize_calls[-1]
    assert call.get('evidence_by_key'), 'the synthesis stage received no original evidence'
    assert 'AAAA0001' in call['evidence_by_key']
