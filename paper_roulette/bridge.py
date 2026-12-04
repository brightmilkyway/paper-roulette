"""Bridge Lab: a workspace for cross-disciplinary transfer hypotheses.

The existing cross-disciplinary draw finds distant papers. What it does not
produce is the thing that would actually be worth having: a statement of the
form "the method from A might work on B, because ...". That statement has to
be checkable, recordable, and refutable without disappearing when it turns
out to be wrong.

So the MVP is deliberately manual. The user writes the hypothesis and points
at both sides' papers; the tool keeps the record, holds the mapping verdicts
and their transformations, and can send the hypothesis into a batch review
where the existing synthesis machinery tries to check it.

The method comes from three places, all named in docs/ADR-006.md:

- Gentner (1983), structure-mapping: a transfer rests on a correspondence of
  relations, not on a similarity of attributes. "Both fields have a notion of
  memory" is not a transfer.
- Eigi-Watkin & Koskinen (2023), reasoning by analogy: the transfer has to be
  an argument, not an assertion.
- Star & Griesemer (1989), boundary objects: the artefact is meant to be
  edited over time, which is why a refuted hypothesis is kept rather than
  deleted.
"""
from __future__ import annotations

import re

#: The five verdicts a mapping may take. "已发现反例" is a verdict, not a
#: failure: a bridge that has been refuted is a result.
MAPPING_VERDICTS = (
    'structural_correspondence',   # 结构对应
    'functional_analogy',          # 功能类比
    'surface_only',                # 表面相似但不可直接迁移
    'insufficient_evidence',       # 缺少证据
    'counterexample_found',        # 已发现反例，不建议迁移
)

VERDICT_LABELS = {
    'structural_correspondence': '结构对应',
    'functional_analogy': '功能类比',
    'surface_only': '表面相似但不可直接迁移',
    'insufficient_evidence': '缺少证据',
    'counterexample_found': '已发现反例，不建议迁移',
}

#: What happened to the structure when it crossed over. The verdict says
#: whether a correspondence holds; the transformation says what the crossing
#: cost.
MAPPING_TRANSFORMATIONS = (
    'unchanged',               # 保持不变
    'concept_substituted',     # 概念替换
    'scale_shifted',           # 尺度转换
    'relations_added_or_removed',  # 增加或删除关系
    'needs_redefinition',      # 需要重新定义
    'not_transferable',        # 无法迁移
)

TRANSFORMATION_LABELS = {
    'unchanged': '保持不变',
    'concept_substituted': '概念替换',
    'scale_shifted': '尺度转换',
    'relations_added_or_removed': '增加或删除关系',
    'needs_redefinition': '需要重新定义',
    'not_transferable': '无法迁移',
}

#: A bridge's own status. "refuted" is a normal outcome, not an error.
BRIDGE_STATUSES = ('pending', 'supported', 'refuted')
STATUS_LABELS = {'pending': '待验证', 'supported': '已验证', 'refuted': '已否定'}

#: The structural slots a source domain is flattened into before mapping.
STRUCTURAL_SLOTS = (
    'input',        # 输入
    'agent',        # 主体
    'process',      # 处理过程
    'state',        # 中间状态
    'constraint',   # 约束
    'output',       # 输出
    'feedback',     # 反馈
)

SLOT_LABELS = {
    'input': '输入', 'agent': '主体', 'process': '处理过程', 'state': '中间状态',
    'constraint': '约束', 'output': '输出', 'feedback': '反馈',
}

KEY = re.compile(r'^[A-Z0-9]{8}$')


class BridgeError(Exception):
    def __init__(self, message: str, code: str = 'bridge_error'):
        self.message = str(message)
        self.code = code
        super().__init__(self.message)


