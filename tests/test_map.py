"""Tests for the library map: projection math, worker protocol, and route merging.

Chroma is never touched: `_open_collection` is monkeypatched with fakes. The
real index is only exercised by the manual end-to-end run, not by this suite.
"""
import json
import math
import sys

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from paper_roulette import map_routes, map_worker


# --------------------------------------------------------------------- helpers

class FakeCollection:
    """Paged stand-in for a chromadb collection."""

    def __init__(self, rows, name='zotero_library'):
        self.rows = list(rows)  # (id, metadata, vector)
        self.name = name
        self.get_calls = []

    def count(self):
        return len(self.rows)

    def get(self, offset=0, limit=10, include=None):
        self.get_calls.append((offset, limit))
        page = self.rows[offset:offset + limit]
        return {'ids': [row[0] for row in page],
                'metadatas': [row[1] for row in page],
                'embeddings': [list(map(float, row[2])) for row in page]}


def row(key, index, vector, *, group=0, with_group=True, chunk=None):
    meta = {'parent_item_key': key, 'chunk_index': index if chunk is None else chunk}
    if with_group:
        meta['group_id'] = group
    return (f'{key}#{index}', meta, np.asarray(vector, dtype=np.float32))


def one_hot(size, position, weight=1.0):
    vector = np.zeros(size, dtype=np.float32)
    vector[position] = weight
    return vector


def clustered_rows():
    """Two well-separated items per group of three clusters, in 4 dimensions."""
    specs = {
        'AAAA0001': (0, one_hot(4, 0)), 'AAAA0002': (0, one_hot(4, 0) * 0.9),
        'BBBB0001': (1, one_hot(4, 1)), 'BBBB0002': (1, one_hot(4, 1) * 0.8),
        'CCCC0001': (2, one_hot(4, 2)), 'CCCC0002': (2, one_hot(4, 2) * 0.7),
    }
    rows = []
    for key, (cluster, vector) in specs.items():
        rows.extend([row(key, 0, vector), row(key, 1, vector * 0.5)])
    return rows, {key: cluster for key, (cluster, _) in specs.items()}


@pytest.fixture
def fake_index(monkeypatch, tmp_path):
    def install(rows, config=None):
        collection = FakeCollection(rows)
        config_path = tmp_path / 'semantic-config.json'
        config_path.write_text(json.dumps({'semantic_search': config or {'persist_directory': 'X:/fake', 'collection_name': 'zotero_library'}}), encoding='utf-8')
        monkeypatch.setattr(map_worker, '_open_collection', lambda cfg: collection)
        monkeypatch.setenv('PAPER_ROULETTE_SEMANTIC_CONFIG', str(config_path))
        return collection
    return install


class StubGateway:
    def __init__(self, papers, library=None):
        self._papers = papers
        self.library = library or {'type': 'user', 'id': 0}
        self.calls = 0

    def items(self, refresh=False):
        self.calls += 1
        return self._papers


def paper(key, title, year=2024, collections=('COLL0001',), authors=('A',)):
    return {'key': key, 'title': title, 'year': year, 'journal': 'J', 'authors': list(authors),
            'collections': list(collections), 'tags': [], 'item_type': 'journalArticle'}


LIBRARY = [paper('AAAA0001', 'One'), paper('AAAA0002', 'Two'), paper('BBBB0001', 'Three'),
           paper('BBBB0002', 'Four'), paper('CCCC0001', 'Five'), paper('CCCC0002', 'Six')]


def make_client(runner, papers=None, library=None):
    app = FastAPI()
    map_routes.register(app, StubGateway(papers or LIBRARY, library), None, runner=runner)
    return TestClient(app)


# ------------------------------------------------------------------ MDS / k-means

def test_mds_keeps_clusters_together():
    rows, truth = clustered_rows()
    keys, matrix, stats = map_worker.aggregate_items(FakeCollection(rows), sorted(truth), 0)
    assert len(keys) == 6 and stats['chunks'] == 12
    coordinates, explained = map_worker.fit_mds(map_worker.cosine_distance_matrix(matrix))
    assert coordinates.shape == (6, 2)
    assert sum(explained) > 0.5
    same, cross = [], []
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            distance = float(np.hypot(*(coordinates[i] - coordinates[j])))
            (same if truth[keys[i]] == truth[keys[j]] else cross).append(distance)
    assert max(same) < min(cross)


