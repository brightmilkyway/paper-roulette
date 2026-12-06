"""What an analysis records about the material it ran on.

The point of a snapshot is that a report can be read later and still say
which papers it was about. An analysis of three papers out of a corpus of
eighty-seven is a report about three papers, and the snapshot has to say
that rather than the corpus's size.
"""
import pytest
from fastapi.testclient import TestClient

from paper_roulette.app import create_app
from paper_roulette.store import Store


PAPERS = [
    {'key': 'AAAA0001', 'title': 'First', 'doi': '', 'year': 2024, 'item_type': 'journalArticle',
     'journal': 'Journal A', 'tags': ['x'], 'abstract': 'A long enough abstract.',
     'collections': ['COLL0001']},
    {'key': 'BBBB0002', 'title': 'Second', 'doi': '', 'year': 2022, 'item_type': 'book',
     'journal': 'Journal B', 'tags': [], 'abstract': '', 'collections': ['COLL0001']},
    {'key': 'CCCC0003', 'title': 'Third', 'doi': '', 'year': 2019, 'item_type': 'journalArticle',
     'journal': 'Journal A', 'tags': ['y'], 'abstract': 'Another abstract here.',
     'collections': ['COLL0001']},
    {'key': 'DDDD0004', 'title': 'Fourth', 'doi': '', 'year': 2025, 'item_type': 'thesis',
     'journal': '', 'tags': [], 'abstract': '', 'collections': ['COLL0001']},
]


class Gateway:
    def __init__(self):
        #: A copy, so a test can change the library after a report was made.
        self.papers = [dict(paper) for paper in PAPERS]

    def items(self, refresh=False):
        return [dict(paper) for paper in self.papers]

    def collections(self, refresh=False):
        return [{'key': 'COLL0001', 'name': 'One', 'parentCollection': None}]

    def paper(self, key):
        return next(p for p in self.papers if p['key'] == key)

    def evidence(self, key):
        return {'key': key, 'coverage': 'abstract', 'abstract': 'A long enough abstract.',
                'pages': [], 'fingerprint': key}

    def semantic(self, **kwargs):
        return {'items': [], 'warnings': []}

    def indexed_keys(self):
        return {p['key'] for p in self.papers}


class Analyzer:
    def status(self):
        return {'ready': True, 'model': 'test', 'provider': 'test'}

    def analyze(self, paper, evidence, **kwargs):
        return {'title': paper['title'], 'coverage': 'abstract',
                'source_keys': [paper['key']], 'sections': []}

    def synthesize(self, cards, **kwargs):
        return {'title': 'Synthesis', 'sections': [],
                'source_keys': [k for c in cards for k in c.get('source_keys', [])]}


@pytest.fixture
def client(tmp_path):
    gateway = Gateway()
    app = create_app(gateway, Analyzer(), Store(tmp_path / 'test.sqlite'))
    with TestClient(app) as client:
        client.headers['X-Paper-Token'] = client.get('/api/bootstrap').json()['token']
        # The gateway is reachable so a test can change the library.
        client.gateway = gateway
        yield client
    app.state.pool.shutdown(wait=True)


def make_corpus(client, name='测试集合'):
    return client.post('/api/corpora', json={
        'name': name,
        'sources': [{'source_type': 'zotero_collection', 'source_id': 'COLL0001',
                     'label': 'One'}],
    }).json()


def run_analysis(client, keys, corpus_id=''):
    response = client.post('/api/analyze', json={
        'keys': keys, 'question': '共同问题？', 'allow_cloud': True,
        'corpus_id': corpus_id})
    assert response.status_code == 200, response.text
    job_id = response.json()['job_id']
    for _ in range(200):
        state = client.get('/api/jobs/%s' % job_id).json()
        if state.get('status') in ('completed', 'partial', 'failed'):
            break
    assert state.get('status') != 'failed', state.get('error')
    return state['result']['report_id']


