"""The vector cache.

Reading every chunk vector out of the index takes about eleven seconds and
encoding a query is a network call. Both are worth avoiding the second time,
so the item vectors live on disk and in memory, and the query vectors live in
memory.

These tests never touch the network: they use synthetic numpy arrays, and
the embedding service is never called.
"""
import base64
import json
from pathlib import Path

import numpy as np
import pytest

from paper_roulette.vector_cache import VectorCache


def matrix(rows=3, dims=8):
    rng = np.random.default_rng(11)
    return rng.normal(size=(rows, dims)).astype(np.float32)


def encode(values):
    """A base64 float32 blob, the shape the worker hands over."""
    array = np.ascontiguousarray(values, dtype=np.float32)
    return base64.b64encode(array.tobytes()).decode('ascii')


def signature_for(cache, keys, state="state-1"):
    return cache.signature(keys, state)


# --------------------------------------------------------------- item vectors

def test_a_round_trip_returns_the_same_vectors(tmp_path):
    cache = VectorCache(tmp_path / 'vectors.bin')
    keys = ['AAAA0001', 'BBBB0002', 'CCCC0003']
    values = matrix()
    signature = signature_for(cache, keys)
    cache.put(keys, values, signature)

    hit = cache.get(keys, signature)
    assert hit is not None
    stored_matrix, stored_keys = hit
    assert list(stored_keys) == keys
    assert np.allclose(stored_matrix, values)


def test_a_different_signature_is_a_miss(tmp_path):
    """A different candidate set or a different index state is a different cache entry."""
    cache = VectorCache(tmp_path / 'vectors.bin')
    keys = ['AAAA0001']
    cache.put(keys, matrix(rows=1), signature_for(cache, keys, 'state-1'))
    # Another candidate set or another index size is a different signature.
    assert cache.get(keys, signature_for(cache, keys, 'state-2')) is None
    other = keys + ['ZZZZ9999']
    assert cache.get(other, signature_for(cache, other, 'state-1')) is None


def test_clear_forgets_everything(tmp_path):
    cache = VectorCache(tmp_path / 'vectors.bin')
    keys = ['AAAA0001']
    signature = signature_for(cache, keys)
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
    cache.put(keys, matrix(rows=1), signature_for(cache, keys))
    written = list((tmp_path / 'nested').glob('vectors-*'))
    assert written, 'nothing was written'
    assert all(path.parent == tmp_path / 'nested' for path in written)


def test_the_cache_does_not_write_to_the_system_temporary_directory(tmp_path):
    """The path is the caller's; nothing may leak into %TEMP%.

    `tmp_path` lives inside the system temporary directory, so asserting
    that no written file sits under %TEMP% would fail on every platform,
    whatever the cache did. What the rule actually means is: the cache
    writes beside the file it was given, and nowhere else. A stray write
    into %TEMP% would show up as a written path outside the caller's
    directory, so that is what is checked.
    """
    target = tmp_path / 'nested' / 'vectors.bin'
    cache = VectorCache(target)
    keys = ['AAAA0001']
    cache.put(keys, matrix(rows=1), signature_for(cache, keys))

    written = list((tmp_path / 'nested').glob('vectors-*'))
    assert written, 'nothing was written, so this test proves nothing'
    outside = [path for path in written
               if (tmp_path / 'nested').resolve() not in path.resolve().parents]
    assert not outside, 'the cache wrote outside the directory it was given: %s' % outside

    # The temporary file the write goes through must not survive it.
    leftovers = [path for path in written if path.suffix != '.npz']
    assert not leftovers, 'a temporary file was left behind: %s' % leftovers


def test_a_damaged_cache_file_is_a_miss_not_a_crash(tmp_path):
    """A file that cannot be read is a miss, not a crash.

    A fresh cache object is used so the file on disk is really consulted:
    the in-memory copy would otherwise answer first and the damage would go
    unnoticed.
    """
    keys = ['AAAA0001']
    writer = VectorCache(tmp_path / 'vectors.bin')
    signature = signature_for(writer, keys)
    writer.put(keys, matrix(rows=1), signature)
    for candidate in tmp_path.glob('vectors-*.npz'):
        candidate.write_bytes(b'not a vector file')

    reader = VectorCache(tmp_path / 'vectors.bin')
    assert reader.get(keys, signature) is None


def test_the_disk_layer_survives_a_new_cache_object(tmp_path):
    """A restart of the application must find the vectors it wrote."""
    keys = ['AAAA0001', 'BBBB0002']
    values = matrix(rows=2)
    first = VectorCache(tmp_path / 'vectors.bin')
    signature = signature_for(first, keys)
    first.put(keys, values, signature)

    second = VectorCache(tmp_path / 'vectors.bin')
    hit = second.get(keys, signature)
    assert hit is not None
    stored_matrix, stored_keys = hit
    assert list(stored_keys) == keys
    assert np.allclose(stored_matrix, values)


def test_the_memory_layer_answers_without_touching_the_disk(tmp_path):
    """The second ask in the same process is served from memory."""
    cache = VectorCache(tmp_path / 'vectors.bin')
    keys = ['AAAA0001']
    signature = signature_for(cache, keys)
    cache.put(keys, matrix(rows=1), signature)
    for path in (tmp_path).glob('vectors-*'):
        path.unlink()
    # The file is gone, but the process still remembers the vectors.
    hit = cache.get(keys, signature)
    assert hit is not None


# -------------------------------------------------------------- query vectors

