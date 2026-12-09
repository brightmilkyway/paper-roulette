"""Evidence ledger: one structured research portrait per paper, with verbatim traceability.

The batch synthesis in ``analysis.py`` reads a six-field digest of each analysed
card (about 200 characters per field). That digest drops every trace of the
original text, and the global ``slices[:60]`` truncation lets the first papers
eat the whole evidence budget. This module provides the missing base layer:

* ``classify_paper``    — decide what kind of paper this is, from the record
                          and the evidence scope only.
* ``build_ledger``      — one structured portrait per paper; every field either
                          carries a verbatim quote (key/page/quote/source) or is
                          explicitly empty.
* ``ledger_to_analysis_card`` — project the ledger onto the sections/claims
                          shape that ``analysis._sections()`` and the frontend
                          already understand.
* ``slice_evidence``    — hand out the evidence budget per paper, round-robin,
                          so no paper is starved.

Hard rules (these are the point of the module):

1. A ``grounded`` field's quote must be findable verbatim (after whitespace
   normalisation) in the evidence that was passed in. If it is not, the field
   is downgraded to ``uncertain`` or ``no_evidence``.
2. ``page`` is always a real PDF physical page present in the evidence, or
   ``None`` for abstract-derived evidence. Printed page numbers are never
   inferred.
3. Nothing is invented. When the evidence is thin (abstract/metadata only),
   most fields stay ``no_evidence`` and the warnings say so.
4. No network traffic. An ``analyzer`` may be passed explicitly, but its
   output is still verified verbatim against the evidence.
5. Everything returned is JSON-serialisable plain data.
"""
from __future__ import annotations

import re

from . import document_profile
from . import field_status
from . import profile_fields
from . import profile_triggers

# ---------------------------------------------------------------------------
# Field vocabulary
# ---------------------------------------------------------------------------

PAPER_KINDS = ('theoretical', 'empirical', 'method', 'review', 'unknown')

#: Field set per paper kind. Not every paper fills every field; the set is
#: chosen so that the fields a given kind does not use are simply absent.
FIELD_SPECS: dict[str, list[str]] = {
    'theoretical': ['research_question', 'theoretical_framework', 'core_constructs',
                    'argument_structure', 'assumptions', 'limitations', 'findings'],
    'empirical': ['research_question', 'theoretical_framework', 'core_constructs',
                  'unit_of_analysis', 'context', 'data', 'method',
                  'operationalization', 'findings', 'assumptions', 'limitations'],
    'method': ['research_question', 'unit_of_analysis', 'data', 'method',
               'operationalization', 'findings', 'assumptions', 'limitations'],
    'review': ['research_question', 'theoretical_framework', 'scope_and_inclusion',
               'core_constructs', 'findings', 'gaps', 'limitations'],
    'unknown': ['research_question', 'theoretical_framework', 'method',
                'findings', 'limitations'],
}

#: Chinese label used when a field value is written as a sentence.
FIELD_LABELS: dict[str, str] = {
    'research_question': '研究问题',
    'theoretical_framework': '理论框架',
    'core_constructs': '核心构念',
    'argument_structure': '论证结构',
    'assumptions': '隐含假设',
    'limitations': '作者自陈局限',
    'findings': '主要发现',
    'unit_of_analysis': '分析单位',
    'context': '研究情境',
    'data': '数据',
    'method': '方法',
    'operationalization': '操作化',
    'scope_and_inclusion': '范围与纳入标准',
    'gaps': '研究缺口',
}

#: Chinese lead-in for a locally extracted value. The quote itself stays in the
#: original language: local rule extraction cannot translate, and translating
#: it would be the one place where an unverifiable paraphrase could sneak in.
_FIELD_FRAMES: dict[str, str] = {
    'research_question': '研究问题（原文直引）：',
    'theoretical_framework': '理论框架（原文直引）：',
    'core_constructs': '核心构念（原文直引）：',
    'argument_structure': '论证结构（原文直引）：',
    'assumptions': '隐含假设（原文直引）：',
    'limitations': '作者自陈局限（原文直引）：',
    'findings': '主要发现（原文直引）：',
    'unit_of_analysis': '分析单位（原文直引）：',
    'context': '研究情境（原文直引）：',
    'data': '数据（原文直引）：',
    'method': '方法（原文直引）：',
    'operationalization': '操作化（原文直引）：',
    'scope_and_inclusion': '范围与纳入标准（原文直引）：',
    'gaps': '研究缺口（原文直引）：',
}


def _frame_for(field: str) -> str:
    """The Chinese lead-in for a field's value.

    Falls back to the profile field's label rather than to the field name: a
    profile field with no hand-written frame would otherwise prefix the reader
    with `hypotheses` in English, which is worse than either. The label already
    names the question, so it is the right fallback.
    """
    if field in _FIELD_FRAMES:
        return _FIELD_FRAMES[field]
    return profile_fields.label(field) + '（原文直引）：'

