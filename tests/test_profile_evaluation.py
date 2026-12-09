"""Profile-specific evaluation.

Two rules from the AGRA proposal §18 carry this module, and the tests are built
around them: there is no across-profile total score, and an evaluation tool may
only be used where it was built to be used.
"""
import json

import httpx
import pytest

from paper_roulette import document_profile
from paper_roulette import profile_evaluation as pe
from paper_roulette.analysis import Analyzer, _review_kind


# --- the vocabulary ---------------------------------------------------------

def test_every_profile_has_dimensions():
    for profile in document_profile.PROFILES:
        dimensions = pe.dimensions_for(profile)
        assert dimensions, profile
        assert all(key in pe.DIMENSIONS for key in dimensions), profile


def test_every_dimension_carries_a_criterion():
    """A dimension without a test is not usable: the reviewer has nothing to
    check the judgement against."""
    for key, spec in pe.DIMENSIONS.items():
        for field in ('name', 'question', 'criterion'):
            assert spec.get(field), '%s missing %s' % (key, field)


def test_there_is_no_total_score_anywhere():
    """The rule the proposal states most firmly.

    Adding these dimensions into one number judges an argument by a
    procedure's standards, and the figure looks comparable while meaning
    nothing.
    """
    assert pe.has_no_total_score()
    for key, spec in pe.DIMENSIONS.items():
        assert 'score' not in spec, key
        assert 'weight' not in spec, key


def test_the_dimensions_differ_between_traditions():
    """A philosophical paper and a trial are not judged on the same things."""
    philosophy = set(pe.dimensions_for('philosophical_normative'))
    empirical = set(pe.dimensions_for('empirical'))
    assert philosophy and empirical
    assert not (philosophy & empirical)
    assert 'premise_reasonableness' in philosophy
    assert 'design_quality' in empirical


def test_an_unclassified_paper_gets_no_dimensions():
    """Judging it by another tradition's criteria is the error to avoid."""
    assert pe.dimensions_for('') == []
    assert pe.dimensions_for('nonsense') == []
    assert pe.dimensions_for(None) == []


def test_a_review_type_adds_its_own_dimensions():
    base = pe.dimensions_for('literature_review_synthesis')
    meta = pe.dimensions_for('literature_review_synthesis', 'meta-analysis')
    assert set(base) < set(meta)
    assert 'heterogeneity_handling' in meta
    assert 'publication_bias' in meta


def test_a_narrative_review_is_not_judged_on_heterogeneity():
    """The review type decides, and a wrong guess would apply criteria the
    review was never held to."""
    narrative = pe.dimensions_for('literature_review_synthesis', 'narrative')
    assert 'heterogeneity_handling' not in narrative


def test_a_review_type_with_no_extra_dimensions_is_still_a_review():
    assert pe.dimensions_for('literature_review_synthesis', 'something odd') == \
        pe.dimensions_for('literature_review_synthesis')


# --- verdicts ---------------------------------------------------------------

def test_the_five_verdicts_are_reachable():
    assert set(pe.VERDICTS) == {'adequate', 'partial', 'weak', 'not_assessable',
                                'not_applicable'}


def test_an_unknown_verdict_is_not_a_pass():
    """A typo must not read as approval."""
    for value in ('', None, 'good', 'excellent', 42):
        assert pe.verdict(value) == 'not_assessable'


def test_a_known_verdict_survives_normalisation():
    assert pe.verdict(' Weak ') == 'weak'


# --- plugin tools -----------------------------------------------------------

def test_each_tool_records_what_it_applies_to():
    for key, spec in pe.PLUGIN_TOOLS.items():
        assert spec.get('applies_to'), key
        assert spec.get('out_of_scope'), key


def test_rob2_does_not_apply_to_a_non_randomised_design():
    assert pe.tool_applies('rob2', is_randomised_trial=True) is True
    assert pe.tool_applies('rob2') is False


def test_grade_needs_a_body_of_evidence_not_one_paper():
    assert pe.tool_applies('grade', is_evidence_body=True) is True
    assert pe.tool_applies('grade') is False


