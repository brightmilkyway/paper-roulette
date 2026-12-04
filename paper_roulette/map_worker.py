"""Subprocess-only projection worker for the library map page.

Reads the user's existing Chroma collection read-only, aggregates chunk vectors
to item level, and computes a 2-D classical MDS projection plus a k-means
partition of the original high-dimensional vectors.

Input/output: one JSON object on stdin/stdout. Diagnostics never touch stdout,
and no index or model is ever created. Run this with the tool Python that owns
chromadb (the same interpreter semantic_worker.py uses).
"""
from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import re
import sys
import time

SEED = 20261204
DEFAULT_K = 8
READ_PAGE = 512


class MapError(Exception):
    def __init__(self, message: str, code: str = "map_error"):
        self.message = str(message)
        self.code = code
        super().__init__(self.message)


def _redact(message: str) -> str:
    """Never let a credential reach the caller's screen."""
    message = re.sub(r"sk-[A-Za-z0-9_-]+", "[REDACTED]", str(message))
    message = re.sub(r"(?i)(api[_-]?key|authorization|token)([\s\"':=]+)([^\s,}\"]+)", r"\1\2[REDACTED]", message)
    return message[:1800]


def _open_collection(config):
    """Read-only handle on the existing collection. Never creates anything."""
    # The index path normally comes from the Zotero semantic-search config.
    # The fallback is a relative default so no machine-specific path ships.
    path = Path(config.get("persist_directory") or os.environ.get("PAPER_ROULETTE_CHROMA_PATH") or "chroma_db")
    if not path.is_dir() or not (path / "chroma.sqlite3").is_file():
        raise MapError("现有语义索引不存在；没有创建新索引。", "no_index")
    import chromadb
    from chromadb.config import Settings
    from zotero_mcp.chroma_client import _NoEmbeddingFunction
    client = chromadb.PersistentClient(path=str(path), settings=Settings(anonymized_telemetry=False, allow_reset=False))
    # get_collection, never get_or_create_collection: a missing collection must fail loudly.
    return client.get_collection(name=config.get("collection_name", "zotero_library"), embedding_function=_NoEmbeddingFunction())


def aggregate_items(collection, allowed_keys, group_id):
    """Read every chunk (paged) and fold it into one L2-normalised mean vector per item."""
    import numpy as np
    total = collection.count()
    sums, counts, chunks, unknown, foreign = {}, {}, 0, 0, 0
    dims = None
    for offset in range(0, total, READ_PAGE):
        batch = collection.get(offset=offset, limit=READ_PAGE, include=["embeddings", "metadatas"])
        embeddings = batch.get("embeddings")
        if embeddings is None or len(embeddings) == 0:
            raise MapError("现有索引未返回 embedding。", "no_embeddings")
        metadatas = batch.get("metadatas") or []
        for index, vector in enumerate(embeddings):
            meta = (metadatas[index] if index < len(metadatas) else None) or {}
            if "group_id" not in meta:
                # Unscoped legacy rows cannot be proven to belong to this library.
                unknown += 1
                continue
            if str(meta["group_id"]) != str(group_id):
                foreign += 1
                continue
            key = meta.get("parent_item_key") or meta.get("item_key")
            if not key:
                continue
            row = np.asarray(vector, dtype=np.float64)
            if row.ndim != 1 or row.size == 0 or not np.isfinite(row).all():
                raise MapError("索引中存在无效向量。", "invalid_vector")
            if dims is None:
                dims = int(row.size)
            elif row.size != dims:
                raise MapError("索引向量维度不一致。", "dimension_mismatch")
            sums[key] = row if key not in sums else sums[key] + row
            counts[key] = counts.get(key, 0) + 1
            chunks += 1
    if collection.count() != total:
        raise MapError("读取期间索引发生变化，请稍后重试。", "index_changed")
    # Only items the caller allows, and only ones that actually carry a vector.
    missing_allowed = 0
    keys, rows = [], []
    for key in allowed_keys:
        row = sums.get(key)
        if row is None:
            missing_allowed += 1
            continue
        mean = row / counts[key]
        norm = float(np.linalg.norm(mean))
        if not np.isfinite(norm) or norm <= 0:
            continue
        keys.append(key)
        rows.append(mean / norm)
    matrix = np.asarray(rows, dtype=np.float32) if rows else np.zeros((0, dims or 0), dtype=np.float32)
    stats = dict(chunks=chunks, index_total=total, index_items=len(sums), unknown_group_rows=unknown,
                 foreign_group_rows=foreign, missing_from_index=missing_allowed, dimensions=int(dims or 0))
    return keys, matrix, stats


