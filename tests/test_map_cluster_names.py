"""Renaming a partition, and the name surviving a refresh.

The model's name is a suggestion. An edit is the user's, and a later
computation of the map must not take it back.
"""
import base64

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from paper_roulette import map_routes
from paper_roulette.store import Store


LIBRARY = [{'key': 'AAAA000%d' % index, 'title': 'Paper %d' % index, 'doi': '',
            'year': 2020 + index, 'item_type': 'journalArticle', 'journal': 'J',
            'tags': ['t%d' % index], 'abstract': 'An abstract for paper %d.' % index,
            'collections': []} for index in range(1, 7)]


class StubGateway:
    library = {'type': 'user', 'id': 0}

    def items(self, refresh=False):
        return [dict(paper) for paper in LIBRARY]


class StubAnalyzer:
    """A model that always names a partition the same way."""

    def __init__(self):
        self.calls = 0

    def status(self):
        return {'ready': True, 'model': 'stub-model'}

    def call_json(self, task, data, **kwargs):
        self.calls += 1
        return {'topic_label': '模型给的名字 %d' % data['partition'],
                'summary': '模型的说明。', 'keywords': ['a', 'b'],
                'coherence': 0.5, 'evidence_level': 'partially_supported'}


def fake_payload(allowed=None):
    keys = [p['key'] for p in LIBRARY]
    if allowed is not None:
        wanted = set(allowed)
        keys = [key for key in keys if key in wanted]
    rng = np.random.default_rng(7)
    matrix = rng.normal(size=(len(keys), 8)).astype(np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    return {'keys': keys,
            'vectors': base64.b64encode(matrix.tobytes()).decode(),
            'spreads': base64.b64encode(np.zeros(len(keys), dtype=np.float32).tobytes()).decode(),
            'dimensions': 8, 'stats': {'chunks': len(keys), 'dimensions': 8}, 'warnings': []}


@pytest.fixture
def client(tmp_path):
    analyzer = StubAnalyzer()
    store = Store(tmp_path / 'test.sqlite')
    app = FastAPI()
    map_routes.register(app, StubGateway(), store,
                        runner=lambda config, request: fake_payload(request.get('allowed_keys')),
                        analyzer=analyzer)
    with TestClient(app) as test_client:
        test_client.analyzer = analyzer
        yield test_client


def load(test_client, refresh=False):
    url = '/api/map?k=3&cluster_mode=kmeans' + ('&refresh=true' if refresh else '')
    response = test_client.get(url)
    assert response.status_code == 200, response.text
    return response.json()


def first_named(test_client):
    body = load(test_client)
    cluster = next(row for row in body['clusters'] if row.get('profile'))
    return cluster['id'], cluster['profile']


def test_the_partitions_come_back_named(client):
    body = load(client)
    named = [row for row in body['clusters'] if (row.get('profile') or {}).get('topic_label')]
    assert named
    assert all((row.get('profile') or {}).get('topic_label') for row in body['clusters'])


def test_the_name_reaches_the_cluster_the_interface_reads(client):
    body = load(client)
    for row in body['clusters']:
        profile = row.get('profile')
        assert profile, '分区 %s 没有名字' % row['id']
        assert profile['topic_label']


def test_the_profile_carries_its_own_cache_key(client):
    """So an edit writes to the same place instead of guessing."""
    _, profile = first_named(client)
    assert profile.get('cache_key')


def test_the_diagnostics_say_how_many_were_named(client):
    body = load(client)
    assert body['stats']['cluster_profiles']['named'] == len(body['clusters'])


def test_a_failing_model_is_reported_not_swallowed(client, monkeypatch):
    """A partition that comes back unnamed with no reason is a defect."""
    def explode(*args, **kwargs):
        raise RuntimeError('模型拒绝服务')
    monkeypatch.setattr(client.analyzer, 'call_json', explode)
    body = load(client, refresh=True)
    assert not any(row.get('profile') for row in body['clusters'])
    warnings = ' '.join(body['stats'].get('warnings') or [])
    assert '分区命名失败' in warnings
    assert '模型拒绝服务' in warnings


def test_renaming_keeps_the_users_wording(client):
    cluster_id, _ = first_named(client)
    response = client.post('/api/map/cluster-name',
                           json={'cluster_id': cluster_id, 'topic_label': '我改的名字'})
    assert response.status_code == 200, response.text
    assert response.json()['profile']['topic_label'] == '我改的名字'
    assert response.json()['profile']['edited_by_user'] is True


def test_a_rename_survives_a_refresh(client):
    """The next computation must not take the user's name back."""
    cluster_id, _ = first_named(client)
    client.post('/api/map/cluster-name',
                json={'cluster_id': cluster_id, 'topic_label': '我改的名字'})
    body = load(client, refresh=True)
    row = next(row for row in body['clusters'] if row['id'] == cluster_id)
    assert row['profile']['topic_label'] == '我改的名字'


def test_a_rename_does_not_ask_the_model_again(client):
    cluster_id, _ = first_named(client)
    before = client.analyzer.calls
    client.post('/api/map/cluster-name',
                json={'cluster_id': cluster_id, 'topic_label': '我改的名字'})
    load(client, refresh=True)
    assert client.analyzer.calls == before


def test_an_empty_name_is_refused(client):
    cluster_id, _ = first_named(client)
    assert client.post('/api/map/cluster-name',
                       json={'cluster_id': cluster_id, 'topic_label': '   '}).status_code == 422


def test_a_missing_partition_is_refused(client):
    first_named(client)
    assert client.post('/api/map/cluster-name',
                       json={'cluster_id': 99, 'topic_label': 'X'}).status_code == 404


def test_a_bad_partition_number_is_refused(client):
    first_named(client)
    assert client.post('/api/map/cluster-name',
                       json={'cluster_id': 'nonsense', 'topic_label': 'X'}).status_code == 422


def test_an_overlong_name_is_refused(client):
    cluster_id, _ = first_named(client)
    assert client.post('/api/map/cluster-name',
                       json={'cluster_id': cluster_id,
                             'topic_label': 'x' * 200}).status_code == 422


def test_renaming_before_the_map_exists_is_refused(tmp_path):
    app = FastAPI()
    map_routes.register(app, StubGateway(), Store(tmp_path / 'empty.sqlite'),
                        runner=lambda config, request: fake_payload(),
                        analyzer=StubAnalyzer())
    with TestClient(app) as test_client:
        response = test_client.post('/api/map/cluster-name',
                                    json={'cluster_id': 0, 'topic_label': 'X'})
    assert response.status_code == 409


def test_an_edit_leaves_the_summary_alone(client):
    cluster_id, profile = first_named(client)
    answer = client.post('/api/map/cluster-name',
                         json={'cluster_id': cluster_id, 'topic_label': '我改的名字'}).json()
    assert answer['profile']['summary'] == profile['summary']
    assert answer['profile']['keywords'] == profile['keywords']
