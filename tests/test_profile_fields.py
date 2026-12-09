"""Which fields a paper is read for, decided by what kind of research it is.

The point of routing is that a philosophical paper is not read for a sample
size — and that the difference is *visible*: a field that does not apply is
recorded as `not_applicable`, not left out, because a reader cannot tell a
missing row from a finding.
"""
from paper_roulette import profile_fields as pf
from paper_roulette import profile_triggers as pt
from paper_roulette.ledger import build_ledger, field_names_for


# --- the field sets ---------------------------------------------------------

def test_every_profile_has_its_own_field_set():
    for profile in pf.PROFILE_FIELDS:
        fields = pf.fields_for(profile)
        assert fields, profile
        assert all(pf.is_known(field) for field in fields), profile


def test_every_field_has_a_chinese_label():
    """A reader sees the label, so a field without one is unusable."""
    for profile, names in pf.PROFILE_FIELDS.items():
        for name in names:
            label = pf.label(name)
            assert label and label != name, '%s in %s' % (name, profile)


def test_no_profile_list_contains_a_typo():
    """An unknown name would extract nothing and show as another empty row."""
    for profile, names in pf.PROFILE_FIELDS.items():
        assert pf.unknown_in(names) == [], profile


def test_a_philosophical_paper_is_not_read_for_a_sample_size():
    fields = pf.fields_for('philosophical_normative')
    assert 'philosophical_question' in fields
    assert 'sample_data' not in fields
    assert 'participants_cases' not in fields


def test_an_interpretive_paper_is_read_for_its_text_not_a_sample():
    fields = pf.fields_for('interpretive_humanities')
    assert 'textual_evidence' in fields
    assert 'close_reading' in fields
    assert 'sample_data' not in fields


def test_a_review_is_read_for_its_search_and_synthesis():
    fields = pf.fields_for('literature_review_synthesis')
    assert 'review_type' in fields
    assert 'search_strategy' in fields
    assert 'synthesis_method' in fields


def test_an_unknown_profile_falls_back_to_the_shared_fields():
    """Reading for forty fields a paper never had is worse than a short list."""
    assert pf.fields_for('nonsense') == list(pf.SHARED_FIELDS)
    assert pf.fields_for('') == list(pf.SHARED_FIELDS)
    assert set(pf.SHARED_FIELDS) <= set(pf.FIELD_LABELS)


def test_a_module_adds_its_fields_on_top_of_the_profile():
    plain = pf.fields_for('theoretical_conceptual')
    with_formal = pf.fields_for('theoretical_conceptual', ['formal'])
    assert set(plain) < set(with_formal)
    assert 'proofs' in with_formal
    assert pf.module_of('proofs') == 'formal'


def test_an_unknown_module_adds_nothing():
    assert pf.fields_for('empirical', ['nonsense']) == pf.fields_for('empirical')


# --- what does not apply ----------------------------------------------------

def test_standards_that_do_not_apply_are_named_per_profile():
    """A philosophy paper records every methodological standard as inapplicable."""
    for standard in pf.STANDARD_FIELDS:
        assert standard in pf.inapplicable_for('philosophical_normative'), standard


def test_a_profile_keeps_the_standards_it_does_use():
    """An empirical paper has statistical significance; it must not deny it."""
    inapplicable = pf.inapplicable_for('empirical')
    assert 'statistical_significance' not in inapplicable
    assert 'experimental_design' not in inapplicable


def test_a_qualitative_paper_does_not_claim_statistical_significance():
    inapplicable = pf.inapplicable_for('qualitative_mixed')
    assert 'statistical_significance' in inapplicable
    assert 'power_analysis' in inapplicable
    assert 'randomization_blinding' in inapplicable
    # Coding reliability is not on the list: two coders independently applying
    # the same scheme is a real qualitative practice, so it is a criterion this
    # profile is held to rather than one that does not apply to it.
    assert 'coding_reliability' not in inapplicable


