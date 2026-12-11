"""Prompts and local assembly for the narrative layer.

Kept apart from `analysis.py` so the planner and writer can be read on their
own. The prompts here are the ones that decide what the report *is*; keeping
them in a file that is only about that makes them easier to inspect and to
change without touching the analysis engine.
"""
from __future__ import annotations

import json

from . import narrative_plan

#: Planning a single paper.
#:
#: The instruction that matters is the last one. An earlier generation of
#: prompts in this project said 「每条必须同时写出两层」 and got 32 identical
#: sentences; the lesson was not that requirements are bad but that a
#: requirement for a *shape* produces a shape and a requirement for a *job*
#: produces prose. So this prompt asks what each paragraph has to accomplish and
#: says nothing about how it should read.
SINGLE_PLAN_TASK = (
    '你要为一份论文阅读报告做**论述规划**。现在还没有写任何正文，你要决定这份报告怎么讲。\n\n'
    '给你的是：这篇论文的论证步骤（由前一步从原文还原）、已经核实过的论断（带页码与引文）、'
    '论断之间的关系（支持/反驳/修正/阐释等）、以及这套判据下的评价结果。\n\n'
    '**先回答一个问题**：如果只能让读者记住一件事，这篇论文最值得记住的是什么？'
    '把它写成 central_question（读者要带着什么问题读下去）与 thesis（这篇论文给出的回答）。'
    '如果这篇论文没有单一论点（例如方法论文、综述），thesis 留空，并在 discourse_mode 里'
    '说明它实际是什么类型的论述。\n\n'
    '**然后决定段落**。每一段是一个论述单元，不是一个小节标题。规划时逐段回答：\n'
    '· purpose：这一段要完成什么论述任务？说清"这一段负责让读者明白 X"。\n'
    '· claims：这一段要用哪些论断？**只能从给你的论断 id 里选**，不能引入新论断。\n'
    '  注意 claims_not_citable 这个数：有这么多条论断因为没有通过逐字核验而不可引用，'
    '它们不在列表里。不要为它们留位置，也不要猜它们说了什么。\n'
    '· after：这一段与上一段是什么关系（then/because/however/therefore/concretely/'
    'concedes/returns，也可以自己定义并说明）。\n'
    '· ends_with：写完之后，论述推进到哪一步？下一段从哪接上？\n\n'
    '**重要约束**：\n'
    '① **论述顺序必须跟随这篇论文自己的论证**，不要套「背景—理论—方法—结果—局限」。'
    '理论性、人文、思辨类论文尤其如此：它们的推进方式可能与实证论文完全不同。\n'
    '② 论文的论证步骤（argument_steps）是主要依据。如果步骤之间有跳跃或循环，'
    '按论文实际的推进方式组织，不要替它理顺。\n'
    '③ **不要为了段数整齐而拆段**。有的论证一段说得完，有的需要三段。\n'
    '④ 论断之间已有的关系（relations）是段落内推进的依据：被支持的两条通常同段，'
    '相互抵触的通常同段但中间有转折。\n'
    '⑤ 评价结果（evaluation）里判为 partial 或不足的维度，应在某一段里被交代，'
    '但**不要单独成段罗列所有评价维度**——那会退化成填表。\n'
    '⑥ 不确定的地方写进 uncertainties，不要为了通顺而隐去。\n\n'
    '只返回 JSON：{"central_question":"…","thesis":"…","discourse_mode":"…",'
    '"beats":[{"id":"b1","purpose":"…","move":"…","claims":["s1.c1"],'
    '"after":"then","ends_with":"…"}],"uncertainties":["…"],"limitations":["…"]}')

