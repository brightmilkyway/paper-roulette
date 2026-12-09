"""Which fields a paper is read for, decided by what kind of paper it is.

The ledger used to choose its field set from one exclusive kind, and a field
that did not belong to that kind was simply **absent from the record**. That is
the same conflation the six-value status vocabulary exists to remove, one level
up: a philosophical paper has no sample size, and a reader looking at a paper
with no sample-size row cannot tell whether the tool judged it inapplicable,
forgot to ask, or failed to find it.

So this module does two things:

* **Decides the field set** for a profile — what this kind of research is
  actually read for.
* **Names the fields that do not apply**, so they can be recorded as
  ``not_applicable`` instead of vanishing. A philosophy paper reporting "sample
  size: not applicable to this kind of research" is informative; the same paper
  with no such row teaches the reader nothing and invites them to wonder.

The vocabularies here follow docs/schemas/research-profiles.md, which is this
project's own specification: the profile division and the field lists were
written for this tool, not taken from an existing classification. See
docs/compliance-remediation.md for why that matters.

A field name that no profile uses is a field nobody reads for, so the module
also answers "is this a real field" — an unknown name in a profile's list is a
typo that would otherwise silently extract nothing.
"""
from __future__ import annotations

#: Every field this tool can read for, with its Chinese label. The label is
#: what the reader sees, so it is written as the question the row answers.
FIELD_LABELS: dict[str, str] = {
    # Shared across profiles.
    'research_question': '研究问题',
    'hypotheses': '假设',
    'assumptions': '隐含假设',
    'limitations': '作者自陈局限',
    'findings': '主要发现',
    'theoretical_framework': '理论框架',
    'core_constructs': '核心构念',
    'argument_structure': '论证结构',
    'contribution': '贡献',
    'gaps': '研究缺口',
    # Empirical.
    'research_design': '研究设计',
    'sample_data': '样本或数据',
    'unit_of_analysis': '分析单位',
    'context': '研究情境',
    'data': '数据',
    'method': '方法',
    'analysis_method': '分析方法',
    'operationalization': '操作化',
    'results': '结果',
    'alternative_explanations': '替代解释',
    'validity_robustness': '效度与稳健性',
    'scope_limitations': '适用范围与限制',
    # Qualitative.
    'research_setting': '研究场域',
    'participants_cases': '参与者或个案',
    'sampling': '抽样策略',
    'data_collection': '资料收集方式',
    'coding_procedure': '编码或分析程序',
    'researcher_reflexivity': '研究者反身性',
    'themes_mechanisms': '主题与机制',
    'trustworthiness': '可信性的建立方式',
    'methodological_limitations': '方法层面的限制',
    # Theoretical.
    'problematization': '问题的由来',
    'core_concepts_definitions': '核心概念与定义',
    'theoretical_sources': '理论来源',
    'theory_synthesis_modification': '综合或修改了什么',
    'typology_model': '类型学或模型',
    'propositions': '命题与概念关系',
    'scope_conditions': '成立条件',
    'counterexamples_limitations': '反例与限制',
    # Philosophical.
    'philosophical_question': '哲学问题',
    'existing_positions': '既有立场',
    'basic_premises': '基本前提',
    'conceptual_distinctions': '概念区分',
    'normative_principles': '规范性原则',
    'thought_experiments': '思想实验',
    'counterexamples': '反例',
    'objections_rebuttals': '异议与回应',
    'argument_validity': '推理有效性',
    'scope_implications': '适用范围与后果',
    # Interpretive.
    'research_object_materials': '研究对象与材料',
    'close_reading': '细读落点',
    'formal_rhetorical_analysis': '形式与修辞分析',
    'historical_cultural_context': '历史与文化语境',
    'theoretical_perspective': '理论视角',
    'competing_interpretations': '竞争性解释',
    'interpretive_claims': '解释性主张',
    'textual_evidence': '文本依据',
    'contribution_limitations': '贡献与限度',
    # Historical.
    'historical_question': '历史问题',
    'sources_provenance': '史料与来源',
    'source_criticism': '史料来源批判',
    'chronology': '时间线',
    'historical_context': '历史语境',
    'continuity_discontinuity': '延续与断裂',
    'causal_explanation': '因果解释',
    'historiographical_debate': '史学争议中的位置',
    'alternative_narratives': '替代叙述',
    # Review.
    'review_type': '综述类型',
    'search_strategy': '检索来源与检索式',
    'inclusion_exclusion_criteria': '纳入与排除标准',
    'screening_process': '筛选流程',
    'analysis_unit': '分析单位',
    'quality_appraisal': '纳入研究的质量评价',
    'synthesis_method': '综合方法',
    'heterogeneity': '异质性的处理',
    'coverage_of_literature': '文献覆盖边界',
    'scope_and_inclusion': '范围与纳入标准',
    # Methods / models / resources.
    'problem_addressed': '要解决的问题',
    'design_principles': '设计原则',
    'system_architecture': '方法或系统结构',
    'implementation': '实现与产物',
    'validation': '验证方式',
    'benchmark': '基准与指标',
    'reproducibility': '可复现性',
    'applicability': '适用范围与已测边界',
    # Standards that belong only to some designs. Kept here so they can be
    # reported as `not_applicable` where they do not apply, rather than
    # silently missing from a paper that was never asked for them.
    'statistical_significance': '统计显著性',
    'power_analysis': '统计效力分析',
    'randomization_blinding': '随机化与盲法',
    'coding_reliability': '编码者间一致性',
    'experimental_design': '实验设计',
}

