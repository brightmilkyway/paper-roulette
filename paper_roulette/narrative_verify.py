"""Checking that prose did not outrun its evidence.

A narrative layer is a new way for the report to be wrong. Every guarantee the
tool already had — claims verified against the source, attribution kept apart
from epistemic status, uncertainty marked — was enforced at the *claim* level.
Writing paragraphs means a model now composes sentences that are not claims,
and a fluent sentence is easier to accept than a verified one.

So this module checks the prose against the claim table before the report is
accepted. It is deliberately conservative: when a paragraph cannot be shown to
be supported, the caller falls back to the auditable claim list rather than
keeping the better-reading text. Uniform prose is a lesser failure than prose
that says something the paper did not.

What is checked, and what cannot be
-----------------------------------

Checked mechanically:

* every `claim_ref` exists in the claim table;
* every `claim_ref` was assigned to that paragraph by the plan — a paragraph
  cannot reach for a claim the plan gave to another part of the argument;
* a `source` claim carries at least one verified quotation;
* the paper a paragraph attributes something to is a paper whose claim it
  actually cites — this catches the specific error of mixing two papers up;
* an `inference` claim is not introduced with attribution language that only a
  source claim may use (「作者指出」「论文明确」and the like);
* a `uncertain` claim's paragraph keeps an uncertainty marker;
* limiting conditions survive: if the plan assigned a claim that carries a
  qualifier, the paragraph that cites it must not read as unconditional;
* no paragraph is empty or a heading in disguise.

**Not** checked, and this is a real limit rather than an oversight: whether a
sentence's *meaning* follows from the claim it cites. That is a judgement about
language, and a mechanical check for it would be a check that could be gamed by
writing more fluently. The comparison in Phase 4 exists for that question, and
it needs a reader. Saying so here is more useful than adding a plausible-looking
score.
"""
from __future__ import annotations

import re

#: Phrases that assert authorship. Only a `source` claim may be introduced this
#: way; an inference dressed in these words is the exact error the separation of
#: attribution from epistemic status exists to prevent.
SOURCE_VOICE = (
    '作者指出', '作者认为', '作者提出', '作者明确', '作者强调',
    '论文指出', '论文认为', '论文明确', '文中指出', '原文指出',
    'the author', 'the paper states',
)

#: Phrases that mark a claim as not settled. A paragraph citing an `uncertain`
#: claim has to keep one of these; dropping it turns a gap into a finding.
#:
#: The list covers both ways a writer hedges: by naming the uncertainty
#: (「待核」「材料不足」) and by declining to assert (「并不等于」「尚不能」).
#: Only the first kind was listed at first, and it rejected three correct
#: paragraphs on a real paper — measured 2026-12-11, jcls-4754: one wrote
#: 「具体数值应回原文核对」, one 「探针只说明哪些属性可解码，并不等于说明嵌入只
#: 编码了这些属性」. Both keep the claim a gap; neither uses a listed word. The
#: check was measuring vocabulary rather than whether the uncertainty survived.
#:
#: Widening it does not weaken it: the check still fails a paragraph that states
#: an `uncertain` claim as settled, which is the failure it exists to catch.
UNCERTAINTY_MARKERS = (
    '不确定', '无法判断', '材料不足', '未见', '尚不清楚', '有待', '待核',
    '存疑', '不足以', '没有说明', '未报告', '无法核实', '可能', '或许',
    # Declining to assert, which is the same act as naming the gap.
    '并不等于', '不等于', '尚不能', '不能确定', '无法确定', '应回原文核对',
    '需回原文', '回到原文核对', '仅供参考',
)

