import json
import time
import pytest
from fastapi.testclient import TestClient
from paper_roulette.app import create_app, Draw, select_candidate
from paper_roulette.store import Store
from paper_roulette.journals import rss_items, validate_public_url, JournalError

PAPERS = [{'key': 'AAAA0001', 'title': 'Paper One', 'authors': ['A'], 'abstract': 'First abstract.', 'year': 2024, 'date': '2024', 'journal': 'Journal', 'tags': [], 'collections': ['COLL0001'], 'item_type': 'journalArticle'}, {'key': 'AAAA0002', 'title': 'Paper Two', 'authors': ['B'], 'abstract': 'Second abstract.', 'year': 2025, 'date': '2025', 'journal': 'Journal', 'tags': ['x'], 'collections': [], 'item_type': 'book'}]


class Gateway:
    def status(self): return {'ready': True}
    def items(self, refresh=False): return PAPERS
    def collections(self): return [{'key': 'COLL0001', 'name': 'Collection'}]
    def paper(self, key): return next(p for p in PAPERS if p['key'] == key)
    def evidence(self, key): return {'key': key, 'coverage': 'abstract', 'abstract': self.paper(key)['abstract'], 'pages': [], 'fingerprint': key}
    def semantic(self, **kwargs): return {'items': [{'key': k, 'distance': .9} for k in kwargs['allowed_keys']], 'warnings': []}


class Analyzer:
    def __init__(self): self.calls = 0
    def status(self): return {'ready': True, 'model': 'test', 'provider': 'test'}
    def analyze(self, paper, evidence, **kwargs):
        self.calls += 1
        return {'title': paper['title'], 'coverage': 'abstract', 'source_keys': [paper['key']], 'sections': [{'heading': '核心问题', 'claims': [{'text': 'a statement', 'kind': 'source', 'evidence': [{'key': paper['key'], 'page': None, 'quote': paper['abstract'], 'source': 'abstract'}]}]}]}
    def synthesize(self, cards, **kwargs): return {'title': 'Synthesis', 'cards': cards, 'sections': [], 'source_keys': [k for c in cards for k in c['source_keys']]}


@pytest.fixture
def client(tmp_path):
    analyzer = Analyzer()
    app = create_app(Gateway(), analyzer, Store(tmp_path / 'test.sqlite'))
    with TestClient(app) as client:
        client.headers['X-Paper-Token'] = client.get('/api/bootstrap').json()['token']
        client.analyzer = analyzer
        yield client
    app.state.pool.shutdown(wait=True)


def await_job(client, id):
    for _ in range(100):
        job = client.get('/api/jobs/' + id).json()
        if job['status'] not in ('queued', 'running'): return job
        time.sleep(.01)
    raise AssertionError('Job did not complete')


def test_uniform_candidates_and_filters():
    class RNG:
        def choice(self, values):
            assert len(values) == 2
            return values[1]
    paper, count = select_candidate(PAPERS, Draw(), {}, RNG())
    assert count == 2 and paper['key'] == 'AAAA0002'
    paper, count = select_candidate(PAPERS, Draw(articles_only=True), {})
    assert count == 1 and paper['key'] == 'AAAA0001'


def test_forgotten_unseen_then_oldest():
    p, _ = select_candidate(PAPERS, Draw(mode='forgotten'), {'AAAA0001': '2025'})
    assert p['key'] == 'AAAA0002'
    p, _ = select_candidate(PAPERS, Draw(mode='forgotten'), {'AAAA0001': '2025', 'AAAA0002': '2024'})
    assert p['key'] == 'AAAA0002'


def test_complete_reading_flow(client):
    draw = client.post('/api/draw', json={'mode': 'collection', 'collection': 'COLL0001'}).json()
    key = draw['paper']['key']
    assert key == 'AAAA0001'
    assert client.post('/api/papers/' + key + '/feedback', json={'favorite': True, 'note': 'A thought'}).json()['note'] == 'A thought'
    assert client.post('/api/papers/' + key + '/feedback', json={'read': True}).json()['favorite'] == 1
    assert client.post('/api/topics', json={'name': 'A topic', 'keys': [key]}).status_code == 200
    record = client.get('/api/discoveries').json()
    assert record['history'][0]['kind'] == 'feedback'
    assert record['topics'][0]['paper_keys'] == [key]


def test_semantic_filters_before_draw(client):
    result = client.post('/api/draw', json={'mode': 'distant', 'seed_key': 'AAAA0001', 'min_distance': .8, 'exclude': ['AAAA0001']}).json()
    assert result['paper']['key'] == 'AAAA0002'
    assert result['paper']['distance'] == .9


def test_mutations_require_token_and_reject_foreign_origins(client):
    assert client.post('/api/draw', json={}, headers={'X-Paper-Token': 'bad'}).status_code == 403
    assert client.post('/api/draw', json={}, headers={'Origin': 'https://evil.example'}).status_code == 403
    assert client.get('/api/bootstrap', headers={'Host': 'evil.example'}).status_code == 403


def test_invalid_modes_and_ranges(client):
    assert client.post('/api/draw', json={'mode': 'fake'}).status_code == 422
    assert client.post('/api/draw', json={'mode': 'collection'}).status_code == 422
    assert client.post('/api/draw', json={'min_distance': 1, 'max_distance': .5}).status_code == 422
    assert client.post('/api/draw', json={'exclude': ['AAAA0001', 'AAAA0002']}).status_code == 404