#: Planning a cross-paper report.
BATCH_PLAN_TASK = (
    '你要为一份**跨文献比较报告**做论述规划。现在还没有写任何正文。\n\n'
    '给你的材料已经包含了前几步的判断：可比性结论（哪些篇目之间可比、哪些不可比）、'
    '本次由这批文献产生的比较维度、每一维上各篇的位置、以及冲突裁决'
    '（genuine_disagreement / different_perspectives / complementary / '
    'not_comparable / insufficient_evidence / undetermined）。\n\n'
    '**先决定这份报告要回答什么**。注意：四篇论文常常并不回答同一个问题，'
    '这时候正确的做法是把这个事实本身写成 central_question，而不是假装它们在同一战场上。'
    'thesis 写这份报告立住的判断；如果结论是"它们不可比"，thesis 就写这个。\n\n'
    '**然后决定论述方式**（discourse_mode）。可选的论述组织方式包括但不限于：'
    '理论演进（不同研究如何改变某个概念的定义）、竞争性解释（为什么对同一问题给出不同答案）、'
    '方法论比较（不同方法改变了什么观察对象）、证据汇合（不同角度支持同一判断）、'
    '适用边界（表面矛盾是否来自不同情境）、知识缺口（哪些问题仍无充分解释）。'
    '**这些不是分类体系**，你可以提出别的方式，也可以组合使用。\n\n'
    '**然后逐段规划**：purpose（这一段完成什么论述任务）、claims（用哪些论断 id）、'
    'after（与上段的关系）、ends_with（推进到哪）。\n'
    'claims 只能从给你的论断 id 里选。注意 claims_not_citable 这个数：'
    '有这么多条论断因为没有通过逐字核验而不可引用，它们不在列表里。'
    '不要为它们留位置，也不要猜它们说了什么。\n\n'
    '**重要约束**：\n'
    '① **不可比的篇目不得放在同一段里比较**。可比性结论是硬约束：'
    '被判 not_comparable 的配对只能出现在说明"为什么不可比"的段落里。\n'
    '② **不要退化成逐篇介绍**。判断方法：如果连续两段的 purpose 都是"介绍某篇"，'
    '说明规划错了——应该按问题或按维度组织，篇目在论述中出现。\n'
    '③ 裁决为 genuine_disagreement 的才是真分歧；different_perspectives 与 '
    'complementary 不是分歧，不要写成对立。\n'
    '④ insufficient_evidence 与 undetermined 要如实交代，不要用推测填满。\n'
    '⑤ 段间关系要有推进，不要每段都是 then。\n\n'
    '只返回 JSON：{"central_question":"…","thesis":"…","discourse_mode":"…",'
    '"beats":[{"id":"b1","purpose":"…","move":"…","claims":["…"],'
    '"after":"then","ends_with":"…"}],"uncertainties":["…"],"limitations":["…"]}')

#: Writing prose against a plan.
WRITE_TASK = (
    '按给定的论述规划写正文。\n\n'
    '**你的任务是写段落，不是列条目。**\n'
    '· 每一段是一个完整的论述，围绕规划里该段的 purpose 展开。\n'
    '· 一段里可以有多个论断，它们之间要有论证关系（因为、但是、所以、具体说），'
    '而不是并列堆叠。\n'
    '· 段落之间要有推进：下一段接住上一段留下的问题。\n'
    '· **段落长度跟着内容走**，不要每段一样长。\n'
    '· **不要每段都以论文名称或编号开头。**\n'
    '· **不要套「研究 A……研究 B……这意味着……」这种句式。**\n'
    '· **少用**「值得注意的是」「进一步而言」「这表明」「综上所述」这类连接词；'
    '该用的时候用，不要当标点用。\n\n'
    '**准确优先于流畅。** 以下必须做到：\n'
    '① 每段要标出它用了哪些论断（claim_refs），**只能用在规划里给该段分配的论断**。\n'
    '② 论断分三类：source（作者明确陈述，有原文引文）、inference（你的解释或推断）、'
    'uncertain（材料不足）。**不得把 inference 写成 source 的语气**，'
    '不得写"作者指出"来描述一条推断。\n'
    '③ 不得新增材料里没有的结论、数字、页码或文献。\n'
    '④ 不得把不同论文的发现混为一谈；归属必须对应正确的论文。\n'
    '⑤ 压缩时**不得删掉限定条件**（样本范围、适用条件、作者自陈的局限）。\n'
    '⑥ 不确定的地方保留不确定性，不要用推测把它写顺。**引用 uncertain 论断的那一句'
    '（或紧邻的一句）必须看得出还没定论**，用「尚不清楚」「未见」「待核」「不足以」'
    '「并不等于」「应回原文核对」这类说法。把不确定的内容写成已有定论，这一段会被整体退回。\n\n'
    '只返回 JSON：{"paragraphs":[{"beat":"b1","text":"……",'
    '"claim_refs":["s1.c1","s1.c2"]}]}')

