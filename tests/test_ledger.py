"""Tests for the evidence ledger.

No HTTP client is ever constructed here: the ledger works on plain dicts, so
the tests never touch the network.
"""
import json
import re

import pytest

from paper_roulette.analysis import _sections
from paper_roulette import profile_fields
from paper_roulette.ledger import (
    FIELD_SPECS, PAPER_KINDS, build_ledger, classify_paper, field_names_for,
    ledger_to_analysis_card, slice_evidence,
)


def norm(text):
    return re.sub(r'\s+', ' ', text).strip()


PAGE1 = (
    "This paper examines how students negotiate feedback from an AI writing "
    "assistant in first-year composition courses. We draw on the framework of "
    "process-oriented writing instruction to account for the observed patterns. "
    "We define feedback uptake as the extent to which a student revises a draft "
    "after reading an automated comment from the assistant."
)

PAGE2 = (
    "The study took place at a large public university in the north of England. "
    "We collected 180 written drafts and 42 interviews over two terms in 2023. "
    "We conducted semi-structured interviews with undergraduate students. "
    "The unit of analysis is the individual student draft. "
    "Each interview was coded using a scheme of four categories developed for "
    "this study. Our results show that students treated the assistant as a "
    "co-author rather than as an evaluator. We assume that students were willing "
    "to report their own uncertainty during the interviews. "
    "We acknowledge several limitations: the sample is small and the findings "
    "may not generalise to other disciplines."
)

ABSTRACT = ("We collected interviews with 42 undergraduates to examine how "
            "students negotiate feedback produced by an automated writing assistant.")


def evidence(pages=(PAGE1, PAGE2), abstract='', coverage='fulltext'):
    result = {'key': 'A', 'coverage': coverage,
              'pages': [{'page': number, 'text': text, 'label': 'PDF 物理页 %d' % number}
                        for number, text in enumerate(pages, 1)],
              'abstract': abstract, 'total_pages': len(pages),
              'warnings': [], 'fingerprint': 'hash'}
    return result


def paper(title='Test paper', key='A', **extra):
    data = {'key': key, 'title': title, 'authors': ['Author'], 'year': 2026}
    data.update(extra)
    return data


def corpus(evidence_dict):
    """Every verbatim place a quote is allowed to come from."""
    texts = []
    for page in evidence_dict.get('pages') or []:
        texts.append(('pdf', page['page'], norm(page['text'])))
    if evidence_dict.get('abstract'):
        texts.append(('abstract', None, norm(evidence_dict['abstract'])))
    return texts


def quote_is_real(quote, source, page, evidence_dict):
    for item_source, item_page, text in corpus(evidence_dict):
        if item_source == source and item_page == page:
            return norm(quote) in text
    return False


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------

def test_paper_kinds_and_field_specs_are_complete():
    assert PAPER_KINDS == ('theoretical', 'empirical', 'method', 'review', 'unknown')
    assert set(FIELD_SPECS) == set(PAPER_KINDS)
    for kind, fields in FIELD_SPECS.items():
        assert fields, kind
        assert len(set(fields)) == len(fields), kind
        assert all(f.replace('_', '').isalnum() for f in fields)


def test_classify_empirical_paper():
    kind = classify_paper(
        paper('How students negotiate AI feedback: evidence from 42 interviews'),
        evidence(abstract=ABSTRACT))
    assert kind == 'empirical'


def test_classify_theoretical_paper():
    kind = classify_paper(
        paper('Rethinking Authorship in AI-Generated Poetry'),
        evidence(abstract='We argue that authorship is a distributed practice '
                          'rather than a property of a single agent.'))
    assert kind == 'theoretical'


def test_classify_method_paper():
    kind = classify_paper(
        paper('A Transformer-Based Method for Detecting Rhetorical Moves'),
        evidence(abstract='We propose a method that encodes rhetorical moves '
                          'as token labels and evaluates it on student essays.'))
    assert kind == 'method'


def test_classify_review_paper():
    kind = classify_paper(
        paper('A Systematic Review of Multimodal Learning in the Humanities'),
        evidence(abstract='This review synthesises 42 studies on multimodal '
                          'learning published between 2005 and 2025.'))
    assert kind == 'review'


def test_classify_returns_unknown_when_there_is_nothing_to_go_on():
    assert classify_paper(paper('Notes on a Problem'), {'key': 'A', 'pages': []}) == 'unknown'


def test_classify_returns_unknown_on_an_ambiguous_title():
    """Two kinds fit equally well, so the answer is 'unknown', not a guess."""
    assert classify_paper(paper('A Study of Methods'), {'key': 'A', 'pages': []}) == 'unknown'


