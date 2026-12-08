"""Following the paper's own argument instead of a fixed template.

The single-paper analysis used to be forced into seven fixed headings, and
a whitelist dropped anything else. It now reconstructs the paper's own
moves first and writes along them. These tests hold the parts that make
that trustworthy: a step must point at a page the evidence contains, a
role must come from the established vocabulary, and a structure that could
not be worked out must say so rather than look like a paper without one.
"""
import json

import httpx
import pytest

from paper_roulette import analysis
from paper_roulette.analysis import (CHECK_SECTION, PAPER_HEADINGS,
                                     STEP_ROLE_FAMILIES, STEP_ROLES,
                                     STEP_ROLE_SPECS,
                                     STRUCTURE_MAX_STEPS, STRUCTURE_MIN_STEPS,
                                     Analyzer, _match_heading, _validated_steps,
                                     caption_evidence_for, condense_notes,
                                     pages_in_notes)


def citation(page=1):
    # The quote has to appear in the page text, or verification removes it
    # and the page anchor disappears with it.
    return {'key': 'A', 'page': page, 'quote': 'A finding', 'source': 'pdf', 'verified': True}


def note(pages=(1,), heading='已验证摘录与分段推断'):
    """An extract in the shape the analyzer actually builds."""
    return {'title': '原文分段 1', 'coverage': 'fulltext', 'source_keys': ['A'],
            'sections': [{'heading': heading,
                          'claims': [{'text': 'a claim', 'kind': 'source',
                                      'evidence': [citation(page) for page in pages]}]}]}


# --- reading the page anchors out of the real shape ---------------------------

def test_pages_come_from_the_section_shape():
    """The extracts are section-shaped, not flat."""
    assert pages_in_notes([note(pages=(2, 5))]) == {2, 5}


def test_reading_claims_off_the_note_directly_yields_nothing():
    """The mistake that made every step fail its page check."""
    assert 'claims' not in note()
    assert pages_in_notes([note()]) == {1}


def test_a_flat_note_contributes_nothing_rather_than_crashing():
    assert pages_in_notes([{'claims': [{'evidence': [citation(3)]}]}]) == set()


def test_an_abstract_citation_carries_no_page():
    page_less = {'text': 'x', 'kind': 'source',
                 'evidence': [{'key': 'A', 'page': None, 'quote': 'q',
                               'source': 'abstract', 'verified': True}]}
    flat = {'sections': [{'claims': [page_less]}]}
    assert pages_in_notes([flat]) == set()


def test_several_notes_accumulate():
    assert pages_in_notes([note(pages=(1,)), note(pages=(7,))]) == {1, 7}


def test_nonsense_notes_are_ignored():
    assert pages_in_notes([None, 'x', {'sections': 'no'}]) == set()


# --- keeping only steps that can be checked ----------------------------------

def step(name='提出研究问题', pages=(1,), role='AIM'):
    return {'name': name, 'pages': list(pages), 'role': role, 'does': '做了什么。'}


def test_a_step_keeps_the_pages_the_evidence_has():
    kept = _validated_steps([step(pages=(1, 2)), step('b'), step('c')], {1, 2})
    assert kept[0]['pages'] == [1, 2]


def test_a_step_pointing_at_a_page_that_does_not_exist_is_dropped():
    """An invented page is worse than no step: it cannot be checked."""
    kept = _validated_steps([step('a', pages=(99,)), step('b'), step('c')], {1})
    assert [item['name'] for item in kept] == []


def test_a_step_with_one_real_page_survives_one_invented_page():
    kept = _validated_steps([step('a', pages=(1, 99)), step('b'), step('c')], {1})
    assert 'a' in [item['name'] for item in kept]
    assert next(item for item in kept if item['name'] == 'a')['pages'] == [1]


def test_a_step_without_a_name_is_dropped():
    kept = _validated_steps([step('  '), step('b'), step('c')], {1})
    assert [item['name'] for item in kept] == []


def test_fewer_than_the_minimum_is_not_a_structure():
    kept = _validated_steps([step('a'), step('b')], {1})
    assert kept == []
    assert STRUCTURE_MIN_STEPS == 3


def test_more_than_the_maximum_is_cut():
    many = [step('step %d' % index) for index in range(STRUCTURE_MAX_STEPS + 5)]
    assert len(_validated_steps(many, {1})) == STRUCTURE_MAX_STEPS


