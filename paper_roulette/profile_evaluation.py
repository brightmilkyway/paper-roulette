"""Judging a paper by the standards of its own kind of research.

The tool already reads a paper differently depending on what kind of research it
is. It judged them the same way: one set of questions applied to every paper, so
a philosophical argument and a randomised trial were held to the same
instrument. The AGRA proposal's §18 asks for evaluation to match the research
type, and this module is that.

Two rules from the proposal are load-bearing and are enforced here:

* **No across-profile total score.** These dimensions answer different
  questions. Adding them into one number means judging an argument by a
  procedure's standards, and the resulting figure looks comparable while being
  meaningless. So there is no ``score`` field anywhere in this module, and a
  test asserts the vocabulary never grows one.
* **An evaluation tool records why it applies.** RoB 2 was built for randomised
  trials, GRADE for a body of evidence, CERQual for a synthesis of qualitative
  studies. Applied outside that, the tool's conclusion has no interpretation —
  so each use must state the object it judged and why that object falls inside
  the tool's scope. Outside the scope the honest value is ``not_applicable``
  with a reason, not silence.

The dimensions and their criteria are written for this project. What a
"conceptually clear" or "textually grounded" judgement consists of is stated
here as an operational test rather than borrowed from an existing rubric; see
docs/compliance-remediation.md for why that distinction is kept.
"""
from __future__ import annotations