def test_classify_is_json_serialisable():
    assert json.dumps(classify_paper(paper('A Study of Methods'), {})) in json.dumps('unknown')


# ---------------------------------------------------------------------------
# The ledger
# ---------------------------------------------------------------------------

def test_ledger_fills_fields_only_from_verifiable_quotes():
    ev = evidence(abstract=ABSTRACT)
    ledger = build_ledger(paper('How students negotiate AI feedback'), ev)
    assert ledger['kind'] == 'empirical'
    assert ledger['coverage'] == 'fulltext'
    assert ledger['paper_key'] == 'A'
    # The field set comes from the profile the kind maps onto, plus the
    # standards recorded as inapplicable.
    assert set(ledger['fields']) == set(field_names_for('empirical')) | set(
        profile_fields.inapplicable_for('empirical'))

    grounded = [name for name, entry in ledger['fields'].items() if entry['status'] == 'present']
    assert grounded, 'the fake evidence should light up at least one field'
    for name in grounded:
        entry = ledger['fields'][name]
        assert entry['value'], name
        assert entry['evidence'], name
        for item in entry['evidence']:
            assert item['key'] == 'A'
            assert item['source'] in ('pdf', 'abstract')
            assert quote_is_real(item['quote'], item['source'], item['page'], ev), (name, item)


def test_ledger_uses_the_profiles_field_set_when_given_one():
    """A philosophy paper is not read for a sample size."""
    ev = evidence(abstract=ABSTRACT)
    ledger = build_ledger(paper(), ev, profile='philosophical_normative')
    assert 'philosophical_question' in ledger['fields']
    assert 'sample_data' not in ledger['fields']
    assert 'experimental_design' not in [
        name for name, entry in ledger['fields'].items()
        if entry['status'] != 'not_applicable']


def test_fields_that_do_not_apply_are_recorded_rather_than_omitted():
    """「不适用」 is a finding; a missing row is not.

    Without this, a reader seeing no sample-size row cannot tell whether the
    tool judged it inapplicable, forgot to ask, or failed to find it.
    """
    ev = evidence(abstract=ABSTRACT)
    ledger = build_ledger(paper(), ev, profile='philosophical_normative')
    for name in profile_fields.inapplicable_for('philosophical_normative'):
        entry = ledger['fields'].get(name)
        assert entry is not None, name
        assert entry['status'] == 'not_applicable', name


def test_ledger_fills_every_field_the_fixture_carries():
    """The fixture was written for the old empirical field set, not the new one.

    So the assertion is not "all eleven profile fields are filled" — the
    fixture text does not carry a hypotheses statement or an alternative
    explanation. What it does show is that the profile's fields are the ones
    being looked for, and that every one of them ends in a definite status
    rather than a blank.
    """
    ev = evidence(abstract=ABSTRACT)
    ledger = build_ledger(paper('How students negotiate AI feedback'), ev)
    assert set(ledger['fields']) >= set(field_names_for('empirical'))
    for name, entry in ledger['fields'].items():
        assert entry['status'] in ('present', 'not_applicable', 'not_found',
                                   'not_reported', 'source_incomplete', 'uncertain'), name
        if entry['status'] == 'present':
            assert entry['evidence'], name
    # The fixture does carry these, so the routing must have asked for them.
    assert ledger['fields']['research_question']['status'] == 'present'
    assert ledger['fields']['sample_data']['status'] == 'present'
    assert ledger['fields']['analysis_method']['status'] == 'present'
    assert ledger['filled'] == ledger['total'] - ledger['status_counts']['not_applicable'] \
        - sum(1 for entry in ledger['fields'].values()
              if entry['status'] not in ('present', 'not_applicable'))
    assert ledger['coverage_ratio'] == round(
        ledger['filled'] / ledger['total'], 4)


def test_ledger_pages_are_real_physical_pages_and_abstract_has_none():
    ev = evidence(abstract=ABSTRACT)
    ledger = build_ledger(paper(), ev)
    real_pages = {page['page'] for page in ev['pages']}
    for entry in ledger['fields'].values():
        for item in entry['evidence']:
            if item['source'] == 'pdf':
                assert item['page'] in real_pages
            else:
                assert item['page'] is None


def test_ledger_leaves_unsupported_fields_empty():
    """A field with no quote is empty, and says which kind of empty it is.

    With full text and no match, the honest answer is `not_reported` — the
    author did not write it. That is a different claim from `not_found` or
    `source_incomplete`, and the point of the six-value vocabulary is that a
    reader can tell them apart.
    """
    ev = evidence(pages=(PAGE1,), abstract='')
    ledger = build_ledger(paper(), ev)
    empty = [name for name, entry in ledger['fields'].items()
             if entry['status'] not in ('present', 'not_applicable')]
    assert empty, 'fields without evidence must stay empty'
    for name in empty:
        entry = ledger['fields'][name]
        assert entry['value'] == ''
        assert entry['evidence'] == []
        assert entry['status'] == 'not_reported', name


