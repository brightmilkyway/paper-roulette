"""The Challenge stage: look for the reasons the transfer does not hold.

ADR-011's four stages are Spark, Explore, Develop and Challenge. Explore
proposes contacts; Challenge is the one that tries to break them. A
transfer that nobody tried to break is a hope, not a finding, and the
bridge lab's whole premise is that a negated hypothesis is kept rather
than quietly dropped.

So this stage is asked for the opposite of what Explore was asked for:

* a **counterexample** — a case where the transfer plainly fails;
* an **alternative explanation** — a reading of the same material that
  does not need the transfer;
* a **boundary** — the condition under which the transfer stops holding;
* a **weaker version** that would still be true.

And the evidence rule applies here harder than anywhere else. A
counterexample is a claim about the literature, so it has to quote
something: if the model says a case breaks the transfer and cannot show
the passage, the finding is downgraded to "not established" rather than
recorded as a counterexample.

The results are kept even when they refute the suggestion. That is the
point of the stage.
"""
from __future__ import annotations

import re

#: The quotation check lives in bridge_explore: the follow-up needs the
#: same rule — a claim about the literature needs a quotation that is in
#: the material — and two copies of a rule is two rules.
from .bridge_explore import _any_in_material

#: What the stage can come back with.
CHALLENGE_KINDS = {
    'counterexample': '反例',
    'alternative_explanation': '替代解释',
    'boundary': '适用边界',
    'weaker_version': '更弱但仍成立的版本',
}

#: How the challenge turned out.
CHALLENGE_OUTCOMES = {
    'refuted': '迁移不成立',
    'narrowed': '迁移成立，但比原先窄',
    'holds': '迁移仍成立',
    'untested': '无法判断（材料不足）',
}

PROMPT_VERSION = 'bridge-challenge-v1'

_SYSTEM = """你在帮一位研究者**检验**一条跨领域的迁移假设。

这条假设是：某个领域 A 的方法或机制，也许可以用到领域 B 的某个问题上。

你的任务不是找支持它的理由，而是**尽可能把它推翻**。请诚实地找：

1. counterexample（反例）：材料里有没有一个具体情形，这个迁移在它上面 plainly 不成立？
2. alternative_explanation（替代解释）：同样的现象，有没有一个不需要这个迁移的解释？
3. boundary（适用边界）：在什么条件下这个迁移会失效？（对象、尺度、测量、样本、学科惯例）
4. weaker_version（更弱但仍成立的版本）：有没有一个更小、更谨慎的说法，是材料支持的？

要求：
1. **每一条都必须逐字引用材料里的句子**，并标明是哪一篇的。找不到引文的发现不要写——写「无法判断（材料不足）」比编一个发现有用。
2. 反例尤其要具体。「在某些情况下不适用」不是反例；「X 论文里的 Y 情形，用 A 的方法会得到 Z，但 B 的实际情况是 W」才是。
3. 迁移「成立但更窄」是完全好的结果，不要为了让假设成立而粉饰，也不要为了推翻它而勉强。**材料不支持任何一侧时，就写「无法判断（材料不足）」。**
4. 用中文。引用原文不要改写。
5. 最后给一个总判：refuted（迁移不成立）/ narrowed（成立但比原先窄）/ holds（仍成立）/ untested（材料不足，无法判断）。"""

_TASK = """待检验的假设：

{hypothesis}

材料：

{material_block}

请给出 {count} 条检验结果，并给出总判。"""


def build_prompt(hypothesis, material, count=4):
    """The prompt and the data that goes with it.

    The material is given with its page numbers, because a
    counterexample is a claim about a particular passage and a claim
    without a place in the text is not checkable.
    """
    return {
        'system': _SYSTEM,
        'task': _TASK.format(hypothesis=str(hypothesis or '').strip()[:4000],
                              material_block=_block(material),
                              count=max(1, min(int(count or 4), 10))),
        'data': {
            'system': _SYSTEM,
            # Which question this is — see bridge_explore.
            'question_kind': 'challenge',
            'hypothesis': str(hypothesis or '').strip()[:4000],
            'material': [
                {'key': item.get('key', ''), 'title': item.get('title', ''),
                 'pages': item.get('pages', ''), 'text': str(item.get('text') or '')[:6000]}
                for item in material or []
            ],
        },
    }


def _block(material) -> str:
    if not material:
        return '（没有材料）'
    lines = []
    for item in material:
        pages = ('，第 %s 页' % item['pages']) if item.get('pages') else ''
        lines.append('【%s%s】\n%s' % (item.get('title') or '（无标题）', pages,
                                        str(item.get('text') or '')[:6000]))
    return '\n\n'.join(lines)


def normalize(payload, material_text='') -> dict:
    """The model's answer, checked.

    A finding that claims to be a counterexample has to quote the
    material. If it cannot, the finding is kept — it may still be a
    thought worth having — but it is marked as not established, so that
    the outcome does not rest on it.
    """
    raw = payload.get('findings') if isinstance(payload, dict) else None
    if not isinstance(raw, list):
        raw = payload.get('data', {}).get('findings') if isinstance(payload, dict) else None
    if not isinstance(raw, list):
        raw = []
    findings = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        kind = str(item.get('kind') or '').strip()
        if kind not in CHALLENGE_KINDS:
            continue
        quotes = _quotes(item)
        established = bool(quotes) and _any_in_material(quotes, material_text)
        if kind == 'counterexample' and not established:
            # The strongest claim has the strictest rule: a counterexample
            # without a passage is a suspicion, not a counterexample.
            kind = 'alternative_explanation'
        findings.append({
            'kind': kind,
            'title': str(item.get('title') or '').strip()[:600],
            'detail': str(item.get('detail') or '').strip()[:8000],
            'quotes': quotes,
            'established': established,
            'boundary': str(item.get('boundary') or '').strip()[:1000],
            'source_refs': [str(x) for x in (item.get('source_refs') or [])][:40],
        })
    outcome = str((payload.get('outcome') or '')).strip()
    if outcome not in CHALLENGE_OUTCOMES:
        # The outcome is the model's own verdict; when it says nothing
        # usable, the material decides.
        if not findings:
            outcome = 'untested'
        elif not any(f['established'] for f in findings):
            outcome = 'untested'
        else:
            outcome = 'narrowed'
    return {'findings': findings, 'outcome': outcome,
            'summary': str((payload.get('summary') or '')).strip()[:4000]}


def _quotes(item) -> list:
    raw = item.get('quotes')
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    return [str(q).strip() for q in raw if str(q).strip()][:12]
def summarize(result) -> dict:
    """How the challenge turned out, for the panel's header."""
    findings = (result or {}).get('findings') or []
    counts = {}
    for finding in findings:
        kind = str(finding.get('kind') or '')
        counts[kind] = counts.get(kind, 0) + 1
    return {
        'by_kind': counts,
        'total': len(findings),
        'established': sum(1 for f in findings if f.get('established')),
        'outcome': str((result or {}).get('outcome') or ''),
    }