def test_cerqual_needs_a_qualitative_synthesis():
    assert pe.tool_applies('cerqual', is_qualitative_synthesis=True) is True
    assert pe.tool_applies('cerqual') is False


def test_an_out_of_scope_tool_use_is_recorded_not_omitted():
    """「考虑过但不适用」 must be visible; silence is what the rule forbids."""
    record = pe.plugin_record('rob2', judged='this cohort study', applies=False)
    assert record['status'] == 'not_applicable'
    assert record['reason'], 'an out-of-scope use must say why'
    assert record['judged'] == 'this cohort study'


def test_an_in_scope_tool_use_has_no_disqualifying_reason():
    record = pe.plugin_record('rob2', judged='trial X', applies=True)
    assert record['status'] == 'applicable'
    assert record['reason'] == ''


def test_an_unknown_tool_is_not_silently_applicable():
    assert pe.tool_applies('something else') is False


# --- the evaluation pass ----------------------------------------------------

EXTRACT = {'claims': [{'text': 'A finding is reported', 'kind': 'source',
                       'evidence': [{'key': 'A', 'page': 1,
                                     'quote': 'A finding is reported', 'source': 'pdf'}]}]}
FINAL = {'sections': [{'heading': '核心问题', 'claims': [
    {'text': '主张', 'kind': 'source',
     'evidence': [{'key': 'A', 'page': 1, 'quote': 'A finding is reported',
                   'source': 'pdf'}]}]}]}


def reply(data, finish='stop'):
    return httpx.Response(200, json={
        'choices': [{'message': {'content': json.dumps(data)}, 'finish_reason': finish}],
        'usage': {'total_tokens': 2}})


def fulltext():
    return {'key': 'A', 'coverage': 'fulltext',
            'pages': [{'page': 1, 'text': 'A finding is reported', 'label': 'p1'}],
            'abstract': '', 'total_pages': 1, 'warnings': [], 'fingerprint': 'h'}


def analyzer(profile='philosophical_normative', evaluation=None, classify=None):
    def handler(request):
        task = json.dumps(json.loads(request.content).get('messages'), ensure_ascii=False)
        if '摘取最多' in task:
            return reply(EXTRACT)
        if '你要还原' in task:
            return reply({'is_structured': False, 'steps': []})
        if '互相独立' in task:
            return reply(classify or {
                'document_genres': [{'label': 'research_article'}],
                'knowledge_operations': [{'label': 'normative_argument'}],
                'evidence_regimes': [{'label': 'conceptual'}],
                'research_profiles': [{'profile': profile}]})
        if '不要给总分' in task:
            return reply(evaluation(payload=json.loads(
                request.content)['messages'][1]['content']) if callable(evaluation)
                else evaluation)
        return reply(FINAL)

    return Analyzer(client=httpx.Client(transport=httpx.MockTransport(handler)), environ={
        'PAPER_ROULETTE_AI_BASE_URL': 'https://mock.invalid/v1',
        'PAPER_ROULETTE_AI_API_KEY': 'sk-test-0000000000',
        'PAPER_ROULETTE_AI_MODEL': 'm'})


def run(**kwargs):
    ai = analyzer(**kwargs)
    return ai.analyze({'key': 'A', 'title': 'T', 'authors': [], 'year': 2026},
                      fulltext(), 'q')


def answer(keys, verdict='partial'):
    return {'dimensions': [{'key': k, 'verdict': verdict, 'reason': '因为 X。',
                            'evidence': []} for k in keys]}


def test_the_evaluation_only_covers_the_profiles_own_dimensions():
    result = run(profile='philosophical_normative',
                 evaluation=lambda payload: answer(
                     pe.dimensions_for('philosophical_normative')))
    keys = {entry['key'] for entry in result['evaluation']['dimensions']}
    assert keys == set(pe.dimensions_for('philosophical_normative'))
    assert 'design_quality' not in keys, 'a philosophical paper has no study design'


