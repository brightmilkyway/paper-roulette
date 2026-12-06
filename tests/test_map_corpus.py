"""The map over a corpus rather than over the library.

The point of assembling material is that the map should describe the
material the user assembled, not always the whole library.
"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from paper_roulette import map_routes
from paper_roulette.store import Store


class StubGateway:
    def __init__(self, papers, library=None):
        self.papers = papers
        self.library = library or {"type": "user", "id": 0}

    def items(self, refresh=False):
        return [dict(paper) for paper in self.papers]

    def paper(self, key):
        return next(p for p in self.papers if p['key'] == key)

    def evidence(self, key):
        return {'key': key, 'coverage': 'abstract', 'abstract': '', 'pages': []}


LIBRARY = [
    {'key': 'AAAA0001', 'title': 'First', 'doi': '', 'year': 2024, 'item_type': 'journalArticle',
     'journal': 'J', 'tags': [], 'abstract': 'A long enough abstract.', 'collections': []},
    {'key': 'BBBB0002', 'title': 'Second', 'doi': '', 'year': 2023, 'item_type': 'journalArticle',
     'journal': 'J', 'tags': [], 'abstract': 'Another abstract here.', 'collections': []},
    {'key': 'CCCC0003', 'title': 'Third', 'doi': '', 'year': 2022, 'item_type': 'book',
     'journal': 'J', 'tags': [], 'abstract': 'A third abstract here.', 'collections': []},
    {'key': 'DDDD0004', 'title': 'Fourth', 'doi': '', 'year': 2021, 'item_type': 'journalArticle',
     'journal': 'J', 'tags': [], 'abstract': 'A fourth abstract here.', 'collections': []},
]


def fake_payload(keys=None, allowed=None):
    """A worker payload with one vector per key.

    The real worker only returns the items it was asked for, so the stub
    does too: otherwise the map would show the whole library whatever
    corpus it was given, and the test would prove nothing.
    """
    import base64
    import numpy as np
    keys = keys or [p['key'] for p in LIBRARY]
    if allowed is not None:
        wanted = set(allowed)
        keys = [key for key in keys if key in wanted]
    rng = np.random.default_rng(3)
    matrix = rng.normal(size=(len(keys), 8)).astype(np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    matrix = matrix / norms
    return {
        'keys': keys,
        'vectors': base64.b64encode(matrix.tobytes()).decode(),
        'spreads': base64.b64encode(np.zeros(len(keys), dtype=np.float32).tobytes()).decode(),
        'dimensions': 8,
        'stats': {'chunks': len(keys) * 2, 'index_items': len(keys), 'dimensions': 8},
        'warnings': [],
    }


@pytest.fixture
def client(tmp_path):
    store = Store(tmp_path / 'test.sqlite')
    app = FastAPI()
    def runner(config, request):
        return fake_payload(allowed=request.get('allowed_keys'))
    map_routes.register(app, StubGateway(LIBRARY), store, runner=runner)
    with TestClient(app) as client:
        yield client, store


def make_corpus(store, keys, name='测试集合'):
    members = [{'work_id': 'zotero:%s' % key, 'zotero_key': key, 'doi': '',
                'title': '', 'provenance': [], 'availability': {}} for key in keys]
    return store.save_corpus({'name': name, 'sources': [], 'membership_mode': 'live'},
                             members)


def test_the_map_describes_the_corpus_not_the_library(client):
    test_client, store = client
    corpus = make_corpus(store, ['AAAA0001', 'BBBB0002'])
    response = test_client.get('/api/map?corpus_id=%s&k=2&cluster_mode=kmeans' % corpus['id'])
    assert response.status_code == 200, response.text
    body = response.json()
    keys = {point['key'] for point in body['points']}
    assert keys == {'AAAA0001', 'BBBB0002'}
    assert len(body['points']) == 2


def test_the_settings_say_which_corpus_the_map_describes(client):
    test_client, store = client
    corpus = make_corpus(store, ['AAAA0001', 'BBBB0002'])
    body = test_client.get('/api/map?corpus_id=%s&k=2&cluster_mode=kmeans' % corpus['id']).json()
    assert body['settings']['corpus_id'] == corpus['id']


def test_without_a_corpus_the_map_is_the_library(client):
    test_client, _ = client
    body = test_client.get('/api/map?k=2&cluster_mode=kmeans').json()
    assert len(body['points']) == 4
    assert body['settings']['corpus_id'] == ''


def test_an_unknown_corpus_says_so(client):
    test_client, _ = client
    response = test_client.get('/api/map?corpus_id=nothing&k=2')
    assert response.status_code == 404
    assert '研究集合' in response.json()['detail']


def test_a_corpus_with_no_papers_says_so(client):
    test_client, store = client
    corpus = make_corpus(store, [])
    response = test_client.get('/api/map?corpus_id=%s&k=2' % corpus['id'])
    assert response.status_code == 404


def test_two_corpora_do_not_share_a_result(client):
    """The cache key follows the material."""
    test_client, store = client
    first = make_corpus(store, ['AAAA0001', 'BBBB0002'], '一')
    second = make_corpus(store, ['CCCC0003', 'DDDD0004'], '二')
    one = test_client.get('/api/map?corpus_id=%s&k=2&cluster_mode=kmeans' % first['id']).json()
    two = test_client.get('/api/map?corpus_id=%s&k=2&cluster_mode=kmeans' % second['id']).json()
    assert {p['key'] for p in one['points']} == {'AAAA0001', 'BBBB0002'}
    assert {p['key'] for p in two['points']} == {'CCCC0003', 'DDDD0004'}


def test_reclustering_keeps_the_corpus(client):
    test_client, store = client
    corpus = make_corpus(store, ['AAAA0001', 'BBBB0002'])
    response = test_client.post('/api/map/recluster',
                                 json={'k': 2, 'cluster_mode': 'kmeans',
                                       'corpus_id': corpus['id']})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['settings']['corpus_id'] == corpus['id']
    assert {p['key'] for p in body['points']} == {'AAAA0001', 'BBBB0002'}