def cosine_distance_matrix(matrix):
    """Pairwise cosine distance. Input rows must be non-zero; they are re-normalised here."""
    import numpy as np
    if matrix.ndim != 2 or matrix.shape[0] == 0:
        raise MapError("没有可投影的条目向量。", "empty_matrix")
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms <= 0).any():
        raise MapError("索引含零向量，无法计算余弦距离。", "zero_vector")
    unit = matrix / norms
    similarity = np.clip(unit @ unit.T, -1.0, 1.0)
    distance = 1.0 - similarity
    np.fill_diagonal(distance, 0.0)
    return np.clip(distance, 0.0, 2.0)


def _normalize_coordinates(coordinates):
    """Scale each axis to [-1, 1] while preserving the axis ratio (rotation-free)."""
    import numpy as np
    scale = float(np.abs(coordinates).max())
    if not np.isfinite(scale) or scale <= 0:
        return np.zeros_like(coordinates)
    return coordinates / scale


def fit_mds(distance, dimensions=2):
    """Classical MDS / principal coordinate analysis on a cosine distance matrix."""
    import numpy as np
    n = distance.shape[0]
    if n == 0:
        raise MapError("没有可投影的条目。", "empty_input")
    if n == 1:
        return np.zeros((1, dimensions), dtype=np.float64), [0.0] * dimensions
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
    coordinates = _normalize_coordinates(coordinates)
    explained = [float(positive[i] / total) if total > 0 else 0.0 for i in range(dimensions)]
    # Each entry is that axis's share of all positive spectrum mass; the pair sum is what
    # the 2-D picture actually keeps, and it is what the page shows as trustworthiness.
    return np.asarray(coordinates, dtype=np.float64), explained


def _squared_distances(matrix, centroids):
    import numpy as np
    return ((matrix[:, None, :] - centroids[None, :, :]) ** 2).sum(axis=2)


def kmeans(matrix, k, seed=SEED, max_iterations=100):
    """k-means++ with a fixed seed. Pure numpy so the tool Python needs no sklearn."""
    import numpy as np
    n = matrix.shape[0]
    if n == 0:
        raise MapError("没有可聚类的条目。", "empty_input")
    k = int(k)
    if k < 1:
        raise MapError("聚类数量必须大于 0。", "invalid_k")
    if k > n:
        raise MapError("聚类数量不能超过条目数。", "invalid_k")
    rng = np.random.default_rng(seed)
    centroids = [matrix[int(rng.integers(n))].astype(np.float64)]
    closest = _squared_distances(matrix, np.asarray(centroids)).ravel()
    for _ in range(1, k):
        total = float(closest.sum())
        if total <= 0:
            # Duplicate rows: any remaining point is an equally good seed.
            pick = int(rng.integers(n))
        else:
            pick = int(np.searchsorted(np.cumsum(closest / total), rng.random(), side="right"))
            pick = min(pick, n - 1)
        centroids.append(matrix[pick].astype(np.float64))
        closest = np.minimum(closest, _squared_distances(matrix, np.asarray(centroids))[:, -1])
    centroids = np.asarray(centroids, dtype=np.float64)
    labels = np.full(n, -1, dtype=np.int64)
    for _ in range(max_iterations):
        distances = _squared_distances(matrix, centroids)
        new_labels = np.argmin(distances, axis=1).astype(np.int64)
        for cluster in range(k):
            members = matrix[new_labels == cluster]
            if len(members):
                centroids[cluster] = members.mean(axis=0, dtype=np.float64)
            else:
                # Keep every cluster non-empty: adopt the worst-served point.
                offset = int(np.argmax(distances[np.arange(n), new_labels]))
                centroids[cluster] = matrix[offset].astype(np.float64)
                new_labels[offset] = cluster
        if np.array_equal(new_labels, labels):
            labels = new_labels
            break
        labels = new_labels
    return labels, centroids


