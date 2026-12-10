"""Deciding how a report should argue, before any prose is written.

The problem this layer exists for
---------------------------------

The reports this tool produced were accurate and unreadable in a specific way:
they were lists of claims. Every claim was true, sourced and attributable, and
reading twenty of them told you less than reading four paragraphs would have.
Measured on a real cross-paper report: 58 claims, 32 of them using one
two-layer sentence template, four sections of exactly five claims each.

Two separate failures hid behind that. One was wording, which `prose_variety`
now catches and rewrites. The other is the one this module addresses: **a
report with no argument has nothing to organise its sentences by**, so each
sentence stands alone and the shape of the list becomes the shape of the
report. Fixing the wording of a list leaves a list.

So the order of work is inverted here. Instead of writing claims and then
tidying them, a plan is made first: what is this report arguing, in what order,
and what does each part have to accomplish for the next part to land. Only then
is prose written, against that plan.

What the plan is not
--------------------

It is not a section template. There is no fixed list of rhetorical categories
that every paper gets sorted into, because the whole failure mode being fixed
is material forced into a predetermined shape. The moves below are a
*starting vocabulary*, and a plan may introduce its own: `validate()` accepts
any move string as long as the beat explains its purpose in words.

It is also not shown to the reader. The plan is scaffolding. A reader sees
paragraphs; the plan explains to the tool why they are in that order.

Where the material comes from
-----------------------------

Nothing here invents structure. `discover_structure()` already reconstructs the
paper's own argument steps, and `argument_graph` already records which claims
support, qualify or contest which. The planner's job is to read those and
decide how to present them — not to produce new analysis, and not to re-derive
relations that are already recorded.

That constraint is why `beats[].claims` are **ids of claims that already
exist**. A plan cannot introduce a claim; if it needs one that is not there,
the analysis was incomplete and the honest response is to report less, not to
write something plausible.
"""
from __future__ import annotations

import re

#: Schema version for the plan structure itself. Bumped when a field's meaning
#: changes, not when a field is added.
PLAN_VERSION = 1

#: Moves a beat can perform. Deliberately short and open: these are the ones
#: that showed up in real reports, not a taxonomy to sort papers into.
#:
#: `validate()` does not require a move from this list. A plan may name its own,
#: because the failure being fixed is material forced into a fixed set of
#: rhetorical categories. What it does require is that the beat says in words
#: what it is for.
MOVES: dict[str, str] = {
    'frame': '交代这篇（些）论文面对什么问题，以及为什么值得问',
    'reconstruct': '重建作者的论证步骤，让读者跟得上',
    'establish': '说明作者建立了什么概念或框架',
    'justify': '说明作者凭什么这样设计研究',
    'evidence': '呈现证据，以及它支撑到什么程度',
    'interpret': '解释结果意味着什么',
    'qualify': '界定结论的适用边界',
    'contrast': '并置不同研究，说明差异在哪一层',
    'synthesise': '把多条线索汇成一个判断',
    'contest': '指出论文内部或论文之间的张力',
    'concede': '承认证据不足或解释不通的地方',
}

#: Relations between consecutive beats. Used to check that the plan advances
#: rather than restarts: a plan whose every step is `also` is a list.
TRANSITIONS: dict[str, str] = {
    'then': '接着往下推',
    'because': '因为上一步，所以这一步',
    'however': '上一步成立，但这里有反向情况',
    'therefore': '由此得出',
    'concretely': '上一步是概括，这一步给具体',
    'concedes': '退一步承认，再继续',
    'returns': '回到前面提出的问题',
}

#: A plan with more beats than this is usually filling a template rather than
#: following an argument. Not a hard error: `validate()` warns, and the
#: discourse check in `prose_variety` reports it.
BUSY_PLAN = 10


def _text(value: object, limit: int = 400) -> str:
    return re.sub(r'\s+', ' ', str(value or '')).strip()[:limit]


def empty_plan() -> dict:
    """A plan with nothing decided. Every field present, so callers need no
    special case for a missing key."""
    return {
        'schema_version': PLAN_VERSION,
        'mode': '',            # 'single' or 'batch'
        'central_question': '',
        'thesis': '',
        'discourse_mode': '',  # what kind of argument this report makes
        'beats': [],
        'uncertainties': [],
        'limitations': [],
        'warnings': [],
    }