#: When the discourse check fires, ask for a different organisation — not
#: different words. Rewording a list leaves a list.
REPLAN_TASK = (
    '这份报告的段落规划有问题，需要重新规划，不是重写文字。\n\n'
    '问题在于：{problem}\n\n'
    '请重新决定论述怎么组织。注意：\n'
    '· 如果问题是"连续逐篇介绍"，改为按问题、按维度或按争议组织，篇目在论述中出现而不是轮流当主角。\n'
    '· 如果问题是"每段都在做同一件事"，检查是不是把同一个修辞动作重复了；'
    '论述应该有推进，不是把同一件事说几遍。\n'
    '· 如果问题是"段落太整齐"，回到材料本身：有的论证需要长段，有的只需要两句。\n'
    '· 仍然只能用给你的论断 id，不能引入新论断。\n\n'
    '只返回 JSON：{"central_question":"…","thesis":"…","discourse_mode":"…",'
    '"beats":[{"id":"b1","purpose":"…","move":"…","claims":["…"],'
    '"after":"then","ends_with":"…"}],"uncertainties":["…"],"limitations":["…"]}')


def plan_data_single(card: object, limit_claims: int | None = None,
                     budget: int | None = None) -> dict:
    """The material a single-paper planner reads.

    Everything here already exists in the analysis output. Nothing is
    re-derived: the argument steps come from `discover_structure`, the
    relations from `argument_graph`, the claims from the report itself.

    Only claims a paragraph can legally use are offered. A `source` claim with
    no verified quotation cannot be cited by prose — the verifier rejects it —
    so offering it would invite a plan that is guaranteed to fail. Measured on
    a real SEIR paper: one such claim (a figure-caption statement that could not
    be matched verbatim) was assigned to a beat, the whole rewrite was then
    rejected, and the reader got the claim list instead of the prose. The plan
    should not have had the option.

    Claims that cannot be cited are still counted and reported, so the planner
    knows material exists but is unavailable rather than believing the paper had
    less in it than it did.

    The claim cap and the text length are not constants. Measured 2026-12-11:
    a single paper produced 28–31 claims averaging 61–67 characters — under
    2,100 characters in total — so a cap of 60 claims and a 400-character
    limit never bound, and the planner genuinely saw everything. Making them
    follow the ceiling costs nothing here and stops them becoming the next
    hidden cap on a longer paper.
    """
    if limit_claims is None:
        limit_claims = 400
    if budget is None:
        budget = _plan_budget()
    card = card if isinstance(card, dict) else {}
    table = narrative_plan.claims_by_id(card)
    claims = []
    withheld = 0
    for claim_id, claim in table.items():
        evidence = [ev for ev in (claim.get('evidence') or [])
                    if isinstance(ev, dict) and ev.get('verified')]
        kind = claim.get('kind')
        # A source claim without a verified quote is not citable; an inference
        # or an uncertain claim is citable without one.
        if kind == 'source' and not evidence:
            withheld += 1
            continue
        if len(claims) >= limit_claims:
            continue
        claims.append({
            'id': claim_id,
            'kind': kind,
            'text': str(claim.get('text') or '')[:400],
            'has_verified_evidence': bool(evidence),
        })
    payload = {
        'title': str(card.get('title') or '')[:200],
        'kind': card.get('kind'),
        'coverage': card.get('coverage'),
        'argument_steps': narrative_plan.structure_summary(card),
        'relations': narrative_plan.relations_summary(card.get('argument_graph')),
        'claims': claims,
        'claims_not_citable': withheld,
        'evaluation': _evaluation_digest(card.get('evaluation')),
        'profile': _profile_digest(card.get('ledger')),
        'warnings': [str(w)[:160] for w in (card.get('warnings') or [])[:6]],
    }

    # Same shrink-until-it-fits shape as the batch payload, and the same reason
    # for having no fixed count: the character budget is what the request costs.
    # The text steps start longer here because a single paper's claims are short
    # (measured: 61–67 characters on average), so shortening them first would
    # discard wording while there was still room for all of them.
    for text_limit in (400, 320, 260, 200, 150, 110, 80, 60):
        for claim in payload['claims']:
            claim['text'] = claim['text'][:text_limit]
        if len(json.dumps(payload, ensure_ascii=False)) <= budget:
            break
        while payload['claims'] and len(json.dumps(payload, ensure_ascii=False)) > budget:
            payload['claims'] = payload['claims'][:-1]
    return payload