def validate_bridge(payload: dict) -> dict:
    """Check a bridge before it is stored.

    The constraints that matter: both sides need papers, the status has to be
    one of the three, and every mapping needs both a verdict and a
    transformation — because "these correspond" without saying what the
    correspondence cost is exactly the vague thing this tool exists to avoid.
    """
    if not isinstance(payload, dict):
        raise BridgeError('跨界线索必须是对象。', 'invalid_payload')
    title = str(payload.get('title') or '').strip()
    hypothesis = str(payload.get('hypothesis') or '').strip()
    if not title:
        raise BridgeError('跨界线索需要一个标题。', 'missing_title')
    if not hypothesis:
        raise BridgeError('跨界线索需要一个假设陈述：A 的什么方法，也许可以用在 B 的什么问题上，因为……', 'missing_hypothesis')

    source_keys = [str(k) for k in (payload.get('source_keys') or []) if isinstance(k, str) and KEY.fullmatch(k)]
    target_keys = [str(k) for k in (payload.get('target_keys') or []) if isinstance(k, str) and KEY.fullmatch(k)]
    if not source_keys:
        raise BridgeError('至少要指认一篇源领域的文献。', 'missing_source')
    if not target_keys:
        raise BridgeError('至少要指认一篇目标领域的文献。', 'missing_target')

    status = str(payload.get('status') or 'pending')
    if status not in BRIDGE_STATUSES:
        raise BridgeError('状态只能是：待验证 / 已验证 / 已否定。', 'invalid_status')

    mappings = []
    for raw in payload.get('mappings') or []:
        if not isinstance(raw, dict):
            continue
        verdict = str(raw.get('verdict') or '')
        if verdict not in MAPPING_VERDICTS:
            raise BridgeError('映射判定必须是五档之一。', 'invalid_verdict')
        transformation = str(raw.get('transformation') or '')
        if transformation not in MAPPING_TRANSFORMATIONS:
            raise BridgeError('每条映射都要写明变换类型。', 'invalid_transformation')
        mappings.append({
            'source_slot': str(raw.get('source_slot') or '')[:80],
            'target_slot': str(raw.get('target_slot') or '')[:80],
            'verdict': verdict,
            'transformation': transformation,
            'rationale': str(raw.get('rationale') or '')[:2000],
            'source_key': str(raw.get('source_key') or '')[:8],
            'target_key': str(raw.get('target_key') or '')[:8],
            'source_quote': str(raw.get('source_quote') or '')[:600],
            'target_quote': str(raw.get('target_quote') or '')[:600],
        })

    return {
        'id': str(payload.get('id') or '')[:64],
        'title': title[:300],
        'hypothesis': hypothesis[:4000],
        'source_domain': str(payload.get('source_domain') or '')[:300],
        'target_domain': str(payload.get('target_domain') or '')[:300],
        'source_keys': source_keys[:40],
        'target_keys': target_keys[:40],
        'mappings': mappings[:40],
        'status': status,
        'notes': str(payload.get('notes') or '')[:4000],
    }


def review_question(bridge: dict) -> str:
    """Turn a bridge into the question a batch review would ask.

    The review's existing machinery is good at one thing: putting several
    papers side by side and reporting what they do and do not support. That is
    what a bridge hypothesis needs checked against.
    """
    parts = ['检验下面这个跨学科迁移假设是否成立，并指出反例或不可比之处。',
             '假设：' + str(bridge.get('hypothesis') or '')]
    source_domain = str(bridge.get('source_domain') or '').strip()
    target_domain = str(bridge.get('target_domain') or '').strip()
    if source_domain or target_domain:
        parts.append('源领域：%s；目标领域：%s。' % (source_domain or '未指明', target_domain or '未指明'))
    for mapping in bridge.get('mappings') or []:
        if not isinstance(mapping, dict):
            continue
        label = VERDICT_LABELS.get(mapping.get('verdict'), mapping.get('verdict'))
        transform = TRANSFORMATION_LABELS.get(mapping.get('transformation'), mapping.get('transformation'))
        parts.append('待检验的对应：%s → %s（既有判定：%s；变换：%s）'
                     % (mapping.get('source_slot') or '?', mapping.get('target_slot') or '?',
                        label, transform))
    parts.append('请明确回答：这个假设在什么条件下成立、在什么条件下不成立；'
                 '若证据不足请直说，不要用听起来合理的推测代替。')
    return ' '.join(parts)


def bridge_summary(bridge: dict) -> dict:
    """A compact view for listings: what it is, where it stands, what it needs."""
    mappings = bridge.get('mappings') or []
    verdicts = {}
    for mapping in mappings:
        if isinstance(mapping, dict):
            verdict = mapping.get('verdict')
            if verdict:
                verdicts[verdict] = verdicts.get(verdict, 0) + 1
    return {
        'id': bridge.get('id'),
        'title': bridge.get('title'),
        'hypothesis': bridge.get('hypothesis'),
        'source_domain': bridge.get('source_domain'),
        'target_domain': bridge.get('target_domain'),
        'status': bridge.get('status'),
        'status_label': STATUS_LABELS.get(bridge.get('status'), bridge.get('status')),
        'source_count': len(bridge.get('source_keys') or []),
        'target_count': len(bridge.get('target_keys') or []),
        'mapping_count': len(mappings),
        'verdicts': verdicts,
        'has_counterexample': bool(verdicts.get('counterexample_found')),
    }
