"""The two new draw modes and the searchable paper picker.

- "extreme" draws from one end of the distance ordering, from a small random
  window rather than the single extreme.
- "words" turns the terms picked from the word cloud into one query.
- The picker replaces a select holding every paper in the library.
"""
import pytest
from fastapi.testclient import TestClient

from paper_roulette.app import create_app, Draw
from paper_roulette.store import Store


PAPERS = [
    {'key': 'AAAA0001', 'title': 'Joyce and the Dead', 'authors': ['A'], 'year': 2024,
     'date': '2024', 'journal': 'J', 'tags': ['现代性', '认知诗学'], 'collections': ['COLL0001'],
     'item_type': 'journalArticle', 'abstract': 'On Joyce.'},
    {'key': 'BBBB0002', 'title': 'A Book of Poetics', 'authors': ['B'], 'year': 2022,
     'date': '2022', 'journal': 'J', 'tags': ['认知诗学', '现代性'], 'collections': ['COLL0001'],
     'item_type': 'book', 'abstract': 'On poetics.'},
    {'key': 'CCCC0003', 'title': 'Machine Narration', 'authors': ['C'], 'year': 2023,
     'date': '2023', 'journal': 'J', 'tags': ['人工智能'], 'collections': ['COLL0002'],
     'item_type': 'journalArticle', 'abstract': 'On machines.'},
]


class Gateway:
    def status(self): return {'ready': True}
    def items(self, refresh=False): return PAPERS
    def collections(self): return [{'key': 'COLL0001', 'name': 'One'}]
    def paper(self, key): return next(p for p in PAPERS if p['key'] == key)
    def evidence(self, key):
        return {'key': key, 'coverage': 'abstract', 'abstract': self.paper(key)['abstract'],
                'pages': [], 'fingerprint': key}
    def semantic(self, **kwargs):
        return {'items': [], 'warnings': []}
    def semantic_tails(self, query, tail=5, allowed_keys=None, limit=1000, seed_key=''):
        self.last_query = query
        self.last_tail = tail
        self.last_allowed = allowed_keys
        ordered = sorted(allowed_keys or [p['key'] for p in PAPERS])
        rows = [{'key': key, 'distance': 0.1 + 0.1 * index}
                for index, key in enumerate(ordered)]
        return {'similar_tail': rows[:tail],
                'dissimilar_tail': list(reversed(rows[-tail:])),
                'scored_items': len(rows), 'matched_items': len(rows),
                'closest_distance': rows[0]['distance'], 'farthest_distance': rows[-1]['distance'],
                'tail_size': tail, 'query_source': 'configured_query_embedding'}


class Analyzer:
    def status(self): return {'ready': True, 'model': 'test', 'provider': 'test'}
    def analyze(self, paper, evidence, **kwargs):
        return {'title': paper['title'], 'coverage': 'abstract', 'source_keys': [paper['key']],
                'sections': [{'heading': '核心问题', 'claims': []}]}
    def synthesize(self, cards, **kwargs):
        return {'title': 'Synthesis', 'cards': cards, 'sections': [],
                'source_keys': [k for c in cards for k in c.get('source_keys', [])]}


@pytest.fixture
def client(tmp_path):
    gateway = Gateway()
    app = create_app(gateway, Analyzer(), Store(tmp_path / 'test.sqlite'))
    with TestClient(app) as client:
        client.headers['X-Paper-Token'] = client.get('/api/bootstrap').json()['token']
        client.gateway = gateway
        yield client
    app.state.pool.shutdown(wait=True)


def test_the_extreme_mode_needs_an_idea(client):
    response = client.post('/api/draw', json={'mode': 'extreme', 'query': '  '})
    assert response.status_code == 422
    assert '想法' in response.json()['detail']


def test_the_extreme_mode_only_accepts_the_two_directions(client):
    response = client.post('/api/draw', json={'mode': 'extreme', 'query': 'x', 'extreme': 'sideways'})
    assert response.status_code == 422


def test_drawing_the_most_similar_paper(client):
    """The near tail is drawn from, and it is a random pick within it."""
    drawn = set()
    for _ in range(12):
        response = client.post('/api/draw', json={'mode': 'extreme', 'query': '叙述者视角',
                                                  'extreme': 'similar', 'tail': 2})
        assert response.status_code == 200, response.text
        body = response.json()
        drawn.add(body['paper']['key'])
        assert body['candidates'] == 2
        assert abs(body['semantic']['closest_distance'] - 0.1) < 1e-9
    # The tail holds the two nearest papers, and not the farthest one.
    assert drawn <= {'AAAA0001', 'BBBB0002'}
    assert 'CCCC0003' not in drawn


def test_drawing_the_most_dissimilar_paper(client):
    """The far tail is drawn from, and it is a random pick within it."""
    drawn = set()
    for _ in range(12):
        response = client.post('/api/draw', json={'mode': 'extreme', 'query': '叙述者视角',
                                                  'extreme': 'dissimilar', 'tail': 2})
        assert response.status_code == 200, response.text
        body = response.json()
        drawn.add(body['paper']['key'])
        assert abs(body['semantic']['farthest_distance'] - 0.3) < 1e-9
    # The tail holds the two farthest papers, and neither of the nearest ones.
    assert drawn <= {'CCCC0003', 'BBBB0002'}
    assert 'AAAA0001' not in drawn


def test_the_query_reaches_the_gateway(client):
    client.post('/api/draw', json={'mode': 'extreme', 'query': '读者如何判断作者身份',
                                   'extreme': 'similar', 'tail': 3})
    assert client.gateway.last_query == '读者如何判断作者身份'
    assert client.gateway.last_tail == 3


def test_the_draw_is_recorded_with_its_direction(client):
    client.post('/api/draw', json={'mode': 'extreme', 'query': 'x', 'extreme': 'dissimilar'})
    history = client.get('/api/discoveries').json()['history']
    draw = next(row for row in history if row['kind'] == 'draw')
    assert draw['payload']['mode'] == 'extreme'
    assert draw['payload']['direction'] == 'dissimilar'


def test_the_words_mode_needs_at_least_one_term(client):
    response = client.post('/api/draw', json={'mode': 'words', 'terms': []})
    assert response.status_code == 422
    assert '点选' in response.json()['detail']


def test_picked_terms_become_one_query(client):
    response = client.post('/api/draw', json={'mode': 'words', 'terms': ['认知诗学', '现代性'],
                                              'tail': 2})
    assert response.status_code == 200, response.text
    assert client.gateway.last_query == '认知诗学 现代性'
    assert response.json()['paper']['key'] in ('AAAA0001', 'BBBB0002')


def test_repeated_terms_are_collapsed(client):
    client.post('/api/draw', json={'mode': 'words', 'terms': ['认知诗学', '认知诗学', '现代性']})
    assert client.gateway.last_query == '认知诗学 现代性'


def test_the_words_endpoint_lists_the_library_vocabulary(client):
    response = client.get('/api/words')
    assert response.status_code == 200, response.text
    body = response.json()
    terms = {row['term'] for row in body['terms']}
    assert '认知诗学' in terms
    assert body['total_papers'] == 3


def test_the_draw_model_accepts_the_new_fields():
    params = Draw(mode='extreme', query='x', extreme='dissimilar', tail=7, terms=['a', 'b'])
    assert params.extreme == 'dissimilar'
    assert params.tail == 7
    assert params.terms == ['a', 'b']


def test_the_tail_is_bounded():
    with pytest.raises(Exception):
        Draw(mode='extreme', query='x', tail=0)
    with pytest.raises(Exception):
        Draw(mode='extreme', query='x', tail=1000)
