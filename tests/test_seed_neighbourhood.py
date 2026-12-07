"""The seed's vector, and the tails around it.

Two bugs, both of the kind that no test had exercised:

* The draw removed the seed from the set of keys whose vectors are read —
  and that set is where `semantic()` finds the vector it uses as the
  query. So the lookup found nothing and reported "this paper is not in
  the index" about a paper that is, with twenty chunks. The exclusion list
  made it worse: a reader draws a paper and then explores from it, and the
  drawn paper is excluded for the rest of the round.

* `找更远的` was a fixed distance floor of 1.0. This library's cosine
  distances sit around 0.39 with a maximum near 0.72, so the direction
  could only ever fail. Both directions from a paper are tail windows now,
  which is what the idea entrance already used.
"""
import pytest
from fastapi.testclient import TestClient

from paper_roulette.app import create_app, cached_tails
from paper_roulette.store import Store
from paper_roulette.zotero import IntegrationError

PAPERS = [
    {'key': 'AAAA0001', 'title': 'Seed', 'authors': ['A'], 'abstract': '', 'year': 2024,
     'date': '2024', 'journal': '', 'tags': [], 'collections': [], 'item_type': 'journalArticle'},
    {'key': 'AAAA0002', 'title': 'Near', 'authors': ['B'], 'abstract': '', 'year': 2024,
     'date': '2024', 'journal': '', 'tags': [], 'collections': [], 'item_type': 'journalArticle'},
    {'key': 'AAAA0003', 'title': 'Far', 'authors': ['C'], 'abstract': '', 'year': 2024,
     'date': '2024', 'journal': '', 'tags': [], 'collections': [], 'item_type': 'journalArticle'},
]


class Gateway:
    """A gateway that remembers what it was asked for."""

    def __init__(self):
        self.tail_calls = []
        self.seed_missing = False

    def status(self):
        return {'ready': True}

    def items(self, refresh=False):
        return PAPERS

    def collections(self):
        return []

    def paper(self, key):
        return next(p for p in PAPERS if p['key'] == key)

    def evidence(self, key):
        return {'key': key, 'coverage': 'abstract', 'abstract': '', 'pages': [],
                'fingerprint': key}

    def semantic(self, **kwargs):
        keys = [k for k in kwargs.get('allowed_keys') or [] if k != kwargs.get('seed_key')]
        return {'items': [{'key': k, 'distance': .2} for k in keys], 'warnings': []}

    def semantic_tails(self, query, tail=5, allowed_keys=None, limit=1000, seed_key=''):
        self.tail_calls.append({'query': query, 'tail': tail,
                                'allowed_keys': list(allowed_keys or []), 'seed_key': seed_key})
        if seed_key and self.seed_missing:
            raise IntegrationError('这篇论文还不在语义索引里，无法用它做种子。', 'seed_not_indexed')
        keys = [k for k in (allowed_keys or []) if k != seed_key]
        rows = [{'key': k, 'distance': i / 10.0} for i, k in enumerate(keys)]
        return {'items': rows, 'similar_tail': rows[:tail],
                'dissimilar_tail': list(reversed(rows[-tail:])), 'tail_size': tail,
                'warnings': []}


class Analyzer:
    def status(self):
        return {'ready': True, 'model': 'test', 'provider': 'test'}


@pytest.fixture
def client(tmp_path):
    gateway = Gateway()
    app = create_app(gateway, Analyzer(), Store(tmp_path / 'test.sqlite'))
    with TestClient(app) as client:
        client.headers['X-Paper-Token'] = client.get('/api/bootstrap').json()['token']
        client.gateway = gateway
        yield client
    app.state.pool.shutdown(wait=True)


# --- the seed is read, whatever else says otherwise -------------------------

def test_the_seed_is_read_even_when_it_is_excluded(client):
    """The flow the feature is for: draw a paper, then explore from it."""
    response = client.post('/api/draw', json={
        'mode': 'extreme', 'extreme': 'similar', 'seed_key': 'AAAA0001',
        'exclude': ['AAAA0001'], 'tail': 2})
    assert response.status_code == 200, response.text
    call = client.gateway.tail_calls[-1]
    assert 'AAAA0001' in call['allowed_keys'], '种子的向量没有被读到'


def test_the_seed_is_not_drawn_as_its_own_neighbour(client):
    """Its distance to itself is zero, which is not a near neighbour."""
    for _ in range(12):
        response = client.post('/api/draw', json={
            'mode': 'extreme', 'extreme': 'similar', 'seed_key': 'AAAA0001', 'tail': 2})
        assert response.status_code == 200
        assert response.json()['paper']['key'] != 'AAAA0001'


def test_the_two_directions_around_a_seed_differ(client):
    near = client.post('/api/draw', json={
        'mode': 'extreme', 'extreme': 'similar', 'seed_key': 'AAAA0001', 'tail': 1}).json()
    far = client.post('/api/draw', json={
        'mode': 'extreme', 'extreme': 'dissimilar', 'seed_key': 'AAAA0001', 'tail': 1}).json()
    assert near['paper']['distance'] < far['paper']['distance']


def test_a_seed_needs_no_text(client):
    """The reference is the paper, so a query is not required."""
    response = client.post('/api/draw', json={
        'mode': 'extreme', 'extreme': 'similar', 'seed_key': 'AAAA0001', 'tail': 2})
    assert response.status_code == 200


def test_neither_a_seed_nor_a_text_is_refused(client):
    response = client.post('/api/draw', json={'mode': 'extreme', 'extreme': 'similar'})
    assert response.status_code == 422
    assert '种子' in response.json()['detail']


def test_a_seed_that_is_not_indexed_says_so(client):
    """Not a service outage: the answer is to index it or pick another."""
    client.gateway.seed_missing = True
    response = client.post('/api/draw', json={
        'mode': 'extreme', 'extreme': 'similar', 'seed_key': 'AAAA0001', 'tail': 2})
    assert response.status_code == 422, response.text
    assert '索引' in response.json()['detail']


# --- the cache knows which question it answered -----------------------------

def test_the_tail_cache_key_includes_the_seed():
    """Two seeds are two questions; one entry for both answers wrongly."""

    class State:
        def __init__(self):
            self.semantic_cache = {}
            self.semantic_cache_ttl = 900

    import threading

    class App:
        def __init__(self):
            self.state = State()
            self.state.lock = threading.Lock()

    app = App()
    gateway = Gateway()
    cached_tails(app, gateway, '', 2, ['AAAA0002', 'AAAA0003'], 900, seed_key='AAAA0001')
    cached_tails(app, gateway, '', 2, ['AAAA0002', 'AAAA0003'], 900, seed_key='AAAA0001')
    assert len(gateway.tail_calls) == 1, '同一个种子问了两次，应该用缓存'

    cached_tails(app, gateway, '', 2, ['AAAA0002', 'AAAA0003'], 900, seed_key='AAAA0009')
    assert len(gateway.tail_calls) == 2, '换了种子却复用了同一个缓存条目'
    assert gateway.tail_calls[-1]['seed_key'] == 'AAAA0009'
