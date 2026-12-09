"""The evaluation protocol, as something that can be run.

A specification that has never been executed is a wish. These tests hold the
parts that can be mechanical: a corpus cannot quietly violate its own coverage
rules, a licence cannot be assumed from being downloadable, and a release
cannot pass the gates while a sourced claim has no verified evidence.
"""
import json
from pathlib import Path

import pytest

from paper_roulette import evaluation_protocol as ep

CORPUS_PATH = Path(__file__).resolve().parent.parent / 'docs' / 'evaluation-corpus.json'


# --- the corpus rules -------------------------------------------------------

def test_the_repository_corpus_manifest_is_valid_json():
    """It is a checked-in artefact, so it must at least parse."""
    loaded = json.loads(CORPUS_PATH.read_text(encoding='utf-8'))
    assert isinstance(loaded, dict)
    assert 'papers' in loaded


def test_the_repository_corpus_is_honest_about_being_empty():
    """The state is 'not started', and the manifest says so rather than
    looking like a filled corpus that happens to fail."""
    loaded = ep.load_manifest(CORPUS_PATH)
    check = ep.check_manifest(loaded)
    if check['total'] == 0:
        assert check['ok'] is False
        assert loaded['generated_on'] is None


def test_a_missing_manifest_reads_as_empty_rather_than_raising():
    """The protocol has not been executed; that is not an error."""
    loaded = ep.load_manifest('no/such/file.json')
    assert loaded['papers'] == []


def test_an_undeclared_licence_is_a_problem():
    """Publicly downloadable is not the same as usable."""
    check = ep.check_manifest({'papers': [{'title': 'X', 'category': 'philosophy',
                                           'full_text': True,
                                           'licence_source': 'https://example.org'}]})
    assert any('不等于可以使用' in problem for problem in check['problems'])


def test_a_licence_without_a_source_is_a_problem():
    """A conclusion nobody can trace is not a record."""
    check = ep.check_manifest({'papers': [{'title': 'X', 'category': 'philosophy',
                                           'full_text': True, 'licence': 'CC-BY-4.0'}]})
    assert any('从哪里读到' in problem for problem in check['problems'])


def test_an_abstract_only_paper_is_refused():
    check = ep.check_manifest({'papers': [{'title': 'X', 'category': 'philosophy',
                                           'full_text': False, 'licence': 'CC-BY-4.0',
                                           'licence_source': 'https://example.org'}]})
    assert any('完整文本' in problem for problem in check['problems'])


def test_a_category_outside_the_coverage_table_is_flagged():
    check = ep.check_manifest({'papers': [{'title': 'X', 'category': 'astrology',
                                           'full_text': True, 'licence': 'CC-BY-4.0',
                                           'licence_source': 'u'}]})
    assert any('不在覆盖表内' in problem for problem in check['problems'])


def test_every_category_below_its_minimum_is_named():
    check = ep.check_manifest({'papers': []})
    for name in ep.REQUIRED_CATEGORIES.values():
        assert any(name in problem for problem in check['problems']), name


def test_reviews_must_span_more_than_one_type():
    """A corpus of only systematic reviews cannot test the P7 field design."""
    papers = [{'title': 'R%d' % n, 'category': 'review', 'review_type': 'systematic',
               'full_text': True, 'licence': 'CC-BY-4.0', 'licence_source': 'u'}
              for n in range(4)]
    check = ep.check_manifest({'papers': papers})
    assert any('综述只覆盖了' in problem for problem in check['problems'])


def test_reviews_must_include_one_without_a_search_string():
    papers = [{'title': 'R%d' % n, 'category': 'review', 'review_type': kind,
               'full_text': True, 'licence': 'CC-BY-4.0', 'licence_source': 'u'}
              for n, kind in enumerate(('systematic', 'meta-analysis', 'scoping'))]
    check = ep.check_manifest({'papers': papers})
    assert any('不需要检索式' in problem for problem in check['problems'])


def test_a_corpus_that_meets_the_rules_passes():
    papers = []
    per = 4
    for index, category in enumerate(ep.REQUIRED_CATEGORIES):
        for n in range(per):
            row = {'title': '%s %d' % (category, n), 'category': category,
                   'full_text': True, 'licence': 'CC-BY-4.0', 'licence_source': 'https://x'}
            if category == 'review':
                row['review_type'] = ('narrative', 'systematic', 'meta-analysis',
                                      'scoping')[n]
            papers.append(row)
    check = ep.check_manifest({'papers': papers})
    assert check['ok'], check['problems']
    assert check['total'] == len(ep.REQUIRED_CATEGORIES) * per
    assert 'narrative' in check['review_kinds']


def test_too_many_papers_is_also_a_problem():
    papers = [{'title': 'X%d' % n, 'category': 'philosophy', 'full_text': True,
               'licence': 'CC-BY-4.0', 'licence_source': 'u'} for n in range(61)]
    assert any('超过上限' in problem for problem in ep.check_manifest({'papers': papers})['problems'])


# --- errors are recorded, never scored --------------------------------------

def test_an_error_record_carries_what_the_protocol_asks_for():
    record = ep.error_record('attribution', 'S1', paper='AB12',
                             detail='把推断标成了作者观点',
                             corrected='已降级为 inference', reproducible=True)
    assert record['type_name'] == ep.ERROR_TYPES['attribution']
    assert record['severity'] == 'S1'
    assert record['corrected']
    assert record['reproducible'] is True


