"""Subprocess-only read adapter for the user's existing Chroma collection.

Input/output: one JSON object on stdin/stdout. Never builds an index or model.
"""
from __future__ import annotations
import contextlib
import json
import os
from pathlib import Path
import re
import sys


class SemanticError(Exception):
    pass


def _open_collection(config):
    import chromadb
    from chromadb.config import Settings
    from zotero_mcp.chroma_client import _NoEmbeddingFunction
    # Path comes from the Zotero semantic-search config; the fallback is relative
    # so no machine-specific path ships with the code.
    path = Path(config.get("persist_directory") or os.environ.get("PAPER_ROULETTE_CHROMA_PATH") or "chroma_db")
    if not path.is_dir() or not (path / "chroma.sqlite3").is_file():
        raise SemanticError("现有语义索引不存在；没有创建新索引。")
    client = chromadb.PersistentClient(path=str(path), settings=Settings(anonymized_telemetry=False, allow_reset=False))
    return client.get_collection(name=config.get("collection_name", "zotero_library"), embedding_function=_NoEmbeddingFunction())


def score_vectors(vectors, metadata, ids, query_vectors, allowed_keys, group_id):
    """Exact full-scan cosine; each item uses its closest pair of chunks."""
    import numpy as np
    q = np.asarray(query_vectors, dtype=np.float32)
    if q.ndim != 2 or not np.isfinite(q).all() or np.any(np.linalg.norm(q, axis=1) == 0):
        raise SemanticError("查询向量无效。")
    q = q / np.linalg.norm(q, axis=1, keepdims=True)
    scores = {}
    for start in range(0, len(ids), 512):
        rows, keys = [], []
        for i in range(start, min(start + 512, len(ids))):
            meta = metadata[i] or {}
            # Unscoped legacy rows cannot be proven to belong to this library.
            if "group_id" not in meta or str(meta["group_id"]) != str(group_id):
                continue
            key = meta.get("parent_item_key") or meta.get("item_key") or ids[i].split("#")[0]
            if key not in allowed_keys:
                continue
            rows.append(vectors[i])
            keys.append(key)
        if not rows:
            continue
        matrix = np.asarray(rows, dtype=np.float32)
        if matrix.ndim != 2 or matrix.shape[1] != q.shape[1] or not np.isfinite(matrix).all():
            raise SemanticError("现存向量维度或数值无效，不能比较距离。")
        norms = np.linalg.norm(matrix, axis=1)
        if np.any(norms == 0):
            raise SemanticError("索引含零向量，无法计算余弦距离。")
        distances = np.clip(1 - ((matrix / norms[:, None]) @ q.T).max(axis=1), 0, 2)
        for key, distance in zip(keys, distances):
            scores[key] = min(scores.get(key, 2.0), float(distance))
    return scores