#: Trigger patterns per field. A sentence that matches a pattern is a
#: candidate for that field. Patterns are English-first because the evidence
#: corpus is mostly English; Chinese patterns are included for Chinese papers.
FIELD_TRIGGERS: dict[str, list[str]] = {
    'research_question': [
        r"\bthis (paper|study|article|chapter) (examines|investigates|explores|asks|addresses|considers|is concerned with)\b",
        r"\bthe (research )?question (of|addressed|examined|addressed by) (this|our|the)\b",
        r"\bwe (ask|examine|investigate|explore|consider) (whether|how|why|what|if)\b",
        r'研究问题', r'本文探讨', r'本文考察',
    ],
    'theoretical_framework': [
        r"\bwe (draw on|draw upon|build on|build upon|use|employ|adopt|ground (?:our|its|the) (analysis|argument) in|ground our analysis in) (?:the )?[^.]{0,80}(framework|theory|theories|perspective|literature|model|approach)\b",
        r"\btheoretical (framework|lens|perspective|grounding|background)\b",
        r"\bwithin the [^.]{0,60}framework\b",
        r'理论框架', r'理论基础',
    ],
    'core_constructs': [
        r"\bwe (define|conceptualize|conceptualise|characterize|characterise)\b",
        r"\b(the |this )?(concept|construct|notion|term) of [^.]{0,80}(is|refers to|denotes|means)\b",
        r"\bdefined as\b",
        r'核心构念', r'核心概念',
    ],
    'argument_structure': [
        r"\bwe (argue|contend|claim|make the case|the argument)\b",
        r"\bthe argument (of this|the paper|proceeds|rests|has three|is structured)\b",
        r"\b(this paper|the paper) (proceeds|moves) (in three|by|in two)\b",
        r'论证结构', r'论证脉络',
    ],
    'assumptions': [
        r"\bwe (assume|take for granted|presuppose|hold that)\b",
        r"\b(the|an) (implicit |underlying )?assumption(s)? (that|of|is|are)\b",
        r"\bpresupposes?\b",
        r'隐含假设', r'前提假设',
    ],
    'limitations': [
        r"\blimitations? of (this|our|the) (study|approach|method|analysis|research)\b",
        r"\b(this|the) (study|approach|analysis|method) (has|has several|has several serious|is limited by|suffering from) [^.]{0,60}limitation",
        r"\bwe (acknowledge|do not address|leave |cannot address)\b",
        r"\b(does not|do not) (account for|address) [^.]{0,60}\b",
        r'局限', r'局限性与不足',
    ],
    'findings': [
        r"\bwe (find|found|show|demonstrate|reveal|establish)\b",
        r"\b(our|the) (results|findings|analysis|evidence) (show|shows|indicate|indicates|suggest|suggests|reveal|reveals|demonstrate)\b",
        r"\bresults (show|indicate|suggest|reveal)\b",
        r'\bwe conclude that\b',
        r'研究发现', r'主要发现',
    ],
    'unit_of_analysis': [
        r"\bthe unit of (analysis|observation)\b",
        r"\bthe (corpus|dataset|sample|data) (of|is|consists of|contains|comprises)\b",
        r"\bwe (analy[sz]ed|collected|assembled|coded) (?:a|an|the) (corpus|dataset|sample|collection)\b",
        r"\b(each|every) (post|message|article|session|document|participant|student|novel|review|episode) (was|were)\b",
        r'分析单位', r'研究对象',
    ],
    'context': [
        r"\bthe (setting|context|site|venue) (of|is|was|were)\b",
        r"\bdata (were|was) (collected|obtained|gathered) (at|in|from|across)\b",
        r"\b(the study|the research|the fieldwork) took place (at|in|across)\b",
        r"\b(set|setting) in [^.]{0,60}(classroom|university|laboratory|community|platform)\b",
        r'研究情境', r'研究场域',
    ],
    'data': [
        r"\bthe (dataset|corpus|data|collection) (consists|contains|includes|comprises|is made up)\b",
        r"\bwe (collected|gathered|assembled|downloaded|annotated|compiled) \b",
        r"\bdata (were|was) (collected|obtained|compiled|annotated)\b",
        r"\b\d[\d,]* (documents|posts|articles|interviews|participants|novels|messages|samples)\b",
        r'数据来源', r'语料库',
    ],
    'method': [
        r"\bwe (use|apply|employ|adopt|perform|conduct|carry)\w*\s+[^.]{0,90}(method|analysis|approach|technique|model|framework|experiment|interviews?|coding|surveys?|simulation)\b",
        r"\b(the|our) (method|methodology|analytical (strategy|approach)|research design) (is|was|we |follows|draws)\b",
        r"\bdata (were|was) (analy[sz]ed|coded|processed) (using|with|by)\b",
        r'\bwe (interviewed|surveyed|coded|annotated|trained|evaluated)\b',
        r'研究方法', r'分析方法',
    ],
    'operationalization': [
        r"\boperationali[sz]ed\b", r"\boperationali[sz]ation\b",
        r"\b(coded|measured|scored|rated|indexed) (as|by|using|on)\b",
        r"\btranslated into\b", r"\bmapped onto\b",
        r"\b(the |our )?(measure|scale|score|indicator|proxy)s? (used|for|of)\b",
        r'操作化', r'可操作化',
    ],
    'scope_and_inclusion': [
        r"\b(inclusion|exclusion|eligibility) criteria\b",
        r"\bwe (searched|screened|included|excluded|selected|kept) \b",
        r"\b(the )?(search|screening) (was|is|covered|included|yielded)\b",
        r"\b\d+ (studies|articles|papers|records) (were|was) (included|screened|reviewed)\b",
        r'纳入标准', r'检索范围',
    ],
    'gaps': [
        r"\b(a|the|this) (research )?gap\b",
        r"\bremains? (largely |still |widely )?(unexplored|underexplored|unclear|unaddressed|understudied)\b",
        r"\b(little is known|little attention has been paid|has received little attention)\b",
        r"\b(future research (should|needs to|is needed|must))\b",
        r'研究缺口', r'尚待研究',
    ],
}

# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------

#: Strong, title-level signals. Title is the author's own label for the paper.
_KIND_TITLE: dict[str, list[str]] = {
    'review': [r'\bsystematic review', r'\bmeta[- ]analys', r'\bliterature review',
               r'\bscoping review', r'\bnarrative review', r'\bstate[- ]of[- ]the[- ]art',
               r'\bintegrative review', r'综述', r'元分析', r'文献回顾'],
    'method': [r'\bmethod', r'\bmethodolog', r'\bframework', r'\btoolbox', r'\btoolkit',
               r'\bpipeline', r'\balgorithm', r'\bworkflow', r'\bbenchmark', r'\bimplementation',
               r'\bautomatic', r'\bautomated', r'\bwe (propose|introduce|present) (a|an|the)?\s*\w*',
               r'方法', r'框架'],
    'theoretical': [r'\btheory', r'\btheoretical', r'\bconceptual', r'\brethinking',
                    r'\breimagining', r'\bphilosoph', r'\bproposition', r'\bmodel of\b',
                    r'\bconcept of\b', r'\bperspective on\b', r'\btypology', r'\btaxonomy',
                    r'理论', r'哲学'],
    'empirical': [r'\bstudy\b', r'\bstudies\b', r'\bexperiment', r'\bdata\b', r'\bdataset',
                  r'\bempirical', r'\binterview', r'\bcorpus', r'\bparticipants',
                  r'\bfieldwork', r'\bfield work', r'\bcase study', r'\bevidence from',
                  r'实证', r'调查', r'访谈', r'实验'],
}

#: Body-level signals, used when the title is silent.
_KIND_TEXT: dict[str, list[str]] = {
    'review': [r"\bthis (review|systematic review|meta-analysis|scoping review)\b",
               r"\bwe review\b", r"\bwe searched \d+ (databases|studies|articles|records)\b",
               r"\binclusion criteria\b", r"\bwe (screened|selected) \d+ (studies|articles|records)\b",
               r'\b综述', r'纳入标准'],
    'method': [r"\bwe (propose|introduce|present|develop|design) (a|an|the)?\s*[\w-]{0,20}(method|framework|tool|pipeline|algorithm|approach|architecture)\b",
               r"\bour (method|framework|tool|pipeline)\b",
               r"\bwe (implement|release|open[- ]source|benchmark) (a|the|our)\b",
               r'\bwe (提出|构建) (了)?(一|个)?\s*\w*(方法|框架|工具)\b'],
    'theoretical': [r"\bwe (argue|contend|claim|demonstrate that|the paper)\b",
                    r"\bthis (paper|study|article) (argues|proposes|contends|reconceives)\b",
                    r"\bwe (rethink|reconceptuali[sz]e|reframe|revise)\b",
                    r"\btheoretical (framework|perspective|lens|grounding)\b",
                    r'\bwe (argue|contend|propose) that\b'],
    'empirical': [r"\bwe (surveyed|interviewed|analy[sz]ed|collected|measured|ran|observed|coded)\b",
                  r"\bparticipants\b", r"\binterviews\b", r"\bcorpus of \d",
                  r"\bdataset of \d", r"\bstatistical (analysis|significance|test)\b",
                  r"\bexperiments? (show|showed|reveal|found)\b", r"\bsample (of|size)\b",
                  r"\bthe (survey|experiment) (was|were|includes|included)\b",
                  r'\bwe (访谈|调查|收集|编码|测量)\b'],
}


def _text_of(value: object) -> str:
    return value if isinstance(value, str) else ''


def _norm(value: str) -> str:
    """Whitespace normalisation, identical in spirit to analysis._norm."""
    return re.sub(r'\s+', ' ', value).strip()


