"""The six-value status vocabulary.

The ledger's emptiness used to have one name, `no_evidence`, which merged two
facts a reader has to be able to tell apart: "the author did not report it"
and "we did not find it". These tests pin the distinction, because merging it
again would be invisible — both readings produce an empty field, and only the
sentence shown to the reader differs.
"""
import pytest

from paper_roulette import field_status as fs


def test_a_verified_quote_is_present():
    assert fs.normalise('present') == fs.PRESENT
    assert fs.is_grounded('present')


def test_the_old_grounded_status_migrates_to_present():
    assert fs.normalise('grounded') == fs.PRESENT
    assert fs.is_grounded('grounded')


def test_the_old_no_evidence_status_cannot_be_resolved():
    """It never said which fact it meant, so it must not be guessed at.

    Mapping it to `not_reported` would assert that the author omitted
    something; mapping it to `not_found` would assert that we looked and
    failed. The record supports neither claim.
    """
    assert fs.normalise('no_evidence') == fs.UNCERTAIN
    assert fs.needs_review('no_evidence')
    assert not fs.is_grounded('no_evidence')


def test_no_evidence_is_the_only_status_needing_review():
    for status in fs.ALL_STATUSES:
        assert not fs.needs_review(status), status
    assert fs.needs_review('no_evidence')


def test_absence_needs_full_text_to_say_the_author_did_not_report():
    """The rule that makes `not_reported` mean what it says."""
    assert fs.absence_status('fulltext') == fs.NOT_REPORTED
    assert fs.absence_status('abstract') == fs.SOURCE_INCOMPLETE
    assert fs.absence_status('metadata') == fs.SOURCE_INCOMPLETE
    assert fs.absence_status('') == fs.SOURCE_INCOMPLETE


def test_full_coverage_is_recognised_in_both_record_shapes():
    """v1 stored a string, v2 stores an object, and both are on disk."""
    assert fs.is_full_coverage('fulltext')
    assert fs.is_full_coverage({'full_text': True})
    assert not fs.is_full_coverage('abstract')
    assert not fs.is_full_coverage({'full_text': False})
    assert not fs.is_full_coverage(None)


def test_not_applicable_wins_over_coverage():
    """A question that does not apply is not a gap in the material."""
    assert fs.absence_status('abstract', applicable=False) == fs.NOT_APPLICABLE
    assert fs.absence_status('fulltext', applicable=False) == fs.NOT_APPLICABLE


def test_an_unknown_status_is_uncertain_rather_than_a_crash():
    for value in ('', None, 'something_new', 42, {'a': 1}):
        assert fs.normalise(value) == fs.UNCERTAIN


def test_every_status_has_a_label():
    for status in fs.ALL_STATUSES:
        assert fs.STATUS_LABELS.get(status), status


def test_describe_labels_a_migrated_status_too():
    assert fs.describe('grounded') == fs.STATUS_LABELS[fs.PRESENT]
    assert fs.describe('no_evidence') == fs.STATUS_LABELS[fs.UNCERTAIN]


def test_counting_groups_by_normalised_status():
    fields = {
        'a': {'status': 'grounded'},          # -> present
        'b': {'status': 'present'},
        'c': {'status': 'no_evidence'},       # -> uncertain
        'd': {'status': 'source_incomplete'},
        'not a dict': 'ignored',
    }
    counts = fs.count_by_status(fields)
    assert counts[fs.PRESENT] == 2
    assert counts[fs.UNCERTAIN] == 1
    assert counts[fs.SOURCE_INCOMPLETE] == 1
    assert counts[fs.NOT_REPORTED] == 0


def test_the_unanswered_group_is_about_the_tool_not_the_paper():
    """`not_found`, `source_incomplete` and `uncertain` are our limits."""
    assert fs.NOT_FOUND in fs.UNANSWERED
    assert fs.SOURCE_INCOMPLETE in fs.UNANSWERED
    assert fs.UNCERTAIN in fs.UNANSWERED
    # These two are findings, not failures.
    assert fs.PRESENT not in fs.UNANSWERED
    assert fs.NOT_REPORTED not in fs.UNANSWERED