def run(payload):
    import numpy as np
    config_path = Path(os.environ.get("PAPER_ROULETTE_SEMANTIC_CONFIG") or Path.home() / ".config/zotero-mcp/config.json")
    config = json.loads(config_path.read_text(encoding="utf-8")).get("semantic_search", {})
    collection = _open_collection(config)
    library = payload["library"]
    group_id = library["id"] if library["type"] == "group" else 0
    allowed = set(payload.get("allowed_keys", []))
    ids, metadata, vectors = [], [], []
    count = collection.count()
    status_only = payload.get("operation") == "status"
    for offset in range(0, count, 512):
        batch = collection.get(offset=offset, limit=512, include=["metadatas"] if status_only else ["embeddings", "metadatas"])
        ids.extend(batch["ids"])
        metadata.extend(batch["metadatas"])
        if not status_only:
            if batch.get("embeddings") is None:
                raise SemanticError("现有索引未返回 embedding。")
            vectors.extend(batch["embeddings"])
    if len(ids) != count or len(set(ids)) != count or collection.count() != count:
        raise SemanticError("读取期间索引发生变化，不能声称完整候选评分。请稍后重试。")
    scoped = {}
    unknown = 0
    for i, (identifier, meta) in enumerate(zip(ids, metadata)):
        meta = meta or {}
        if "group_id" not in meta:
            unknown += 1
            continue
        if str(meta["group_id"]) != str(group_id):
            continue
        key = meta.get("parent_item_key") or meta.get("item_key") or identifier.split("#")[0]
        scoped.setdefault(key, []).append(i)
    indexed = allowed.intersection(scoped)
    warnings = ["索引只代表已收录的文本块；长文切块上限和扫描件可能使正文覆盖不完整。"]
    if unknown:
        warnings.append(f"{unknown} 个块没有可验证的文库身份，已排除。")
    if allowed - indexed:
        warnings.append(f"{len(allowed - indexed)} 个候选条目未在现存索引中找到。")
    base = dict(indexed_items=len(indexed), total_candidates=len(allowed), index_total_items=len(scoped), index_chunks=count,
                coverage=len(indexed) / len(allowed) if allowed else 0.0, warnings=warnings, metric="cosine_distance", library=library,
                available=True, collection=collection.name)
    if status_only:
        return base
    if payload.get("seed_key"):
        seed = payload["seed_key"]
        if seed not in scoped:
            raise SemanticError("种子条目不在当前文库的现存索引中。")
        query_vectors = [vectors[i] for i in scoped[seed]]
        source = "existing_seed_embeddings"
    else:
        # Deliberately avoid create_semantic_search/ChromaClient: constructors
        # can create/delete collections on model mismatch.
        from zotero_mcp.embeddings.registry import create_embedding_function, merge_env_config
        model = config.get("embedding_model")
        if not model or model == "default":
            raise SemanticError("未明确配置现有嵌入服务，拒绝下载或新增默认模型。")
        function = create_embedding_function(model, merge_env_config(model, config.get("embedding_config", {})))
        query = payload.get("query", "").strip()
        query_vectors = [function.embed_query_text(query) if hasattr(function, "embed_query_text") else function([query])[0]]
        source = "configured_query_embedding"
    scores = score_vectors(vectors, metadata, ids, query_vectors, indexed, group_id)
    low, high = payload.get("min_distance", 0), payload.get("max_distance", 2)
    hits = sorted(({"key": key, "distance": distance} for key, distance in scores.items()
                   if low <= distance <= high and key != payload.get("seed_key")), key=lambda row: (row["distance"], row["key"]))
    result = {**base, "items": hits[:payload.get("limit", 100)], "matched_items": len(hits), "scored_items": len(scores),
              "min_distance": low, "max_distance": high, "query_source": source,
              "aggregation": "minimum_cosine_distance_across_chunk_pairs", "full_candidate_scan": True}
    # The two tails of the same distribution. Drawing from a tail rather than
    # from its single extreme keeps the draw a chance encounter instead of a
    # search: the most similar paper is always the same one, so returning it
    # every time would turn the mode into a lookup.
    tail = int(payload.get("tail", 0) or 0)
    if tail > 0:
        tail = min(tail, max(1, len(hits)))
        result['similar_tail'] = hits[:tail]
        result['dissimilar_tail'] = list(reversed(hits[-tail:]))
        result['tail_size'] = tail
        # The extremes are what the page reports: the closest and the farthest
        # distance in the whole candidate set.
        if hits:
            result['closest_distance'] = round(float(hits[0]['distance']), 6)
            result['farthest_distance'] = round(float(hits[-1]['distance']), 6)
    return result


def main():
    try:
        payload = json.load(sys.stdin)
        with contextlib.redirect_stdout(sys.stderr):
            data = run(payload)
        result = {"ok": True, "data": data}
    except Exception as exc:
        message = re.sub(r"sk-[A-Za-z0-9_-]+", "[REDACTED]", str(exc))
        message = re.sub(r"(?i)(api[_-]?key|authorization|token)([\s\"':=]+)([^\s,}\"]+)", r"\1\2[REDACTED]", message)
        result = {"ok": False, "error": {"code": "semantic_error", "message": f"语义检索失败：{message[:1800]}"}}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