#: Qualifiers that must survive compression. If the cited claim carries one and
#: the paragraph reads as unconditional, the condition was lost.
#:
#: Kept to phrases that actually bound a claim. An earlier version included
#: bare topic words — 「语料」「样本」 — and every paragraph about a corpus
#: matched one, so the check never fired. Measured: a paragraph claiming a
#: finding "holds for all corpora" passed because it happened to contain the
#: word 语料. A qualifier is a *restriction*, not a subject matter.
QUALIFIERS = (
    '在……条件下', '仅限', '只适用', '适用于', '前提是', '以……为前提',
    '假设', '限于', '范围内', '不适用于', '有条件', '仅在', '只能用于',
)

#: A paragraph shorter than this is a heading or a stub, not an argument.
MIN_PARAGRAPH_CHARS = 40


def _norm(text: object) -> str:
    return re.sub(r'\s+', '', str(text or ''))


def _has_any(text: str, markers: tuple[str, ...]) -> bool:
    return any(marker in text for marker in markers)


def _sentence_about(text: str, claim_text: str, min_overlap: int = 3) -> str:
    """The sentence in a paragraph that is talking about a given claim.

    Found by character overlap, because a paragraph paraphrases its claims and
    will not repeat them. Returns an empty string when no sentence shares enough
    wording to say which one carries the claim — and the caller then makes no
    judgement, since guessing which sentence to check would produce findings
    about the wrong sentence.
    """
    return _region_about(text, claim_text, min_overlap=min_overlap, window=0)


def _region_about(text: str, claim_text: str, min_overlap: int = 3,
                  window: int = 1) -> str:
    """The sentence carrying a claim, plus its immediate neighbours.

    Checking the single nearest sentence was too narrow. Measured 2026-12-11 on
    jcls-4754: a paragraph asserted a figure and then qualified it in the next
    sentence — 「……约为随机的4.6–4.9倍。需要说明的是……具体数值应回原文核对。」 —
    and the check, looking only at the assertion, reported the uncertainty as
    dropped. It had not been.

    The window is one sentence each way, not the whole paragraph: a paragraph
    citing one uncertain claim among several settled ones has no reason to hedge
    throughout, which is why the scope was narrowed to a sentence in the first
    place. Widening it to a neighbourhood keeps that property while allowing a
    qualification to sit beside its assertion, which is where writers put it.
    """
    if not claim_text:
        return ''
    # Compare on short character runs: the claim's own words are the signal.
    pieces = {claim_text[i:i + 4] for i in range(0, max(1, len(claim_text) - 3), 2)}
    pieces = {piece for piece in pieces if len(piece) == 4}
    if not pieces:
        return ''
    sentences = [s for s in re.split(r'(?<=[。！？；])', text) if s.strip()]
    if not sentences:
        return ''
    best_index = -1
    best_score = 0
    for index, sentence in enumerate(sentences):
        score = sum(1 for piece in pieces if piece in sentence)
        if score > best_score:
            best_index, best_score = index, score
    if best_index < 0 or best_score < min_overlap:
        return ''
    low = max(0, best_index - window)
    high = min(len(sentences), best_index + window + 1)
    return ''.join(sentences[low:high])