def validate(plan: object, claim_ids: object = None) -> dict:
    """Check a plan before any prose is written against it.

    Returns ``{'ok', 'problems', 'warnings'}``. Problems stop the plan; warnings
    are recorded and the plan proceeds.

    The checks are about whether the plan *can* be written from, not whether it
    is good. Whether the resulting report reads well is a question for the
    reader and for the comparison in Phase 4; no score here pretends to answer
    it.
    """
    result: dict = {'ok': True, 'problems': [], 'warnings': []}
    if not isinstance(plan, dict):
        result['ok'] = False
        result['problems'].append('计划不是一个对象。')
        return result

    beats = plan.get('beats')
    if not isinstance(beats, list) or not beats:
        result['ok'] = False
        result['problems'].append('计划里没有任何论述单元（beats）。')
        return result

    known = set(claim_ids) if claim_ids is not None else None
    seen_claims: dict[str, int] = {}
    seen_ids: set[str] = set()

    for index, beat in enumerate(beats, 1):
        label = '第 %d 段' % index
        if not isinstance(beat, dict):
            result['ok'] = False
            result['problems'].append('%s 不是一个对象。' % label)
            continue

        beat_id = _text(beat.get('id'), 40)
        if not beat_id:
            result['ok'] = False
            result['problems'].append('%s 没有 id。' % label)
        elif beat_id in seen_ids:
            result['ok'] = False
            result['problems'].append('%s 的 id「%s」重复。' % (label, beat_id))
        else:
            seen_ids.add(beat_id)

        # The purpose is the point of the plan. A beat without one is a heading.
        if not _text(beat.get('purpose'), 300):
            result['ok'] = False
            result['problems'].append(
                '%s 没有说明这一段要完成什么论述任务（purpose 为空）。'
                '没有 purpose 的段落只是标题。' % label)

        claims = beat.get('claims')
        if not isinstance(claims, list) or not claims:
            result['ok'] = False
            result['problems'].append('%s 没有引用任何论断（claims 为空）。' % label)
            continue

        for claim_id in claims:
            key = _text(claim_id, 80)
            if not key:
                continue
            seen_claims[key] = seen_claims.get(key, 0) + 1
            # A plan may only use claims that exist. Inventing one here would
            # be inventing analysis, which this layer must not do.
            if known is not None and key not in known:
                result['ok'] = False
                result['problems'].append(
                    '%s 引用了不存在的论断「%s」。计划不能引入新的论断。'
                    % (label, key))

    # Reusing a claim across beats is allowed — one finding can serve two
    # arguments — but repeating it as if it were new is padding.
    repeated = {key: count for key, count in seen_claims.items() if count > 2}
    if repeated:
        result['warnings'].append(
            '有论断被三段以上重复使用（%s），注意不要为了凑段落而反复堆砌。'
            % '、'.join('%s ×%d' % (key, count)
                       for key, count in list(repeated.items())[:4]))

    if len(beats) > BUSY_PLAN:
        result['warnings'].append(
            '计划有 %d 段，超过 %d 段时通常是在套模板而不是跟随论证。'
            '请检查每段是否真的必要。' % (len(beats), BUSY_PLAN))

    # A plan that never advances is a list wearing paragraph clothes.
    transitions = [_text(beat.get('after'), 24) for beat in beats[1:]
                   if isinstance(beat, dict)]
    if len(beats) > 3 and transitions:
        distinct = {value for value in transitions if value}
        if len(distinct) <= 1:
            result['warnings'].append(
                '段间关系只有 %s 一种，读起来会像并列罗列而不是推进。'
                % (distinct.pop() if distinct else '未说明'))

    if not _text(plan.get('central_question'), 300):
        result['warnings'].append(
            '没有写明这份报告的中心问题；读者会不知道这些段落为什么放在一起。')

    return result


def salvage(plan: object, claim_ids: object = None) -> dict:
    """Drop the beats that cannot be written from, keep the rest.

    `validate()` answers "is this plan usable as a whole". That is the right
    question for a single paper, where a broken beat usually means the plan
    itself is confused. It is the wrong question for the *response* to a broken
    plan: discarding every beat turns one bad reference into no report at all,
    and the reader gets the claim list — the exact outcome this layer exists to
    prevent.

    Measured 2026-12-10 on a three-paper synthesis: one beat cited a claim id
    that did not exist, the entire plan was dropped, and a report that had a
    workable plan for six of its seven beats was published as a flat claim list.

    So the repairs here are the ones that do not require writing new analysis:

    * a beat citing an unknown claim loses that reference; if nothing is left,
      the beat goes;
    * a beat with no purpose goes, because a paragraph with no job is a heading;
    * a beat with no claims left goes;
    * duplicate ids are renamed rather than dropped — the beat is still usable.

    A plan where nothing survives comes back with no beats, which the callers
    already treat as "no narrative available". The removals are reported in
    `warnings` so a salvaged plan is never mistaken for a clean one.
    """
    source = dict(plan) if isinstance(plan, dict) else empty_plan()
    beats = source.get('beats')
    if not isinstance(beats, list):
        source['beats'] = []
        source['warnings'] = list(source.get('warnings') or []) + ['计划里没有可用的论述单元。']
        return source

    known = set(claim_ids) if claim_ids is not None else None
    kept: list[dict] = []
    dropped_claims = 0
    dropped_beats = 0
    seen_ids: set[str] = set()

    for index, beat in enumerate(beats, 1):
        if not isinstance(beat, dict):
            dropped_beats += 1
            continue
        repair = dict(beat)
        if not _text(repair.get('purpose'), 300):
            dropped_beats += 1
            continue

        refs = []
        for ref in repair.get('claims') or []:
            key = _text(ref, 80)
            if not key:
                continue
            if known is not None and key not in known:
                dropped_claims += 1
                continue
            refs.append(key)
        if not refs:
            dropped_beats += 1
            continue
        repair['claims'] = refs

        beat_id = _text(repair.get('id'), 40) or 'b%d' % index
        if beat_id in seen_ids:
            beat_id = '%s_%d' % (beat_id, index)
        seen_ids.add(beat_id)
        repair['id'] = beat_id
        kept.append(repair)

    source['beats'] = kept
    warnings = list(source.get('warnings') or [])
    if dropped_beats or dropped_claims:
        warnings.append(
            '论述规划有 %d 段、%d 处论断引用无法使用，已略去后继续；'
            '略去的部分不在报告中出现。' % (dropped_beats, dropped_claims))
    if not kept:
        # Say why there is nothing, rather than returning an empty plan that
        # reads the same as a plan that was never attempted.
        warnings.append('论述规划没有任何可用的段落，本次按论断列表呈现。')
    source['warnings'] = warnings
    return source


