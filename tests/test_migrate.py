"""Reading v1 records without rewriting them.

The migration is an interpretation, not an edit. These tests pin the two things
that make that safe: old records keep everything they had, and the parts that
were ambiguous stay visibly unresolved rather than being filled in.
"""
from paper_roulette import migrate as m


def v1_ledger(**fields):
    return {
        'paper_key': 'AB12', 'title': 'A Study', 'kind': 'empirical',
        'coverage': 'fulltext',
        'fields': {name: {'value': value[0], 'status': value[1],
                          'evidence': value[2] if len(value) > 2 else []}
                   for name, value in fields.items()},
        'warnings': [],
    }


QUOTE = [{'key': 'AB12', 'page': 2, 'quote': 'verbatim', 'source': 'pdf'}]


# --- version detection ------------------------------------------------------

def test_a_record_without_a_version_is_v1():
    assert m.version_of({}) == m.V1
    assert m.is_v1({'kind': 'empirical'})
    assert not m.is_v1({'schema_version': '2.0'})


def test_a_v2_record_is_recognised():
    assert m.version_of({'schema_version': '2.0'}) == m.V2
    assert not m.is_v1({'schema_version': '2.0'})


# --- fields -----------------------------------------------------------------

def test_a_grounded_field_becomes_present_and_keeps_its_quote():
    ledger = m.migrate_ledger(v1_ledger(research_question=('v', 'grounded', QUOTE)))
    field = ledger['fields']['research_question']
    assert field['status'] == 'present'
    assert field['evidence'][0]['quote'] == 'verbatim'
    assert field['needs_review'] is False


def test_an_ambiguous_field_is_marked_for_review_rather_than_guessed():
    """`no_evidence` never said which of two facts it meant."""
    ledger = m.migrate_ledger(v1_ledger(method=('', 'no_evidence')))
    field = ledger['fields']['method']
    assert field['status'] == 'uncertain'
    assert field['needs_review'] is True
    assert ledger['needs_review'] is True


def test_an_uncertain_field_is_not_marked_for_review():
    """It already said what it meant; there is nothing to check."""
    ledger = m.migrate_ledger(v1_ledger(gaps=('a value', 'uncertain')))
    assert ledger['fields']['gaps']['needs_review'] is False


def test_migration_does_not_lose_evidence_or_pages():
    ledger = m.migrate_ledger(v1_ledger(research_question=('v', 'grounded', QUOTE)))
    assert ledger['fields']['research_question']['evidence'][0]['page'] == 2


def test_a_field_that_was_not_a_dict_becomes_an_empty_reviewed_one():
    ledger = m.migrate_ledger({'fields': {'method': 'nonsense'}})
    assert ledger['fields']['method']['status'] == 'uncertain'
    assert ledger['fields']['method']['needs_review'] is True


def test_the_filled_count_uses_the_new_vocabulary():
    ledger = m.migrate_ledger(v1_ledger(
        research_question=('v', 'grounded', QUOTE), method=('', 'no_evidence')))
    assert ledger['filled'] == 1
    assert ledger['total'] == 2


def test_migrating_a_v2_ledger_changes_nothing_material():
    v2 = {'schema_version': '2.0', 'paper_key': 'AB12',
          'fields': {'method': {'value': 'v', 'status': 'present', 'evidence': QUOTE}}}
    ledger = m.migrate_ledger(v2)
    assert ledger['migrated'] is False
    assert ledger['fields']['method']['value'] == 'v'
    assert not any('迁移所得' in w for w in ledger['warnings'])


# --- coverage ---------------------------------------------------------------

def test_a_coverage_string_becomes_an_object_without_inventing_page_counts():
    ledger = m.migrate_ledger(v1_ledger())
    coverage = ledger['coverage_object']
    assert coverage['full_text'] is True
    assert coverage['pages_read'] is None
    assert coverage['total_pages'] is None


# --- steps ------------------------------------------------------------------

