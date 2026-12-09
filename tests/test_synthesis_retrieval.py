"""The synthesis stage must be able to go back to the original text.

Before this, the batch report reasoned only over the quotes that single-paper
analysis had already selected, re-ordered per dimension. A passage that stage
missed could therefore never enter the comparison, no matter how relevant it
was. These tests pin the closed loop: original evidence in, per-dimension
retrieval out, and the report says which dimensions could not be served.
"""
import json

import httpx
import pytest

from paper_roulette.analysis import Analyzer


@pytest.fixture
def settings(monkeypatch, tmp_path):
    monkeypatch.setenv('PAPER_ROULETTE_AI_BASE_URL', 'https://mock.invalid/v1')
    monkeypatch.setenv('PAPER_ROULETTE_AI_MODEL', 'mock-model')
    monkeypatch.setenv('PAPER_ROULETTE_AI_API_KEY', 'test-secret')
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('APPDATA', str(tmp_path))
    return tmp_path


def response(data, *, finish='stop'):
    return httpx.Response(200, json={
        'choices': [{'message': {'content': json.dumps(data)}, 'finish_reason': finish}],
        'usage': {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15},
    })


def analyzer(handler):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return Analyzer(client=client, environ={})


def evidence_for(key, pages, coverage='fulltext'):
    return {'key': key, 'coverage': coverage, 'pages': [{'page': page, 'text': text} for page, text in pages],
            'abstract': '', 'total_pages': len(pages), 'warnings': [], 'fingerprint': 'fp-' + key}


def card_with(key, claims):
    return {'kind': 'paper', 'title': 'Paper ' + key, 'coverage': 'fulltext',
            'source_keys': [key],
            'sections': [{'heading': '核心问题', 'claims': claims}]}


def claim(text, key, page, quote, source='pdf'):
    return {'text': text, 'kind': 'source', 'evidence': [
        {'key': key, 'page': page, 'quote': quote, 'source': source}]}


def test_retrieval_goes_back_to_the_pages_for_a_dimension():
    """A passage the card never quoted can still be retrieved for a dimension."""
    cards = [card_with('AAAA0001', [
        claim('card only says this', 'AAAA0001', 1, 'the card quoted this sentence')])]
    evidence = {
        'AAAA0001': evidence_for('AAAA0001', [
            (1, 'the card quoted this sentence and nothing else about methods'),
            (7, 'Operationalisation: participants completed a diary study over six weeks.'),
        ]),
    }
    rows = analysis_retrieve(cards, evidence, 'operationalisation', per_paper=4)
    quotes = [row['quote'] for row in rows]
    assert quotes, 'retrieval returned nothing'
    assert any('diary study' in quote for quote in quotes), quotes
    page = next(row['page'] for row in rows if 'diary study' in row['quote'])
    assert page == 7


def analysis_retrieve(cards, evidence, dimension, per_paper=4):
    from paper_roulette import analysis
    return analysis._retrieve_for_dimension(cards, evidence, dimension, per_paper=per_paper)


def test_retrieval_keeps_a_fair_share_per_paper():
    cards = [card_with('P%03d' % index, []) for index in range(5)]
    evidence = {'P%03d' % index: evidence_for('P%03d' % index, [
        (1, 'shared wording about sample and instrument design'),
        (2, 'another shared sentence here')]) for index in range(5)}
    rows = analysis_retrieve(cards, evidence, 'sample design', per_paper=1)
    keys = {row['key'] for row in rows}
    assert len(keys) == 5, 'a paper was starved of the evidence budget'


def test_retrieval_without_source_evidence_returns_nothing():
    cards = [card_with('AAAA0001', [])]
    assert analysis_retrieve(cards, {}, 'anything') == []
    assert analysis_retrieve(cards, None, 'anything') == []


def test_retrieval_skips_papers_without_full_text():
    """Papers whose text was never read cannot contribute; they are not faked."""
    cards = [card_with('AAAA0001', []), card_with('BBBB0002', [])]
    evidence = {'AAAA0001': evidence_for('AAAA0001', [(1, 'a sentence about the method')])}
    rows = analysis_retrieve(cards, evidence, 'method', per_paper=3)
    assert {row['key'] for row in rows} == {'AAAA0001'}


