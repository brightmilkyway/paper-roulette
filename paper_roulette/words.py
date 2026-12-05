"""Vocabulary extraction for the Paper Roulette word cloud.

Two questions, one module:

1. Which words exist in the library, and how many papers does each one cover?
   ``count`` is *paper coverage*, never word frequency -- a tag written twice
   on one paper counts once.
2. Which words deserve a bubble? Words that cover most of the library carry
   no discriminating power; words that cover almost none are noise. Both ends
   are dropped, and the front end is told about it.

Terms come from two sources, in priority order:

- **Zotero tags** -- the user's own structured annotation, closest to "what
  is this person thinking about". Tags are already terms: they are cleaned
  (whitespace, edge punctuation) but never segmented and never stopword
  filtered, because a tag like "研究方法" is a meaningful classification.
- **Title keywords** -- a supplement for what the tags do not cover. Titles
  are segmented: Chinese with jieba when it is installed, English by
  regular expression.

Tags come first on purpose. A title is full of generic academic
vocabulary, while a tag was typed on purpose, so title keywords are capped
at ``TITLE_SHARE`` of the cloud. The cap never shrinks the cloud below
``limit``: a library with few tags still gets a full cloud.

Chinese segmentation degrades instead of failing. When jieba is missing the
module keeps working and simply skips Chinese title text; the degradation is
reported in the return value so the front end can say so rather than
silently showing an English-only cloud.

Determinism is a hard requirement: the same input always yields the same
output, byte for byte. Every iteration over a set is sorted, and the final
ordering is ``count`` descending then ``term`` ascending.
"""
from __future__ import annotations

import logging
import re
import threading
from html import unescape

#: Maximum length of a term taken from a Zotero tag.
MAX_TAG_LEN = 30
#: Maximum length of a term taken from a title.
MAX_TITLE_TERM_LEN = 25
#: A term covering more than this share of the library is dropped.
COVERAGE_CUTOFF = 0.6
#: Below this many papers the coverage rule is relaxed. In a set of two
#: papers every term covers 100% of it, so the strict rule would empty the
#: cloud and the user could not tell a broken filter from a broken scope.
SMALL_LIBRARY = 20
#: Maximum number of paper keys reported per term.
MAX_PAPERS_PER_TERM = 20
#: Maximum number of terms in a query built from bubble clicks.
MAX_QUERY_TERMS = 20
#: Maximum character length of a query built from bubble clicks.
MAX_QUERY_CHARS = 200
#: Share of the bubble cloud that title keywords may fill. Tags are the
#: primary source, title keywords the supplement.
TITLE_SHARE = 0.4

#: Tag prefixes that mark a *structural* classification rather than a topic.
#: This library files every paper under a "文献/<类型>" tag; those are
#: item-type bookkeeping, not research topics, and they would crowd out the
#: topical bubbles the user actually picks from. The number of skipped tags
#: is reported in the result so the choice stays visible.
STRUCTURAL_TAG_PREFIXES = ("文献/",)

#: Chinese stop words for title keywords. Tags are NOT filtered with this
#: set: "研究" or "论文" are meaningless in a title but meaningful as a tag.
STOPWORDS_ZH: set[str] = {
    # function words required by the spec
    "的", "了", "在", "和", "是", "也", "都", "就", "而", "及", "与", "对",
    "从", "把", "被", "这", "那", "其", "之", "可以", "我们", "他们",
    "这个", "那个", "一个", "一种", "以及", "如何", "什么", "为什么",
    "如果", "因此", "但是", "而且", "虽然", "同时", "基于", "通过",
    "对于", "关于", "进行", "提出", "表明", "研究", "论文", "本文",
    # further function words
    "它们", "你们", "自己", "不能", "应该", "因为", "所以", "然后",
    "就是", "还是", "或者", "并且", "根据", "这样", "那样", "之后",
    "之前", "之间", "其中", "另外", "此外", "然而", "并非", "不是",
    "而是", "并不", "没有", "一些", "这些", "那些", "可能", "能够",
    "需要", "认为", "指出", "发现", "显示", "强调", "涉及", "包括",
    "及其", "以上", "以下", "不同", "各种", "之一", "第一", "第二",
    "第三", "有的", "有些", "一类", "作为", "对于", "通过", "关于",
    # words that name the form of the text rather than its subject
    "关键词", "综述", "评论", "读本", "选集", "全集", "文集", "丛书",
    "导论", "绪论", "前言", "后记", "序言", "编者", "译者", "选集",
    # academic scaffolding that carries no topic information
    "文献", "视角", "语境", "角度", "层面", "维度", "意义", "方法",
    "路径", "策略", "模式", "机制", "框架", "体系", "结构", "分析",
    "探讨", "评价", "考察", "解读", "应用", "实践", "探索", "思考",
    "讨论", "论证", "阐释", "建构", "启示", "作用", "影响", "关系",
    "特点", "现状", "趋势", "问题", "对策", "挑战", "机遇", "贡献",
    "价值", "本质", "特征", "属性", "要素", "环节", "研究",
}