def plan_data_batch(cards: list, comparability: object, dimensions: list,
                    conflicts: object, budget: int | None = None) -> dict:
    """The material a cross-paper planner reads.

    Trimmed to a character budget, because the planner's request has a ceiling
    and a four-paper batch overran it: measured 2026-12-09, the payload was
    15,725 characters against a 16,000 limit shared with the system prompt and
    the task, so the request was refused outright and the report fell back to
    the claim list with no plan at all.

    The budget is derived from that ceiling rather than fixed, because the two
    are the same number seen from two sides. Measured 2026-12-11: with the
    budget hardcoded at 12,000 a four-paper batch was handed 24 of its 110
    claims, and the plan it produced covered 15% of the material — the paragraphs
    were short because the planner had been given almost nothing to plan with.
    A fixed budget under a configurable ceiling is the same defect as a fixed
    ceiling: raising the setting would have changed nothing here.

    Trimming order matters. The comparability judgement and the conflict
    verdicts are the *decisions* the planner reasons from, so they are kept in
    full; claims are shortened first, then dropped from the tail, because a
    plan needs some claims but does not need every one.

    There is deliberately no separate cap on the *number* of claims. There was
    one (80), and it would have become the next hidden ceiling: a budget large
    enough for 200 short claims would still have stopped at 80, so raising the
    setting would once again have bought nothing. The character budget is the
    single binding constraint, because characters are what the request costs.

    Measured 2026-12-11 on the four-paper scenario: the papers hold 110 claims,
    30 of which fail verbatim verification and are not citable, and the default
    ceiling now offers all 80 of the rest — up from 24 before this change.
    """
    if budget is None:
        # Leave room for the system prompt, the task and the JSON envelope. The
        # caller passes its resolved ceiling; the default matches the shipped
        # one so a caller that passes nothing behaves as before.
        budget = _plan_budget()

    papers = []
    for card in cards or []:
        if not isinstance(card, dict):
            continue
        keys = card.get('source_keys') or []
        key = str(keys[0]) if keys else ''
        profile = _profile_digest(card.get('ledger'))
        papers.append({
            'key': key,
            'title': str(card.get('title') or '')[:120],
            'kind': card.get('kind'),
            'profile': profile.get('profiles') or [],
            'argument_steps': [str(s.get('name'))[:80] for s in
                               narrative_plan.structure_summary(card, limit=5)],
        })

    # Claims are taken round-robin across papers, not paper by paper.
    #
    # Measured 2026-12-10 on a three-paper synthesis: filling the budget in card
    # order gave the first two papers 54 of 60 slots and left the third with 6 of
    # its 26 claims. The planner, unable to find anything usable for that paper,
    # invented a claim id for it, the plan failed validation, and the whole
    # report fell back to the claim list. A cross-paper plan needs *every* paper
    # represented, so the budget is spent in turns. Within a paper the order is
    # unchanged: a paper that runs out simply stops taking turns.
    # A `source` claim with no verified quotation cannot be cited by prose — the
    # verifier rejects it — so it is not offered. Measured 2026-12-10 on a
    # three-paper synthesis: the planner assigned three such claims to one beat,
    # and that paragraph was the one paragraph thrown away. The single-paper
    # planner already withheld these; the batch planner did not, so the batch
    # plan could be guaranteed to fail before it was written.
    #
    # They are counted per paper rather than silently dropped, so the planner
    # knows material exists but is unavailable instead of believing the paper had
    # less in it than it did.
    tables = []
    withheld: dict[str, int] = {}
    for card in cards or []:
        if not isinstance(card, dict):
            continue
        keys = card.get('source_keys') or []
        key = str(keys[0]) if keys else ''
        rows = []
        unavailable = 0
        for claim_id, claim in narrative_plan.claims_by_id(card).items():
            evidence = [ev for ev in (claim.get('evidence') or [])
                        if isinstance(ev, dict) and ev.get('verified')]
            if claim.get('kind') == 'source' and not evidence:
                unavailable += 1
                continue
            rows.append({
                'id': '%s:%s' % (key, claim_id),
                'paper': key,
                'kind': claim.get('kind'),
                'text': str(claim.get('text') or '')[:260],
                'has_verified_evidence': bool(evidence),
            })
        if unavailable:
            withheld[key] = unavailable
        tables.append(rows)

    claims: list[dict] = []
    for depth in range(max((len(rows) for rows in tables), default=0)):
        for rows in tables:
            if depth < len(rows):
                claims.append(rows[depth])

    payload = {
        'papers': papers,
        'claims': claims,
        'claims_not_citable': withheld,
        'comparability': _comparability_digest(comparability),
        'dimensions': [str(d)[:80] for d in (dimensions or [])[:8]],
        'conflicts': _conflicts_digest(conflicts),
    }

    # Shrink until it fits: first the claim texts, then the claim count.
    #
    # The keep values are upper bounds only. The character budget is the real
    # constraint, and each step keeps as many claims as that budget allows — a
    # fixed count here would be the hidden cap this function just removed.
    for text_limit in (260, 180, 120, 90, 70, 60):
        for claim in payload['claims']:
            claim['text'] = claim['text'][:text_limit]
        if len(json.dumps(payload, ensure_ascii=False)) <= budget:
            break
        # Still too long with the text shortened: drop claims from the tail,
        # preserving the round-robin order so every paper keeps a share.
        while payload['claims'] and len(json.dumps(payload, ensure_ascii=False)) > budget:
            payload['claims'] = payload['claims'][:-1]
    return payload