def test_inapplicable_never_overlaps_the_fields_a_profile_reads_for():
    for profile in pf.PROFILE_FIELDS:
        used = set(pf.fields_for(profile))
        assert not (used & set(pf.inapplicable_for(profile))), profile


# --- the ledger uses the routing --------------------------------------------

def evidence(text):
    return {'key': 'A', 'coverage': 'fulltext',
            'pages': [{'page': 1, 'text': text, 'label': 'p1'}],
            'abstract': '', 'total_pages': 1, 'warnings': [], 'fingerprint': 'h'}


def test_the_ledger_reads_for_the_profile_it_is_given():
    ledger = build_ledger({'key': 'A', 'title': 'T'},
                          evidence('We define X as Y and distinguish it from Z.'),
                          profile='philosophical_normative')
    assert 'philosophical_question' in ledger['fields']
    assert 'sample_data' not in ledger['fields']


def test_a_field_that_does_not_apply_is_recorded_not_omitted():
    ledger = build_ledger({'key': 'A', 'title': 'T'}, evidence('Short text.'),
                          profile='philosophical_normative')
    for name in pf.inapplicable_for('philosophical_normative'):
        assert ledger['fields'][name]['status'] == 'not_applicable', name
        assert ledger['fields'][name]['evidence'] == []


def test_inapplicable_fields_do_not_drag_the_coverage_ratio_down():
    """'Does not apply' is not a field we failed to fill."""
    ledger = build_ledger({'key': 'A', 'title': 'T'}, evidence('We define X as Y.'),
                          profile='philosophical_normative')
    assert ledger['filled'] == ledger['status_counts']['present']
    assert ledger['status_counts']['not_applicable'] > 0
    assert ledger['coverage_ratio'] == round(ledger['filled'] / ledger['total'], 4)


def test_without_a_profile_the_old_kind_still_decides():
    """A record written before profiles existed is still read for something."""
    assert field_names_for('', 'empirical') == field_names_for('empirical')
    assert field_names_for('', 'review') == field_names_for('literature_review_synthesis')


def test_unknown_field_names_are_dropped_from_the_field_set():
    assert field_names_for('empirical') == [f for f in field_names_for('empirical')
                                            if pf.is_known(f)]


# --- extraction coverage ----------------------------------------------------

def test_every_profile_field_has_extraction_patterns():
    """A field with no pattern is silently empty on the local path.

    That is a real gap rather than a paper's property, so it is asserted away:
    either a pattern exists, or the AI path is the only one that can fill it and
    the field does not belong in a profile's local set. `uncovered()` names
    them, and it must stay empty.
    """
    assert pt.uncovered() == set()


def test_a_field_sharing_a_question_with_an_old_one_keeps_both_wordings():
    """`analysis_method` and the old `method` ask the same thing."""
    patterns = pt.triggers_for('analysis_method')
    assert patterns
    from paper_roulette.ledger import FIELD_TRIGGERS
    assert set(FIELD_TRIGGERS['method']) <= set(patterns)


def test_the_new_fields_extract_from_real_sentences():
    text = ('We hypothesise that X predicts Y. The study used a randomised '
            'controlled design with an experimental group. Participants were 120 '
            'students. Our results show an effect, and a sensitivity analysis '
            'confirms it. An alternative explanation is that Z drives both.')
    ledger = build_ledger({'key': 'A', 'title': 'T'}, evidence(text), profile='empirical')
    for name in ('hypotheses', 'research_design', 'results',
                 'alternative_explanations', 'validity_robustness'):
        assert ledger['fields'][name]['status'] == 'present', name
        assert '原文直引' in ledger['fields'][name]['value'], name


def test_a_filled_field_carries_its_chinese_frame():
    """The value is a quote inside a Chinese lead-in; an English field name
    prefix would be worse than either."""
    ledger = build_ledger({'key': 'A', 'title': 'T'},
                          evidence('We hypothesise that X predicts Y.'),
                          profile='empirical')
    value = ledger['fields']['hypotheses']['value']
    assert value.startswith('假设（原文直引）：')
    assert 'hypotheses' not in value