def test_order_is_assigned_rather_than_taken_from_the_model():
    kept = _validated_steps([dict(step('a'), order=99), step('b'), step('c')], {1})
    assert [item['order'] for item in kept] == [1, 2, 3]


# --- the role vocabulary ------------------------------------------------------

def test_a_known_role_is_kept():
    kept = _validated_steps([dict(step('a'), role='contesting'), step('b'), step('c')], {1})
    assert kept[0]['role'] == 'contesting'


def test_a_role_in_another_case_is_still_recognised():
    """The model returns free text; case is not a reason to drop a role."""
    kept = _validated_steps([dict(step('a'), role=' Methodizing '), step('b'), step('c')], {1})
    assert kept[0]['role'] == 'methodizing'


def test_an_invented_role_is_dropped_but_the_step_survives():
    kept = _validated_steps([dict(step('a'), role='特别重要'), step('b'), step('c')], {1})
    assert kept[0]['role'] == ''
    assert kept[0]['name'] == 'a'


def test_a_label_from_the_old_borrowed_vocabulary_is_no_longer_accepted():
    """The replaced label set must not survive by accident.

    Argumentative Zoning's seven labels carry a NonCommercial licence, so an
    answer that still uses them is an unknown role now, not a role.
    """
    for label in ('BACKGROUND', 'OTHER', 'OWN', 'AIM', 'CONTRAST', 'BASIS', 'TEXTUAL'):
        kept = _validated_steps([dict(step('a'), role=label), step('b'), step('c')], {1})
        assert kept[0]['role'] == '', '%s should not be a role any more' % label


def test_every_role_belongs_to_exactly_one_family():
    seen = [role for _, _, roles in STEP_ROLE_FAMILIES for role in roles]
    assert len(seen) == len(set(seen)), 'a role is listed in two families'
    assert set(seen) == set(STEP_ROLES)


def test_every_role_carries_a_definition_and_a_criterion():
    """A role with no criterion is not yet a role: it cannot be applied."""
    for role, spec in STEP_ROLE_SPECS.items():
        for field in ('name', 'definition', 'criterion', 'confused_with'):
            assert spec.get(field), '%s is missing %s' % (role, field)


def test_the_vocabulary_is_the_one_this_project_designed():
    assert set(STEP_ROLES) == {"situating", "questioning", "conceptualizing",
                               "theorizing", "methodizing", "evidencing",
                               "interpreting", "contesting", "concluding",
                               "qualifying"}
    assert all(STEP_ROLES.values())


# --- heading matching ---------------------------------------------------------

def test_an_exact_heading_matches():
    assert _match_heading('提出研究问题', '提出研究问题')


def test_whitespace_differences_do_not_lose_a_step():
    assert _match_heading('提出 研究问题', '提出研究问题')


def test_a_slightly_reworded_heading_still_matches():
    """The names come from a previous call, so they can drift."""
    assert _match_heading('提出研究问题', '提出研究问题并界定范围')


def test_unrelated_headings_do_not_match():
    assert not _match_heading('提出研究问题', '用户研究')


def test_a_very_short_heading_does_not_match_by_containment():
    assert not _match_heading('方法', '方法操作化与数据')


def test_empty_headings_do_not_match():
    assert not _match_heading('', 'x')
    assert not _match_heading('x', '')


# --- the pass itself ----------------------------------------------------------

def make_analyzer(handler):
    """An analyzer wired to a mock transport, with no machine configuration.

    The environment is given an endpoint and a key of its own rather than an
    empty one. An empty environment does not isolate the analyzer: it falls
    through to the settings page, then to the DeepSeek Harness profile at
    ``~/.dsh``, and these tests then depend on a file that exists on the
    developer's machine and nowhere else.
    """
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return Analyzer(client=client, environ={
        'PAPER_ROULETTE_AI_BASE_URL': 'https://mock.invalid/v1',
        'PAPER_ROULETTE_AI_API_KEY': 'test-key',
        'PAPER_ROULETTE_AI_MODEL': 'test-model',
    })


