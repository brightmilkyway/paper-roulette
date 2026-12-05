"""Item-level vectors, read once from the existing index.

The map page and the semantic comparison both need one vector per paper. The
map page has always computed it by folding each paper's chunk vectors into
their mean and normalising; the semantic comparison used to score papers by
their closest pair of chunks instead. Two different geometries under one name
is how a distance number stops meaning anything, so the mean is now the
single definition and both callers use it.

This module is the one place that knows how to read the vectors. It runs in
the tool Python, because that is the interpreter that can open the Chroma
collection; it never writes to the index.
"""
from __future__ import annotations

import base64

READ_PAGE = 512


class VectorSourceError(Exception):
    def __init__(self, message: str, code: str = "vector_error"):
        self.message = str(message)
        self.code = code
        super().__init__(self.message)


def aggregate_vectors(vectors, metadata, ids, allowed_keys, group_id):
    """Fold already-read chunk vectors into one mean vector per item.

    Same result as :func:`aggregate_item_vectors`, but for a caller that has
    already read the collection. Reading the index twice is what the semantic
    worker used to do, and the second read was most of its cost.

    Returns ``(keys, matrix, spreads, stats)``.
    """
    import numpy as np

    total = len(ids)
    sums, counts, chunks, unknown, foreign = {}, {}, 0, 0, 0
    dims = None
    per_item: dict[str, list] = {}

    for index, vector in enumerate(vectors):
        meta = (metadata[index] if index < len(metadata) else None) or {}
        if "group_id" not in meta:
            # Unscoped legacy rows cannot be proven to belong to this library.
            unknown += 1
            continue
        if str(meta["group_id"]) != str(group_id):
            foreign += 1
            continue
        # The same key the map page uses: the parent item, else the item key.
        # No fallback to the chunk id -- a chunk id is not an item key, and
        # guessing one would put a row in the map that belongs to no paper.
        key = meta.get("parent_item_key") or meta.get("item_key")
        if not key:
            continue
        row = np.asarray(vector, dtype=np.float64)
        if row.ndim != 1 or row.size == 0 or not np.isfinite(row).all():
            raise VectorSourceError("索引中存在无效向量。", "invalid_vector")
        if dims is None:
            dims = int(row.size)
        elif row.size != dims:
            raise VectorSourceError("索引向量维度不一致。", "dimension_mismatch")
        sums[key] = row if key not in sums else sums[key] + row
        counts[key] = counts.get(key, 0) + 1
        chunks += 1
        per_item.setdefault(key, []).append(row)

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
        spreads.append(_internal_spread(per_item.get(key, [])))

    matrix = np.asarray(rows, dtype=np.float32) if rows else np.zeros((0, dims or 0), dtype=np.float32)
    stats = dict(chunks=chunks, index_total=total, index_items=len(sums), unknown_group_rows=unknown,
                 foreign_group_rows=foreign, missing_from_index=missing_allowed, dimensions=int(dims or 0))
    return keys, matrix, np.asarray(spreads, dtype=np.float32), stats


def aggregate_item_vectors(collection, allowed_keys, group_id):
    """One L2-normalised mean vector per paper.

    Returns (keys, matrix, spreads, stats). `spreads` is the mean pairwise
    cosine distance among a paper's own chunk vectors: a paper that spans
    several topics has a wide spread, and averaging it into one point would
    hide that.
    """
    import numpy as np

    total = collection.count()
    ids, metadata, vectors = [], [], []
    for offset in range(0, total, READ_PAGE):
        batch = collection.get(offset=offset, limit=READ_PAGE, include=["embeddings", "metadatas"])
        embeddings = batch.get("embeddings")
        if embeddings is None or len(embeddings) == 0:
            raise VectorSourceError("现有索引未返回 embedding。", "no_embeddings")
        metadatas = batch.get("metadatas") or []
        ids.extend(batch.get("ids") or [])
        metadata.extend(metadatas)
        vectors.extend(embeddings)

    if collection.count() != total:
        raise VectorSourceError("读取期间索引发生变化，请稍后重试。", "index_changed")

    return aggregate_vectors(vectors, metadata, ids, allowed_keys, group_id)


