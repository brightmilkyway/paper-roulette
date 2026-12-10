"""Detecting prose that has collapsed into a production line.

The failure this module exists for was measured, not imagined. A cross-paper
comparison report produced 58 sentences of which **32** used the same two-layer
template:

    X 做 A，Y 做 B。差别在于…，这意味着…

The template was mandated by a prompt that said 「每条必须同时写出『差在哪』和
『这个差异意味着什么』两层」. The instruction was written to *require analysis*
and the model read it as *specify a sentence pattern*, then complied 32 times.
Alongside it: four sections of exactly five sentences each, and long claims
clustering at 410–490 characters.

The analysis content was frequently good. The prose was a factory. Those are
different failures and only the second is mechanical, which is why it is
detected here rather than asked about in a prompt.

Why a detector and not a better prompt
--------------------------------------

Because a prompt is a request. This project's own rule is that constraints
belong in the code: the tool already refuses truncated model output, verifies
every quotation verbatim and downgrades unsupported claims rather than trusting
a prompt to have prevented them. "Write with variety" is exactly the kind of
instruction a model complies with unevenly, so the check has to be mechanical
and the response to it has to happen in code.

What is measured
----------------

Four signals, each cheap and each independently interpretable:

1. **Shared n-grams** — how much fixed wording the sentences have in common.
   A template shows up as an n-gram present in a large share of sentences.
2. **Connectives** — a curated list of Chinese discourse connectives that
   signal analytical scaffolding (差别在于, 这意味着, 前者…后者). These are not
   forbidden words: one use is good writing. Their *rate* is the signal.
3. **Uniform section sizes** — every section having the same count is a sign
   the content was fitted to a shape rather than to the material.
4. **Length clustering** — claims of near-identical length within and across
   sections.

Chinese and no segmentation
---------------------------

Character n-grams, deliberately. A word-level skeleton would need a segmenter
and would depend on its dictionary; character n-grams need neither, and the
templates in question (`差别在于`, `这意味着`) are fixed strings that survive
character-level comparison intact. For Latin text the same code works on
whitespace-delimited tokens. The function decides which mode to use from the
script it finds, so one implementation covers a bilingual tool.
"""
from __future__ import annotations

import math
import re
from collections import Counter

#: Discourse connectives that do analytical work but become a tic when they
#: recur. Not a blacklist — each is a legitimate phrase. The list is short on
#: purpose: it names the forms that showed up in the measured failure, and a
#: longer list would start penalising ordinary academic Chinese.
CONNECTIVES: tuple[str, ...] = (
    '差别在于', '这意味着', '前者', '后者', '值得注意的是',
    '具体而言', '换言之', '从而', '因此', '进而',
)

#: Two-layer shape: a sentence that states a difference and then draws a
#: conclusion from it. This is the exact pattern the prompt asked for.
_TWO_LAYER = ('差别在于', '这意味着')

#: How many sentences a report needs before sameness means anything. Below
#: this, a repeated phrase is not yet a pattern.
MIN_SENTENCES = 6

#: A fixed phrase in this share of sentences is a template, not an echo.
TEMPLATE_SHARE = 0.30

#: Distinct n-grams per sentence below this is repetitive for analytic prose.
MIN_VARIETY_RATIO = 0.55

#: Coefficient of variation in claim length below this reads as uniform.
MIN_LENGTH_SPREAD = 0.18


def sentences_of(report: object) -> list[str]:
    """Every claim in a report, in order, with section headings remembered."""
    out: list[str] = []
    for section in (report or {}).get('sections') or []:
        if not isinstance(section, dict):
            continue
        for claim in section.get('claims') or []:
            if isinstance(claim, dict):
                text = str(claim.get('text') or '').strip()
                if text:
                    out.append(text)
    return out


def _sections_of(report: object) -> list[list[str]]:
    groups: list[list[str]] = []
    for section in (report or {}).get('sections') or []:
        if not isinstance(section, dict):
            continue
        claims = [str(claim.get('text') or '').strip()
                  for claim in (section.get('claims') or [])
                  if isinstance(claim, dict)]
        claims = [text for text in claims if text]
        if claims:
            groups.append(claims)
    return groups


def uses_latin(text: str) -> bool:
    """Whether to compare on words rather than characters.

    Latin text is compared on whitespace tokens because character n-grams over
    English mostly recover letter sequences inside words, which measures
    vocabulary rather than phrasing. Chinese has no spaces, so characters are
    the only unit available without a segmenter.
    """
    latin = sum(1 for char in text if char.isascii() and char.isalpha())
    return latin > len(text) * 0.5


