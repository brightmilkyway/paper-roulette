"""Snapshots: what material an analysis actually ran on.

A report has to be able to answer, later, which papers it was made from.
These tests cover that, and the awkward case: a paper deleted from Zotero
after the report was written.
"""
import pytest

from paper_roulette.snapshot import (build_snapshot, compare_to_library, describe,
                                     same_material, snapshot_from_keys)


MEMBERS = [
    {'work_id': 'zotero:AAAA0001', 'zotero_key': 'AAAA0001', 'doi': '', 'title': 'First',
     'provenance': [{'source_type': 'zotero_collection', 'source_id': 'C1', 'label': 'One'}],
     'availability': {'abstract': True, 'vector': True}},
    {'work_id': 'zotero:BBBB0002', 'zotero_key': 'BBBB0002', 'doi': '', 'title': 'Second',
     'provenance': [], 'availability': {'abstract': False, 'vector': True}},
]


def test_a_snapshot_holds_the_full_member_list():
    snapshot = build_snapshot(MEMBERS)
    assert snapshot['member_count'] == 2
    assert len(snapshot['members']) == 2
    assert snapshot['members'][0]['title'] == 'First'


def test_a_snapshot_records_when_it_was_taken():
    snapshot = build_snapshot(MEMBERS)
    assert snapshot['captured_at']


def test_a_snapshot_records_the_parameters():
    snapshot = build_snapshot(MEMBERS, parameters={'question': '共同问题？'})
    assert snapshot['parameters']['question'] == '共同问题？'


def test_a_snapshot_records_the_corpus_it_came_from():
    snapshot = build_snapshot(MEMBERS, corpus_id='c1', corpus_version=3)
    assert snapshot['corpus_id'] == 'c1'
    assert snapshot['corpus_version'] == 3


def test_a_fingerprint_answers_whether_two_snapshots_are_the_same():
    first = build_snapshot(MEMBERS)
    second = build_snapshot(MEMBERS)
    assert same_material(first, second)
    third = build_snapshot(MEMBERS[:1])
    assert not same_material(first, third)


def test_a_fingerprint_is_not_a_substitute_for_the_list():
    """The fingerprint says whether; the list says which."""
    snapshot = build_snapshot(MEMBERS)
    assert snapshot['corpus_fingerprint']
    assert len(snapshot['members']) == 2


def test_extra_keys_are_added():
    snapshot = build_snapshot(MEMBERS, extra_keys=['CCCC0003'])
    assert snapshot['member_count'] == 3
    assert snapshot['members'][2]['zotero_key'] == 'CCCC0003'


def test_a_key_already_present_is_not_added_twice():
    snapshot = build_snapshot(MEMBERS, extra_keys=['AAAA0001'])
    assert snapshot['member_count'] == 2


def test_a_snapshot_from_plain_keys():
    snapshot = snapshot_from_keys(['AAAA0001', 'BBBB0002'], titles={'AAAA0001': 'First'})
    assert snapshot['member_count'] == 2
    assert snapshot['members'][0]['title'] == 'First'
    assert snapshot['source'] == 'library'


def test_a_snapshot_holds_no_copy_of_the_papers():
    """A snapshot references; it does not duplicate.

    The bibliographic record stays in Zotero. A snapshot that carried a
    copy would go stale the moment Zotero's record was edited, and the
    report would claim a state the paper never had.
    """
    snapshot = build_snapshot(MEMBERS)
    for member in snapshot['members']:
        assert set(member) == {'work_id', 'zotero_key', 'doi', 'title',
                               'provenance', 'availability'}
        # The title is kept so a deleted paper can still be named, but
        # nothing else about the record is copied.
        assert 'abstract' not in member
        assert 'authors' not in member
        assert 'journal' not in member
        assert 'year' not in member


# --- the papers that went away -----------------------------------------------

def test_papers_still_in_the_library_are_counted():
    snapshot = build_snapshot(MEMBERS)
    papers = {'AAAA0001': {}, 'BBBB0002': {}}
    state = compare_to_library(snapshot, papers)
    assert state['present'] == 2
    assert state['missing_count'] == 0
    assert state['complete'] is True


def test_a_deleted_paper_is_named():
    """A gap with no explanation is worse than no report."""
    snapshot = build_snapshot(MEMBERS)
    papers = {'AAAA0001': {}}
    state = compare_to_library(snapshot, papers)
    assert state['present'] == 1
    assert state['missing_count'] == 1
    assert state['missing'][0]['zotero_key'] == 'BBBB0002'
    assert state['missing'][0]['title'] == 'Second'
    assert state['complete'] is False


def test_the_description_says_what_the_snapshot_is():
    snapshot = build_snapshot(MEMBERS, corpus_id='c1', parameters={'question': 'q'})
    summary = describe(snapshot)
    assert summary['member_count'] == 2
    assert summary['corpus_id'] == 'c1'
    assert summary['parameters']['question'] == 'q'


def test_describing_nothing_is_empty():
    assert describe({}) == {}


def test_two_empty_snapshots_are_not_the_same():
    assert not same_material({}, {})
    assert not same_material(None, {'corpus_fingerprint': 'x'})