#: English stop words for title keywords.
STOPWORDS_EN: set[str] = {
    # required by the spec
    "the", "a", "an", "of", "and", "or", "in", "on", "for", "to",
    "with", "by", "from", "at", "as", "is", "are", "was", "were", "be",
    "been", "this", "that", "these", "those", "its", "their", "we",
    "our", "which", "how", "why", "what", "when", "where", "can", "may",
    "will", "using", "based", "via", "toward", "towards", "new",
    "novel",
    # further function words
    "not", "but", "have", "has", "had", "does", "did", "being", "than",
    "then", "there", "here", "also", "such", "some", "any", "all",
    "each", "other", "into", "over", "under", "between", "about",
    "after", "before", "during", "within", "without", "more", "most",
    "much", "many", "both", "because", "while", "whereas", "whether",
    "whose", "them", "they", "he", "she", "his", "her", "him", "hers",
    "theirs", "ours", "yours", "my", "me", "you", "it", "one", "two",
    "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "doing", "done", "getting", "going", "having",
    # academic genre words: they name a publication type, not a topic
    "study", "studies", "studied", "research", "review", "reviews",
    "paper", "papers", "article", "articles", "journal", "chapter",
    "chapters", "volume", "vol", "edition", "press", "proceedings",
    "conference", "introduction", "overview", "abstract", "method",
    "methods", "methodology", "approach", "approaches", "framework",
    "frameworks", "analysis", "analyses", "perspective", "perspectives",
    "case", "cases", "implications", "evidence", "insights", "exploring",
    "examining", "understanding", "rethinking", "reflecting", "across",
    # gerunds that title an activity instead of naming a subject
    "creating", "evaluating", "developing", "considering", "comparing",
    "applying", "investigating", "identifying", "obtaining", "establishing",
    "proposing", "introducing", "demonstrating", "arguing", "describing",
    "presenting", "mapping", "designing", "seeking", "looking", "making",
    "giving", "finding", "taking", "moving", "thinking", "seeing",
    "building", "performing", "conducting", "reconstructing", "representing",
    "engaging", "negotiating", "translating", "connecting", "linking",
    "shaping", "enhancing", "leveraging", "harnessing", "enabling",
    "empowering", "transforming", "revolutionizing", "unlocking",
    "bridging", "revisiting", "reimagining", "rethinking",
    # generic nouns that fill out a title without naming a subject
    "world", "large", "level", "type", "types", "kind", "sort", "part",
    "parts", "way", "ways", "thing", "things", "role", "roles", "result",
    "results", "example", "examples", "focus", "view", "views",
    "concern", "concerns", "aspect", "aspects", "issue", "issues",
    "process", "processes", "context", "contexts", "step", "steps",
    "place", "places", "point", "points", "side", "sides", "number",
    "numbers", "group", "groups", "range", "ranges", "state", "states",
    "field", "fields", "area", "areas", "order", "orders", "form", "forms",
    "time", "times", "way", "world", "people", "person", "case",
}