def _internal_spread(vectors, limit: int = 24) -> float:
    """Mean pairwise cosine distance among one paper's own chunk vectors."""
    import numpy as np
    if len(vectors) < 2:
        return 0.0
    sample = vectors[:limit]
    if len(vectors) > limit:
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
    """Base64 float32 bytes, so the vectors survive the JSON pipe."""
    import numpy as np
    array = np.ascontiguousarray(matrix, dtype=np.float32)
    return base64.b64encode(array.tobytes()).decode("ascii")


def decode_matrix(payload: str, columns: int | None = None):
    """Decode a base64 float32 matrix."""
    import numpy as np
    if not payload:
        return np.zeros((0, 0), dtype=np.float32)
    try:
        raw = base64.b64decode(payload)
    except Exception as exc:
        raise VectorSourceError("向量数据无法解码。", "bad_payload") from exc
    array = np.frombuffer(raw, dtype=np.float32)
    try:
        if columns:
            array = array.reshape(-1, int(columns))
        else:
            array = array.reshape(-1, 1)
    except ValueError as exc:
        raise VectorSourceError("向量维度与声明不符。", "dimension_mismatch") from exc
    return array


# ------------------------------------------------------------------- freshness

def semantic_config() -> dict:
    """The ``semantic_search`` block of the Zotero semantic-search config."""
    import json
    import os
    from pathlib import Path

    override = os.environ.get("PAPER_ROULETTE_SEMANTIC_CONFIG")
    path = Path(override) if override else Path.home() / ".config/zotero-mcp/config.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    section = raw.get("semantic_search")
    return section if isinstance(section, dict) else {}


def index_state(persist_directory=None, collection_name: str = "zotero_library") -> str | None:
    """A cheap, read-only fingerprint of the existing semantic index.

    Returns a string that changes whenever the index changes, or ``None`` if
    the state cannot be determined.

    ``None`` means *unknown*, not *unchanged*: the caller must rebuild rather
    than trust a cache. This reads the index's own SQLite file directly,
    because importing ``chromadb`` costs about a second and the question here
    is only "did anything change?".

    Two things are covered: how many chunks the index holds, and which item
    keys those chunks belong to. Either changing means the cached vectors no
    longer describe the index. The key set is what catches a rebuild that
    lands on the same chunk count, which is exactly what a force-rebuild of
    an unchanged library looks like.
    """
    import hashlib
    import sqlite3
    from pathlib import Path

    config = semantic_config()
    raw = persist_directory or config.get("persist_directory") or "chroma_db"
    directory = Path(raw)
    database = directory / "chroma.sqlite3"
    if not database.is_file():
        return None
    connection = None
    try:
        connection = sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)
        connection.execute("pragma busy_timeout=2000")
        rows = dict(connection.execute("select name, id from collections").fetchall())
        collection_id = rows.get(collection_name)
        if collection_id is None:
            return None
        chunks = connection.execute(
            "select count(*) from embeddings e join segments s on e.segment_id = s.id "
            "where s.collection = ? and s.scope = 'METADATA'", (collection_id,)).fetchone()[0]
        keys = sorted(row[0] for row in connection.execute(
            "select distinct coalesce(pp.string_value, ii.string_value) "
            "from embeddings e "
            "join segments s on e.segment_id = s.id "
            "left join embedding_metadata pp on pp.id = e.id and pp.key = 'parent_item_key' "
            "left join embedding_metadata ii on ii.id = e.id and ii.key = 'item_key' "
            "where s.collection = ? and s.scope = 'METADATA' "
            "and coalesce(pp.string_value, ii.string_value) is not null",
            (collection_id,)))
    except (sqlite3.Error, OSError, ValueError):
        return None
    finally:
        if connection is not None:
            connection.close()
    digest = hashlib.sha256("|".join(str(key) for key in keys).encode("utf-8")).hexdigest()
    return "%s:%d:%d" % (digest[:32], int(chunks), len(keys))