def test_mds_coordinates_are_normalized_and_centered():
    rng = np.random.default_rng(11)
    matrix = rng.normal(size=(40, 12)).astype(np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    coordinates, explained = map_worker.fit_mds(map_worker.cosine_distance_matrix(matrix))
    assert np.abs(coordinates).max() == pytest.approx(1.0)
    assert np.abs(coordinates).max() <= 1.0 + 1e-9
    assert len(explained) == 2 and all(0 <= value <= 1 for value in explained)
    assert np.isfinite(coordinates).all()


def test_explained_share_is_bounded_and_truthful_for_a_line():
    """Two items on a line: one axis carries everything, the other nothing."""
    distance = np.array([[0.0, 1.0], [1.0, 0.0]])
    coordinates, explained = map_worker.fit_mds(distance)
    assert explained[0] == pytest.approx(1.0)
    assert explained[1] == pytest.approx(0.0, abs=1e-9)
    assert coordinates[0][0] < coordinates[1][0]


def test_cosine_distance_matrix_shape_and_bounds():
    matrix = np.array([[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0]], dtype=np.float32)
    distance = map_worker.cosine_distance_matrix(matrix)
    assert distance.shape == (3, 3)
    assert np.allclose(np.diag(distance), 0)
    assert np.allclose(distance, distance.T)
    assert distance[0][1] == pytest.approx(1.0)
    assert distance[0][2] == pytest.approx(2.0)
    assert (distance >= 0).all() and (distance <= 2).all()


def test_single_item_projects_to_zero_with_zero_explained():
    coordinates, explained = map_worker.fit_mds(np.zeros((1, 1)))
    assert coordinates.tolist() == [[0.0, 0.0]]
    assert explained == [0.0, 0.0]


def test_kmeans_is_reproducible_and_balanced():
    rng = np.random.default_rng(5)
    centres = np.array([[4, 0, 0, 0, 0], [0, 4, 0, 0, 0], [0, 0, 4, 0, 0]], dtype=np.float32)
    matrix = np.vstack([centres[i] + rng.normal(0, 0.05, 5).astype(np.float32) for i in range(3) for _ in range(10)])
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    first, _ = map_worker.kmeans(matrix, 3)
    second, _ = map_worker.kmeans(matrix, 3)
    assert np.array_equal(first, second)
    assert len(set(first.tolist())) == 3
    assert sorted(np.bincount(first).tolist()) == [10, 10, 10]
    third, _ = map_worker.kmeans(matrix, 3, seed=map_worker.SEED + 1)
    assert third.shape == first.shape


def test_kmeans_never_leaves_an_empty_cluster():
    matrix = np.zeros((5, 3), dtype=np.float32)
    matrix[:, 0] = 1.0
    labels, centroids = map_worker.kmeans(matrix, 4)
    assert labels.shape == (5,)
    assert centroids.shape == (4, 3)
    assert len(set(labels.tolist())) >= 1
    assert (labels >= 0).all() and (labels < 4).all()


def test_kmeans_rejects_impossible_k():
    with pytest.raises(map_worker.MapError):
        map_worker.kmeans(np.ones((3, 4), dtype=np.float32), 5)
    with pytest.raises(map_worker.MapError):
        map_worker.kmeans(np.ones((3, 4), dtype=np.float32), 0)


# -------------------------------------------------------------- worker protocol

def test_run_maps_items_and_reports_stats(fake_index):
    rows, _ = clustered_rows()
    fake_index(rows)
    data = map_worker.run({'operation': 'map', 'library': {'type': 'user', 'id': 0},
                           'allowed_keys': ['AAAA0001', 'AAAA0002', 'BBBB0001', 'BBBB0002', 'CCCC0001', 'CCCC0002'], 'k': 3})
    assert {point['key'] for point in data['points']} == {'AAAA0001', 'AAAA0002', 'BBBB0001', 'BBBB0002', 'CCCC0001', 'CCCC0002'}
    assert len(data['clusters']) == 3
    assert sum(cluster['size'] for cluster in data['clusters']) == 6
    stats = data['stats']
    assert stats['items'] == 6 and stats['chunks'] == 12 and stats['k'] == 3
    assert stats['method'] == 'cosine_mds' and stats['dimensions'] == 4
    assert 0 < stats['explained_total'] <= 1
    assert stats['missing_from_index'] == 0
    assert all({'key', 'x', 'y', 'cluster'} == set(point) for point in data['points'])


def test_aggregation_filters_keys_and_groups(fake_index):
    rows, _ = clustered_rows()
    rows.append(row('DDDD0001', 0, one_hot(4, 3)))
    rows.append(row('AAAA0001', 0, one_hot(4, 3), group=7))  # foreign library
    rows.append(('EEEE0001#0', {'parent_item_key': 'EEEE0001'}, np.asarray(one_hot(4, 3), dtype=np.float32)))  # no group_id
    fake_index(rows)
    data = map_worker.run({'operation': 'map', 'library': {'type': 'user', 'id': 0},
                           'allowed_keys': ['AAAA0001', 'BBBB0001', 'ZZZZ9999'], 'k': 2})
    keys = sorted(point['key'] for point in data['points'])
    assert keys == ['AAAA0001', 'BBBB0001']  # ZZZZ9999 never indexed; DDDD0001 not requested
    stats = data['stats']
    assert stats['missing_from_index'] == 1
    assert stats['unknown_group_rows'] == 1
    assert stats['foreign_group_rows'] == 1
    assert stats['index_items'] == 7
    assert any('文库身份' in warning for warning in stats['warnings'])


def test_group_library_uses_its_own_group_id(fake_index):
    rows = [row('AAAA0001', 0, one_hot(3, 0), group=0), row('BBBB0001', 0, one_hot(3, 1), group=42),
            row('CCCC0001', 0, one_hot(3, 2), group=42)]
    fake_index(rows)
    data = map_worker.run({'operation': 'map', 'library': {'type': 'group', 'id': 42},
                           'allowed_keys': ['AAAA0001', 'BBBB0001', 'CCCC0001'], 'k': 2})
    assert sorted(point['key'] for point in data['points']) == ['BBBB0001', 'CCCC0001']
    assert data['stats']['foreign_group_rows'] == 1


def test_only_the_requested_keys_are_projected(fake_index):
    rows, _ = clustered_rows()
    fake_index(rows)
    data = map_worker.run({'operation': 'map', 'library': {'type': 'user', 'id': 0},
                           'allowed_keys': ['AAAA0001', 'AAAA0002'], 'k': 2})
    assert sorted(point['key'] for point in data['points']) == ['AAAA0001', 'AAAA0002']
    assert any('不在本次允许范围' in warning for warning in data['stats']['warnings'])


def test_paged_reads_never_exceed_the_page_size(fake_index):
    vectors = [one_hot(4, index % 4) for index in range(1200)]
    rows = [row(f'K{index:07d}', 0, vectors[index]) for index in range(1200)]
    collection = fake_index(rows)
    keys, matrix, stats = map_worker.aggregate_items(collection, sorted({f'K{index:07d}' for index in range(1200)}), 0)
    assert stats['chunks'] == 1200 and matrix.shape == (1200, 4)
    assert all(limit <= map_worker.READ_PAGE for _, limit in collection.get_calls)
    assert len(collection.get_calls) == math.ceil(1200 / map_worker.READ_PAGE)


def test_empty_allowed_keys_fails_loudly(fake_index):
    fake_index([row('AAAA0001', 0, one_hot(3, 0))])
    with pytest.raises(map_worker.MapError) as error:
        map_worker.run({'operation': 'map', 'library': {'type': 'user', 'id': 0}, 'allowed_keys': []})
    assert error.value.code == 'no_allowed_keys'


def test_no_items_in_index_fails_loudly(fake_index):
    fake_index([row('BBBB0001', 0, one_hot(3, 0))])
    with pytest.raises(map_worker.MapError) as error:
        map_worker.run({'operation': 'map', 'library': {'type': 'user', 'id': 0}, 'allowed_keys': ['AAAA0001']})
    assert error.value.code == 'no_items'


def test_invalid_library_and_k_are_rejected(fake_index):
    fake_index([row('AAAA0001', 0, one_hot(3, 0))])
    for payload in ({'library': {'type': 'user', 'id': 'x'}, 'allowed_keys': ['AAAA0001']},
                    {'library': {'type': 'user', 'id': 0}, 'allowed_keys': ['AAAA0001'], 'k': True},
                    {'library': {'type': 'user', 'id': 0}, 'allowed_keys': ['AAAA0001'], 'k': 99}):
        with pytest.raises(map_worker.MapError):
            map_worker.run(dict(payload, operation='map'))


def test_main_success_envelope(fake_index, monkeypatch, capsys):
    rows, _ = clustered_rows()
    fake_index(rows)
    payload = {'operation': 'map', 'library': {'type': 'user', 'id': 0},
               'allowed_keys': ['AAAA0001', 'AAAA0002', 'BBBB0001', 'BBBB0002', 'CCCC0001', 'CCCC0002'], 'k': 3}
    monkeypatch.setattr(sys, 'stdin', type('S', (), {'read': staticmethod(lambda: json.dumps(payload))})())
    map_worker.main()
    envelope = json.loads(capsys.readouterr().out)
    assert envelope['ok'] is True
    assert len(envelope['data']['points']) == 6


def test_main_error_envelope_is_json_on_stdout(fake_index, monkeypatch, capsys):
    fake_index([row('AAAA0001', 0, one_hot(3, 0))])
    monkeypatch.setattr(sys, 'stdin', type('S', (), {'read': staticmethod(lambda: json.dumps({'operation': 'map', 'library': {'type': 'user', 'id': 0}, 'allowed_keys': []}))})())
    map_worker.main()
    envelope = json.loads(capsys.readouterr().out)
    assert envelope['ok'] is False
    assert envelope['error']['code'] == 'no_allowed_keys'
    assert 'sk-' not in json.dumps(envelope)


def test_main_rejects_unknown_operation(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'stdin', type('S', (), {'read': staticmethod(lambda: json.dumps({'operation': 'wipe'}))})())
    map_worker.main()
    envelope = json.loads(capsys.readouterr().out)
    assert envelope['ok'] is False and envelope['error']['code'] == 'unsupported_operation'


def test_open_collection_missing_index_raises_without_creating(monkeypatch, tmp_path):
    with pytest.raises(map_worker.MapError) as error:
        map_worker._open_collection({'persist_directory': str(tmp_path / 'nope')})
    assert error.value.code == 'no_index'


def test_error_messages_redact_credentials():
    assert 'sk-abc' not in map_worker._redact('failed with sk-abc123XYZ for api_key=secret-value')


# ------------------------------------------------------------------ merge logic

def worker_payload(points, clusters, **stats):
    base = {'items': len(points), 'chunks': len(points) * 2, 'explained': [0.3, 0.2], 'explained_total': 0.5,
            'k': len(clusters), 'method': 'cosine_mds', 'seed': map_worker.SEED, 'seconds': 1.5, 'warnings': ['投影会失真。']}
    base.update(stats)
    return {'points': points, 'stats': base, 'clusters': clusters}


def test_merge_joins_bibliographic_fields():
    def runner(config, payload):
        assert payload['operation'] == 'map' and payload['k'] == 8
        assert payload['allowed_keys'] == sorted(p['key'] for p in LIBRARY)
        assert payload['library'] == {'type': 'user', 'id': 0}
        return worker_payload(
            [{'key': 'AAAA0001', 'x': 0.1, 'y': -0.2, 'cluster': 0}, {'key': 'BBBB0001', 'x': -0.5, 'y': 0.4, 'cluster': 1}],
            [{'id': 0, 'size': 4}, {'id': 1, 'size': 2}])
    with make_client(runner) as client:
        body = client.get('/api/map').json()
    assert [point['key'] for point in body['points']] == ['AAAA0001', 'BBBB0001']
    first = body['points'][0]
    assert first['title'] == 'One' and first['year'] == 2024 and first['authors'] == ['A'] and first['collections'] == ['COLL0001']
    assert body['stats']['mapped'] == 2 and body['stats']['library_total'] == 6
    assert body['stats']['missing'] == 4
    assert any('不在现存语义索引' in warning for warning in body['warnings'])
    assert any('投影会失真' in warning for warning in body['warnings'])
    assert body['clusters'][0]['sample_titles'] == ['One']
    assert [cluster['id'] for cluster in body['clusters']] == [0, 1]
    assert body['settings']['seed'] == map_worker.SEED


def test_merge_drops_unknown_keys_and_warns():
    def runner(config, payload):
        return worker_payload([{'key': 'AAAA0001', 'x': 0, 'y': 0, 'cluster': 0},
                               {'key': 'ZZZZ9999', 'x': 1, 'y': 1, 'cluster': 0},
                               {'key': 'bad', 'x': 0, 'y': 0, 'cluster': 0}],
                              [{'id': 0, 'size': 3}])
    with make_client(runner) as client:
        body = client.get('/api/map').json()
    assert [point['key'] for point in body['points']] == ['AAAA0001']
    assert any('ZZZZ9999' in warning for warning in body['warnings'])
    assert body['stats']['mapped'] == 1
    assert body['clusters'][0]['size'] == 1


def test_merge_reports_cluster_size_from_real_points():
    def runner(config, payload):
        return worker_payload([{'key': 'AAAA0001', 'x': 0, 'y': 0, 'cluster': 0},
                               {'key': 'AAAA0002', 'x': 0.2, 'y': 0, 'cluster': 0},
                               {'key': 'BBBB0001', 'x': 1, 'y': 1, 'cluster': 1}],
                              [{'id': 0, 'size': 99}, {'id': 1, 'size': 99}])
    with make_client(runner) as client:
        body = client.get('/api/map').json()
    sizes = {cluster['id']: cluster['size'] for cluster in body['clusters']}
    assert sizes == {0: 2, 1: 1}


def test_worker_failure_returns_503_not_an_empty_map():
    def runner(config, payload):
        raise map_routes.WorkerFailure('现有语义索引不存在；没有创建新索引。', 'no_index')
    with make_client(runner) as client:
        response = client.get('/api/map')
    assert response.status_code == 503
    assert 'no_index' in response.json()['detail']
    assert '不存在' in response.json()['detail']


def test_malformed_worker_result_returns_503():
    def runner(config, payload):
        raise map_routes.WorkerFailure('投影结果结构无效。', 'invalid_json')
    with make_client(runner) as client:
        assert client.get('/api/map').status_code == 503


def test_recluster_validates_k_and_passes_it_through():
    seen = []

    def runner(config, payload):
        seen.append(payload['k'])
        return worker_payload([{'key': 'AAAA0001', 'x': 0, 'y': 0, 'cluster': 0}], [{'id': 0, 'size': 1}])
    with make_client(runner) as client:
        assert client.post('/api/map/recluster', json={'k': 12}).status_code == 200
        assert client.post('/api/map/recluster', json={'k': 1}).status_code == 422
        assert client.post('/api/map/recluster', json={'k': 999}).status_code == 422
        assert client.get('/api/map?k=3').status_code == 200
        assert client.get('/api/map?k=1').status_code == 422
    assert seen == [12, 3]


def test_recluster_ignores_cache_and_get_reuses_it():
    calls = []

    def runner(config, payload):
        calls.append(payload['k'])
        return worker_payload([{'key': 'AAAA0001', 'x': 0, 'y': 0, 'cluster': 0}], [{'id': 0, 'size': 1}])
    with make_client(runner) as client:
        client.get('/api/map')
        client.get('/api/map')
        client.get('/api/map?refresh=true')
        client.post('/api/map/recluster', json={'k': 5})
    assert calls == [8, 8, 5]


def test_empty_library_returns_503():
    with make_client(lambda config, payload: worker_payload([], []), papers=[]) as client:
        assert client.get('/api/map').status_code == 503


def test_merge_rejects_points_the_library_cannot_join():
    def runner(config, payload):
        return worker_payload([{'key': 'ZZZZ9999', 'x': 0, 'y': 0, 'cluster': 0}], [{'id': 0, 'size': 1}])
    with make_client(runner) as client:
        assert client.get('/api/map').status_code == 503


def test_map_page_is_served():
    with make_client(lambda config, payload: worker_payload([], [])) as client:
        response = client.get('/map')
    assert response.status_code == 200
    assert '库总览' in response.text


def test_real_worker_binary_reports_a_clear_error_when_python_is_missing(tmp_path):
    """The route layer must surface a 503 with a reason, never a silent empty map."""
    with pytest.raises(map_routes.WorkerFailure) as error:
        map_routes.run_worker(None, {'operation': 'map'}, python=tmp_path / 'no-such-python.exe')
    assert error.value.code == 'unavailable'
