"""Local, single-user Paper Roulette application."""
import hashlib
import json
import os
import re
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Body
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .store import Store, now
from . import journals
from . import item_types
from . import words as words_module
from . import settings
from . import attach
from . import figures
from .corpus import SourceRef
from .corpus import aliases_for, work_id_for
from .snapshot import build_snapshot, snapshot_from_keys, compare_to_library, describe as describe_snapshot
from .corpus_builder import CorpusBuilder, enrich_availability
from .sources import SourceError, SourceRegistry
from . import export as export_module
from .bridge import BridgeError, bridge_summary, review_question as bridge_review_question, validate_bridge
from . import bridge_explore
from .zotero import ZoteroGateway, IntegrationError
from .analysis import Analyzer, AnalysisError, _base_url, _endpoint
from . import document_profile
from . import field_status
from . import migrate
from . import profile_fields

ROOT = Path(__file__).resolve().parent.parent
# The settings file is consulted after the environment, so an exported
# variable still wins and a value saved in the interface takes over from
# the default.
DATA = Path(settings.value_of('data.dir') or (ROOT / 'runtime-data'))

# One place rather than a dozen: modules that read a path from the
# environment, and the worker processes that inherit it, all see what was
# saved on the settings page. Anything exported for this run still wins.
settings.apply_to_environment()
KEY = re.compile(r'^[A-Z0-9]{8}$')
MODES = {'random', 'collection', 'forgotten', 'distant', 'related', 'type',
         'extreme', 'words'}


class Draw(BaseModel):
    mode: str = 'random'
    collection: str = ''
    query: str = Field(default='', max_length=1000)
    seed_key: str = ''
    min_distance: float = Field(default=0, ge=0, le=2)
    max_distance: float = Field(default=2, ge=0, le=2)
    exclude: list[str] = Field(default_factory=list, max_length=2000)
    articles_only: bool = False
    #: Zotero item types to draw from. Empty means every type.
    item_types: list[str] = Field(default_factory=list, max_length=20)
    #: Which end of the distance ordering to draw from.
    extreme: str = 'similar'
    #: How many papers at each end form the random window.
    tail: int = Field(default=5, ge=1, le=200)
    #: Terms picked from the word cloud.
    terms: list[str] = Field(default_factory=list, max_length=20)
    corpus_id: str = ''


class Feedback(BaseModel):
    favorite: bool | None = None
    read: bool | None = None
    note: str | None = Field(default=None, max_length=50000)