def test_a_step_keeps_its_substance_when_its_role_is_cleared():
    """The old role vocabulary does not line up with the new one."""
    for old_role in ('OWN', 'AIM', 'BACKGROUND', 'CONTRAST', 'OTHER', 'BASIS', 'TEXTUAL'):
        steps = m.migrate_steps([{'order': 1, 'name': '提出框架', 'pages': [2],
                                  'role': old_role, 'does': '做了什么'}])
        step = steps[0]
        assert step['name'] == '提出框架'
        assert step['pages'] == [2]
        assert step['does'] == '做了什么'
        assert step['role'] == '', old_role
        assert step['role_needs_review'] is True, old_role


def test_a_step_with_a_current_role_keeps_it():
    steps = m.migrate_steps([{'order': 1, 'name': 'n', 'pages': [1],
                              'role': 'methodizing'}])
    assert steps[0]['role'] == 'methodizing'
    assert steps[0]['role_needs_review'] is False


def test_a_single_old_role_label_is_not_mapped_to_a_new_one():
    """OWN could be any of three new roles; a guess would look like a mapping."""
    from paper_roulette.argument_roles import STEP_ROLES
    steps = m.migrate_steps([{'order': 1, 'name': 'n', 'pages': [1], 'role': 'OWN'}])
    assert steps[0]['role'] not in STEP_ROLES
    assert steps[0]['role'] == ''


def test_a_step_with_no_name_is_dropped():
    assert m.migrate_steps([{'pages': [1], 'role': 'OWN'}]) == []


# --- cards ------------------------------------------------------------------

def test_a_v1_card_gains_the_new_structures_and_keeps_the_old_ones():
    card = {'kind': 'paper', 'source_keys': ['AB12'],
            'structure': [{'order': 1, 'name': 'n', 'pages': [1], 'role': 'OWN'}],
            'ledger': v1_ledger(method=('', 'no_evidence')),
            'sections': [{'heading': '核心问题', 'claims': []}]}
    migrated = m.migrate_card(card)
    assert migrated['schema_version'] == '2.0'
    assert migrated['migrated'] is True
    assert migrated['sections'] == card['sections']
    assert migrated['ledger']['needs_review'] is True
    assert migrated['ledger']['document_profile']['migrated'] is True


def test_a_card_predating_the_graph_says_it_has_none():
    """Not "the paper has no argument" — the record has no graph."""
    migrated = m.migrate_card({'kind': 'paper'})
    assert migrated['argument_graph']['present'] is False
    assert m.is_empty_graph_card(migrated)
    assert any('不代表论文没有论证' in w for w in migrated['argument_graph']['warnings'])


def test_a_v2_card_is_not_reported_as_migrated():
    card = {'schema_version': '2.0', 'kind': 'paper',
            'argument_graph': {'nodes': [{'id': 'n1'}], 'edges': []}}
    migrated = m.migrate_card(card)
    assert migrated['migrated'] is False
    assert not m.is_empty_graph_card(migrated)


def test_the_reader_note_is_empty_for_a_current_record():
    assert m.reading_note({'schema_version': '2.0'}) == ''
    assert m.reading_note({})


def test_migrating_junk_does_not_raise():
    for value in (None, [], 'text', 42):
        assert m.migrate_card(value)['schema_version'] == '2.0'
        assert m.migrate_ledger(value)['fields'] == {}
        assert m.migrate_steps(value) == []


# --- whole reports ----------------------------------------------------------

def test_a_single_paper_report_is_migrated_as_a_card():
    stored = {'kind': 'paper', 'title': 'T', 'source_keys': ['A'], 'sections': [],
              'ledger': {'paper_key': 'A', 'kind': 'empirical',
                         'fields': {'method': {'value': '', 'status': 'no_evidence',
                                               'evidence': []}}, 'warnings': []}}
    result = m.migrate_report(stored)
    assert result['schema_version'] == '2.0'
    assert result['ledger']['fields']['method']['status'] == 'uncertain'
    assert result['ledger']['fields']['method']['needs_review'] is True


def test_a_report_from_before_the_graph_says_it_has_none():
    result = m.migrate_report({'kind': 'paper', 'title': 'T', 'sections': []})
    assert result['argument_graph']['present'] is False
    assert any('不代表论文没有论证' in w for w in result['argument_graph']['warnings'])


