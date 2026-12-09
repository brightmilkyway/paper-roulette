"""Extraction patterns for the profile fields.

``ledger.FIELD_TRIGGERS`` holds the patterns for the fields the exclusive kinds
used. The profile fields are the same idea at a finer grain, and most of them
have no pattern at all — which would make the profile routing look implemented
while every new field came back empty.

Two mechanisms here, and the distinction matters:

* ``ALIASES`` — a new field that asks the *same question* as an old one reuses
  its patterns. ``analysis_method`` and the old ``method`` both ask "how was
  this done", so they share. This is not a rename: both names stay, and the
  alias records that they are the same question.
* ``EXTRA_TRIGGERS`` — patterns for questions nothing asked before.

A field with no entry in either is a field the local extractor cannot fill. The
AI path can still fill it, and the honest status for the local path is
``not_found`` — which is what the ledger already reports. This module's job is
to keep the number of such fields small and visible, not to pretend they are
all covered: ``uncovered()`` names them, and a test asserts the list only
contains fields we know the local rules cannot reach.
"""
from __future__ import annotations

from . import profile_fields

#: New field -> the field whose patterns answer the same question.
ALIASES: dict[str, tuple[str, ...]] = {
    'analysis_method': ('method',),
    'results': ('findings',),
    'scope_limitations': ('limitations',),
    'methodological_limitations': ('limitations',),
    'contribution_limitations': ('limitations',),
    'counterexamples_limitations': ('limitations',),
    'inclusion_exclusion_criteria': ('scope_and_inclusion',),
    'search_strategy': ('scope_and_inclusion',),
    'screening_process': ('scope_and_inclusion',),
    'sample_data': ('data', 'context'),
    'participants_cases': ('context', 'data'),
    'research_setting': ('context',),
    'historical_context': ('context',),
    'historical_cultural_context': ('context',),
    'research_object_materials': ('data',),
    'sources_provenance': ('data',),
    'coverage_of_literature': ('scope_and_inclusion',),
    'analysis_unit': ('unit_of_analysis',),
    'coding_procedure': ('method', 'operationalization'),
    'data_collection': ('method', 'data'),
    'synthesis_method': ('method',),
    'system_architecture': ('method',),
    'implementation': ('method',),
    'design_principles': ('method',),
    'validation': ('method',),
    'research_design': ('method',),
    'core_concepts_definitions': ('core_constructs',),
    'conceptual_distinctions': ('core_constructs',),
    'theoretical_sources': ('theoretical_framework',),
    'theoretical_perspective': ('theoretical_framework',),
    'typology_model': ('core_constructs', 'theoretical_framework'),
    'problematization': ('research_question',),
    'philosophical_question': ('research_question',),
    'historical_question': ('research_question',),
    'problem_addressed': ('research_question',),
    'review_type': ('scope_and_inclusion',),
    'themes_mechanisms': ('findings',),
    'interpretive_claims': ('argument_structure', 'findings'),
    'propositions': ('argument_structure',),
    'causal_explanation': ('argument_structure',),
    'argument_validity': ('argument_structure',),
    'gaps': ('gaps',),
}