def test_ai_requires_consent_and_persists_real_result(client):
    assert client.post('/api/analyze', json={'keys': ['AAAA0001']}).status_code == 422
    response = client.post('/api/analyze', json={'keys': ['AAAA0001'], 'allow_cloud': True}).json()
    job = await_job(client, response['job_id'])
    assert job['status'] == 'completed', job
    report_id = job['result']['report_id']
    report = client.get('/api/reports/' + report_id).json()
    assert report['result']['coverage'] == 'abstract'
    markdown = client.get('/api/reports/' + report_id + '/markdown').text
    assert 'First abstract.' in markdown
    assert '摘要' in markdown
    second = client.post('/api/analyze', json={'keys': ['AAAA0001'], 'allow_cloud': True}).json()
    assert await_job(client, second['job_id'])['status'] == 'completed'
    assert client.analyzer.calls == 1


def test_batch_synthesis_and_followup(client):
    result = client.post('/api/analyze', json={'keys': ['AAAA0001', 'AAAA0002'], 'allow_cloud': True, 'question': 'Compare methods'}).json()
    job = await_job(client, result['job_id'])
    assert job['status'] == 'completed'
    assert len(job['result']['report']['cards']) == 2
    assert client.get('/api/discoveries').json()['reports'][0]['kind'] == 'batch'


def test_external_abstract_analysis(client):
    result = client.post('/api/analyze', json={'external': [{'external_id': 'x', 'title': 'External', 'abstract': 'Evidence'}], 'allow_cloud': True}).json()
    job = await_job(client, result['job_id'])
    assert job['status'] == 'completed', job
    assert job['result']['report']['source_keys'][0].startswith('external:')


def test_local_library_filtering(client):
    data = client.get('/api/library?q=two&tag=x').json()
    assert data['count'] == 1
    assert data['items'][0]['key'] == 'AAAA0002'


def test_rss_and_ssrf_validation(monkeypatch):
    data = b'<rss><channel><item><title>A paper</title><link>https://doi.org/10.1234/abc</link><description>Abstract</description></item></channel></rss>'
    paper = rss_items(data)[0]
    assert paper['doi'] == '10.1234/abc' and paper['coverage'] == 'abstract'
    monkeypatch.setattr('socket.getaddrinfo', lambda *a, **k: [(2, 1, 6, '', ('127.0.0.1', 80))])
    with pytest.raises(JournalError): validate_public_url('http://localhost/')
    with pytest.raises(JournalError): validate_public_url('file:///etc/passwd')
    with pytest.raises(JournalError): rss_items(b'<!DOCTYPE x><rss/>')


def test_state_survives_reopen_and_interrupted_jobs(tmp_path):
    path = tmp_path / 'state.sqlite'
    first = Store(path)
    first.save_feedback('AAAA0001', {'favorite': True, 'note': 'Saved'})
    id = first.create_job('paper')
    second = Store(path)
    assert second.feedback('AAAA0001')['note'] == 'Saved'
    assert second.job(id)['status'] == 'interrupted'


# --- bringing your own API --------------------------------------------------
#
# The settings endpoints must go through `app.state.analyzer`, never construct
# their own. Measured 2026-12-11: a version that called `Analyzer()` directly
# made the settings page reach the **real** provider with the developer's own
# credentials while a test run was nominally offline — it listed deepseek-flash
# and deepseek-v4-pro in demo mode. The stub analyzer here stands in for that:
# if either endpoint builds its own client, it will not see this stub.

def test_the_settings_test_endpoint_does_not_build_its_own_client(client):
    result = client.post('/api/settings/test', json={}).json()
    # The stub is not a real Analyzer, so the honest answer is "not connected
    # here" — and crucially, no network call was attempted.
    assert result['ok'] is True
    assert result['kind'] == 'demo'


def test_the_model_list_endpoint_does_not_build_its_own_client(client):
    result = client.get('/api/settings/models').json()
    assert result['ok'] is False
    assert result['models'] == []
    # Says what to do instead, rather than reporting "no models".
    assert '模型名' in result['message']


def test_the_settings_page_offers_providers_to_choose_from(client):
    data = client.get('/api/settings').json()
    names = {row['name'] for row in data['providers']}
    assert {'DeepSeek', 'OpenAI', 'Ollama（本机）'} <= names
    # Every entry carries a base URL a person can paste, except the catch-all.
    for row in data['providers']:
        if row['id'] != 'custom':
            assert row['path'].startswith('http'), row
        assert row['note'], row


def test_the_url_preview_shows_what_will_actually_be_requested(client):
    """A wrong URL is the likeliest way someone's own key fails, and the answer
    is a 404 that explains nothing. The path rule guesses; this makes the guess
    checkable."""
    for typed, want in (
            ('https://api.deepseek.com', 'https://api.deepseek.com/v1/chat/completions'),
            # The gateway's own version segment is kept, not replaced with /v1.
            ('https://open.bigmodel.cn/api/paas/v4',
             'https://open.bigmodel.cn/api/paas/v4/chat/completions')):
        result = client.post('/api/settings/preview', json={'base_url': typed}).json()
        assert result['ok'] is True, result
        assert result['endpoint'] == want


def test_the_url_preview_refuses_a_credential_in_the_address(client):
    result = client.post('/api/settings/preview',
                         json={'base_url': 'https://user:pass@example.com/v1'}).json()
    assert result['ok'] is False
    assert 'pass' not in json.dumps(result) or 'REDACTED' in json.dumps(result)
