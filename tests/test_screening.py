"""Screening a journal catalogue: judging from a title and an abstract.

The stage is deliberately limited to what a catalogue row says, and the
extension the proposal asks for adds four fields that are all of that same kind
— inferences from a title and an abstract. The tests hold the line that keeps
them from being read as results: every one is marked provisional, and without
an abstract they say they cannot tell rather than guessing.
"""
import json

import httpx
import pytest

from paper_roulette.analysis import AnalysisError, Analyzer, _provisional_value


def response(data, finish='stop'):
    return httpx.Response(200, json={
        'choices': [{'message': {'content': json.dumps(data)}, 'finish_reason': finish}],
        'usage': {'total_tokens': 2}})


CATALOG = [{'external_id': 'j1', 'title': 'A study of X', 'abstract': 'We test X.'},
           {'external_id': 'j2', 'title': 'A study of Y', 'abstract': ''}]

PICK = {
    'external_id': 'j1', 'rank': 1, 'fit': '它直接测了 X。', 'caution': '样本小。',
    'likely_research_profile': '实证研究', 'knowledge_contribution': '一项测量',
    'argumentative_approach': '用实验立论', 'research_relevance': '与提问的核心相同',
}


def analyzer(handler):
    return Analyzer(client=httpx.Client(transport=httpx.MockTransport(handler)), environ={
        'PAPER_ROULETTE_AI_BASE_URL': 'https://mock.invalid/v1',
        'PAPER_ROULETTE_AI_API_KEY': 'sk-test-0000000000',
        'PAPER_ROULETTE_AI_MODEL': 'm'})


def run(picks, catalog=None):
    def handler(request):
        return response({'dimensions': ['与问题的相关度'], 'picks': picks,
                         'rejected_note': '其余无关。'})
    return analyzer(handler).screen(catalog if catalog is not None else CATALOG, 'q')


# --- the four new fields ----------------------------------------------------

def test_a_pick_carries_the_four_provisional_fields():
    result = run([PICK])
    entry = result['picks'][0]
    assert entry['likely_research_profile'] == '实证研究'
    assert entry['knowledge_contribution'] == '一项测量'
    assert entry['argumentative_approach'] == '用实验立论'
    assert entry['research_relevance'] == '与提问的核心相同'


def test_every_pick_is_marked_provisional():
    """These are inferences from a catalogue row, not from reading the paper."""
    result = run([PICK])
    assert result['picks'][0]['provisional'] is True
    assert result['picks'][0]['judgement_basis'] == 'title_and_abstract'
    assert result['provisional'] is True
    assert result['judgement_basis'] == 'title_and_abstract'


def test_the_report_says_the_type_fields_are_only_a_first_guess():
    result = run([PICK])
    assert any('初步判断' in w and 'provisional' in w for w in result['warnings'])


def test_a_pick_with_no_abstract_refuses_to_guess_the_type():
    """A research type inferred from a title is not worth printing."""
    picked = dict(PICK, external_id='j2')
    result = run([picked])
    entry = result['picks'][0]
    assert entry['has_abstract'] is False
    assert entry['judgement_basis'] == 'title_only'
    for field in ('likely_research_profile', 'knowledge_contribution',
                  'argumentative_approach', 'research_relevance'):
        assert entry[field] == '无法判断（仅题录）', field


def test_an_empty_field_with_an_abstract_says_so_differently():
    """「没有摘要」与「摘要没说」是两种不同的限制。"""
    picked = dict(PICK, likely_research_profile='')
    result = run([picked])
    assert result['picks'][0]['likely_research_profile'] == '无法判断'
    assert '仅题录' not in result['picks'][0]['likely_research_profile']


def test_a_field_the_model_invented_for_another_entry_is_ignored():
    """A pick must name a catalogue row that exists."""
    result = run([dict(PICK, external_id='not-in-the-catalogue')])
    assert result['picks'] == []
    assert result['reviewed'] == len(CATALOG)


def test_the_provisional_helper_keeps_the_two_limits_apart():
    assert _provisional_value('x', True) == 'x'
    assert _provisional_value('', True) == '无法判断'
    assert _provisional_value('x', False) == '无法判断（仅题录）'
    assert _provisional_value(None, False) == '无法判断（仅题录）'
    assert _provisional_value('y' * 500, True, 10) == 'y' * 10


# --- the limits of the stage stay stated ------------------------------------

def test_the_stage_says_it_judged_from_a_catalogue_not_the_papers():
    result = run([PICK])
    assert any('不是全文' in w for w in result['warnings'])
    assert any('入选不等于结论可靠' in w for w in result['warnings'])


def test_fit_and_caution_are_kept_alongside_the_new_fields():
    """The new fields add to the existing output rather than replacing it."""
    entry = run([PICK])['picks'][0]
    assert entry['fit'] and entry['caution']
    assert entry['rank'] == 1
    assert 'reviewed' in run([PICK])


def test_a_truncated_screening_answer_is_refused():
    def handler(request):
        return response({'picks': [PICK]}, finish='length')
    with pytest.raises(AnalysisError):
        analyzer(handler).screen(CATALOG, 'q')


def test_screening_rejects_a_bad_catalogue_before_calling():
    ai = analyzer(lambda r: pytest.fail('must not call'))
    with pytest.raises(AnalysisError):
        ai.screen([], 'q')
    with pytest.raises(AnalysisError):
        ai.screen([{'external_id': '', 'title': 'x'}], 'q')
    with pytest.raises(AnalysisError):
        ai.screen(CATALOG, 'x' * 2001)