#: Patterns for questions the legacy fields never asked. Written in the same
#: style as the originals: English first because the corpus is mostly English,
#: with Chinese alternatives, and specific enough that a match means something.
EXTRA_TRIGGERS: dict[str, list[str]] = {
    'hypotheses': [
        r"\b(we|it) (hypothesi[sz]e|predict|expect)(d)? that\b",
        r"\b(h1|h2|hypothesis \d)\b",
        r"\bthe (main|first|second) hypothesis\b",
        r'\b假设\s*[一二三1-9]', r'研究假设',
    ],
    'research_design': [
        r"\b(we (conducted|ran|carried out)|this (study|experiment) (used|employed))\b[^.]{0,60}\b(experiment|survey|randomi[sz]ed|longitudinal|cross-sectional|within-subjects|between-subjects|case study|field (study|experiment)|quasi-experiment)\b",
        r"\b(experimental|control) (group|condition)\b",
        r"\b(pre-test|post-test|pre-test/post-test) design\b",
        r'研究设计', r'实验组', r'对照组',
    ],
    'participants_cases': [
        r"\b(participants|respondents|informants|interviewees) (were|are|numbered)\b",
        r"\bwe (recruited|interviewed|observed) \d",
        r"\b\d+ (participants|students|teachers|practitioners|informants|interviewees)\b",
        r'受访者', r'参与者',
    ],
    'sampling': [
        r"\b(purposive|theoretical|snowball|convenience|stratified|random) sampling\b",
        r"\bwe (sampled|recruited) [^.]{0,40}(using|by|through)\b",
        r'抽样', r'目的性抽样',
    ],
    'data_collection': [
        r"\b(semi-structured|in-depth|structured) interviews?\b",
        r"\b(focus groups?|field notes|participant observation|questionnaires?|diary stud(y|ies))\b",
        r"\bdata (were|was) (collected|gathered) (through|via|using|by)\b",
        r'访谈', r'问卷', r'参与观察', r'资料收集',
    ],
    'researcher_reflexivity': [
        r"\b(my|our|the researcher'?s?) (position|positionality|role|background|involvement)\b",
        r"\breflexivit(y|ies)\b",
        r"\bI (am|was) (a|an) [^.]{0,40}(insider|outsider|researcher|practitioner)\b",
        r'反身性', r'研究者位置',
    ],
    'trustworthiness': [
        r"\b(member check(ing)?|peer debriefing|audit trail|triangulat(ion|ed)|prolonged engagement)\b",
        r"\b(credibility|transferability|dependability|confirmability)\b",
        r'可信性', r'三角验证', r'成员核对',
    ],
    'close_reading': [
        r"\b(close reading|I (read|examine) the passage|the passage (reads|opens))\b",
        r"\b(the (novel|poem|text|film|play) (opens|begins|depicts|stages))\b",
        r'细读', r'文本细读',
    ],
    'formal_rhetorical_analysis': [
        r"\b(narrative (voice|structure|frame)|metaphor|metonymy|rhetoric|rhetorical|stanza|narrator)\b",
        r"\b(first-person|third-person) (narration|narrator)\b",
        r'修辞', r'叙事', r'隐喻',
    ],
    'competing_interpretations': [
        r"\b(others have (argued|read|claimed)|a competing (reading|interpretation)|critics have)\b",
        r"\b(against this reading|an alternative reading)\b",
        r'另有解读', r'竞争性解释',
    ],
    'source_criticism': [
        r"\b(the source|the manuscript|the archive) (is|was) (unreliable|biased|incomplete|problematic)\b",
        r"\b(paleograph|provenance|authenticit(y|ies)|forger(y|ies)|interpolat)\w*\b",
        r'史料', r'来源批判', r'真伪',
    ],
    'chronology': [
        r"\b(in \d{3,4}( (BCE?|CE))?|by the (early|late) \d{3,4}s)\b",
        r"\b(dating|dated to|chronolog(y|ical))\b",
        r'年代', r'时间线',
    ],
    'continuity_discontinuity': [
        r"\b(continuity|discontinuity|rupture|break with|persisted (through|into))\b",
        r"\b(shift(ed)? from .{0,40} to |remained (stable|unchanged))\b",
        r'延续', r'断裂',
    ],
    'alternative_narratives': [
        r"\b(a (different|rival|competing) (narrative|account|reading) (of|would)|one could (also )?(tell|read) this)\b",
        r"\b(against this account|an alternative (narrative|history))\b",
        r'另一种叙述', r'替代叙述',
    ],
    'historiographical_debate': [
        r"\b(historians have (debated|disagreed)|the debate (over|about)|historiograph)\w*\b",
        r"\b(one school of thought|revisionist|orthodox (view|reading))\b",
        r'史学', r'学界争议',
    ],
    'existing_positions': [
        r"\b(some (philosophers|theorists|authors) (have )?(argue|claim|hold)|it (is|has been) (argued|claimed|held) that)\b",
        r"\b(the (standard|orthodox|received) (view|position|account))\b",
        r'既有立场', r'通行看法',
    ],
    'basic_premises': [
        r"\b(I (shall )?(assume|take it)|we (must )?(assume|grant)|the argument (rests|depends) on)\b",
        r"\b(premise|premises)\b",
        r'前提', r'基本前提',
    ],
    'normative_principles': [
        r"\b(ought|should|must) (to )?\b[^.]{0,60}(because|insofar|by virtue)\b",
        r"\b(principle of|duty to|right to|obligation to)\b",
        r'应当', r'规范原则',
    ],
    'thought_experiments': [
        r"\b(imagine|suppose|consider) (that |a case|a situation|someone)\b",
        r"\b(thought experiment|counterfactual (case|scenario))\b",
        r'思想实验', r'设想',
    ],
    'counterexamples': [
        r"\b(a (possible )?counterexample|counterexample to|this (case|example) (shows|suggests) that .{0,40}(fails|is wrong))\b",
        r'反例',
    ],
    'objections_rebuttals': [
        r"\b(one might (object|argue|reply)|it (might|could) be (objected|argued)|the objection (that|is))\b",
        r"\b(in reply|I (respond|answer) (that|by)|this objection (fails|misses))\b",
        r'异议', r'反驳',
    ],
    'scope_implications': [
        r"\b(this (applies|holds) (only )?(to|for|when)|the (upshot|implication) (is|for))\b",
        r"\b(if (I|we) am right|should this (be|hold))\b",
        r'适用范围', r'后果',
    ],
    'counterexamples_limitations': [
        r"\b(a (possible )?counterexample|the (account|theory) (fails|struggles) (to|with))\b",
        r'反例', r'局限',
    ],
    'scope_conditions': [
        r"\b(this (holds|applies) (only )?(when|if|for)|under (the )?condition)\b",
        r"\b(scope conditions?|boundary conditions?)\b",
        r'成立条件', r'适用条件',
    ],
    'theory_synthesis_modification': [
        r"\b(we (synthesi[sz]e|integrate|combine|revise|extend|reconceptuali[sz]e))\b",
        r"\b(building on .{0,60}we (propose|develop|offer))\b",
        r'综合', r'修正',
    ],
    'propositions': [
        r"\b(proposition \d|p\d:|\bP\d\b)\b",
        r"\b(we (propose|advance|offer) (the following|a set of) propositions)\b",
        r'命题',
    ],
    'problem_addressed': [
        r"\b(existing (approaches|methods|systems) (cannot|fail to|struggle to)|a (key )?limitation of (current|existing))\b",
        r"\b(we (address|tackle|target) the problem)\b",
        r'现有方法', r'要解决的问题',
    ],
    'design_principles': [
        r"\b(the design (follows|is guided by|rests on)|design (principles|goals|requirements))\b",
        r"\b(guided by the principle|we designed .{0,40}(to|so that))\b",
        r'设计原则',
    ],
    'system_architecture': [
        r"\b(architecture|pipeline|module|component|the system (consists|comprises|takes))\b",
        r"\b(the (model|system) (has|contains) \d+ (layers|modules|components|stages))\b",
        r'架构', r'流水线', r'模块',
    ],
    'validation': [
        r"\b(we (validate|evaluate|test)(d)? (the|our) (method|system|model|approach))\b",
        r"\b(baseline|ablation|human evaluation|error analysis|held-out (set|data))\b",
        r'验证', r'基线', r'消融',
    ],
    'benchmark': [
        r"\b(benchmark|corpus|dataset) (of|with|containing) \d",
        r"\b(outperform(s|ed)?|achiev(es|ed) .{0,30}(f1|accuracy|bleu|precision|recall))\b",
        r'基准', r'指标',
    ],
    'reproducibility': [
        r"\b(code|data|model|implementation) (is|are|will be) (available|released|open[- ]sourced)\b",
        r"\b(we (release|publish|open[- ]source)|available at (https?|github))\b",
        r'开源', r'可复现', r'代码已',
    ],
    'applicability': [
        r"\b(applies to|generalises? to|extends to|in domains? (where|other than))\b",
        r"\b(we (only )?tested (on|with)|beyond the scope of this (work|paper))\b",
        r'适用范围', r'未测试',
    ],
    'alternative_explanations': [
        r"\b(an alternative explanation|one (possible )?explanation (is|might)|could (also )?be explained by)\b",
        r"\b(we cannot rule out|a rival (account|explanation))\b",
        r'替代解释', r'另一种解释',
    ],
    'validity_robustness': [
        r"\b(robustness (check|test)|sensitivity analysis|placebo test|falsification)\b",
        r"\b(results? (hold|are robust|remain) (when|under|across))\b",
        r'稳健性', r'敏感性分析',
    ],
    'statistical_significance': [
        r"\b(p\s*[<=>]\s*\.?\d|statistically significant(ly)?|confidence interval|\bCI\b|standard error|significance (test|level))\b",
        r"\b(t-test|chi-squared?|anova|regression|coefficient|odds ratio|effect size)\b",
        r'显著', r'置信区间',
    ],
    'power_analysis': [
        r"\b(power analysis|statistical power|(a priori|post hoc) power|sample size calculation)\b",
        r'统计效力', r'样本量计算',
    ],
    'randomization_blinding': [
        r"\b(random(ly|ised|ized) (assign|allocat)|blinded|double-blind|single-blind|placebo-controlled)\b",
        r'随机分配', r'双盲', r'盲法',
    ],
    'coding_reliability': [
        r"\b(inter-?coder|inter-?rater|cohen'?s kappa|krippendorff|percentage agreement)\b",
        r'编码者间', r'一致性系数',
    ],
    'experimental_design': [
        r"\b(experimental (design|condition|group)|control (group|condition)|treatment (group|condition)|randomi[sz]ed (controlled )?trial)\b",
        r'实验组', r'对照组', r'实验设计',
    ],
    'heterogeneity': [
        r"\b(heterogeneit(y|ies)|i2|tau2|random-effects|fixed-effects|subgroup analysis)\b",
        r"\b(publication bias|funnel plot|failsafe)\b",
        r'异质性', r'发表偏倚',
    ],
    'quality_appraisal': [
        r"\b(risk of bias|quality (appraisal|assessment)|critical appraisal|methodological quality)\b",
        r"\b(we (assessed|rated) the quality)\b",
        r'质量评价', r'偏倚风险',
    ],
    'interpretive_claims': [
        r"\b(I (argue|suggest|contend|read) (that|the)|this (reading|interpretation) (shows|reveals|suggests))\b",
        r"\b(the (novel|text|film) (can be read|is best understood) as)\b",
        r'本文认为', r'解读',
    ],
    'textual_evidence': [
        r"\b(in chapter \d|on page \d|the (opening|closing) (line|scene|chapter))\b",
        r"\b(quoted in|the text (says|reads))\b",
        r'原文', r'引文',
    ],
    'themes_mechanisms': [
        r"\b(three (themes|patterns|categories)|emerged from the (data|analysis)|the analysis (yielded|produced))\b",
        r"\b(a (key|central|recurring) (theme|mechanism|pattern))\b",
        r'主题', r'机制',
    ],
    'research_object_materials': [
        r"\b(the (corpus|archive|edition|selection|sample) (consists|comprises|contains|spans))\b",
        r"\b(I (examine|analyse|analyze|read) (the )?(works?|texts?|novels?|poems?|films?|plays?))\b",
        r'研究对象', r'材料范围',
    ],
    'coverage_of_literature': [
        r"\b(we (search|searched|included) [^.]{0,40}(databases?|journals?))\b",
        r"\b(the (review|search) (covered|spanned) \d{4} (to|–|-)\b)",
        r'检索范围', r'覆盖',
    ],
    'review_type': [
        r"\b(systematic|scoping|narrative|integrative|realist|umbrella|rapid) review\b",
        r"\bmeta-analys(is|es)\b",
        r'系统综述', r'范围综述', r'元分析',
    ],
    'conceptual_distinctions': [
        r"\b(we (must )?distinguish between .{0,60} and|a distinction between)\b",
        r"\b(it is (important|useful) to (distinguish|separate))\b",
        r'区分', r'概念区分',
    ],
    'core_concepts_definitions': [
        r"\b(we (define|conceptualise|conceptualize)|by .{0,30} I (mean|understand))\b",
        r"\b(defined as|refers to the)\b",
        r'定义', r'核心概念',
    ],
    'theoretical_sources': [
        r"\b(drawing on|we draw on|building on the work of|following \w+ \(\d{4}\))\b",
        r"\b(extends? (the work of|\w+'s))\b",
        r'理论来源', r'借鉴',
    ],
    'typology_model': [
        r"\b(we (propose|present|develop) a (typology|framework|model|taxonomy))\b",
        r"\b(four (types|categories|dimensions)|a \d+-part (framework|typology))\b",
        r'类型学', r'框架', r'模型',
    ],
    'analysis_unit': [
        r"\b(the unit of analysis is|we (analyse|analyze|coded?) at the level of)\b",
        r'分析单位',
    ],
    'research_question': [
        r"\b(this (paper|study|article|chapter) (examines|investigates|explores|asks|addresses|considers|is concerned with))\b",
        r"\b(the (research )?question (of|addressed|examined|addressed by) (this|our|the))\b",
        r"\bwe (ask|examine|investigate|explore|consider) (whether|how|why|what|if)\b",
        # Measured 2026-12-09 on a real SEIR paper: none of the patterns above
        # matched, so a paper whose second sentence is 「The aim is to provide
        # simple analytical expressions」 recorded no research question at all,
        # and the whole empirical/scientific field set came back empty. These
        # are how physics and engineering papers actually state the question.
        r"\bthe (aim|goal|objective|purpose) (of (this|the) (work|paper|study|article) )?(is|was)\b",
        r"\b(our|this) (aim|goal|objective) (is|was) to\b",
        r"\b(in this (work|paper|study|article)|here) we (present|propose|study|derive|develop|analyse|analyze|show|report)\b",
        r"\bwe (present|propose|derive|develop|study|analyse|analyze|report) (a|an|the) [^.]{0,60}(solution|model|method|framework|approach|analysis|expression)\b",
        r'研究问题', r'本文探讨', r'本文考察', r'本文研究', r'本文提出',
    ],
    'assumptions': [
        r"\b(we (assume|presuppose)|it is assumed that|taken for granted)\b",
        r"\b(the (analysis|argument) (assumes|presupposes|rests on))\b",
        r'假定', r'假设前提',
    ],
    'limitations': [
        r"\b(a (key |main |important )?(limitation|shortcoming|caveat)|limitations? of (this|our|the) (study|paper|analysis|approach|work))\b",
        r"\b(we (acknowledge|note|recognise|recognize|cannot)\b[^.]{0,60}(limit|constrain|generalise|generalize|rule out|address))",
        r'局限', r'限制', r'不足',
    ],
    'gaps': [
        r"\b(a|the|this) (research )?gap\b",
        r"\bremains? (largely |still |widely )?(unexplored|underexplored|unclear|unaddressed|understudied)\b",
        r"\b(little is known|little attention has been paid|has received little attention)\b",
        r"\b(future research (should|needs to|is needed|must))\b",
        r'研究缺口', r'尚待研究',
    ],
    'argument_structure': [
        r"\b(we (argue|contend|claim|make the case|the argument))\b",
        r"\b(this (paper|article|chapter) (argues|contends|proceeds in|is organised|is organized))\b",
        r"\b(in (the first|the second|section \d) (section|part))\b",
        r'论证结构', r'本文论证',
    ],
}


