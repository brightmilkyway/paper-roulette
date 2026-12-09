"""Comparability: which papers may be set against each other at all.

This runs before any dimension is filled, and its answer constrains what the
later stages may claim. The rule that matters: a pair judged not comparable
cannot come back later as a disagreement. If a later stage could overrule an
earlier one, the comparability judgement would be decoration.
"""
import json

import httpx
import pytest

from paper_roulette.analysis import Analyzer


def response(data, finish='stop'):
    return httpx.Response(200, json={
        'choices': [{'message': {'content': json.dumps(data)}, 'finish_reason': finish}],
        'usage': {'total_tokens': 2}})


def citation(key):
    return {'key': key, 'page': 1, 'quote': 'A finding', 'source': 'pdf', 'verified': True}


def card(key):
    return {'kind': 'paper', 'title': key, 'source_keys': [key], 'coverage': 'fulltext',
            'sections': [{'heading': '核心问题', 'claims': [
                {'text': f'{key} 的主张', 'kind': 'source', 'evidence': [citation(key)]}]}],
            'ledger': {'paper_key': key, 'kind': 'empirical', 'coverage': 'fulltext',
                       'fields': {'research_question': {
                           'value': '问题', 'status': 'present',
                           'evidence': [citation(key)]}}}}


SCHEMA = {'dimensions': [{'name': '操作化方式', 'definition': 'A 与 B 定义不同。',
                          'output_format': '一句陈述', 'specificity': 4}],
          'coverage_note': ''}
DIM = {'cells': [], 'contrasts': [
    {'text': 'A 用实验，B 用语料统计。', 'pairs': [['A', 'B']],
     'evidence': [citation('A')], 'confidence': 'low', 'downgrades': []}],
    'dimension_verdict': ''}
TRIAGE_CONFLICT = {'verdicts': [{'ref': 'dim1#1', 'verdict': 'genuine_disagreement',
                                 'type': 'empirical', 'why': '方向相反', 'strength': 9}]}
ARGUMENT = {'argument': '', 'analytical_themes': [], 'gaps': [], 'unresolved': []}


def analyzer(compare=None, *, triage=None):
    def handler(request):
        payload = json.loads(request.content)
        data = json.loads(payload['messages'][1]['content'])
        task = json.dumps(payload['messages'], ensure_ascii=False)
        if '哪些之间可以比较' in task:
            return compare(payload) if callable(compare) else response(compare or {
                'can_be_compared': True, 'basis': '', 'pairs': [], 'note': ''})
        if 'dimension' in data:
            return response(DIM)
        if 'contrasts' in data and 'papers' in data:
            return response(ARGUMENT)
        if 'contrasts' in data:
            return response(triage if triage is not None else TRIAGE_CONFLICT)
        return response(SCHEMA)

    return Analyzer(client=httpx.Client(transport=httpx.MockTransport(handler)), environ={
        'PAPER_ROULETTE_AI_BASE_URL': 'https://mock.invalid/v1',
        'PAPER_ROULETTE_AI_API_KEY': 'sk-test-0000000000',
        'PAPER_ROULETTE_AI_MODEL': 'm'})


def run(compare=None, **kwargs):
    return analyzer(compare, **kwargs).synthesize([card('A'), card('B')], 'q')


# --- the stage --------------------------------------------------------------

def test_comparability_is_its_own_stage_before_dimensions():
    stages = []

    def handler(request):
        payload = json.loads(request.content)
        task = json.dumps(payload['messages'], ensure_ascii=False)
        stages.append(task)
        data = json.loads(payload['messages'][1]['content'])
        if '哪些之间可以比较' in task:
            return response({'can_be_compared': True, 'basis': 'b', 'pairs': [], 'note': ''})
        if 'dimension' in data:
            return response(DIM)
        if 'contrasts' in data and 'papers' in data:
            return response(ARGUMENT)
        if 'contrasts' in data:
            return response(TRIAGE_CONFLICT)
        return response(SCHEMA)

    ai = Analyzer(client=httpx.Client(transport=httpx.MockTransport(handler)), environ={
        'PAPER_ROULETTE_AI_BASE_URL': 'https://mock.invalid/v1',
        'PAPER_ROULETTE_AI_API_KEY': 'sk-test-0000000000',
        'PAPER_ROULETTE_AI_MODEL': 'm'})
    result = ai.synthesize([card('A'), card('B')], 'q')
    assert result['comparability']['judged'] is True
    assert result['comparability']['basis'] == 'b'
    # The comparability question is asked before the dimensions are designed,
    # because it constrains what they may compare.
    compare_at = next(i for i, task in enumerate(stages) if '哪些之间可以比较' in task)
    schema_at = next(i for i, task in enumerate(stages) if '比较维度' in task)
    assert compare_at < schema_at


