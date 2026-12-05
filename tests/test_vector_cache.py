"""The vector cache.

Reading every chunk vector out of the index takes about eight seconds and
encoding a query is a network call. Both are worth avoiding the second time,
so the item vectors live on disk and the query vectors live in memory.
"""
import numpy as np
import pytest

from paper_roulette.vector_cache import VectorCache


def matrix(rows=3, dims=8):
    rng = np.random.default_rng(11)
    return rng.normal(size=(rows, dims)).astype(np.float32)


def test_a_round_trip_returns_the_same_vectors(tmp_path):
    cache = VectorCache(tmp_path / 'vectors.bin')
    keys = ['AAAA0001', 'BBBB0002', 'CCCC0003']
    values = matrix()
    signature = cache.signature(keys, 5)
    cache.put(keys, values, signature)

    hit = cache.get(keys, signature)
    assert hit is not None
    stored_keys, stored_matrix = hit
    assert stored_keys == keys
    assert np.allclose(stored_matrix, values)


def test_a_different_signature_is_a_miss(tmp_path):
    cache = VectorCache(tmp_path / 'vectors.bin')
    keys = ['AAAA0001']
    cache.put(keys, matrix(rows=1), cache.signature(keys, 1))
    # Another candidate set or another index size is a different signature.
    assert cache.get(keys, cache.signature(keys, 2)) is None
    assert cache.get(keys + ['ZZZZ9999'], cache.signature(keys + ['ZZZZ9999'], 1)) is None


def test_clear_forgets_everything(tmp_path):
    cache = VectorCache(tmp_path / 'vectors.bin')
    keys = ['AAAA0001']
    signature = cache.signature(keys, 1)
    cache.put(keys, matrix(rows=1), signature)
    cache.put_query('a question', np.ones(8, dtype=np.float32))
    assert cache.get(keys, signature) is not None
    assert cache.get_query('a question') is not None

    cache.clear()
    assert cache.get(keys, signature) is None
    assert cache.get_query('a question') is None


def test_the_cache_is_written_where_it_was_told(tmp_path):
    target = tmp_path / 'nested' / 'vectors.bin'
    cache = VectorCache(target)
    keys = ['AAAA0001']
    cache.put(keys, matrix(rows=1), cache.signature(keys, 1))
    written = list((tmp_path / 'nested').glob('vectors-*'))
    assert written, 'nothing was written'
    assert all(path.parent == tmp_path / 'nested' for path in written)


def test_a_damaged_cache_file_is_a_miss_not_a_crash(tmp_path):
    cache = VectorCache(tmp_path / 'vectors.bin')
    keys = ['AAAA0001']
    signature = cache.signature(keys, 1)
    cache.put(keys, matrix(rows=1), signature)
    for path in (tmp_path / 'nested', tmp_path):
        for candidate in path.glob('vectors-*.npz'):
            candidate.write_bytes(b'not a vector file')
    assert cache.get(keys, signature) is None


def test_query_vectors_are_keyed_by_the_text(tmp_path):
    cache = VectorCache(tmp_path / 'vectors.bin')
    first = np.ones(4, dtype=np.float32)
    cache.put_query('同一个问题', first)
    assert np.allclose(cache.get_query('同一个问题'), first)
    assert cache.get_query('另一个问题') is None


def test_a_query_cache_holds_only_so_many(tmp_path):
    cache = VectorCache(tmp_path / 'vectors.bin', max_query_vectors=3)
    for index in range(5):
        cache.put_query('question %d' % index, np.ones(4, dtype=np.float32))
    assert len(cache._queries) <= 3


def test_the_signature_depends_on_the_keys_and_the_index_size(tmp_path):
    cache = VectorCache(tmp_path / 'vectors.bin')
    assert cache.signature(['a', 'b'], 5) == cache.signature(['b', 'a'], 5)
    assert cache.signature(['a', 'b'], 5) != cache.signature(['a', 'b'], 6)
    assert cache.signature(['a'], 5) != cache.signature(['b'], 5)


def test_no_network_traffic(tmp_path):
    """The cache is pure local storage."""
    import paper_roulette.vector_cache as module
    source = module.__file__
    text = open(source, encoding='utf-8').read()
    assert 'httpx' not in text
    assert 'requests' not in text
    assert 'urllib' not in text
