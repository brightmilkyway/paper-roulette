"""Does a source that cannot see everything say so?

Three cases: a venue whose name is not on every paper, a collection
whose tree cannot be read, and a history record that is not in the
library. Each of them should report `complete=False` with a warning, and
the warning should reach the stored collection.
"""
import pytest

from paper_roulette.sources import SourceError, SourceRegistry


class Gateway:
    def __init__(self, papers, collections=None, collections_fail=False):
        self._papers = papers
        self._collections = collections or []
        self._collections_fail = collections_fail

    def items(self, refresh=False):
        return self._papers

    def collections(self):
        if self._collections_fail:
            raise RuntimeError('读不到合集树')
        return self._collections


class Store:
    def __init__(self, rows):
        self._rows = rows

    def history(self, limit=200):
        return self._rows


PAPERS = [
    {'key': 'AAAA0001', 'title': '有刊名', 'authors': [], 'abstract': '', 'year': 2024,
     'date': '2024', 'journal': '叙事文化研究', 'doi': '10.1/a', 'tags': [], 'collections': ['C1'],
     'item_type': 'journalArticle'},
    {'key': 'AAAA0002', 'title': '没有刊名', 'authors': [], 'abstract': '', 'year': 2024,
     'date': '2024', 'journal': '', 'doi': '10.1/b', 'tags': [], 'collections': [],
     'item_type': 'journalArticle'},
    {'key': 'AAAA0003', 'title': '另一个刊', 'authors': [], 'abstract': '', 'year': 2024,
     'date': '2024', 'journal': '别处', 'doi': '10.1/c', 'tags': [], 'collections': [],
     'item_type': 'journalArticle'},
]


def registry(**kwargs):
    return SourceRegistry(Gateway(PAPERS, **kwargs))


def test_a_venue_that_cannot_see_papers_without_one_says_so():
    source = registry()
    resolved = source.resolve({'source_type': 'venue', 'source_id': '叙事文化研究', 'label': '叙事文化研究'})
    assert len(resolved.members) == 1
    assert resolved.complete is False
    assert any('没有刊名' in warning for warning in resolved.warnings)


def test_a_collection_whose_tree_cannot_be_read_says_so():
    source = registry(collections_fail=True)
    resolved = source.resolve({'source_type': 'zotero_collection', 'source_id': 'C1', 'label': '合集'})
    assert resolved.complete is False
    assert any('合集树' in warning for warning in resolved.warnings)


def test_a_collection_whose_tree_can_be_read_is_complete():
    source = registry(collections=[{'key': 'C1', 'name': '父', 'parentCollection': False},
                                    {'key': 'C2', 'name': '子', 'parentCollection': 'C1'}])
    resolved = source.resolve({'source_type': 'zotero_collection', 'source_id': 'C1', 'label': '合集'})
    assert resolved.complete is True
    assert resolved.warnings == []


def test_a_history_record_that_is_not_in_the_library_is_noted():
    """By kind, a missing paper is a note rather than a gap.

    A kind was never meant to be the whole history — it means "the draws
    I made". One of them pointing at a paper that has been deleted is
    worth saying, but it does not mean the collection is missing anything
    the reader asked for.
    """
    source = registry()
    source.store = Store([{'id': '7', 'kind': 'draw', 'paper_key': 'AAAA0001'},
                          {'id': '8', 'kind': 'draw', 'paper_key': 'GONE0001'}])
    resolved = source.resolve({'source_type': 'history', 'source_id': 'draw', 'label': '抽取记录'})
    assert len(resolved.members) == 1
    assert resolved.complete is True
    assert any('已不在文库' in warning for warning in resolved.warnings)


def test_a_named_history_record_that_cannot_be_used_is_a_gap():
    """By record id, the reader asked for that one."""
    source = registry()
    source.store = Store([{'id': '7', 'kind': 'draw', 'paper_key': 'AAAA0001'},
                          {'id': '8', 'kind': 'draw', 'paper_key': 'GONE0001'}])
    resolved = source.resolve({'source_type': 'history', 'source_id': '8', 'label': '一条记录'})
    assert len(resolved.members) == 0
    assert resolved.complete is False
    assert any('已不在文库' in warning for warning in resolved.warnings)


def test_named_history_records_are_used():
    source = registry()
    source.store = Store([{'id': '7', 'kind': 'draw', 'paper_key': 'AAAA0001'},
                          {'id': '8', 'kind': 'draw', 'paper_key': 'AAAA0003'}])
    resolved = source.resolve({'source_type': 'history', 'source_id': '8', 'label': '一条记录'})
    assert len(resolved.members) == 1
    assert resolved.members[next(iter(resolved.members))].zotero_key == 'AAAA0003'


def test_a_history_record_that_does_not_exist_says_so():
    source = registry()
    source.store = Store([{'id': '7', 'kind': 'draw', 'paper_key': 'AAAA0001'}])
    resolved = source.resolve({'source_type': 'history', 'source_id': '99', 'label': '一条记录'})
    assert len(resolved.members) == 0
    assert resolved.complete is False
    assert any('找不到记录' in warning for warning in resolved.warnings)