def triggers_for(field: object) -> list[str]:
    """Patterns for a profile field: its aliases' patterns plus its own.

    Both are returned, and the caller scores a sentence against the union. The
    alternative — picking one source — would mean a field that shares a
    question with an old one silently loses the new wording someone added to
    it.
    """
    from .ledger import FIELD_TRIGGERS  # local: ledger imports this module

    name = str(field or '')
    patterns: list[str] = []
    for alias in ALIASES.get(name, ()):
        patterns.extend(FIELD_TRIGGERS.get(alias, ()))
    patterns.extend(FIELD_TRIGGERS.get(name, ()))
    patterns.extend(EXTRA_TRIGGERS.get(name, ()))
    return list(dict.fromkeys(patterns))


def covered() -> set[str]:
    """Profile fields the local extractor has patterns for."""
    out: set[str] = set()
    for names in profile_fields.PROFILE_FIELDS.values():
        for name in names:
            if triggers_for(name):
                out.add(name)
    return out


def uncovered() -> set[str]:
    """Profile fields the local extractor cannot reach.

    These are real: the AI path can still fill them, and the local path reports
    ``not_found`` for them, which is the truth. They are listed so the gap is
    visible instead of looking like a paper that happens not to have them.
    """
    out: set[str] = set()
    for names in profile_fields.PROFILE_FIELDS.values():
        for name in names:
            if not triggers_for(name):
                out.add(name)
    return out