def _matches(patterns: list[str], text: str) -> int:
    """How many distinct patterns occur in the text."""
    if not text:
        return 0
    hits = 0
    for pattern in patterns:
        if re.search(pattern, text, re.I):
            hits += 1
    return hits


def classify_paper(paper: dict, evidence: dict) -> str:
    """Decide what kind of paper this is. Returns one of ``PAPER_KINDS``.

    Judging criteria (all signals come from the record and the evidence scope
    only — no network, no model):

    1. **Explicit type wins.** If the record carries a type/itemType field
       naming one of the kinds (``theoretical``/``empirical``/``method``/
       ``review``), that kind gets the strongest weight.
    2. **Title signals** (weight 3 per distinct pattern). The title is the
       author's own label for the paper, so ``systematic review``,
       ``a ... method``, ``rethinking`` or ``interviews`` are strong evidence.
    3. **Body signals** (weight 2 per distinct pattern) taken from the
       abstract and the first pages of the evidence: first-person research
       verbs (``we collected``, ``we argue``, ``we propose a method``,
       ``this review``) tell what the authors actually did.
    4. The kind with the highest score wins, but only if it reaches 3 points
       and is strictly ahead of the runner-up. A tie, or too little signal,
       yields ``'unknown'`` — guessing between two kinds would be worse than
       admitting that the record does not say.
    """
    paper = paper if isinstance(paper, dict) else {}
    evidence = evidence if isinstance(evidence, dict) else {}
    title = _text_of(paper.get('title'))
    body = _text_of(paper.get('abstract')) or _text_of(evidence.get('abstract'))
    if not body:
        for page in evidence.get('pages') or []:
            if isinstance(page, dict):
                body += ' ' + _text_of(page.get('text'))[:2000]
                break

    scores = {kind: 0 for kind in PAPER_KINDS if kind != 'unknown'}
    declared = _text_of(paper.get('type') or paper.get('itemType') or paper.get('genre')).strip().lower()
    if declared in scores:
        scores[declared] += 6
    for kind, patterns in _KIND_TITLE.items():
        scores[kind] += 3 * _matches(patterns, title)
    for kind, patterns in _KIND_TEXT.items():
        scores[kind] += 2 * _matches(patterns, body)

    best = max(scores.items(), key=lambda item: item[1])
    ordered = sorted(scores.values(), reverse=True)
    if best[1] < 3:
        return 'unknown'
    if len(ordered) > 1 and ordered[0] == ordered[1]:
        return 'unknown'
    return best[0]


# ---------------------------------------------------------------------------
# Evidence segments and verification
# ---------------------------------------------------------------------------

def _segments(evidence: dict) -> list[dict]:
    """Turn the evidence into verifiable text segments.

    A segment is one PDF physical page or the abstract. Only pages that
    actually exist in the evidence are used, and their physical page number
    is carried through unchanged.
    """
    result: list[dict] = []
    pages = evidence.get('pages') if isinstance(evidence, dict) else None
    for raw in pages if isinstance(pages, list) else []:
        if not isinstance(raw, dict):
            continue
        page, text = raw.get('page'), raw.get('text')
        if not isinstance(page, int) or isinstance(page, bool) or page < 1:
            continue
        if not isinstance(text, str) or not text.strip():
            continue
        result.append({'source': 'pdf', 'page': page, 'text': text, 'norm': _norm(text)})
    abstract = _text_of(evidence.get('abstract') if isinstance(evidence, dict) else '')
    if abstract.strip():
        result.append({'source': 'abstract', 'page': None, 'text': abstract, 'norm': _norm(abstract)})
    return result


def _verify(quote: str, source: str, page: object, segments: list[dict]) -> bool:
    """Is this quote really in this source/page? Whitespace-normalised substring."""
    needle = _norm(quote)
    if not needle:
        return False
    for segment in segments:
        if segment['source'] != source or segment['page'] != page:
            continue
        if needle in segment['norm']:
            return True
    return False


_SENTENCE_SPLIT = re.compile(r'(?<=[.!?。！？;；])\s+|\n+')


def _sentences(segment: dict) -> list[dict]:
    """Split one segment into usable quote-sized sentences.

    Table rows are filtered out. A PDF page that contains a table arrives as
    run-together cell fragments ("表 2 A 组与 B 组文本识别正确率比较|≥ 0.75 的
    策略项命名"), and quoting one of those as the paper's research question
    is worse than having no quote at all: it looks like evidence and is not.
    A fragment with no verb and no sentence punctuation is a table cell, not a
    sentence.
    """
    out = []
    for index, raw in enumerate(_SENTENCE_SPLIT.split(segment['text'])):
        text = raw.strip()
        if len(text) < 12:
            continue
        if _looks_like_table_fragment(text):
            continue
        if len(text) > 480:
            cut = text[:480]
            space = cut.rfind(' ')
            text = cut[:space] if space > 200 else cut
        out.append({'source': segment['source'], 'page': segment['page'],
                    'quote': text, 'index': index})
    return out


