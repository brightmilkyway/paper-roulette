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

sys.path.insert(0, str(Path(__file__).resolve().parent))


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


def score_item_vectors(matrix, keys, query_vector):
    """Cosine distance from a query to each paper's item-level vector.

    The papers are represented by the mean of their chunk vectors, normalised.
    That is the same representation the library map uses, so the distance this
    reports and the position on the map describe one geometry rather than two.

    The seed case still uses the seed paper's own chunk vectors: there is no
    query text to embed, and the seed's chunks are what the user pointed at.
    """
    import numpy as np
    query = np.asarray(query_vector, dtype=np.float32).reshape(-1)
    if query.size == 0 or not np.isfinite(query).all():
        raise SemanticError("查询向量无效。")
    norm = float(np.linalg.norm(query))
    if norm <= 0:
        raise SemanticError("查询向量无效。")
    query = query / norm
    if matrix.ndim != 2 or matrix.shape[0] != len(keys):
        raise SemanticError("向量与条目数量不一致。")
    if matrix.shape[1] != query.size:
        raise SemanticError("现存向量维度与查询向量不一致，不能比较距离。")
    if not np.isfinite(matrix).all():
        raise SemanticError("现存向量数值无效，不能比较距离。")
    norms = np.linalg.norm(matrix, axis=1)
    if np.any(norms == 0):
        raise SemanticError("索引含零向量，无法计算余弦距离。")
    distances = np.clip(1.0 - (matrix / norms[:, None]) @ query, 0.0, 2.0)
    return {key: float(distance) for key, distance in zip(keys, distances)}


def _embed_query(config, query_text):
    """Encode one query text into a vector.

    The embedding service and its package live in the tool Python, so this
    can only run here. Deliberately avoids create_semantic_search and
    ChromaClient: those constructors can create or delete collections on a
    model mismatch.
    """
    from zotero_mcp.embeddings.registry import create_embedding_function, merge_env_config
    model = config.get("embedding_model")
    if not model or model == "default":
        raise SemanticError("未明确配置现有嵌入服务，拒绝下载或新增默认模型。")
    function = create_embedding_function(model, merge_env_config(model, config.get("embedding_config", {})))
    vector = function.embed_query_text(query_text) if hasattr(function, "embed_query_text") else function([query_text])[0]
    return vector


def _read_index(collection, want_vectors):
    """Read the whole index once: the ids, the metadata and (optionally) the vectors."""
    ids, metadata, vectors = [], [], []
    count = collection.count()
    for offset in range(0, count, 512):
        include = ["embeddings", "metadatas"] if want_vectors else ["metadatas"]
        batch = collection.get(offset=offset, limit=512, include=include)
        ids.extend(batch["ids"])
        metadata.extend(batch["metadatas"])
        if want_vectors:
            if batch.get("embeddings") is None:
                raise SemanticError("现有索引未返回 embedding。")
            vectors.extend(batch["embeddings"])
    if len(ids) != count or len(set(ids)) != count or collection.count() != count:
        raise SemanticError("读取期间索引发生变化，不能声称完整候选评分。请稍后重试。")
    return ids, metadata, vectors, count


def run(payload):
    import numpy as np
    config_path = Path(os.environ.get("PAPER_ROULETTE_SEMANTIC_CONFIG") or Path.home() / ".config/zotero-mcp/config.json")
    config = json.loads(config_path.read_text(encoding="utf-8")).get("semantic_search", {})

    # The query's own embedding does not need the index at all. Reading it
    # anyway would cost several seconds for 11,000 chunk vectors that this
    # branch never looks at, so the collection is not even opened.
    if payload.get("encode_query_only"):
        from vector_source import encode_matrix
        query_text = payload.get("query", "").strip()
        if not query_text:
            raise SemanticError("语义查询需要主题。")
        vector = np.asarray(_embed_query(config, query_text), dtype=np.float32).reshape(1, -1)
        return {"query_vector": encode_matrix(vector),
                "query_dimensions": int(vector.shape[1]),
                "query_source": "configured_query_embedding",
                "index_read": False}

    collection = _open_collection(config)
    library = payload["library"]
    group_id = library["id"] if library["type"] == "group" else 0
    allowed = set(payload.get("allowed_keys", []))
    status_only = payload.get("operation") == "status"
    ids, metadata, vectors, count = _read_index(collection, want_vectors=not status_only)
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
        # Which items are in the index, not only how many. The capability
        # check needs to say per paper whether it can be projected, and a
        # count cannot answer that.
        base["indexed_keys"] = sorted(indexed)
        base["missing_keys"] = sorted(allowed - indexed)
        return base

    # One vector per paper: the mean of its chunk vectors, normalised. This is
    # the representation the library map uses, so the distance reported here
    # and the position on the map describe one geometry.
    #
    # The chunk vectors were already read above, so they are aggregated from
    # that read instead of being fetched a second time.
    from vector_source import aggregate_vectors
    item_keys, item_matrix, _spreads, vector_stats = aggregate_vectors(
        vectors, metadata, ids, sorted(indexed), group_id)
    keep = {key: index for index, key in enumerate(item_keys)}
    base.update(indexed_items=len(item_keys), index_items=vector_stats["index_items"],
                index_chunks=vector_stats["chunks"], index_total_items=vector_stats["index_total"],
                unknown_group_rows=vector_stats["unknown_group_rows"],
                foreign_group_rows=vector_stats["foreign_group_rows"],
                missing_from_index=vector_stats["missing_from_index"])
    base["coverage"] = len(item_keys) / len(allowed) if allowed else 0.0
    if not item_keys:
        raise SemanticError("现存索引中没有属于该文库的条目向量。")

    if payload.get("include_vectors"):
        # The caller only wants the vectors, so it can cache them and score
        # locally; no query is needed here.
        from vector_source import encode_matrix
        return {**base, "vectors": encode_matrix(item_matrix),
                "vector_keys": list(item_keys),
                "dimensions": int(item_matrix.shape[1]) if item_matrix.size else 0}

    if payload.get("seed_key"):
        seed = payload["seed_key"]
        if seed not in keep:
            raise SemanticError("种子条目不在当前文库的现存索引中。")
        # The seed points at its own paper; its distance to itself is zero, so
        # the comparison is against every other paper.
        query_vector = item_matrix[keep[seed]]
        source = "existing_seed_embeddings"
        exclude = {seed}
    else:
        query = payload.get("query", "").strip()
        if not query:
            raise SemanticError("语义查询需要主题或种子条目其中一项。")
        query_vector = _embed_query(config, query)
        source = "configured_query_embedding"
        exclude = set()


    all_scores = score_item_vectors(item_matrix, item_keys, query_vector)
    scores = {key: value for key, value in all_scores.items() if key not in exclude}
    low, high = payload.get("min_distance", 0), payload.get("max_distance", 2)
    hits = sorted(({"key": key, "distance": distance} for key, distance in scores.items()
                   if low <= distance <= high), key=lambda row: (row["distance"], row["key"]))
    result = {**base, "items": hits[:payload.get("limit", 100)], "matched_items": len(hits), "scored_items": len(scores),
              "min_distance": low, "max_distance": high, "query_source": source,
              "aggregation": "cosine_distance_to_item_mean_vector", "full_candidate_scan": True}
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