def claim_ids_of(card: object) -> list[str]:
    """Every claim id in a report, in order.

    The report's claims carry no id of their own — they are positional. So an
    id is derived from the section index and the claim index, which is stable
    for a given report and needs no schema change to the analysis output.
    """
    out: list[str] = []
    for section_index, section in enumerate((card or {}).get('sections') or [], 1):
        if not isinstance(section, dict):
            continue
        for claim_index, claim in enumerate(section.get('claims') or [], 1):
            if isinstance(claim, dict):
                out.append('s%d.c%d' % (section_index, claim_index))
    return out


def claims_by_id(card: object) -> dict[str, dict]:
    """The claim table a plan's `claims` entries point into."""
    table: dict[str, dict] = {}
    for section_index, section in enumerate((card or {}).get('sections') or [], 1):
        if not isinstance(section, dict):
            continue
        for claim_index, claim in enumerate(section.get('claims') or [], 1):
            if isinstance(claim, dict):
                table['s%d.c%d' % (section_index, claim_index)] = claim
    return table


def structure_summary(card: object, limit: int = 12) -> list[dict]:
    """The paper's own argument steps, as the planner should read them.

    `discover_structure` already did this work. Passing it through rather than
    re-deriving it is the point: the report should follow the paper's argument,
    and the paper's argument is already recorded.
    """
    steps = []
    for step in ((card or {}).get('structure') or [])[:limit]:
        if not isinstance(step, dict):
            continue
        steps.append({'order': step.get('order'), 'name': _text(step.get('name'), 120),
                      'role': step.get('role'), 'does': _text(step.get('does'), 300),
                      'pages': step.get('pages') or []})
    return steps


def relations_summary(graph: object, limit: int = 24) -> list[dict]:
    """The argument graph's edges, as the planner should read them.

    These are what make a paragraph possible: two claims joined by `supports`
    belong in one paragraph with a because, and two joined by `contradicts`
    belong in one paragraph with a however.
    """
    out = []
    for edge in ((graph or {}).get('edges') or [])[:limit]:
        if not isinstance(edge, dict):
            continue
        out.append({'from': edge.get('from'), 'to': edge.get('to'),
                    'relation': edge.get('relation'),
                    'why': _text(edge.get('why'), 200)})
    return out


def render_plan(plan: object) -> str:
    """The plan as readable text, for the writer prompt and for inspection.

    Written as prose sentences rather than a field dump, because the writer
    reads it as instructions and a field dump reads as a form to fill.
    """
    source = plan if isinstance(plan, dict) else {}
    lines: list[str] = []
    question = _text(source.get('central_question'), 300)
    if question:
        lines.append('这份报告要回答的问题：%s' % question)
    thesis = _text(source.get('thesis'), 300)
    if thesis:
        lines.append('它要立住的判断：%s' % thesis)
    mode = _text(source.get('discourse_mode'), 120)
    if mode:
        lines.append('论述方式：%s' % mode)
    lines.append('')
    for index, beat in enumerate(source.get('beats') or [], 1):
        if not isinstance(beat, dict):
            continue
        after = _text(beat.get('after'), 24)
        move = _text(beat.get('move'), 24)
        purpose = _text(beat.get('purpose'), 300)
        ends = _text(beat.get('ends_with'), 200)
        head = '第 %d 段' % index
        if move:
            head += '（%s）' % move
        if after and index > 1:
            head += '，接在上一步之后：%s' % TRANSITIONS.get(after, after)
        lines.append(head + '：' + purpose)
        if ends:
            lines.append('    写完之后，论述应推进到：%s' % ends)
        refs = beat.get('claims') or []
        if refs:
            lines.append('    可用论断：%s' % '、'.join(str(r) for r in refs))
    return '\n'.join(lines)