def _looks_like_table_fragment(text: str) -> bool:
    """True when the text looks like table cells rather than a sentence.

    The signals are deliberately conservative, because dropping a real
    sentence is the worse error. A pipe separator is the reliable one: PDF
    table text arrives with cell boundaries as pipes, and prose almost never
    contains them. The caption test then catches "表 2 …" headers, which may
    not contain pipes at all.
    """
    if '|' in text:
        return True
    if re.match(r'^\s*(表|图|Table|Figure)\s*\d+', text) and len(text) < 120:
        return True
    return False


def _candidates(evidence: dict) -> list[dict]:
    rows: list[dict] = []
    for order, segment in enumerate(_segments(evidence)):
        for sentence in _sentences(segment):
            rows.append(dict(sentence, order=order))
    return rows


# ---------------------------------------------------------------------------
# Local field extraction
# ---------------------------------------------------------------------------

def _score_field(field: str, text: str) -> int:
    """How strongly a sentence answers this field's question.

    The patterns are the legacy ones plus whatever `profile_triggers` adds for
    the profile fields, so a field that asks the same question as an old one
    keeps both wordings.
    """
    return _matches(profile_triggers.triggers_for(field), text)


def _extract_local(field: str, candidates: list[dict], segments: list[dict],
                   used: set[tuple], coverage: object = 'fulltext') -> tuple[str, list[dict], str]:
    """Pick the best sentence for one field. Returns (value, evidence, status).

    The value keeps the original-language quote inside a Chinese frame: the
    local rule extractor cannot translate, and a translated paraphrase would
    no longer be verifiable.

    When nothing is found, the status says *why* — see ``field_status``. With
    abstract-only material the honest answer is ``source_incomplete``, not
    ``not_reported``: the second would claim the author omitted something,
    which thin material cannot establish.
    """
    best = None
    best_score = 0
    for row in candidates:
        score = _score_field(field, row['quote'])
        if score <= 0:
            continue
        if (row['source'], row['page'], row['index']) in used:
            score -= 0.5  # prefer a sentence not already used by another field
        if score > best_score:
            best, best_score = row, score
    if best is None:
        return '', [], field_status.absence_status(coverage)
    quote = best['quote']
    if not _verify(quote, best['source'], best['page'], segments):
        return '', [], field_status.absence_status(coverage)
    used.add((best['source'], best['page'], best['index']))
    frame = _frame_for(field)
    value = frame + quote
    return value, [{'key': '', 'page': best['page'], 'quote': quote,
                    'source': best['source']}], field_status.PRESENT


# ---------------------------------------------------------------------------
# Ledger
# ---------------------------------------------------------------------------

def _coverage_of(evidence: dict) -> str:
    coverage = _text_of(evidence.get('coverage')).strip()
    if coverage:
        return coverage
    if evidence.get('pages'):
        return 'fulltext'
    if evidence.get('abstract'):
        return 'abstract'
    return 'metadata'


def _analyzer_card(analyzer, paper: dict, evidence: dict, question: str,
                   warnings: list[str]) -> dict | None:
    """Use an explicit analyzer, if one was handed in. Never fatal."""
    if analyzer is None or not hasattr(analyzer, 'analyze'):
        return None
    try:
        card = analyzer.analyze(paper, evidence, question)
    except Exception as exc:  # noqa: BLE001 — an analyzer failure must not kill the ledger
        warnings.append('AI 抽取失败，已退回本地规则抽取：' + str(exc)[:140])
        return None
    return card if isinstance(card, dict) else None


#: Heading of an analysis card -> ledger fields it can fill.
_HEADING_FIELDS: dict[str, list[str]] = {
    '核心问题': ['research_question'],
    '理论概念': ['theoretical_framework', 'core_constructs'],
    '方法操作化': ['method', 'operationalization'],
    '隐含假设': ['assumptions'],
    '局限': ['limitations'],
    '跨学科迁移': [],
    '库内潜在联系': [],
}


def _harvest(card: dict, fields: list[str], segments: list[dict], key: str) -> dict[str, dict]:
    """Take verified claims out of an analysis card, per field."""
    harvested: dict[str, dict] = {}
    for section in card.get('sections') or []:
        if not isinstance(section, dict):
            continue
        heading = _text_of(section.get('heading'))
        claims = section.get('claims') if isinstance(section.get('claims'), list) else []
        for claim in claims:
            if not isinstance(claim, dict):
                continue
            text = _text_of(claim.get('text')).strip()
            if not text:
                continue
            evidence_entries = []
            for item in claim.get('evidence') or []:
                if not isinstance(item, dict):
                    continue
                quote = _text_of(item.get('quote'))
                source = item.get('source')
                page = item.get('page')
                if source not in ('pdf', 'abstract'):
                    continue
                if not _verify(quote, source, page, segments):
                    continue
                evidence_entries.append({'key': key or _text_of(item.get('key')),
                                         'page': page, 'quote': _norm(quote),
                                         'source': source})
            targets = list(_HEADING_FIELDS.get(heading, []))
            for field in fields:
                if field not in targets and _score_field(field, text) > 0:
                    targets.append(field)
            for field in targets:
                if field not in fields:
                    continue
                if evidence_entries:
                    # A verified claim always beats an unverified one.
                    harvested[field] = {'value': text, 'status': field_status.PRESENT,
                                        'evidence': evidence_entries}
                elif field not in harvested:
                    harvested[field] = {'value': text, 'status': field_status.UNCERTAIN,
                                        'evidence': []}
    return harvested


