"""Subprocess-only vector reader for the library map page.

Reads the user's existing Chroma collection read-only and aggregates chunk
vectors to item level. It does NOT project: the tool Python that owns chromadb
has no scikit-learn, and adding one there would create a dependency that
`uv tool upgrade` would silently drop. So this worker hands the aggregated
vectors to the application process, which owns the projection.

It also reports each item's internal chunk spread, because averaging a paper's
chunks into one vector hides how multi-topic that paper really is.

Input/output: one JSON object on stdin/stdout. Diagnostics never touch stdout,
and no index or model is ever created. Run this with the tool Python that owns
chromadb (the same interpreter semantic_worker.py uses).
"""
from __future__ import annotations

import base64
import contextlib
import json
import os
from pathlib import Path
import re
import sys
import time

import numpy as np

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
    """Read every chunk (paged) and fold it into one L2-normalised mean vector per item.

    Also returns, per item, the mean pairwise cosine distance between its own
    chunk vectors: a paper spanning several topics has a wide spread, and
    averaging it into one point would misrepresent that.
    """
    total = collection.count()
    sums, counts, chunks, unknown, foreign = {}, {}, 0, 0, 0
    dims = None
    per_item_vectors: dict[str, list] = {}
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
            per_item_vectors.setdefault(key, []).append(row)
    if collection.count() != total:
        raise MapError("读取期间索引发生变化，请稍后重试。", "index_changed")
    # Only items the caller allows, and only ones that actually carry a vector.
    missing_allowed = 0
    keys, rows, spreads = [], [], []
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
        spreads.append(_internal_spread(per_item_vectors.get(key, [])))
    matrix = np.asarray(rows, dtype=np.float32) if rows else np.zeros((0, dims or 0), dtype=np.float32)
    stats = dict(chunks=chunks, index_total=total, index_items=len(sums), unknown_group_rows=unknown,
                 foreign_group_rows=foreign, missing_from_index=missing_allowed, dimensions=int(dims or 0))
    return keys, matrix, np.asarray(spreads, dtype=np.float32), stats


def _internal_spread(vectors, limit: int = 24) -> float:
    """Mean pairwise cosine distance among one paper's own chunk vectors.

    A paper with one tight topic scores near 0; a paper that spans several
    topics scores high. Uses a bounded sample so the cost stays linear.
    """
    if len(vectors) < 2:
        return 0.0
    sample = vectors[:limit]
    if len(vectors) > limit:
        # Deterministic even spread across the paper's chunks.
        step = len(vectors) / float(limit)
        sample = [vectors[int(i * step)] for i in range(limit)]
    matrix = np.asarray(sample, dtype=np.float64)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms <= 0).any():
        return 0.0
    unit = matrix / norms
    similarity = np.clip(unit @ unit.T, -1.0, 1.0)
    size = unit.shape[0]
    off_diagonal = similarity[~np.eye(size, dtype=bool)]
    if off_diagonal.size == 0:
        return 0.0
    return float(np.clip(1.0 - off_diagonal.mean(), 0.0, 2.0))


def encode_matrix(matrix) -> str:
    """Base64 float32 bytes, so the vector payload survives the JSON pipe."""
    array = np.ascontiguousarray(matrix, dtype=np.float32)
    return base64.b64encode(array.tobytes()).decode("ascii")


def run(payload):
    started = time.time()
    library = payload.get("library") or {}
    if not isinstance(library, dict) or library.get("type") not in ("user", "group") or not isinstance(library.get("id"), int):
        raise MapError("文库身份无效。", "invalid_library")
    group_id = library["id"] if library["type"] == "group" else 0
    allowed_keys = sorted({str(k) for k in (payload.get("allowed_keys") or [])})
    if not allowed_keys:
        raise MapError("没有可投影的条目：调用方未提供 allowed_keys。", "no_allowed_keys")
    config_path = Path(os.environ.get("PAPER_ROULETTE_SEMANTIC_CONFIG") or Path.home() / ".config/zotero-mcp/config.json")
    try:
        config = json.loads(config_path.read_text(encoding="utf-8")).get("semantic_search", {})
    except (OSError, ValueError) as exc:
        raise MapError(f"无法读取语义索引配置：{_redact(exc)}", "config_error") from exc
    collection = _open_collection(config)
    keys, matrix, spreads, read_stats = aggregate_items(collection, allowed_keys, group_id)
    if not keys:
        raise MapError("现存索引中没有属于该文库的条目向量。", "no_items")
    stats = dict(read_stats)
    stats.update(seconds=round(time.time() - started, 2))
    warnings = []
    if read_stats["unknown_group_rows"]:
        warnings.append(f"{read_stats['unknown_group_rows']} 个块没有可验证的文库身份，已排除。")
    if read_stats["foreign_group_rows"]:
        warnings.append(f"{read_stats['foreign_group_rows']} 个块属于其他文库，已排除。")
    if read_stats["index_items"] > len(keys):
        warnings.append(f"索引中有 {read_stats['index_items'] - len(keys)} 个条目不在本次允许范围内。")
    return {
        "keys": keys,
        "vectors": encode_matrix(matrix),
        "spreads": encode_matrix(spreads.reshape(-1, 1)),
        "dimensions": read_stats["dimensions"],
        "stats": stats,
        "warnings": warnings,
    }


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
        result = {"ok": False, "error": {"code": code, "message": _redact(f"读取向量失败：{exc}")}}
    try:
        print(json.dumps(result, ensure_ascii=False))
    except BrokenPipeError:
        pass


if __name__ == "__main__":
    main()