def reply(data, finish='stop'):
    return httpx.Response(200, json={
        'choices': [{'message': {'content': json.dumps(data)}, 'finish_reason': finish}],
        'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}})


def paper():
    return {'key': 'A', 'title': 'Test paper', 'authors': ['Author'], 'year': 2026}


def evidence(pages=1):
    return {'key': 'A', 'coverage': 'fulltext',
            'pages': [{'page': number, 'text': 'A finding is reported.',
                       'label': 'printed %d' % number} for number in range(1, pages + 1)],
            'abstract': '', 'total_pages': pages, 'warnings': [], 'fingerprint': 'hash'}


def test_metadata_only_material_yields_no_structure():
    """An abstract alone has no argument to reconstruct."""
    calls = []

    def handler(request):
        calls.append(json.loads(request.content))
        return reply({'claims': []})

    analyzer = make_analyzer(handler)
    metadata = paper()
    assert analyzer.discover_structure(metadata, [note()], 'metadata', 1, []) == []
    assert calls == [], 'a metadata-only paper must not spend a call on structure'


def test_no_extracts_yields_no_structure():
    analyzer = make_analyzer(lambda r: pytest.fail('must not call'))
    assert analyzer.discover_structure(paper(), [], 'fulltext', 1, []) == []


def test_a_valid_answer_becomes_steps():
    def handler(request):
        return reply({'is_structured': True,
                      'steps': [step('a'), step('b'), step('c')]})

    analyzer = make_analyzer(handler)
    found = analyzer.discover_structure(paper(), [note()], 'fulltext', 1, [])
    assert [item['name'] for item in found] == ['a', 'b', 'c']


def test_is_structured_false_is_respected():
    def handler(request):
        return reply({'is_structured': False, 'steps': [step('a')]})

    analyzer = make_analyzer(handler)
    assert analyzer.discover_structure(paper(), [note()], 'fulltext', 1, []) == []


def test_a_failed_call_is_reported_not_swallowed():
    """Otherwise a broken call and a paper without an argument look alike."""
    def handler(request):
        return httpx.Response(500)

    warnings = []
    analyzer = make_analyzer(handler)
    found = analyzer.discover_structure(paper(), [note()], 'fulltext', 1, [], warnings)
    assert found == []
    assert warnings and '未能还原论文结构' in warnings[0]


def test_no_page_anchors_is_reported_not_silent():
    warnings = []

    def handler(request):
        return reply({'is_structured': True, 'steps': [step('a'), step('b'), step('c')]})

    analyzer = make_analyzer(handler)
    # A note whose claims carry no page at all.
    page_less = {'sections': [{'claims': [{'text': 'x', 'kind': 'source', 'evidence': []}]}]}
    found = analyzer.discover_structure(paper(), [page_less], 'fulltext', 1, [], warnings)
    assert found == []
    assert any('页码锚点' in warning for warning in warnings)


def test_a_huge_extract_set_still_covers_every_extract():
    """Large input is condensed, not cut from the tail.

    Cutting from the tail meant the pass read the opening of the paper and
    called it the structure, so the steps never reached the method or the
    results. Every extract has to be represented for the whole arc to be
    visible.
    """
    seen = {}

    def handler(request):
        payload = json.loads(request.content)
        data = json.loads(payload['messages'][1]['content'])
        seen['extracts'] = len(data['verified_extracts_and_inferences'])
        seen['chars'] = len(payload['messages'][1]['content'])
        seen['first_points'] = data['verified_extracts_and_inferences'][0]['points']
        return reply({'is_structured': True, 'steps': [step('a'), step('b'), step('c')]})

    analyzer = make_analyzer(handler)
    # Many extracts, each with a long claim, spread over many pages.
    fat = []
    for index in range(40):
        fat.append({'title': 'part %d' % index, 'coverage': 'fulltext', 'source_keys': ['A'],
                    'sections': [{'heading': 'h', 'claims': [
                        {'text': 'claim %d. ' % index + 'x' * 3000, 'kind': 'source',
                         'evidence': [citation(index + 1)]}]}]})
    warnings = []
    found = analyzer.discover_structure(paper(), fat, 'fulltext', 40, [], warnings)
    assert found, 'a condensed request should still produce a structure'
    assert seen['chars'] <= analysis.MAX_INPUT_CHARS
    assert seen['extracts'] == 40, 'every extract must be represented, not trimmed away'
    assert warnings == [] or not any('没有可用' in w for w in warnings)


def test_condensing_keeps_the_pages_of_every_extract():
    notes = [{'sections': [{'heading': 'h', 'claims': [
        {'text': 'a claim', 'kind': 'source', 'evidence': [citation(7)]}]}]}]
    condensed = analysis.condense_notes(notes)
    assert condensed[0]['pages'] == [7]
    assert condensed[0]['points'] == ['a claim']


def test_condensing_shortens_the_claims():
    notes = [{'sections': [{'heading': 'h', 'claims': [
        {'text': 'x' * 900, 'kind': 'source', 'evidence': [citation(1)]}]}]}]
    condensed = analysis.condense_notes(notes, per_claim=100)
    assert len(condensed[0]['points'][0]) <= 100


def test_condensing_skips_extracts_with_nothing_to_say():
    notes = [{'sections': [{'heading': 'h', 'claims': []}]}]
    assert analysis.condense_notes(notes) == []


# --- the caption evidence the tool attaches itself ---------------------------

def test_a_claim_naming_a_caption_gets_that_caption():
    citations = [{'label': '图 2', 'key': 'A', 'page': 5,
                  'quote': 'A framework mapped to the structure.', 'source': 'pdf'}]
    attached = analysis.caption_evidence_for('图 2 的图注说该图映射了框架', citations)
    assert attached and attached[0]['page'] == 5
    assert 'label' not in attached[0], 'the label is not part of a citation'


def test_a_claim_merely_mentioning_a_figure_gets_nothing():
    """Attaching the caption there would lend it to a claim about the figure,
    which this tool has not read."""
    citations = [{'label': '图 2', 'key': 'A', 'page': 5, 'quote': 'q', 'source': 'pdf'}]
    assert analysis.caption_evidence_for('如图 2 所示，框架分成三层', citations) == []


def test_a_claim_about_another_figure_gets_nothing():
    citations = [{'label': '图 2', 'key': 'A', 'page': 5, 'quote': 'q', 'source': 'pdf'}]
    assert analysis.caption_evidence_for('图 5 的图注说这是流程', citations) == []


def test_no_citations_means_nothing_attached():
    assert analysis.caption_evidence_for('图 2 的图注说', []) == []
    assert analysis.caption_evidence_for('', [{'label': '图 2'}]) == []


# --- what the report ends up looking like ------------------------------------

def test_the_report_follows_the_discovered_steps():
    def handler(request):
        payload = json.loads(request.content)
        task = str([m.get('content') for m in payload['messages']])
        if '摘取最多' in task:
            return reply({'claims': [{'text': 'a claim', 'kind': 'source',
                                      'evidence': [citation()]}]})
        if '你要还原' in task:
            return reply({'is_structured': True,
                          'steps': [step('先是这里'), step('然后是那里'), step('最后是这样')]})
        return reply({'sections': [{'heading': name, 'claims': [
            {'text': 'a claim', 'kind': 'source', 'evidence': [citation()]}]}
            for name in ('先是这里', '然后是那里', '最后是这样', CHECK_SECTION)]})

    analyzer = make_analyzer(handler)
    result = analyzer.analyze(paper(), evidence())
    headings = [section['heading'] for section in result['sections']]
    assert headings == ['先是这里', '然后是那里', '最后是这样', CHECK_SECTION]
    assert [item['name'] for item in result['structure']] == ['先是这里', '然后是那里', '最后是这样']
    assert not any(heading in PAPER_HEADINGS for heading in headings)


def test_without_a_structure_the_fixed_dimensions_still_apply():
    """The old behaviour is the fallback, not the default."""
    def handler(request):
        payload = json.loads(request.content)
        task = str([m.get('content') for m in payload['messages']])
        if '摘取最多' in task:
            return reply({'claims': [{'text': 'a claim', 'kind': 'source',
                                      'evidence': [citation()]}]})
        if '你要还原' in task:
            return reply({'is_structured': False, 'steps': []})
        return reply({'sections': [{'heading': heading, 'claims': [
            {'text': 'a claim', 'kind': 'source', 'evidence': [citation()]}]}
            for heading in PAPER_HEADINGS]})

    analyzer = make_analyzer(handler)
    result = analyzer.analyze(paper(), evidence())
    assert [section['heading'] for section in result['sections']] == list(PAPER_HEADINGS)
    assert result['structure'] == []