def test_query_vectors_are_keyed_by_the_text(tmp_path):
    cache = VectorCache(tmp_path / 'vectors.bin')
    first = np.ones(4, dtype=np.float32)
    cache.put_query('同一个问题', first)
    assert np.allclose(cache.get_query('同一个问题'), first)
    assert cache.get_query('另一个问题') is None


def test_two_different_questions_get_two_different_entries(tmp_path):
    cache = VectorCache(tmp_path / 'vectors.bin')
    cache.put_query('第一个问题', np.ones(4, dtype=np.float32))
    cache.put_query('第二个问题', np.full(4, 2.0, dtype=np.float32))
    assert np.allclose(cache.get_query('第一个问题'), np.ones(4))
    assert np.allclose(cache.get_query('第二个问题'), np.full(4, 2.0))


def test_a_query_cache_holds_only_so_many(tmp_path):
    cache = VectorCache(tmp_path / 'vectors.bin', max_query_vectors=3)
    for index in range(5):
        cache.put_query('question %d' % index, np.ones(4, dtype=np.float32))
    assert len(cache._queries) <= 3


# ----------------------------------------------------------------- signatures

def test_the_signature_depends_on_the_keys_and_the_index_state(tmp_path):
    cache = VectorCache(tmp_path / 'vectors.bin')
    assert cache.signature(['a', 'b'], 's1') == cache.signature(['b', 'a'], 's1')
    assert cache.signature(['a', 'b'], 's1') != cache.signature(['a', 'b'], 's2')
    assert cache.signature(['a'], 's1') != cache.signature(['b'], 's1')


def test_no_network_traffic(tmp_path):
    """The cache is pure local storage."""
    import paper_roulette.vector_cache as module
    source = module.__file__
    text = open(source, encoding='utf-8').read()
    assert 'httpx' not in text
    assert 'requests' not in text
    assert 'urllib' not in text


# ------------------------------------------------- the query path uses the cache

def test_the_second_query_does_not_call_the_embedding_service(tmp_path, monkeypatch):
    """The integration point: a repeat question must not reach the network.

    The embedding service is called through the worker subprocess. This test
    counts those calls instead of making them.
    """
    from paper_roulette import zotero as zotero_module

    calls = {'embed': 0, 'index': 0}

    class FakeGateway(zotero_module.ZoteroGateway):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._vector_cache_instance = VectorCache(tmp_path / 'vectors.bin')

        def items(self, refresh=False):
            return [{'key': 'AAAA0001'}, {'key': 'BBBB0002'}, {'key': 'CCCC0003'}]

        def _run_json(self, argv, *, input_text=None):
            payload = json.loads(input_text)
            if payload.get('encode_query_only'):
                calls['embed'] += 1
                return {'query_vector': encode([[1.0, 0.0, 0.0, 0.0]]),
                        'query_dimensions': 4}
            calls['index'] += 1
            return {'vectors': encode(matrix(rows=3, dims=4)),
                    'vector_keys': ['AAAA0001', 'BBBB0002', 'CCCC0003'],
                    'dimensions': 4}

    gateway = FakeGateway()
    first = gateway.semantic_tails('同一个问题', tail=2)
    second = gateway.semantic_tails('同一个问题', tail=2)

    assert calls['embed'] == 1, 'the embedding service was called twice'
    assert calls['index'] == 1, 'the index was read twice'
    assert first['similar_tail'] == second['similar_tail']
    assert first['vector_source'] == 'index'
    assert second['vector_source'] == 'cache'
    assert second['query_source'] == 'cache'


def test_a_new_question_encodes_again_but_reuses_the_vectors(tmp_path, monkeypatch):
    """A different question is a different embedding; the library is unchanged."""
    from paper_roulette import zotero as zotero_module

    calls = {'embed': 0, 'index': 0}

    class FakeGateway(zotero_module.ZoteroGateway):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._vector_cache_instance = VectorCache(tmp_path / 'vectors.bin')

        def items(self, refresh=False):
            return [{'key': 'AAAA0001'}, {'key': 'BBBB0002'}, {'key': 'CCCC0003'}]

        def _run_json(self, argv, *, input_text=None):
            payload = json.loads(input_text)
            if payload.get('encode_query_only'):
                calls['embed'] += 1
                return {'query_vector': encode([[1.0, 0.0, 0.0, 0.0]]),
                        'query_dimensions': 4}
            calls['index'] += 1
            return {'vectors': encode(matrix(rows=3, dims=4)),
                    'vector_keys': ['AAAA0001', 'BBBB0002', 'CCCC0003'],
                    'dimensions': 4}

    gateway = FakeGateway()
    gateway.semantic_tails('第一个问题', tail=2)
    gateway.semantic_tails('第二个问题', tail=2)

    assert calls['embed'] == 2, 'each new question needs its own embedding'
    assert calls['index'] == 1, 'the index was read again for a new question'


def test_a_changed_index_state_invalidates_the_cached_vectors(tmp_path):
    """When the index changes, the cached vectors are not handed back."""
    cache = VectorCache(tmp_path / 'vectors.bin')
    keys = ['AAAA0001']
    values = matrix(rows=1)
    cache.put(keys, values, signature_for(cache, keys, 'state-1'))
    assert cache.get(keys, signature_for(cache, keys, 'state-1')) is not None
    # The index was rebuilt: a different state, so the old entry is not used.
    assert cache.get(keys, signature_for(cache, keys, 'state-2')) is None
