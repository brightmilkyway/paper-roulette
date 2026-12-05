"""Drawing by literature type.

A library is not homogeneous, and reading a book is a different activity
from reading a journal article. The type filter has to work with the other
scopes rather than against them: a collection scope, the "not seen yet"
preference, and the "only journal and conference papers" switch.
"""
import pytest

from paper_roulette import item_types
from paper_roulette.app import Draw, select_candidate


PAPERS = [
    {'key': 'AAAA0001', 'title': 'Journal One', 'item_type': 'journalArticle', 'collections': ['COLL0001']},
    {'key': 'AAAA0002', 'title': 'Journal Two', 'item_type': 'journalArticle', 'collections': ['COLL0001']},
    {'key': 'BBBB0003', 'title': 'A Book', 'item_type': 'book', 'collections': ['COLL0001']},
    {'key': 'CCCC0004', 'title': 'A Thesis', 'item_type': 'thesis', 'collections': ['COLL0002']},
    {'key': 'DDDD0005', 'title': 'A Report', 'item_type': 'report', 'collections': []},
]


def params(**overrides):
    data = {'mode': 'type', 'item_types': []}
    data.update(overrides)
    return Draw(**data)


def test_type_counts_report_what_the_library_holds():
    rows = item_types.type_counts(PAPERS)
    by_type = {row['item_type']: row for row in rows}
    assert by_type['journalArticle']['count'] == 2
    assert by_type['book']['count'] == 1
    assert by_type['journalArticle']['label'] == '期刊论文'
    assert by_type['book']['label'] == '图书'


def test_type_counts_leave_out_types_with_no_items():
    rows = item_types.type_counts(PAPERS)
    assert 'thesis' in {row['item_type'] for row in rows}
    assert 'conferencePaper' not in {row['item_type'] for row in rows}


def test_unknown_types_are_shown_with_their_raw_name():
    """A type this tool has no label for should still be visible."""
    rows = item_types.type_counts([{'key': 'X', 'item_type': 'preprint'}])
    assert rows[0]['item_type'] == 'preprint'
    assert rows[0]['label'] == '预印本'
    odd = item_types.type_counts([{'key': 'X', 'item_type': 'somethingNew'}])
    assert odd[0]['label'] == 'somethingNew'


def test_items_without_a_type_are_counted_separately():
    rows = item_types.type_counts([{'key': 'X', 'item_type': ''}])
    assert rows[0]['item_type'] == '(未标注)'
    assert rows[0]['count'] == 1


def test_filter_by_types_keeps_the_union():
    kept = item_types.filter_by_types(PAPERS, ['book', 'thesis'])
    assert {p['key'] for p in kept} == {'BBBB0003', 'CCCC0004'}


def test_filter_by_types_with_no_selection_keeps_everything():
    assert len(item_types.filter_by_types(PAPERS, [])) == len(PAPERS)
    assert len(item_types.filter_by_types(PAPERS, None)) == len(PAPERS)


def test_drawing_by_type_returns_that_type():
    chosen, count = select_candidate(PAPERS, params(item_types=['book']), {})
    assert chosen['item_type'] == 'book'
    assert count == 1


def test_drawing_by_several_types_draws_from_the_union():
    chosen, count = select_candidate(PAPERS, params(item_types=['book', 'thesis']), {})
    assert chosen['item_type'] in ('book', 'thesis')
    assert count == 2


def test_the_type_filter_applies_within_a_collection_scope():
    """A thesis in another collection must not come out when the scope is a
    different collection — and an empty result is an explicit 404, not a
    silent fall back to the whole library."""
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        select_candidate(PAPERS, params(item_types=['thesis'], collection='COLL0001'), {})
    assert error.value.status_code == 404
    # The same thesis does come out when the scope includes it.
    chosen, count = select_candidate(PAPERS,
                                     params(item_types=['thesis'], collection='COLL0002'), {})
    assert chosen['key'] == 'CCCC0004'
    assert count == 1


def test_an_explicit_type_choice_wins_over_the_articles_only_switch():
    """The two filters would otherwise cancel each other out and leave
    nothing to draw, which reads as a bug rather than a decision."""
    chosen, count = select_candidate(PAPERS, params(item_types=['book'], articles_only=True), {})
    assert chosen['item_type'] == 'book'
    assert count == 1


def test_the_articles_only_switch_still_works_on_its_own():
    chosen, count = select_candidate(PAPERS, params(mode='random', articles_only=True), {})
    assert chosen['item_type'] == 'journalArticle'
    assert count == 2


def test_forgotten_still_applies_within_a_type():
    """Choosing a type and asking for something unseen is a meaningful
    combination, so the unseen preference must still apply."""
    seen = {'AAAA0001': 5, 'AAAA0002': 4}
    chosen, count = select_candidate(PAPERS, params(mode='forgotten', item_types=['journalArticle']), seen)
    assert chosen['key'] == 'AAAA0002'
    assert count == 1


def test_excluded_papers_are_still_excluded():
    """Excluding the one book leaves nothing to draw — and that is reported,
    not worked around by drawing something else."""
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        select_candidate(PAPERS, params(item_types=['book'], exclude=['BBBB0003']), {})
    assert error.value.status_code == 404
    # With another book-type item still available, the exclusion just narrows.
    papers = PAPERS + [{'key': 'EEEE0006', 'title': 'Another Book', 'item_type': 'book',
                         'collections': []}]
    chosen, count = select_candidate(papers, params(item_types=['book'], exclude=['BBBB0003']), {})
    assert chosen['key'] == 'EEEE0006'
    assert count == 1


def test_an_empty_result_is_an_error_not_a_crash():
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        select_candidate(PAPERS, params(item_types=['thesis'], collection='COLL0001'), {})
    assert error.value.status_code == 404