#: The legacy profile each old kind maps onto, so a record classified under the
#: exclusive kinds is still read for the right fields.
_KIND_TO_PROFILE: dict[str, str] = {
    'theoretical': 'theoretical_conceptual',
    'empirical': 'empirical',
    'method': 'methods_models_resources',
    'review': 'literature_review_synthesis',
}


def field_names_for(profile: object, kind: object = None) -> list[str]:
    """The fields to read a paper for.

    A profile decides the set. Without one, the old exclusive kind is used,
    because a record written before profiles existed still has to be read for
    something — and mapping the four known kinds onto profiles keeps the two
    paths giving the same answer instead of drifting apart.
    """
    name = str(profile or '').strip()
    if not name:
        name = _KIND_TO_PROFILE.get(str(kind or '').strip(), '')
    names = profile_fields.fields_for(name) if name else list(profile_fields.SHARED_FIELDS)
    return [field for field in names if profile_fields.is_known(field)]


def build_ledger(paper: dict, evidence: dict, *, analyzer=None, question: str = '',
                 profile: object = None) -> dict:
    """Produce one evidence ledger for one paper.

    The ledger is a structured research portrait: every field either holds a
    value backed by a verbatim quote (key/page/quote/source) or is explicitly
    empty with ``status='no_evidence'``. Common knowledge is never used to
    fill a gap.

    With no ``analyzer`` (the default) this is purely local rule extraction:
    candidate sentences are located by field keyword patterns inside the
    evidence pages and abstract, then verified verbatim. If an ``analyzer`` is
    passed explicitly, its claims may fill a field, but every quote it
    supplies is still verified against the evidence before it is accepted.
    """
    paper = paper if isinstance(paper, dict) else {}
    evidence = evidence if isinstance(evidence, dict) else {}
    key = _text_of(paper.get('key')) or _text_of(evidence.get('key'))
    title = _text_of(paper.get('title'))[:300]
    kind = classify_paper(paper, evidence)
    field_names = field_names_for(profile, kind)
    coverage = _coverage_of(evidence)
    segments = _segments(evidence)
    candidates = _candidates(evidence)
    warnings: list[str] = []

    if coverage in ('abstract', 'metadata'):
        warnings.append('仅基于摘要/元数据：多数字段将标记为 source_incomplete，'
                        '不能当作已读全文的结论，更不能说作者没有报告。')
    if not segments:
        warnings.append('没有任何可验证的正文或摘要，所有字段均为 source_incomplete。')
    elif coverage not in ('fulltext',):
        warnings.append('证据覆盖不完整（%s），字段内容仅代表已读到的部分。' % coverage)

    harvested = {}
    card = _analyzer_card(analyzer, paper, evidence, question, warnings)
    if card is not None:
        harvested = _harvest(card, field_names, segments, key)

    used: set[tuple] = set()
    fields: dict[str, dict] = {}
    for field in field_names:
        if field in harvested:
            entry = harvested[field]
        else:
            value, entries, status = _extract_local(field, candidates, segments, used,
                                                    coverage)
            entry = {'value': value, 'status': status, 'evidence': entries}
        for item in entry['evidence']:
            item['key'] = item.get('key') or key
        fields[field] = {'value': entry.get('value') or '',
                         'status': field_status.normalise(entry.get('status')),
                         'evidence': entry.get('evidence') or []}

    # Fields this kind of research is not read for are recorded as
    # `not_applicable` rather than left out. 「这一点对该研究类型不适用」 is a
    # finding; a row that is simply missing teaches the reader nothing and
    # leaves them unable to tell "not applicable" from "we failed to find it".
    inapplicable = profile_fields.inapplicable_for(
        profile or _KIND_TO_PROFILE.get(kind, ''))
    for field in inapplicable:
        if field in fields:
            continue
        fields[field] = {'value': '', 'status': field_status.NOT_APPLICABLE,
                         'evidence': []}

    counts = field_status.count_by_status(fields)
    filled = counts[field_status.PRESENT]
    total = len(fields)
    ratio = round(filled / total, 4) if total else 0.0
    if filled == 0:
        warnings.append('本篇没有任何字段获得可逐字验证的证据。')
    # A report that says "the author did not report this" is making a claim
    # about the paper. It may only be made when the whole text was read, so
    # the count of such fields is stated together with what was available.
    if counts[field_status.SOURCE_INCOMPLETE]:
        warnings.append('%d 个字段因材料不足以判断（当前覆盖度：%s），'
                        '这些字段不代表作者没有报告。'
                        % (counts[field_status.SOURCE_INCOMPLETE], coverage))
    if any(item['source'] == 'pdf' for entry in fields.values() for item in entry['evidence']):
        warnings.append('页码为 PDF 物理页（从1起），不是印刷页码。')
    warnings.append('字段取值保留原文直引：本地规则抽取不做翻译，也不做语义改写。')

    return {'paper_key': key, 'title': title, 'kind': kind, 'coverage': coverage,
            'schema_version': '2.0',
            # The single-value kind above is kept for the fields sets and for
            # old readers. It answers one question ("which field set applies");
            # the profile answers three, and says when its answer is only a
            # migration rather than a judgement. See document_profile.py.
            'document_profile': document_profile.build(
                key, kind=kind, evidence=evidence, warnings=['三轴分类尚未做：'
                                                             '当前只从旧类型迁移了研究画像。'],
            ),
            'question': question if isinstance(question, str) else '',
            'fields': fields, 'filled': filled, 'total': total,
            'status_counts': counts,
            'coverage_ratio': ratio, 'warnings': list(dict.fromkeys(warnings))}


