"""The Develop stage, the follow-up, and the recovery flow.

Three things ADR-011 and ADR-017 asked for and that had no test:

* The **Develop** panel — a suggestion can be formalised into a bridge
  with a mapping, and the mapping starts at the slot the suggestion's
  kind points at.
* The **follow-up** — one question about one suggestion, with the answer
  kept beside it and the same evidence rule as everything else.
* The **recovery flow** — the tool's own notes can be found again by
  their marker, which is what makes the local record optional.
"""
import pathlib
import sys
import time

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from paper_roulette import bridge_explore
from paper_roulette.app import create_app
from paper_roulette.store import Store

PAPERS = [
    {'key': 'AAAA0001', 'title': 'One', 'authors': ['A'], 'abstract': 'First abstract.',
     'year': 2024, 'date': '2024', 'journal': 'J', 'doi': '10.1/a', 'tags': [],
     'collections': [], 'item_type': 'journalArticle'},
    {'key': 'AAAA0002', 'title': 'Two', 'authors': ['B'], 'abstract': 'Second abstract.',
     'year': 2024, 'date': '2024', 'journal': 'J', 'doi': '10.1/b', 'tags': [],
     'collections': [], 'item_type': 'journalArticle'},
]


class Gateway:
    def __init__(self):
        self.notes = []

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
                'abstract': 'First abstract. A claim that can be checked.',
                'total_pages': 1, 'warnings': []}

    def notes_of(self, item_key=None, limit=100):
        return list(self.notes)

    def notes_with_tag(self, tag, limit=500):
        out = []
        for note in self.notes:
            names = [str(entry.get('tag') if isinstance(entry, dict) else entry)
                     for entry in (note.get('tags') or [])]
            if tag in names:
                out.append(note)
        return out


class Analyzer:
    def __init__(self):
        self.calls = []

    def status(self):
        return {'ready': True, 'model': 'test', 'provider': 'test'}

    def call_json(self, task, data, **kwargs):
        self.calls.append(data.get('question_kind'))
        if data.get('question_kind') == 'challenge':
            return {'findings': [{'kind': 'boundary', 'title': 'b', 'detail': 'd',
                                  'quotes': ['First abstract. A claim that can be checked.'],
                                  'boundary': 'x'}],
                    'outcome': 'narrowed', 'summary': 's'}
        if data.get('question_kind') == 'followup':
            return {'answer': '材料显示它需要一个前提。',
                    'quotes': ['First abstract. A claim that can be checked.']}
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
        client.analyzer = analyzer
        yield client
    app.state.pool.shutdown(wait=True)


def make_suggestion(client, kind='method_transfer'):
    session = client.post('/api/bridge-sessions',
                          json={'seeds': ['AAAA0001'], 'blank': True}).json()
    suggestion = client.post('/api/bridge-suggestions', json={
        'session_id': session['id'], 'kind': kind, 'title': '一条建议',
        'detail': '这个方法也许可以用在另一个问题上。',
        'evidence_status': 'analogy', 'transformation': 'concept_substituted',
        'verdict': 'functional_analogy',
        'source_refs': ['AAAA0001'], 'target_refs': ['AAAA0002'],
    }).json()
    return session['id'], suggestion


# --- the Develop stage ------------------------------------------------------

def test_a_promotion_carries_the_suggestion_into_the_form(client):
    _, suggestion = make_suggestion(client)
    promoted = client.post('/api/bridge-suggestions/%s/promote' % suggestion['id'],
                           json={'title': '一条建议', 'hypothesis': '细节'})
    assert promoted.status_code == 200, promoted.text
    draft = promoted.json()['draft']
    assert draft['suggestion_id'] == suggestion['id']
    assert draft['detail'] == '这个方法也许可以用在另一个问题上。'
    assert draft['evidence_status'] == 'analogy'