#: The fields each profile is read for. Order is the order they appear in the
#: report, so the shared fields come first and the profile's own follow.
PROFILE_FIELDS: dict[str, tuple[str, ...]] = {
    'empirical': (
        'research_question', 'hypotheses', 'research_design', 'sample_data',
        'operationalization', 'analysis_method', 'results',
        'alternative_explanations', 'validity_robustness', 'assumptions',
        'scope_limitations',
    ),
    'qualitative_mixed': (
        'research_question', 'research_setting', 'participants_cases', 'sampling',
        'data_collection', 'coding_procedure', 'researcher_reflexivity',
        'themes_mechanisms', 'trustworthiness', 'methodological_limitations',
    ),
    'theoretical_conceptual': (
        'research_question', 'problematization', 'core_concepts_definitions',
        'theoretical_sources', 'theory_synthesis_modification', 'typology_model',
        'propositions', 'assumptions', 'scope_conditions',
        'counterexamples_limitations',
    ),
    'philosophical_normative': (
        'philosophical_question', 'existing_positions', 'basic_premises',
        'conceptual_distinctions', 'normative_principles', 'thought_experiments',
        'counterexamples', 'objections_rebuttals', 'argument_validity',
        'scope_implications',
    ),
    'interpretive_humanities': (
        'research_question', 'research_object_materials', 'close_reading',
        'formal_rhetorical_analysis', 'historical_cultural_context',
        'theoretical_perspective', 'competing_interpretations',
        'interpretive_claims', 'textual_evidence', 'contribution_limitations',
    ),
    'historical_archival': (
        'historical_question', 'sources_provenance', 'source_criticism',
        'chronology', 'historical_context', 'continuity_discontinuity',
        'causal_explanation', 'historiographical_debate',
        'alternative_narratives', 'scope_limitations',
    ),
    'literature_review_synthesis': (
        'research_question', 'review_type', 'search_strategy',
        'inclusion_exclusion_criteria', 'screening_process', 'analysis_unit',
        'quality_appraisal', 'synthesis_method', 'heterogeneity',
        'coverage_of_literature', 'gaps',
    ),
    'methods_models_resources': (
        'research_question', 'problem_addressed', 'design_principles',
        'system_architecture', 'implementation', 'validation', 'benchmark',
        'reproducibility', 'applicability', 'limitations',
    ),
}

#: Fields a profile may be asked for that it does not read for, kept for the
#: profiles that used to carry them.

#: What a module adds on top of whichever profile is loaded. A module is not a
#: profile: it describes one layer of a paper's reasoning.
MODULE_FIELDS: dict[str, tuple[str, ...]] = {
    'formal': ('definitions', 'axioms', 'proofs', 'counterexamples'),
    'speculative': ('scenario_assumptions', 'possibility_space', 'normative_vision'),
}

#: Modules may add fields that no profile uses; those names still need labels.
FIELD_LABELS.update({
    'definitions': '定义',
    'axioms': '公理或形式前提',
    'proofs': '证明',
    'scenario_assumptions': '情景设定',
    'possibility_space': '可能性空间',
    'normative_vision': '规范性愿景',
    'negative_cases': '反例与负面个案',
})