# ---------------------------------------------------------------------------
# Projection onto the analysis card shape
# ---------------------------------------------------------------------------

#: Ledger field -> analysis-card heading.
#:
#: `argument_structure` used to map to 跨学科迁移, which is not what it is:
#: the paper's own argument structure is not a transfer to another discipline.
#: A card built with that mapping showed a paper's argument organisation under
#: a heading promising cross-disciplinary transfer.
_CARD_HEADINGS: list[tuple[str, str]] = [
    ('research_question', '核心问题'),
    ('theoretical_framework', '理论概念'),
    ('core_constructs', '理论概念'),
    ('unit_of_analysis', '方法操作化'),
    ('data', '方法操作化'),
    ('method', '方法操作化'),
    ('operationalization', '方法操作化'),
    ('assumptions', '隐含假设'),
    ('limitations', '局限'),
    ('argument_structure', '论证结构'),
    ('findings', '主要发现'),
    ('scope_and_inclusion', '主要发现'),
    ('gaps', '主要发现'),
]


#: What an empty field says, per status. These are different sentences because
#: they are different findings: "the author did not report this" is a claim
#: about the paper, and the others are claims about what was read. Saying
#: 「资料不足」 for all of them was the conflation this replaces.
_EMPTY_CLAIMS: dict[str, str] = {
    field_status.NOT_APPLICABLE: '这一项对该研究类型不适用，缺失不构成缺陷。',
    field_status.NOT_REPORTED: '已读全文，作者未报告这一项。',
    field_status.NOT_FOUND: '在已读取的材料中没有找到这一项。',
    field_status.SOURCE_INCOMPLETE: '当前材料不足以判断这一项，不代表作者没有报告。',
    field_status.UNCERTAIN: '这一项存在歧义，或资料不足以判断。',
}


def ledger_to_analysis_card(ledger: dict) -> dict:
    """Project the ledger onto the sections/claims shape analysis.py uses.

    The result is accepted by ``analysis._sections()``: every section has a
    ``heading`` and a list of ``claims``, and every claim has a ``text``, a
    ``kind`` of ``source``/``inference``/``uncertain``, and ``evidence``
    entries shaped like ``analysis._citation`` output (``key``/``page``/
    ``quote``/``source`` plus ``verified``).
    """
    ledger = ledger if isinstance(ledger, dict) else {}
    fields = ledger.get('fields') if isinstance(ledger.get('fields'), dict) else {}
    key = _text_of(ledger.get('paper_key'))

    buckets: dict[str, list[dict]] = {}
    for field, heading in _CARD_HEADINGS:
        entry = fields.get(field)
        if not isinstance(entry, dict):
            continue
        value = _text_of(entry.get('value')).strip()
        status = field_status.normalise(entry.get('status'))
        review = field_status.needs_review(entry.get('status'))
        evidence = []
        for item in entry.get('evidence') or []:
            if not isinstance(item, dict):
                continue
            evidence.append({'key': _text_of(item.get('key')) or key,
                             'page': item.get('page'),
                             'quote': _text_of(item.get('quote')),
                             'source': item.get('source'),
                             'verified': True})
        if field_status.is_grounded(entry.get('status')) and evidence:
            buckets.setdefault(heading, []).append(
                {'text': value, 'kind': 'source', 'evidence': evidence})
        elif value:
            buckets.setdefault(heading, []).append(
                {'text': value, 'kind': 'uncertain', 'evidence': []})
        else:
            text = _EMPTY_CLAIMS.get(status, _EMPTY_CLAIMS[field_status.UNCERTAIN])
            if review:
                # A migrated `no_evidence` never said which of the two facts it
                # meant, so the reader is told the record does not say.
                text += '（旧记录未区分「作者未报告」与「未找到」，需人工确认。）'
            buckets.setdefault(heading, []).append(
                {'text': text, 'kind': 'uncertain', 'evidence': [],
                 'field_status': status, 'needs_review': review})

    headings = []
    for _, heading in _CARD_HEADINGS:
        if heading not in headings:
            headings.append(heading)
    sections = [{'heading': heading, 'claims': buckets.get(heading) or
                 [{'text': '现有资料不足，尚无可验证的结论。', 'kind': 'uncertain', 'evidence': []}]}
                for heading in headings]

    return {'title': _text_of(ledger.get('title')) or key, 'kind': 'paper',
            'sections': sections, 'coverage': _text_of(ledger.get('coverage')) or 'unknown',
            'warnings': [str(w) for w in (ledger.get('warnings') or [])],
            'source_keys': [key] if key else [], 'question': _text_of(ledger.get('question')),
            'ledger_kind': _text_of(ledger.get('kind')),
            'coverage_ratio': ledger.get('coverage_ratio')}


