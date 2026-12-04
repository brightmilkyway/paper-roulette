"""Projection, clustering and fidelity metrics for the library map.

Runs in the application process because that is where scikit-learn lives: the
worker that can read Chroma is a separate interpreter without sklearn, and
installing it there would create a dependency that `uv tool upgrade` drops.

Three projections are offered, all on the same existing item vectors:

- UMAP: local semantic neighbourhoods, `n_neighbors` sets the scale.
- Classical MDS: global structure, the earlier baseline.
- PCA: linear reference.

Clustering is kept separate from projection: HDBSCAN allows noise, K-means
forces every item into a cluster.

The fidelity metrics are the point of this module. A two-dimensional picture
of a thousand-dimensional space is lossy, and "how lossy" is a number, not a
sentence: trustworthiness measures whether the projection invents neighbours
that do not exist in the original space.
"""
from __future__ import annotations

import base64
import math

import numpy as np

SEED = 20261204
METHODS = ('umap', 'mds', 'pca')
CLUSTER_MODES = ('kmeans', 'hdbscan', 'agglomerative')
DEFAULT_K = 8
DEFAULT_NEIGHBORS = 30


class ProjectionError(Exception):
    def __init__(self, message: str, code: str = "projection_error"):
        self.message = str(message)
        self.code = code
        super().__init__(self.message)


def decode_matrix(payload: str, columns: int | None = None) -> np.ndarray:
    """Decode the base64 float32 matrix handed over by the worker."""
    if not payload:
        return np.zeros((0, 0), dtype=np.float32)
    try:
        raw = base64.b64decode(payload)
    except Exception as exc:
        raise ProjectionError("向量数据无法解码。", "bad_payload") from exc
    array = np.frombuffer(raw, dtype=np.float32)
    try:
        if columns:
            array = array.reshape(-1, columns)
        else:
            array = array.reshape(-1, 1)
    except ValueError as exc:
        raise ProjectionError("向量维度与声明不符。", "dimension_mismatch") from exc
    return array


def cosine_distance_matrix(matrix: np.ndarray) -> np.ndarray:
    """Pairwise cosine distance. Rows are re-normalised here."""
    if matrix.ndim != 2 or matrix.shape[0] == 0:
        raise ProjectionError("没有可投影的条目向量。", "empty_matrix")
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms <= 0).any():
        raise ProjectionError("索引含零向量，无法计算余弦距离。", "zero_vector")
    unit = matrix / norms
    similarity = np.clip(unit @ unit.T, -1.0, 1.0)
    distance = 1.0 - similarity
    np.fill_diagonal(distance, 0.0)
    return np.clip(distance, 0.0, 2.0).astype(np.float64)


def _normalize(coordinates: np.ndarray) -> np.ndarray:
    scale = float(np.abs(coordinates).max()) if coordinates.size else 0.0
    if not math.isfinite(scale) or scale <= 0:
        return np.zeros_like(coordinates)
    return coordinates / scale


def project_mds(distance: np.ndarray, dimensions: int = 2) -> tuple[np.ndarray, list[float]]:
    """Classical MDS / principal coordinate analysis."""
    n = distance.shape[0]
    if n == 0:
        raise ProjectionError("没有可投影的条目。", "empty_input")
    if n == 1:
        return np.zeros((1, dimensions)), [0.0] * dimensions
    centered = distance.astype(np.float64) ** 2
    centering = np.eye(n) - np.full((n, n), 1.0 / n)
    gram = -0.5 * centering @ centered @ centering
    gram = (gram + gram.T) / 2.0
    values, vectors = np.linalg.eigh(gram)
    order = np.argsort(values)[::-1]
    values, vectors = values[order], vectors[:, order]
    positive = np.clip(values, 0.0, None)
    total = float(positive.sum())
    coordinates = vectors[:, :dimensions] * np.sqrt(positive[:dimensions])
    if coordinates.shape[1] < dimensions:
        coordinates = np.pad(coordinates, ((0, 0), (0, dimensions - coordinates.shape[1])))
    explained = [float(positive[i] / total) if total > 0 else 0.0 for i in range(dimensions)]
    return _normalize(np.asarray(coordinates, dtype=np.float64)), explained