#: Every evaluation dimension: key -> name, the question it answers, and the
#: test a reader applies. A dimension with no criterion is not usable — the
#: reviewer would have nothing to check against.
DIMENSIONS: dict[str, dict[str, str]] = {
    # Empirical.
    'design_quality': {
        'name': '设计质量',
        'question': '这个设计能回答它要回答的问题吗？',
        'criterion': '设计与研究问题的匹配程度：对照或比较结构是否真的排除了它声称排除的解释。',
    },
    'measurement_validity': {
        'name': '测量效度',
        'question': '构念变成的变量还测的是那个构念吗？',
        'criterion': '变量与构念之间的对应关系是否被交代，而不只是给出一个量表名。',
    },
    'robustness': {
        'name': '稳健性',
        'question': '结论在主结果之外还站得住吗？',
        'criterion': '作者是否报告了敏感性、替代设定或子样本检验，以及结论是否随设定变化。',
    },
    'bias_risk': {
        'name': '偏差风险',
        'question': '哪些环节可能系统性地偏向某一结论？',
        'criterion': '选择、测量、报告环节的已知偏倚来源，逐个判断作者是否处理。',
    },
    # Qualitative.
    'process_transparency': {
        'name': '过程透明度',
        'question': '别人能顺着交代重走一遍分析吗？',
        'criterion': '抽样、收集、编码到主题的链条是否写清，还是只有结果。',
    },
    'reflexivity': {
        'name': '反身性',
        'question': '研究者位置对材料与解释的影响被考虑了吗？',
        'criterion': '作者是否交代自己与场域的关系，以及这一关系如何影响其收集与判断。',
    },
    'evidence_sufficiency': {
        'name': '证据充分性',
        'question': '结论有足够材料撑着吗？',
        'criterion': '每个主题下是否有可核对的材料引用，而不是一句概括。',
    },
    'interpretive_credibility': {
        'name': '解释可信度',
        'question': '换一个人看同一批材料，会得出这个解释吗？',
        'criterion': '作者是否给出让替代解释失去吸引力的理由，而不只是断言。',
    },
    # Theoretical.
    'conceptual_clarity': {
        'name': '概念清晰度',
        'question': '核心概念被界定到能用的程度了吗？',
        'criterion': '概念有定义、有区分、有边界；不依赖读者自行补足。',
    },
    'theoretical_consistency': {
        'name': '理论一致性',
        'question': '这套说法内部自相矛盾吗？',
        'criterion': '命题之间、命题与前提之间是否互相冲突。',
    },
    'inferential_validity': {
        'name': '推论有效性',
        'question': '从前提能推出这些结论吗？',
        'criterion': '每一步推论是否显式，中间是否有跳过或偷换。',
    },
    'scope_adequacy': {
        'name': '适用范围',
        'question': '它宣称管多宽，这个宽度有依据吗？',
        'criterion': '成立条件被写明，且没有超出前提能支撑的范围。',
    },
    # Philosophical.
    'premise_reasonableness': {
        'name': '前提合理性',
        'question': '前提本身站得住吗？',
        'criterion': '前提是被论证的、被承认的，还是当作理所当然的。',
    },
    'logical_coherence': {
        'name': '逻辑连贯性',
        'question': '推理形式成立吗？',
        'criterion': '论证结构是否有效；有无以结论当前提、歧义滑动。',
    },
    'counterexample_handling': {
        'name': '反例处理',
        'question': '反例被认真对待了吗？',
        'criterion': '作者是否预见反例、是否回应，还是回避或轻描淡写。',
    },
    'normative_justification': {
        'name': '规范论证的辩护程度',
        'question': '「应当」是从哪里来的？',
        'criterion': '规范性主张的来源被交代（原则、后果、程序），不只是断言。',
    },
    # Interpretive.
    'textual_grounding': {
        'name': '文本依据',
        'question': '解释落在文本的哪些具体地方？',
        'criterion': '关键判断有可核对的引文与位置，而不是整体印象。',
    },
    'contextual_adequacy': {
        'name': '语境充分性',
        'question': '语境引入得够，还是够得过头？',
        'criterion': '语境与解释需要相匹配：该给的历史与文类信息给了，不堆无关背景。',
    },
    'interpretive_coherence': {
        'name': '解释连贯性',
        'question': '这个读法能统一处理材料中的难点吗？',
        'criterion': '解释覆盖全文而非局部；对不合的材料有交代。',
    },
    'alternative_readings': {
        'name': '对替代解释的处理',
        'question': '别的读法被考虑过吗？',
        'criterion': '作者是否列出并回应竞争性解释，而不是只呈现自己的。',
    },
    # Historical.
    'source_reliability': {
        'name': '史料可靠性',
        'question': '这批材料本身可信到什么程度？',
        'criterion': '每类史料的性质、生成情境与可靠性被判断，而非一律当事实用。',
    },
    'source_criticism': {
        'name': '来源批判',
        'question': '材料的来路查清了吗？',
        'criterion': '真伪、流传、存佚、后人改动是否被处理。',
    },
    'historical_contextualisation': {
        'name': '历史语境',
        'question': '语境是当时的，还是后来的？',
        'criterion': '避免以后见之明解释；语境依据来自材料本身。',
    },
    'causal_support': {
        'name': '因果解释的证据支持',
        'question': '因果判断有证据，还是只剩时间先后？',
        'criterion': '因果主张有材料支持，并区分了相关、先后与因果。',
    },
    # Review.
    'search_transparency': {
        'name': '检索透明度',
        'question': '别人能重跑这次检索吗？',
        'criterion': '来源、检索式与日期被交代（叙述性综述不声明检索方式不构成缺陷，但须据其类型判断）。',
    },
    'inclusion_standards': {
        'name': '纳入标准',
        'question': '什么进来、什么出去，标准清楚吗？',
        'criterion': '纳排标准与执行方式被写明；纳入的边界与结论范围一致。',
    },
    'synthesis_fit': {
        'name': '综合方法与问题的匹配',
        'question': '这个综合方式适合这批材料吗？',
        'criterion': '分析与综合程序对应材料的性质（异质程度、定量或定性）。',
    },
    # Methods / resources.
    'method_effectiveness': {
        'name': '方法有效性',
        'question': '它真的解决它要解决的问题吗？',
        'criterion': '方法针对目标任务的成效有证据，而不只是设计意图。',
    },
    'validation_quality': {
        'name': '验证质量',
        'question': '验证方式是硬的还是软的？',
        'criterion': '对照基线是否合理、指标是否相关、评价者是否独立。',
    },
    'reproducibility': {
        'name': '可复现性',
        'question': '别人能重做出来吗？',
        'criterion': '代码、数据、参数与环境的可得程度，以及是否真的可用。',
    },
    'applicability_boundary': {
        'name': '适用边界',
        'question': '它被测到哪里为止？',
        'criterion': '已测范围与适用范围被区分；未测的东西没有被默认成立。',
    },
}