# ---------------------------------------------------------------------------
# Fair evidence slicing
# ---------------------------------------------------------------------------

def _evidence_map(evidence: dict, keys: list[str]) -> dict[str, dict]:
    """Accept either {key: evidence} or a single evidence dict."""
    if not isinstance(evidence, dict):
        return {}
    if 'pages' in evidence or 'abstract' in evidence or 'key' in evidence:
        single = _text_of(evidence.get('key'))
        wanted = [k for k in keys if not single or k == single]
        return {k: evidence for k in wanted}
    return {k: v for k, v in evidence.items() if isinstance(v, dict) and k in keys}


def _relevance(text: str, dimension: str) -> int:
    """How much a passage speaks to this comparison dimension.

    Plain substring counting is weak for Chinese: a dimension like "操作化方式"
    will not match a passage that says "如何将概念转化为可测量的指标" even
    though they are the same thing. So besides the whole phrase, the text is
    also compared on character bigrams, which lets a long Chinese phrase match
    a passage that shares part of it, and on individual characters, which
    keeps short but meaningful overlaps visible.
    """
    if not dimension:
        return 0
    score = 0
    haystack = text.lower()
    needle = dimension.lower()
    # Whole phrase: strongest signal.
    if needle and needle in haystack:
        score += 6
    # Character bigrams: partial overlap on Chinese compounds.
    if len(needle) >= 2:
        bigrams = [needle[i:i + 2] for i in range(len(needle) - 1)]
        hits = sum(1 for gram in bigrams if gram in haystack)
        score += hits * 2
    # Individual characters, but only those that carry meaning on their own.
    # Single characters are noisy, so they count for less.
    for char in set(needle):
        if len(char) == 1 and char.isalnum() and char in haystack:
            score += 1
    # Latin words: match them as whole words.
    for token in re.split(r'[\s,，。、/·;；:：]+', dimension):
        token = token.strip().lower()
        if len(token) >= 2 and token != needle and re.search(r'\b%s\b' % re.escape(token), haystack):
            score += 3
    return score


def slice_evidence(evidence: dict, keys: list[str], *, per_paper: int = 6,
                   dimension: str = '') -> list[dict]:
    """Hand out the evidence budget per paper instead of globally.

    The old behaviour was a global ``slices[:60]``, so with 30 papers the
    first few ate everything and later papers contributed nothing. Here the
    budget is shared round-robin: every key takes its first slice, then every
    key takes its second, and so on, up to ``per_paper`` slices per paper.

    When ``dimension`` is given, slices whose text mentions the dimension (or
    its words) are preferred. The result is sorted by (key, page) so that two
    calls with the same input return the same list in the same order.
    """
    wanted = [str(k) for k in keys if isinstance(k, str) and k]
    if not wanted or per_paper <= 0:
        return []
    mapping = _evidence_map(evidence, wanted)

    pool: dict[str, list[dict]] = {}
    for key in wanted:
        item = mapping.get(key)
        if not isinstance(item, dict):
            pool[key] = []
            continue
        rows = []
        for order, segment in enumerate(_segments(item)):
            for sentence in _sentences(segment):
                rows.append({'key': key, 'page': segment['page'], 'quote': sentence['quote'],
                             'source': segment['source'], 'claim': '',
                             'relevance': _relevance(sentence['quote'], dimension),
                             'order': order, 'index': sentence['index']})
        rows.sort(key=lambda row: (-row['relevance'], row['order'], row['index']))
        pool[key] = rows

    selected: list[dict] = []
    for round_index in range(per_paper):
        for key in wanted:
            rows = pool.get(key) or []
            if round_index >= len(rows):
                continue
            row = rows[round_index]
            selected.append({'key': row['key'], 'page': row['page'], 'quote': row['quote'],
                             'source': row['source'], 'claim': row['claim']})
    selected.sort(key=lambda row: (row['key'], row['page'] if row['page'] is not None else 0,
                                   row['source'], row['quote']))
    return selected
