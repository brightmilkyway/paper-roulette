"""The plan's §23 acceptance criteria, held as tests rather than as prose.

Each criterion in the proposal names what "done" means. A criterion with no test
is a claim, and the failure mode this guards against is quiet: the code drifts,
the document keeps saying the criterion is met, and nobody notices because
nobody was checking the document against anything.

This file does not re-test those behaviours — they have their own tests. What it
checks is that each criterion still has at least one test defending it by name,
so a criterion cannot become decorative. If a defending test is renamed or
deleted, this fails and says which criterion lost its defence.
"""
import subprocess
import sys

import pytest

from paper_roulette import evaluation_protocol as ep

#: criterion -> the test names that defend it. Kept as substrings so a test can
#: grow a suffix without breaking the map, but specific enough that a rename to
#: something unrelated is noticed.
DEFENCES: dict[str, tuple[str, ...]] = {
    'profile_identification': (
        'test_one_paper_can_be_several_things_at_once',
        'test_an_empty_axis_is_a_valid_answer',
        'test_an_out_of_range_confidence_does_not_become_certainty',
    ),
    'argument_units_not_confused': (
        'test_an_inferred_author_position_is_never_a_source',
        'test_a_system_synthesis_is_an_inference_even_with_evidence',
        'test_projection_names_the_author_only_where_a_quote_verifies',
    ),
    'evidence_traceability': (
        'test_ledger_fills_fields_only_from_verifiable_quotes',
        'test_a_source_claim_without_verified_evidence_fails_a_gate',
    ),
    'argument_relations': (
        'test_edges_are_added_over_the_nodes_that_exist',
        'test_every_relation_carries_a_criterion',
        'test_two_revision_layers_on_one_pair_are_refused',
    ),
    'synthesis_no_manufactured_controversy': (
        'test_a_pair_judged_not_comparable_cannot_return_as_a_disagreement',
        'test_complementary_findings_are_not_a_disagreement',
        'test_not_comparable_is_not_an_edge',
    ),
    'cross_disciplinary_fit': (
        'test_a_philosophical_paper_is_not_read_for_a_sample_size',
        'test_fields_that_do_not_apply_are_recorded_rather_than_omitted',
        'test_the_dimensions_differ_between_traditions',
    ),
    'migration_keeps_evidence': (
        'test_migration_does_not_lose_evidence_or_pages',
        'test_a_grounded_field_becomes_present_and_keeps_its_quote',
        'test_a_step_keeps_its_substance_when_its_role_is_cleared',
    ),
    'auditability': (
        'test_timeout_retries_once_with_safe_audit',
        'test_the_classification_is_a_stage_of_its_own',
    ),
}


@pytest.fixture(scope='module')
def collected():
    """Every test function name in the suite."""
    out = subprocess.run([sys.executable, '-m', 'pytest', 'tests', '-q',
                          '--collect-only', '--no-header'],
                         capture_output=True, text=True,
                         cwd=str(__import__('pathlib').Path(__file__).parent.parent))
    return {line.rsplit('::', 1)[-1] for line in out.stdout.splitlines() if '::' in line}


@pytest.mark.parametrize('criterion,defences', sorted(DEFENCES.items()))
def test_every_acceptance_criterion_still_has_a_defending_test(criterion, defences, collected):
    found = [name for name in defences if name in collected]
    assert found, ('the acceptance criterion %r has lost every test that defended '
                   'it: %s' % (criterion, ', '.join(defences)))


def test_every_mechanical_gate_is_named_and_checked():
    """The proposal's five release gates must exist by name."""
    assert set(ep.GATES) == {
        'sourced_claims_verified', 'no_invented_citations', 'schema_valid',
        'no_truncated_output_adopted', 'coverage_stated'}


def test_the_gates_are_all_evaluated_by_check_gates():
    """Naming a gate is not checking it."""
    result = ep.check_gates({})
    assert set(result['gates']) == set(ep.GATES)


def test_no_numeric_threshold_is_set_before_a_baseline_exists():
    """The proposal forbids inventing accuracy thresholds, so this asserts the
    project has not."""
    state = ep.readiness()
    assert state['thresholds_set'] is False
    assert state['baseline_exists'] is False
