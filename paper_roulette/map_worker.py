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

import contextlib
import json
import os
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))

from vector_source import (  # noqa: E402  (the worker runs as a script)
    READ_PAGE,
    VectorSourceError,
    aggregate_item_vectors,
    encode_matrix,
)

SEED = 20261204
DEFAULT_K = 8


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

    The aggregation itself lives in ``vector_source``, which the semantic
    worker uses as well: one paper must have one vector, and two copies of
    that definition would drift apart. This wrapper only keeps the map
    worker's own error type, so a failure here is reported the way the map
    page expects.
    """
    try:
        return aggregate_item_vectors(collection, allowed_keys, group_id)
    except VectorSourceError as exc:
        raise MapError(exc.message, exc.code) from exc


# `encode_matrix` is re-exported from the shared module so the map worker's
# public surface does not change; the encoding lives in one place.
__all__ = ["MapError", "aggregate_items", "encode_matrix", "run", "main"]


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