def _plan_budget(resolved=None) -> int:
    """How many characters a planner payload may occupy.

    Derived from the request ceiling rather than fixed, so raising the ceiling
    raises this too. The system prompt plus the longer of the two planner tasks
    plus an envelope allowance comes off the top; what is left is the payload's
    share.

    A ceiling of 0 means no ceiling, and then the payload is not trimmed at all —
    the same rule as everywhere else, so "remove the guard" does not leave one
    trim loop quietly still enforcing the old default.

    `resolved` lets a caller hand in the `Limits` object it already holds. That
    matters: resolving again from the settings would let this budget and the
    request guard disagree if the settings file changed mid-run.
    """
    from . import limits as limits_module
    if resolved is None:
        from . import analysis
        resolved = limits_module.from_settings(analysis.settings.value_of)
    ceiling = resolved.trimming_budget
    if ceiling >= limits_module.NO_CEILING:
        return limits_module.NO_CEILING
    from . import analysis
    overhead = len(analysis._SYSTEM) + max(len(BATCH_PLAN_TASK), len(SINGLE_PLAN_TASK)) + 400
    return max(2_000, ceiling - overhead)


def _evaluation_digest(evaluation: object) -> dict:
    """The evaluation, compressed to what a planner needs: which dimensions
    were judged thin, since those need explaining in the report."""
    source = evaluation if isinstance(evaluation, dict) else {}
    thin = []
    for dimension in source.get('dimensions') or []:
        if not isinstance(dimension, dict):
            continue
        verdict = str(dimension.get('verdict') or '')
        if verdict in ('partial', 'inadequate', 'not_reported'):
            thin.append({'name': str(dimension.get('name') or '')[:60],
                         'verdict': verdict,
                         'reason': str(dimension.get('reason') or '')[:200]})
    return {'profile': source.get('profile'), 'thin': thin[:6],
            'skipped': str(source.get('skipped') or '')[:160]}


def _profile_digest(ledger: object) -> dict:
    profile = ((ledger or {}).get('document_profile') or {}) \
        if isinstance(ledger, dict) else {}
    return {
        'profiles': [str((p or {}).get('profile') or '')
                     for p in (profile.get('research_profiles') or [])],
        'genres': [str((g or {}).get('label') or '')
                   for g in (profile.get('document_genres') or [])],
        'operations': [str((o or {}).get('label') or '')
                       for o in (profile.get('knowledge_operations') or [])],
    }


def _comparability_digest(comparability: object) -> dict:
    source = comparability if isinstance(comparability, dict) else {}
    return {
        'judged': source.get('judged'),
        'comparable': source.get('comparable'),
        'basis': str(source.get('basis') or '')[:600],
        'note': str(source.get('note') or '')[:400],
        'not_comparable': [
            {'a': pair.get('a'), 'b': pair.get('b'),
             'why': str(pair.get('why') or '')[:200]}
            for pair in (source.get('not_comparable') or [])[:10]
            if isinstance(pair, dict)],
    }


def _conflicts_digest(conflicts: object) -> dict:
    source = conflicts if isinstance(conflicts, dict) else {}
    out = {}
    for verdict, rows in source.items():
        if not rows:
            continue
        out[verdict] = [
            {'text': str((row or {}).get('text') or '')[:240],
             'pairs': (row or {}).get('pairs') or []}
            for row in list(rows)[:6] if isinstance(row, dict)]
    return out
