"""Tests for the two-stage library map pipeline.

Contract under test (the map was split in two):

- Stage one (`map_worker.py`, runs under the tool Python that owns chromadb)
  only *reads* vectors: it returns `{keys, vectors, spreads, dimensions, stats,
  warnings}` where `vectors`/`spreads` are base64 float32 blobs.
- Stage two (`map_projection.py`, runs in the app process) does the MDS/PCA/UMAP
  projection, the clustering and the fidelity metrics.
- `map_routes.py` glues the two together and never reads the index itself.

Chroma is never touched: `_open_collection` is monkeypatched with fakes, and
the route layer is driven by a fake runner that returns a synthetic vector
payload. The real index is only exercised by the manual end-to-end run.
"""
import json
import math
import sys

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from paper_roulette import map_projection, map_routes, map_worker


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


def clustered_rows(dims=4, per_cluster=2):
    """`per_cluster` items per cluster, `dims` orthonormal cluster directions."""
    specs = {}
    for cluster in range(3):
        for repeat in range(per_cluster):
            key = f'{"ABC"[cluster] * 2}{repeat + 1:04d}'
            specs[key] = (cluster, one_hot(dims, cluster) * (0.7 + 0.1 * repeat))
    rows = []
    for key, (cluster, vector) in specs.items():
        rows.extend([row(key, 0, vector), row(key, 1, vector * 0.5)])
    return rows, {key: cluster for key, (cluster, _) in specs.items()}


def blob(matrix):
    """Base64 float32 blob, the shape the worker hands to the app process."""
    return map_worker.encode_matrix(matrix)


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


