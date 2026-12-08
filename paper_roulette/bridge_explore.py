"""The model's suggestions, and the check on them.

ADR-011 §5 is a hard constraint, not a suggestion: every suggestion the
model makes carries an evidence status, and a suggestion that claims
evidence but cannot show a quotation is downgraded. This is the same
rule as ADR-005's verbatim verification — the model's word for where the
support is has to be checked against the text.

So the model proposes, and this module decides what the proposal is
worth. The kinds of contact are the ones the ADR lists: a structural
similarity, a transfer of a mechanism, a transfer of a method, a change
of scale, a conflict of concepts, and a reverse transfer — the negative
analogy, which is the one that keeps a proposal honest.

The evidence statuses and the verdicts are kept apart. The verdict says
whether the transfer holds; the evidence status says why anyone should
believe that. Mixing them would make "we have not checked" look like
"we checked and it does not hold".
"""
from __future__ import annotations

import json
import re

#: The kinds of contact the ADR asks for.
SUGGESTION_KINDS = {
    'structural_similarity': '结构相似',
    'mechanism_transfer': '机制迁移',
    'method_transfer': '方法迁移',
    'scale_shift': '尺度转换',
    'concept_conflict': '概念冲突',
    'reverse_transfer': '反向迁移（负面类比）',
}

#: How much support a suggestion rests on.
EVIDENCE_STATUSES = {
    'evidence_backed': '有原文证据',
    'partially_supported': '部分支持',
    'analogy': '目前主要是结构类比',
    'speculative': '尚待验证的构想',
    'challenged': '已发现反例或重要限制',
}

#: Whether the transfer holds.
VERDICTS = {
    'supported': '结构对应',
    'functional_analogy': '功能类比',
    'surface_only': '表面相似但不可直接迁移',
    'insufficient_evidence': '缺少证据',
    'counterexample_found': '已发现反例，不建议迁移',
}

#: The transformation the mapping records (ADR-006's set, reused).
TRANSFORMATIONS = {
    'unchanged': '保持不变',
    'concept_substituted': '概念替换',
    'scale_shifted': '尺度转换',
    'relations_added_or_removed': '增加或删除关系',
    'needs_redefinition': '需要重新定义',
    'not_transferable': '无法迁移',
}

#: The node types an exploration graph holds.
NODE_TYPES = {
    'paper': '论文',
    'theory': '理论',
    'concept': '概念',
    'method': '方法',
    'question': '研究问题',
    'corpus': '研究集合',
    'hypothesis': '假设',
}

#: How two nodes are related.
EDGE_TYPES = {
    'similar': '相似',
    'contains': '包含',
    'supports': '支持',
    'conflicts': '冲突',
    'transfers': '迁移',
    'transforms': '转化',
    'causal': '因果机制关联',
    'unverified': '尚待验证的联系',
}

PROMPT_VERSION = 'bridge-suggestions-v1'

_SYSTEM = """你在帮一位研究者找「两种东西之间可能存在的联系」。

材料是两份：源领域与目标领域。请给出若干条**可能的联系**，每条一种类型。

类型只有这六种，必须从中选择：
- structural_similarity：结构相似（组成要素或关系结构可以对应）
- mechanism_transfer：机制迁移（某个起作用的机制可以用在另一个问题上）
- method_transfer：方法迁移（某个方法可以用在另一个问题上）
- scale_shift：尺度转换（同一个东西在不同尺度上出现，可以互相印证）
- concept_conflict：概念冲突（两边对同一个词的理解不一致，或结论相反）
- reverse_transfer：反向迁移（表面相似但其实不能迁移，或类比会误导）

要求：
1. 每条联系必须说清**为什么**成立——是哪个结构对应、哪个机制、哪个方法。不要只说「它们很像」。
2. 每条必须给出**证据状态**：
   - evidence_backed：材料里有直接支持它的句子，必须逐字引用
   - partially_supported：部分支持，也必须逐字引用
   - analogy：目前主要是结构类比，没有直接证据
   - speculative：尚待验证的构想
   - challenged：材料里有反例或重要限制，必须逐字引用反例
3. 每条给出**迁移中发生了什么**（unchanged / concept_substituted / scale_shifted / relations_added_or_removed / needs_redefinition / not_transferable）。
4. 每条给出**判定**（supported / functional_analogy / surface_only / insufficient_evidence / counterexample_found）——这说的是「这个迁移成不成立」。
5. 不要凑数。材料不支持的，就标成 speculative 或 analogy。宁可少给几条，不要给看起来完整但没有依据的。
6. 用中文。引用原文时不要改写。"""

_TASK = """材料：

{source_block}

{target_block}

请给出 {count} 条可能的联系。"""