#: Which dimensions each profile is judged on. Keyed the same way as
#: `document_profile.PROFILES`.
PROFILE_DIMENSIONS: dict[str, tuple[str, ...]] = {
    'empirical': ('design_quality', 'measurement_validity', 'robustness', 'bias_risk'),
    'qualitative_mixed': ('process_transparency', 'reflexivity', 'evidence_sufficiency',
                          'interpretive_credibility'),
    'theoretical_conceptual': ('conceptual_clarity', 'theoretical_consistency',
                               'inferential_validity', 'scope_adequacy'),
    'philosophical_normative': ('premise_reasonableness', 'logical_coherence',
                                'counterexample_handling', 'normative_justification'),
    'interpretive_humanities': ('textual_grounding', 'contextual_adequacy',
                                'interpretive_coherence', 'alternative_readings'),
    'historical_archival': ('source_reliability', 'source_criticism',
                            'historical_contextualisation', 'causal_support'),
    'literature_review_synthesis': ('search_transparency', 'inclusion_standards',
                                    'synthesis_fit'),
    'methods_models_resources': ('method_effectiveness', 'validation_quality',
                                 'reproducibility', 'applicability_boundary'),
}

#: Extra dimensions a review type adds to the three every review is judged on.
#: A meta-analysis without a heterogeneity judgement is a different thing from
#: one with it, and the review type is what decides which applies.
REVIEW_TYPE_DIMENSIONS: dict[str, tuple[str, ...]] = {
    'meta-analysis': ('heterogeneity_handling', 'publication_bias'),
    'systematic': ('risk_of_bias',),
    'qualitative_evidence_synthesis': ('synthesis_confidence',),
    'realist': ('mechanism_consistency',),
}

DIMENSIONS.update({
    'heterogeneity_handling': {
        'name': '异质性的处理',
        'question': '各项研究之间的差异被处理了吗？',
        'criterion': '异质性的大小与来源是否报告，模型选择是否与之一致。',
    },
    'publication_bias': {
        'name': '发表偏倚',
        'question': '偏倚被检验了吗？',
        'criterion': '是否有针对性的检验（漏斗图、失效安全数等）及对其局限的说明。',
    },
    'risk_of_bias': {
        'name': '纳入研究的偏倚风险',
        'question': '纳入的研究各自有多可信？',
        'criterion': '偏倚风险评估是否按声明的工具执行，结果是否进入综合。',
    },
    'synthesis_confidence': {
        'name': '综合结论的置信度',
        'question': '这个综合结论有多稳？',
        'criterion': '是否对综合结论本身做了置信度评估并按条件记录。',
    },
    'mechanism_consistency': {
        'name': '机制解释的一致性',
        'question': '机制解释和材料对得上吗？',
        'criterion': '机制—情境—结果的配置有材料支持，而不是事后拼接。',
    },
})

#: Evaluation tools that may only be used where they were built to be used.
#: Each records what it applies to and what disqualifies it; a use outside the
#: scope must be recorded as `not_applicable` with the reason.
PLUGIN_TOOLS: dict[str, dict[str, str]] = {
    'rob2': {
        'name': 'RoB 2',
        'applies_to': '随机对照试验的偏倚风险评估',
        'out_of_scope': '非随机设计不适用',
    },
    'grade': {
        'name': 'GRADE',
        'applies_to': '证据体（一组研究）的分级',
        'out_of_scope': '单篇非干预性研究不适用',
    },
    'cerqual': {
        'name': 'CERQual',
        'applies_to': '定性证据综合中对综合结论的置信度评估',
        'out_of_scope': '单篇定性研究不适用',
    },
}

#: The four components the batch stage already uses for its confidence
#: self-assessment. Kept named here so the usage is recorded rather than
#: implicit in a prompt string.
CERQUAL_COMPONENTS: tuple[str, ...] = (
    'methodological_limitations', 'coherence', 'adequacy_of_data', 'relevance',
)

CERQUAL_COMPONENT_LABELS: dict[str, str] = {
    'methodological_limitations': '方法学限制',
    'coherence': '一致性',
    'adequacy_of_data': '数据充分性',
    'relevance': '相关性',
}