def test_the_status_distinguishes_not_reported_from_material_we_could_not_read():
    """The whole point of the six-value vocabulary, asserted directly.

    Full text with no match means the author did not report it. Abstract-only
    material with no match means we could not tell — claiming the author
    omitted something would be a claim the material cannot support.
    """
    full = build_ledger(paper(), evidence(pages=(PAGE1,), abstract=''))
    abstract_only = build_ledger(paper(), {
        'key': 'A', 'coverage': 'abstract', 'pages': [], 'abstract': ABSTRACT,
        'total_pages': None, 'warnings': [], 'fingerprint': 'hash'})

    def statuses(ledger):
        return {entry['status'] for entry in ledger['fields'].values()}

    assert 'source_incomplete' in statuses(abstract_only)
    assert statuses(abstract_only) & {'not_reported'} == set(), \
        'abstract-only material must never claim the author did not report something'
    assert 'source_incomplete' not in statuses(full), \
        'with full text, a missing field is a fact about the paper, not about the material'


def test_ledger_coverage_ratio_is_correct():
    ev = evidence(abstract=ABSTRACT)
    ledger = build_ledger(paper(), ev)
    assert ledger['total'] == len(ledger['fields'])
    assert ledger['filled'] == sum(1 for entry in ledger['fields'].values()
                                   if entry['status'] == 'present')
    assert ledger['coverage_ratio'] == round(ledger['filled'] / ledger['total'], 4)


def test_ledger_on_abstract_only_is_honest_about_coverage():
    ev = {'key': 'A', 'coverage': 'abstract', 'pages': [], 'abstract': ABSTRACT,
          'total_pages': None, 'warnings': [], 'fingerprint': 'hash'}
    ledger = build_ledger(paper(), ev)
    assert ledger['coverage'] == 'abstract'
    assert ledger['filled'] <= 2, 'an abstract alone cannot support a whole portrait'
    assert ledger['coverage_ratio'] < 0.5
    assert any('摘要' in w for w in ledger['warnings'])
    for entry in ledger['fields'].values():
        if entry['status'] == 'present':
            for item in entry['evidence']:
                assert item['source'] == 'abstract'
                assert item['page'] is None


def test_ledger_on_metadata_only_marks_everything_material_insufficient():
    ev = {'key': 'A', 'coverage': 'metadata', 'pages': [], 'abstract': '',
          'total_pages': None, 'warnings': [], 'fingerprint': 'hash'}
    ledger = build_ledger(paper(), ev)
    assert ledger['filled'] == 0
    assert ledger['coverage_ratio'] == 0.0
    # `not_applicable` fields stay inapplicable — the material being thin does
    # not make a standard apply to this kind of research.
    judged = {name: entry['status'] for name, entry in ledger['fields'].items()
              if entry['status'] != 'not_applicable'}
    assert judged and all(status == 'source_incomplete' for status in judged.values())
    assert all(entry['value'] == '' for entry in ledger['fields'].values())
    assert any('元数据' in w for w in ledger['warnings'])


def test_ledger_is_json_serialisable():
    ledger = build_ledger(paper(), evidence(abstract=ABSTRACT))
    assert json.loads(json.dumps(ledger, ensure_ascii=False)) == ledger


def test_ledger_survives_a_broken_analyzer_without_network():
    class Broken:
        def analyze(self, paper, evidence, question=''):
            raise RuntimeError('no model here')

    ledger = build_ledger(paper(), evidence(abstract=ABSTRACT), analyzer=Broken())
    assert ledger['filled'] >= 1
    assert any('AI 抽取失败' in w for w in ledger['warnings'])


def test_ledger_uses_an_analyzer_only_after_verifying_its_quotes():
    class Fake:
        def analyze(self, paper, evidence, question=''):
            return {'sections': [
                {'heading': '核心问题', 'claims': [
                    {'text': '研究问题是学生如何处理自动反馈。',
                     'kind': 'source',
                     'evidence': [{'key': 'A', 'page': 1, 'source': 'pdf',
                                   'quote': 'This paper examines how students negotiate feedback'}]},
                    {'text': '另一条声称：作者定义了反馈采纳。',
                     'kind': 'source',
                     'evidence': [{'key': 'A', 'page': 1, 'source': 'pdf',
                                   'quote': 'a sentence that is not in the paper at all'}]},
                ]}]}

    ev = evidence(abstract=ABSTRACT)
    ledger = build_ledger(paper(), ev, analyzer=Fake())
    question = ledger['fields']['research_question']
    assert question['status'] == 'present'
    for item in question['evidence']:
        assert quote_is_real(item['quote'], item['source'], item['page'], ev)