_HTML_RE = re.compile(r"<[^>]*>")
#: A Latin word, optionally hyphenated internally ("role-playing").
_LATIN_RE = re.compile(r"\b[A-Za-z][A-Za-z]*(?:-[A-Za-z]+)*\b")
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_TAG_EDGE_CHARS = (
    " \t\r\n\u3000.,;:!?、，。；：！？"
    "\"'“”‘’()（）[]【】{}《》〈〉|/\\*+~^&%#@—–-_"
)
_WHITESPACE_RE = re.compile(r"\s+")

#: Singular words that end in "s" and must never be stemmed. Without this
#: list "news" would be folded into "new" and "analysis" into "analys".
_NEVER_STEM = frozenset({
    "news", "series", "species", "means", "always", "unless", "across",
    "plus", "this", "its", "yes", "less", "class", "glass", "mass", "gas",
    "lens", "bus", "focus", "corpus", "basis", "crisis", "analysis",
    "thesis", "emphasis", "synthesis", "hypothesis", "diagnosis",
    "address", "process", "access", "ethics", "physics", "politics",
    "economics", "mathematics", "aesthetics", "informatics", "robotics",
    "dynamics", "bias", "chaos", "atlas", "canvas", "campus", "radius",
    "stimulus", "alumnus", "syllabus", "census", "apparatus", "status",
    "genius", "iris", "tennis", "chassis", "virus", "iris", "means",
})
#: Endings that mark a word as already singular.
_NEVER_STEM_SUFFIXES = ("ss", "us", "is", "as", "os", "ys")


# --------------------------------------------------------------- jieba loader

_jieba_lock = threading.Lock()
_jieba_module = None
_jieba_error: str | None = None


def _import_jieba():
    """Isolated so a test can make the import fail on purpose."""
    import jieba  # noqa: PLC0415  (deliberately lazy)

    return jieba


def _jieba():
    """Return the jieba module, or None when it cannot be used.

    jieba reads a 5 MB dictionary on first use, so the module (and with it
    the loaded dictionary) is cached at module level and reused for every
    later call. A failed import is remembered too, so a broken environment
    costs one attempt rather than one per title.
    """
    global _jieba_module, _jieba_error
    if _jieba_module is not None:
        return _jieba_module
    with _jieba_lock:
        if _jieba_module is None and _jieba_error is None:
            try:
                module = _import_jieba()
            except Exception as exc:
                _jieba_error = str(exc) or exc.__class__.__name__
            else:
                try:
                    module.setLogLevel(logging.WARNING)
                except Exception:  # pragma: no cover - older jieba
                    pass
                _jieba_module = module
    return _jieba_module


def _reset_jieba_cache():
    """Forget the cached segmenter. Used by tests that simulate a failure."""
    global _jieba_module, _jieba_error
    with _jieba_lock:
        _jieba_module = None
        _jieba_error = None


def jieba_available():
    """True when Chinese title text can be segmented."""
    return _jieba() is not None


def jieba_error():
    """Why Chinese segmentation is unavailable, or an empty string."""
    _jieba()
    return _jieba_error or ""


# ------------------------------------------------------------------ cleaning

def _clean_tag(raw):
    """Normalize one Zotero tag into a display term.

    Tags are not segmented. Whitespace is collapsed, leading and trailing
    punctuation is removed (this also drops the MeSH topic marker ``*``),
    and the result must be 2-30 characters long.
    """
    text = _WHITESPACE_RE.sub(" ", str(raw or "")).strip()
    text = text.strip(_TAG_EDGE_CHARS)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    if len(text) < 2 or len(text) > MAX_TAG_LEN:
        return ""
    return text


def _is_structural_tag(term):
    return any(term.startswith(prefix) for prefix in STRUCTURAL_TAG_PREFIXES)