def synthetic_matrix(per_cluster=4, dims=10, seed=7):
    """Three tight clusters of L2-normalised vectors."""
    rng = np.random.default_rng(seed)
    centres = np.zeros((3, dims), dtype=np.float32)
    for index in range(3):
        centres[index, index * 3:(index + 1) * 3] = 1.0
    blocks = []
    for cluster in range(3):
        noise = rng.normal(scale=0.06, size=(per_cluster, dims)).astype(np.float32)
        blocks.append(centres[cluster][None, :] + noise)
    matrix = np.vstack(blocks).astype(np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix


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


LIBRARY_KEYS = [f'AAAA{index:04d}' for index in range(1, 10)]
LIBRARY = [paper(key, f'Title {index}') for index, key in enumerate(LIBRARY_KEYS)]


def fake_payload(keys=None, dims=12, per_cluster=3):
    """A worker-shaped payload: keys + base64 vectors + base64 spreads."""
    keys = list(keys or LIBRARY_KEYS)
    matrix = synthetic_matrix(per_cluster=per_cluster, dims=dims)
    matrix = matrix[:len(keys)]
    spreads = np.linspace(0.05, 0.5, len(keys)).reshape(-1, 1).astype(np.float32)
    return {'keys': keys,
            'vectors': blob(matrix),
            'spreads': blob(spreads),
            'dimensions': dims,
            'stats': {'chunks': len(keys) * 3, 'index_total': len(keys) * 3, 'index_items': len(keys),
                      'unknown_group_rows': 0, 'foreign_group_rows': 0, 'missing_from_index': 0,
                      'dimensions': dims, 'seconds': 0.01},
            'warnings': []}


def make_client(runner, papers=None, library=None):
    app = FastAPI()
    library_papers = LIBRARY if papers is None else list(papers)
    map_routes.register(app, StubGateway(library_papers, library), None, runner=runner)
    return TestClient(app)


# ------------------------------------------------- stage one: worker reading

def test_aggregate_items_returns_four_values():
    """新契约：worker 只读向量，返回 (keys, matrix, spreads, stats)。"""
    rows, truth = clustered_rows()
    result = map_worker.aggregate_items(FakeCollection(rows), sorted(truth), 0)
    assert len(result) == 4
    keys, matrix, spreads, stats = result
    assert len(keys) == 6
    assert matrix.shape == (6, 4)
    assert spreads.shape == (6,)
    assert stats['chunks'] == 12
    assert stats['dimensions'] == 4


def test_aggregate_items_normalises_every_row():
    """每篇文献的向量必须是单位长度，否则余弦距离没有意义。"""
    rows, truth = clustered_rows()
    keys, matrix, spreads, stats = map_worker.aggregate_items(FakeCollection(rows), sorted(truth), 0)
    norms = np.linalg.norm(matrix.astype(np.float64), axis=1)
    assert np.allclose(norms, 1.0, atol=1e-5)
    assert matrix.dtype == np.float32


def test_spread_reports_internal_chunk_dispersion():
    """一篇的 chunk 越分散，spread 越大；chunk 全同则 spread 约为 0。"""
    tight = [row('AAAA0001', 0, one_hot(4, 0)), row('AAAA0001', 1, one_hot(4, 0))]
    loose = [row('BBBB0001', 0, one_hot(4, 0)), row('BBBB0001', 1, one_hot(4, 1))]
    keys, matrix, spreads, stats = map_worker.aggregate_items(
        FakeCollection(tight + loose), ['AAAA0001', 'BBBB0001'], 0)
    assert list(keys) == ['AAAA0001', 'BBBB0001']
    assert spreads[0] == pytest.approx(0.0, abs=1e-6)
    assert spreads[1] > spreads[0] + 0.5


def test_group_scoping_counts_excluded_rows():
    """没有 group_id 的块与属于别的文库的块都要被排除，并且计入统计。"""
    rows, truth = clustered_rows()
    rows.append(row('ZZZZ9999', 0, one_hot(4, 3)))
    rows.append(row('AA0001', 0, one_hot(4, 3), group=7))          # foreign library
    rows.append(('YYYY9999#0', {'parent_item_key': 'YYYY9999'}, np.asarray(one_hot(4, 3), dtype=np.float32)))
    allowed = sorted(truth)
    keys, matrix, spreads, stats = map_worker.aggregate_items(
        FakeCollection(rows), allowed, 0)
    assert list(keys) == allowed
    assert stats['unknown_group_rows'] == 1
    assert stats['foreign_group_rows'] == 1
    assert stats['missing_from_index'] == 0


def test_dimension_mismatch_is_reported_as_map_error():
    """索引里混进了不同维度的向量时必须报错，而不是悄悄截断。"""
    rows = [row('AAAA0001', 0, one_hot(4, 0)), row('BBBB0001', 0, one_hot(5, 1))]
    with pytest.raises(map_worker.MapError) as error:
        map_worker.aggregate_items(FakeCollection(rows), ['AAAA0001', 'BBBB0001'], 0)
    assert error.value.code == 'dimension_mismatch'


def test_run_returns_vectors_not_points(fake_index):
    """worker 的输出必须还是向量；投影已经搬到应用进程。"""
    rows, truth = clustered_rows()
    fake_index(rows)
    data = map_worker.run({'operation': 'map', 'library': {'type': 'user', 'id': 0},
                           'allowed_keys': sorted(truth)})
    assert 'points' not in data and 'clusters' not in data
    assert set(data) >= {'keys', 'vectors', 'spreads', 'dimensions', 'stats', 'warnings'}
    matrix = map_projection.decode_matrix(data['vectors'], data['dimensions'])
    spreads = map_projection.decode_matrix(data['spreads'], 1).reshape(-1)
    assert len(data['keys']) == matrix.shape[0] == len(spreads)
    assert matrix.shape[1] == data['dimensions'] == 4


def test_run_warns_about_unscoped_and_foreign_rows(fake_index):
    rows, truth = clustered_rows()
    rows.append(row('AAAA0001', 0, one_hot(4, 3), group=7))
    rows.append(('YYYY9999#0', {'parent_item_key': 'YYYY9999'}, np.asarray(one_hot(4, 3), dtype=np.float32)))
    fake_index(rows)
    data = map_worker.run({'operation': 'map', 'library': {'type': 'user', 'id': 0},
                           'allowed_keys': sorted(truth)})
    assert data['stats']['unknown_group_rows'] == 1
    assert data['stats']['foreign_group_rows'] == 1
    assert any('文库身份' in warning for warning in data['warnings'])
    assert any('其他文库' in warning for warning in data['warnings'])


def test_group_library_reads_its_own_group_id(fake_index):
    rows = [row('AAAA0001', 0, one_hot(3, 0), group=0),
            row('BBBB0001', 0, one_hot(3, 1), group=42),
            row('CCCC0001', 0, one_hot(3, 2), group=42)]
    fake_index(rows)
    data = map_worker.run({'operation': 'map', 'library': {'type': 'group', 'id': 42},
                           'allowed_keys': ['AAAA0001', 'BBBB0001', 'CCCC0001']})
    assert sorted(data['keys']) == ['BBBB0001', 'CCCC0001']
    assert data['stats']['foreign_group_rows'] == 1


def test_only_requested_keys_are_projected(fake_index):
    rows, truth = clustered_rows()
    fake_index(rows)
    requested = sorted(truth)[:2]
    data = map_worker.run({'operation': 'map', 'library': {'type': 'user', 'id': 0},
                           'allowed_keys': requested})
    assert sorted(data['keys']) == requested
    assert any('不在本次允许范围' in warning for warning in data['warnings'])


def test_paged_reads_never_exceed_the_page_size(fake_index):
    vectors = [one_hot(4, index % 4) for index in range(1200)]
    rows = [row(f'K{index:07d}', 0, vectors[index]) for index in range(1200)]
    collection = fake_index(rows)
    keys, matrix, spreads, stats = map_worker.aggregate_items(
        collection, sorted({f'K{index:07d}' for index in range(1200)}), 0)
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


def test_main_success_envelope(fake_index, monkeypatch, capsys):
    rows, truth = clustered_rows()
    fake_index(rows)
    payload = {'operation': 'map', 'library': {'type': 'user', 'id': 0}, 'allowed_keys': sorted(truth)}
    monkeypatch.setattr(sys, 'stdin', type('S', (), {'read': staticmethod(lambda: json.dumps(payload))})())
    map_worker.main()
    envelope = json.loads(capsys.readouterr().out)
    assert envelope['ok'] is True
    assert len(envelope['data']['keys']) == 6
    assert 'points' not in envelope['data']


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


# ------------------------------------------------------------ base64 hand-off

def test_encode_decode_matrix_roundtrip():
    """worker 编码 → 应用进程解码，数值必须完全一致。"""
    matrix = synthetic_matrix(per_cluster=3, dims=8)
    decoded = map_projection.decode_matrix(blob(matrix), matrix.shape[1])
    assert decoded.shape == matrix.shape
    assert np.allclose(decoded, matrix, atol=1e-6)
    assert decoded.dtype == np.float32


def test_decode_matrix_rejects_wrong_column_count():
    """列数对不上必须是受控的 ProjectionError，而不是裸的 numpy reshape 异常。"""
    matrix = synthetic_matrix(per_cluster=2, dims=6)
    with pytest.raises(map_projection.ProjectionError):
        map_projection.decode_matrix(blob(matrix), 5)


def test_decode_matrix_of_empty_payload_is_empty():
    assert map_projection.decode_matrix('', 4).shape == (0, 0)


def test_cosine_distance_matrix_shape_and_bounds():
    matrix = np.array([[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0]], dtype=np.float32)
    distance = map_projection.cosine_distance_matrix(matrix)
    assert distance.shape == (3, 3)
    assert np.allclose(np.diag(distance), 0)
    assert np.allclose(distance, distance.T)
    assert distance[0][1] == pytest.approx(1.0)
    assert distance[0][2] == pytest.approx(2.0)
    assert (distance >= 0).all() and (distance <= 2).all()


def test_cosine_distance_matrix_rejects_empty_matrix():
    with pytest.raises(map_projection.ProjectionError):
        map_projection.cosine_distance_matrix(np.zeros((0, 4), dtype=np.float32))


# ------------------------------------------------------------------- projections

def test_mds_reproduces_a_known_right_triangle():
    """三个点构成直角三角形时，MDS 必须还原出同样的几何（允许整体缩放/旋转）。"""
    points = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    distance = np.sqrt(((points[:, None, :] - points[None, :, :]) ** 2).sum(axis=2))
    coordinates, explained = map_projection.project_mds(distance)
    assert coordinates.shape == (3, 2)
    assert np.abs(coordinates).max() <= 1.0 + 1e-9
    assert 0 < sum(explained) <= 1.0 + 1e-9
    # MDS 只保证等比缩放，因此比较边长比例：两条直角边相等，斜边是 √2 倍。
    projected = np.sqrt(((coordinates[:, None, :] - coordinates[None, :, :]) ** 2).sum(axis=2))
    sides = sorted([float(projected[0, 1]), float(projected[0, 2]), float(projected[1, 2])])
    assert sides[0] == pytest.approx(sides[1], rel=1e-6)
    assert sides[2] / sides[0] == pytest.approx(math.sqrt(2), rel=1e-6)


def test_mds_coordinates_are_normalized_into_the_unit_square():
    rng = np.random.default_rng(11)
    matrix = rng.normal(size=(40, 12)).astype(np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    coordinates, explained = map_projection.project_mds(map_projection.cosine_distance_matrix(matrix))
    assert coordinates.shape == (40, 2)
    assert np.abs(coordinates).max() <= 1.0 + 1e-9
    assert np.isfinite(coordinates).all()
    assert 0 < sum(explained) <= 1.0 + 1e-9
    assert all(0 <= value <= 1 for value in explained)


def test_explained_share_is_bounded_and_truthful_for_a_line():
    """两点连成一条线：一根轴承载全部，另一根承载 0。"""
    distance = np.array([[0.0, 1.0], [1.0, 0.0]])
    coordinates, explained = map_projection.project_mds(distance)
    assert explained[0] == pytest.approx(1.0)
    assert explained[1] == pytest.approx(0.0, abs=1e-9)
    assert coordinates[0][0] != coordinates[1][0]


def test_single_item_projects_to_zero_with_zero_explained():
    coordinates, explained = map_projection.project_mds(np.zeros((1, 1)))
    assert coordinates.tolist() == [[0.0, 0.0]]
    assert explained == [0.0, 0.0]


def test_mds_keeps_clusters_together():
    """原测试意图保留：同一个簇的点必须在图上彼此更近。"""
    matrix = synthetic_matrix(per_cluster=3, dims=10)
    coordinates, explained = map_projection.project_mds(map_projection.cosine_distance_matrix(matrix))
    labels = np.repeat(np.arange(3), 3)
    same, cross = [], []
    for i in range(len(matrix)):
        for j in range(i + 1, len(matrix)):
            value = float(np.hypot(*(coordinates[i] - coordinates[j])))
            (same if labels[i] == labels[j] else cross).append(value)
    assert max(same) < min(cross)


def test_pca_returns_well_formed_coordinates():
    matrix = synthetic_matrix(per_cluster=4, dims=12)
    coordinates, explained = map_projection.project_pca(matrix)
    assert coordinates.shape == (12, 2)
    assert np.isfinite(coordinates).all()
    assert np.abs(coordinates).max() <= 1.0 + 1e-9
    assert len(explained) == 2
    assert all(0.0 <= value <= 1.0 for value in explained)


def test_umap_returns_coordinates_or_degrades_gracefully():
    """装了 umap-learn 就必须给出坐标；没装则退回 MDS 并附一条 warning。"""
    matrix = synthetic_matrix(per_cluster=4, dims=12)
    coordinates, explained, warnings = map_projection.project_umap(matrix, neighbors=10)
    assert coordinates.shape == (12, 2)
    assert np.isfinite(coordinates).all()
    if warnings:
        # The degradation must name what it fell back to. Asserting that
        # `explained` is empty was wrong: the MDS fallback returns MDS's own
        # explained variance, which is a real number and useful to the reader,
        # so the assertion could only ever hold on a machine that had umap
        # installed — where this branch is not taken at all.
        assert any('MDS' in warning for warning in warnings)
        assert len(explained) == 2
    else:
        # With umap present there is no explained variance to report.
        assert explained == []


def test_umap_falls_back_to_mds_when_the_package_is_missing(monkeypatch):
    """缺包不是错误：必须降级并在 warnings 里说明，不能抛异常。"""
    monkeypatch.setitem(sys.modules, 'umap', None)  # import umap 会抛 ImportError
    matrix = synthetic_matrix(per_cluster=4, dims=12)
    coordinates, explained, warnings = map_projection.project_umap(matrix, neighbors=10)
    assert coordinates.shape == (12, 2)
    assert warnings and any('MDS' in warning for warning in warnings)


def test_umap_installed_is_used_when_available():
    pytest.importorskip('umap')
    matrix = synthetic_matrix(per_cluster=4, dims=12)
    coordinates, explained, warnings = map_projection.project_umap(matrix, neighbors=10)
    assert coordinates.shape == (12, 2)
    assert warnings == []


# ------------------------------------------------------------------- clustering

def test_kmeans_separates_three_clusters():
    """原测试意图保留：同簇点的距离必须小于跨簇点。"""
    matrix = synthetic_matrix(per_cluster=4, dims=10)
    labels = map_projection.cluster_kmeans(matrix, 3)
    assert labels.shape == (12,)
    truth = np.repeat(np.arange(3), 4)
    same, cross = [], []
    for i in range(len(matrix)):
        for j in range(i + 1, len(matrix)):
            value = float(np.linalg.norm(matrix[i] - matrix[j]))
            (same if truth[i] == truth[j] else cross).append(value)
    assert max(same) < min(cross)
    assert len(set(labels.tolist())) == 3


def test_kmeans_is_reproducible():
    matrix = synthetic_matrix(per_cluster=4, dims=10)
    first = map_projection.cluster_kmeans(matrix, 3)
    second = map_projection.cluster_kmeans(matrix, 3)
    assert np.array_equal(first, second)


def test_kmeans_rejects_impossible_k():
    matrix = synthetic_matrix(per_cluster=2, dims=4)
    with pytest.raises(map_projection.ProjectionError):
        map_projection.cluster_kmeans(matrix, 99)
    with pytest.raises(map_projection.ProjectionError):
        map_projection.cluster_kmeans(matrix, 0)


def test_hdbscan_may_report_noise():
    """HDBSCAN 允许噪声（-1）；标签长度必须始终等于行数。"""
    matrix = synthetic_matrix(per_cluster=4, dims=10)
    labels, noise = map_projection.cluster_hdbscan(matrix)
    assert labels.shape == (12,)
    assert noise == int((labels < 0).sum())
    assert (labels >= -1).all()


def test_hdbscan_isolated_points_become_noise():
    """一个远离所有簇的孤立点应当被 HDBSCAN 判为噪声（-1）。"""
    matrix = synthetic_matrix(per_cluster=4, dims=10)
    matrix = np.vstack([matrix, np.full((1, 10), -0.9, dtype=np.float32)])
    labels, noise = map_projection.cluster_hdbscan(matrix)
    assert labels.shape == (13,)
    assert noise >= 1


# --------------------------------------------------------------- fidelity metrics

def test_fidelity_metrics_are_in_range():
    matrix = synthetic_matrix(per_cluster=10, dims=12)
    distance = map_projection.cosine_distance_matrix(matrix)
    coordinates, _ = map_projection.project_mds(distance)
    metrics = map_projection.fidelity_metrics(distance, coordinates)
    assert metrics['trustworthiness'] is not None
    assert 0.0 <= metrics['trustworthiness'] <= 1.0
    assert 0.0 <= metrics['neighborhood_recall'] <= 1.0
    assert -1.0 <= metrics['distance_rank_correlation'] <= 1.0


def test_fidelity_metrics_detect_fabricated_neighbours():
    """关键回归：投影如果制造了原空间不存在的近邻，trustworthiness 必须掉下来。

    做法：把距离矩阵的非对角元素整体打乱（MDS 会据此画出一张与真实结构
    无关的图），再用同一套指标去量它。若指标恒定高分，说明这个指标测不出
    假近邻，那它对页面上的"投影会失真"提示就毫无意义。
    """
    pytest.importorskip('sklearn.manifold')
    matrix = synthetic_matrix(per_cluster=10, dims=12, seed=11)
    distance = map_projection.cosine_distance_matrix(matrix)
    faithful, _ = map_projection.project_mds(distance)
    faithful_metrics = map_projection.fidelity_metrics(distance, faithful)

    rng = np.random.default_rng(3)
    scrambled = distance.copy()
    upper = np.triu_indices(len(matrix), k=1)
    values = scrambled[upper]
    rng.shuffle(values)
    scrambled[upper] = values
    scrambled[(upper[1], upper[0])] = values
    np.fill_diagonal(scrambled, 0.0)
    fabricated, _ = map_projection.project_mds(scrambled)
    fabricated_metrics = map_projection.fidelity_metrics(distance, fabricated)

    assert faithful_metrics['trustworthiness'] is not None
    assert fabricated_metrics['trustworthiness'] is not None
    assert faithful_metrics['trustworthiness'] > fabricated_metrics['trustworthiness'] + 0.15
    assert fabricated_metrics['trustworthiness'] < 0.9


def test_fidelity_metrics_need_enough_items():
    distance = np.zeros((3, 3))
    metrics = map_projection.fidelity_metrics(distance, np.zeros((3, 2)))
    assert metrics['trustworthiness'] is None
    assert metrics['items'] == 3


# ------------------------------------------------------------- full pipeline

def test_project_and_cluster_is_self_consistent():
    matrix = synthetic_matrix(per_cluster=4, dims=12)
    spreads = np.linspace(0.0, 0.6, len(matrix)).astype(np.float32)
    outcome = map_projection.project_and_cluster(
        matrix, spreads, method='mds', cluster_mode='kmeans', k=3, neighbors=10, with_stability=False)
    coordinates = outcome['coordinates']
    labels = outcome['labels']
    assert labels.shape == (len(matrix),)
    assert coordinates.shape[0] == len(matrix)
    assert 'trustworthiness' in outcome['metrics']
    assert len(outcome['explained']) == 2
    assert outcome['spreads'] is spreads


def test_project_and_cluster_rejects_invalid_settings():
    matrix = synthetic_matrix(per_cluster=3, dims=8)
    spreads = np.zeros(len(matrix), dtype=np.float32)
    with pytest.raises(map_projection.ProjectionError):
        map_projection.project_and_cluster(matrix, spreads, method='t-sne', cluster_mode='kmeans', k=3)
    with pytest.raises(map_projection.ProjectionError):
        map_projection.project_and_cluster(matrix, spreads, method='mds', cluster_mode='dbscan', k=3)


def test_project_and_cluster_rejects_an_empty_matrix():
    with pytest.raises(map_projection.ProjectionError):
        map_projection.project_and_cluster(
            np.zeros((0, 8), dtype=np.float32), np.zeros(0, dtype=np.float32),
            method='mds', cluster_mode='kmeans', k=3)


# ------------------------------------------------------------------ route layer

def test_api_map_returns_points_with_coordinates_and_spread():
    payload = fake_payload()
    with make_client(lambda config, request: payload) as client:
        response = client.get('/api/map?k=3')
    assert response.status_code == 200
    body = response.json()
    assert len(body['points']) == len(LIBRARY_KEYS)
    for point in body['points']:
        assert {'key', 'x', 'y', 'cluster', 'spread'} <= set(point)
        assert isinstance(point['x'], float) and isinstance(point['y'], float)
        assert isinstance(point['cluster'], int)
        assert isinstance(point['spread'], float)
    assert {point['key'] for point in body['points']} == set(LIBRARY_KEYS)


def test_api_map_supports_pca_and_mds():
    payload = fake_payload()
    with make_client(lambda config, request: payload) as client:
        for method in ('pca', 'mds'):
            response = client.get(f'/api/map?k=3&method={method}')
            assert response.status_code == 200, method
            body = response.json()
            assert body['stats']['method'] == method
            assert len(body['points']) == len(LIBRARY_KEYS)


def test_api_map_rejects_unknown_method_and_cluster_mode():
    payload = fake_payload()
    with make_client(lambda config, request: payload) as client:
        assert client.get('/api/map?method=t-sne').status_code == 422
        assert client.get('/api/map?cluster_mode=dbscan').status_code == 422


def test_api_map_stats_report_method_metrics_and_explained():
    payload = fake_payload()
    with make_client(lambda config, request: payload) as client:
        body = client.get('/api/map?k=3&method=pca').json()
    stats = body['stats']
    assert stats['method'] == 'pca'
    assert stats['cluster_mode'] == 'kmeans'
    assert 'trustworthiness' in stats['metrics']
    assert 'explained_total' in stats
    assert 0 <= stats['explained_total'] <= 1
    assert stats['k'] == 3
    assert body['settings']['methods'] == list(map_projection.METHODS)
    assert body['settings']['cluster_modes'] == list(map_projection.CLUSTER_MODES)


def test_recluster_switches_cluster_mode_and_neighbors():
    payload = fake_payload()
    with make_client(lambda config, request: payload) as client:
        response = client.post('/api/map/recluster', json={'k': 3, 'method': 'mds',
                                                            'cluster_mode': 'kmeans', 'neighbors': 10})
    assert response.status_code == 200
    stats = response.json()['stats']
    assert stats['cluster_mode'] == 'kmeans'
    assert stats['neighbors'] == 10
    assert stats['method'] == 'mds'


def test_recluster_validates_k():
    payload = fake_payload()
    with make_client(lambda config, request: payload) as client:
        assert client.post('/api/map/recluster', json={'k': 1}).status_code == 422
        assert client.post('/api/map/recluster', json={'k': 999}).status_code == 422
        assert client.post('/api/map/recluster', json={'k': 3}).status_code == 200


def test_runner_receives_allowed_keys_and_library_scope():
    seen = {}

    def runner(config, request):
        seen.update(request)
        return fake_payload()

    with make_client(runner) as client:
        client.get('/api/map?k=3')
    assert seen['operation'] == 'map'
    assert seen['library'] == {'type': 'user', 'id': 0}
    assert seen['allowed_keys'] == sorted(LIBRARY_KEYS)


def test_worker_failure_returns_503_not_an_empty_map():
    def runner(config, request):
        raise map_routes.WorkerFailure('现有语义索引不存在；没有创建新索引。', 'no_index')

    with make_client(runner) as client:
        response = client.get('/api/map')
    assert response.status_code == 503
    assert 'no_index' in response.json()['detail']


def test_inconsistent_key_and_vector_counts_stop_the_computation():
    payload = fake_payload()
    payload['keys'] = payload['keys'][:-1]  # key 数与向量行数对不上

    with make_client(lambda config, request: payload) as client:
        response = client.get('/api/map')
    assert response.status_code == 503
    assert '数量不一致' in response.json()['detail']


def test_empty_library_returns_503():
    with make_client(lambda config, request: fake_payload(), papers=[]) as client:
        assert client.get('/api/map').status_code == 503


def test_merge_rejects_points_the_library_cannot_join():
    """投影里出现文库中不存在的 key 时，必须被丢弃并留下警告。"""
    payload = fake_payload()
    payload['keys'][0] = 'ZZZZ9999'

    with make_client(lambda config, request: payload) as client:
        response = client.get('/api/map?k=3')
    assert response.status_code == 200
    body = response.json()
    assert 'ZZZZ9999' not in {point['key'] for point in body['points']}
    assert any('ZZZZ9999' in warning for warning in body['warnings'])


def test_map_page_is_served():
    with make_client(lambda config, request: fake_payload()) as client:
        response = client.get('/map')
    assert response.status_code == 200
    assert '库总览' in response.text


def test_real_worker_binary_reports_a_clear_error_when_python_is_missing(tmp_path):
    """路由层必须给出 503 与原因，绝不能返回一张空图。"""
    with pytest.raises(map_routes.WorkerFailure) as error:
        map_routes.run_worker(None, {'operation': 'map'}, python=tmp_path / 'no-such-python.exe')
    assert error.value.code == 'unavailable'


# ------------------------------------------------------------------ demo runner

def test_demo_runner_payload_is_decodable():
    """演示模式必须走和真实 runner 完全一样的形状，否则演示页会坏。"""
    from paper_roulette.demo import demo_map_runner

    payload = demo_map_runner(None, {'operation': 'map', 'library': {'type': 'user', 'id': 0},
                                     'allowed_keys': []})
    assert 'points' not in payload
    matrix = map_projection.decode_matrix(payload['vectors'], payload['dimensions'])
    spreads = map_projection.decode_matrix(payload['spreads'], 1).reshape(-1)
    assert len(payload['keys']) == matrix.shape[0]
    assert len(payload['keys']) == len(spreads)
    assert matrix.shape[1] == payload['dimensions']
    assert np.isfinite(matrix).all()
    assert np.allclose(np.linalg.norm(matrix.astype(np.float64), axis=1), 1.0, atol=1e-5)


def test_demo_runner_works_as_a_route_runner():
    from paper_roulette.demo import DemoGateway, demo_map_runner

    papers = DemoGateway().items()
    app = FastAPI()
    map_routes.register(app, DemoGateway(), None, runner=demo_map_runner)
    with TestClient(app) as client:
        response = client.get('/api/map?k=3&method=pca')
    assert response.status_code == 200
    body = response.json()
    assert body['points']
    assert len(body['points']) == len(papers)
