"""The three-axis classification pass, and how it fails.

The pass asks a separate question from the structure reconstruction, and the
tests concentrate on the ways it must not look like a judgement: thin material,
an answer outside the vocabulary, and a failed call. In every one of those the
paper is *unclassified*, which is different from being classified as none of
the axes.
"""
import json

import httpx
import pytest

from paper_roulette import document_profile
from paper_roulette.analysis import Analyzer

EXTRACT = {'claims': [{'text': 'A finding is reported', 'kind': 'source',
                       'evidence': [{'key': 'A', 'page': 1,
                                     'quote': 'A finding is reported', 'source': 'pdf'}]}]}
FINAL = {'sections': [{'heading': '核心问题', 'claims': [
    {'text': '作者主张', 'kind': 'source',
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


def abstract_only():
    return {'key': 'A', 'coverage': 'abstract', 'pages': [],
            'abstract': 'A finding is reported', 'total_pages': None,
            'warnings': [], 'fingerprint': 'h'}


def metadata_only():
    return {'key': 'A', 'coverage': 'metadata', 'pages': [], 'abstract': '',
            'total_pages': None, 'warnings': [], 'fingerprint': 'h'}


def analyzer(classification, *, kind='empirical'):
    """An analyzer whose classification answer is the one under test."""
    def handler(request):
        payload = json.loads(request.content)
        task = json.dumps(payload.get('messages'), ensure_ascii=False)
        if '摘取最多' in task:
            return reply(EXTRACT)
        if '你要还原' in task:
            return reply({'is_structured': False, 'steps': []})
        if '互相独立' in task:
            return classification(payload) if callable(classification) else reply(classification)
        return reply(FINAL)

    paper = {'key': 'A', 'title': 'T', 'authors': [], 'year': 2026}
    if kind:
        paper['type'] = kind
    return Analyzer(client=httpx.Client(transport=httpx.MockTransport(handler)), environ={
        'PAPER_ROULETTE_AI_BASE_URL': 'https://mock.invalid/v1',
        'PAPER_ROULETTE_AI_API_KEY': 'sk-test-0000000000',
        'PAPER_ROULETTE_AI_MODEL': 'm'}), paper


GOOD = {'document_genres': [{'label': 'research_article', 'confidence': 0.9},
                            {'label': 'conference_paper', 'confidence': 0.4}],
        'knowledge_operations': [{'label': 'empirical_testing', 'confidence': 0.8}],
        'evidence_regimes': [{'label': 'statistical', 'confidence': 0.7}],
        'research_profiles': [{'profile': 'empirical', 'confidence': 0.85,
                               'modules': ['formal']}]}


def run(classification, evidence, *, kind='empirical'):
    ai, paper = analyzer(classification, kind=kind)
    return ai.analyze(paper, evidence, 'q')


# --- the happy path ---------------------------------------------------------

def test_a_full_text_paper_is_classified_on_all_three_axes():
    result = run(GOOD, fulltext())
    profile = result['ledger']['document_profile']
    assert profile['migrated'] is False
    assert [item['label'] for item in profile['document_genres']] == [
        'research_article', 'conference_paper']
    assert [item['label'] for item in profile['knowledge_operations']] == ['empirical_testing']
    assert [item['label'] for item in profile['evidence_regimes']] == ['statistical']
    assert profile['research_profiles'][0]['profile'] == 'empirical'
    assert profile['research_profiles'][0]['status'] == 'confirmed'


def test_the_classification_is_a_stage_of_its_own():
    """Asking it together with the structure would let one answer bias the other."""
    result = run(GOOD, fulltext())
    stages = [row['stage'] for row in result['audit']['requests']]
    assert 'paper:classify' in stages
    assert 'paper:structure' in stages


def test_the_module_survives_and_one_module_only():
    result = run(GOOD, fulltext())
    profile = result['ledger']['document_profile']
    assert profile['research_profiles'][0]['modules'] == ['formal']


def test_a_multi_label_answer_stays_multi_label():
    """The reason for the axes: a paper can be more than one kind of thing."""
    result = run(GOOD, fulltext())
    profile = result['ledger']['document_profile']
    assert document_profile.is_multi_label(profile)


# --- confidence and abstention ----------------------------------------------

def test_an_out_of_range_confidence_does_not_become_certainty():
    answer = {'document_genres': [{'label': 'essay', 'confidence': 7}],
              'evidence_regimes': [{'label': 'textual', 'confidence': 0.6}]}
    result = run(answer, fulltext())
    item = result['ledger']['document_profile']['document_genres'][0]
    assert item['label'] == 'essay'
    assert item['confidence'] is None


def test_an_empty_answer_is_unclassified_not_judged_as_none():
    """Empty axes from a failed answer must not read as a result."""
    result = run({}, fulltext(), kind='theoretical')
    profile = result['ledger']['document_profile']
    assert profile['migrated'] is True
    assert any('未分类' in w or '未完成' in w for w in profile['warnings'])
    assert any('分类' in w for w in result['warnings'])


def test_an_answer_outside_the_vocabulary_is_unclassified():
    answer = {'document_genres': [{'label': 'vibes'}],
              'knowledge_operations': [{'label': 'astrology'}],
              'evidence_regimes': [{'label': 'feelings'}],
              'research_profiles': [{'profile': 'nonsense'}]}
    result = run(answer, fulltext(), kind='theoretical')
    profile = result['ledger']['document_profile']
    assert profile['migrated'] is True
    for axis in document_profile.AXES:
        assert profile[axis] == []


def test_a_valid_axis_with_no_usable_profile_falls_back_to_the_old_kind():
    """The axes are real judgements; only the profile is missing."""
    answer = {'document_genres': [{'label': 'research_article', 'confidence': 0.9}],
              'research_profiles': [{'profile': 'nonsense'}]}
    result = run(answer, fulltext(), kind='theoretical')
    profile = result['ledger']['document_profile']
    assert [item['label'] for item in profile['document_genres']] == ['research_article']
    assert profile['research_profiles'][0]['profile'] == 'theoretical_conceptual'
    # The warning sits on the profile, next to the field it qualifies.
    assert any('需人工确认' in w for w in profile['warnings'])


# --- coverage decides the status --------------------------------------------

def test_abstract_material_is_provisional_not_confirmed():
    """A judgement about an abstract is not the result of reading the paper."""
    result = run(GOOD, abstract_only())
    profile = result['ledger']['document_profile']
    assert profile['research_profiles'][0]['status'] == 'provisional'
    assert any('provisional' in w or '非全文' in w for w in result['warnings'])


def test_full_text_material_is_confirmed():
    result = run(GOOD, fulltext())
    assert result['ledger']['document_profile']['research_profiles'][0]['status'] == 'confirmed'


def test_metadata_only_is_not_classified_at_all():
    """Nothing to classify from beyond the record, so it is not asked."""
    asked = []

    def classification(payload):
        asked.append(payload)
        return reply(GOOD)

    result = run(classification, metadata_only())
    assert asked == [], 'the classification stage must not run on metadata alone'
    profile = result['ledger']['document_profile']
    assert profile['migrated'] is True
    assert any('仅题录' in w for w in result['warnings'])


# --- failures ---------------------------------------------------------------

def test_a_failed_classification_says_so_rather_than_looking_like_a_result():
    class Boom(Exception):
        pass

    def handler(request):
        payload = json.loads(request.content)
        task = json.dumps(payload.get('messages'), ensure_ascii=False)
        if '摘取最多' in task:
            return reply(EXTRACT)
        if '你要还原' in task:
            return reply({'is_structured': False, 'steps': []})
        if '互相独立' in task:
            return httpx.Response(500, text='boom')
        return reply(FINAL)

    ai = Analyzer(client=httpx.Client(transport=httpx.MockTransport(handler)), environ={
        'PAPER_ROULETTE_AI_BASE_URL': 'https://mock.invalid/v1',
        'PAPER_ROULETTE_AI_API_KEY': 'sk-test-0000000000',
        'PAPER_ROULETTE_AI_MODEL': 'm'})
    result = ai.analyze({'key': 'A', 'title': 'T', 'type': 'empirical',
                         'authors': [], 'year': 2026}, fulltext(), 'q')
    assert result['sections'], 'a failed classification must not lose the report'
    assert any('未能判断研究类型' in w for w in result['warnings'])
    profile = result['ledger']['document_profile']
    assert profile['research_profiles'][0]['profile'] == 'empirical'
    assert profile['research_profiles'][0]['status'] == 'needs_review'


def test_a_truncated_classification_is_refused_not_guessed():
    def handler(request):
        payload = json.loads(request.content)
        task = json.dumps(payload.get('messages'), ensure_ascii=False)
        if '摘取最多' in task:
            return reply(EXTRACT)
        if '你要还原' in task:
            return reply({'is_structured': False, 'steps': []})
        if '互相独立' in task:
            return reply(GOOD, finish='length')
        return reply(FINAL)

    ai = Analyzer(client=httpx.Client(transport=httpx.MockTransport(handler)), environ={
        'PAPER_ROULETTE_AI_BASE_URL': 'https://mock.invalid/v1',
        'PAPER_ROULETTE_AI_API_KEY': 'sk-test-0000000000',
        'PAPER_ROULETTE_AI_MODEL': 'm'})
    result = ai.analyze({'key': 'A', 'title': 'T', 'type': 'empirical',
                         'authors': [], 'year': 2026}, fulltext(), 'q')
    profile = result['ledger']['document_profile']
    # Not adopted: a half-answer cannot be read as a classification.
    assert profile['migrated'] is True
    for axis in document_profile.AXES:
        assert profile[axis] == []