def units_of(text: str, n: int = 3) -> list[str]:
    """The n-grams of a sentence: character-based, or word-based for Latin."""
    if uses_latin(text):
        words = re.findall(r"[A-Za-z']+", text.lower())
        return [' '.join(words[i:i + n]) for i in range(max(0, len(words) - n + 1))]
    compact = re.sub(r'\s+', '', text)
    return [compact[i:i + n] for i in range(max(0, len(compact) - n + 1))]


def shared_ngrams(sentences: list[str], *, n: int = 4,
                  min_share: float = TEMPLATE_SHARE) -> list[dict]:
    """Phrases that appear in at least `min_share` of the sentences.

    A template is not one sentence being echoed; it is the same wording
    recurring across many independent sentences. So the unit of judgement is
    the share of sentences carrying a phrase, not its raw count.

    Duplicate sentences are collapsed first: the same sentence twice is one
    sentence as far as wording goes, and counting it twice would let a repeated
    line masquerade as a widely-used template.
    """
    unique = list(dict.fromkeys(sentences))
    if len(unique) < MIN_SENTENCES:
        return []
    counts: Counter = Counter()
    for text in unique:
        for gram in set(units_of(text, n)):
            counts[gram] += 1
    floor = max(2, math.ceil(len(unique) * min_share))
    found = [{'ngram': gram, 'count': count,
              'share': round(count / len(unique), 3)}
             for gram, count in counts.items() if count >= floor]
    found.sort(key=lambda row: (-row['count'], -len(row['ngram'])))
    return found


def connective_counts(sentences: list[str]) -> dict[str, int]:
    """How many sentences use each connective. Rate, not presence, is the signal."""
    return {word: sum(1 for text in sentences if word in text)
            for word in CONNECTIVES
            if any(word in text for text in sentences)}


def two_layer_share(sentences: list[str]) -> float:
    """Share of sentences using the exact state-then-conclude shape."""
    if not sentences:
        return 0.0
    hits = sum(1 for text in sentences
               if all(marker in text for marker in _TWO_LAYER))
    return round(hits / len(sentences), 3)


def variety_ratio(sentences: list[str], *, n: int = 3) -> float:
    """Distinct n-grams per n-gram, averaged. Low means repetitive phrasing.

    A type-token ratio would fall with length alone; this is the same idea
    applied per sentence and averaged, so one long sentence cannot dominate.
    """
    ratios = []
    for text in sentences:
        grams = units_of(text, n)
        if len(grams) >= n:
            ratios.append(len(set(grams)) / len(grams))
    return round(sum(ratios) / len(ratios), 3) if ratios else 1.0


def length_spread(sentences: list[str]) -> float:
    """Coefficient of variation of sentence length.

    Near-zero means every claim was cut to the same size, which is a sign the
    material was fitted to a shape rather than the other way round.
    """
    lengths = [len(text) for text in sentences]
    if len(lengths) < 3:
        return 1.0
    mean = sum(lengths) / len(lengths)
    if mean <= 0:
        return 0.0
    variance = sum((value - mean) ** 2 for value in lengths) / len(lengths)
    return round(math.sqrt(variance) / mean, 3)


def section_uniformity(report: object) -> dict:
    """Whether every section carries the same number of claims.

    Some sections genuinely have more to say than others. Uniform counts across
    four or more sections suggest the count was decided before the content.
    """
    groups = _sections_of(report)
    sizes = [len(group) for group in groups]
    if len(sizes) < 3:
        return {'uniform': False, 'sizes': sizes, 'detail': ''}
    counted = [size for size in sizes if size > 1]
    uniform = len(set(counted)) == 1 and len(counted) >= 3
    detail = ('%d 个小节各 %d 条，条数完全一致' % (len(counted), counted[0])
              if uniform else '')
    return {'uniform': uniform, 'sizes': sizes, 'detail': detail}


def prefix_uniformity(sentences: list[str], *, width: int = 8) -> dict:
    """Whether sentences open the same way, with a paper key being the case
    that matters.

    Measured in the failure: thirty claims began with a bare paper identifier,
    which reads as a database row rather than a sentence. The same habit
    survived the first rewrite at a reduced rate (twelve of thirty-seven), which
    is why this signal reports the count rather than a yes/no: "fewer of them
    now" and "none of them now" are different outcomes.

    The key check comes first and wins over the generic prefix check. A shared
    first eight characters of prose is ordinary — many Chinese sentences open
    with the same two words — but a shared identifier is a formatting habit and
    is what the report should stop doing.
    """
    if len(sentences) < MIN_SENTENCES:
        return {'share': 0.0, 'top': '', 'count': 0}
    keys = sum(1 for text in sentences
               if re.match(r'^\s*[A-Za-z0-9]{6,}\b', text))
    if keys / len(sentences) >= 0.2:
        return {'share': round(keys / len(sentences), 3),
                'top': '论文 key 开头', 'count': keys}
    prefixes = [re.sub(r'\s+', '', text)[:width] for text in sentences]
    top, count = Counter(prefixes).most_common(1)[0]
    return {'share': round(count / len(prefixes), 3), 'top': top, 'count': count}