# ---------------------------------------------------------------------------
# Projection onto the analysis card shape
# ---------------------------------------------------------------------------

def test_analysis_card_shape_is_accepted_by_sections():
    ev = evidence(abstract=ABSTRACT)
    ledger = build_ledger(paper(), ev)
    card = ledger_to_analysis_card(ledger)
    assert card['kind'] == 'paper'
    assert card['source_keys'] == ['A']

    warnings = []

    def verify(citation):
        if citation is None:
            return None
        if quote_is_real(citation['quote'], citation['source'], citation['page'], ev):
            return citation
        return None

    headings = [section['heading'] for section in card['sections']]
    sections = _sections({'sections': card['sections']}, verify, warnings, headings)
    assert len(sections) == len(headings)
    for section in sections:
        assert section['claims']
        for claim in section['claims']:
            assert claim['kind'] in ('source', 'inference', 'uncertain')
            assert isinstance(claim['text'], str) and claim['text']
            for item in claim['evidence']:
                assert item['verified'] is True
                assert item['source'] in ('pdf', 'abstract')
    assert any(section['claims'][0]['kind'] == 'source' for section in sections)


def test_analysis_card_keeps_empty_fields_as_uncertain():
    ledger = build_ledger(paper(), evidence(pages=(PAGE1,), abstract=''))
    card = ledger_to_analysis_card(ledger)
    kinds = {claim['kind'] for section in card['sections'] for claim in section['claims']}
    assert 'uncertain' in kinds
    for section in card['sections']:
        for claim in section['claims']:
            if claim['kind'] == 'uncertain':
                assert claim['evidence'] == []


# ---------------------------------------------------------------------------
# Fair slicing
# ---------------------------------------------------------------------------

def make_batch(count):
    mapping = {}
    for index in range(count):
        key = 'P%02d' % index
        mapping[key] = {
            'key': key, 'coverage': 'fulltext',
            'pages': [{'page': 1, 'text': 'First sentence about the study of %s. ' % key
                                     + 'Second sentence with findings about %s.' % key,
                       'label': 'PDF 物理页 1'}],
            'abstract': '', 'total_pages': 1, 'warnings': [], 'fingerprint': key}
    return mapping


def test_slice_evidence_does_not_starve_any_paper():
    batch = make_batch(30)
    keys = sorted(batch)
    slices = slice_evidence(batch, keys, per_paper=2)
    assert len(slices) <= 30 * 2
    covered = {row['key'] for row in slices}
    assert covered == set(keys), 'every paper must get a slice'
    counts = {key: sum(1 for row in slices if row['key'] == key) for key in keys}
    assert max(counts.values()) - min(counts.values()) <= 1


def test_slice_evidence_is_stable_and_sorted():
    batch = make_batch(30)
    keys = sorted(batch)
    first = slice_evidence(batch, keys, per_paper=2)
    second = slice_evidence(batch, keys, per_paper=2)
    assert first == second
    assert first == sorted(first, key=lambda row: (row['key'],
                                                   row['page'] if row['page'] is not None else 0))


def test_slice_evidence_prefers_the_dimension_when_asked():
    batch = {'A': {'key': 'A', 'coverage': 'fulltext',
                   'pages': [{'page': 1,
                              'text': 'The corpus was assembled from three archives. '
                                      'We operationalise the construct with two scales.'}],
                   'abstract': '', 'total_pages': 1, 'warnings': [], 'fingerprint': 'A'},
              'B': {'key': 'B', 'coverage': 'fulltext',
                   'pages': [{'page': 1, 'text': 'Nothing relevant here at all.'}],
                   'abstract': '', 'total_pages': 1, 'warnings': [], 'fingerprint': 'B'}}
    slices = slice_evidence(batch, ['A', 'B'], per_paper=1, dimension='operationalise')
    by_key = {row['key']: row['quote'] for row in slices}
    assert 'operationalise' in by_key['A']
    assert 'Nothing relevant' in by_key['B']


def test_slice_evidence_quotes_are_verbatim():
    batch = make_batch(3)
    slices = slice_evidence(batch, sorted(batch), per_paper=2)
    for row in slices:
        source = batch[row['key']]
        assert row['source'] == 'pdf'
        assert norm(row['quote']) in norm(source['pages'][0]['text'])
        assert row['page'] == 1
        assert row['key'] in ('P00', 'P01', 'P02')