def test_an_error_record_has_no_score_field():
    """A total score is the wrong instrument, and the protocol says why."""
    record = ep.error_record('profile', 'S2')
    assert not any(word in record for word in ('score', 'points', 'grade', 'overall'))


def test_an_unknown_severity_becomes_the_least_alarming_one():
    assert ep.error_record('profile', 'S9')['severity'] == 'S3'
    assert ep.error_record('profile', '')['severity'] == 'S3'


def test_the_summary_counts_by_type_and_severity_not_as_a_total():
    records = [ep.error_record('profile', 'S1'), ep.error_record('profile', 'S3'),
               ep.error_record('relation', 'S4', reproducible=False)]
    summary = ep.summarise_errors(records)
    assert summary['total'] == 3
    assert summary['by_type']['profile'] == 2
    assert summary['by_severity']['S1'] == 1
    assert summary['wrong_conclusion'] == 1
    assert summary['not_reproducible'] == 1
    assert '不是评分' in summary['note']
    assert 'score' not in summary


# --- the mechanical gates ---------------------------------------------------

def report(**overrides):
    base = {
        'kind': 'paper', 'schema_version': '2.0', 'coverage': 'fulltext',
        'source_keys': ['A'],
        'argument_graph': {'nodes': [], 'edges': []},
        'ledger': {'schema_version': '2.0', 'fields': {}},
        'audit': {'requests': []},
        'warnings': [],
        'sections': [{'heading': 'H', 'claims': [
            {'text': 'a claim', 'kind': 'source',
             'evidence': [{'key': 'A', 'page': 1, 'quote': 'q', 'source': 'pdf',
                           'verified': True}]}]}],
    }
    base.update(overrides)
    return base


def test_a_clean_report_passes_every_gate():
    result = ep.check_gates(report())
    assert result['ok'], result['failed']
    assert set(result['gates']) == set(ep.GATES)


def test_a_source_claim_without_verified_evidence_fails_a_gate():
    broken = report(sections=[{'heading': 'H', 'claims': [
        {'text': 'unsupported', 'kind': 'source', 'evidence': []}]}])
    result = ep.check_gates(broken)
    assert result['ok'] is False
    assert 'sourced_claims_verified' in result['failed']


def test_an_unverified_evidence_entry_fails_a_gate():
    broken = report(sections=[{'heading': 'H', 'claims': [
        {'text': 'x', 'kind': 'source',
         'evidence': [{'key': 'A', 'page': 1, 'quote': 'q', 'source': 'pdf'}]}]}])
    assert 'sourced_claims_verified' in ep.check_gates(broken)['failed']


def test_a_citation_of_a_key_outside_the_batch_fails_a_gate():
    broken = report(sections=[{'heading': 'H', 'claims': [
        {'text': 'x', 'kind': 'source',
         'evidence': [{'key': 'GHOST', 'page': 1, 'quote': 'q', 'source': 'pdf',
                       'verified': True}]}]}])
    assert 'no_invented_citations' in ep.check_gates(broken)['failed']


def test_a_ledger_without_a_schema_version_fails_a_gate():
    broken = report(ledger={'fields': {}})
    assert 'schema_valid' in ep.check_gates(broken)['failed']


def test_a_single_paper_report_without_a_graph_fails_a_gate():
    broken = report()
    del broken['argument_graph']
    assert 'schema_valid' in ep.check_gates(broken)['failed']


def test_an_adopted_truncated_answer_fails_a_gate():
    broken = report(audit={'requests': [{'stage': 'paper:final',
                                         'finish_reason': 'length'}]})
    assert 'no_truncated_output_adopted' in ep.check_gates(broken)['failed']


def test_a_retried_truncation_is_not_a_failure():
    """The analysis retries a length-stopped answer; the retry is the point."""
    fine = report(audit={'requests': [{'stage': 'paper:final',
                                       'finish_reason': 'length', 'retried': True}]})
    assert 'no_truncated_output_adopted' not in ep.check_gates(fine)['failed']


def test_low_coverage_must_be_stated_in_the_report():
    quiet = report(coverage='abstract', warnings=[])
    assert 'coverage_stated' in ep.check_gates(quiet)['failed']
    stated = report(coverage='abstract', warnings=['仅基于摘要/元数据：……'])
    assert 'coverage_stated' not in ep.check_gates(stated)['failed']


def test_the_gates_do_not_vary_by_profile():
    """The protocol says the gates are the same for every research type."""
    import inspect
    signature = inspect.signature(ep.check_gates)
    assert 'profile' not in signature.parameters


# --- readiness --------------------------------------------------------------

def test_readiness_does_not_claim_a_baseline_that_does_not_exist():
    state = ep.readiness()
    assert state['baseline_exists'] is False
    assert state['thresholds_set'] is False
    assert state['corpus_papers'] == 0
    assert '尚未建立人工基线' in state['note']


def test_readiness_counts_rather_than_scoring():
    """A percentage would invite the reader to think the rest is more of the
    same, when what is missing is a corpus that does not exist yet."""
    state = ep.readiness()
    assert 'percent' not in state and 'progress' not in state
    assert isinstance(state['categories_covered'], int)
    assert state['categories_required'] == len(ep.REQUIRED_CATEGORIES)


def test_readiness_notices_a_baseline_once_verification_exists():
    state = ep.readiness(verifications=[ep.error_record('profile', 'S2')])
    assert state['baseline_exists'] is True
    assert state['verification_records'] == 1


def test_readiness_runs_the_gates_over_given_reports():
    state = ep.readiness(reports=[report()])
    assert state['reports_gate_checked'] == 1
    assert state['reports_passing_gates'] == 1