def build_prompt(source_material: list, target_material: list, count: int = 5) -> dict:
    """The prompt and the data that goes with it.

    The material is given as blocks of text with their source marked, so a
    quotation in the answer can be checked against it.
    """
    return {
        'system': _SYSTEM,
        'task': _TASK.format(
            source_block=_block('源领域', source_material),
            target_block=_block('目标领域', target_material),
            count=max(1, min(int(count or 5), 12))),
        'data': {
            # The analyzer builds one request from the task and the data,
            # so the wording that constrains the answer travels with the
            # material.
            'system': _SYSTEM,
            # Which question this is, told by the data rather than by the
            # wording: changing how a prompt reads must not change what it
            # is.
            'question_kind': 'explore',
            'source': [str(item.get('title') or '') for item in source_material],
            'target': [str(item.get('title') or '') for item in target_material],
        },
    }


def _block(label: str, material: list) -> str:
    if not material:
        return '%s材料：（空）' % label
    lines = []
    for item in material:
        title = str(item.get('title') or '（无标题）')
        excerpt = str(item.get('excerpt') or '').strip()
        lines.append('【%s】%s' % (title, excerpt[:1200]))
    return '%s材料：\n%s' % (label, '\n'.join(lines))


def normalize(payload: dict, source_text: str = '', target_text: str = '') -> list:
    """The model's answer, checked and downgraded where it has to be.

    A suggestion that claims evidence has to quote something. The quote is
    looked for in the material it was given; if it is not there, the claim
    is downgraded. This is the same rule as the reports' verbatim
    verification, and it is what stops "evidence_backed" from being a
    decoration.
    """
    raw = payload.get('suggestions') if isinstance(payload, dict) else None
    if not isinstance(raw, list):
        raw = payload.get('data', {}).get('suggestions') if isinstance(payload, dict) else None
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        kind = str(item.get('kind') or '').strip()
        if kind not in SUGGESTION_KINDS:
            continue
        status = str(item.get('evidence_status') or '').strip()
        if status not in EVIDENCE_STATUSES:
            status = 'speculative'
        verdict = str(item.get('verdict') or '').strip()
        if verdict not in VERDICTS:
            verdict = 'insufficient_evidence'
        transformation = str(item.get('transformation') or '').strip()
        if transformation not in TRANSFORMATIONS:
            transformation = 'needs_redefinition'
        quotes = _quotes(item)
        status, notes = _check_evidence(status, quotes, source_text, target_text)
        out.append({
            'kind': kind,
            'title': str(item.get('title') or '').strip()[:600],
            'detail': str(item.get('detail') or '').strip()[:8000],
            'evidence_status': status,
            'transformation': transformation,
            'verdict': verdict,
            'quotes': quotes,
            'source_refs': [str(x) for x in (item.get('source_refs') or [])][:40],
            'target_refs': [str(x) for x in (item.get('target_refs') or [])][:40],
            'notes': notes,
        })
    return out


def _any_in_material(quotes, material_text) -> bool:
    """Whether any of the quotations is in the material.

    Whitespace is squeezed on both sides: the material arrives with line
    breaks in it and the model does not always keep them, and a quotation
    that differs only in its line breaks is the same quotation.
    """
    haystack = re.sub(r'\s+', '', material_text or '')
    if not haystack:
        return False
    for quote in quotes:
        needle = re.sub(r'\s+', '', quote)
        if len(needle) >= 6 and needle in haystack:
            return True
    return False


def _quotes(item: dict) -> list:
    raw = item.get('quotes')
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    return [str(q).strip() for q in raw if str(q).strip()][:12]


def _check_evidence(status: str, quotes: list, source_text: str, target_text: str):
    """Downgrade a claim of evidence that cannot be shown.

    The statuses that claim support are `evidence_backed`,
    `partially_supported` and `challenged` — the last one claims a
    counterexample, which is a quotation too. A status that claims no
    evidence is left alone: there is nothing to check.
    """
    if status not in ('evidence_backed', 'partially_supported', 'challenged'):
        return status, ''
    if not quotes:
        return ('analogy' if status == 'evidence_backed' else 'speculative',
                '声称有原文支持，但没给出引文，已降级。')
    haystack = (source_text + '\n' + target_text)
    found = [q for q in quotes if _in_text(q, haystack)]
    if not found:
        return ('analogy' if status == 'evidence_backed' else 'speculative',
                '给出的引文在材料里找不到，已降级。')
    missing = [q for q in quotes if q not in found]
    if missing and status == 'evidence_backed':
        return 'partially_supported', '部分引文在材料里找不到，已从「有原文证据」降为「部分支持」。'
    if status == 'challenged':
        return status, ''
    return status, ''


