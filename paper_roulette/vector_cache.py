"""A cache for the library's item-level vectors.

Scoring a query against the library takes two costs: reading every chunk
vector out of Chroma (about eight seconds here) and encoding the query text
(because an embedding service is a network call). Both are avoidable on a
second ask.

- The item vectors are cached on disk, keyed by the candidate set, because
  they only change when the index does.
- The query vectors are cached in memory, keyed by the text, because the
  embedding of a given string is the same every time.

The disk cache holds about 3 MB for a 717-paper library at 1024 dimensions.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

import numpy as np


class VectorCache:
    """Item vectors on disk, query vectors in memory."""

    def __init__(self, path, *, max_query_vectors: int = 64):
        self.path = Path(path)
        self.max_query_vectors = int(max_query_vectors)
        self._queries: dict[str, np.ndarray] = {}
        self._lock = None
        try:
            import threading
            self._lock = threading.Lock()
        except Exception:  # pragma: no cover - threading is always available
            self._lock = None

    # --- item vectors -----------------------------------------------------

    def signature(self, keys, chunk_total: int) -> str:
        """A fingerprint of the candidate set and the index size."""
        digest = hashlib.sha256()
        digest.update(str(int(chunk_total)).encode())
        for key in sorted(keys):
            digest.update(str(key).encode())
            digest.update(b"\x00")
        return digest.hexdigest()

    def get(self, keys, signature):
        """The cached (keys, matrix) for this signature, or None."""
        path = self._file_for(signature)
        try:
            if not path.is_file():
                return None
            with open(path, "rb") as handle:
                # The header is a line, not a fixed number of bytes: reading a
                # fixed count would eat the beginning of the array.
                header = handle.readline()
                if not header:
                    return None
                stored = header.decode("utf-8", "replace").strip()
                count, dims = stored.split(":", 1)
                count = int(count)
                dims = int(dims)
                payload = handle.read()
            array = np.frombuffer(payload, dtype=np.float32)
            if array.size != count * dims:
                return None
            array = array.reshape(count, dims)
            with open(path.with_suffix(".keys"), "rb") as handle:
                stored_keys = json.loads(handle.read().decode("utf-8"))
            if len(stored_keys) != count:
                return None
            return stored_keys, array
        except (OSError, ValueError, TypeError):
            # A damaged cache is not an error: it is simply a miss.
            return None

    def put(self, keys, matrix, signature) -> None:
        """Write the vectors, replacing any previous version for this signature."""
        array = np.ascontiguousarray(matrix, dtype=np.float32)
        count, dims = array.shape if array.ndim == 2 else (0, 0)
        path = self._file_for(signature)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # Write to a temporary file in the same directory and move it into
            # place, so a crash mid-write cannot leave a half-written cache.
            handle = tempfile.NamedTemporaryFile(dir=str(path.parent), delete=False, suffix=".tmp")
            try:
                handle.write(("%d:%d\n" % (count, dims)).encode("utf-8"))
                handle.write(array.tobytes())
                handle.flush()
                os.fsync(handle.fileno())
            finally:
                handle.close()
            os.replace(handle.name, path)
            with open(path.with_suffix(".keys"), "w", encoding="utf-8") as key_file:
                json.dump(list(keys), key_file, ensure_ascii=False)
        except OSError:
            # A cache that cannot be written is a performance problem, not a
            # failure: the caller falls back to reading the index.
            return

    def clear(self) -> None:
        """Forget everything: the vectors on disk and the queries in memory."""
        if self._lock:
            with self._lock:
                self._queries.clear()
        else:
            self._queries.clear()
        try:
            for path in self.path.parent.glob(self.path.stem + "-*.npz"):
                try:
                    path.unlink()
                except OSError:
                    pass
            for path in self.path.parent.glob(self.path.stem + "-*.keys"):
                try:
                    path.unlink()
                except OSError:
                    pass
        except OSError:
            pass

    def _file_for(self, signature: str) -> Path:
        return self.path.parent / ("%s-%s.npz" % (self.path.stem, signature[:16]))

    # --- query vectors ----------------------------------------------------

    def get_query(self, text: str):
        """The cached embedding of a query string, or None."""
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if self._lock:
            with self._lock:
                return self._queries.get(key)
        return self._queries.get(key)

    def put_query(self, text: str, vector) -> None:
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if self._lock:
            with self._lock:
                if len(self._queries) >= self.max_query_vectors:
                    # Drop the oldest; the dict preserves insertion order.
                    for stale in list(self._queries)[:len(self._queries) - self.max_query_vectors + 1]:
                        self._queries.pop(stale, None)
                self._queries[key] = np.asarray(vector, dtype=np.float32)
        else:
            self._queries[key] = np.asarray(vector, dtype=np.float32)

    def stats(self) -> dict:
        return {"path": str(self.path),
                "cached_queries": len(self._queries),
                "query_limit": self.max_query_vectors}