def test_a_single_paper_needs_no_comparability_judgement():
    asked = []

    def compare(payload):
        asked.append(payload)
        return response({'can_be_compared': True, 'pairs': []})

    result = analyzer(compare).synthesize([card('A')], 'q')
    assert asked == []
    assert result['comparability']['judged'] is False


def test_a_failed_comparability_call_does_not_stop_the_synthesis():
    def handler(request):
        payload = json.loads(request.content)
        data = json.loads(payload['messages'][1]['content'])
        task = json.dumps(payload['messages'], ensure_ascii=False)
        if '哪些之间可以比较' in task:
            return httpx.Response(500, text='boom')
        if 'dimension' in data:
            return response(DIM)
        if 'contrasts' in data and 'papers' in data:
            return response(ARGUMENT)
        if 'contrasts' in data:
            return response(TRIAGE_CONFLICT)
        return response(SCHEMA)

    ai = Analyzer(client=httpx.Client(transport=httpx.MockTransport(handler)), environ={
        'PAPER_ROULETTE_AI_BASE_URL': 'https://mock.invalid/v1',
        'PAPER_ROULETTE_AI_API_KEY': 'sk-test-0000000000',
        'PAPER_ROULETTE_AI_MODEL': 'm'})
    result = ai.synthesize([card('A'), card('B')], 'q')
    assert result['sections'], 'the report must survive'
    assert result['comparability']['judged'] is False
    assert any('可比性' in w for w in result['warnings'])


def test_a_pair_naming_a_paper_outside_the_batch_is_dropped():
    """It would point the reader at a comparison that was never made."""
    result = run({'can_be_compared': True, 'basis': '',
                  'pairs': [{'a': 'A', 'b': 'ZZZ', 'comparable': False, 'why': 'x'},
                            {'a': 'A', 'b': 'A', 'comparable': False, 'why': 'self'}],
                  'note': ''})
    assert result['comparability']['not_comparable'] == []


# --- the blocking rule ------------------------------------------------------

def test_a_pair_judged_not_comparable_cannot_return_as_a_disagreement():
    """The later stage does not get to overrule the earlier one."""
    result = run({'can_be_compared': True, 'basis': '',
                  'pairs': [{'a': 'A', 'b': 'B', 'comparable': False,
                             'why': '测量工具不同'}], 'note': ''})
    assert result['conflicts']['genuine_disagreement'] == []
    assert len(result['conflicts']['not_comparable']) == 1
    # The reader is told why it was moved, not just that it was.
    assert result['conflicts']['not_comparable'][0]['reason'] == '测量工具不同'
    assert any('不可比' in w for w in result['warnings'])


def test_a_comparable_pair_still_yields_its_disagreement():
    result = run({'can_be_compared': True, 'basis': '',
                  'pairs': [{'a': 'A', 'b': 'B', 'comparable': True, 'why': '同一问题'}],
                  'note': ''})
    assert len(result['conflicts']['genuine_disagreement']) == 1
    assert result['conflicts']['not_comparable'] == []


def test_the_whole_batch_may_be_incomparable():
    result = run({'can_be_compared': False, 'basis': '没有共享的问题。',
                  'pairs': [{'a': 'A', 'b': 'B', 'comparable': False,
                             'why': '对象不同'}], 'note': '整批不可比'})
    assert result['comparability']['comparable'] is False
    assert result['comparability']['basis'] == '没有共享的问题。'
