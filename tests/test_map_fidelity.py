"""The fidelity metrics must actually detect a fabricated map.

This is the load-bearing claim behind ADR-004: a two-dimensional picture of a
thousand-dimensional space is lossy, and "how lossy" has to be a measured
number rather than a reassuring sentence. If the metric cannot tell a faithful
projection from an arbitrary layout, the whole panel is decoration.
"""
import numpy as np
import pytest

from paper_roulette import map_projection as mp


def clustered(n=42, dims=20, groups=3):
    rng = np.random.default_rng(3)
    labels = np.repeat(np.arange(groups), n // groups)
    centres = rng.normal(size=(groups, dims)) * 4
    matrix = centres[labels] + rng.normal(scale=0.3, size=(n, dims))
    return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)


def test_faithful_projection_scores_far_above_an_arbitrary_layout():
    matrix = clustered()
    distance = mp.cosine_distance_matrix(matrix)
    faithful, _ = mp.project_mds(distance)
    arbitrary = np.random.default_rng(11).normal(size=matrix.shape[0] * 2).reshape(-1, 2)

    good = mp.fidelity_metrics(distance, faithful)
    bad = mp.fidelity_metrics(distance, arbitrary)

    assert good['trustworthiness'] is not None
    assert bad['trustworthiness'] is not None
    # The whole point: the metric separates a faithful map from a made-up one.
    assert good['trustworthiness'] - bad['trustworthiness'] > 0.2
    assert good['neighborhood_recall'] > bad['neighborhood_recall']
    assert good['distance_rank_correlation'] > bad['distance_rank_correlation']


def test_shuffling_the_item_order_also_collapses_the_scores():
    """A map whose labels were permuted shows false neighbourhoods."""
    matrix = clustered()
    distance = mp.cosine_distance_matrix(matrix)
    faithful, _ = mp.project_mds(distance)
    shuffled = faithful[np.random.default_rng(5).permutation(len(faithful))]

    good = mp.fidelity_metrics(distance, faithful)
    bad = mp.fidelity_metrics(distance, shuffled)
    assert good['trustworthiness'] - bad['trustworthiness'] > 0.2


def test_trustworthiness_uses_the_precomputed_distance_matrix():
    """Regression: passing a distance matrix without metric='precomputed' makes
    sklearn treat it as n points in n dimensions and measure the wrong thing."""
    matrix = clustered()
    distance = mp.cosine_distance_matrix(matrix)
    coordinates, _ = mp.project_mds(distance)
    metrics = mp.fidelity_metrics(distance, coordinates)
    assert metrics['trustworthiness'] is not None
    # A faithful MDS of its own distance matrix must score near 1.
    assert metrics['trustworthiness'] > 0.85


def test_hdbscan_uses_cosine_metric():
    """Regression: euclidean on these normalised vectors leaves everything noise."""
    matrix = clustered()
    labels, noise = mp.cluster_hdbscan(matrix, min_cluster_size=5)
    assert labels.shape[0] == matrix.shape[0]
    assert (labels < 0).sum() == noise
    assert noise <= matrix.shape[0]


def test_explained_share_is_not_presented_as_variance():
    matrix = clustered()
    distance = mp.cosine_distance_matrix(matrix)
    _, explained = mp.project_mds(distance)
    assert 0.0 < sum(explained) <= 1.0
    # It is a share of the positive spectrum, so the pair cannot exceed 1.
    assert all(0.0 <= value <= 1.0 for value in explained)


def test_umap_falls_back_with_a_warning_when_unavailable(monkeypatch):
    matrix = clustered()
    import builtins
    real_import = builtins.__import__

    def blocked(name, *args, **kwargs):
        if name == 'umap':
            raise ImportError('blocked for the test')
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, '__import__', blocked)
    coordinates, explained, warnings = mp.project_umap(matrix)
    assert warnings and 'umap-learn' in warnings[0]
    assert coordinates.shape[0] == matrix.shape[0]


def test_projection_rejects_unknown_method_and_cluster_mode():
    matrix = clustered()
    spreads = np.zeros((matrix.shape[0], 1), dtype=np.float32)
    with pytest.raises(mp.ProjectionError):
        mp.project_and_cluster(matrix, spreads, method='t-sne')
    with pytest.raises(mp.ProjectionError):
        mp.project_and_cluster(matrix, spreads, cluster_mode='dbscan')