#: CR-POS is not used, and this records why rather than leaving a hole.
#:
#: The published measure (Shaib et al., EMNLP 2024, arXiv:2407.00211) abstracts
#: sentences to part-of-speech tag sequences and compares compressed length.
#: Three attempts to adapt it to this tool all failed, and the reason is worth
#: keeping:
#:
#: 1. **Character classes.** Every Chinese character shares one class, so
#:    「差别在于」 and 「方法论」 produced the same tag and the repetition
#:    vanished entirely.
#: 2. **Clause-length buckets, coarse.** On the real collapsed report it
#:    scored 0.31 of sentences sharing a signature — but on thirty-six
#:    genuinely varied test sentences it scored 0.81. It was measuring how
#:    coarse the buckets were, not repetition.
#: 3. **Clause-length buckets, fine.** The false positive went away and so did
#:    the true signal: the collapsed report dropped to 0.03.
#:
#: The third attempt is the informative one. Inspecting the thirty-two
#: template sentences directly showed **every one has a distinct clause-length
#: signature** — they share a rhetorical move (state a contrast, then draw a
#: conclusion), not a length pattern. So a length-based structural measure
#: cannot find this failure at any bucket size; the mismatch is in what is
#: being measured, not in the tuning.
#:
#: What does find it, and is what the check uses instead:
#:
#: * `shared_ngrams` — the literal phrase 「差别在于」 recurs in 32 of 58.
#: * `two_layer_share` — the share of sentences performing the same rhetorical
#:   move, matched by its connectives rather than by length.
#: * `variety_ratio`, `length_spread`, `section_uniformity`, `prefix_uniformity`.
#:
#: The lesson is that a borrowed metric carries its author's assumptions. The
#: published method works on English POS sequences where a tagger is available
#: and where the templates studied are syntactic; this tool has no tagger, its
#: language is Chinese, and its failure is rhetorical. Adapting the metric
#: meant removing the very input it depends on.
#:
#: The functions that do work are above and below this note; a metric that was
#: removed is recorded here rather than deleted silently, so the next person
#: does not try the same adaptation again.


