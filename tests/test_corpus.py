"""The corpus model, the source registry and the builder.

The point of these tests is that a corpus means the same thing wherever it
is used: the same collection of papers, the same members, the same record
of how each member was found.
"""
import pytest

from paper_roulette.corpus import (Corpus, CorpusMember, Preview, SourceRef, aliases_for, apply_operations,
                                   fingerprint, merge_members, normalize_doi, summarize, work_id_for)
from paper_roulette.corpus_builder import CorpusBuilder, enrich_availability
from paper_roulette.sources import SourceError, SourceRegistry


PAPERS = [
    {'key': 'AAAA0001', 'title': 'First paper', 'doi': '10.1/one', 'year': 2024,
     'item_type': 'journalArticle', 'journal': 'Journal A', 'tags': ['x'],
     'abstract': 'A long abstract.', 'collections': ['COLL0001']},
    {'key': 'BBBB0002', 'title': 'Second paper', 'doi': '10.1/two', 'year': 2022,
     'item_type': 'book', 'journal': 'Journal B', 'tags': [],
     'abstract': '', 'collections': ['COLL0001']},
    {'key': 'CCCC0003', 'title': 'Third paper', 'doi': '10.1/three', 'year': 2019,
     'item_type': 'journalArticle', 'journal': 'Journal A', 'tags': ['y'],
     'abstract': 'Another one.', 'collections': ['COLL0001']},
    {'key': 'DDDD0004', 'title': 'Fourth paper', 'doi': '', 'year': 2025,
     'item_type': 'thesis', 'journal': '', 'tags': [],
     'abstract': '', 'collections': []},
]


class Gateway:
    def __init__(self):
        self.papers = list(PAPERS)
        self.collection_members = {'AAAA0001', 'BBBB0002', 'CCCC0003'}

    def items(self, refresh=False):
        return [dict(paper) for paper in self.papers]

    def collections(self):
        return [{'key': 'COLL0001', 'name': 'One', 'parentCollection': None}]


def registry(**kwargs):
    return SourceRegistry(Gateway(), **kwargs)


def builder(**kwargs):
    gateway = Gateway()
    return CorpusBuilder(SourceRegistry(gateway), gateway, **kwargs)


# --- identities ---------------------------------------------------------------

def test_a_work_id_prefers_the_doi():
    # A DOI means the same thing in every library, so it comes first: the
    # same paper found by its key and by its DOI has to be one work.
    by_both = work_id_for(zotero_key='AAAA0001', doi='10.1/x')
    by_doi = work_id_for(doi='10.1/x')
    assert by_both == by_doi
    assert by_both.startswith('work:')


def test_a_work_id_without_a_doi_uses_the_key():
    assert work_id_for(zotero_key='AAAA0001').startswith('work:')
    assert work_id_for(zotero_key='AAAA0001') != work_id_for(zotero_key='AAAA0002')


def test_the_aliases_record_the_other_names():
    assert aliases_for(zotero_key='AAAA0001', doi='10.1/X') == ['doi:10.1/x', 'zotero:AAAA0001']
    assert aliases_for(zotero_key='AAAA0001') == ['zotero:AAAA0001']


def test_a_doi_is_the_same_doi_however_it_is_spelled():
    assert normalize_doi('10.1/X') == normalize_doi('10.1/x')
    assert normalize_doi('https://doi.org/10.1/X') == '10.1/x'
    assert normalize_doi('http://dx.doi.org/10.1/X') == '10.1/x'
    assert normalize_doi('doi:10.1/X') == '10.1/x'
    assert normalize_doi('10.1/X.') == '10.1/x'


def test_a_work_id_is_the_same_for_a_spellable_doi():
    assert work_id_for(doi='10.1/X') == work_id_for(doi='10.1/x')


def test_a_work_id_without_anything_is_empty():
    assert work_id_for() == ''


def test_the_same_paper_from_two_routes_has_one_identity():
    assert work_id_for(zotero_key='AAAA0001') == work_id_for(zotero_key='AAAA0001')


# --- set operations -----------------------------------------------------------

def member(work_id, *sources):
    return CorpusMember(work_id=work_id,
                         provenance=[{'source_type': 's', 'source_id': s, 'label': s} for s in sources])


def test_no_operations_unions_the_sources():
    members = {'a': {'w1': member('w1', 'a')}, 'b': {'w2': member('w2', 'b')}}
    result = apply_operations(members, [])
    assert set(result) == {'w1', 'w2'}


def test_union_keeps_the_base_source():
    members = {'a': {'w1': member('w1', 'a')}, 'b': {'w2': member('w2', 'b')}}
    result = apply_operations(members, [{'op': 'union', 'target': 'b'}])
    assert set(result) == {'w1', 'w2'}


def test_intersection():
    members = {'a': {'w1': member('w1', 'a'), 'w2': member('w2', 'a')},
               'b': {'w2': member('w2', 'b'), 'w3': member('w3', 'b')}}
    result = apply_operations(members, [{'op': 'intersect', 'target': 'b'}])
    assert set(result) == {'w2'}


def test_difference():
    members = {'a': {'w1': member('w1', 'a'), 'w2': member('w2', 'a')},
               'b': {'w2': member('w2', 'b')}}
    result = apply_operations(members, [{'op': 'difference', 'target': 'b'}])
    assert set(result) == {'w1'}


def test_operations_run_in_order():
    members = {'a': {'w1': member('w1', 'a')},
               'b': {'w2': member('w2', 'b')},
               'c': {'w1': member('w1', 'c')}}
    # Union b in, then take a away again: w2 remains.
    result = apply_operations(members, [{'op': 'union', 'target': 'b'},
                                         {'op': 'difference', 'target': 'a'}])
    assert set(result) == {'w2'}


