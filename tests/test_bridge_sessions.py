"""The Bridge Lab's session API, end to end.

The AI call is faked, so this is about the wiring: a session is created,
the model is asked, the answer is checked and stored, the reader's
judgement is recorded, and a suggestion can be promoted to a formal
bridge that remembers where it came from.
"""
import pytest
from fastapi.testclient import TestClient

from paper_roulette.app import create_app
from paper_roulette.store import Store

PAPERS = [
    {'key': 'AAAA0001', 'title': '叙事视角与归因', 'authors': ['A'], 'abstract': '本文提出一种基于叙事视角的分析框架。',
     'year': 2024, 'date': '2024', 'journal': 'J', 'tags': [], 'collections': [], 'item_type': 'journalArticle'},
    {'key': 'AAAA0002', 'title': '生成文本的作者身份', 'authors': ['B'], 'abstract': '大模型生成文本的作者身份判断问题。',
     'year': 2025, 'date': '2025', 'journal': 'K', 'tags': [], 'collections': [], 'item_type': 'journalArticle'},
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


class Analyzer:
    """Answers with one good suggestion and one that overclaims."""

    def __init__(self):
        self.calls = []

    def status(self):
        return {'ready': True, 'model': 'test', 'provider': 'test'}

    def call_json(self, task, data, **kwargs):
        self.calls.append({'task': task, 'data': data, **kwargs})
        return {'suggestions': [
            {'kind': 'method_transfer', 'title': '视角框架可以用在作者身份判断上',
             'detail': '两边的判断都依赖对生成过程的归因。',
             'evidence_status': 'evidence_backed',
             'quotes': ['本文提出一种基于叙事视角的分析框架'],
             'transformation': 'concept_substituted', 'verdict': 'supported',
             'source_refs': ['AAAA0001'], 'target_refs': ['AAAA0002']},
            {'kind': 'structural_similarity', 'title': '一个撑不住的类比',
             'detail': '看起来像。',
             'evidence_status': 'evidence_backed',
             'quotes': ['这句在材料里根本不存在'],
             'transformation': 'unchanged', 'verdict': 'functional_analogy',
             'source_refs': ['AAAA0001'], 'target_refs': ['AAAA0002']},
            {'kind': 'not_a_kind', 'title': '类型不对的会被丢掉',
             'detail': '', 'evidence_status': 'speculative', 'quotes': [],
             'transformation': 'unchanged', 'verdict': 'supported'},
        ]}


@pytest.fixture
def client(tmp_path):
    analyzer = Analyzer()
    app = create_app(Gateway(), analyzer, Store(tmp_path / 'test.sqlite'))
    with TestClient(app) as client:
        client.headers['X-Paper-Token'] = client.get('/api/bootstrap').json()['token']
        client.analyzer = analyzer
        yield client
    app.state.pool.shutdown(wait=True)


def test_a_session_needs_some_material(client):
    response = client.post('/api/bridge-sessions', json={})
    assert response.status_code == 422
    assert '材料' in response.json()['detail']


def test_a_session_is_created_with_its_material(client):
    response = client.post('/api/bridge-sessions',
                           json={'title': '叙事与作者身份', 'seeds': ['AAAA0001', 'AAAA0002']})
    assert response.status_code == 200, response.text
    row = response.json()
    assert row['title'] == '叙事与作者身份'
    assert row['seeds'] == ['AAAA0001', 'AAAA0002']
    assert row['nodes'] == []


def test_the_model_is_asked_and_the_answer_is_checked(client):
    session = client.post('/api/bridge-sessions',
                           json={'seeds': ['AAAA0001', 'AAAA0002']}).json()
    started = client.post('/api/bridge-sessions/%s/explore' % session['id'],
                          json={'source_keys': ['AAAA0001'],
                                'target_keys': ['AAAA0002'], 'count': 3})
    assert started.status_code == 200, started.text
    job_id = started.json()['job_id']

    # The job runs in the pool; wait for it.
    import time
    for _ in range(100):
        job = client.get('/api/jobs/%s' % job_id).json()
        if job.get('status') in ('completed', 'failed', 'partial'):
            break
        time.sleep(0.1)
    assert job['status'] == 'completed', job

    detail = client.get('/api/bridge-sessions/%s' % session['id']).json()
    suggestions = detail['suggestions']
    assert len(suggestions) == 2, '类型不对的那条应被丢掉'

    good = next(x for x in suggestions if '视角框架' in x['title'])
    assert good['evidence_status'] == 'evidence_backed'
    assert good['verdict'] == 'supported'
    assert good['source_refs'] == ['AAAA0001']

    weak = next(x for x in suggestions if '撑不住' in x['title'])
    # The quotation is not in the material, so the claim is downgraded.
    assert weak['evidence_status'] == 'analogy', weak
    assert '找不到' in weak['notes']


def test_the_reader_can_change_the_status_by_hand(client):
    session = client.post('/api/bridge-sessions', json={'seeds': ['AAAA0001']}).json()
    client.post('/api/bridge-sessions/%s/explore' % session['id'],
                json={'source_keys': ['AAAA0001'], 'target_keys': ['AAAA0002']})
    import time
    time.sleep(0.8)
    detail = client.get('/api/bridge-sessions/%s' % session['id']).json()
    suggestion = detail['suggestions'][0]

    changed = client.patch('/api/bridge-suggestions/%s' % suggestion['id'],
                            json={'evidence_status': 'challenged', 'notes': '我自己发现反例'})
    assert changed.status_code == 200
    assert changed.json()['evidence_status'] == 'challenged'
    assert changed.json()['notes'] == '我自己发现反例'


def test_a_hand_written_evidence_claim_still_needs_a_quotation(client):
    """The reader's judgement is theirs, but the rule still applies."""
    session = client.post('/api/bridge-sessions', json={'seeds': ['AAAA0001']}).json()
    client.post('/api/bridge-sessions/%s/explore' % session['id'],
                json={'source_keys': ['AAAA0001'], 'target_keys': ['AAAA0002']})
    import time
    time.sleep(0.8)
    detail = client.get('/api/bridge-sessions/%s' % session['id']).json()
    suggestion = next(x for x in detail['suggestions'] if x['evidence_status'] == 'analogy')

    changed = client.patch('/api/bridge-suggestions/%s' % suggestion['id'],
                            json={'evidence_status': 'evidence_backed'})
    assert changed.json()['evidence_status'] == 'analogy', '没有引文却被标成有证据'
    assert '降级' in changed.json()['notes']


def test_a_suggestion_can_be_promoted_to_a_bridge(client):
    session = client.post('/api/bridge-sessions',
                           json={'title': '来源', 'seeds': ['AAAA0001']}).json()
    client.post('/api/bridge-sessions/%s/explore' % session['id'],
                json={'source_keys': ['AAAA0001'], 'target_keys': ['AAAA0002']})
    import time
    time.sleep(0.8)
    detail = client.get('/api/bridge-sessions/%s' % session['id']).json()
    suggestion = detail['suggestions'][0]

    promoted = client.post('/api/bridge-suggestions/%s/promote' % suggestion['id'],
                            json={'title': '正式线索', 'hypothesis': '视角框架可以迁移'})
    assert promoted.status_code == 200, promoted.text
    bridge = promoted.json()
    assert bridge['title'] == '正式线索'
    assert bridge['session_id'] == session['id'], '正式 Bridge 要记得它从哪来'
    assert bridge['source_keys'] == suggestion['source_refs']


def test_a_session_can_be_deleted_with_its_suggestions(client):
    session = client.post('/api/bridge-sessions', json={'seeds': ['AAAA0001']}).json()
    client.post('/api/bridge-sessions/%s/explore' % session['id'],
                json={'source_keys': ['AAAA0001'], 'target_keys': ['AAAA0002']})
    import time
    time.sleep(0.8)

    deleted = client.delete('/api/bridge-sessions/%s' % session['id'])
    assert deleted.status_code == 200
    assert client.get('/api/bridge-sessions/%s' % session['id']).status_code == 404
    assert client.get('/api/bridge-sessions').json()['sessions'] == []