def clusters(sentences: list[str], *, threshold: float = 0.35,
             shingle: int = 5, min_size: int = 2) -> list[dict]:
    """Group sentences that share *wording*, and report the biggest groups.

    Scope, stated because a negative result here is easily misread. This
    catches sentences that reuse words: the same phrase, the same opening, the
    same scaffolding. It does **not** catch the failure this module was built
    for — sentences that reuse a *shape* while replacing the content.

    Measured 2026-12-10 on the real collapsed report: two of its 32
    template-sharing sentences have a Jaccard similarity of **0.029**, because
    each names a different pair of papers. So this metric reports nothing on
    that report while CR-POS reports 3.67. That is not a defect in either one;
    they measure different things and the structural measure is the one that
    sees this failure. It is also why an embedding-based semantic check would
    not have helped: the sentences differ in meaning too.

    What it is for: catching the plainer case of a repeated phrase, and
    reporting the *size* of the biggest group, which is the number a rewrite
    has to act on.

    Implementation: Jaccard similarity over character shingles, with
    union-find. `datasketch` (MIT, licence verified before rejecting it) would
    do this with MinHash and scale further; a report has at most a few hundred
    sentences where exact comparison is instant, so the dependency was not
    worth its weight. Shingles rather than tokens because Chinese has no
    tokeniser here.
    """
    usable = [text for text in sentences if len(text) >= shingle]
    if len(usable) < min_size:
        return []
    sets = []
    for text in usable:
        compact = re.sub(r'\s+', '', text)
        sets.append({compact[i:i + shingle]
                     for i in range(max(1, len(compact) - shingle + 1))})

    parent = list(range(len(usable)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left, right):
        left, right = find(left), find(right)
        if left != right:
            parent[right] = left

    for i in range(len(sets)):
        if not sets[i]:
            continue
        for j in range(i + 1, len(sets)):
            if not sets[j]:
                continue
            shared = len(sets[i] & sets[j])
            if shared and shared / len(sets[i] | sets[j]) >= threshold:
                union(i, j)

    groups: dict[int, list[int]] = {}
    for index in range(len(usable)):
        groups.setdefault(find(index), []).append(index)
    found = [{'size': len(members), 'sample': usable[members[0]][:80]}
             for members in groups.values() if len(members) >= min_size]
    found.sort(key=lambda row: -row['size'])
    return found


def assess(report: object) -> dict:
    """Score a report's sameness and name every finding.

    Returns ``{'score', 'level', 'findings', 'metrics'}``. The score is the
    number of signals that fired, not a weighted blend: each signal is
    separately interpretable and a blend would hide which one fired.

    ``level`` is empty, 'warn' or 'rewrite'. Only 'rewrite' is meant to trigger
    a regeneration; 'warn' is for the report to say so about itself.
    """
    sentences = sentences_of(report)
    metrics = {
        'sentences': len(sentences),
        'two_layer_share': two_layer_share(sentences),
        'variety_ratio': variety_ratio(sentences),
        'length_spread': length_spread(sentences),
        'clusters': clusters(sentences),
        'section_uniformity': section_uniformity(report),
        'prefix': prefix_uniformity(sentences),
        'connectives': connective_counts(sentences),
    }
    findings: list[str] = []

    templates = shared_ngrams(sentences)
    if templates:
        worst = templates[0]
        findings.append(
            '重复措辞：%d 条论断共用「%s」这一串固定文字（占 %.0f%%）。'
            % (worst['count'], worst['ngram'], worst['share'] * 100))
    # The cluster size is the most actionable number here: it says how many
    # sentences a rewrite has to touch, which no ratio does.
    #
    # Only groups of three or more count, and this is a deliberate setting
    # rather than a default. Measured on the real collapsed report: at the
    # wording level the 32 template sentences produce **16 groups of exactly
    # two**, because each pair shares a subject ("both are computational
    # literary studies") rather than a template. Reporting those as repetition
    # would be noise dressed as a finding. A group of three or more sharing
    # wording is a real cluster; a pair usually is not.
    big = [row for row in metrics['clusters'] if row['size'] >= 3]
    if big:
        biggest = big[0]
        findings.append('成组重复：有 %d 条论断彼此高度相似，'
                        '例如「%s…」。重写时这一组要一起改。'
                        % (biggest['size'], biggest['sample'][:40]))
    if metrics['two_layer_share'] >= 0.25:
        findings.append(
            '句式单一：%.0f%% 的论断是「先说差别、再下结论」的同一种两层句式。'
            % (metrics['two_layer_share'] * 100))
    if metrics['variety_ratio'] < MIN_VARIETY_RATIO:
        findings.append('措辞贫乏：每句的不同片段只占 %.0f%%，句子之间互相复制。'
                        % (metrics['variety_ratio'] * 100))
    if metrics['length_spread'] < MIN_LENGTH_SPREAD:
        findings.append('长度齐整：论断长度的离散度只有 %.2f，像是先定了字数再填内容。'
                        % metrics['length_spread'])
    if metrics['section_uniformity']['uniform']:
        findings.append('小节均齐：' + metrics['section_uniformity']['detail'] + '。')
    if metrics['prefix']['share'] >= 0.30:
        findings.append('开头雷同：%d 条论断以「%s」开头，读起来像数据库行而不是句子。'
                        % (metrics['prefix']['count'], metrics['prefix']['top']))

    heavy = {word: count for word, count in metrics['connectives'].items()
             if len(sentences) and count / len(sentences) >= 0.25}
    if heavy:
        findings.append('关联词重复：' + '、'.join(
            '%s %d 次' % (word, count) for word, count in
            sorted(heavy.items(), key=lambda row: -row[1])) + '。')

    count = len(findings)
    return {'score': count,
            'level': 'rewrite' if count >= 3 else ('warn' if count else ''),
            'findings': findings, 'metrics': metrics}


def advice(assessment: object) -> str:
    """What to tell the model when asking it to rewrite.

    Deliberately says what to *do*, not which words to avoid: telling a model
    not to use a phrase produces the same prose with the phrase removed.
    """
    result = assessment if isinstance(assessment, dict) else {}
    if not result.get('findings'):
        return ''
    return (
        '上面这份报告的文字过于整齐，请重写有问题的部分。要做到：\n'
        '① **不要用固定句式**。不是要求每条都「先说差别、再下结论」——有些论断只陈述一个观察就够。\n'
        '② **不必每维都两两对照**。只有一篇论文特有的、且重要的观察，也可以单独成条。\n'
        '③ **不要每条都以论文 key 开头**；用论文在讲什么开头，key 放在后面的括号里。\n'
        '④ **长度跟着内容走**：有的判断一句话说得清，就不要凑长。\n'
        '⑤ 保留所有已有的证据引用与归属；只改措辞与组织，不新增论断、不删掉结论。\n'
        '具体的重复之处：\n' + '\n'.join('   - ' + item for item in result['findings']))