#: The old field names and the profile field each becomes. Kept so a record
#: written under the exclusive kinds stays readable.
LEGACY_FIELD_MAP: dict[str, str] = {
    'unit_of_analysis': 'unit_of_analysis',
    'context': 'context',
    'data': 'sample_data',
    'method': 'analysis_method',
    'operationalization': 'operationalization',
    'scope_and_inclusion': 'inclusion_exclusion_criteria',
    'argument_structure': 'argument_structure',
    'findings': 'results',
}


def fields_for(profile: object, modules: object = None) -> list[str]:
    """The field set for a profile, plus whatever its modules add.

    An unknown profile falls back to a small shared set rather than to
    everything: reading a paper for forty fields it was never going to have
    produces forty empty rows, which is worse than a short honest list.
    """
    names = list(PROFILE_FIELDS.get(str(profile or ''), SHARED_FIELDS))
    for module in modules if isinstance(modules, (list, tuple)) else []:
        for name in MODULE_FIELDS.get(str(module), ()):
            if name not in names:
                names.append(name)
    return names


#: What an unclassified paper is read for: the fields every profile shares, so
#: an unclassified paper still gets a usable record.
SHARED_FIELDS: tuple[str, ...] = (
    'research_question', 'assumptions', 'findings', 'limitations',
)


#: Fields that encode a methodological standard rather than a piece of content.
#: They are only ever filled by a design that has them, and everywhere else the
#: honest answer is "not applicable to this kind of research".
#:
#: `experimental_design` is one of these rather than a universal: an empirical
#: paper may well have one, so it cannot be inapplicable to every profile.
STANDARD_FIELDS: tuple[str, ...] = (
    'statistical_significance',
    'power_analysis',
    'randomization_blinding',
    'coding_reliability',
    'experimental_design',
)

#: Fields a profile explicitly reads for even though they look like a standard
#: belonging to another design. Without this, a profile is told a standard it
#: does use does not apply to it — which is the mislabelling the whole
#: `not_applicable` value exists to avoid.
#:
#: `coding_reliability` is here for the qualitative profile on purpose: two
#: coders independently applying the same scheme, and the agreement between
#: them, is a real qualitative practice. Marking it inapplicable would have the
#: tool refuse to report a criterion the research is actually held to.
_STANDARDS_IN_USE: dict[str, tuple[str, ...]] = {
    'empirical': ('statistical_significance', 'experimental_design'),
    'qualitative_mixed': ('coding_reliability',),
    'literature_review_synthesis': ('coding_reliability',),
}


def inapplicable_for(profile: object, modules: object = None) -> list[str]:
    """Fields to record as ``not_applicable``.

    A field is inapplicable when it is a methodological standard and this
    profile does not read for it. The list is derived rather than written by
    hand per profile, so adding a profile cannot silently forget to say which
    standards do not apply to it.
    """
    name = str(profile or '')
    owned = set(fields_for(name, modules)) | set(_STANDARDS_IN_USE.get(name, ()))
    return [field for field in STANDARD_FIELDS if field not in owned]


def label(field: object) -> str:
    """Chinese label for a field, falling back to the field name."""
    name = str(field or '')
    return FIELD_LABELS.get(name, name)


def is_known(field: object) -> bool:
    """Whether any profile reads for this field.

    An unknown name in a field list is a typo. It would extract nothing and
    show up as another empty row, so it is dropped instead.
    """
    return str(field or '') in FIELD_LABELS


def unknown_in(names: object) -> list[str]:
    """The names in a list that no profile knows. Used by a test, mostly."""
    return [str(name) for name in (names if isinstance(names, (list, tuple)) else [])
            if not is_known(name)]


def module_of(field: object) -> str:
    """Which module a field comes from, or an empty string."""
    name = str(field or '')
    for module, names in MODULE_FIELDS.items():
        if name in names:
            return module
    return ''


def describe(profile: object) -> dict:
    """What a profile is read for, for display or for a test."""
    name = str(profile or '')
    return {'profile': name,
            'fields': fields_for(name),
            'inapplicable': inapplicable_for(name),
            'known': all(is_known(field) for field in fields_for(name))}