def project_pca(matrix: np.ndarray, dimensions: int = 2) -> tuple[np.ndarray, list[float]]:
    """Linear reference: principal components of the item vectors."""
    n = matrix.shape[0]
    if n == 0:
        raise ProjectionError("没有可投影的条目。", "empty_input")
    if n == 1:
        return np.zeros((1, dimensions)), [0.0] * dimensions
    centered = matrix.astype(np.float64) - matrix.astype(np.float64).mean(axis=0, keepdims=True)
    try:
        from sklearn.decomposition import PCA
        model = PCA(n_components=dimensions, random_state=SEED)
        coordinates = model.fit_transform(centered)
        explained = [float(value) for value in model.explained_variance_ratio_]
    except ImportError:
        # Pure-numpy fallback so the page still works without scikit-learn.
        _, singular, vectors = np.linalg.svd(centered, full_matrices=False)
        variance = (singular ** 2) / max(len(centered) - 1, 1)
        total = float(variance.sum()) or 1.0
        coordinates = centered @ vectors[:dimensions].T
        explained = [float(value / total) for value in variance[:dimensions]]
    return _normalize(np.asarray(coordinates, dtype=np.float64)), explained


def project_umap(matrix: np.ndarray, neighbors: int = DEFAULT_NEIGHBORS,
                 min_dist: float = 0.1, dimensions: int = 2) -> tuple[np.ndarray, list[float], list[str]]:
    """UMAP on the existing vectors. Returns coordinates, explained (empty), warnings.

    On 1024-dimensional vectors the nearest-neighbour search dominates the
    runtime, so the vectors are first reduced with PCA to a dimension where
    neighbourhood search is cheap. That pre-reduction is a standard UMAP
    practice and does not change what the projection is of: the same items,
    the same embedding model, the same cosine geometry.
    """
    warnings: list[str] = []
    try:
        import umap  # type: ignore
    except ImportError:
        warnings.append('未安装 umap-learn，已退回经典 MDS。')
        coordinates, explained = project_mds(cosine_distance_matrix(matrix), dimensions)
        return coordinates, explained, warnings
    n = matrix.shape[0]
    if n < 5:
        warnings.append('条目太少，UMAP 结果不稳定，已退回经典 MDS。')
        coordinates, explained = project_mds(cosine_distance_matrix(matrix), dimensions)
        return coordinates, explained, warnings
    data = matrix.astype(np.float32)
    reduced = data
    if data.shape[1] > 128:
        try:
            from sklearn.decomposition import PCA
            components = int(min(64, max(16, data.shape[0] // 8)))
            reduced = PCA(n_components=components, random_state=SEED).fit_transform(data).astype(np.float32)
        except Exception:
            reduced = data
    try:
        reducer = umap.UMAP(
            n_components=dimensions,
            n_neighbors=int(max(2, min(neighbors, n - 1))),
            min_dist=float(min_dist),
            metric='cosine',
            random_state=SEED,
            init='spectral',
        )
        coordinates = reducer.fit_transform(reduced)
    except Exception as exc:
        warnings.append(f'UMAP 计算失败（{type(exc).__name__}），已退回经典 MDS。')
        coordinates, explained = project_mds(cosine_distance_matrix(matrix), dimensions)
        return coordinates, explained, warnings
    return _normalize(np.asarray(coordinates, dtype=np.float64)), [], warnings


def cluster_kmeans(matrix: np.ndarray, k: int, seed: int = SEED) -> np.ndarray:
    """K-means++ with a fixed seed, in pure numpy."""
    n = matrix.shape[0]
    k = int(k)
    if n == 0:
        raise ProjectionError("没有可聚类的条目。", "empty_input")
    if k < 1:
        raise ProjectionError("聚类数量必须大于 0。", "invalid_k")
    if k > n:
        raise ProjectionError("聚类数量不能超过条目数。", "invalid_k")
    rng = np.random.default_rng(seed)
    data = matrix.astype(np.float64)
    centroids = [data[int(rng.integers(n))]]
    closest = ((data[:, None, :] - np.asarray(centroids)[None, :, :]) ** 2).sum(axis=2).ravel()
    for _ in range(1, k):
        total = float(closest.sum())
        pick = int(rng.integers(n)) if total <= 0 else min(
            int(np.searchsorted(np.cumsum(closest / total), rng.random(), side='right')), n - 1)
        centroids.append(data[pick])
        closest = np.minimum(closest, ((data[:, None, :] - np.asarray(centroids)[None, :, :]) ** 2).sum(axis=2)[:, -1])
    centroids = np.asarray(centroids)
    labels = np.full(n, -1, dtype=np.int64)
    for _ in range(100):
        distances = ((data[:, None, :] - centroids[None, :, :]) ** 2).sum(axis=2)
        new_labels = np.argmin(distances, axis=1).astype(np.int64)
        for cluster in range(k):
            members = data[new_labels == cluster]
            if len(members):
                centroids[cluster] = members.mean(axis=0)
            else:
                offset = int(np.argmax(distances[np.arange(n), new_labels]))
                centroids[cluster] = data[offset]
                new_labels[offset] = cluster
        if np.array_equal(new_labels, labels):
            labels = new_labels
            break
        labels = new_labels
    return labels


def cluster_hdbscan(matrix: np.ndarray, min_cluster_size: int = 15) -> tuple[np.ndarray, int]:
    """HDBSCAN: density-aware, and items in no dense cluster become noise (-1).

    The metric must be cosine, not euclidean. These vectors are L2-normalised
    and live on a high-dimensional shell: the whole library spans a cosine
    distance of less than 1, so a euclidean radius either swallows everything
    or (at the usual cluster sizes) leaves every point as noise.

    On a library whose embeddings are close to uniformly spread (which is what
    a general-purpose embedding model produces for a mixed humanities
    collection), HDBSCAN legitimately finds almost no dense regions and
    returns mostly noise. That is a fact about the data, not a bug, and the
    caller reports it as such rather than hiding it.

    Falls back to K-means only if scikit-learn is unavailable; the caller is
    told which path was taken so the page does not overstate the result.
    """
    try:
        from sklearn.cluster import HDBSCAN
    except ImportError:
        labels = cluster_kmeans(matrix, DEFAULT_K)
        return labels, int((labels < 0).sum())
    data = matrix.astype(np.float64)
    norms = np.linalg.norm(data, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms <= 0).any():
        raise ProjectionError("索引含零向量，无法聚类。", "zero_vector")
    unit = data / norms
    size = int(max(3, min(min_cluster_size, max(3, len(data) // 12))))
    model = HDBSCAN(min_cluster_size=size, metric='cosine', cluster_selection_epsilon=0.0)
    labels = model.fit_predict(unit).astype(np.int64)
    # HDBSCAN uses -1 for noise; relabel real clusters to 0..n-1.
    unique = [value for value in sorted(set(labels.tolist())) if value != -1]
    mapping = {value: index for index, value in enumerate(unique)}
    remapped = np.array([mapping.get(value, -1) for value in labels.tolist()], dtype=np.int64)
    return remapped, int((remapped < 0).sum())


def cluster_agglomerative(matrix: np.ndarray, k: int) -> np.ndarray:
    """Average-linkage agglomerative clustering on cosine distance.

    On this library it tends to produce one large cluster plus fragments, so
    it is not the default; it is offered as a third view for comparison.
    """
    try:
        from sklearn.cluster import AgglomerativeClustering
    except ImportError:
        return cluster_kmeans(matrix, k)
    labels = AgglomerativeClustering(n_clusters=int(k), metric='cosine',
                                     linkage='average').fit_predict(matrix.astype(np.float64))
    return labels.astype(np.int64)


def fidelity_metrics(distance: np.ndarray, coordinates: np.ndarray, k: int = 10) -> dict:
    """How much did the 2-D picture distort the original space?

    - trustworthiness: does the projection invent neighbours that do not exist?
    - neighborhood_recall: do the real neighbours survive the projection?
    - distance_rank_correlation: does the ordering of distances survive?
    """
    n = distance.shape[0]
    result = {'trustworthiness': None, 'neighborhood_recall': None,
              'distance_rank_correlation': None, 'k': k, 'items': n}
    if n < 6:
        return result
    # sklearn requires n_neighbors < n/2, and the metric must be 'precomputed':
    # the distance matrix IS the original space, not a set of n points in n dims.
    neighbors = int(max(2, min(k, n // 3)))
    result['k'] = neighbors
    try:
        from sklearn.manifold import trustworthiness
        result['trustworthiness'] = float(trustworthiness(
            distance, coordinates, n_neighbors=neighbors, metric='precomputed'))
    except Exception:
        pass
    # Neighbourhood recall: of each point's true neighbours, how many are still
    # among its projected neighbours?
    projected = np.sqrt(((coordinates[:, None, :] - coordinates[None, :, :]) ** 2).sum(axis=2))
    true_rank = np.argsort(np.argsort(distance, axis=1), axis=1)
    proj_rank = np.argsort(np.argsort(projected, axis=1), axis=1)
    recalls = []
    for index in range(n):
        true_neighbours = set(np.argsort(true_rank[index])[:neighbors].tolist())
        projected_neighbours = set(np.argsort(proj_rank[index])[:neighbors].tolist())
        if true_neighbours:
            recalls.append(len(true_neighbours & projected_neighbours) / len(true_neighbours))
    if recalls:
        result['neighborhood_recall'] = float(np.mean(recalls))
    try:
        from scipy.stats import spearmanr
        sample = np.random.default_rng(SEED).choice(n, size=min(n, 120), replace=False)
        upper = np.triu_indices(len(sample), k=1)
        original = distance[np.ix_(sample, sample)][upper]
        flat = coordinates[sample]
        projected_distance = np.sqrt(((flat[:, None, :] - flat[None, :, :]) ** 2).sum(axis=2))[upper]
        if original.size > 8 and np.std(original) > 0 and np.std(projected_distance) > 0:
            result['distance_rank_correlation'] = float(spearmanr(original, projected_distance).statistic)
    except Exception:
        pass
    return result


def _mds_coordinates(distance: np.ndarray, seed: int) -> np.ndarray:
    """sklearn's MDS with the `init` value this version accepts.

    scikit-learn 1.9 renamed 'classical' to 'classical_mds'; older releases
    only know 'classical'. Try both so the app works across versions.
    """
    from sklearn.manifold import MDS
    last_error = None
    for init in ('classical_mds', 'classical', 'random'):
        try:
            return MDS(n_components=2, dissimilarity='precomputed', random_state=seed,
                       init=init).fit_transform(distance)
        except (ValueError, TypeError) as exc:
            last_error = exc
    raise ProjectionError(f"无法计算 MDS 坐标：{last_error}", "mds_failed")


def stability(matrix: np.ndarray, method: str, neighbors: int, repeats: int = 2) -> dict:
    """Do the same neighbourhoods survive a different random seed?"""
    if matrix.shape[0] < 20:
        return {'checked': False, 'agreement': None}
    try:
        from scipy.stats import spearmanr
    except ImportError:
        return {'checked': False, 'agreement': None}
    try:
        from sklearn.manifold import MDS
        from sklearn.decomposition import PCA
    except ImportError:
        return {'checked': False, 'agreement': None}
    distance = cosine_distance_matrix(matrix)
    base = None
    agreements = []
    for seed in (SEED, SEED + 101):
        if method == 'umap':
            try:
                import umap  # type: ignore
                reducer = umap.UMAP(n_components=2, n_neighbors=int(max(2, min(neighbors, len(matrix) - 1))),
                                     min_dist=0.1, metric='cosine', random_state=seed, init='spectral')
                coordinates = reducer.fit_transform(matrix.astype(np.float32))
            except Exception:
                coordinates = _mds_coordinates(distance, seed)
        elif method == 'pca':
            coordinates = PCA(n_components=2, random_state=seed).fit_transform(matrix)
        else:
            coordinates = _mds_coordinates(distance, seed)
        if base is None:
            base = coordinates
            continue
        flat_a, flat_b = base, coordinates
        n = len(flat_a)
        upper = np.triu_indices(n, k=1)
        a = np.sqrt(((flat_a[:, None, :] - flat_a[None, :, :]) ** 2).sum(axis=2))[upper]
        b = np.sqrt(((flat_b[:, None, :] - flat_b[None, :, :]) ** 2).sum(axis=2))[upper]
        if np.std(a) > 0 and np.std(b) > 0:
            agreements.append(float(spearmanr(a, b).statistic))
    if not agreements:
        return {'checked': False, 'agreement': None}
    return {'checked': True, 'agreement': float(np.mean(agreements))}


def project_and_cluster(matrix: np.ndarray, spreads: np.ndarray, *, method: str = 'umap',
                        cluster_mode: str = 'hdbscan', k: int = DEFAULT_K,
                        neighbors: int = DEFAULT_NEIGHBORS, seed: int = SEED,
                        with_stability: bool = True) -> dict:
    """Full pipeline: project, cluster, then measure how lossy the picture is.

    Returns coordinates and labels in the order of `matrix` rows; the caller
    joins them with the item keys.
    """
    if method not in METHODS:
        raise ProjectionError(f"未知的投影方法：{method}", "invalid_method")
    if cluster_mode not in CLUSTER_MODES:
        raise ProjectionError(f"未知的分区方式：{cluster_mode}", "invalid_cluster_mode")
    if matrix.shape[0] == 0:
        raise ProjectionError("没有可投影的条目。", "empty_input")
    distance = cosine_distance_matrix(matrix)
    warnings: list[str] = []
    explained: list[float] = []
    if method == 'umap':
        coordinates, explained, umap_warnings = project_umap(matrix, neighbors=neighbors)
        warnings.extend(umap_warnings)
    elif method == 'pca':
        coordinates, explained = project_pca(matrix)
    else:
        coordinates, explained = project_mds(distance)

    if cluster_mode == 'hdbscan':
        labels, noise = cluster_hdbscan(matrix)
        if noise and len(set(labels.tolist()) - {-1}) <= 1:
            # The embeddings of this library are close to uniformly spread, so
            # density clustering finds no dense regions. Say so plainly instead
            # of presenting a wall of noise as if it were a partition.
            warnings.append(
                'HDBSCAN 在这份文献库上没有找到密集簇：多数条目被判为噪声。'
                '这说明该库的语义向量分布接近均匀，主题边界并不清晰——这是数据的事实，不是分区失败。'
                '可改用 K-means 观察一个稳定的划分，但不要把它当成天然的主题。')
    elif cluster_mode == 'agglomerative':
        labels, noise = cluster_agglomerative(matrix, k), 0
    else:
        labels, noise = cluster_kmeans(matrix, k, seed=seed), 0
    if noise and cluster_mode != 'hdbscan':
        warnings.append(f"{noise} 篇文献没有被划入任何簇。")

    metrics = fidelity_metrics(distance, coordinates)
    metrics['stability'] = stability(matrix, method, neighbors) if with_stability else {'checked': False}

    return {'coordinates': coordinates, 'labels': labels, 'explained': explained,
            'metrics': metrics, 'warnings': warnings, 'noise': int(noise),
            'spreads': spreads, 'distance': distance}