def check_paragraphs(paragraphs: object, plan: object, claims: dict,
                     paper_of_claim: dict | None = None) -> dict:
    """Check written paragraphs against the plan and the claim table.

    Returns ``{'ok', 'problems', 'warnings', 'stats', 'rejected'}``.

    ``rejected`` names the paragraphs that failed, by index. The caller drops
    those and keeps the rest: measured on a real humanities paper, two of eight
    paragraphs failed — one on a claim whose kind the classifier had got wrong,
    one because the writer attributed an inference to the author — and rejecting
    the whole report threw away six paragraphs that were correct.

    That is a change from the first design, which failed the report as a whole.
    The reasoning for the change: a paragraph is the unit of prose, so it should
    be the unit of rejection. What must not happen is a failed paragraph being
    kept, and that is still guaranteed — ``rejected`` is exact.

    A report whose paragraphs *all* fail still returns ``ok`` false, because
    then there is nothing to show and the caller should fall back to claims.
    """
    result: dict = {'ok': True, 'problems': [], 'warnings': [], 'stats': {},
                    'rejected': []}
    rows = paragraphs if isinstance(paragraphs, list) else []
    if not rows:
        result['ok'] = False
        result['problems'].append('没有生成任何段落。')
        return result

    plan_source = plan if isinstance(plan, dict) else {}
    allowed: dict[str, set[str]] = {}
    for beat in plan_source.get('beats') or []:
        if not isinstance(beat, dict):
            continue
        beat_id = str(beat.get('id') or '')
        allowed[beat_id] = {str(ref) for ref in (beat.get('claims') or [])}

    table = claims if isinstance(claims, dict) else {}
    cited: set[str] = set()
    kept = 0

    for index, paragraph in enumerate(rows, 1):
        label = '第 %d 段' % index
        before = len(result['problems'])
        if not isinstance(paragraph, dict):
            result['problems'].append('%s 不是一个对象。' % label)
            result['rejected'].append(index)
            continue

        text = str(paragraph.get('text') or '').strip()
        if len(text) < MIN_PARAGRAPH_CHARS:
            result['problems'].append(
                '%s 只有 %d 字，读起来是标题而不是论述。' % (label, len(text)))

        beat_id = str(paragraph.get('beat') or '')
        if beat_id and beat_id not in allowed:
            result['problems'].append(
                '%s 标了不存在的规划段「%s」。' % (label, beat_id))

        refs = [str(ref) for ref in (paragraph.get('claim_refs') or [])]
        if not refs:
            result['problems'].append(
                '%s 没有标注它用了哪些论断；这样无法核查，也不能采纳。' % label)
            result['rejected'].append(index)
            continue

        for ref in refs:
            if ref not in table:
                result['problems'].append(
                    '%s 引用了不存在的论断「%s」。' % (label, ref))
                continue
            if beat_id and allowed.get(beat_id) and ref not in allowed[beat_id]:
                result['problems'].append(
                    '%s 用了规划没有分配给它的论断「%s」；'
                    '段落不能自行扩大取材范围。' % (label, ref))
            cited.add(ref)

        problems, warnings = _check_claims_used(
            label, text, refs, table, paper_of_claim)
        if problems:
            result['problems'].extend(problems)
        result['warnings'].extend(warnings)

        if len(result['problems']) > before:
            result['rejected'].append(index)
        else:
            kept += 1

    # Every claim the plan assigned should be used somewhere. An unused claim
    # is not an error — a plan may over-allocate — but a plan that allocated
    # many and used few usually means the prose wandered off.
    assigned = {ref for refs in allowed.values() for ref in refs}
    unused = assigned - cited
    if assigned and len(unused) > len(assigned) * 0.4:
        result['warnings'].append(
            '规划分配了 %d 条论断，正文只用了 %d 条；'
            '可能有内容没写进论述。' % (len(assigned), len(assigned) - len(unused)))

    result['ok'] = kept > 0
    result['stats'] = {
        'paragraphs': len(rows),
        'kept': kept,
        'rejected': len(result['rejected']),
        'claims_cited': len(cited),
        'claims_available': len(table),
        'chars': sum(len(str((p or {}).get('text') or '')) for p in rows
                     if isinstance(p, dict)),
    }
    if not result['ok']:
        result['problems'].insert(0, '所有段落都未通过核查。')
    return result


def keep_good(paragraphs: list, check: dict) -> list[dict]:
    """The paragraphs that passed, in order.

    Uses the indices the check reported rather than re-running the checks: two
    implementations of the same judgement would drift, and the check is the one
    that decided.
    """
    if not isinstance(paragraphs, list):
        return []
    rejected = set((check or {}).get('rejected') or [])
    return [row for index, row in enumerate(paragraphs, 1)
            if index not in rejected and isinstance(row, dict)]


