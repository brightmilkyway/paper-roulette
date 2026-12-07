"""What the library actually has.

Two findings, one of them larger than the question that prompted the
look.

The capability check reported `fulltext: False` for every paper, because
nothing ever filled the field in. The library has 652 PDFs out of 797
items, and the check said none.

And the abstracts were missing entirely — not zero coverage, but zero,
because Zotero holds an exclusive lock in WAL mode and the reader's
read-only connection was refused. The error was caught and turned into an
empty result, so the keyword search, the word cloud and every filter that
needed abstracts were working on nothing.
"""
import pytest

from paper_roulette import pdf_coverage
from paper_roulette.corpus import CorpusMember, summarize
from paper_roulette.pdf_coverage import AVAILABLE, UNAVAILABLE, UNKNOWN


# --- the three states --------------------------------------------------------

def test_fulltext_has_three_states():
    """Not checked and checked-there-is-none are different answers."""
    assert {AVAILABLE, UNAVAILABLE, UNKNOWN} == {'available', 'unavailable', 'unknown'}
    assert AVAILABLE != UNAVAILABLE


def test_the_summary_counts_the_three_states():
    members = {
        'a': CorpusMember(work_id='a', availability={'fulltext': AVAILABLE}),
        'b': CorpusMember(work_id='b', availability={'fulltext': UNAVAILABLE}),
        'c': CorpusMember(work_id='c', availability={'fulltext': UNKNOWN}),
        'd': CorpusMember(work_id='d', availability={'fulltext': AVAILABLE}),
    }
    slot = summarize(members)['availability']['fulltext']
    assert slot['available'] == 2
    assert slot['unavailable'] == 1
    assert slot['unknown'] == 1


def test_an_unknown_is_not_counted_as_unavailable():
    """That was the bug: "not checked" counted as "there is none"."""
    members = {'a': CorpusMember(work_id='a', availability={'fulltext': UNKNOWN})}
    slot = summarize(members)['availability']['fulltext']
    assert slot['unavailable'] == 0
    assert slot['unknown'] == 1


def test_a_bare_false_still_works_as_an_older_value():
    """Records written before this change carry a plain boolean."""
    members = {'a': CorpusMember(work_id='a', availability={'fulltext': False})}
    slot = summarize(members)['availability']['fulltext']
    assert slot['unavailable'] == 1
    assert slot['unknown'] == 0


def test_the_other_capabilities_stay_yes_and_no():
    members = {
        'a': CorpusMember(work_id='a', availability={'abstract': True}),
        'b': CorpusMember(work_id='b', availability={'abstract': False}),
    }
    slot = summarize(members)['availability']['abstract']
    assert slot == {'yes': 1, 'no': 1}


# --- the member carries what the filters need -------------------------------

def test_a_member_records_the_venue_name_not_only_whether_there_is_one():
    from paper_roulette.sources import _member
    member = _member({'key': 'AAAA0001', 'title': '标题', 'journal': '数字人文评论',
                      'abstract': '摘要', 'authors': ['张三']}, {'source_type': 'zotero_all'})
    assert member.availability['journal_name'] == '数字人文评论'
    assert member.availability['abstract_text'] == '摘要'
    assert '张三' in member.availability['authors']


def test_a_member_without_a_recorded_state_says_unknown():
    from paper_roulette.sources import _member
    member = _member({'key': 'AAAA0001', 'title': '标题'}, {'source_type': 'zotero_all'})
    assert member.availability['fulltext'] == UNKNOWN


def test_a_member_keeps_the_state_the_record_carries():
    from paper_roulette.sources import _member
    member = _member({'key': 'AAAA0001', 'title': '标题', 'fulltext': AVAILABLE},
                     {'source_type': 'zotero_all'})
    assert member.availability['fulltext'] == AVAILABLE


# --- the reader --------------------------------------------------------------

def test_the_reader_needs_a_database(tmp_path):
    reader = pdf_coverage.PdfCoverage(str(tmp_path))
    assert not reader.available()
    assert reader.read() == {}


def test_an_unknown_key_is_unknown_not_unavailable(tmp_path, monkeypatch):
    """A key that is not in the library cannot be said to lack a PDF."""
    reader = pdf_coverage.PdfCoverage(str(tmp_path))
    monkeypatch.setattr(reader, 'read', lambda: {'AAAA0001': AVAILABLE})
    states = reader.states_for(['AAAA0001', 'NOTINLIB'])
    assert states['AAAA0001'] == AVAILABLE
    assert states['NOTINLIB'] == UNKNOWN