def test_relevance_handles_chinese_phrases():
    """Plain substring matching is too weak for Chinese; bigrams must help."""
    from paper_roulette.ledger import _relevance
    exact = _relevance('本文的操作化方式是将抽象概念转化为可测量指标。', '操作化方式')
    unrelated = _relevance('本文讨论了文学史的分期问题。', '操作化方式')
    assert exact > unrelated
    partial = _relevance('作者说明了概念的操作化过程。', '操作化方式')
    assert partial > 0


def test_portrait_separates_assumptions_from_limitations():
    """The two are different questions; one must not stand in for the other."""
    from paper_roulette import analysis
    card = {
        'kind': 'paper', 'source_keys': ['AAAA0001'], 'title': 'T', 'coverage': 'fulltext',
        'ledger': {'paper_key': 'AAAA0001', 'title': 'T', 'kind': 'empirical', 'coverage': 'fulltext',
                   'fields': {
                       'assumptions': {'value': '假定参与者会如实回答', 'status': 'grounded',
                                       'evidence': [{'key': 'AAAA0001', 'page': 2,
                                                     'quote': 'we assume participants answer honestly',
                                                     'source': 'pdf'}]},
                       'limitations': {'value': '样本量偏小', 'status': 'grounded',
                                       'evidence': [{'key': 'AAAA0001', 'page': 3,
                                                     'quote': 'our sample is small',
                                                     'source': 'pdf'}]},
                   }},
    }
    portrait = analysis._portrait_from_ledger(card)
    assert '假定参与者会如实回答' in portrait['a']
    assert '假定参与者会如实回答' not in portrait['l']
    assert '样本量偏小' in portrait['l']
    assert '样本量偏小' not in portrait['a']


def _staged_handler(dimension_name='operationalisation'):
    def handler(request):
        payload = json.loads(request.content)
        data = json.loads(payload['messages'][1]['content'])
        if 'dimension' in data:
            return response({'cells': [], 'contrasts': [], 'dimension_verdict': ''})
        if 'contrasts' in data and 'papers' in data:
            return response({'argument': 'a synthesis', 'argument_refs': ['AAAA0001'],
                              'analytical_themes': [], 'gaps': [], 'unresolved': []})
        if 'contrasts' in data:
            return response({'verdicts': []})
        return response({
            'dimensions': [{'name': dimension_name, 'definition': 'how constructs become measurable',
                            'specificity': 5}],
            'coverage_note': ''})
    return handler


def test_synthesis_records_where_its_evidence_came_from(settings):
    """The report says which dimensions were served from the source text."""
    cards = [card_with('AAAA0001', [
        claim('a claim', 'AAAA0001', 1, 'a quoted sentence from the source')])]
    evidence = {'AAAA0001': evidence_for('AAAA0001', [
        (1, 'a quoted sentence from the source'),
        (5, 'a passage about operationalisation of the central construct')])}

    result = analyzer(_staged_handler()).synthesize(cards, question='q',
                                                     evidence_by_key=evidence)
    retrieval = result.get('retrieval') or {}
    assert retrieval.get('dimensions') == 1
    assert retrieval.get('from_source') == 1, retrieval
    assert any('回到了原文重新取证' in warning for warning in result.get('warnings', []))

def test_synthesis_reports_degradation_when_a_paper_has_no_full_text(settings):
    cards = [card_with('AAAA0001', [
        claim('a claim', 'AAAA0001', 1, 'a quoted sentence')])]

    result = analyzer(_staged_handler()).synthesize(cards, question='q', evidence_by_key={})
    retrieval = result.get('retrieval') or {}
    assert retrieval.get('from_source') == 0
    assert retrieval.get('from_card') == 1
    assert any('未能回到原文取证' in warning for warning in result.get('warnings', []))