def test_the_starting_slot_follows_the_kind_of_the_suggestion(client):
    """A mechanism transfer starts with the mechanism."""
    _, suggestion = make_suggestion(client, kind='mechanism_transfer')
    promoted = client.post('/api/bridge-suggestions/%s/promote' % suggestion['id'],
                           json={'title': 't', 'hypothesis': 'h'})
    assert promoted.json()['draft']['starting_slot'] == 'process'

    _, structural = make_suggestion(client, kind='structural_similarity')
    promoted = client.post('/api/bridge-suggestions/%s/promote' % structural['id'],
                           json={'title': 't', 'hypothesis': 'h'})
    assert promoted.json()['draft']['starting_slot'] == 'structure'


def test_the_mapping_goes_into_the_bridge(client):
    _, suggestion = make_suggestion(client)
    promoted = client.post('/api/bridge-suggestions/%s/promote' % suggestion['id'], json={
        'title': '一条线索', 'hypothesis': '细节',
        'mappings': [{'source_slot': 'process', 'target_slot': 'process',
                      'verdict': 'functional_analogy',
                      'transformation': 'concept_substituted',
                      'rationale': '两边都是对过程的分析。'}],
    })
    assert promoted.status_code == 200, promoted.text
    bridge = promoted.json()
    assert len(bridge['mappings']) == 1
    assert bridge['mappings'][0]['rationale'] == '两边都是对过程的分析。'
    assert bridge['session_id'] == suggestion['session_id']


# --- the follow-up ----------------------------------------------------------

def test_a_question_about_a_suggestion_is_answered_and_kept(client):
    session_id, suggestion = make_suggestion(client)
    started = client.post('/api/bridge-suggestions/%s/followup' % suggestion['id'],
                          json={'question': 'what_would_break_it'})
    assert started.status_code == 200, started.text
    job_id = started.json()['job_id']
    for _ in range(100):
        job = client.get('/api/jobs/%s' % job_id).json()
        if job.get('status') in ('completed', 'failed', 'partial'):
            break
        time.sleep(0.1)
    assert job['status'] == 'completed', job

    detail = client.get('/api/bridge-sessions/%s' % session_id).json()
    stored = detail['suggestions'][0]['followups']
    assert len(stored) == 1
    assert stored[0]['question'] == 'what_would_break_it'
    assert stored[0]['answer']
    assert stored[0]['sufficient'] is True


def test_an_unknown_question_is_refused(client):
    _, suggestion = make_suggestion(client)
    response = client.post('/api/bridge-suggestions/%s/followup' % suggestion['id'],
                           json={'question': 'something else'})
    assert response.status_code == 422


def test_the_questions_are_the_five_that_get_asked(client):
    assert len(bridge_explore.FOLLOWUP_QUESTIONS) == 5
    for key, label in bridge_explore.FOLLOWUP_QUESTIONS.items():
        assert label, key


# --- the recovery flow ------------------------------------------------------

def test_the_tools_notes_can_be_found_by_their_marker(client):
    """The local record is optional: the marker is what makes it findable."""
    from paper_roulette import attach
    gateway = client.app.state.gateway
    gateway.notes = [{
        'key': 'NOTE0001',
        'title': '报告笔记',
        'text': '正文\n' + attach.marker('abc123'),
        'tags': [{'tag': 'Paper Roulette'}],
    }]
    response = client.get('/api/reports/recoverable')
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload['unknown_count'] == 1, '本地没有的应该被认出来'
    assert payload['found'][0]['report_id'] == 'abc123'


def test_a_note_the_tool_did_not_write_is_not_offered(client):
    from paper_roulette import attach
    gateway = client.app.state.gateway
    gateway.notes = [{
        'key': 'NOTE0002', 'title': '用户自己写的',
        'text': '没有标记的一段笔记',
        'tags': [{'tag': 'Paper Roulette'}],
    }]
    payload = client.get('/api/reports/recoverable').json()
    assert payload['found'] == []