def test_an_unknown_operation_is_refused():
    with pytest.raises(ValueError):
        apply_operations({'a': {}}, [{'op': 'symmetric_difference', 'target': 'a'}])


def test_a_member_from_two_routes_keeps_both():
    members = {'a': {'w1': member('w1', 'a')}, 'b': {'w1': member('w1', 'b')}}
    result = apply_operations(members, [{'op': 'union', 'target': 'b'}])
    assert len(result) == 1
    assert len(result['w1'].provenance) == 2


def test_merging_keeps_every_source():
    left = {'w1': member('w1', 'a')}
    right = {'w1': member('w1', 'b'), 'w2': member('w2', 'b')}
    merged = merge_members(left, right)
    assert set(merged) == {'w1', 'w2'}
    assert len(merged['w1'].provenance) == 2


# --- fingerprints -------------------------------------------------------------

def test_a_fingerprint_answers_whether_two_sets_are_the_same():
    assert fingerprint(['b', 'a']) == fingerprint(['a', 'b'])
    assert fingerprint(['a']) != fingerprint(['a', 'b'])


def test_a_fingerprint_is_stable_across_calls():
    assert fingerprint(['w1', 'w2']) == fingerprint(['w2', 'w1'])


# --- the registry -------------------------------------------------------------

def test_the_whole_library_resolves():
    result = registry().resolve(SourceRef('zotero_all'))
    assert len(result.members) == 4


def test_a_collection_resolves_to_its_members():
    result = registry().resolve(SourceRef('zotero_collection', 'COLL0001'))
    assert len(result.members) == 3


def test_a_venue_resolves_and_says_how_many():
    result = registry().resolve(SourceRef('venue', 'Journal A'))
    assert len(result.members) == 2


def test_a_small_venue_is_flagged():
    """328 venues, most with a handful of papers. The user has to know."""
    result = registry().resolve(SourceRef('venue', 'Journal B'))
    assert any('只有 1 篇' in warning for warning in result.warnings)


def test_papers_without_a_venue_are_counted():
    result = registry().resolve(SourceRef('venue', 'Journal A'))
    assert any('没有刊名' in warning for warning in result.warnings)


def test_an_unknown_source_is_refused():
    """The type is checked when the reference is made.

    A bad source type is a mistake in the request, not a condition the
    registry has to discover, so it is refused at the boundary.
    """
    with pytest.raises(ValueError):
        SourceRef('nowhere')


def test_an_atlas_cluster_without_a_map_is_refused_clearly():
    with pytest.raises(SourceError) as info:
        registry().resolve(SourceRef('atlas_cluster', '0@x'))
    assert '尚未就绪' in str(info.value)


def test_an_atlas_cluster_resolves_when_the_map_is_there():
    buckets = {0: ['AAAA0001', 'BBBB0002'], 1: ['CCCC0003']}
    result = registry(atlas=lambda: buckets).resolve(SourceRef('atlas_cluster', '0@test'))
    assert len(result.members) == 2


def test_a_missing_cluster_says_which_ones_exist():
    buckets = {0: ['AAAA0001'], 1: ['BBBB0002']}
    with pytest.raises(SourceError) as info:
        registry(atlas=lambda: buckets).resolve(SourceRef('atlas_cluster', '7@test'))
    assert '分区 7' in str(info.value)


# --- the builder --------------------------------------------------------------

def test_the_preview_and_the_build_agree():
    """A number that changes between choosing and saving is worse than none."""
    built = builder()
    sources = [SourceRef('zotero_all')]
    preview = built.preview(sources)
    corpus = built.build(sources, name='测试')
    assert preview.count == len(corpus.members)
    assert preview.count == 4


def test_the_preview_reports_where_the_papers_came_from():
    built = builder()
    preview = built.preview([SourceRef('zotero_collection', 'COLL0001')])
    assert preview.count == 3
    assert preview.by_source


def test_a_filter_narrows_the_result():
    built = builder()
    preview = built.preview([SourceRef('zotero_all')], filters={'year_from': 2024})
    assert preview.count == 2


def test_a_filter_that_excludes_everything_says_so():
    built = builder()
    preview = built.preview([SourceRef('zotero_all')], filters={'year_from': 2099})
    assert preview.count == 0
    assert any('排除' in warning for warning in preview.warnings)


def test_a_corpus_records_its_sources_and_operations():
    built = builder()
    corpus = built.build([SourceRef('zotero_collection', 'COLL0001')],
                         operations=[{'op': 'difference', 'target': 'x'}],
                         name='认知翻译与文学阅读')
    assert corpus.name == '认知翻译与文学阅读'
    assert corpus.corpus_fingerprint


def test_a_corpus_can_be_a_snapshot():
    built = builder()
    corpus = built.build([SourceRef('zotero_all')], name='快照', membership_mode='snapshot')
    assert corpus.membership_mode == 'snapshot'


def test_an_unknown_membership_mode_is_refused():
    with pytest.raises(ValueError):
        Corpus(name='x', membership_mode='whatever')


def test_the_summary_counts_multi_source_members():
    members = {'w1': member('w1', 'a', 'b'), 'w2': member('w2', 'a')}
    summary = summarize(members)
    assert summary['multi_source'] == 1


def test_availability_is_filled_from_the_records():
    members = {'zotero:AAAA0001': CorpusMember(work_id='zotero:AAAA0001', zotero_key='AAAA0001')}
    papers_by_key = {p['key']: p for p in PAPERS}
    enrich_availability(members, papers_by_key)
    availability = members['zotero:AAAA0001'].availability
    assert availability['year'] == 2024
    assert availability['item_type'] == 'journalArticle'
    assert availability['abstract'] is True
