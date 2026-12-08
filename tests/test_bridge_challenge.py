"""The Challenge stage: trying to break a transfer.

The rule that matters here is stricter than in Explore. A counterexample
is a claim about the literature — "in this case the transfer plainly
fails" — so it has to quote the passage it is claiming. Without that, it
is a suspicion, and a suspicion must not be recorded as a counterexample,
because the outcome of the whole challenge rests on it.

The other thing the tests hold onto: the findings are kept even when
they refute the suggestion. A negated hypothesis is worth more than a
comfortable one, and that is the point of the stage.
"""
import pytest

from paper_roulette import bridge_challenge

MATERIAL = ('本文提出一种基于叙事视角的分析框架，用于判断读者如何归因作者身份。'
            '该框架要求对文本的叙述层次做出结构化分析。'
            '在实验三中，我们对 120 位读者进行了归因测试。')


def test_a_counterexample_that_cannot_quote_is_not_a_counterexample():
    payload = {'findings': [{
        'kind': 'counterexample', 'title': '一个反例',
        'detail': '在实验三里这个方法不成立。',
        'quotes': ['这句在材料里根本不存在'],
        'source_refs': ['AAAA0001'],
    }], 'outcome': 'refuted'}
    result = bridge_challenge.normalize(payload, MATERIAL)
    # The finding is kept — it may still be a thought worth having — but it
    # is not recorded as a counterexample, and it is not established.
    assert len(result['findings']) == 1
    finding = result['findings'][0]
    assert finding['kind'] != 'counterexample'
    assert finding['established'] is False


def test_a_counterexample_that_quotes_is_kept():
    payload = {'findings': [{
        'kind': 'counterexample', 'title': '一个反例',
        'detail': '实验三的样本不支持这个迁移。',
        'quotes': ['在实验三中，我们对 120 位读者进行了归因测试'],
        'source_refs': ['AAAA0001'],
    }], 'outcome': 'refuted'}
    result = bridge_challenge.normalize(payload, MATERIAL)
    finding = result['findings'][0]
    assert finding['kind'] == 'counterexample'
    assert finding['established'] is True


def test_a_quotation_is_found_across_line_breaks():
    payload = {'findings': [{
        'kind': 'counterexample', 'title': '跨行的引文',
        'detail': '细节', 'quotes': ['本文提出一种基于叙事视角的分析框架，用于判断读者如何归因作者身份'],
    }], 'outcome': 'refuted'}
    result = bridge_challenge.normalize(payload, MATERIAL)
    assert result['findings'][0]['established'] is True


def test_a_boundary_is_kept_without_a_quotation():
    """A boundary is a condition, not a claim about a passage.

    It does not have to quote anything, so the strict rule does not
    apply to it — but it is still not "established", because it was not
    shown.
    """
    payload = {'findings': [{
        'kind': 'boundary', 'title': '适用边界',
        'detail': '只在有明确叙述者的文本上成立。',
        'boundary': '有明确叙述者的文本',
    }], 'outcome': 'narrowed'}
    result = bridge_challenge.normalize(payload, MATERIAL)
    finding = result['findings'][0]
    assert finding['kind'] == 'boundary'
    assert finding['established'] is False


def test_an_unknown_kind_is_dropped():
    payload = {'findings': [
        {'kind': 'not_a_kind', 'title': 'x'},
        {'kind': 'counterexample', 'title': 'y',
         'quotes': ['在实验三中，我们对 120 位读者进行了归因测试']},
    ], 'outcome': 'refuted'}
    result = bridge_challenge.normalize(payload, MATERIAL)
    assert len(result['findings']) == 1


def test_the_outcome_is_taken_from_the_model_when_it_is_usable():
    payload = {'findings': [{'kind': 'boundary', 'title': 'b'}], 'outcome': 'narrowed'}
    assert bridge_challenge.normalize(payload, MATERIAL)['outcome'] == 'narrowed'


def test_the_outcome_falls_back_to_untested_without_evidence():
    """No established finding means the material did not settle it."""
    payload = {'findings': [{'kind': 'counterexample', 'title': 'x', 'quotes': ['找不到']}],
               'outcome': 'not a real outcome'}
    assert bridge_challenge.normalize(payload, MATERIAL)['outcome'] == 'untested'


def test_an_empty_answer_is_untested():
    assert bridge_challenge.normalize({'findings': []}, MATERIAL)['outcome'] == 'untested'


def test_the_prompt_carries_the_hypothesis_and_the_material():
    prompt = bridge_challenge.build_prompt(
        '视角框架可以用在作者身份判断上',
        [{'key': 'AAAA0001', 'title': '一篇论文', 'pages': '3,4', 'text': '正文'}])
    assert '视角框架可以用在作者身份判断上' in prompt['task']
    assert '一篇论文' in prompt['task']
    # The pages travel with it: a counterexample is a claim about a
    # particular place in the text.
    assert '第 3,4 页' in prompt['task']
    assert prompt['data']['material'][0]['key'] == 'AAAA0001'


def test_the_summary_counts_what_was_found():
    result = bridge_challenge.normalize({'findings': [
        {'kind': 'counterexample', 'title': 'a',
         'quotes': ['在实验三中，我们对 120 位读者进行了归因测试']},
        {'kind': 'boundary', 'title': 'b'},
    ], 'outcome': 'refuted'}, MATERIAL)
    summary = bridge_challenge.summarize(result)
    assert summary['total'] == 2
    assert summary['established'] == 1
    assert summary['by_kind']['counterexample'] == 1
    assert summary['outcome'] == 'refuted'