def test_an_old_batch_report_is_not_treated_as_having_judged_comparability():
    """It ran before the stage existed; saying otherwise would be a lie."""
    result = m.migrate_report({'kind': 'batch', 'sections': [], 'cards': [],
                               'conflicts': {}})
    assert result['comparability']['judged'] is False
    assert '未做该判断' in result['comparability']['note']


def test_the_old_disagreement_labels_are_read_through_the_mapping():
    stored = {'kind': 'batch', 'sections': [], 'cards': [], 'conflicts': {
        'real_conflict': [{'text': 'x', 'pairs': [['A', 'B']]}],
        'scale_mismatch': [{'text': 'y', 'pairs': [['A', 'B']]}],
        'complementary': [{'text': 'z', 'pairs': [['A', 'B']]}]}}
    result = m.migrate_report(stored)
    assert len(result['conflicts']['genuine_disagreement']) == 1
    assert len(result['conflicts']['not_comparable']) == 1
    assert len(result['conflicts']['complementary']) == 1
    # The old labels are gone as keys: nothing downstream handles them.
    assert 'real_conflict' not in result['conflicts']
    assert 'scale_mismatch' not in result['conflicts']


def test_a_migrated_contrast_is_marked_and_keeps_its_reason():
    stored = {'kind': 'batch', 'sections': [], 'cards': [],
              'conflicts': {'concept_mismatch': [{'text': 'y', 'pairs': [['A', 'B']]}]}}
    row = m.migrate_report(stored)['conflicts']['not_comparable'][0]
    assert row['legacy'] is True
    # The reason survives as prose, not as the old code.
    assert row['reason'] and row['reason'] != 'concept_mismatch'


def test_a_migrated_batch_report_says_the_labels_changed():
    stored = {'kind': 'batch', 'sections': [], 'cards': [],
              'conflicts': {'real_conflict': []}}
    result = m.migrate_report(stored)
    assert any('裁决词表' in w for w in result['warnings'])


def test_a_current_batch_report_is_reported_as_migrated():
    """A report without a version is v1 by definition."""
    assert m.is_v1({'kind': 'batch'})
    assert m.migrate_report({'kind': 'batch', 'sections': [], 'comparability': {},
                             'cards': []})['migrated'] is True


def test_the_batch_cards_are_migrated_too():
    """The frontend renders each card, so old vocabulary inside one would show."""
    stored = {'kind': 'batch', 'sections': [], 'comparability': {}, 'conflicts': {},
              'cards': [{'kind': 'paper', 'sections': [],
                         'ledger': {'fields': {'method': {'value': '',
                                                          'status': 'no_evidence',
                                                          'evidence': []}}}}]}
    result = m.migrate_report(stored)
    assert result['cards'][0]['schema_version'] == '2.0'
    assert result['cards'][0]['ledger']['fields']['method']['status'] == 'uncertain'


def test_an_old_screening_report_marks_the_new_fields_unassessed():
    stored = {'kind': 'screen', 'picks': [{'external_id': 'j1', 'rank': 1}],
              'warnings': []}
    pick = m.migrate_report(stored)['picks'][0]
    for field in ('likely_research_profile', 'knowledge_contribution',
                  'argumentative_approach', 'research_relevance'):
        assert '未评估' in pick[field], field
    assert pick['provisional'] is True


def test_a_screening_report_keeps_fields_it_already_has():
    stored = {'kind': 'screen', 'picks': [{'external_id': 'j1',
                                           'likely_research_profile': '实证研究'}],
              'warnings': []}
    pick = m.migrate_report(stored)['picks'][0]
    assert pick['likely_research_profile'] == '实证研究'


def test_migrating_report_junk_does_not_raise():
    for value in (None, [], 'text', 42):
        assert m.migrate_report(value) == {}


def test_the_report_carries_a_reading_note_when_it_is_old():
    assert m.migrate_report({'kind': 'paper', 'sections': []})['reading_note']
    assert m.migrate_report({'kind': 'paper', 'sections': [],
                             'schema_version': '2.0'})['reading_note'] == ''
