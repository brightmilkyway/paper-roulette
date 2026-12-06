"""The corpus API.

The acceptance criterion from ADR-008 is that material from different
sources can be combined into one corpus and handed to more than one
existing feature. These tests cover the API that makes that possible.
"""
import pytest
from fastapi.testclient import TestClient

from paper_roulette.app import create_app
from paper_roulette.store import Store


PAPERS = [
    {'key': 'AAAA0001', 'title': 'First', 'doi': '', 'year': 2024, 'item_type': 'journalArticle',
     'journal': 'Journal A', 'tags': ['x'], 'abstract': 'A long enough abstract.', 'collections': ['COLL0001']},
    {'key': 'BBBB0002', 'title': 'Second', 'doi': '', 'year': 2022, 'item_type': 'book',
     'journal': 'Journal B', 'tags': [], 'abstract': '', 'collections': ['COLL0001']},
    {'key': 'CCCC0003', 'title': 'Third', 'doi': '', 'year': 2019, 'item_type': 'journalArticle',
     'journal': 'Journal A', 'tags': ['y'], 'abstract': 'Another abstract here.', 'collections': ['COLL0001']},
    {'key': 'DDDD0004', 'title': 'Fourth', 'doi': '', 'year': 2025, 'item_type': 'thesis',
     'journal': '', 'tags': [], 'abstract': '', 'collections': []},
]


class Gateway:
    def items(self, refresh=False):
        return [dict(paper) for paper in PAPERS]

    def collections(self, refresh=False):
        return [{'key': 'COLL0001', 'name': 'One', 'parentCollection': None}]

    def paper(self, key):
        return next(p for p in PAPERS if p['key'] == key)

    def indexed_keys(self):
        return {p['key'] for p in PAPERS}


@pytest.fixture
def client(tmp_path):
    app = create_app(Gateway(), None, Store(tmp_path / 'test.sqlite'))
    with TestClient(app) as client:
        client.headers['X-Paper-Token'] = client.get('/api/bootstrap').json()['token']
        yield client
    app.state.pool.shutdown(wait=True)


COLLECTION = {'source_type': 'zotero_collection', 'source_id': 'COLL0001', 'label': 'One'}


def test_a_corpus_can_be_previewed(client):
    response = client.post('/api/corpora/preview', json={'sources': [COLLECTION]})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['count'] == 3
    assert body['complete'] is True


def test_the_preview_says_where_the_papers_came_from(client):
    body = client.post('/api/corpora/preview', json={'sources': [COLLECTION]}).json()
    assert 'One' in body['by_source']


def test_the_preview_reports_what_the_material_can_do(client):
    """The capability check: what each paper has, not what it lacks."""
    body = client.post('/api/corpora/preview', json={'sources': [COLLECTION]}).json()
    availability = body['availability']
    assert availability['vector']['yes'] == 3
    assert availability['abstract']['yes'] == 2
    assert availability['abstract']['no'] == 1


def test_the_preview_and_the_saved_corpus_agree(client):
    preview = client.post('/api/corpora/preview', json={'sources': [COLLECTION]}).json()
    created = client.post('/api/corpora', json={'name': '测试', 'sources': [COLLECTION]}).json()
    assert preview['count'] == created['member_count']


def test_a_corpus_can_be_saved_and_read_back(client):
    created = client.post('/api/corpora', json={'name': '认知翻译与文学阅读',
                                                'sources': [COLLECTION]}).json()
    assert created['corpus_id']
    assert created['member_count'] == 3
    read = client.get('/api/corpora/%s' % created['corpus_id']).json()
    assert read['name'] == '认知翻译与文学阅读'
    assert len(read['members']) == 3
    assert read['corpus_fingerprint']


def test_a_corpus_needs_a_name(client):
    response = client.post('/api/corpora', json={'sources': [COLLECTION]})
    assert response.status_code == 422


def test_a_corpus_can_be_listed(client):
    client.post('/api/corpora', json={'name': '一', 'sources': [COLLECTION]})
    client.post('/api/corpora', json={'name': '二', 'sources': [COLLECTION]})
    rows = client.get('/api/corpora').json()['corpora']
    assert len(rows) == 2
    assert all('corpus_id' in row for row in rows)
    assert all(row['member_count'] == 3 for row in rows)


def test_a_corpus_can_be_deleted(client):
    created = client.post('/api/corpora', json={'name': '临时', 'sources': [COLLECTION]}).json()
    assert client.delete('/api/corpora/%s' % created['corpus_id']).status_code == 200
    assert client.get('/api/corpora/%s' % created['corpus_id']).status_code == 404


def test_an_unknown_source_is_refused_with_a_reason(client):
    response = client.post('/api/corpora/preview',
                            json={'sources': [{'source_type': 'nowhere'}]})
    assert response.status_code == 422


def test_a_missing_collection_says_so(client):
    response = client.post('/api/corpora/preview',
                            json={'sources': [{'source_type': 'zotero_collection', 'source_id': ''}]})
    assert response.status_code == 422
    assert '合集' in response.json()['detail']


def test_a_filter_narrows_the_result(client):
    body = client.post('/api/corpora/preview',
                        json={'sources': [COLLECTION], 'filters': {'year_from': 2024}}).json()
    assert body['count'] == 1


def test_a_filter_that_excludes_everything_says_so(client):
    body = client.post('/api/corpora/preview',
                        json={'sources': [COLLECTION], 'filters': {'year_from': 2099}}).json()
    assert body['count'] == 0
    assert any('排除' in warning for warning in body['warnings'])


def test_two_sources_can_be_combined(client):
    body = client.post('/api/corpora/preview', json={'sources': [
        COLLECTION,
        {'source_type': 'venue', 'source_id': 'Journal A'},
    ]}).json()
    # Three from the collection, two of them also from the venue, so the
    # union is still three and two members have two routes each.
    assert body['count'] == 3
    assert body['multi_source'] == 2


def test_the_intersection_of_two_sources(client):
    body = client.post('/api/corpora/preview', json={
        'sources': [COLLECTION, {'source_type': 'venue', 'source_id': 'Journal A'}],
        'operations': [{'op': 'intersect', 'target': 'venue:Journal A'}]}).json()
    assert body['count'] == 2


def test_a_corpus_can_be_a_snapshot(client):
    created = client.post('/api/corpora', json={'name': '快照', 'sources': [COLLECTION],
                                                'membership_mode': 'snapshot'}).json()
    assert created['membership_mode'] == 'snapshot'


def test_an_unknown_membership_mode_is_refused(client):
    response = client.post('/api/corpora', json={'name': 'x', 'sources': [COLLECTION],
                                                 'membership_mode': 'whatever'})
    assert response.status_code == 422


def test_a_member_keeps_the_record_of_how_it_was_found(client):
    created = client.post('/api/corpora', json={'name': '两路', 'sources': [
        COLLECTION, {'source_type': 'venue', 'source_id': 'Journal A'}]}).json()
    read = client.get('/api/corpora/%s' % created['corpus_id']).json()
    multi = [m for m in read['members'] if len(m['provenance']) > 1]
    assert len(multi) == 2
    assert all(len(m['provenance']) == 2 for m in multi)
    labels = {p['label'] for m in multi for p in m['provenance']}
    assert labels == {'One', 'Journal A'}