def run(payload):
    started = time.time()
    library = payload.get("library") or {}
    if not isinstance(library, dict) or library.get("type") not in ("user", "group") or not isinstance(library.get("id"), int):
        raise MapError("文库身份无效。", "invalid_library")
    group_id = library["id"] if library["type"] == "group" else 0
    allowed_keys = sorted({str(k) for k in (payload.get("allowed_keys") or [])})
    if not allowed_keys:
        raise MapError("没有可投影的条目：调用方未提供 allowed_keys。", "no_allowed_keys")
    k = payload.get("k", DEFAULT_K)
    if not isinstance(k, int) or isinstance(k, bool):
        raise MapError("聚类数量必须是整数。", "invalid_k")
    config_path = Path(os.environ.get("PAPER_ROULETTE_SEMANTIC_CONFIG") or Path.home() / ".config/zotero-mcp/config.json")
    try:
        config = json.loads(config_path.read_text(encoding="utf-8")).get("semantic_search", {})
    except (OSError, ValueError) as exc:
        raise MapError(f"无法读取语义索引配置：{_redact(exc)}", "config_error") from exc
    collection = _open_collection(config)
    keys, matrix, read_stats = aggregate_items(collection, allowed_keys, group_id)
    if not keys:
        raise MapError("现存索引中没有属于该文库的条目向量。", "no_items")
    distance = cosine_distance_matrix(matrix)
    coordinates, explained = fit_mds(distance)
    labels, _ = kmeans(matrix, k)
    sizes = {int(cluster): int((labels == cluster).sum()) for cluster in range(k)}
    points = [{"key": key,
               "x": round(float(coordinates[index, 0]), 6),
               "y": round(float(coordinates[index, 1]), 6),
               "cluster": int(labels[index])} for index, key in enumerate(keys)]
    stats = dict(items=len(keys), chunks=read_stats["chunks"], explained=[round(value, 6) for value in explained],
                 explained_total=round(float(sum(explained)), 6), k=k, method="cosine_mds",
                 seed=SEED, seconds=round(time.time() - started, 2), dimensions=read_stats["dimensions"],
                 index_total=read_stats["index_total"], index_items=read_stats["index_items"],
                 missing_from_index=read_stats["missing_from_index"], unknown_group_rows=read_stats["unknown_group_rows"],
                 foreign_group_rows=read_stats["foreign_group_rows"], warnings=[])
    warnings = stats["warnings"]
    if read_stats["unknown_group_rows"]:
        warnings.append(f"{read_stats['unknown_group_rows']} 个块没有可验证的文库身份，已排除。")
    if read_stats["foreign_group_rows"]:
        warnings.append(f"{read_stats['foreign_group_rows']} 个块属于其他文库，已排除。")
    if read_stats["index_items"] > len(keys):
        warnings.append(f"索引中有 {read_stats['index_items'] - len(keys)} 个条目不在本次允许范围内。")
    warnings.append("经典 MDS 二维投影会失真：图上远近不等于真实语义距离，配对解释比例见 explained_total。")
    return {"points": points, "stats": stats,
            "clusters": [{"id": cluster, "size": sizes[cluster]} for cluster in range(k)]}


def main():
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise MapError("输入必须是 JSON 对象。", "invalid_payload")
        if payload.get("operation", "map") != "map":
            raise MapError(f"不支持的操作：{payload.get('operation')!r}", "unsupported_operation")
        with contextlib.redirect_stdout(sys.stderr):
            data = run(payload)
        result = {"ok": True, "data": data}
    except Exception as exc:
        code = getattr(exc, "code", "map_error")
        result = {"ok": False, "error": {"code": code, "message": _redact(f"库总览投影失败：{exc}")}}
    try:
        print(json.dumps(result, ensure_ascii=False))
    except BrokenPipeError:
        pass


if __name__ == "__main__":
    main()
