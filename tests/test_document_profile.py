"""The document profile: three axes, multi-label, with abstention.

The point of replacing one exclusive `kind` with three axes is that the three
questions are independent, and the tests that matter are the ones that would
catch a regression back to single-label thinking.
"""
from paper_roulette import document_profile as dp


def test_the_three_axes_are_the_proposals_three():
    assert dp.AXES == ('document_genres', 'knowledge_operations', 'evidence_regimes')
    for axis in dp.AXES:
        assert dp.VOCABULARY[axis], axis
        assert dp.AXIS_LABELS[axis], axis
        assert dp.AXIS_QUESTIONS[axis].endswith('？')


def test_one_paper_can_be_several_things_at_once():
    """The reason for the change: a single value cannot carry this."""
    profile = dp.build('AB12', axes={
        'document_genres': ['research_article', 'conference_paper'],
        'knowledge_operations': ['theory_construction', 'normative_argument'],
        'evidence_regimes': ['conceptual', 'textual'],
    }, profile_list=[{'profile': 'philosophical_normative', 'confidence': 0.8}])
    assert len(profile['document_genres']) == 2
    assert len(profile['knowledge_operations']) == 2
    assert len(profile['evidence_regimes']) == 2
    assert dp.is_multi_label(profile)


def test_a_label_outside_the_vocabulary_is_dropped():
    """Free text in a typed field cannot be counted or compared."""
    profile = dp.build('AB12', axes={'document_genres': ['research_article', 'vibes']})
    assert [item['label'] for item in profile['document_genres']] == ['research_article']


def test_a_label_keeps_its_confidence_and_the_confidence_is_not_truth():
    profile = dp.build('AB12', axes={'evidence_regimes': [
        {'label': 'statistical', 'confidence': 0.62}]})
    item = profile['evidence_regimes'][0]
    assert item['confidence'] == 0.62
    assert item['needs_review'] is False


def test_an_out_of_range_confidence_becomes_unknown_rather_than_certainty():
    """A confidence of 7 did not mean "certain"; clamping to 1.0 would say it did."""
    for value in (7, -1, 'high', None, True):
        profile = dp.build('AB12', axes={'document_genres': [
            {'label': 'essay', 'confidence': value}]})
        assert profile['document_genres'][0]['confidence'] is None, value


def test_an_empty_axis_is_a_valid_answer():
    """Abstention must be reachable, not an error."""
    profile = dp.build('AB12', axes={})
    for axis in dp.AXES:
        assert profile[axis] == []


def test_the_same_axis_may_not_repeat_a_label():
    profile = dp.build('AB12', axes={'document_genres': [
        'essay', 'essay', {'label': 'essay'}]})
    assert len(profile['document_genres']) == 1


def test_the_axis_stops_being_a_judgement_at_the_cap():
    profile = dp.build('AB12', axes={'knowledge_operations': list(
        dp.VOCABULARY['knowledge_operations'])})
    assert len(profile['knowledge_operations']) == dp.MAX_LABELS_PER_AXIS


# --- migration from the old single kind -------------------------------------

def test_four_old_kinds_map_onto_profiles_directly():
    for kind, expected in dp.KIND_TO_PROFILE.items():
        assert dp.from_legacy_kind(kind)[0]['profile'] == expected


def test_the_old_unknown_kind_does_not_become_a_profile():
    """Its whole meaning was "this could not be judged"."""
    assert dp.from_legacy_kind('unknown') == []
    assert dp.from_legacy_kind('') == []
    assert dp.from_legacy_kind('something else') == []


def test_a_migrated_profile_does_not_claim_to_have_been_judged():
    profile = dp.build('AB12', kind='empirical')
    assert profile['migrated'] is True
    assert profile['research_profiles'][0]['status'] == dp.NEEDS_REVIEW
    # The axes were never judged, and that absence has to be visible rather
    # than reading as "judged and found to be none of these".
    for axis in dp.AXES:
        assert profile[axis] == []
    assert dp.summary(profile)['needs_review']


def test_a_judged_profile_says_so():
    profile = dp.build('AB12', axes={'document_genres': ['research_article']},
                       profile_list=[{'profile': 'empirical', 'confidence': 0.9,
                                      'status': dp.CONFIRMED}])
    assert profile['migrated'] is False
    assert profile['research_profiles'][0]['status'] == dp.CONFIRMED
    assert not dp.summary(profile)['needs_review']


def test_only_one_main_profile_is_kept():
    profile = dp.build('AB12', profile_list=[
        {'profile': 'empirical'}, {'profile': 'theoretical_conceptual'}])
    assert [item['profile'] for item in profile['research_profiles']] == ['empirical']


def test_modules_are_kept_with_the_profile_and_unknown_ones_dropped():
    profile = dp.build('AB12', profile_list=[
        {'profile': 'theoretical_conceptual', 'modules': ['formal', 'nonsense']}])
    assert profile['research_profiles'][0]['modules'] == ['formal']


def test_an_abstract_stage_profile_is_provisional_by_default():
    profile = dp.build('AB12', profile_list=[{'profile': 'empirical'}])
    assert profile['research_profiles'][0]['status'] == dp.PROVISIONAL
    assert dp.summary(profile)['provisional']


# --- coverage ---------------------------------------------------------------

def test_coverage_separates_unknown_page_counts_from_zero():
    """None means "not recorded"; 0 would read as "nothing was read"."""
    coverage = dp.coverage({'key': 'AB12', 'coverage': 'abstract', 'abstract': 'text',
                            'pages': [], 'total_pages': None})
    assert coverage['metadata'] and coverage['abstract']
    assert coverage['full_text'] is False
    assert coverage['pages_read'] is None
    assert coverage['total_pages'] is None


def test_coverage_needs_readable_pages_for_full_text():
    without_text = dp.coverage({'key': 'AB12', 'coverage': 'fulltext',
                                'pages': [{'page': 1, 'text': ''}]})
    assert without_text['full_text'] is False
    with_text = dp.coverage({'key': 'AB12', 'coverage': 'fulltext',
                             'pages': [{'page': 1, 'text': 'body'}]})
    assert with_text['full_text'] is True
    assert with_text['pages_read'] == 1


# --- the prompt ------------------------------------------------------------

def test_the_prompt_teaches_each_axis_by_its_question():
    lines = '\n'.join(dp.prompt_lines())
    for axis in dp.AXES:
        assert dp.AXIS_LABELS[axis] in lines
        assert dp.AXIS_QUESTIONS[axis] in lines
    for name in list(dp.PROFILES) + list(dp.MODULES):
        assert name in lines