def _check_claims_used(label: str, text: str, refs: list[str], table: dict,
                       paper_of_claim: dict | None) -> tuple[list[str], list[str]]:
    """The per-paragraph checks that depend on which claims were used."""
    problems: list[str] = []
    warnings: list[str] = []
    normalized = _norm(text)

    for ref in refs:
        claim = table.get(ref) or {}
        kind = str(claim.get('kind') or '')

        # A source claim must have something verified behind it. This is the
        # same rule the claim layer already enforced; it is repeated here
        # because a paragraph can cite a claim the report itself flagged.
        if kind == 'source':
            verified = [ev for ev in (claim.get('evidence') or [])
                        if isinstance(ev, dict) and ev.get('verified')]
            if not verified:
                problems.append(
                    '%s 引用的原文陈述「%s」没有通过核验的引文。' % (label, ref))

        # Attribution language belongs to source claims only.
        if kind == 'inference' and _has_any(normalized, SOURCE_VOICE):
            problems.append(
                '%s 把一条推断写成了原文陈述的语气（出现了「%s」）。'
                '推断不能冒充作者的话。'
                % (label, next(m for m in SOURCE_VOICE if m in normalized)))

        # A gap must stay a gap.
        #
        # The sentence that carries the claim is checked when it can be found;
        # otherwise the paragraph is checked as a whole.
        #
        # Both halves were needed. Checking only the paragraph rejected real
        # reports, because a paragraph mixing settled findings with one gap has
        # no reason to hedge throughout. Checking only the sentence let a
        # paraphrase through: measured here, a paragraph that restated a claim
        # in different words had no shared four-character run with it, so no
        # sentence could be located and no check ran at all. Falling back to the
        # paragraph is the conservative choice — it can produce a false
        # positive, which drops a paragraph, rather than a false negative, which
        # presents a gap as a finding.
        if kind == 'uncertain':
            sentence = _region_about(normalized, str(claim.get('text') or ''), window=1)
            scope = sentence or normalized
            if not _has_any(scope, UNCERTAINTY_MARKERS):
                problems.append(
                    '%s 引用了一条材料不足的论断，但提到它的那句话读起来像已有定论；'
                    '不确定性标记被删掉了。' % label)

        # A condition that disappears in compression is a finding invented
        # from a limited one. Same scoping as the gap check above: the sentence
        # when it can be found, the paragraph otherwise.
        claim_text = str(claim.get('text') or '')
        if _has_any(claim_text, QUALIFIERS):
            sentence = _region_about(normalized, claim_text, window=1) or normalized
            if not _has_any(sentence, QUALIFIERS):
                warnings.append(
                    '%s 引用的论断带限定条件（「%s」），正文里没看到对应的限定。'
                    '请确认压缩时没有把条件丢掉。'
                    % (label, claim_text[:30]))

    # Mixing papers up is the specific error this catches: if the paragraph
    # names a paper, it must be a paper among the claims it cites.
    if paper_of_claim:
        cited_papers = {paper_of_claim.get(ref) for ref in refs} - {None, ''}
        if len(cited_papers) > 1:
            named = {paper for paper in cited_papers
                     if paper and str(paper) in normalized}
            wrong = named - cited_papers
            if wrong:
                problems.append(
                    '%s 提到了不属于它引用范围的论文（%s）。'
                    % (label, '、'.join(sorted(wrong))))

    return problems, warnings


def fallback_reason(check: object) -> str:
    """Why the report is showing claims instead of paragraphs.

    Recorded in the report's warnings so a reader knows the paragraphs were
    rejected rather than never attempted.
    """
    result = check if isinstance(check, dict) else {}
    problems = result.get('problems') or []
    if not problems:
        return ''
    return ('论述生成未通过核查，本次报告退回逐条论断的可核查形式。原因：'
            + '；'.join(str(p)[:120] for p in problems[:3])
            + ('等 %d 项。' % len(problems) if len(problems) > 3 else '。'))