#: The verdicts an evaluation of one dimension can reach. There is no numeric
#: value: a score would invite summing dimensions that answer different
#: questions.
VERDICTS: dict[str, str] = {
    'adequate': '这一维度上站得住',
    'partial': '部分成立，作者处理了一部分',
    'weak': '这一维度上偏弱',
    'not_assessable': '材料不足以判断这一维度',
    'not_applicable': '这一维度对该研究类型不适用',
}


def dimensions_for(profile: object, review_type: object = None) -> list[str]:
    """The dimensions a paper is judged on.

    An unknown profile gets no dimensions rather than a default set: judging an
    unclassified paper by another tradition's criteria is the error this module
    exists to avoid. The report says the evaluation was skipped.
    """
    names = list(PROFILE_DIMENSIONS.get(str(profile or ''), ()))
    if str(profile or '') == 'literature_review_synthesis':
        kind = str(review_type or '').strip().lower().replace(' ', '-')
        for extra in REVIEW_TYPE_DIMENSIONS.get(kind, ()):
            if extra not in names:
                names.append(extra)
    return [name for name in names if name in DIMENSIONS]


def dimension(key: object) -> dict:
    """One dimension's specification, or an empty dict."""
    return dict(DIMENSIONS.get(str(key or '')) or {})


def tool_applies(tool: object, *, is_randomised_trial: bool = False,
                 is_evidence_body: bool = False,
                 is_qualitative_synthesis: bool = False) -> bool:
    """Whether a plugin tool may be used for this object.

    Stated as explicit facts about the object rather than guessed from the
    profile, because the tools' scope is about the object judged, not about the
    paper's discipline: a qualitative paper can contain a meta-analysis.
    """
    name = str(tool or '')
    if name == 'rob2':
        return is_randomised_trial
    if name == 'grade':
        return is_evidence_body
    if name == 'cerqual':
        return is_qualitative_synthesis
    return False


def plugin_record(tool: object, *, judged: str, applies: bool, reason: str = '') -> dict:
    """The record a tool use must leave behind.

    Always returned, including when the tool does not apply — the record of
    "considered and not applicable" is what keeps a criterion from silently
    disappearing from a report.
    """
    spec = PLUGIN_TOOLS.get(str(tool or ''), {})
    return {
        'tool': str(tool or ''),
        'name': spec.get('name', str(tool or '')),
        'applies_to': spec.get('applies_to', ''),
        'judged': str(judged or ''),
        'status': 'applicable' if applies else 'not_applicable',
        'reason': str(reason or ('' if applies else spec.get('out_of_scope', ''))),
    }


def verdict(entry: object) -> str:
    """Normalise a verdict, defaulting to "could not assess" rather than good.

    An unrecognised verdict must not become `adequate`: a typo would then read
    as a pass.
    """
    value = str(entry or '').strip().lower()
    return value if value in VERDICTS else 'not_assessable'


def prompt_lines(profile: object, review_type: object = None) -> list[str]:
    """The dimensions as prompt lines, each with the test to apply."""
    lines: list[str] = []
    for key in dimensions_for(profile, review_type):
        spec = DIMENSIONS[key]
        lines.append('%s（%s）：%s' % (key, spec['name'], spec['question']))
        lines.append('   判据：%s' % spec['criterion'])
    return lines


def describe(profile: object, review_type: object = None) -> dict:
    """What a profile is judged on, for display or a test."""
    return {'profile': str(profile or ''),
            'dimensions': [{'key': key, 'name': DIMENSIONS[key]['name']}
                           for key in dimensions_for(profile, review_type)]}


def has_no_total_score() -> bool:
    """A guard for the rule that matters most, asserted by a test.

    Kept as a function so the intent survives a refactor of the dictionaries:
    if someone adds a `score` or `weight` field to a dimension, this is what
    notices.
    """
    forbidden = ('score', 'grade', 'weight', 'overall', 'total', 'rank')
    for spec in list(DIMENSIONS.values()) + list(PLUGIN_TOOLS.values()):
        if any(word in spec for word in forbidden):
            return False
    return True