def test_synthesis_works_without_the_evidence_parameter(settings):
    """The old call signature must keep working: cards alone are still enough."""
    cards = [card_with('AAAA0001', [
        claim('a claim', 'AAAA0001', 1, 'a quoted sentence from the source')])]
    result = analyzer(_staged_handler()).synthesize(cards, question='q')
    retrieval = result.get('retrieval') or {}
    assert retrieval.get('from_source') == 0
    assert retrieval.get('dimensions') == 1


def test_a_quote_retrieved_from_the_source_can_support_a_claim(settings):
    """A quote that came back from the page must be usable, not thrown away.

    The retrieval returns verbatim spans of the source. If they could not be
    cited, the dimension-specific retrieval could never support anything.
    """
    quote = 'Operationalisation: participants completed a diary study over six weeks.'
    cards = [card_with('AAAA0001', [
        claim('a claim', 'AAAA0001', 1, 'a quoted sentence from the source')])]
    evidence = {'AAAA0001': evidence_for('AAAA0001', [
        (1, 'a quoted sentence from the source'),
        (7, quote)])}

    def handler(request):
        payload = json.loads(request.content)
        data = json.loads(payload['messages'][1]['content'])
        if 'dimension' in data:
            # Cite the retrieved quote, with its real physical page.
            return response({
                'cells': [{'key': 'AAAA0001', 'value': 'diary study', 'status': 'present',
                           'evidence': [{'key': 'AAAA0001', 'page': 7, 'quote': quote, 'source': 'pdf'}]}],
                'contrasts': [],
                'dimension_verdict': ''})
        if 'contrasts' in data and 'papers' in data:
            return response({'argument': '', 'analytical_themes': [], 'gaps': [], 'unresolved': []})
        if 'contrasts' in data:
            return response({'verdicts': []})
        return response({'dimensions': [{'name': 'operationalisation',
                                        'definition': 'how constructs become measurable',
                                        'specificity': 5}], 'coverage_note': ''})

    result = analyzer(handler).synthesize(cards, question='q', evidence_by_key=evidence)
    cells = (result.get('matrix') or {}).get('cells') or []
    assert cells, result.get('matrix')
    cell = cells[0]
    assert cell['status'] == 'present'
    assert cell['evidence'], 'the retrieved quote was rejected'
    assert cell['evidence'][0]['quote'] == quote
    assert cell['evidence'][0]['page'] == 7


def test_a_quote_that_is_not_in_the_source_is_still_rejected(settings):
    """Verification against the page, not against the model's good intentions."""
    cards = [card_with('AAAA0001', [
        claim('a claim', 'AAAA0001', 1, 'a quoted sentence from the source')])]
    evidence = {'AAAA0001': evidence_for('AAAA0001', [
        (1, 'a quoted sentence from the source'),
        (7, 'participants completed a diary study over six weeks.')])}

    def handler(request):
        payload = json.loads(request.content)
        data = json.loads(payload['messages'][1]['content'])
        if 'dimension' in data:
            return response({
                'cells': [{'key': 'AAAA0001', 'value': 'x', 'status': 'grounded',
                           'evidence': [{'key': 'AAAA0001', 'page': 7,
                                         'quote': 'the sample was 1200 participants',
                                         'source': 'pdf'}]}],
                'contrasts': [], 'dimension_verdict': ''})
        if 'contrasts' in data and 'papers' in data:
            return response({'argument': '', 'analytical_themes': [], 'gaps': [], 'unresolved': []})
        if 'contrasts' in data:
            return response({'verdicts': []})
        return response({'dimensions': [{'name': 'operationalisation',
                                        'definition': 'how constructs become measurable',
                                        'specificity': 5}], 'coverage_note': ''})

    result = analyzer(handler).synthesize(cards, question='q', evidence_by_key=evidence)
    cells = (result.get('matrix') or {}).get('cells') or []
    assert cells
    assert cells[0]['evidence'] == [], 'a quote absent from the source was accepted'
    # A value whose evidence failed verification is not a sourced value. It is
    # `uncertain` rather than `not_found`: something was claimed and could not
    # be shown, which is a different fact from nothing being claimed at all.
    assert cells[0]['status'] == 'uncertain'