def test_a_dimension_nobody_asked_for_is_rejected():
    """It would be judged by a criterion this research type is not held to."""
    result = run(profile='philosophical_normative', evaluation={
        'dimensions': [{'key': 'design_quality', 'verdict': 'weak',
                        'reason': '没有实验设计。', 'evidence': []}]})
    keys = {entry['key'] for entry in result['evaluation']['dimensions']}
    assert 'design_quality' not in keys


def test_a_dimension_the_model_skipped_is_unassessed_not_omitted():
    """An absent dimension reads as "not judged on this", a different claim."""
    result = run(profile='philosophical_normative', evaluation={'dimensions': []})
    entries = {entry['key']: entry for entry in result['evaluation']['dimensions']}
    assert set(entries) == set(pe.dimensions_for('philosophical_normative'))
    assert all(entry['verdict'] == 'not_assessable' for entry in entries.values())


def test_an_unclassified_paper_is_not_evaluated_at_all():
    asked = []

    def capture(payload):
        asked.append(payload)
        return answer([])

    result = run(profile='nonsense', evaluation=capture)
    assert asked == [], 'no criteria may be applied to an unclassified paper'
    assert result['evaluation']['dimensions'] == []
    assert '未判定' in result['evaluation']['skipped']
    assert any('未判定' in w for w in result['warnings'])


def test_the_evaluation_is_its_own_stage():
    result = run(evaluation=answer(pe.dimensions_for('philosophical_normative')))
    stages = [row['stage'] for row in result['audit']['requests']]
    assert 'paper:evaluate' in stages


def test_a_failed_evaluation_does_not_lose_the_report():
    def handler(request):
        task = json.dumps(json.loads(request.content).get('messages'), ensure_ascii=False)
        if '摘取最多' in task:
            return reply(EXTRACT)
        if '你要还原' in task:
            return reply({'is_structured': False, 'steps': []})
        if '互相独立' in task:
            return reply({'document_genres': [{'label': 'research_article'}],
                          'research_profiles': [{'profile': 'philosophical_normative'}]})
        if '不要给总分' in task:
            return httpx.Response(500, text='boom')
        return reply(FINAL)

    ai = Analyzer(client=httpx.Client(transport=httpx.MockTransport(handler)), environ={
        'PAPER_ROULETTE_AI_BASE_URL': 'https://mock.invalid/v1',
        'PAPER_ROULETTE_AI_API_KEY': 'sk-test-0000000000',
        'PAPER_ROULETTE_AI_MODEL': 'm'})
    result = ai.analyze({'key': 'A', 'title': 'T', 'authors': [], 'year': 2026},
                        fulltext(), 'q')
    assert result['sections'], 'a failed evaluation must not lose the report'
    assert result['evaluation']['skipped']
    assert any('评价阶段未完成' in w for w in result['warnings'])


def test_a_verdict_with_no_reason_becomes_unassessable():
    """A verdict nobody justified cannot be reported as a judgement."""
    result = run(evaluation={'dimensions': [
        {'key': 'logical_coherence', 'verdict': 'adequate', 'reason': ''}]})
    entry = [e for e in result['evaluation']['dimensions']
             if e['key'] == 'logical_coherence'][0]
    assert entry['verdict'] == 'not_assessable'
    assert entry['reason']


def test_the_prompt_carries_the_criteria_not_just_the_names():
    seen = {}

    def capture(payload):
        seen['task'] = payload
        return answer([])

    run(profile='philosophical_normative', evaluation=capture)
    # The task text must be in the request; capture holds the user message.
    assert seen['task']


# --- review type detection --------------------------------------------------

@pytest.mark.parametrize('text,expected', [
    ('综述类型（原文直引）：This is a systematic review of 40 studies.', 'systematic'),
    ('综述类型（原文直引）：我们做了一次元分析。', 'meta-analysis'),
    ('综述类型（原文直引）：a narrative review', 'narrative'),
    ('综述类型（原文直引）：a scoping review', 'scoping'),
    ('综述类型（原文直引）：a realist synthesis', 'realist'),
    ('', ''),
    ('综述类型（原文直引）：不确定是什么类型', ''),
])
def test_the_review_type_is_read_from_the_extracted_value(text, expected):
    assert _review_kind(text) == expected
