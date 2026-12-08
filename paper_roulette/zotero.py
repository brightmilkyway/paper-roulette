"""Zotero CLI boundary. No direct Zotero API or database access."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from html import unescape
from . import settings


class IntegrationError(Exception):
    def __init__(self, message: str, code: str = "integration_error"):
        self.message = str(message)
        self.code = code
        super().__init__(self.message)


def _key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Z0-9]{8}", value):
        raise IntegrationError("无效的 Zotero 条目 key。", "invalid_key")
    return value


def _text(value):
    """Zotero sometimes stores HTML entities in plain-text fields."""
    if not isinstance(value, str):
        return ""
    return unescape(value).strip()


def normalize_paper(record: dict, library: dict | None = None) -> dict:
    raw = record.get("data", record)
    scope = record.get("library") or library or {"type": "user", "id": 0}
    authors = []
    for creator in raw.get("creators", []):
        if isinstance(creator, str):
            authors.append(creator)
            continue
        if creator.get("creatorType", creator.get("type", "author")) != "author":
            continue
        first = creator.get("firstName", creator.get("first", "")) or ""
        last = creator.get("lastName", creator.get("last", "")) or ""
        if re.fullmatch(r"[\u3400-\u9fff]+", first + last):
            joined = last + first
        else:
            joined = " ".join(filter(None, [first, last]))
        name = creator.get("name") or joined
        if name:
            authors.append(name)
    date = str(raw.get("date") or "")
    year = re.search(r"(?<!\d)(\d{4})(?!\d)", date)
    key = _key(raw.get("key", record.get("key")))
    uri_scope = "library" if scope["type"] == "user" else f"groups/{scope['id']}"
    result = dict(key=key, title=_text(raw.get("title")),
                  authors=[_text(name) for name in authors if _text(name)],
                  abstract=_text(raw.get("abstractNote", raw.get("abstract", ""))),
                  year=int(year[1]) if year else None, date=date,
                  journal=_text(raw.get("publicationTitle", raw.get("publication", ""))),
                  volume=raw.get("volume") or "", issue=raw.get("issue") or "",
                  doi=raw.get("DOI", raw.get("doi", "")) or "",
                  tags=[t.get("tag", "") if isinstance(t, dict) else str(t) for t in raw.get("tags", [])],
                  collections=list(raw.get("collections", [])), item_type=raw.get("itemType", raw.get("item_type", "")),
                  zotero_uri=f"zotero://select/{uri_scope}/items/{key}", library=dict(scope))
    for old, new in [("dateAdded", "date_added"), ("dateModified", "date_modified")]:
        if raw.get(old):
            result[new] = raw[old]
    return result


def _parse_collection_search(text):
    """Parse `collections search` markdown output into (key, name, parent) triples.

    The CLI prints the key on its own `**Key:**` line and does not expose the
    parent in the search view, so the parent is reported as None and callers
    that need parent scoping verify it separately.
    """
    entries = []
    blocks = re.split(r"^##\s+\d+\.\s+", str(text or ""), flags=re.MULTILINE)[1:]
    for block in blocks:
        name = block.splitlines()[0].strip() if block.splitlines() else ""
        key_match = re.search(r"\*\*Key:\*\*\s*`?([A-Z0-9]{8})`?", block)
        if key_match:
            entries.append((key_match.group(1), name, None))
    return entries


def _note_key_from(data) -> str:
    """The note key from a CLI answer, in any of the shapes it uses.

    `_run_json` hands back the envelope's `data`, which for a note write is
    either a dict with the key or just the confirmation text.
    """
    if isinstance(data, dict):
        for key in ('note_key', 'key'):
            value = data.get(key)
            if isinstance(value, str) and value:
                return value
    match = re.search(r"[Nn]ote key[:\s]*`?([A-Z0-9]{8})`?", str(data or ''))
    return match.group(1) if match else ""


def _safe_error(message):
    message = str(message)
    message = re.sub(r"sk-[A-Za-z0-9_-]+", "[REDACTED]", message)
    message = re.sub(r"(?i)(api[_-]?key|authorization|token)([\s\"':=]+)([^\s,}\"]+)", r"\1\2[REDACTED]", message)
    return message[:2000]


_UNREADABLE_PDF = re.compile(
    r"couldn't parse input|invalid file trailer|PDF parsing error|"
    r"cannot open broken document|could not find object|Failed to open file|"
    r"file is encrypted|password required|damaged|corrupted",
    re.I,
)


def _unreadable_pdf(exc):
    """True when the failure is about this PDF file, not about access or setup."""
    message = getattr(exc, "message", "") or str(exc)
    code = getattr(exc, "code", "")
    if code in ("no_pdf_attachment",):
        return True
    if code in ("timeout", "invalid_json", "unavailable"):
        return False
    return bool(_UNREADABLE_PDF.search(message))


def _configured_library() -> dict:
    """Which library the tool reads.

    The personal library unless the settings say otherwise. A group
    library is named by its type and its number, and the numbers are what
    Zotero itself uses.
    """
    kind = str(settings.value_of('zotero.library_type') or 'user').strip().lower()
    if kind not in ('user', 'group'):
        kind = 'user'
    raw = str(settings.value_of('zotero.library_id') or '0').strip()
    try:
        number = int(raw)
    except (TypeError, ValueError):
        number = 0
    return {"type": kind, "id": number}


class ZoteroGateway:
    def __init__(self, cli=None, tool_python=None, *, library=None, timeout=120):
        self.cli = str(cli or settings.value_of('zotero.cli')
                        or Path.home() / ".local/bin/zotero-cli.exe")
        self.tool_python = str(tool_python or settings.value_of('zotero.tool_python')
                               or Path.home() / "AppData/Roaming/uv/tools/zotero-mcp-server/Scripts/python.exe")
        # Which library: the personal one by default, or the one the
        # settings name. A group library is a different set of papers, so
        # the choice belongs to the reader.
        self.library = library or _configured_library()
        if self.library.get("type") not in ("user", "group") or not isinstance(self.library.get("id"), int) or self.library["id"] < 0:
            raise IntegrationError("无效的文库身份。")
        self.timeout = timeout
        self._cache = {}
        self._lock = threading.RLock()
        # Listing the library costs about three seconds of process startup
        # whatever it returns, and the list only changes when the user changes
        # their library, so it is worth keeping between runs of the app.
        base = Path(settings.value_of('data.dir')
                    or Path(__file__).resolve().parents[1] / "runtime-data")
        from .library_cache import LibraryCache
        self._disk = LibraryCache(base / "library-items.json")
        # The list commands do not return abstracts, but Zotero's database
        # holds them and reading them costs about eight milliseconds.
        from .abstracts import AbstractReader
        self._abstracts = AbstractReader()

    def _env(self):
        """The environment for a child process.

        The child inherits this process's environment, with values saved on
        the settings page layered on top. A worker never sees the settings
        file, so without this a worker would read the Zotero index at the
        default paths while the app used the configured ones.

        The settings are added with `setdefault`, so anything already
        exported for this run wins — that is the same precedence the rest
        of the tool uses.
        """
        env = dict(os.environ)
        env.update(PYTHONIOENCODING="utf-8", ZOTERO_LIBRARY_TYPE=self.library["type"], ZOTERO_LIBRARY_ID=str(self.library["id"]))
        for name, value in settings.env_for_child().items():
            env.setdefault(name, value)
        return env

    def _run_json(self, argv, *, input_text=None):
        try:
            result = subprocess.run(argv, input=input_text, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", shell=False, timeout=self.timeout, env=self._env())
        except subprocess.TimeoutExpired as exc:
            raise IntegrationError("Zotero 操作超时。", "timeout") from exc
        except OSError as exc:
            raise IntegrationError(f"无法启动 Zotero 工具：{_safe_error(exc)}", "unavailable") from exc
        try:
            envelope = json.loads(result.stdout)
        except (ValueError, TypeError) as exc:
            raise IntegrationError(f"Zotero 工具未返回有效 JSON（exit={result.returncode}）：{_safe_error(result.stderr)}", "invalid_json") from exc
        if not isinstance(envelope, dict) or envelope.get("ok") is not True:
            error = envelope.get("error", {}) if isinstance(envelope, dict) else {}
            if not isinstance(error, dict):
                error = {"message": error}
            raise IntegrationError(_safe_error(error.get("message", "Zotero 工具失败。")), error.get("code", "cli_error"))
        if result.returncode:
            raise IntegrationError(f"Zotero 工具异常退出（{result.returncode}）。", "cli_error")
        data = envelope.get("data")
        if not isinstance(data, dict):
            raise IntegrationError("Zotero JSON 数据结构无效。", "invalid_json")
        return data

    def _cli(self, *args):
        return self._run_json([self.cli, "--json", *map(str, args)])

    # --- writing reports back -------------------------------------------------
    #
    # Everything here writes to the reader's library, so each one is only
    # reached from an action they took. Zotero has to be running: reads go
    # through SQLite and work with it closed, writes do not.

    def create_child_note(self, item_key: str, title: str, body: str, tags=None) -> str:
        """A note under an item. Returns the note's own key."""
        args = ["notes", "create", "--item-key", item_key,
                "--title", title or "Paper Roulette", "--text", "-"]
        if tags:
            args.extend(["--tags", ",".join(str(tag) for tag in tags)])
        envelope = self._run_json([self.cli, "--json", *args], input_text=body)
        return _note_key_from(envelope)

    def update_note(self, note_key: str, body: str) -> str:
        """Replace a note's text. The key is the note's own, not its parent's."""
        envelope = self._run_json(
            [self.cli, "--json", "notes", "update", "--item-key", note_key, "--text", "-"],
            input_text=body)
        return _note_key_from(envelope) or note_key

    def create_standalone_note(self, title: str, body: str, tags=None) -> str:
        """A note belonging to no item, for a report about a group of papers.

        `zotero-cli notes create` cannot do this: it requires a parent. The
        worker uses the same write resolver the CLI wraps, and Zotero has
        supported parentless notes since 5.0.97.
        """
        worker = Path(__file__).with_name("note_worker.py")
        envelope = self._run_json(
            [self.tool_python, str(worker)],
            input_text=json.dumps({'operation': 'create_standalone_note',
                                   'title': title, 'text': body,
                                   'tags': list(tags or [])}, ensure_ascii=False))
        # _run_json returns the envelope's `data`, already unwrapped.
        if not isinstance(envelope, dict) or not envelope.get('note_key'):
            raise IntegrationError("Zotero 未返回笔记 key。", "note_write_failed")
        return str(envelope['note_key'])

    def notes_of(self, item_key: str = None, limit: int = 100) -> list:
        """Notes, either under one item or across the library.

        Used to find a note this tool wrote earlier, so attaching again
        updates it rather than adding a second copy.
        """
        args = ["notes", "list", "--limit", str(int(limit))]
        if item_key:
            args.extend(["--item-key", item_key])
        data = self._cli(*args)
        if isinstance(data, dict):
            return list(data.get('notes') or [])
        return []

    def notes_with_tag(self, tag: str, limit: int = 500) -> list:
        """The notes carrying one tag.

        The tool tags everything it writes, so this is how the reports it
        wrote can be found again — including when the local record of
        them is gone.
        """
        wanted = str(tag or '').strip()
        if not wanted:
            return []
        out = []
        for note in self.notes_of(limit=limit):
            tags = note.get('tags') or []
            names = []
            for entry in tags:
                if isinstance(entry, dict):
                    names.append(str(entry.get('tag') or ''))
                else:
                    names.append(str(entry))
            if wanted in names:
                out.append(note)
        return out

    def live_note_keys(self, limit: int = 500) -> set:
        """The note keys that are actually in the library.

        A note in the Trash still accepts an update and still reports
        success, so a key this tool wrote earlier is not proof the note is
        there. Trashed notes are missing from this listing, which makes one
        call enough to check every key at once.
        """
        return {str(note.get('key')) for note in self.notes_of(limit=limit)
                if note.get('key')}

    def _check_library(self, record):
        scope = record.get("library")
        if scope and (scope.get("type"), str(scope.get("id"))) != (self.library["type"], str(self.library["id"])):
            raise IntegrationError("Zotero 返回了其他文库的条目，已拒绝混用 key。", "library_mismatch")

    def _cached(self, name, refresh, load, *, disk_key=None):
        """A value held in memory for a minute, and optionally on disk longer.

        `disk_key` names the stored value and has to include whatever
        distinguishes one library from another, because the file outlives the
        process that wrote it.
        """
        from .library_cache import library_fingerprint
        with self._lock:
            cached = self._cache.get(name)
            if not refresh and cached and time.monotonic() - cached[0] < 60:
                return copy.deepcopy(cached[1])
            if not refresh and disk_key:
                stored = self._disk.get(disk_key, fingerprint=library_fingerprint())
                if stored:
                    # A disk hit is remembered in memory too, so the rest of
                    # this process is answered without touching the file.
                    self._cache[name] = (time.monotonic(), stored)
                    return copy.deepcopy(stored)
            value = load()
            self._cache[name] = (time.monotonic(), value)
            if disk_key:
                self._disk.put(disk_key, value, fingerprint=library_fingerprint())
            return copy.deepcopy(value)

    def library_cache_status(self) -> dict:
        """What the disk cache holds, for the status panel."""
        return self._disk.describe()

    def abstract_status(self) -> dict:
        """Whether abstracts can be read, and how many there are."""
        status = self._abstracts.describe()
        status["available"] = status.get("available", False)
        return status

    def forget_library(self) -> None:
        """Drop the cached library list, in memory and on disk."""
        with self._lock:
            self._cache.pop("items", None)
        self._disk.clear()

    def pdf_states(self) -> dict:
        """Which items have a PDF attachment.

        Read from Zotero's own database, in one pass. Asking per item would
        be one process per item.
        """
        from .pdf_coverage import PdfCoverage
        reader = PdfCoverage()
        try:
            return reader.read()
        except Exception:
            return {}

    def items(self, refresh=False):
        def load():
            data = self._cli("get", "recent", "--limit", "1000")
            rows = data.get("items")
            if not isinstance(rows, list):
                raise IntegrationError("Zotero recent 响应缺少 items。")
            if len(rows) >= 1000 or data.get("count", 0) >= 1000 or data.get("has_more") or data.get("next_offset") is not None or data.get("truncated"):
                raise IntegrationError("文库列表可能被 1000 条上限截断，不能执行全库均匀随机。", "incomplete_library")
            if data.get("count", len(rows)) != len(rows):
                raise IntegrationError("文库列表计数不一致，无法确认完整性。", "incomplete_library")
            result = []
            for row in rows:
                self._check_library(row)
                if row.get("deleted") or row.get("parentItem") or row.get("itemType") in ("note", "attachment", "annotation"):
                    continue
                result.append(normalize_paper(row, self.library))
            if len({r["key"] for r in result}) != len(result):
                raise IntegrationError("文库列表含重复 key。", "incomplete_library")
            return result
        scope = "%s/%s" % (self.library["type"], self.library["id"])
        papers = self._cached("items", refresh, load, disk_key=scope)
        papers = self._with_abstracts(papers)
        return self._with_fulltext(papers)

    def _with_fulltext(self, papers: list) -> list:
        """Say which papers have a PDF.

        The state is added rather than replacing anything: a paper that
        was not checked says so, which is different from saying it has
        no full text.
        """
        states = self._cached("pdf_states", False, self.pdf_states,
                              disk_key="pdf-states-%s" % self.library["type"])
        from .pdf_coverage import AVAILABLE, UNAVAILABLE, UNKNOWN
        for paper in papers:
            state = states.get(paper.get('key'))
            if state not in (AVAILABLE, UNAVAILABLE):
                state = UNKNOWN
            paper['fulltext'] = state
        return papers

    def _with_abstracts(self, papers):
        """Fill in the abstracts the list command does not carry.

        This happens after the cache rather than inside the loader, because a
        cache hit never calls the loader, and the list on disk was written
        before abstracts were readable. Zotero's database holds them, and one
        read-only query gets them all, so they are not fetched one item at a
        time.
        """
        missing = [p["key"] for p in papers if not p.get("abstract")]
        if not missing:
            return papers
        abstracts = self._abstracts.read(missing)
        if not abstracts:
            return papers
        for paper in papers:
            if not paper.get("abstract") and abstracts.get(paper["key"]):
                paper["abstract"] = abstracts[paper["key"]]
        return papers

    def collections(self, refresh=False):
        def load():
            data = self._cli("get", "collections", "--limit", "10000")
            rows = data.get("collections")
            if not isinstance(rows, list) or len(rows) >= 10000 or data.get("count", len(rows)) != len(rows) or data.get("has_more") or data.get("truncated") or data.get("next_offset") is not None:
                raise IntegrationError("合集列表不完整。", "incomplete_collections")
            for row in rows:
                self._check_library(row)
            return [dict(row, library=dict(self.library)) for row in rows]
        return self._cached("collections", refresh, load)

    def paper(self, key):
        key = _key(key)
        data = self._cli("get", "metadata", key)
        self._check_library(data)
        if not isinstance(data.get("data"), dict):
            raise IntegrationError("Zotero 元数据响应缺少完整 data。")
        result = normalize_paper(data, self.library)
        if result["key"] != key:
            raise IntegrationError("Zotero 返回的条目 key 不一致。")
        return result

    def evidence(self, key, max_pages=40, max_chars=90000):
        key = _key(key)
        if not isinstance(max_pages, int) or max_pages < 1 or max_pages > 10000 or not isinstance(max_chars, int) or max_chars < 1 or max_chars > 2000000:
            raise IntegrationError("全文读取上限无效。")
        paper = self.paper(key)
        warnings = ["页码为 PDF 物理页（从 1 起）；印刷页码未知。"]
        pages, total, used, truncated = [], None, 0, False
        for start in range(1, max_pages + 1, 40):
            try:
                data = self._cli("read", key, "--start-page", start, "--end-page", min(start + 39, max_pages))
            except IntegrationError as exc:
                if exc.code == "no_pdf_attachment":
                    warnings.append("没有可读 PDF，证据退回摘要或元数据。")
                    break
                if _unreadable_pdf(exc):
                    # A damaged or unparseable file is a property of the file, not
                    # of the library: degrade this paper instead of failing it.
                    warnings.append("PDF 无法解析（文件可能损坏），证据退回摘要或元数据。")
                    break
                raise
            if data.get("item_key", key) != key:
                raise IntegrationError("全文响应 key 不一致。")
            text = data.get("text")
            if not isinstance(text, str):
                raise IntegrationError("全文响应缺少 text。")
            match = re.search(r"\*\*Total pages in PDF:\*\*\s*(\d+)", text)
            if match:
                observed_total = int(match[1])
                if total is not None and total != observed_total:
                    raise IntegrationError("分页读取期间 PDF 总页数发生变化。")
                total = observed_total
            matches = list(re.finditer(r"^## Page (\d+)\s*$", text, re.M))
            if not matches:
                raise IntegrationError("CLI 全文没有可识别的物理页边界。", "unparseable_pages")
            for i, marker in enumerate(matches):
                number = int(marker[1])
                if number < start or number > min(start + 39, max_pages):
                    raise IntegrationError("CLI 返回页码超出请求范围。")
                if number != len(pages) + 1:
                    raise IntegrationError("CLI 返回的物理页不连续，无法确认覆盖范围。", "incomplete_pages")
                body = text[marker.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)].strip()
                clean = []
                for line in body.splitlines(keepends=True):
                    if line.startswith("> **Garbled in this text:**") or line.startswith("*Flagged pages have"):
                        warnings.append(f"PDF 物理页 {number} 的图表或公式可能抽取失真。")
                    elif line.strip() in ("*[No text layer on this page — it is a scanned image]*", "*[No extractable text on this page]*"):
                        warnings.append(f"PDF 物理页 {number} 无可提取文字，可能是扫描页。")
                    else:
                        clean.append(line)
                body = "".join(clean).strip()
                available = max_chars - used
                if len(body) > available:
                    body, truncated = body[:available], True
                pages.append({"page": number, "text": body, "label": f"PDF 物理页 {number}"})
                used += len(body)
                if used >= max_chars:
                    truncated = True
                    break
            if truncated or total is None or pages[-1]["page"] >= total:
                break
        nonempty = [p for p in pages if p["text"]]
        sparse = bool(pages) and used < max(200, len(pages) * 40)
        if sparse:
            warnings.append("可提取正文极少；可能为扫描件或文本层不完整，不能据此推断全文内容。")
        partial = truncated or total is None or len(pages) < total or len(nonempty) < len(pages) or sparse
        if pages and nonempty:
            coverage = "partial" if partial else "fulltext"
        else:
            coverage = "abstract" if paper["abstract"] else "metadata"
        if truncated:
            warnings.append("正文达到字符上限，末页原文已截断。")
        if total and len(pages) < total:
            warnings.append(f"仅读取 {len(pages)}/{total} 个 PDF 物理页。")
        result = dict(key=key, coverage=coverage, pages=pages, abstract=paper["abstract"], total_pages=total, warnings=list(dict.fromkeys(warnings)))
        result["fingerprint"] = hashlib.sha256(json.dumps({"library": self.library, "evidence": result}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        return result

    def _vector_cache(self):
        """The cache of item vectors and query vectors, created on first use.

        Reading every chunk vector out of the index takes about eleven
        seconds and encoding a query is a network call. Both are worth
        avoiding the second time, so the item vectors live on disk and the
        query vectors live in memory.
        """
        cache = getattr(self, "_vector_cache_instance", None)
        if cache is None:
            from .vector_cache import VectorCache
            root = os.environ.get("PAPER_ROULETTE_DATA_DIR")
            base = Path(root) if root else Path(__file__).resolve().parents[1] / "runtime-data"
            cache = VectorCache(base / "item-vectors.bin")
            self._vector_cache_instance = cache
        return cache

    def _item_vectors(self, allowed):
        """The item-level vectors for these candidates, from cache or index.

        The cache is keyed by the candidate set *and* the state of the index.
        When the index changes -- a new paper, a rebuilt collection -- the
        fingerprint changes with it, so the cached vectors are dropped
        instead of being compared against a library they no longer describe.
        """
        import numpy as np
        from .vector_source import decode_matrix, index_state

        cache = self._vector_cache()
        candidates = sorted(str(key) for key in allowed)
        state = index_state()
        signature = cache.signature(candidates, state if state is not None else "unknown")
        hit = cache.get(candidates, signature)
        if hit is not None:
            matrix, keys = hit
            return keys, matrix, "cache"
        payload = dict(operation="map", library=self.library, allowed_keys=candidates,
                       query="", seed_key="", min_distance=0.0, max_distance=2.0,
                       limit=1, tail=0, include_vectors=True)
        raw = self._run_json([self.tool_python, str(Path(__file__).with_name("semantic_worker.py"))],
                              input_text=json.dumps(payload))
        vectors = raw.get("vectors")
        if not vectors:
            raise IntegrationError("未能读取语义向量。")
        keys = [str(k) for k in raw.get("vector_keys") or []]
        matrix = decode_matrix(vectors, int(raw.get("dimensions") or 0))
        if len(keys) != matrix.shape[0]:
            raise IntegrationError("向量与条目数量不一致。")
        cache.put(keys, matrix, signature)
        return keys, matrix, "index"

    def _query_vector(self, query):
        """The embedding of the query text, cached by the text itself."""
        import numpy as np
        cache = self._vector_cache()
        hit = cache.get_query(query)
        if hit is not None:
            return np.asarray(hit, dtype=np.float32), "cache"
        # The embedding service and its package live in the tool Python, so
        # the encoding is done there and the result comes back over the pipe.
        payload = dict(operation="map", library=self.library, allowed_keys=[],
                       encode_query_only=True, query=query)
        raw = self._run_json([self.tool_python, str(Path(__file__).with_name("semantic_worker.py"))],
                              input_text=json.dumps(payload))
        encoded = raw.get("query_vector")
        if not encoded:
            raise IntegrationError("未能编码查询文本。")
        from .vector_source import decode_matrix
        vector = decode_matrix(encoded, int(raw.get("query_dimensions") or 0)).reshape(-1)
        cache.put_query(query, vector)
        return vector, "network"

    def _score_locally(self, matrix, keys, query_vector):
        """Cosine distance from the query to every paper's item vector.

        The papers are represented by the mean of their chunk vectors, the
        same representation the library map uses, so the distance reported
        here and the position on the map describe one geometry.
        """
        import numpy as np
        data = np.asarray(matrix, dtype=np.float32)
        query = np.asarray(query_vector, dtype=np.float32).reshape(-1)
        if query.size == 0 or not np.isfinite(query).all():
            raise IntegrationError("查询向量无效。")
        if data.ndim != 2 or data.shape[0] != len(keys):
            raise IntegrationError("向量与条目数量不一致。")
        if data.shape[1] != query.size:
            raise IntegrationError("现存向量维度与查询向量不一致，不能比较距离。")
        if not np.isfinite(data).all():
            raise IntegrationError("现存向量数值无效，不能比较距离。")
        norms = np.linalg.norm(data, axis=1)
        if np.any(norms == 0):
            raise IntegrationError("索引含零向量，无法计算余弦距离。")
        unit_query = query / float(np.linalg.norm(query))
        distances = np.clip(1.0 - (data / norms[:, None]) @ unit_query, 0.0, 2.0)
        return [{"key": key, "distance": float(distance)}
                for key, distance in zip(keys, distances)]

    def semantic(self, query="", seed_key="", min_distance=0.0, max_distance=2.0, limit=100, allowed_keys=None):
        if not isinstance(query, str) or len(query) > 20000:
            raise IntegrationError("语义查询无效或过长。")
        if bool(query.strip()) == bool(seed_key):
            raise IntegrationError("语义检索需要主题或种子条目其中一项。")
        if seed_key:
            _key(seed_key)
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (min_distance, max_distance)) or not 0 <= min_distance <= max_distance <= 2:
            raise IntegrationError("余弦距离范围须满足 0 ≤ 最小值 ≤ 最大值 ≤ 2。")
        if not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise IntegrationError("语义结果上限须为 1–1000。")
        library_keys = {p["key"] for p in self.items()}
        if seed_key and seed_key not in library_keys:
            raise IntegrationError("种子条目不在当前文库。")
        allowed = library_keys if allowed_keys is None else {_key(k) for k in allowed_keys}
        if allowed - library_keys:
            raise IntegrationError("候选 key 不在当前文库，已拒绝跨库混用。", "library_mismatch")
        if not allowed:
            raise IntegrationError("当前范围内没有可比较的文献。")
        # Score locally when the vectors are already here: the item vectors
        # are cached on disk and the query's own embedding in memory, so a
        # repeat question costs no network call and no index read.
        try:
            keys, matrix, vector_source = self._item_vectors(allowed)
            if seed_key:
                # A seed points at its own paper; its distance to itself is
                # zero, so it is excluded from the comparison.
                query_vector = matrix[[k for k in keys].index(seed_key)] if seed_key in keys else None
                if query_vector is None:
                    # Not a service failure: it is a fact about this paper,
                    # and the answer is to pick another or index it.
                    raise IntegrationError(
                        "这篇论文还不在语义索引里，无法用它做种子。"
                        "可以在设置页更新语义索引，或换一篇。",
                        "seed_not_indexed")
                query_source = "existing_seed_embeddings"
            else:
                query_vector, query_source = self._query_vector(query.strip())
            rows = self._score_locally(matrix, keys, query_vector)
            rows = [row for row in rows if row["key"] != seed_key]
            rows = [row for row in rows if min_distance <= row["distance"] <= max_distance]
            rows.sort(key=lambda row: (row["distance"], row["key"]))
            return {"items": rows[:limit], "scored_items": len(rows),
                    "matched_items": len(rows),
                    "min_distance": min_distance, "max_distance": max_distance,
                    "query_source": query_source, "vector_source": vector_source,
                    "aggregation": "cosine_distance_to_item_mean_vector",
                    "full_candidate_scan": True,
                    "warnings": ["距离基于每篇文献的条目级均值向量，与库总览页的几何一致。"]}
        except Exception as exc:
            if isinstance(exc, IntegrationError):
                raise
            raise IntegrationError("语义比较不可用：%s" % str(exc)[:200]) from exc

    def semantic_tails(self, query, tail=5, allowed_keys=None, limit=1000, seed_key=''):
        """Score every candidate against a query and return both tails.

        The point is to draw from the extremes without always returning the
        extreme: the closest paper is the same one every time, which makes a
        search out of a discovery tool. A tail is a small band at each end of
        the distance ordering, and the draw picks from it.

        The reference may be a seed paper instead of a phrase: the two
        directions then mean "nearer to this paper" and "farther from it",
        which is the same question with a paper as the subject.
        """
        if seed_key:
            seed_key = _key(seed_key)
        elif not isinstance(query, str) or not query.strip() or len(query) > 20000:
            raise IntegrationError("请先写下一个想法或词组。")
        if not isinstance(tail, int) or not 1 <= tail <= 200:
            raise IntegrationError("随机窗口须为 1–200。")
        library_keys = {p["key"] for p in self.items()}
        allowed = library_keys if allowed_keys is None else {_key(k) for k in allowed_keys}
        if allowed - library_keys:
            raise IntegrationError("候选 key 不在当前文库，已拒绝跨库混用。", "library_mismatch")
        if not allowed:
            raise IntegrationError("当前范围内没有可比较的文献。")
        # Score locally when the vectors are already here: the item vectors
        # are cached on disk and the query's own embedding in memory, so a
        # repeat question costs no network call and no index read.
        try:
            # The seed is read even when it is excluded: its vector is the
            # reference, so it has to be among the ones read.
            read_keys = list(allowed)
            if seed_key and seed_key not in read_keys:
                read_keys.append(seed_key)
            keys, matrix, vector_source = self._item_vectors(read_keys)
            if seed_key:
                query_vector = (matrix[list(keys).index(seed_key)]
                                if seed_key in keys else None)
                if query_vector is None:
                    raise IntegrationError(
                        "这篇论文还不在语义索引里，无法用它做种子。"
                        "可以在设置页更新语义索引，或换一篇。", "seed_not_indexed")
                query_source = "existing_seed_embeddings"
            else:
                query_vector, query_source = self._query_vector(query.strip())
            rows = self._score_locally(matrix, keys, query_vector)
            # The seed's distance to itself is zero, so it is not a
            # candidate for its own neighbourhood.
            if seed_key:
                rows = [row for row in rows if row["key"] != seed_key]
            rows.sort(key=lambda row: (row["distance"], row["key"]))
            tail = int(max(1, min(tail, max(1, len(rows)))))
            return {"items": rows[:limit], "similar_tail": rows[:tail],
                    "dissimilar_tail": list(reversed(rows[-tail:])),
                    "scored_items": len(rows), "matched_items": len(rows),
                    "closest_distance": round(float(rows[0]["distance"]), 6) if rows else None,
                    "farthest_distance": round(float(rows[-1]["distance"]), 6) if rows else None,
                    "tail_size": tail, "query_source": query_source,
                    "vector_source": vector_source,
                    "aggregation": "cosine_distance_to_item_mean_vector",
                    "full_candidate_scan": True,
                    "warnings": ["距离基于每篇文献的条目级均值向量，与库总览页的几何一致。"]}
        except Exception as exc:
            if isinstance(exc, IntegrationError):
                raise
            raise IntegrationError("语义比较不可用：%s" % str(exc)[:200]) from exc

    def status(self):
        self._cli("config")  # Validate CLI availability without returning credentials.
        items, collections = self.items(), self.collections()
        status = dict(available=True, library=dict(self.library), total_items=len(items), total_collections=len(collections), complete=True, warnings=[])
        try:
            status["semantic"] = self._run_json([self.tool_python, str(Path(__file__).with_name("semantic_worker.py"))], input_text=json.dumps({"operation": "status", "library": self.library, "allowed_keys": [p["key"] for p in items]}))
        except IntegrationError as exc:
            status["semantic"] = {"available": False, "error": str(exc)}
            status["warnings"].append(str(exc))
        return status

    def indexed_keys(self):
        """The papers that have a semantic vector, as a set of Zotero keys.

        The index covers the whole library normally, so this is usually
        every paper. It is read rather than assumed, because the index can
        be rebuilt without the application being restarted, and the
        capability check has to reflect what is actually there.
        """
        cached = getattr(self, '_indexed_keys_cache', None)
        if cached is not None:
            return cached
        items = self.items()
        payload = self._run_json(
            [self.tool_python, str(Path(__file__).with_name("semantic_worker.py"))],
            input_text=json.dumps({"operation": "status", "library": self.library,
                                    "allowed_keys": [p["key"] for p in items]}))
        keys = set(payload.get("indexed_keys") or [])
        self._indexed_keys_cache = keys
        return keys

    def find_by_doi(self, doi):
        """Exact DOI lookup. Plain `search <doi>` is a fuzzy cross-field match and
        must not be used for deduplication."""
        if not isinstance(doi, str) or not doi.strip():
            raise IntegrationError("DOI 无效。")
        doi = doi.strip()
        conditions = json.dumps([{"field": "DOI", "operation": "is", "value": doi}])
        data = self._cli("search", "--mode", "advanced", "--conditions", conditions, "--detail", "full")
        items = data.get("items") or []
        hits = []
        for item in items:
            self._check_library(item)
            if str(item.get("doi") or item.get("DOI") or "").strip().lower() == doi.lower():
                hits.append(item)
        return hits

    def add_tags(self, key, tags):
        """Union semantics: never removes or replaces the user's own tags."""
        cleaned = [str(t).strip() for t in tags if str(t).strip()]
        if not cleaned:
            return []
        data = self._cli("edit", key, "--add-tags", ",".join(cleaned))
        return cleaned

    def ensure_collection(self, name, parent_key=None):
        """Find a collection by exact name under a parent, or create it."""
        found = self._cli("collections", "search", name)
        for key, row_name, parent in _parse_collection_search(found.get("text", "")):
            if row_name == name and (parent_key is None or parent == parent_key):
                return key, False
        args = ["collections", "create", name]
        if parent_key:
            args += ["--parent", parent_key]
        created = self._cli(*args)
        match = re.search(r"Collection key:\s*`?([A-Z0-9]{8})`?", str(created.get("text") or ""))
        if not match:
            raise IntegrationError("创建合集后没有返回 key。")
        return match.group(1), True

    def collection_contains(self, key, collection_key):
        data = self._cli("get", "metadata", key)
        return collection_key in (data.get("data", {}).get("collections") or [])

    def add_to_collection(self, key, collection_key):
        self._cli("collections", "manage", "--item-keys", key, "--add-to", collection_key)
        return True

    def has_child_note(self, key, marker):
        """True when this item already carries a child note containing marker."""
        data = self._cli("notes", "list", "--item-key", key)
        for note in data.get("notes") or []:
            body = " ".join(str(note.get(field) or "") for field in ("text", "html", "title"))
            if marker and marker in body:
                return True
        return False

    def child_note_texts(self, key):
        """Bodies of the item's child notes, for marker checks."""
        data = self._cli("notes", "list", "--item-key", key)
        texts = []
        for note in data.get("notes") or []:
            body = note.get("text") or note.get("html") or note.get("title") or ""
            if body:
                texts.append(body)
        return texts

    def add_child_note(self, key, markdown):
        """Attach a child note. Returns the note key when the CLI reports one.

        A note created without a title comes back as "CLI Note"; the CLI derives
        the title from the first line only when the note is written again, so we
        write it twice with its own key.
        """
        data = self._cli("notes", "create", "--item-key", key, "--text", markdown)
        text = str(data.get("text") or "")
        match = re.search(r"([A-Z0-9]{8})", text)
        note_key = match.group(1) if match else ""
        if note_key:
            self._cli("notes", "update", "--item-key", note_key, "--text", markdown)
        return note_key

    def set_extra(self, key, extra):
        self._cli("edit", key, "--extra", extra)
        return extra

    def get_extra(self, key):
        data = self._cli("get", "metadata", key)
        return str(data.get("data", {}).get("extra") or "").strip()

    def import_doi(self, doi):
        if not isinstance(doi, str):
            raise IntegrationError("DOI 无效。")
        doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi.strip(), flags=re.I)
        if not re.fullmatch(r"10\.\d{4,9}/[^\s\x00-\x1f]+", doi) or len(doi) > 1000:
            raise IntegrationError("DOI 格式无效。")
        data = self._cli("add", "doi", doi, "--if-exists", "skip")
        self._cache.clear()
        return {**data, "doi": doi, "indexed": False, "warnings": ["未自动更新语义索引。"]}
