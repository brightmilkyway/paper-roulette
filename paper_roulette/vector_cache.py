"""A cache for the library's item-level vectors.

Scoring a query against the library costs two things: reading every chunk
vector out of the index (about eleven seconds here) and encoding the query
text (a network call to the embedding service). Both are avoidable on a second
ask.

- The item vectors are cached on disk, so they survive a restart, and in
  memory, so a repeat ask does not even touch the disk.
- The query vectors are cached in memory, keyed by the text, because the
  embedding of a given string is the same every time.

Two layers, because they answer different questions. The memory layer is
fast and per-process; the disk layer is what makes the *second* run of the
application as quick as the second ask within one run.

The disk copy holds about 3 MB for a 717-paper library at 1024 dimensions.

The path is always given by the caller. Nothing here writes to the system
temporary directory, which is not writable in every environment this runs in.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path

import numpy as np


class VectorCache:
    """Item vectors on disk and in memory, query vectors in memory."""

    def __init__(self, path, *, max_query_vectors: int = 64, max_item_sets: int = 4,
                 max_disk_sets: int = 0):
        self.path = Path(path)
        self.max_query_vectors = int(max_query_vectors)
        #: How many candidate sets are kept on disk. Zero means the same
        #: limit as the in-memory layer.
        self.max_disk_sets = int(max_disk_sets) if max_disk_sets else int(max_item_sets)
        self.max_item_sets = int(max_item_sets)
        self._queries: dict[str, np.ndarray] = {}
        self._items: dict[str, tuple[list[str], np.ndarray]] = {}
        self._lock = threading.RLock()

    # --- signatures --------------------------------------------------------

    def signature(self, keys, index_state) -> str:
        """A fingerprint of the cached set: its keys and the state of the index.

        ``index_state`` is whatever says "the index these vectors came from
        is still the index that is there now" — a chunk count, a digest, a
        combination. Both parts change when the cached vectors stop
        describing the index, so both belong in the signature.

        The key order does not matter: the same set of papers in a different
        order is the same set.
        """
        digest = hashlib.sha256()
        digest.update(str(index_state).encode("utf-8"))
        digest.update(b"\x00")
        for key in sorted(str(k) for k in keys):
            digest.update(key.encode("utf-8"))
            digest.update(b"\x00")
        return digest.hexdigest()

    # --- item vectors -----------------------------------------------------

    def get(self, keys: list[str], signature: str) -> tuple[np.ndarray, list[str]] | None:
        """The cached ``(matrix, keys)`` for this signature, or None.

        None means "not cached". It never means "cached but different": the
        signature encodes the candidate set and the state of the index, and
        the stored keys are checked against the requested ones before the
        entry is handed back.
        """
        requested = {str(key) for key in keys}
        with self._lock:
            hit = self._items.get(signature)
        if hit is not None:
            stored_keys, matrix = hit
            if set(stored_keys) <= requested:
                return matrix, list(stored_keys)
            return None

        path = self._file_for(signature)
        try:
            if not path.is_file():
                return None
            with np.load(path, allow_pickle=False) as archive:
                matrix = np.asarray(archive["matrix"], dtype=np.float32)
                stored_keys = [str(value) for value in archive["keys"].tolist()]
        except (OSError, ValueError, KeyError, TypeError):
            # A damaged cache is not an error: it is simply a miss.
            return None
        if matrix.ndim != 2 or len(stored_keys) != matrix.shape[0]:
            return None
        if not set(stored_keys) <= requested:
            # The file belongs to a different set of papers. Returning it would
            # be returning the wrong data.
            return None
        with self._lock:
            self._remember_items(signature, stored_keys, matrix)
        return matrix, stored_keys

    def put(self, keys: list[str], matrix: np.ndarray, signature: str) -> None:
        """Write the vectors, replacing any previous version for this signature."""
        array = np.ascontiguousarray(matrix, dtype=np.float32)
        stored_keys = [str(key) for key in keys]
        if array.ndim != 2 or array.shape[0] != len(stored_keys):
            return
        with self._lock:
            self._remember_items(signature, stored_keys, array)
        path = self._file_for(signature)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # Write to a temporary file in the same directory and move it into
            # place, so a crash mid-write cannot leave a half-written cache.
            handle = tempfile.NamedTemporaryFile(dir=str(path.parent), delete=False,
                                                  suffix=".npz", prefix=path.stem + "-")
            try:
                with handle:
                    np.savez(handle, matrix=array,
                             keys=np.asarray(stored_keys, dtype=np.str_))
                    handle.flush()
                    os.fsync(handle.fileno())
            except BaseException:
                try:
                    os.unlink(handle.name)
                except OSError:
                    pass
                raise
            os.replace(handle.name, path)
        except (OSError, ValueError):
            # A cache that cannot be written is a performance problem, not a
            # failure: the caller falls back to reading the index.
            return
        self._prune_disk()

    def _prune_disk(self) -> None:
        """Keep only the most recent candidate sets on disk.

        The candidate set changes with every collection scope, and each file
        is a few megabytes, so without this the directory grows without bound.
        Only files this cache wrote are considered.
        """
        pattern = self.path.stem + "-*.npz"
        try:
            files = [path for path in self.path.parent.glob(pattern) if path.is_file()]
        except OSError:
            return
        if len(files) <= self.max_disk_sets:
            return
        files.sort(key=lambda path: path.stat().st_mtime if path.exists() else 0)
        for path in files[:len(files) - self.max_disk_sets]:
            for candidate in (path, path.with_suffix(".keys")):
                try:
                    candidate.unlink()
                except OSError:
                    pass

    def clear(self) -> None:
        """Forget everything: the vectors on disk and the ones in memory."""
        with self._lock:
            self._queries.clear()
            self._items.clear()
        try:
            for pattern in (self.path.stem + "-*.npz", self.path.stem + "-*.keys"):
                for path in self.path.parent.glob(pattern):
                    try:
                        path.unlink()
                    except OSError:
                        pass
        except OSError:
            pass

    def _file_for(self, signature: str) -> Path:
        return self.path.parent / ("%s-%s.npz" % (self.path.stem, str(signature)[:16]))

    def _remember_items(self, signature: str, keys: list[str], matrix: np.ndarray) -> None:
        if len(self._items) >= self.max_item_sets:
            # Drop the oldest; the dict preserves insertion order.
            for stale in list(self._items)[:len(self._items) - self.max_item_sets + 1]:
                self._items.pop(stale, None)
        self._items[signature] = (list(keys), matrix)

    # --- query vectors ----------------------------------------------------

    def get_query(self, text: str) -> np.ndarray | None:
        """The cached embedding of a query string, or None."""
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()
        with self._lock:
            return self._queries.get(key)

    def put_query(self, text: str, vector) -> None:
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()
        with self._lock:
            if len(self._queries) >= self.max_query_vectors:
                # Drop the oldest; the dict preserves insertion order.
                for stale in list(self._queries)[:len(self._queries) - self.max_query_vectors + 1]:
                    self._queries.pop(stale, None)
            self._queries[key] = np.asarray(vector, dtype=np.float32)

    def stats(self) -> dict:
        with self._lock:
            return {"path": str(self.path),
                    "cached_queries": len(self._queries),
                    "cached_item_sets": len(self._items),
                    "query_limit": self.max_query_vectors}
