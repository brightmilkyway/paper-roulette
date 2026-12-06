"""Library overview / vector-space routes.

Self-contained: `app.py` only needs one line to mount everything:

    from .map_routes import register as register_map
    register_map(app, g, s)

The heavy lifting (reading the existing Chroma collection and projecting it)
happens in `map_worker.py`, which must run under the tool Python that owns
chromadb. Nothing here writes to the index or to Zotero.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time

from fastapi import Body, HTTPException, Query

from .map_worker import SEED, MapError

WORKER = Path(__file__).with_name("map_worker.py")
TOOL_PYTHON = Path(os.environ.get("PAPER_ROULETTE_TOOL_PYTHON") or Path.home() / "AppData/Roaming/uv/tools/zotero-mcp-server/Scripts/python.exe")
KEY = re.compile(r"^[A-Z0-9]{8}$")
CACHE_TTL = 600.0
WORKER_TIMEOUT = 300
DEFAULT_K = 8
MAX_K = 32


def _redact(message):
    message = re.sub(r"sk-[A-Za-z0-9_-]+", "[REDACTED]", str(message))
    message = re.sub(r"(?i)(api[_-]?key|authorization|token)([\s\"':=]+)([^\s,}\"]+)", r"\1\2[REDACTED]", message)
    return message[:1800]


class WorkerFailure(Exception):
    def __init__(self, message, code="worker_error"):
        self.code = str(code)
        self.message = _redact(message)
        super().__init__(self.message)


def run_worker(config_path, payload, python=TOOL_PYTHON, worker=WORKER, timeout=WORKER_TIMEOUT):
    """Run map_worker.py in the tool Python and parse its JSON envelope."""
    try:
        completed = subprocess.run([str(python), str(worker)], input=json.dumps(payload), capture_output=True,
                                   text=True, encoding="utf-8", errors="replace", shell=False, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise WorkerFailure(f"投影计算超时（{timeout} 秒）。", "timeout") from exc
    except OSError as exc:
        raise WorkerFailure(f"无法启动投影进程：{_redact(exc)}", "unavailable") from exc
    error_lines = [line for line in (completed.stderr or "").strip().splitlines() if line.strip()]
    try:
        envelope = json.loads(completed.stdout)
    except (ValueError, TypeError) as exc:
        detail = _redact(" / ".join(error_lines[-4:])) or "stderr 为空"
        raise WorkerFailure(f"投影进程未返回有效 JSON（exit={completed.returncode}）：{detail}", "invalid_json") from exc
    if not isinstance(envelope, dict) or envelope.get("ok") is not True:
        error = envelope.get("error", {}) if isinstance(envelope, dict) else {}
        if not isinstance(error, dict):
            error = {"message": error}
        raise WorkerFailure(error.get("message") or "投影计算失败。", error.get("code", "worker_error"))
    data = envelope.get("data")
    # The worker now only reads vectors; the projection happens in this process.
    if (not isinstance(data, dict) or not isinstance(data.get("keys"), list)
            or not isinstance(data.get("vectors"), str) or not isinstance(data.get("stats"), dict)):
        raise WorkerFailure("向量读取结果结构无效。", "invalid_json")
    return data


def _sample_titles(titles, size=3):
    sample = sorted({str(title) for title in titles if title})
    return sample[:size]


def merge_map(result, papers):
    """Join projection coordinates with Zotero bibliographic records, key by key."""
    warnings = [str(w) for w in (result.get("stats") or {}).get("warnings", []) if str(w).strip()]
    lookup = {}
    for paper in papers:
        key = str(paper.get("key") or "")
        if KEY.fullmatch(key):
            lookup.setdefault(key, paper)
    points, cluster_titles, dropped = [], {}, 0
    for raw in result.get("points") or []:
        key = str(raw.get("key") or "")
        if not KEY.fullmatch(key):
            dropped += 1
            continue
        try:
            x, y = float(raw.get("x")), float(raw.get("y"))
        except (TypeError, ValueError):
            dropped += 1
            continue
        if x != x or y != y or x in (float("inf"), float("-inf")) or y in (float("inf"), float("-inf")):
            dropped += 1
            continue
        paper = lookup.get(key)
        if paper is None:
            warnings.append(f"投影返回了文库中不存在的条目 {key}，已忽略。")
            dropped += 1
            continue
        try:
            cluster = int(raw.get("cluster"))
        except (TypeError, ValueError):
            cluster = -1
        point = dict(key=key, x=x, y=y, cluster=cluster,
                     title=str(paper.get("title") or ""), year=paper.get("year"),
                     journal=str(paper.get("journal") or ""),
                     authors=[str(a) for a in (paper.get("authors") or [])],
                     collections=[str(c) for c in (paper.get("collections") or [])])
        spread = raw.get("spread")
        if isinstance(spread, (int, float)):
            point["spread"] = round(float(spread), 4)
        # Distance to the library's mean direction, computed in the original
        # vector space. Kept through the merge so the colour channel and the
        # detail panel show the same number.
        for field in ("centroidDistance", "centroidRelative"):
            value = raw.get(field)
            if isinstance(value, (int, float)):
                point[field] = round(float(value), 4)
        points.append(point)
        cluster_titles.setdefault(cluster, []).append(paper.get("title"))
    if dropped:
        warnings.append(f"{dropped} 个投影点没有对应的文库条目或坐标无效，已忽略。")
    if not points:
        raise WorkerFailure("投影结果与文库条目没有任何交集。", "no_overlap")
    missing = sorted(set(lookup) - {point["key"] for point in points})
    if missing:
        warnings.append(f"{len(missing)} 条文献不在现存语义索引中，未出现在图上：" + "、".join(missing[:8]) + ("…" if len(missing) > 8 else ""))
    stats = dict(result.get("stats") or {})
    stats.update(library_total=len(lookup), mapped=len(points), missing=len(missing))
    stats["warnings"] = list(dict.fromkeys(warnings))
    clusters = []
    for raw in result.get("clusters") or []:
        try:
            cluster = int(raw.get("id"))
        except (TypeError, ValueError):
            continue
        titles = cluster_titles.get(cluster, [])
        size = len(titles) if titles else (raw.get("size") if isinstance(raw.get("size"), int) else 0)
        clusters.append({"id": cluster, "size": size, "sample_titles": _sample_titles(titles)})
    known = {row["id"] for row in clusters}
    for cluster, titles in sorted(cluster_titles.items()):
        if cluster not in known:
            clusters.append({"id": cluster, "size": len(titles), "sample_titles": _sample_titles(titles)})
    clusters.sort(key=lambda row: (-row["size"], row["id"]))
    points.sort(key=lambda row: row["key"])
    return {"points": points, "stats": stats, "clusters": clusters, "warnings": stats["warnings"]}


def register(app, gateway, store, runner=None, cache_ttl=CACHE_TTL):
    """Mount /map and the map API on an existing FastAPI app."""
    from fastapi.responses import FileResponse

    from . import map_projection

    run = runner or run_worker
    cache = {"key": None, "value": None, "at": 0.0}
    lock = threading.Lock()

    def library_scope():
        library = getattr(gateway, "library", None) or {"type": "user", "id": 0}
        return {"type": library.get("type", "user"), "id": int(library.get("id", 0))}

    def read_vectors(allowed, scope, refresh):
        """Stage one: read item vectors from the existing index (tool Python)."""
        payload = {"operation": "map", "library": scope, "allowed_keys": allowed}
        try:
            raw = run(None, payload)
        except WorkerFailure as exc:
            raise HTTPException(503, f"读取语义向量失败（{exc.code}）：{exc.message}")
        except MapError as exc:
            raise HTTPException(503, f"读取语义向量失败（{exc.code}）：{_redact(exc.message)}")
        keys = [str(key) for key in raw.get("keys") or []]
        dimensions = int(raw.get("dimensions") or 0)
        matrix = map_projection.decode_matrix(raw.get("vectors") or "", dimensions)
        spreads = map_projection.decode_matrix(raw.get("spreads") or "", 1).reshape(-1)
        if len(keys) != matrix.shape[0]:
            raise HTTPException(503, "语义向量与条目 key 数量不一致，已停止计算。")
        return keys, matrix, spreads, dict(raw.get("stats") or {}), list(raw.get("warnings") or [])

    def build(k, refresh=False, method="umap", cluster_mode="hdbscan", neighbors=30):
        allowed = sorted({str(p["key"]) for p in gateway.items() if KEY.fullmatch(str(p.get("key") or ""))})
        if not allowed:
            raise HTTPException(503, "文库中没有可用于投影的条目。")
        scope = library_scope()
        signature = hashlib.sha256("|".join(allowed).encode()).hexdigest()
        cache_key = (scope["type"], scope["id"], len(allowed), signature,
                     int(k), str(method), str(cluster_mode), int(neighbors))
        with lock:
            if not refresh and cache["key"] == cache_key and time.monotonic() - cache["at"] < cache_ttl:
                return cache["value"]

        keys, matrix, spreads, read_stats, read_warnings = read_vectors(allowed, scope, refresh)
        if not keys:
            raise HTTPException(503, "现存语义索引中没有属于该文库的条目向量。")
        try:
            outcome = map_projection.project_and_cluster(
                matrix, spreads, method=method, cluster_mode=cluster_mode,
                k=int(k), neighbors=int(neighbors))
        except map_projection.ProjectionError as exc:
            raise HTTPException(503, f"投影计算失败（{exc.code}）：{exc.message}")

        coordinates = outcome["coordinates"]
        labels = outcome["labels"]
        centroid = outcome["centroid_distance"]
        span = float(centroid.max() - centroid.min()) if len(centroid) else 0.0
        points = []
        for index, key in enumerate(keys):
            # Normalised to [0,1] so the colour ramp reads the same whatever the
            # library's absolute spread happens to be.
            relative = float((centroid[index] - centroid.min()) / span) if span > 0 else 0.0
            point = {"key": key,
                     "x": round(float(coordinates[index, 0]), 6),
                     "y": round(float(coordinates[index, 1]), 6),
                     "cluster": int(labels[index]),
                     "spread": round(float(spreads[index]), 4),
                     "centroidDistance": round(float(centroid[index]), 4),
                     "centroidRelative": round(relative, 4)}
            points.append(point)
        cluster_sizes: dict[int, int] = {}
        for label in labels:
            cluster_sizes[int(label)] = cluster_sizes.get(int(label), 0) + 1
        explained = outcome["explained"]
        stats = dict(read_stats)
        stats.update(
            k=int(k), method=str(method), cluster_mode=str(cluster_mode),
            neighbors=int(neighbors), seed=SEED,
            explained=[round(value, 6) for value in explained],
            explained_total=round(float(sum(explained)), 6),
            explained_note="正特征值份额，不是 PCA 方差解释率。",
            metrics=outcome["metrics"],
            diagnostics=outcome.get("diagnostics") or {},
            noise=outcome["noise"],
            dimensions=int(read_stats.get("dimensions") or matrix.shape[1]),
            warnings=read_warnings + list(outcome["warnings"]),
        )
        result = {"points": points, "stats": stats,
                  "clusters": [{"id": cluster, "size": size} for cluster, size in sorted(cluster_sizes.items())]}
        merged = merge_map(result, gateway.items())
        with lock:
            cache.update(key=cache_key, value=merged, at=time.monotonic())
        return merged

    def parse_k(k):
        if isinstance(k, bool) or not isinstance(k, int):
            raise HTTPException(422, "聚类数量必须是整数。")
        if k < 2 or k > MAX_K:
            raise HTTPException(422, f"聚类数量须在 2–{MAX_K} 之间。")
        return k

    def parse_method(method):
        if method not in map_projection.METHODS:
            raise HTTPException(422, "未知的投影方法。")
        return method

    def parse_cluster_mode(mode):
        if mode not in map_projection.CLUSTER_MODES:
            raise HTTPException(422, "未知的分区方式。")
        return mode

    def parse_neighbors(neighbors):
        if isinstance(neighbors, bool) or not isinstance(neighbors, int):
            raise HTTPException(422, "邻域参数必须是整数。")
        if not 2 <= neighbors <= 200:
            raise HTTPException(422, "邻域参数须在 2–200 之间。")
        return neighbors

    @app.get("/map")
    def map_page():
        return FileResponse(Path(__file__).parent / "static" / "map.html")

    @app.get("/api/map")
    def map_data(k: int = Query(default=DEFAULT_K, ge=2, le=MAX_K), refresh: bool = False,
                 method: str = Query(default="umap"), cluster_mode: str = Query(default="kmeans"),
                 neighbors: int = Query(default=30, ge=2, le=200)):
        payload = build(parse_k(k), refresh, parse_method(method), parse_cluster_mode(cluster_mode),
                        parse_neighbors(neighbors))
        return dict(payload, settings={"seed": SEED, "default_k": DEFAULT_K, "max_k": MAX_K,
                                       "cache_ttl": cache_ttl, "library": library_scope(),
                                       "methods": list(map_projection.METHODS),
                                       "cluster_modes": list(map_projection.CLUSTER_MODES)})

    @app.post("/api/map/recluster")
    def recluster(body: dict = Body(default={})):
        k = parse_k(body.get("k", DEFAULT_K))
        method = parse_method(str(body.get("method", "umap")))
        cluster_mode = parse_cluster_mode(str(body.get("cluster_mode", "kmeans")))
        neighbors = parse_neighbors(int(body.get("neighbors", 30)))
        payload = build(k, True, method, cluster_mode, neighbors)
        return dict(payload, settings={"seed": SEED, "default_k": DEFAULT_K, "max_k": MAX_K,
                                       "cache_ttl": cache_ttl, "library": library_scope(),
                                       "methods": list(map_projection.METHODS),
                                       "cluster_modes": list(map_projection.CLUSTER_MODES)})

    def current_clusters(gateway, compute=False):
        """The partitions of the current computation, as {cluster_id: [keys]}.

        A partition is not a durable object: it is the output of one
        clustering run, and the cluster numbers move when the parameters
        change. So anything that refers to a partition has to refer to this
        particular computation. The caller freezes the member list when it
        saves, and that is what turns an unstable result into a stable
        reference.

        With `compute` false this returns whatever has already been
        computed, which may be nothing. With it true the map is built if it
        has to be, which takes about a hundred seconds the first time.
        """
        with lock:
            value = cache.get("value")
        if not value and compute:
            try:
                value = build(DEFAULT_K, False, "umap", "kmeans", 30)
            except HTTPException:
                return {}
        if not value:
            return {}
        buckets: dict = {}
        for point in value.get("points") or []:
            buckets.setdefault(int(point.get("cluster", -1)), []).append(point.get("key"))
        return {key: [k for k in keys if k] for key, keys in buckets.items()}

    app.state.current_clusters = current_clusters
    return app