def _cjk_runs(text):
    """Yield the maximal Chinese runs of a string."""
    for match in re.finditer(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+", text):
        yield match.group(0)


def _jieba_cut(text, segmenter):
    """jieba's tokens for a piece of Chinese text, punctuation dropped."""
    tokens = []
    for raw in segmenter.cut(text):
        token = "".join(char for char in raw if _CJK_RE.match(char))
        if token:
            tokens.append(token)
    return tokens


def _split_cjk(text, vocabulary, segmenter):
    """Segment Chinese text, keeping the library's own compounds whole.

    jieba segments on a general-purpose dictionary and has no idea that
    "认知诗学" is one word in this library -- it returns "认知" + "诗学",
    and the bubble then says something the user never wrote. When a
    compound from the tag vocabulary appears in the text, it is matched
    first and kept whole; everything else falls through to jieba.
    """
    compounds = sorted(
        (term for term in vocabulary if len(term) >= 2 and _CJK_RE.search(term)),
        key=lambda term: (-len(term), term),
    )
    for run in _cjk_runs(text):
        if not compounds:
            yield from _jieba_cut(run, segmenter)
            continue

        cursor, length = 0, len(run)
        while cursor < length:
            matched = ""
            for compound in compounds:
                if run.startswith(compound, cursor):
                    matched = compound
                    break
            if matched:
                yield matched
                cursor += len(matched)
                continue
            tokens = _jieba_cut(run[cursor:], segmenter)
            if not tokens:
                break
            yield tokens[0]
            cursor += len(tokens[0])


def _title_terms(title, vocabulary=()):
    """Extract candidate terms from one title.

    English words are matched by regular expression and lowercased; an
    all-caps token of 2-4 letters is treated as an acronym and kept as it
    stands ("AI", "LLM", "DH"). A title written entirely in capitals is a
    stylistic choice rather than a field of acronyms, so its tokens are
    treated as ordinary words. Chinese runs are segmented with jieba; when
    jieba is unavailable the Chinese part of the title is skipped.

    ``vocabulary`` is the library's own tag vocabulary. jieba's dictionary
    splits "认知诗学" into "认知" + "诗学" because it does not know the
    user's field; when a compound appears verbatim in the tags, it is
    matched first and kept whole, so the bubble says the word the user
    actually uses.
    """
    text = _HTML_RE.sub(" ", str(title or ""))
    text = unescape(text)
    letters = [char for char in text if char.isalpha()]
    shouting = bool(letters) and all(char.isupper() for char in letters)
    terms = []

    for match in _LATIN_RE.finditer(text):
        token = match.group(0).strip("-")
        if not token:
            continue
        if not shouting and token.isupper() and 2 <= len(token) <= 4:
            term = token
            if term.casefold() in STOPWORDS_EN:
                continue
        else:
            if len(token) < 3:
                continue
            term = token.lower()
            if term in STOPWORDS_EN:
                continue
        if len(term) > MAX_TITLE_TERM_LEN:
            continue
        terms.append(term)

    segmenter = _jieba()
    if segmenter is None:
        return terms

    cjk_stream = _LATIN_RE.sub(" ", text)
    for token in _split_cjk(cjk_stream, vocabulary, segmenter):
        if len(token) < 2 or len(token) > MAX_TITLE_TERM_LEN:
            continue
        if token in STOPWORDS_ZH:
            continue
        terms.append(token)

    return terms


def _term_key(term):
    """Case- and whitespace-insensitive identity of a term."""
    return _WHITESPACE_RE.sub(" ", term.strip()).casefold()


def _stem_candidates(key):
    """Possible singular forms of a Latin term, most specific first.

    Only words that look like they carry an inflection produce candidates;
    Chinese and already-singular words produce nothing. Acronyms are left
    alone: "AI" and "AIs" are one abbreviation, but folding "A" into "AI"
    would invent a word that never existed.
    """
    if not key or _CJK_RE.search(key) or len(key) < 4:
        return ()
    if key in _NEVER_STEM or key.endswith(_NEVER_STEM_SUFFIXES):
        return ()
    if key.isupper():
        return ()
    if key.endswith("ies"):
        return (key[:-3] + "y",)
    if key.endswith("sses") or key.endswith("shes") or key.endswith("ches"):
        return (key[:-2],)
    if key.endswith("xes") or key.endswith("zes") or key.endswith("ses"):
        return (key[:-2], key[:-1])
    if key.endswith("s"):
        return (key[:-1],)
    return ()


# ------------------------------------------------------------------ extraction

class _Bucket:
    """One term, accumulating its spellings and the papers it covers.

    A term can be produced by a tag and by a title at the same time, and a
    term can be spelled in several ways ("Social" / "social" / "*Social").
    The bucket keeps every spelling with its paper count so the display can
    be chosen deliberately rather than by accident.
    """

    __slots__ = ("papers", "tag_papers", "title_papers", "forms", "form_is_tag")

    def __init__(self):
        self.papers = set()
        self.tag_papers = set()
        self.title_papers = set()
        self.forms = {}
        self.form_is_tag = {}

    def add(self, term, key, from_tag):
        self.papers.add(key)
        if from_tag:
            self.tag_papers.add(key)
        else:
            self.title_papers.add(key)
        self.forms[term] = self.forms.get(term, 0) + 1
        self.form_is_tag[term] = self.form_is_tag.get(term, False) or from_tag

    @property
    def source(self):
        """Which source the term mainly comes from.

        The rule is majority, not "appears at least once". A word that one
        paper happens to carry as a tag but that thirty-seven titles use is
        a title word; labelling it ``'tag'`` would contradict the count
        printed next to it. Under the majority rule the ``'tag'`` terms are
        exactly the user's own vocabulary -- "数字人文", "phenomenology",
        "psychoanalysis" -- and the ``'title'`` terms are the generic
        academic words a title is made of.
        """
        if self.tag_papers and len(self.tag_papers) >= len(self.title_papers):
            return "tag"
        return "title"

    def resolve_display(self):
        """Pick the spelling shown on the bubble.

        The spelling follows the source, so the bubble and its label agree:
        a tag term shows the tag spelling ("Social"), a title term shows
        the lowercased title spelling ("social"). Within one source the
        most frequent spelling wins.
        """
        if not self.forms:
            return ""
        want_tag = self.source == "tag"
        pool = {
            form: count for form, count in self.forms.items()
            if self.form_is_tag[form] == want_tag
        }
        if not pool:
            pool = dict(self.forms)
        candidates = sorted(pool, key=lambda form: (-pool[form], form))
        return candidates[0]


def _merge_plurals(buckets):
    """Fold singular/plural spellings of one word into a single bucket.

    "model" and "models" are the same concept; counting them separately
    splits one real topic into two half-sized bubbles. Only forms that both
    occur in the library are merged, so nothing is invented.
    """
    groups = {}
    for key in sorted(buckets):
        bucket = buckets[key]
        stem = None
        for candidate in _stem_candidates(key):
            if candidate in buckets and candidate != key:
                stem = candidate
                break
        groups.setdefault(stem or key, []).append(key)

    merged = {}
    for stem, keys in groups.items():
        if len(keys) == 1:
            merged[stem] = buckets[keys[0]]
            continue
        target = _Bucket()
        for key in keys:
            source = buckets[key]
            target.papers |= source.papers
            target.tag_papers |= source.tag_papers
            target.title_papers |= source.title_papers
            for form, count in source.forms.items():
                target.forms[form] = target.forms.get(form, 0) + count
                target.form_is_tag[form] = target.form_is_tag.get(form, False) or source.form_is_tag[form]
        merged[stem] = target
    return merged


def _extract(papers, *, limit, min_papers):
    """Shared engine behind :func:`extract_terms` and :func:`term_cloud`."""
    papers = list(papers or [])
    total_papers = len(papers)
    buckets = {}
    papers_with_tag_terms = set()
    papers_with_title_terms = set()
    skipped_structural_tags = 0
    vocabulary = set()

    # First pass: the tags. They are the user's own vocabulary, and they
    # also tell the Chinese segmenter which compounds to keep whole.
    cleaned = []
    for paper in papers:
        if not isinstance(paper, dict):
            continue
        key = str(paper.get("key") or "").strip()
        if not key:
            continue

        seen_tags = set()
        for raw in paper.get("tags") or []:
            if isinstance(raw, dict):
                raw = raw.get("tag", "")
            term = _clean_tag(raw)
            if not term:
                continue
            if _is_structural_tag(term):
                skipped_structural_tags += 1
                continue
            seen_tags.add(term)
        cleaned.append((key, seen_tags, paper.get("title", "")))
        vocabulary |= seen_tags
        for term in sorted(seen_tags):
            buckets.setdefault(_term_key(term), _Bucket()).add(term, key, True)
            papers_with_tag_terms.add(key)

    # Second pass: the titles, segmented with the tag vocabulary in hand.
    for key, _tags, title in cleaned:
        for term in sorted(set(_title_terms(title, vocabulary))):
            buckets.setdefault(_term_key(term), _Bucket()).add(term, key, False)
            papers_with_title_terms.add(key)

    buckets = _merge_plurals(buckets)

    # One filter has to give way in a small library, or the cloud comes
    # back empty and the user cannot tell a broken filter from a broken
    # scope: the coverage rule, because in a set of two papers every term
    # covers 100% of it.
    #
    # The minimum paper count is NOT relaxed. It is a caller-specified
    # parameter, and quietly ignoring it would make the result depend on
    # the library size in a way nobody asked for. A caller who wants
    # single-paper terms in a small set asks for them with min_papers=1.
    cutoff = COVERAGE_CUTOFF
    relaxed = False
    if total_papers and total_papers < SMALL_LIBRARY:
        cutoff = 1.0
        relaxed = True

    candidates = []
    dropped_by_coverage = 0
    dropped_by_minimum = 0
    for bucket in buckets.values():
        count = len(bucket.papers)
        if count < min_papers:
            dropped_by_minimum += 1
            continue
        # The coverage rule does all the work here. With the strict cutoff
        # a word on every paper of a large library is above 60% and goes;
        # with the relaxed cutoff it stays, because in a small library
        # every shared word covers everything and dropping them all would
        # empty the cloud.
        if total_papers and count > total_papers * cutoff:
            dropped_by_coverage += 1
            continue
        candidates.append({
            "term": bucket.resolve_display(),
            "count": count,
            "papers": sorted(bucket.papers)[:MAX_PAPERS_PER_TERM],
            "source": bucket.source,
            "tag_papers": len(bucket.tag_papers),
            "title_papers": len(bucket.title_papers),
        })

    # Ordering before selection: the biggest bubbles first, ties by term.
    candidates.sort(key=lambda entry: (-entry["count"], entry["term"], _term_key(entry["term"])))

    # Tags are the primary source, title keywords the supplement. The cap
    # limits how much of the cloud titles may fill, but a library with few
    # tags still gets a full cloud.
    tag_total = sum(1 for entry in candidates if entry["source"] == "tag")
    title_budget = int(round(limit * TITLE_SHARE)) if limit > 0 else 0
    if tag_total < limit - title_budget:
        title_budget = min(
            sum(1 for entry in candidates if entry["source"] == "title"),
            limit - tag_total,
        )
    selected, title_count = [], 0
    for entry in candidates:
        if len(selected) >= limit:
            break
        if entry["source"] == "title":
            if title_count >= title_budget:
                continue
            title_count += 1
        selected.append(entry)
    selected.sort(key=lambda entry: (-entry["count"], entry["term"], _term_key(entry["term"])))

    stats = {
        "total_papers": total_papers,
        "papers_with_tag_terms": len(papers_with_tag_terms),
        "papers_with_title_terms": len(papers_with_title_terms),
        "dropped_by_coverage": dropped_by_coverage,
        "skipped_structural_tags": skipped_structural_tags,
        "candidate_terms": len(buckets),
        "eligible_terms": len(candidates),
        "coverage_relaxed": relaxed,
        "dropped_by_minimum": dropped_by_minimum,
    }
    return selected, stats


def extract_terms(papers: list[dict], *, limit: int = 120, min_papers: int = 2) -> list[dict]:
    """Extract the terms that can become bubbles.

    Returns a list of ``{'term', 'count', 'papers', 'source'}`` dicts:

    - ``count`` is the number of papers the term covers, never a word
      frequency.
    - ``papers`` holds the keys of those papers, at most 20 of them.
    - ``source`` is ``'tag'`` when the term mainly comes from Zotero tags
      and ``'title'`` when it mainly comes from title keywords. A term
      found in both is labelled by whichever source covers more papers, so
      the label always agrees with the count next to it.
    - ``tag_papers`` and ``title_papers`` say how many papers each source
      contributes.

    Only terms covering at least ``min_papers`` papers survive, terms
    covering more than 60% of the library are dropped, and at most ``limit``
    terms are returned. The ordering is ``count`` descending, then ``term``
    ascending, so the same input always produces the same output.
    """
    limit = max(0, int(limit))
    min_papers = max(0, int(min_papers))
    terms, _stats = _extract(papers, limit=limit, min_papers=min_papers)
    return terms


def term_cloud(papers: list[dict], *, limit: int = 120, min_papers: int = 2) -> dict:
    """The structure the front end draws bubbles from.

    ``terms`` is the list produced by :func:`extract_terms`, ``total_papers``
    the size of the library that was scanned, ``total_terms`` the number of
    bubbles, and ``sources`` how many bubbles and papers each source
    contributed::

        {'terms': [...], 'total_papers': N, 'total_terms': M,
         'sources': {'tag': {'terms': n, 'papers': n},
                     'title': {'terms': n, 'papers': n}},
         'jieba_available': True, 'warnings': [...]}

    ``jieba_available`` and ``warnings`` tell the front end when Chinese
    titles could not be segmented.
    """
    limit = max(0, int(limit))
    min_papers = max(0, int(min_papers))
    terms, stats = _extract(papers, limit=limit, min_papers=min_papers)

    by_source = {"tag": 0, "title": 0}
    for entry in terms:
        by_source[entry["source"]] = by_source.get(entry["source"], 0) + 1

    warnings = []
    if not jieba_available():
        warnings.append("中文分词不可用（jieba 未安装），题名中的中文词未进入泡泡。")
    if stats["coverage_relaxed"]:
        warnings.append(
            f"文献数量少于 {SMALL_LIBRARY} 篇，已放宽覆盖筛选；"
            "词泡可能较宽泛。"
        )
    if stats["dropped_by_coverage"] and not stats["coverage_relaxed"]:
        warnings.append(f"已隐藏覆盖过半的词（{stats['dropped_by_coverage']} 个）。")
    if not terms:
        warnings.append("没有满足筛选条件的词。")

    return {
        "terms": terms,
        "total_papers": stats["total_papers"],
        "total_terms": len(terms),
        "sources": {
            "tag": {"terms": by_source.get("tag", 0), "papers": stats["papers_with_tag_terms"]},
            "title": {"terms": by_source.get("title", 0), "papers": stats["papers_with_title_terms"]},
        },
        "jieba_available": jieba_available(),
        "candidate_terms": stats["candidate_terms"],
        "eligible_terms": stats["eligible_terms"],
        "dropped_by_coverage": stats["dropped_by_coverage"],
        "skipped_structural_tags": stats["skipped_structural_tags"],
        "coverage_relaxed": stats["coverage_relaxed"],
        "dropped_by_minimum": stats["dropped_by_minimum"],
        "warnings": warnings,
    }


def query_from_terms(terms: list[str]) -> str:
    """Build one semantic query text out of the bubbles the user picked.

    Terms are trimmed, de-duplicated (case-insensitively) and joined with
    single spaces -- embedding models split on whitespace, so a space is a
    better separator than a comma. At most 20 terms and 200 characters are
    kept.
    """
    if not terms:
        return ""

    picked, seen = [], set()
    for raw in terms:
        text = _WHITESPACE_RE.sub(" ", str(raw or "")).strip()
        if not text:
            continue
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        picked.append(text)
        if len(picked) >= MAX_QUERY_TERMS:
            break

    kept, length = [], 0
    for text in picked:
        extra = len(text) + (1 if kept else 0)
        if length + extra > MAX_QUERY_CHARS:
            if not kept:
                kept.append(text[:MAX_QUERY_CHARS])
            break
        kept.append(text)
        length += extra
    return " ".join(kept)