def _in_text(quote: str, haystack: str) -> bool:
    """A quotation counts if it is in the material.

    Whitespace is squeezed on both sides: the material arrives with line
    breaks in it and the model does not always keep them, and a quotation
    that differs only in its line breaks is the same quotation.
    """
    needle = re.sub(r'\s+', '', quote)
    if len(needle) < 6:
        return False
    return needle in re.sub(r'\s+', '', haystack)


def parse_response(payload) -> dict:
    """The model's answer, whether it came as a string or as a dict."""
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, str):
        try:
            return json.loads(payload)
        except ValueError:
            return {}
    return {}


def summarize(suggestions: list) -> dict:
    """How the suggestions are distributed, for the panel's header."""
    counts = {}
    for item in suggestions or []:
        kind = str(item.get('kind') or '')
        counts[kind] = counts.get(kind, 0) + 1
    return {
        'by_kind': counts,
        'by_status': _count_by(suggestions, 'evidence_status'),
        'by_verdict': _count_by(suggestions, 'verdict'),
        'total': len(suggestions or []),
    }


def _count_by(suggestions: list, field: str) -> dict:
    counts = {}
    for item in suggestions or []:
        value = str(item.get(field) or '')
        counts[value] = counts.get(value, 0) + 1
    return counts


#: The questions a follow-up may ask. They are the ones that come up when
#: a reader looks at a suggestion and wants to know more before deciding
#: whether it is worth keeping.
FOLLOWUP_QUESTIONS = {
    'what_would_break_it': '什么情况下这条联系不成立？',
    'which_paper_needed': '要检验它，需要读哪一篇？',
    'how_different': '它和别的联系有什么不同？',
    'what_it_assumes': '它假定了什么？',
    'narrower_version': '有没有更弱但仍然成立的版本？',
}


def build_followup_prompt(suggestion, material, question_key):
    """The prompt for a question asked about one suggestion."""
    key = question_key if question_key in FOLLOWUP_QUESTIONS else 'what_would_break_it'
    question = FOLLOWUP_QUESTIONS[key]
    return {
        'system': _SYSTEM_FOLLOWUP,
        'task': """对方提出了一条跨领域的联系，要问它一个问题。

这条联系：
- 类型：%s
- 标题：%s
- 内容：%s
- 证据状态：%s
- 判定：%s

要问的问题：**%s**

材料：

%s

请据材料回答这个问题。要求：
1. **每一条断言都要逐字引用材料里的句子**，并标明是哪一篇的。找不到引文就不要断言。
2. 如果材料不足以回答，就说「材料不足以回答」，并说清缺的是什么。**不要为了给答案而编。**
3. 回答用中文。引用原文不要改写。""" % (
            SUGGESTION_KINDS.get(str(suggestion.get('kind') or ''), '联系'),
            str(suggestion.get('title') or '')[:300],
            str(suggestion.get('detail') or '')[:2000],
            EVIDENCE_STATUSES.get(str(suggestion.get('evidence_status') or ''), '未知'),
            VERDICTS.get(str(suggestion.get('verdict') or ''), '未知'),
            question, _block('材料', material)),
        'data': {
            'system': _SYSTEM_FOLLOWUP,
            'question_kind': 'followup',
            'question': question,
            'question_key': key,
            'suggestion': {
                'title': str(suggestion.get('title') or ''),
                'detail': str(suggestion.get('detail') or ''),
                'kind': str(suggestion.get('kind') or ''),
            },
            'material': [
                {'key': item.get('key', ''), 'title': item.get('title', ''),
                 'pages': item.get('pages', ''), 'text': str(item.get('text') or '')[:6000]}
                for item in material or []
            ],
        },
    }


_SYSTEM_FOLLOWUP = """你在回答关于**一条具体联系**的问题，不是提出新的联系。

对方已经看了一条联系，现在问一个关于它的问题。你的回答必须能被材料支持：
每一条断言都要逐字引用材料里的句子，并标明是哪一篇的。

材料不足以回答时，就直接说「材料不足以回答」，并说清缺的是什么。**回答不出来比编一个答案有用。**"""


def normalize_followup(payload, material_text='') -> dict:
    """The answer, checked the way the findings are checked."""
    raw = payload.get('answer') if isinstance(payload, dict) else None
    if isinstance(raw, list):
        parts = [str(item).strip() for item in raw if str(item).strip()]
        raw = '\n'.join(parts)
    answer = str(raw or '').strip()
    quotes = _quotes(payload) if isinstance(payload, dict) else []
    established = bool(quotes) and _any_in_material(quotes, material_text)
    return {
        'answer': answer[:8000],
        'quotes': quotes,
        'established': established,
        'sufficient': bool(answer) and established,
    }