def test_a_report_records_the_papers_it_ran_on(client):
    report_id = run_analysis(client, ['AAAA0001', 'BBBB0002'])
    detail = client.get('/api/reports/%s' % report_id).json()
    snapshot = detail['snapshot']
    assert snapshot['member_count'] == 2
    keys = {m['zotero_key'] for m in snapshot['members']}
    assert keys == {'AAAA0001', 'BBBB0002'}


def test_a_report_on_a_corpus_records_only_what_it_used(client):
    """Three papers out of a corpus of four is a report about three papers."""
    corpus = make_corpus(client)
    assert corpus['member_count'] == 4
    report_id = run_analysis(client, ['AAAA0001', 'BBBB0002', 'CCCC0003'],
                             corpus_id=corpus['corpus_id'])
    snapshot = client.get('/api/reports/%s' % report_id).json()['snapshot']
    assert snapshot['member_count'] == 3
    assert snapshot['corpus_member_count'] == 4
    assert snapshot['corpus_id'] == corpus['corpus_id']


def test_the_two_fingerprints_are_different_when_only_part_was_used(client):
    """The corpus's fingerprint and the one for what was used."""
    corpus = make_corpus(client)
    report_id = run_analysis(client, ['AAAA0001'], corpus_id=corpus['corpus_id'])
    snapshot = client.get('/api/reports/%s' % report_id).json()['snapshot']
    assert snapshot['corpus_fingerprint'] != snapshot['source_corpus_fingerprint']
    assert snapshot['source_corpus_fingerprint'] == corpus['corpus_fingerprint']


def test_the_snapshot_records_the_question(client):
    report_id = run_analysis(client, ['AAAA0001'])
    snapshot = client.get('/api/reports/%s' % report_id).json()['snapshot']
    assert snapshot['parameters']['question'] == '共同问题？'


def test_the_snapshot_says_where_the_material_came_from(client):
    corpus = make_corpus(client)
    report_id = run_analysis(client, ['AAAA0001'], corpus_id=corpus['corpus_id'])
    snapshot = client.get('/api/reports/%s' % report_id).json()['snapshot']
    assert snapshot['source'] == 'corpus'
    member = snapshot['members'][0]
    assert member['provenance']
    assert member['provenance'][0]['label'] == 'One'


def test_the_report_says_whether_the_papers_are_still_there(client):
    report_id = run_analysis(client, ['AAAA0001', 'BBBB0002'])
    detail = client.get('/api/reports/%s' % report_id).json()
    state = detail['library_state']
    assert state['present'] == 2
    assert state['missing_count'] == 0
    assert state['complete'] is True


def test_a_deleted_paper_is_named_in_the_report(client):
    """A gap with no explanation is worse than no report."""
    report_id = run_analysis(client, ['AAAA0001', 'BBBB0002'])
    # The paper leaves the library after the report was written.
    client.gateway.papers = [p for p in client.gateway.papers if p['key'] != 'BBBB0002']
    detail = client.get('/api/reports/%s' % report_id).json()
    state = detail['library_state']
    assert state['present'] == 1
    assert state['missing_count'] == 1
    assert state['missing'][0]['zotero_key'] == 'BBBB0002'
    assert state['missing'][0]['title'] == 'Second'


def test_the_report_still_reads_after_the_corpus_is_deleted(client):
    """The snapshot is the record; the corpus it came from is not."""
    corpus = make_corpus(client)
    report_id = run_analysis(client, ['AAAA0001'], corpus_id=corpus['corpus_id'])
    client.delete('/api/corpora/%s' % corpus['corpus_id'])
    detail = client.get('/api/reports/%s' % report_id).json()
    assert detail['snapshot']['member_count'] == 1
    assert detail['snapshot']['members'][0]['title'] == 'First'


def test_the_report_lists_what_it_used(client):
    report_id = run_analysis(client, ['AAAA0001', 'BBBB0002'])
    detail = client.get('/api/reports/%s' % report_id).json()
    assert set(detail['paper_keys']) == {'AAAA0001', 'BBBB0002'}