class Topic(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    keys: list[str] = Field(max_length=500)
    id: str | None = None


class AnalyzeRequest(BaseModel):
    keys: list[str] = Field(default_factory=list, max_length=30)
    external: list[dict] = Field(default_factory=list, max_length=30)
    question: str = Field(default='', max_length=3000)
    refresh: bool = False
    allow_cloud: bool = False
    #: The corpus this analysis ran on. The snapshot records it so the
    #: report can be traced back to the material it used.
    corpus_id: str = ''


class Subscription(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    url: str = Field(default='', max_length=2000)
    issn: str = ''


class GroupRequest(BaseModel):
    instruction: str = Field(default='', max_length=1000)
    allow_cloud: bool = False


class JournalReviewRequest(BaseModel):
    subscription: str = Field(min_length=1, max_length=100)
    question: str = Field(default='', max_length=2000)
    max_picks: int = Field(default=8, ge=1, le=30)
    issue: str = Field(default='', max_length=60)
    since: str = Field(default='', max_length=40)
    until: str = Field(default='', max_length=40)
    latest: int = Field(default=0, ge=0, le=60)
    allow_cloud: bool = False


class ReindexRequest(BaseModel):
    confirm: bool = False
    force: bool = False


class TranslateRequest(BaseModel):
    items: list[dict] = Field(default_factory=list, max_length=40)
    target_language: str = Field(default='简体中文', max_length=50)
    allow_cloud: bool = False


class ImportDOI(BaseModel):
    doi: str = Field(min_length=7, max_length=300)
    confirm: bool = False


class DepositRequest(BaseModel):
    external_id: str = Field(min_length=1, max_length=120)
    title: str = Field(default='', max_length=1000)
    journal: str = Field(default='', max_length=300)
    doi: str = Field(default='', max_length=300)
    date: str = Field(default='', max_length=60)
    url: str = Field(default='', max_length=1000)
    abstract: str = Field(default='', max_length=20000)
    source: str = Field(default='', max_length=60)
    collection: str = Field(default='', max_length=200)
    reason: str = Field(default='', max_length=2000)
    translated_title: str = Field(default='', max_length=1000)
    subscription: str = Field(default='', max_length=100)


def check_key(key):
    if not KEY.fullmatch(key):
        raise HTTPException(422, '文献标识应为 8 位 Zotero key。')
    return key



def cached_tails(app, gateway, query, tail, allowed, ttl=900.0, seed_key=''):
    """Score a query against the library, reusing a recent result.

    The full scan takes about twenty seconds because every chunk of every
    paper is compared. The same idea asked twice in a row should not pay that
    twice, so the result is kept briefly, keyed by the query and the exact
    candidate set.
    """
    import hashlib
    # The seed is part of the question. With only the text in the key,
    # every seed-based call would have shared one entry — and the text is
    # empty when the reference is a seed.
    signature = hashlib.sha256(
        (seed_key + '|' + query + '|' + str(tail) + '|'
         + '|'.join(sorted(allowed))).encode()).hexdigest()
    cache = app.state.semantic_cache
    now = time.monotonic()
    with app.state.lock:
        entry = cache.get(signature)
        if entry and now - entry[0] < ttl:
            return entry[1]
    result = gateway.semantic_tails(query, tail=tail, allowed_keys=allowed,
                                    seed_key=seed_key)
    with app.state.lock:
        if len(cache) > 40:
            # Drop the oldest entries; the cache is a convenience, not a store.
            for key in sorted(cache, key=lambda k: cache[k][0])[:20]:
                cache.pop(key, None)
        cache[signature] = (now, result)
    return result

def candidate_keys(papers, params):
    """The keys to compare against, with the seed kept in.

    The seed's own vector is the reference, so it has to be among the ones
    read, and it is usually excluded: the reader drew that paper and then
    explored from it, and a draw is excluded for the rest of the round.
    What drops it from the results is the comparison itself, so it cannot be
    drawn as its own neighbour.
    """
    keys = [p['key'] for p in papers if p['key'] not in params.exclude]
    if params.seed_key and params.seed_key not in keys:
        keys.append(params.seed_key)
    return keys


def select_candidate(papers, params, seen, rng=secrets.SystemRandom()):
    wanted_types = [str(t).strip() for t in (getattr(params, 'item_types', None) or []) if str(t).strip()]
    candidates = [p for p in papers if p['key'] not in params.exclude]
    # The collection scope narrows the population first, then the type filter
    # applies inside what is left. The other order would answer "a thesis
    # anywhere in the library" with "a thesis in this collection" and quietly
    # return nothing.
    if params.collection:
        candidates = [p for p in candidates if params.collection in p.get('collections', [])]
    # "Only journal and conference papers" and an explicit type choice are two
    # filters on the same thing. When the user has chosen types, those choices
    # are the more specific instruction and the switch steps aside; otherwise
    # the two would silently cancel each other out and leave nothing to draw.
    if wanted_types:
        candidates = item_types.filter_by_types(candidates, wanted_types)
    elif params.articles_only:
        candidates = [p for p in candidates if p.get('item_type') in ('journalArticle', 'conferencePaper')]
    if params.mode == 'forgotten' and candidates:
        unseen = [p for p in candidates if p['key'] not in seen]
        if unseen:
            candidates = unseen
        else:
            oldest = min(seen[p['key']] for p in candidates)
            candidates = [p for p in candidates if seen[p['key']] == oldest]
    if not candidates:
        raise HTTPException(404, '当前范围没有可抽取的文献。请扩大范围，或清空本轮排除记录。')
    return rng.choice(candidates), len(candidates)


def report_markdown(report):
    """Markdown export of a saved report (see export.py for the shared logic)."""
    return export_module.report_markdown(report)


def corpus_summary(members: list) -> dict:
    """How a collection's members break down.

    The same counting the preview uses, so the Studio and the picker
    cannot disagree about what a collection contains.
    """
    from .corpus import CorpusMember, summarize
    as_members = {}
    for member in members or []:
        item = CorpusMember(
            work_id=str(member.get('work_id') or ''),
            zotero_key=str(member.get('zotero_key') or ''),
            doi=str(member.get('doi') or ''),
            title=str(member.get('title') or ''),
            provenance=list(member.get('provenance') or []),
            availability=dict(member.get('availability') or {}))
        as_members[item.work_id] = item
    return summarize(as_members)


def _with_slot(app, job):
    """Wrap a job so that it gives its slot back when it ends.

    The semaphore that limits how many jobs run at once is taken when a
    job is submitted. Only one kind of job gave it back, so every other
    kind used one of the four slots for ever — and after four the tool
    could not start any job at all.

    The wrapper is the right place: it sees every job, whatever it is, and
    it releases whether the job succeeded or failed.
    """
    def run(*args, **kwargs):
        try:
            return job(*args, **kwargs)
        finally:
            try:
                app.state.job_slots.release()
            except ValueError:
                # The semaphore was already at its limit, which means the
                # slot was not taken for this job.
                pass
    return run


def create_app(gateway=None, analyzer=None, store=None):
    demo_mode = str(settings.value_of('app.demo') or '').strip().lower() in ('1', 'true', 'yes', 'on')
    if demo_mode and (gateway is None or analyzer is None):
        from .demo import DemoAnalyzer, DemoGateway
        gateway = gateway or DemoGateway()
        analyzer = analyzer or DemoAnalyzer()
    app = FastAPI(title='Paper Roulette', docs_url=None, redoc_url=None)
    app.state.gateway = gateway or ZoteroGateway()
    app.state.analyzer = analyzer or Analyzer()
    # The demo mode gets its own store. Sharing one meant a demo run wrote
    # into the file the real runs use, so a screenshot of the demo could
    # show a collection built from the real library.
    app.state.store = store or Store(
        DATA / ('discoveries-demo.sqlite' if demo_mode else 'discoveries.sqlite'))
    app.state.demo = demo_mode
    app.state.token = secrets.token_urlsafe(32)
    app.state.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='paper-review')
    app.state.job_slots = threading.BoundedSemaphore(4)
    app.state.subscription_locks = {}
    app.state.lock = threading.Lock()
    app.state.draw_lock = threading.Lock()
    # Scoring every paper against a query takes about twenty seconds, so the
    # result is kept for a while. The cache is keyed by the query and the
    # candidate set, so a different idea or a different scope is a miss.
    app.state.semantic_cache = {}
    app.state.semantic_cache_ttl = 900.0
    g, a, s = app.state.gateway, app.state.analyzer, app.state.store
    # The stored member identities are brought up to the current scheme:
    # they used to be the Zotero key, and a DOI is what makes the same
    # paper recognisable by two routes. A store that cannot be migrated
    # is a store whose collections may be off, so it is reported rather
    # than allowed to stop the application from starting.
    try:
        dois = {}
        for paper in (g.items() if not demo_mode else []):
            key = str(paper.get('key') or '')
            if key and paper.get('doi'):
                dois[key] = paper['doi']
        changed = s.migrate_member_identities(dois)
        if changed:
            print('已更新 %d 条研究集合成员的身份' % changed)
    except Exception as exc:
        print('研究集合成员身份未能更新：%s' % str(exc)[:200])

    @app.middleware('http')
    async def local_only(request: Request, call_next):
        host = request.headers.get('host', '').split(':')[0]
        if host not in ('127.0.0.1', 'localhost', 'testserver'):
            return JSONResponse({'detail': '仅允许从本机访问。'}, 403)
        origin = request.headers.get('origin')
        if origin and origin not in (str(request.base_url).rstrip('/'), 'http://localhost:' + str(request.url.port or 80), 'http://127.0.0.1:' + str(request.url.port or 80)):
            return JSONResponse({'detail': '请求来源不受支持。请在本地应用页面操作。'}, 403)
        if request.method not in ('GET', 'HEAD', 'OPTIONS') and request.headers.get('x-paper-token') != app.state.token:
            return JSONResponse({'detail': '页面已失效，请刷新后重试。'}, 403)
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        if request.url.path.startswith('/static') or request.url.path == '/':
            response.headers['Cache-Control'] = 'no-store, must-revalidate'
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
        return response

    @app.exception_handler(IntegrationError)
    @app.exception_handler(AnalysisError)
    @app.exception_handler(journals.JournalError)
    async def integration_error(request, exc):
        #: Failures that are the request's own, rather than the
        #: environment's. A 503 says "try again later", which is wrong
        #: advice when the answer is "that paper is not here".
        request_errors = {'invalid_key': 422, 'library_mismatch': 422,
                          'not_found': 404, 'empty_library': 422,
                          'seed_not_indexed': 422}
        status = request_errors.get(getattr(exc, 'code', ''), 503)
        return JSONResponse({'detail': str(exc)}, status)

    @app.get('/')
    def index():
        return FileResponse(Path(__file__).parent / 'static' / 'index.html')

    @app.get('/favicon.ico', include_in_schema=False)
    def favicon():
        return Response(status_code=204)

    @app.get('/api/bootstrap')
    def bootstrap():
        return {'token': app.state.token, 'ai': a.status(), 'version': '0.1.0',
                'scope_note': '阅读状态与访问时间仅指本工具内的记录。', 'session': 'Paper Roulette',
                'demo': app.state.demo,
                # The field and axis vocabularies are owned by the server
                # modules. The browser gets them rather than keeping a second
                # copy: with ninety-odd field labels a duplicated map drifts,
                # and the reader then sees an English field name in a Chinese
                # report.
                'vocabulary': {
                    'fields': profile_fields.FIELD_LABELS,
                    'axes': {axis: document_profile.VOCABULARY[axis]
                             for axis in document_profile.AXES},
                    'axis_labels': document_profile.AXIS_LABELS,
                    'profiles': document_profile.PROFILES,
                    'modules': document_profile.MODULES,
                    'statuses': field_status.STATUS_LABELS,
                }}

    @app.get('/api/status')
    def status():
        return {'zotero': g.status(), 'ai': a.status(), 'data_dir': str(s.path.parent)}

    def collection_scope(collection):
        if not collection:
            return None
        cols = g.collections()
        if collection not in {c['key'] for c in cols}:
            raise HTTPException(422, '所选 Zotero 合集已不存在，请刷新文献库。')
        # The same expansion the corpus sources use, so "a collection"
        # cannot mean two different sets of papers.
        from .sources import expand_collection_keys
        return expand_collection_keys({collection}, cols)

    @app.get('/api/library')
    def library(q: str = '', collection: str = '', tag: str = '', journal: str = '', issue: str = '', year_from: int = 0, year_to: int = 9999, limit: int = 1000, refresh: bool = False):
        papers = g.items(refresh=refresh)
        q = q.casefold().strip()
        scope = collection_scope(collection)
        selected = [p for p in papers if (scope is None or scope.intersection(p.get('collections', []))) and (not tag or tag in p.get('tags', [])) and (not journal or journal.casefold() in p.get('journal', '').casefold()) and (not q or q in ' '.join([p.get('title', ''), ' '.join(p.get('authors', [])), ' '.join(p.get('tags', []))]).casefold()) and (not p.get('year') or year_from <= p['year'] <= year_to)]
        if issue:
            # Detail calls only for the selected journal range. No silent issue filter on summaries.
            selected = [g.paper(p['key']) for p in selected]
            selected = [p for p in selected if str(p.get('issue', '')) == issue]
        selected.sort(key=lambda p: (str(p.get('date') or ''), p['key']), reverse=True)
        return {'items': selected[:max(1, min(limit, 2000))], 'count': len(selected), 'total': len(papers)}

    @app.get('/api/collections')
    def collections():
        return {'collections': g.collections()}

    @app.get('/api/semantic')
    def semantic(q: str = '', seed_key: str = '', collection: str = '', min_distance: float = 0, max_distance: float = 2, limit: int = 50):
        papers = g.items()
        scope = collection_scope(collection)
        allowed = [p['key'] for p in papers if scope is None or scope.intersection(p.get('collections', []))]
        if seed_key:
            check_key(seed_key)
        result = g.semantic(query=q, seed_key=seed_key, min_distance=min_distance, max_distance=max_distance, limit=min(max(limit, 1), 1000), allowed_keys=allowed)
        lookup = {p['key']: p for p in papers}
        result['papers'] = [lookup[x['key']] | {'distance': x.get('distance')} for x in result.get('items', []) if x['key'] in lookup]
        return result

    @app.post('/api/draw')
    def draw(params: Draw):
        if params.mode not in MODES:
            raise HTTPException(422, '请选择可用的抽卡模式。')
        if params.mode == 'collection' and not params.collection and not params.corpus_id:
            raise HTTPException(422, '请先选择一个 Zotero 合集，或用材料选择器指定研究集合。')
        if params.mode == 'type' and not params.item_types:
            raise HTTPException(422, '请至少选择一种文献类型。')
        if params.mode == 'extreme' and not params.query.strip() and not params.seed_key:
            raise HTTPException(422, '请先写下你的想法，或指定一篇种子文献。')
        if params.mode == 'words' and not params.terms:
            raise HTTPException(422, '请至少点选一个词。')
        if params.mode == 'extreme' and params.extreme not in ('similar', 'dissimilar'):
            raise HTTPException(422, '只能选择最相似或最不相似。')
        if params.min_distance > params.max_distance:
            raise HTTPException(422, '最小距离不能大于最大距离。')
        with app.state.draw_lock:
            papers = g.items()
            scope = collection_scope(params.collection)
            if scope is not None:
                papers = [p for p in papers if scope.intersection(p.get('collections', []))]
            # A corpus narrows the candidate set to the material the user
            # assembled, so every mode draws from it rather than the whole
            # library. It applies after the collection scope, because the two
            # can be combined: a corpus that is itself a collection, and a
            # collection within a corpus.
            if params.corpus_id:
                corpus = s.corpus(params.corpus_id)
                if corpus is None:
                    raise HTTPException(404, '研究集合不存在。')
                wanted = {member.get('zotero_key') for member in corpus.get('members') or []}
                wanted.discard('')
                papers = [paper for paper in papers if paper.get('key') in wanted]
                if not papers:
                    if params.collection:
                        raise HTTPException(404, '所选研究集合与这个合集没有重合的文献。')
                    raise HTTPException(404, '研究集合里没有可抽取的文献。')
            detail = {}
            if params.mode in ('distant', 'related'):
                if not params.query and not params.seed_key:
                    raise HTTPException(422, '请填写研究主题，或指定一篇种子文献。')
                if params.mode == 'related' and not params.seed_key:
                    raise HTTPException(422, '关联抽取需要指定种子文献。')
                if params.seed_key:
                    check_key(params.seed_key)
                allowed = candidate_keys(papers, params)
                # Request the complete filtered population, not a nearest-neighbour top-k.
                detail = g.semantic(query='' if params.seed_key else params.query, seed_key=params.seed_key, min_distance=params.min_distance, max_distance=params.max_distance, limit=max(1, len(allowed)), allowed_keys=allowed)
                distances = {x['key']: x['distance'] for x in detail.get('items', [])}
                papers = [p | {'distance': distances[p['key']]} for p in papers if p['key'] in distances]
            elif params.mode == 'extreme':
                # One idea, two directions: the papers closest to it and the
                # ones farthest from it, each drawn from a small window at its
                # end so the draw stays a chance encounter rather than a
                # lookup for the single nearest paper.
                allowed = candidate_keys(papers, params)
                if not allowed:
                    raise HTTPException(404, '当前范围没有可抽取的文献。')
                try:
                    detail = cached_tails(app, g, params.query, params.tail, allowed,
                                          app.state.semantic_cache_ttl,
                                          seed_key=params.seed_key)
                except IntegrationError as exc:
                    # A coded error says something about the request, and the
                    # handler maps it by code. Wrapping it here turned "this
                    # paper is not indexed" into "the comparison is
                    # unavailable".
                    if getattr(exc, 'code', ''):
                        raise
                    raise HTTPException(503, f'语义比较不可用：{exc}')
                tail_key = 'similar_tail' if params.extreme == 'similar' else 'dissimilar_tail'
                window = detail.get(tail_key) or []
                if not window:
                    raise HTTPException(404, '没有可比较的文献：索引可能没有覆盖当前范围。')
                chosen_row = secrets.SystemRandom().choice(window)
                lookup = {p['key']: p for p in papers}
                paper = lookup.get(chosen_row['key'])
                if paper is None:
                    raise HTTPException(404, '抽中的文献已不在当前范围。')
                paper = dict(paper) | {'distance': chosen_row.get('distance')}
                s.event(paper['key'], 'draw', {'mode': params.mode, 'direction': params.extreme,
                                               'distance': chosen_row.get('distance')})
                return {'paper': paper, 'candidates': len(window),
                        'feedback': s.feedback(paper['key']),
                        'semantic': {k: v for k, v in detail.items()
                                     if k not in ('items', 'similar_tail', 'dissimilar_tail')}}
            elif params.mode == 'words':
                # The words picked from the cloud become one query. More words
                # make the query more specific and the draw more concentrated.
                allowed = candidate_keys(papers, params)
                if not allowed:
                    raise HTTPException(404, '当前范围没有可抽取的文献。')
                query = ' '.join(dict.fromkeys(str(t).strip() for t in params.terms if str(t).strip()))
                try:
                    detail = cached_tails(app, g, query, params.tail, allowed,
                                          app.state.semantic_cache_ttl)
                except IntegrationError as exc:
                    # A coded error says something about the request, and the
                    # handler maps it by code. Wrapping it here turned "this
                    # paper is not indexed" into "the comparison is
                    # unavailable".
                    if getattr(exc, 'code', ''):
                        raise
                    raise HTTPException(503, f'语义比较不可用：{exc}')
                window = detail.get('similar_tail') or []
                if not window:
                    raise HTTPException(404, '没有找到与所选词语相近的文献。')
                chosen_row = secrets.SystemRandom().choice(window)
                lookup = {p['key']: p for p in papers}
                paper = lookup.get(chosen_row['key'])
                if paper is None:
                    raise HTTPException(404, '抽中的文献已不在当前范围。')
                paper = dict(paper) | {'distance': chosen_row.get('distance')}
                s.event(paper['key'], 'draw', {'mode': params.mode, 'terms': params.terms,
                                               'distance': chosen_row.get('distance')})
                return {'paper': paper, 'candidates': len(window),
                        'feedback': s.feedback(paper['key']),
                        'semantic': {k: v for k, v in detail.items()
                                     if k not in ('items', 'similar_tail', 'dissimilar_tail')}}
            chosen, count = select_candidate(papers, params.model_copy(update={'collection': ''}), s.last_seen())
            paper = g.paper(chosen['key'])
            if 'distance' in chosen:
                paper['distance'] = chosen['distance']
            s.event(paper['key'], 'draw', {'mode': params.mode, 'candidates': count, 'distance': chosen.get('distance')})
            return {'paper': paper, 'candidates': count, 'feedback': s.feedback(paper['key']), 'semantic': {k: v for k, v in detail.items() if k != 'items'}}

    def corpus_builder():
        """The builder that turns sources into material.

        The Atlas clusters come from the map module's current computation.
        They are not passed in as data but as a callable, so a corpus that
        references a partition takes the result that is already computed
        rather than triggering another projection, which takes a hundred
        seconds.
        """
        builder = getattr(app.state, 'corpus_builder', None)
        if builder is None:
            def atlas_clusters():
                """The partitions of the current map computation.

                Taken from the map module's cached result. If nothing has
                been computed yet, the map is built once: a corpus that
                references a partition is asking for one, and the first
                computation takes about a hundred seconds.
                """
                reader = getattr(app.state, 'current_clusters', None)
                if reader is None:
                    return {}
                try:
                    buckets = reader(g)
                    if not buckets:
                        buckets = reader(g, compute=True)
                    return buckets
                except Exception:
                    return {}

            registry = SourceRegistry(g, store=s)
            builder = CorpusBuilder(registry, g,
                                    atlas_clusters=atlas_clusters,
                                    indexed_keys=indexed_keys)
            # A partition is only meaningful together with the computation
            # that produced it, so the registry has to be able to say which
            # computation is current.
            registry.partition_signatures = atlas_signature
            app.state.corpus_builder = builder
        return builder

    def atlas_signature() -> str:
        """The signature of the current Atlas computation.

        Taken from the map module's cached result, so it describes the
        partition numbers the user actually saw. Empty when the map has
        not been built, in which case a partition cannot be checked and
        is resolved by number alone.
        """
        try:
            from . import map_routes
            return str(getattr(map_routes, 'current_signature', '') or '')
        except Exception:
            return ''

    def session_material(session, keys=None, corpus_id=''):
        """The material on one side of an exploration.

        Read from the library, so the model sees the real titles and the
        real abstracts rather than a list of keys.
        """
        wanted = set(str(key) for key in (keys or []) if str(key))
        for key in (session.get('seeds') or []):
            wanted.add(str(key))
        if corpus_id:
            corpus = s.corpus(corpus_id)
            if corpus:
                for member in (corpus.get('members') or []):
                    key = str(member.get('zotero_key') or '')
                    if key:
                        wanted.add(key)
        if not wanted:
            return []
        try:
            papers = g.items()
        except Exception:
            papers = []
        out = []
        for paper in papers:
            if str(paper.get('key') or '') not in wanted:
                continue
            out.append({
                'key': paper.get('key'),
                'title': paper.get('title') or '',
                'excerpt': (paper.get('abstract') or '')[:2000],
                'year': paper.get('year'),
            })
        return out

    def indexed_keys():
        """The papers that have a semantic vector.

        The index covers the whole library, so this is normally every paper.
        It is read rather than assumed, because the index can be rebuilt
        without the application being restarted, and the capability check
        has to reflect what is actually there.
        """
        try:
            return g.indexed_keys()
        except Exception:
            return set()

    @app.get('/api/corpora')
    def list_corpora():
        rows = s.corpora()
        for row in rows:
            row['corpus_id'] = row.pop('id', '')
        return {'corpora': rows}

    @app.get('/api/corpora/compare')
    def compare_corpora(a: str = '', b: str = ''):
        """Two collections, side by side.

        The interesting number is what they share and what each has alone:
        the overlap is where the user's two selections meet, and the
        difference is what each contributed.
        """
        if not a or not b:
            raise HTTPException(422, '请给出两个研究集合。')
        first = s.corpus(a)
        second = s.corpus(b)
        if first is None or second is None:
            raise HTTPException(404, '有一个研究集合不存在。')
        left = {m.get('work_id') for m in (first.get('members') or [])}
        right = {m.get('work_id') for m in (second.get('members') or [])}
        shared = sorted(left & right)
        return {
            'a': {'corpus_id': a, 'name': first.get('name', ''), 'count': len(left)},
            'b': {'corpus_id': b, 'name': second.get('name', ''), 'count': len(right)},
            'shared': len(shared),
            'only_a': len(left - right),
            'only_b': len(right - left),
            'shared_keys': shared[:500],
            'only_a_keys': sorted(left - right)[:500],
            'only_b_keys': sorted(right - left)[:500],
        }

    @app.get('/api/corpora/{corpus_id}')
    def get_corpus(corpus_id: str):
        row = s.corpus(corpus_id)
        if row is None:
            raise HTTPException(404, '研究集合不存在。')
        row['corpus_id'] = row.pop('id', corpus_id)
        row['member_count'] = len(row.get('members') or [])
        return row

    @app.post('/api/corpora')
    def create_corpus(body: dict = Body(default={})):
        """Save a body of material the user assembled."""
        name = str(body.get('name') or '').strip()
        if not name:
            raise HTTPException(422, '研究集合需要名字。')
        builder = corpus_builder()
        try:
            corpus = builder.build(
                body.get('sources') or [], body.get('operations') or [],
                body.get('filters') or {}, name=name,
                description=str(body.get('description') or ''),
                membership_mode=str(body.get('membership_mode') or 'live'),
                # The preview took the hand-picked papers; the build has to
                # take them too, or what the user saw is not what they got.
                keys_hint=body.get('manual_keys'))
        except SourceError as exc:
            raise HTTPException(422, exc.message) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        record = {'corpus_id': corpus.corpus_id, 'name': corpus.name,
                  'description': corpus.description, 'membership_mode': corpus.membership_mode,
                  'sources': [s.to_json() for s in corpus.sources], 'filters': corpus.filters,
                  'operations': corpus.operations, 'corpus_version': corpus.corpus_version,
                  'corpus_fingerprint': corpus.corpus_fingerprint,
                  # The keys the hand-picked papers were chosen from. A
                  # corpus is its rules, so the rules have to be kept.
                  'manual_keys': list(body.get('manual_keys') or []),
                  # What the sources could not see, and whether they saw everything.
                  'warnings': list(corpus.warnings), 'complete': bool(corpus.complete)}
        stored = s.save_corpus(record, corpus.members)
        stored['corpus_id'] = stored.pop('id', corpus.corpus_id)
        stored['warnings'] = getattr(corpus, 'warnings', [])
        stored['member_count'] = len(corpus.members)
        # The members are not returned: the interface asks for the
        # collection's id and the feature that will use it reads the
        # members it needs. Sending all of them made this response 699 KB
        # for a collection of 798 papers, to deliver 798 keys.
        stored['members'] = [{'work_id': member.get('work_id'),
                              'zotero_key': member.get('zotero_key')}
                             for member in (corpus.members or [])]
        return stored

    @app.post('/api/corpora/preview')
    def preview_corpus(body: dict = Body(default={})):
        """What a combination would produce, without saving it.

        This is what the material picker calls while the user is choosing,
        so the number they see is the number they get.
        """
        builder = corpus_builder()
        try:
            preview = builder.preview(body.get('sources') or [], body.get('operations') or [],
                                      body.get('filters') or {},
                                      keys_hint=body.get('manual_keys'))
        except SourceError as exc:
            raise HTTPException(422, exc.message) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        result = preview.to_json()
        result['multi_source'] = getattr(preview, 'multi_source', 0)
        return result

    @app.patch('/api/corpora/{corpus_id}')
    def edit_corpus(corpus_id: str, body: dict = Body(default={})):
        """Change a collection's name, description or filters.

        The members are not touched. A live collection's members follow
        its rules when it is refreshed, so changing the filters changes
        what it will contain; a snapshot's do not, and saying so is part
        of the answer.
        """
        row = s.corpus(corpus_id)
        if row is None:
            raise HTTPException(404, '研究集合不存在。')
        record = {
            'corpus_id': corpus_id,
            'name': str(body.get('name') or row.get('name') or ''),
            'description': str(body.get('description') or row.get('description') or ''),
            'membership_mode': str(body.get('membership_mode') or row.get('membership_mode') or 'live'),
            'sources': body.get('sources') if 'sources' in body else row.get('sources') or [],
            'filters': body.get('filters') if 'filters' in body else row.get('filters') or {},
            'operations': body.get('operations') if 'operations' in body else row.get('operations') or [],
            'corpus_version': int(row.get('corpus_version') or 1),
            'corpus_fingerprint': row.get('corpus_fingerprint') or '',
            'manual_keys': body.get('manual_keys') if 'manual_keys' in body else row.get('manual_keys') or [],

            # Editing the rules does not change what the sources could
            # see; that is settled when the collection is built or
            # refreshed.
            'warnings': row.get('warnings') or [],
            'complete': bool(row.get('complete', True)),        }
        if not str(record['name']).strip():
            raise HTTPException(422, '研究集合需要名字。')
        # The members stay as they are: the rules changed, and a refresh
        # applies them.
        stored = s.save_corpus(record, None)
        stored['corpus_id'] = stored.pop('id', corpus_id)
        stored['member_count'] = len(row.get('members') or [])
        stored['note'] = ('筛选条件已改，刷新后成员才会变。'
                           if record['membership_mode'] == 'live'
                           else '这是快照，筛选条件不影响已有成员。')
        return stored

    @app.get('/api/corpora/{corpus_id}/detail')
    def corpus_detail(corpus_id: str):
        """Everything the Studio shows about one collection."""
        row = s.corpus(corpus_id)
        if row is None:
            raise HTTPException(404, '研究集合不存在。')
        members = row.get('members') or []
        summary = corpus_summary(members)
        return {
            'corpus_id': corpus_id,
            'name': row.get('name', ''),
            'description': row.get('description', ''),
            'membership_mode': row.get('membership_mode', 'live'),
            'corpus_version': row.get('corpus_version', 1),
            'corpus_fingerprint': row.get('corpus_fingerprint', ''),
            'sources': row.get('sources') or [],
            'filters': row.get('filters') or {},
            'operations': row.get('operations') or [],
            'manual_keys': row.get('manual_keys') or [],
            'member_count': len(members),
            'warnings': list(row.get('warnings') or []),
            'complete': bool(row.get('complete', True)),
            'by_source': summary['by_source'],
            'availability': summary['availability'],
            'multi_source': summary['multi_source'],
            'versions': s.corpus_versions(corpus_id),
            'created_at': row.get('created', ''),
            'updated_at': row.get('updated', ''),
        }

    @app.post('/api/corpora/{corpus_id}/refresh')
    def refresh_corpus(corpus_id: str):
        """Resolve a live corpus again and record what changed.

        A snapshot is not refreshed: its members are the point of it. The
        answer says which it was, so the interface does not have to guess.
        """
        row = s.corpus(corpus_id)
        if row is None:
            raise HTTPException(404, '研究集合不存在。')
        mode = str(row.get('membership_mode') or 'live')
        if mode != 'live':
            return {'corpus_id': corpus_id, 'refreshed': False,
                    'membership_mode': mode,
                    'message': '这是快照，成员固定不变。'
                               '要跟着来源变化，请新建一个动态集合。',
                    'member_count': len(row.get('members') or [])}
        builder = corpus_builder()
        try:
            corpus = builder.build(
                row.get('sources') or [], row.get('operations') or [],
                row.get('filters') or {},
                name=str(row.get('name') or ''),
                description=str(row.get('description') or ''),
                membership_mode=mode,
                # The keys the manual source was built from, not the
                # members: resolving the manual source from the members
                # would make the manual part unchangeable.
                keys_hint=list(row.get('manual_keys') or []),
                corpus_id=corpus_id)
        except SourceError as exc:
            raise HTTPException(422, exc.message) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

        previous = str(row.get('corpus_fingerprint') or '')
        current = corpus.corpus_fingerprint
        changed = previous != current
        version = int(row.get('corpus_version') or 1)
        if changed:
            version += 1
        record = {'corpus_id': corpus_id, 'name': corpus.name,
                  'description': corpus.description, 'membership_mode': corpus.membership_mode,
                  'sources': [s.to_json() for s in corpus.sources], 'filters': corpus.filters,
                  'operations': corpus.operations, 'corpus_version': version,
                  'corpus_fingerprint': current,
                  'manual_keys': list(row.get('manual_keys') or []),
                  # A refresh is when the sources resolve again, so it is when
                  # their completeness is settled again.
                  'warnings': list(corpus.warnings), 'complete': bool(corpus.complete)}
        stored = s.save_corpus(record, corpus.members)
        s.record_corpus_version(corpus_id, version, current, previous)
        return {'corpus_id': corpus_id, 'refreshed': True,
                'membership_mode': mode, 'changed': changed,
                'corpus_version': version,
                'previous_fingerprint': previous, 'corpus_fingerprint': current,
                'member_count': len(corpus.members),
                'added': len(corpus.members) - len(row.get('members') or []),
                'removed': len(row.get('members') or []) - len(corpus.members),
                'warnings': getattr(corpus, 'warnings', []),
                'message': ('成员有变化，版本已升到 %d。' % version) if changed
                           else ('成员没有变化，仍是第 %d 版。' % version)}

    @app.get('/api/corpora/{corpus_id}/versions')
    def corpus_version_history(corpus_id: str):
        """What changed each time the corpus was refreshed."""
        row = s.corpus(corpus_id)
        if row is None:
            raise HTTPException(404, '研究集合不存在。')
        return {'corpus_id': corpus_id,
                'versions': s.corpus_versions(corpus_id),
                'membership_mode': row.get('membership_mode', 'live'),
                'corpus_version': row.get('corpus_version', 1)}

    @app.delete('/api/corpora/{corpus_id}')
    def delete_corpus(corpus_id: str):
        if not s.delete_corpus(corpus_id):
            raise HTTPException(404, '研究集合不存在。')
        return {'deleted': corpus_id}

    @app.get('/api/words')
    def word_cloud(collection: str = '', limit: int = 120, corpus_id: str = ''):
        """The words the material is made of, for the word-cloud picker.

        The counts say how many papers mention a word, which is what the
        bubble size shows. It is a measure of coverage, not of importance.

        The material may be a Zotero collection, a corpus, or both: a
        corpus narrows the papers, and a collection narrows them further.
        """
        papers = g.items()
        scope = collection_scope(collection)
        if scope is not None:
            papers = [p for p in papers if scope.intersection(p.get('collections', []))]
        if corpus_id:
            corpus = s.corpus(corpus_id)
            if corpus is None:
                raise HTTPException(404, '研究集合不存在。')
            wanted = {str(member.get('zotero_key') or '') for member in (corpus.get('members') or [])}
            wanted.discard('')
            papers = [p for p in papers if p.get('key') in wanted]
            if not papers:
                raise HTTPException(404, '这个研究集合里没有可取词的文献。')
        result = words_module.term_cloud(papers, limit=max(1, min(int(limit or 120), 300)))
        result['collection'] = collection
        result['corpus_id'] = corpus_id
        return result

    @app.get('/api/item-types')
    def item_type_breakdown(collection: str = ''):
        """How many items of each type the library holds.

        The picker shows these numbers so the choice is made against what the
        library actually contains, not against a guess.
        """
        papers = g.items()
        scope = collection_scope(collection)
        if scope is not None:
            papers = [p for p in papers if scope.intersection(p.get('collections', []))]
        return {'types': item_types.type_counts(papers),
                'total': len(papers),
                'collection': collection}

    @app.get('/api/papers/{key}')
    def paper(key: str):
        check_key(key)
        value = g.paper(key)
        s.event(key, 'visit')
        return {'paper': value, 'feedback': s.feedback(key)}

    @app.get('/api/papers/{key}/evidence')
    def evidence(key: str):
        """A paper's evidence, with what its text layer says about figures.

        The figure index is text only — captions and the pages that mention
        them. No image is read, extracted or stored; the PDF stays the only
        copy. See docs/ADR-016.md.
        """
        result = g.evidence(check_key(key))
        try:
            result['figures'] = figures.to_public(figures.scan(result.get('pages') or []))
        except Exception as exc:
            # The figures are an addition to the evidence, so a failure here
            # must not cost the caller the evidence itself.
            result['figures'] = {'items': [], 'orphans': [], 'caption_total': 0,
                                 'reference_total': 0,
                                 'warnings': ['图表清单生成失败：%s' % str(exc)[:160]],
                                 'note': '图表信息只来自文字层：图注原文与提到它的页码。图本身没有被读取。'}
        return result

    @app.post('/api/papers/{key}/feedback')
    def feedback(key: str, body: Feedback):
        check_key(key)
        value = s.save_feedback(key, body.model_dump(exclude_none=True))
        s.event(key, 'feedback', {'favorite': value['favorite'], 'read': value['read']})
        return value

    @app.post('/api/papers/{key}/skip')
    def skip(key: str):
        s.event(check_key(key), 'skip')
        return {'ok': True}

    @app.get('/api/discoveries')
    def discoveries():
        return {'history': s.history(), 'feedback': s.feedback(), 'topics': s.topics(), 'reports': s.reports()}

    @app.get('/api/reports/recoverable')
    def recoverable_reports():
        """The tool's notes that the local store does not know about.

        The reports live in the user's library; the local store records
        which ones. If the store is lost the reports are still there, and
        the marker in each note says which report it is — so they can be
        found again.

        This only reads. It says what is in the library and what the local
        store does not have, so the reader can decide what to do about it.
        """
        from . import attach
        try:
            notes = g.notes_with_tag(attach.TAG)
        except Exception as exc:
            raise HTTPException(503, '读不到 Zotero 的笔记：%s' % str(exc)[:160])
        known = {str(row.get('id')) for row in s.reports()}
        found = []
        for note in notes or []:
            body = ' '.join(str(note.get(field) or '') for field in ('text', 'note', 'html'))
            report_id = attach.find_marker(body)
            if not report_id:
                continue
            found.append({
                'report_id': report_id,
                'note_key': str(note.get('key') or ''),
                'title': str(note.get('title') or '')[:200],
                'known': report_id in known,
            })
        return {
            'found': found,
            'known_count': sum(1 for row in found if row['known']),
            'unknown_count': sum(1 for row in found if not row['known']),
            'message': ('在 Zotero 的「%s」标签下找到 %d 份报告，其中 %d 份本地记录里没有。'
                        % (attach.TAG, len(found),
                           sum(1 for row in found if not row['known']))),
        }

    @app.get('/api/reports/{report_id}')
    def report_detail(report_id: str):
        """A report, with the material it was made from.

        The snapshot outlives the papers in it, so this says which of them
        are no longer in Zotero rather than leaving a gap with no
        explanation.
        """
        row = s.reports(report_id)
        if row is None:
            raise HTTPException(404, '找不到这份报告。')
        snapshot = row.get('snapshot') or {}
        detail = {
            'id': row['id'], 'kind': row['kind'], 'created': row['created'],
            'paper_keys': row.get('paper_keys') or [],
            'result': row.get('result') or {},
            'snapshot': snapshot,
            'snapshot_summary': describe_snapshot(snapshot),
            'corpus_id': row.get('corpus_id') or '',
        }
        if snapshot:
            try:
                papers_by_key = {p['key']: p for p in g.items()}
            except Exception:
                papers_by_key = {}
            detail['library_state'] = compare_to_library(snapshot, papers_by_key)
        return detail

    def report_papers(row):
        """The papers a report covers, with the titles the notes need."""
        titles = {}
        try:
            titles = {p['key']: p for p in g.items()}
        except Exception:
            titles = {}
        out = []
        for key in row.get('paper_keys') or []:
            paper = titles.get(key) or {}
            out.append({'key': key, 'title': paper.get('title') or '',
                        'present': bool(paper)})
        return out

    @app.get('/api/reports/{report_id}/attach')
    def attach_preview(report_id: str, pointers: bool = True):
        """What attaching this report would write, before anything is."""
        row = s.reports(report_id)
        if row is None:
            raise HTTPException(404, '找不到这份报告。')
        papers = report_papers(row)
        stored = dict(row.get('zotero_notes') or {})
        # Show what will really happen: a note the reader deleted would
        # otherwise be promised as an update and turn into a quiet no-op.
        try:
            live = g.live_note_keys()
        except IntegrationError:
            live = None
        stored, _dropped = attach.drop_stale(stored, live)
        return attach.plan(row, papers, pointers=bool(pointers), stored=stored)

    @app.post('/api/reports/{report_id}/attach')
    def attach_report(report_id: str, body: dict = Body(default={})):
        """Write the report into Zotero, beside the papers it is about.

        One paper becomes a child note under it; several become a
        standalone note plus a short pointer on each. Attaching again
        updates what is there rather than adding a second copy.
        """
        row = s.reports(report_id)
        if row is None:
            raise HTTPException(404, '找不到这份报告。')
        pointers = bool(body.get('pointers', True))
        papers = report_papers(row)
        useful = [paper for paper in papers if paper['present']]
        if not useful:
            raise HTTPException(409, '这份报告涉及的文献都已不在库里，没有可以挂载的条目。')

        stored = dict(row.get('zotero_notes') or {})
        written = {'child': stored.get('child', ''),
                   'standalone': stored.get('standalone', ''),
                   'pointers': dict(stored.get('pointers') or {})}
        done, failures, recreated = [], [], []
        # A note the reader deleted is still in Zotero's Trash, where it
        # accepts an update and reports success while staying invisible.
        # A key is only usable if the note is in the library.
        try:
            live = g.live_note_keys()
        except IntegrationError:
            live = None  # cannot tell; try the keys and report failures
        written, recreated = attach.drop_stale(written, live)
        try:
            if len(useful) > 1:
                note_title = attach.note_title(row.get('result') or {}, papers)
                key = written['standalone']
                if key:
                    g.update_note(key, attach.note_body(row, papers))
                    action = 'updated'
                else:
                    key = g.create_standalone_note(
                        note_title, attach.note_body(row, papers), tags=[attach.TAG])
                    action = 'created'
                written['standalone'] = key
                done.append({'kind': 'standalone', 'note_key': key, 'action': action})
                if pointers:
                    for paper in useful:
                        pointer_key = written['pointers'].get(paper['key'], '')
                        body_text = attach.pointer_body(row, [paper], key)
                        try:
                            if pointer_key:
                                g.update_note(pointer_key, body_text)
                                pointer_action = 'updated'
                            else:
                                pointer_key = g.create_child_note(
                                    paper['key'], '参与《%s》' % note_title,
                                    body_text, tags=[attach.TAG])
                                pointer_action = 'created'
                        except IntegrationError as exc:
                            failures.append({'item_key': paper['key'],
                                             'error': str(exc)[:200]})
                            continue
                        written['pointers'][paper['key']] = pointer_key
                        done.append({'kind': 'pointer', 'item_key': paper['key'],
                                     'note_key': pointer_key, 'action': pointer_action})
            else:
                paper = useful[0]
                key = written['child']
                if key:
                    g.update_note(key, attach.note_body(row, papers))
                    action = 'updated'
                else:
                    key = g.create_child_note(
                        paper['key'], attach.note_title(row.get('result') or {}, papers),
                        attach.note_body(row, papers), tags=[attach.TAG])
                    action = 'created'
                written['child'] = key
                done.append({'kind': 'child', 'item_key': paper['key'],
                             'note_key': key, 'action': action})
        except IntegrationError as exc:
            # A closed Zotero is the common case, and it has to read like
            # advice rather than like a stack trace.
            message = '写入 Zotero 失败：%s' % str(exc)[:300]
            if 'unavailable' in str(getattr(exc, 'code', '')) or '10061' in str(exc):
                message = '写入 Zotero 失败：请先打开 Zotero 桌面端。读库不需要它，写库需要。'
            raise HTTPException(503, message)

        s.save_report_notes(report_id, written)
        note = '已写入 Zotero；在库中按标签「%s」可以找到它们。' % attach.TAG
        if recreated:
            note += ('其中 %d 条原有笔记已不在 Zotero 中（多半是被删除了），'
                     '这次重新建立。' % len(recreated))
        return {'ok': True, 'written': written, 'steps': done,
                'failures': failures, 'recreated': recreated, 'note': note}

    def _rebuild_analyzer():
        """The analyzer reads the AI endpoint when it is built, so a change
        to those settings needs a new one or the page would claim to be live
        while the old endpoint was still in use."""
        demo = str(settings.value_of('app.demo') or '').strip().lower() in ('1', 'true', 'yes', 'on')
        app.state.analyzer = DemoAnalyzer() if demo else Analyzer()

    @app.get('/api/settings')
    def read_settings():
        """Every setting, its current value, and where that value came from."""
        return settings.describe()

    @app.post('/api/settings')
    def write_settings(body: dict = Body(default={})):
        """Save settings.

        An empty value clears one, putting the environment or the default
        back in charge. A secret that is not sent is left alone, so saving
        the page without retyping the key does not erase it.
        """
        try:
            result = settings.save(body.get('values') or {})
        except settings.SettingsError as exc:
            raise HTTPException(400, str(exc))
        settings.refresh_live()
        if any(key.startswith('ai.') for key in result['saved']):
            _rebuild_analyzer()
        payload = settings.describe()
        payload.update(result)
        payload['note'] = ('已保存。带「需重启」的项在重启后生效。'
                           if result['needs_restart'] else '已保存，并且立即生效。')
        return payload

    @app.post('/api/settings/test')
    def test_settings(body: dict = Body(default={})):
        """Ask the configured AI endpoint for one tiny answer.

        A settings page that only stores values leaves someone guessing
        whether they typed them right; this answers that before they spend
        a long analysis finding out.
        """
        # `app.state.analyzer`, not a fresh `Analyzer()`. In demo mode that is
        # the DemoAnalyzer, and constructing a real one here made the settings
        # page reach the **real** provider with the developer's own credentials
        # — measured 2026-12-11: a test run listed deepseek-flash and
        # deepseek-v4-pro while nominally offline.
        analyzer = app.state.analyzer
        if not isinstance(analyzer, Analyzer):
            return {'ok': True, 'kind': 'demo',
                    'message': '演示模式：不会真的连接 AI 服务。'}
        problem = getattr(analyzer._settings, 'problem', '')
        if problem:
            return {'ok': False, 'message': problem}
        # `diagnose` first: it separates "the key is wrong" from "the address is
        # wrong" from "the service is not running", which the call below can only
        # report as a generic failure.
        report = analyzer.diagnose()
        if not report.get('ok'):
            return report
        try:
            answer = analyzer.call_json(
                '把下面这句话原样放进 JSON 的 echo 字段，不要做别的。',
                {'sentence': '连接正常'}, stage='settings_test', max_tokens=200)
        except Exception as exc:
            report['ok'] = False
            report['message'] = ('地址与密钥能被接受，但完成一次调用失败：%s'
                                 % str(exc)[:200])
            return report
        settings_now = analyzer._settings
        return {'ok': True, 'kind': 'ok', 'endpoint': report.get('endpoint'),
                'message': '连接正常：%s / %s' % (settings_now.base_url, settings_now.model),
                'model': settings_now.model,
                'base_url': settings_now.base_url,
                'echo': str((answer or {}).get('echo', ''))[:60]}

    @app.get('/api/settings/models')
    def settings_models():
        """The models the configured endpoint offers, when it can be asked.

        Best-effort: several OpenAI-compatible gateways have no `/models` route,
        so an empty list means "could not ask" and the model field stays free
        text. The page says so rather than presenting it as a failure.
        """
        analyzer = app.state.analyzer
        if not isinstance(analyzer, Analyzer):
            return {'ok': False, 'models': [],
                    'message': '演示模式：不会真的连接 AI 服务，请直接填模型名。'}
        return analyzer.list_models()

    @app.post('/api/settings/probe')
    def settings_probe():
        """Measure how much input the configured endpoint actually accepts.

        Sends a few growing payloads with markers buried at 5%, 50% and 95%, and
        reports the largest size whose markers all came back. "It answered" is
        not the test: several gateways return 200 on an oversized request while
        dropping the middle, and only the middle marker reveals that.

        This costs a real call per size — about 250,000 characters at the default
        ladder — so the result carries the amount sent and the page warns before
        it starts.
        """
        analyzer = app.state.analyzer
        if not isinstance(analyzer, Analyzer):
            return {'ok': False, 'detected': 0, 'tried': [],
                    'message': '演示模式：不会真的连接 AI 服务。'}
        return analyzer.probe_context()

    @app.post('/api/settings/preview')
    def settings_preview(body: dict = Body(default={})):
        """What request URL a base URL would actually produce.

        The base-URL rule has to guess: some services want `/v1` in the path,
        some already carry their own version segment (Zhipu's `/api/paas/v4`),
        and Azure has no `/v1` at all and needs a query parameter. Showing the
        resolved URL is what makes that guess checkable instead of mysterious —
        a wrong URL is the most likely way someone's own key fails, and the
        answer is a 404 that explains nothing.
        """
        base = str((body or {}).get('base_url') or '').strip()
        if not base:
            return {'ok': False, 'message': '还没有填服务地址。'}
        try:
            checked = _base_url(base)
        except Exception as exc:
            return {'ok': False, 'message': str(exc)[:200]}
        return {'ok': True, 'base_url': checked, 'endpoint': _endpoint(checked)}

    @app.post('/api/topics')
    def save_topic(body: Topic):
        for key in body.keys:
            check_key(key)
        return s.save_topic(body.name, body.keys, body.id)

    # --- Bridge Lab ---------------------------------------------------------
    #
    # Manual by design: the user writes the cross-disciplinary hypothesis and
    # points at both sides. The tool keeps the record, holds the mapping
    # verdicts, and can hand the hypothesis to a batch review for checking.
    # See docs/ADR-006.md.

    # --- the exploration sessions (ADR-011) ---------------------------------

    @app.get('/api/bridge-sessions')
    def bridge_sessions():
        return {'sessions': s.sessions()}

    @app.get('/api/bridge-sessions/{session_id}')
    def bridge_session(session_id: str):
        row = s.session(session_id)
        if row is None:
            raise HTTPException(404, '探索会话不存在。')
        row['suggestions'] = s.suggestions(session_id)
        row['summary'] = bridge_explore.summarize(row['suggestions'])
        annotations = row.get('annotations') or []
        for suggestion in row['suggestions']:
            suggestion['findings'] = s.findings(suggestion['id'])
            # The questions asked about this one, and their answers.
            suggestion['followups'] = [note for note in annotations
                                      if note.get('suggestion_id') == suggestion['id']]
        return row

    @app.post('/api/bridge-sessions')
    def create_bridge_session(body: dict = Body(default={})):
        seeds = [str(x) for x in (body.get('seeds') or [])][:200]
        corpus_ids = [str(x) for x in (body.get('corpus_ids') or [])][:20]
        # A session with no material is a deliberate blank one — the
        # reader opens it and then puts things in. A request that looks
        # like it meant to carry material and did not is still refused.
        blank = bool(body.get('blank'))
        if not seeds and not corpus_ids and not blank:
            raise HTTPException(422, '至少放一份材料：一篇论文、一个关键词，或一个研究集合。')
        row = s.save_session({
            'title': str(body.get('title') or '').strip(),
            'seeds': seeds,
            'corpus_ids': corpus_ids,
            'nodes': body.get('nodes') or [],
            'edges': body.get('edges') or [],
        })
        return row

    @app.patch('/api/bridge-sessions/{session_id}')
    def update_bridge_session(session_id: str, body: dict = Body(default={})):
        if s.session(session_id) is None:
            raise HTTPException(404, '探索会话不存在。')
        record = dict(s.session(session_id))
        for field in ('title', 'seeds', 'corpus_ids', 'nodes', 'edges',
                      'branches', 'suggestions', 'annotations', 'evidence'):
            if field in body:
                record[field] = body[field]
        return s.save_session(record)

    @app.delete('/api/bridge-sessions/{session_id}')
    def delete_bridge_session(session_id: str):
        if s.session(session_id) is None:
            raise HTTPException(404, '探索会话不存在。')
        s.delete_session(session_id)
        return {'deleted': session_id}

    @app.post('/api/bridge-sessions/{session_id}/explore')
    def explore_bridge_session(session_id: str, body: dict = Body(default={})):
        """Ask the model what the material might be connected through.

        The material comes from the session: the papers it holds and the
        corpora it points at. The answer comes back checked — a claim of
        evidence that cannot show a quotation is downgraded before it is
        stored.
        """
        row = s.session(session_id)
        if row is None:
            raise HTTPException(404, '探索会话不存在。')
        if not a.status().get('ready'):
            raise HTTPException(503, '当前 AI 配置不可用，请查看连接状态。')
        source = session_material(row, body.get('source_keys'), body.get('source_corpus_id'))
        target = session_material(row, body.get('target_keys'), body.get('target_corpus_id'))
        if not source or not target:
            raise HTTPException(422, '两边都要有材料：一句话、一篇论文，或一个研究集合。')
        if not app.state.job_slots.acquire(blocking=False):
            raise HTTPException(429, '已有 4 个任务在运行或排队，请等其中一个完成。')
        try:
            job_id = s.create_job('bridge')
            app.state.pool.submit(_with_slot(app, run_bridge_explore),
                                  job_id, session_id, source, target,
                                  int(body.get('count') or 5))
        except Exception:
            app.state.job_slots.release()
            raise
        return {'job_id': job_id}

    @app.post('/api/bridge-suggestions/{suggestion_id}/challenge')
    def challenge_bridge_suggestion(suggestion_id: str, body: dict = Body(default={})):
        """Ask the model to try to break this transfer.

        The material is the papers the suggestion came from, read in full
        where there is a PDF. The findings are kept even when they refute
        the suggestion — a negated hypothesis is worth more than a
        comfortable one.
        """
        suggestion = s.suggestion(suggestion_id)
        if suggestion is None:
            raise HTTPException(404, '这条建议不存在。')
        if not a.status().get('ready'):
            raise HTTPException(503, '当前 AI 配置不可用，请查看连接状态。')
        keys = list(suggestion.get('source_refs') or []) + list(suggestion.get('target_refs') or [])
        keys = [str(k) for k in keys if str(k)]
        if not keys:
            raise HTTPException(422, '这条建议没有关联文献，先指定它来自哪些论文。')
        if not app.state.job_slots.acquire(blocking=False):
            raise HTTPException(429, '已有 4 个任务在运行或排队，请等其中一个完成。')
        try:
            job_id = s.create_job('bridge')
            app.state.pool.submit(_with_slot(app, run_bridge_challenge),
                                  job_id, suggestion_id,
                                  str(suggestion.get('title') or ''),
                                  str(suggestion.get('detail') or ''),
                                  keys, int(body.get('count') or 4))
        except Exception:
            app.state.job_slots.release()
            raise
        return {'job_id': job_id}

    @app.post('/api/bridge-suggestions')
    def create_bridge_suggestion(body: dict = Body(default={})):
        """Add a suggestion by hand.

        The reader sometimes sees a contact before the model does — in a
        paper's introduction, or in their own reading. It goes through the
        same checks the model's suggestions go through, including the
        evidence rule.
        """
        from . import bridge_explore
        session_id = str(body.get('session_id') or '')
        if not session_id or s.session(session_id) is None:
            raise HTTPException(404, '探索会话不存在。')
        kind = str(body.get('kind') or '')
        if kind not in bridge_explore.SUGGESTION_KINDS:
            raise HTTPException(422, '未知的联系类型。')
        title = str(body.get('title') or '').strip()
        if not title:
            raise HTTPException(422, '联系需要一句话的标题。')
        status = str(body.get('evidence_status') or 'speculative')
        if status not in bridge_explore.EVIDENCE_STATUSES:
            status = 'speculative'
        verdict = str(body.get('verdict') or 'insufficient_evidence')
        if verdict not in bridge_explore.VERDICTS:
            verdict = 'insufficient_evidence'
        transformation = str(body.get('transformation') or 'needs_redefinition')
        if transformation not in bridge_explore.TRANSFORMATIONS:
            transformation = 'needs_redefinition'
        quotes = [str(q).strip() for q in (body.get('quotes') or []) if str(q).strip()][:12]
        status, note = bridge_explore._check_evidence(status, quotes, '', '')
        return s.save_suggestion({
            'session_id': session_id,
            'kind': kind,
            'title': title,
            'detail': str(body.get('detail') or ''),
            'evidence_status': status,
            'transformation': transformation,
            'verdict': verdict,
            'source_refs': [str(x) for x in (body.get('source_refs') or [])][:40],
            'target_refs': [str(x) for x in (body.get('target_refs') or [])][:40],
            'notes': str(body.get('notes') or ''),
            'status_source': 'reader',
            'status_note': note,
        })

    @app.post('/api/bridge-suggestions/{suggestion_id}/followup')
    def followup_bridge_suggestion(suggestion_id: str, body: dict = Body(default={})):
        """Ask one question about one suggestion.

        The question is chosen from a short list — the ones that come up
        when a reader looks at a suggestion and wants to know more before
        deciding whether it is worth keeping. The answer is kept beside
        the suggestion.
        """
        from . import bridge_explore
        suggestion = s.suggestion(suggestion_id)
        if suggestion is None:
            raise HTTPException(404, '这条建议不存在。')
        if not a.status().get('ready'):
            raise HTTPException(503, '当前 AI 配置不可用，请查看连接状态。')
        question = str(body.get('question') or 'what_would_break_it')
        if question not in bridge_explore.FOLLOWUP_QUESTIONS:
            raise HTTPException(422, '不知道这个问题。')
        session = s.session(suggestion.get('session_id') or '')
        if session is None:
            raise HTTPException(404, '这条建议所属的探索会话不存在。')
        keys = list(suggestion.get('source_refs') or []) + list(suggestion.get('target_refs') or [])
        if not app.state.job_slots.acquire(blocking=False):
            raise HTTPException(429, '已有 4 个任务在运行或排队，请等其中一个完成。')
        try:
            job_id = s.create_job('bridge')
            app.state.pool.submit(_with_slot(app, run_bridge_followup),
                                  job_id, suggestion_id, suggestion, keys, question)
        except Exception:
            app.state.job_slots.release()
            raise
        return {'job_id': job_id}

    @app.get('/api/bridge-findings')
    def bridge_findings(suggestion_id: str = ''):
        return {'findings': s.findings(suggestion_id or None)}

    @app.get('/api/bridge-suggestions/{suggestion_id}')
    def bridge_suggestion(suggestion_id: str):
        row = s.suggestion(suggestion_id)
        if row is None:
            raise HTTPException(404, '这条建议不存在。')
        return row

    @app.patch('/api/bridge-suggestions/{suggestion_id}')
    def update_bridge_suggestion(suggestion_id: str, body: dict = Body(default={})):
        row = s.suggestion(suggestion_id)
        if row is None:
            raise HTTPException(404, '这条建议不存在。')
        record = dict(row)
        for field in ('kind', 'title', 'detail', 'evidence_status', 'transformation',
                      'verdict', 'notes', 'source_refs', 'target_refs'):
            if field in body:
                record[field] = body[field]
        # The rule that a claim of evidence needs a quotation is about the
        # *model*: it is what stops "evidence_backed" from being a
        # decoration on a guess. The reader is different — they read the
        # papers and found a counterexample, and that finding does not have
        # to quote itself. So the check applies to a manual status only
        # when the reader is claiming the model's kind of evidence: the
        # source text.
        if 'evidence_status' in body:
            status = str(body['evidence_status'])
            # The provenance of a status is a fact about the record, so it
            # has its own field. The reader's note is left as they wrote
            # it.
            record['status_source'] = 'reader'
            if status == 'evidence_backed':
                quotes = record.get('quotes') or []
                if not quotes:
                    record['evidence_status'] = 'analogy'
                    record['status_note'] = '手动标注为「有原文证据」，但没有引文，已降级。'
        return s.save_suggestion(record)

    @app.delete('/api/bridge-suggestions/{suggestion_id}')
    def delete_bridge_suggestion(suggestion_id: str):
        if s.suggestion(suggestion_id) is None:
            raise HTTPException(404, '这条建议不存在。')
        s.delete_suggestion(suggestion_id)
        return {'deleted': suggestion_id}

    @app.post('/api/bridge-suggestions/{suggestion_id}/promote')
    def promote_bridge_suggestion(suggestion_id: str, body: dict = Body(default={})):
        """Turn a suggestion into a formal bridge.

        The formal bridge keeps the structure ADR-006 asks for, and it
        remembers where it came from: which session, which suggestion, and
        what evidence was behind it.
        """
        suggestion = s.suggestion(suggestion_id)
        if suggestion is None:
            raise HTTPException(404, '这条建议不存在。')
        title = str(body.get('title') or suggestion.get('title') or '').strip()
        hypothesis = str(body.get('hypothesis') or suggestion.get('detail') or '').strip()
        if not title or not hypothesis:
            raise HTTPException(422, '正式 Bridge 需要标题和假设陈述。')
        # The kind of the suggestion says where the formalisation starts:
        # a structural similarity begins with the structure, a mechanism
        # transfer with the mechanism.
        from .bridge_explore import SUGGESTION_KINDS
        kind = str(suggestion.get('kind') or '')
        starting_slot = {
            'structural_similarity': 'structure',
            'mechanism_transfer': 'process',
            'method_transfer': 'process',
            'scale_shift': 'constraint',
            'concept_conflict': 'concept',
            'reverse_transfer': 'structure',
        }.get(kind, 'structure')
        saved = s.save_bridge({
            'title': title,
            'hypothesis': hypothesis,
            'source_domain': str(body.get('source_domain') or ''),
            'target_domain': str(body.get('target_domain') or ''),
            'source_keys': suggestion.get('source_refs') or [],
            'target_keys': suggestion.get('target_refs') or [],
            'mappings': body.get('mappings') or [],
            'status': 'pending',
            'notes': body.get('notes') or '',
            'session_id': suggestion.get('session_id') or '',
        })
        # What the formalisation has to work on: what the suggestion said,
        # and where to start.
        saved['draft'] = {
            'suggestion_id': suggestion_id,
            'suggestion_kind': kind,
            'suggestion_kind_label': SUGGESTION_KINDS.get(kind, ''),
            'detail': str(suggestion.get('detail') or ''),
            'evidence_status': str(suggestion.get('evidence_status') or ''),
            'transformation': str(suggestion.get('transformation') or ''),
            'verdict': str(suggestion.get('verdict') or ''),
            'starting_slot': starting_slot,
        }
        return saved

    @app.get('/api/bridges')
    def bridges():
        rows = s.bridges()
        titles = {str(p.get('key')): str(p.get('title') or '') for p in g.items()}
        out = []
        for row in rows:
            summary = bridge_summary(row)
            summary['source_titles'] = [titles.get(k, '') for k in (row.get('source_keys') or [])][:6]
            summary['target_titles'] = [titles.get(k, '') for k in (row.get('target_keys') or [])][:6]
            summary['updated'] = row.get('updated')
            out.append(summary)
        return {'bridges': out}

    @app.post('/api/bridges')
    def save_bridge(body: dict = Body(default={})):
        # Each side of a bridge may be a corpus. The keys stored are the
        # actual papers, so a bridge does not depend on a collection that
        # might be refreshed later.
        for side in ('source', 'target'):
            corpus_id = str(body.get('%s_corpus_id' % side) or '')
            if not corpus_id:
                continue
            corpus = s.corpus(corpus_id)
            if corpus is None:
                raise HTTPException(404, '研究集合不存在。')
            members = [str(member.get('zotero_key') or '')
                       for member in (corpus.get('members') or [])]
            members = [key for key in members if key]
            existing = [str(key) for key in (body.get('%s_keys' % side) or [])]
            body['%s_keys' % side] = list(dict.fromkeys(existing + members))
        try:
            payload = validate_bridge(body)
        except BridgeError as exc:
            raise HTTPException(422, exc.message)
        for key in payload['source_keys'] + payload['target_keys']:
            check_key(key)
        return s.save_bridge(payload)

    @app.get('/api/bridges/{bridge_id}')
    def bridge_detail(bridge_id: str):
        row = s.bridge(bridge_id)
        if not row:
            raise HTTPException(404, '找不到这条跨界线索。')
        detail = bridge_summary(row)
        detail['mappings'] = row.get('mappings') or []
        detail['notes'] = row.get('notes') or ''
        detail['created'] = row.get('created')
        detail['question'] = bridge_review_question(row)
        return detail

    @app.delete('/api/bridges/{bridge_id}')
    def delete_bridge(bridge_id: str):
        if not s.bridge(bridge_id):
            raise HTTPException(404, '找不到这条跨界线索。')
        s.delete_bridge(bridge_id)
        return {'ok': True}

    @app.post('/api/bridges/{bridge_id}/review')
    def review_bridge(bridge_id: str, body: dict = Body(default={})):
        """Send a bridge hypothesis into a batch review for checking."""
        row = s.bridge(bridge_id)
        if not row:
            raise HTTPException(404, '找不到这条跨界线索。')
        if not a.status().get('ready'):
            raise HTTPException(503, '当前 AI 配置不可用，请查看连接状态。')
        keys = list(dict.fromkeys((row.get('source_keys') or []) + (row.get('target_keys') or [])))
        if not keys:
            raise HTTPException(422, '这条线索没有指认任何文献。')
        if len(keys) > 30:
            raise HTTPException(422, '一次最多比较 30 篇，请先精简这条线索的文献范围。')
        if not app.state.job_slots.acquire(blocking=False):
            raise HTTPException(429, '已有 4 个任务在运行或排队，请等其中一个完成。')
        try:
            request = AnalyzeRequest(keys=keys, question=bridge_review_question(row),
                                     allow_cloud=bool(body.get('allow_cloud')))
            job_id = s.create_job('batch')
            app.state.pool.submit(run_review, job_id, request)
        except Exception:
            app.state.job_slots.release()
            raise
        return {'job_id': job_id}

    def build_analysis_snapshot(body, report_keys, papers):
        """What material this analysis ran on.

        The snapshot holds the papers that were actually processed, not
        the corpus they were selected from. An analysis of three papers out
        of a corpus of eighty-seven is a report about three papers, and
        saying otherwise would make the report's scope a claim it cannot
        support.

        The corpus is still recorded — its id and version — so the report
        can be traced back to where the material came from, and so a
        fingerprint of the corpus can be compared with the fingerprint of
        what was used.
        """
        parameters = {'question': body.question}
        processed = list(dict.fromkeys([str(p[0]) for p in papers if p and p[0]]))
        corpus_id = ''
        corpus_version = 0
        corpus_members = []
        if body.corpus_id:
            corpus = s.corpus(body.corpus_id)
            if corpus:
                corpus_id = corpus['id']
                corpus_version = corpus.get('corpus_version') or 0
                corpus_members = list(corpus.get('members') or [])
        if corpus_members:
            wanted = set(processed)
            members = [member for member in corpus_members
                       if member.get('zotero_key') in wanted]
            # Papers that were in the run but not in the corpus (a seed
            # added on the fly, say) still belong in the snapshot.
            known = {member.get('zotero_key') for member in members}
            titles = {}
            try:
                titles = {p['key']: p.get('title', '') for p in g.items()}
            except Exception:
                pass
            for key in processed:
                if key not in known:
                    # The identity comes from the same function the corpus
                    # uses, so a paper in both has one identity rather than
                    # two spellings of it.
                    doi = ''
                    try:
                        for paper in g.items():
                            if paper.get('key') == key:
                                doi = paper.get('doi') or ''
                                break
                    except Exception:
                        doi = ''
                    members.append({'work_id': work_id_for(zotero_key=key, doi=doi),
                                    'zotero_key': key,
                                    'doi': doi, 'title': titles.get(key, ''),
                                    'aliases': aliases_for(zotero_key=key, doi=doi),
                                    'provenance': [], 'availability': {}})
            snapshot = build_snapshot(members, corpus_id=corpus_id,
                                      corpus_version=corpus_version,
                                      parameters=parameters, source='corpus')
            # The snapshot's own fingerprint is about what this analysis
            # used. The corpus it was selected from gets its own field, so
            # the two are never confused: they differ whenever the
            # analysis ran on part of the corpus, which is the usual case.
            snapshot['source_corpus_fingerprint'] = corpus_fingerprint_of(corpus_members)
            snapshot['corpus_member_count'] = len(corpus_members)
            return snapshot
        titles = {}
        try:
            titles = {p['key']: p.get('title', '') for p in g.items()}
        except Exception:
            pass
        return snapshot_from_keys(processed or report_keys, parameters=parameters,
                                   source='library', titles=titles)

    def corpus_fingerprint_of(members):
        from .corpus import fingerprint as compute
        return compute([m.get('work_id', '') for m in members or [] if m.get('work_id')])

    def snapshot_fingerprint(members):
        from .corpus import fingerprint as compute
        return compute([m.get('work_id', '') for m in members or [] if m.get('work_id')])

    def run_bridge_explore(job_id, session_id, source, target, count):
        """Ask the model what the two sides might be connected through.

        The model's answer is checked before it is stored: a suggestion
        that claims evidence and cannot quote it is downgraded. The rule is
        the one ADR-011 makes a hard constraint, and it is the same rule
        the reports' quotes are held to.
        """
        try:
            s.job_update(job_id, status='running', progress='正在寻找可能的联系')
            prompt = bridge_explore.build_prompt(source, target, count)
            payload = a.call_json(prompt['task'], prompt['data'],
                                  stage='bridge_explore', max_tokens=4000)
            answer = bridge_explore.parse_response(payload)
            source_text = '\n'.join(str(item.get('excerpt') or '') for item in source)
            target_text = '\n'.join(str(item.get('excerpt') or '') for item in target)
            suggestions = bridge_explore.normalize(answer, source_text, target_text)
            stored = []
            for item in suggestions:
                row = s.save_suggestion({
                    'session_id': session_id,
                    'kind': item['kind'],
                    'title': item['title'],
                    'detail': item['detail'],
                    'evidence_status': item['evidence_status'],
                    'transformation': item['transformation'],
                    'verdict': item['verdict'],
                    'source_refs': item['source_refs'],
                    'target_refs': item['target_refs'],
                    'notes': item['notes'],
                })
                stored.append(row)
            s.job_update(job_id, status='completed', progress='找到 %d 条可能的联系' % len(stored),
                         result={'suggestions': len(stored)})
            return {'suggestions': stored}
        except Exception as exc:
            s.job_update(job_id, status='error', error=str(exc)[:400])
            raise

    def challenge_material(keys):
        """The papers to challenge against, read in full where possible.

        The reader falls back to the abstract when there is no readable
        PDF, and the coverage is returned with it: a challenge on an
        abstract is a challenge on less than the argument, and the reader
        is told which they are getting.
        """
        material = []
        for key in keys:
            entry = {'key': key, 'title': '', 'text': '', 'pages': '', 'coverage': ''}
            try:
                paper = g.paper(key)
                entry['title'] = str(paper.get('title') or '')
            except Exception:
                paper = {}
            try:
                evidence = g.evidence(key, max_pages=40, max_chars=90000)
                entry['coverage'] = str(evidence.get('coverage') or '')
                pages = evidence.get('pages') or []
                if pages:
                    entry['text'] = '\n'.join(
                        '[第 %s 页]\n%s' % (page.get('label') or page.get('page'),
                                             str(page.get('text') or ''))
                        for page in pages)
                    entry['pages'] = '、'.join(
                        str(page.get('page')) for page in pages[:12]
                    ) + ('…' if len(pages) > 12 else '')
                else:
                    entry['text'] = str(evidence.get('abstract') or paper.get('abstract') or '')
            except Exception:
                entry['text'] = str(paper.get('abstract') or '')
                entry['coverage'] = 'abstract' if entry['text'] else 'metadata'
            material.append(entry)
        return material

    def run_bridge_followup(job_id, suggestion_id, suggestion, keys, question):
        """Ask one question about one suggestion.

        The answer is checked the way the findings are checked: a claim
        about the literature needs a quotation. An answer that cannot be
        shown is kept, but it says so.
        """
        from . import bridge_explore
        try:
            s.job_update(job_id, status='running', progress='正在读材料')
            material = challenge_material(keys)
            prompt = bridge_explore.build_followup_prompt(suggestion, material, question)
            payload = a.call_json(prompt['task'], prompt['data'],
                                  stage='bridge_followup', max_tokens=4000)
            material_text = '\n'.join(str(item.get('text') or item.get('excerpt') or '')
                                       for item in material)
            result = bridge_explore.normalize_followup(payload, material_text)
            # The follow-ups live in the session's annotations, keyed by the
            # suggestion they are about.
            session = s.session(suggestion.get('session_id') or '')
            annotations = list((session or {}).get('annotations') or [])
            annotations.append({
                'suggestion_id': suggestion_id,
                'question': question,
                'question_label': bridge_explore.FOLLOWUP_QUESTIONS.get(question, question),
                'answer': result['answer'],
                'quotes': result['quotes'],
                'established': result['established'],
                'sufficient': result['sufficient'],
                'created': now(),
            })
            if session is not None:
                s.save_session({'id': session['id'], 'annotations': annotations})
            s.job_update(job_id, status='completed',
                         progress='已回答' if result['sufficient'] else '材料不足以回答',
                         result={'sufficient': result['sufficient']})
            return result
        except Exception as exc:
            s.job_update(job_id, status='error', error=str(exc)[:400])
            raise

    def run_bridge_challenge(job_id, suggestion_id, title, detail, keys, count):
        """Ask the model to try to break the transfer.

        The findings are checked before they are stored: a counterexample
        that cannot show the passage it claims is not recorded as one. And
        the findings are kept even when they refute the suggestion — a
        negated hypothesis is worth more than a comfortable one.
        """
        from . import bridge_challenge
        try:
            s.job_update(job_id, status='running', progress='正在读材料')
            material = challenge_material(keys)
            hypothesis = '%s。%s' % (title, detail) if detail else title
            prompt = bridge_challenge.build_prompt(hypothesis, material, count)
            payload = a.call_json(prompt['task'], prompt['data'],
                                  stage='bridge_challenge', max_tokens=6000)
            material_text = '\n'.join(str(item.get('text') or '') for item in material)
            result = bridge_challenge.normalize(payload, material_text)
            s.job_update(job_id, status='running', progress='正在记录检验结果')
            for finding in result['findings']:
                s.save_finding({
                    'suggestion_id': suggestion_id,
                    'session_id': s.suggestion(suggestion_id).get('session_id', ''),
                    'kind': finding['kind'],
                    'title': finding['title'],
                    'detail': finding['detail'],
                    'quotes': finding['quotes'],
                    'established': finding['established'],
                    'boundary': finding['boundary'],
                    'source_refs': finding['source_refs'],
                })
            # Only the three fields the challenge settled. The rest of the
            # suggestion is not the challenge's to rewrite.
            s.save_suggestion({
                'id': suggestion_id,
                'challenge_outcome': result['outcome'],
                'challenge_summary': result['summary'],
                'challenged': True,
            }, only=('challenge_outcome', 'challenge_summary', 'challenged'))
            s.job_update(job_id, status='completed',
                         progress='检验完成：%s' % result['outcome'],
                         result={'outcome': result['outcome'],
                                  'findings': len(result['findings'])})
            return result
        except Exception as exc:
            s.job_update(job_id, status='error', error=str(exc)[:400])
            raise

    def run_review(job_id, body):
        try:
            s.job_update(job_id, status='running', progress='准备论文材料')
            cards, failures = [], []
            # The original evidence is kept so the synthesis stage can go back
            # to the text. Re-ordering the quotes that single-paper analysis
            # already selected cannot recover a passage that stage missed.
            evidence_by_key = {}
            papers = [(key, None) for key in dict.fromkeys(body.keys)] + [(str(p.get('external_id') or i), p) for i, p in enumerate(body.external)]
            for i, (key, external) in enumerate(papers):
                s.job_update(job_id, progress=f'逐篇速览 {i + 1}/{len(papers)}')
                try:
                    if external:
                        title = str(external.get('title', '未提供标题'))[:1000]
                        abstract = str(external.get('abstract', ''))[:30000]
                        key = 'external:' + hashlib.sha256((str(external.get('doi', '')) + title).encode()).hexdigest()[:16]
                        paper = {'key': key, 'title': title, 'abstract': abstract, 'authors': external.get('authors', [])[:30], 'doi': external.get('doi', ''), 'journal': external.get('journal', ''), 'date': external.get('date', '')}
                        evidence = {'key': key, 'coverage': 'abstract' if abstract else 'metadata', 'abstract': abstract, 'pages': [], 'total_pages': None, 'warnings': ['外部目录文献，尚未读取全文。'], 'fingerprint': hashlib.sha256(abstract.encode()).hexdigest()}
                    else:
                        paper = g.paper(key)
                        evidence = g.evidence(key)
                    evidence_by_key[key] = evidence
                    related, related_warnings = [], []
                    if not external:
                        try:
                            related_hits = g.semantic(seed_key=key, limit=5, allowed_keys=[p['key'] for p in g.items() if p['key'] != key])
                            lookup = {p['key']: p for p in g.items()}
                            related = [lookup[h['key']] for h in related_hits.get('items', []) if h['key'] in lookup]
                        except Exception as exc:
                            related_warnings.append('本次未能读取库内语义关联：' + str(exc)[:300])
                    cache_id = hashlib.sha256(json.dumps({'version': 2, 'paper': paper, 'evidence': evidence, 'related': related, 'related_warnings': related_warnings, 'question': body.question, 'ai': a.status()}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                    card = None if body.refresh else s.cached(cache_id)
                    if card:
                        card = card | {'cache_hit': True}
                    else:
                        card = a.analyze(paper, evidence, question=body.question, related=related)
                        card.setdefault('warnings', []).extend(related_warnings)
                        card['related_papers'] = [{'key': p['key'], 'title': p['title'], 'zotero_uri': p.get('zotero_uri', '')} for p in related]
                        s.cache(cache_id, card)
                    cards.append(card)
                    s.job_update(job_id, result={'cards': cards, 'failures': failures})
                except Exception as exc:
                    failure = {'key': key, 'error': str(exc)[:1000]}
                    if getattr(exc, 'audit', None):
                        failure['audit'] = exc.audit
                    failures.append(failure)
                    s.job_update(job_id, result={'cards': cards, 'failures': failures})
                    if len(papers) == 1:
                        raise
            if not cards:
                raise AnalysisError('所有论文处理失败。请检查模型或全文读取状态。')
            if len(papers) > 1:
                s.job_update(job_id, progress='发现比较维度，再逐维对照、裁决分歧', result={'cards': cards, 'failures': failures})
                result = a.synthesize(cards, question=body.question, evidence_by_key=evidence_by_key)
                result['cards'] = cards
            else:
                result = cards[0]
            result['failures'] = failures
            if failures:
                result.setdefault('warnings', []).append(f'{len(failures)} 篇处理失败，本报告只综合成功的文献。')
            if cards:
                total = {}
                for card in cards:
                    for bucket, value in (card.get('usage') or {}).items():
                        if isinstance(value, (int, float)):
                            total[bucket] = total.get(bucket, 0) + value
                # The synthesis stage made calls of its own. Counting only the
                # per-paper cards would under-report what the batch actually
                # cost, and the synthesis is usually the larger half.
                for bucket, value in (result.get('usage') or {}).items():
                    if isinstance(value, (int, float)):
                        total[bucket] = total.get(bucket, 0) + value
                result['usage_total'] = total
            report_keys = list(dict.fromkeys(k for card in cards for k in card.get('source_keys', [])))
            # The snapshot records the material this report was made from,
            # so that a year later it can still answer which papers those
            # were. A fingerprint alone would only say whether two sets are
            # the same, not which papers are in them.
            snapshot = build_analysis_snapshot(body, report_keys, papers)
            result['snapshot'] = snapshot
            report_id = s.report('batch' if len(papers) > 1 else 'paper', report_keys, result,
                                 snapshot=snapshot, corpus_id=body.corpus_id or '')
            s.job_update(job_id, status='partial' if failures else 'completed', progress='报告已保存',
                         result={'report_id': report_id, 'report': result, 'snapshot': snapshot})
        except Exception as exc:
            current = s.job(job_id)
            result = current.get('result', {}) if current else {}
            if getattr(exc, 'audit', None):
                result['failure_audit'] = exc.audit
            s.job_update(job_id, status='failed', error=str(exc)[:2000], progress='任务失败，已保留成功结果', result=result)
        finally:
            app.state.job_slots.release()

    @app.post('/api/analyze')
    def analyze(body: AnalyzeRequest):
        if not body.allow_cloud:
            raise HTTPException(422, '请先确认将选中文本发送给当前 AI 服务。')
        if not body.keys and not body.external:
            raise HTTPException(422, '请至少选择一篇论文。')
        if len(body.keys) + len(body.external) > 30:
            raise HTTPException(422, '每批最多分析 30 篇，请分成多个阅读专题。')
        for key in body.keys:
            check_key(key)
        if not a.status().get('ready'):
            raise HTTPException(503, '当前 AI 配置不可用，请查看连接状态。')
        if not app.state.job_slots.acquire(blocking=False):
            raise HTTPException(429, '已有 4 个任务在运行或排队，请等其中一个完成。')
        try:
            job_id = s.create_job('batch' if len(body.keys) + len(body.external) > 1 else 'paper')
            app.state.pool.submit(run_review, job_id, body)
        except Exception:
            app.state.job_slots.release()
            raise
        return {'job_id': job_id}

    @app.get('/api/jobs')
    def jobs():
        return {'jobs': s.jobs()}

    @app.get('/api/jobs/{job_id}')
    def job(job_id: str):
        result = s.job(job_id)
        if not result:
            raise HTTPException(404, '任务不存在。')
        return result

    @app.get('/api/reports/{report_id}')
    def report(report_id: str):
        stored = s.reports(report_id)
        if not stored:
            raise HTTPException(404, '报告不存在。')
        # Read through the compatibility layer rather than rewriting stored
        # records: a report written last week stays exactly as it was written,
        # and this supplies what v2 adds. A card that predates the graph gets an
        # empty graph that says it predates the graph, which is a different
        # statement from "this paper has no argument".
        return migrate.migrate_report(stored)

    @app.get('/api/reports/{report_id}/markdown', response_class=PlainTextResponse)
    def download(report_id: str):
        result = report(report_id)
        return PlainTextResponse(report_markdown(result), headers={'Content-Disposition': f'attachment; filename="paper-roulette-{report_id}.md"'})

    @app.get('/api/reports/{report_id}/html', response_class=HTMLResponse)
    def download_html(report_id: str):
        """Standalone HTML: copy it into OneNote, or print it to PDF."""
        result = report(report_id)
        return HTMLResponse(export_module.report_html(result),
                            headers={'Content-Disposition': f'inline; filename="paper-roulette-{report_id}.html"'})

    @app.get('/api/notes/{paper_key}/export')
    def export_note(paper_key: str, format: str = 'markdown'):
        check_key(paper_key)
        value = g.paper(paper_key)
        note = s.feedback(paper_key).get('note') or ''
        if format == 'html':
            return HTMLResponse(export_module.note_html(value, note))
        return PlainTextResponse(export_module.note_markdown(value, note),
                                 headers={'Content-Disposition': f'attachment; filename="{paper_key}-note.md"'})

    @app.delete('/api/history/{event_id}')
    def delete_event(event_id: str):
        if not s.delete_event(event_id):
            raise HTTPException(404, '这条记录已不存在。')
        return {'ok': True}

    @app.delete('/api/history')
    def clear_history():
        removed = s.clear_events(['draw', 'visit', 'skip', 'feedback'])
        return {'ok': True, 'removed': removed}

    @app.delete('/api/feedback/{paper_key}')
    def delete_feedback(paper_key: str):
        check_key(paper_key)
        if not s.delete_feedback(paper_key):
            raise HTTPException(404, '没有该文献的收藏或笔记记录。')
        return {'ok': True}

    @app.delete('/api/topics/{topic_id}')
    def delete_topic(topic_id: str):
        if not s.delete_topic(topic_id):
            raise HTTPException(404, '阅读专题已不存在。')
        return {'ok': True}

    @app.delete('/api/reports/{report_id}')
    def delete_report(report_id: str):
        if not s.delete_report(report_id):
            raise HTTPException(404, '报告已不存在。')
        return {'ok': True}

    @app.delete('/api/jobs/{job_id}')
    def delete_job(job_id: str):
        if not s.delete_job(job_id):
            raise HTTPException(404, '任务已不存在。')
        return {'ok': True}

    @app.post('/api/translate')
    def translate(body: TranslateRequest):
        if not body.allow_cloud:
            raise HTTPException(422, '请先确认将标题和摘要发送给当前 AI 服务。')
        if not body.items:
            raise HTTPException(422, '没有需要翻译的条目。')
        if len(body.items) > 40:
            raise HTTPException(422, '一次最多翻译 40 条，请分批进行。')
        if not a.status().get('ready'):
            raise HTTPException(503, '当前 AI 配置不可用，请查看连接状态。')
        cleaned, cached_hits = [], {}
        for item in body.items:
            ident = str(item.get('external_id') or '')[:120]
            title = str(item.get('title') or '')[:2000]
            abstract = str(item.get('abstract') or '')[:4000]
            if not ident or not (title or abstract):
                continue
            cache_id = 'translate:' + hashlib.sha256(json.dumps(
                {'id': ident, 'title': title, 'abstract': abstract, 'language': body.target_language},
                ensure_ascii=False).encode()).hexdigest()
            hit = s.cached(cache_id)
            if hit:
                cached_hits[ident] = hit
            else:
                cleaned.append({'external_id': ident, 'title': title, 'abstract': abstract})
        results = list(cached_hits.values())
        warnings = []
        if cleaned:
            try:
                outcome = a.translate(cleaned, target_language=body.target_language)
            except AnalysisError as exc:
                raise HTTPException(503, str(exc))
            for row in outcome.get('items', []):
                cache_id = 'translate:' + hashlib.sha256(json.dumps(
                    {'id': row['external_id'], 'title': next((i['title'] for i in cleaned if i['external_id'] == row['external_id']), ''),
                     'abstract': next((i['abstract'] for i in cleaned if i['external_id'] == row['external_id']), ''),
                     'language': body.target_language}, ensure_ascii=False).encode()).hexdigest()
                s.cache(cache_id, row)
                results.append(row)
            warnings = list(outcome.get('warnings', []))
        order = {item['external_id']: index for index, item in enumerate(body.items)}
        results.sort(key=lambda row: order.get(row['external_id'], 9999))
        return {'items': results, 'warnings': warnings, 'cached': len(cached_hits),
                'model': a.status().get('model', ''), 'provider': a.status().get('provider', '')}

    @app.post('/api/deposit')
    def deposit_paper(body: DepositRequest):
        """Put one feed entry into Zotero with a provenance trail."""
        from .deposit import deposit, DepositError
        if app.state.demo:
            raise HTTPException(503, '演示模式不写入 Zotero。关闭 PAPER_ROULETTE_DEMO 后可用。')
        entry = {'external_id': body.external_id, 'title': body.title, 'journal': body.journal,
                 'doi': body.doi, 'date': body.date, 'url': body.url, 'abstract': body.abstract,
                 'source': body.source}
        subscription = next((x for x in s.subscriptions() if x['id'] == body.subscription), None)
        source_id = (subscription or {}).get('issn') or (subscription or {}).get('url') or body.source
        collection_key = body.collection
        collection_name = ''
        if not collection_key:
            journal = body.journal or (subscription or {}).get('name') or '未标注期刊'
            collection_name = f'期刊动态 · {journal}'
        try:
            report = deposit(g, entry, collection_key=collection_key, collection_name=collection_name,
                             reason=body.reason, translated_title=body.translated_title,
                             source_id=source_id)
        except DepositError as exc:
            raise HTTPException(422, str(exc))
        except IntegrationError as exc:
            raise HTTPException(503, '写入 Zotero 失败：' + str(exc)[:400])
        s.save_pick(entry, kept=1, zotero_key=report.get('item_key', ''))
        s.event(report.get('item_key', ''), 'deposit',
                {'journal': body.journal, 'doi': body.doi, 'created': report.get('created', False),
                 'collection': report.get('collection_key', '')})
        return report

    @app.get('/api/picks')
    def picks():
        return {'picks': s.picks()}

    @app.delete('/api/picks/{external_id}')
    def delete_pick(external_id: str):
        with s.db() as db:
            cursor = db.execute('DELETE FROM picks WHERE id=?', (external_id,))
        if not cursor.rowcount:
            raise HTTPException(404, '这条记录不存在。')
        return {'ok': True}

    @app.get('/api/index/status')
    def index_status():
        """Read-only view of the existing semantic index.

        `db status` prints plain text (it has no JSON envelope), so this parses
        that text rather than pretending it is structured.
        """
        try:
            import subprocess
            completed = subprocess.run([g.cli, 'db', 'status'], capture_output=True, text=True,
                                       encoding='utf-8', errors='replace', shell=False, timeout=60,
                                       env=g._env())
        except Exception as exc:
            return {'available': False, 'error': str(exc)[:300]}
        text = (completed.stdout or '') + (completed.stderr or '')
        if completed.returncode != 0 and 'Document count' not in text:
            return {'available': False, 'error': text.strip()[:400] or f'退出码 {completed.returncode}'}
        info = {'available': True, 'raw': text.strip()}
        for pattern, field in ((r'Document count:\s*(\d+)', 'documents'),
                               (r'Collection:\s*(\S+)', 'collection'),
                               (r'Embedding model:\s*(\S+)', 'model'),
                               (r'Database path:\s*(.+)', 'path'),
                               (r'Last update:\s*(.+)', 'last_update'),
                               (r'Passage chunking:\s*(\S+)', 'chunking')):
            found = re.search(pattern, text)
            if found:
                info[field] = found.group(1).strip()
        if 'unable to' in text.lower() or 'error' in text.lower():
            info['warnings'] = ['索引状态输出里含错误信息，请查看原文。']
        info['running'] = any(job['kind'] == 'reindex' and job['status'] in ('queued', 'running')
                              for job in s.jobs(50))
        return info

    def run_reindex(job_id, force):
        """Run zotero-cli db update in the background and keep its real output."""
        try:
            s.job_update(job_id, status='running', progress='正在更新语义索引…')
            argv = [g.cli, '--json', 'db', 'update', '--fulltext']
            if force:
                argv.append('--force-rebuild')
            import subprocess
            process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       text=True, encoding='utf-8', errors='replace', shell=False,
                                       env=g._env())
            tail = []
            for line in process.stdout or []:
                line = line.rstrip()
                if line:
                    tail.append(line)
                    tail = tail[-40:]
                    s.job_update(job_id, progress='索引更新中… ' + line[:160])
            code = process.wait()
            output = '\n'.join(tail)
            data = None
            for line in reversed(tail):
                try:
                    data = json.loads(line)
                    break
                except ValueError:
                    continue
            text = str((data or {}).get('data', {}).get('text') or output)
            indexed = re.search(r'(\d+)\s+indexed', text)
            errors = re.search(r'(\d+)\s+error', text)
            result = {'exit_code': code, 'text': text[-4000:],
                      'indexed': int(indexed[1]) if indexed else None,
                      'errors': int(errors[1]) if errors else None, 'force': force}
            if code != 0 or (result['errors'] or 0) > 0:
                s.job_update(job_id, status='failed', progress='索引更新未完全成功',
                             error=f'退出码 {code}' + (f'，{result["errors"]} 个错误' if result['errors'] else ''),
                             result=result)
            else:
                s.job_update(job_id, status='completed', progress='索引已更新', result=result)
        except Exception as exc:
            s.job_update(job_id, status='failed', error=str(exc)[:1000], progress='索引更新失败')

    @app.post('/api/index/update')
    def index_update(body: ReindexRequest):
        """One-click reindex. Long-running: runs as a background job with progress."""
        if not body.confirm:
            raise HTTPException(422, '重新索引会调用已有的嵌入服务并可能产生费用，请先确认。')
        if any(job['kind'] == 'reindex' and job['status'] in ('queued', 'running') for job in s.jobs(50)):
            raise HTTPException(429, '已有一个索引更新在进行中，请等它结束。')
        job_id = s.create_job('reindex')
        app.state.pool.submit(run_reindex, job_id, body.force)
        return {'job_id': job_id}

    @app.post('/api/journal-review')
    def journal_review(body: JournalReviewRequest):
        """Screen a subscribed journal's current catalogue against a question.

        This is the real 'journal quick review': the catalogue comes from the
        feed, not from whatever happens to already be in the local library.
        """
        subscription = next((x for x in s.subscriptions() if x['id'] == body.subscription), None)
        if not subscription:
            raise HTTPException(404, '订阅不存在。请先在「期刊动态」里添加这本期刊。')
        if not body.allow_cloud:
            raise HTTPException(422, '请先确认将目录标题与摘要发送给当前 AI 服务。')
        if not a.status().get('ready'):
            raise HTTPException(503, '当前 AI 配置不可用，请查看连接状态。')
        try:
            feed = journals.refresh(subscription, s)
        except JournalError as exc:
            raise HTTPException(503, str(exc))
        items = feed.get('items', [])
        if body.issue:
            items = [x for x in items if str(x.get('issue') or '') == body.issue]
        if body.since:
            items = [x for x in items if str(x.get('date') or '') >= body.since]
        if body.until:
            items = [x for x in items if str(x.get('date') or '') <= body.until]
        if body.latest:
            items = items[:max(1, min(body.latest, 60))]
        if not items:
            raise HTTPException(404, '筛选后没有条目。请放宽期号或日期范围。')
        try:
            outcome = a.screen(items, question=body.question, max_picks=body.max_picks)
        except AnalysisError as exc:
            raise HTTPException(503, str(exc))
        lookup = {x['external_id']: x for x in items}
        picked = []
        for row in outcome.get('picks', []):
            source = lookup.get(row['external_id'])
            if source:
                picked.append({**source, 'fit': row['fit'], 'caution': row['caution'],
                               'rank': row['rank'], 'has_abstract': row['has_abstract']})
        return {'journal': subscription['name'], 'reviewed': outcome.get('reviewed', len(items)),
                'catalog_total': len(items), 'dimensions': outcome.get('dimensions', []),
                'picks': picked, 'rejected_note': outcome.get('rejected_note', ''),
                'warnings': outcome.get('warnings', []), 'cached_feed': feed.get('cached', False),
                'model': a.status().get('model', '')}

    @app.get('/api/venues')
    def venues():
        """Distinct publication venues in the library, with counts."""
        papers = g.items()
        counts = {}
        for paper in papers:
            name = (paper.get('journal') or '').strip()
            if not name:
                continue
            entry = counts.setdefault(name, {'name': name, 'count': 0, 'years': [], 'keys': []})
            entry['count'] += 1
            entry['keys'].append(paper['key'])
            year = paper.get('year')
            if isinstance(year, int):
                entry['years'].append(year)
        rows = []
        for entry in counts.values():
            years = sorted(set(entry['years']))
            rows.append({'name': entry['name'], 'count': entry['count'],
                         'year_from': years[0] if years else None,
                         'year_to': years[-1] if years else None,
                         'keys': entry['keys'][:400]})
        rows.sort(key=lambda row: (-row['count'], row['name']))
        return {'venues': rows, 'total': len(rows), 'papers_with_venue': sum(r['count'] for r in rows),
                'library_total': len(papers)}

    @app.post('/api/venues/group')
    def venues_group(body: GroupRequest):
        """Let the model propose venue groupings; the user then verifies by hand."""
        if not body.allow_cloud:
            raise HTTPException(422, '请先确认将期刊名称列表发送给当前 AI 服务。')
        if not a.status().get('ready'):
            raise HTTPException(503, '当前 AI 配置不可用，请查看连接状态。')
        rows = venues()['venues']
        names = [row['name'] for row in rows][:200]
        if not names:
            raise HTTPException(404, '库里没有期刊或会议名称可归类。')
        try:
            outcome = a.group_venues(names, instruction=body.instruction)
        except AnalysisError as exc:
            raise HTTPException(503, str(exc))
        by_name = {row['name']: row for row in rows}
        groups = []
        for group in outcome.get('groups', []):
            members = [by_name[m] for m in group.get('members', []) if m in by_name]
            if not members:
                continue
            groups.append({'label': group.get('label', ''), 'rationale': group.get('rationale', ''),
                           'members': members,
                           'count': sum(m['count'] for m in members),
                           'keys': [k for m in members for k in m['keys']]})
        grouped = {m for group in groups for m in [x['name'] for x in group['members']]}
        return {'groups': groups, 'ungrouped': [row for row in rows if row['name'] not in grouped],
                'model': a.status().get('model', ''), 'warnings': outcome.get('warnings', [])}

    @app.get('/api/subscriptions')
    def subscriptions():
        return {'subscriptions': s.subscriptions()}

    @app.post('/api/subscriptions')
    def subscribe(body: Subscription):
        if body.url:
            journals.validate_public_url(body.url)
        elif not re.fullmatch(r'\d{4}-\d{3}[\dXx]', body.issn):
            raise HTTPException(422, '请填写 RSS 地址或有效的 ISSN。')
        return s.subscribe(body.name, body.url, body.issn)

    @app.post('/api/subscriptions/{sub_id}/refresh')
    def journal_refresh(sub_id: str):
        sub = next((x for x in s.subscriptions() if x['id'] == sub_id), None)
        if not sub:
            raise HTTPException(404, '订阅不存在。')
        with app.state.lock:
            lock = app.state.subscription_locks.setdefault(sub_id, threading.Lock())
        with lock:
            return journals.refresh(sub, s)

    @app.post('/api/import')
    def import_paper(body: ImportDOI):
        if not body.confirm:
            raise HTTPException(422, '导入会写入 Zotero，请先确认这篇论文。')
        if not re.fullmatch(r'10\.\d{4,9}/\S+', body.doi):
            raise HTTPException(422, '请输入有效 DOI。')
        result = g.import_doi(body.doi)
        return {'result': result, 'note': '已提交 Zotero。语义索引仍由现有更新工作流维护。'}

    app.mount('/static', StaticFiles(directory=Path(__file__).parent / 'static'), name='static')

    # Library overview + semantic map (own module; mounts /map and /api/map).
    try:
        from . import map_routes
        if demo_mode:
            from .demo import demo_map_runner
            map_routes.register(app, g, s, runner=demo_map_runner)
        else:
            # The analyzer names the partitions. Without it the map still
            # computes and shows them, it just does not say what they are.
            map_routes.register(app, g, s, analyzer=a)
    except Exception as exc:  # a broken map module must not take the app down
        app.state.map_error = str(exc)[:400]

    return app


app = create_app()
