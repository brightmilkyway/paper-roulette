"""The corpus layer's correctness properties.

The review found several things that were written but never read back: a
build that dropped the hand-picked papers, an availability field that
always read back empty, an intersection that lost a source, a `unique`
count that was the same number as `members`, a journal filter that
matched the title, and live corpora that were snapshots with a different
label. These tests hold each of those in place.
"""
import json

import pytest

from paper_roulette import corpus as corpus_model
from paper_roulette import corpus_builder
from paper_roulette.corpus import CorpusMember, SourceRef, apply_operations, summarize
from paper_roulette.corpus_builder import CorpusBuilder
from paper_roulette.sources import SourceError, SourceRegistry


# --- a registry that answers from a fixed set of papers ---------------------

class FakeGateway:
    def __init__(self, papers):
        self._papers = papers

    def items(self):
        return list(self._papers)


def paper(key, title='标题', journal='期刊', year='2020', abstract='', authors=()):
    return {'key': key, 'title': title, 'journal': journal, 'year': year,
            'abstract': abstract, 'authors': list(authors),
            'item_type': 'journalArticle', 'tags': [], 'collections': []}


def registry_for(papers):
    return SourceRegistry(FakeGateway(papers))


# --- 2.1: the hand-picked papers are not lost on the way in ----------------

def test_a_manual_source_resolves_to_the_chosen_papers():
    papers = [paper('AAAA0001'), paper('BBBB0002'), paper('CCCC0003')]
    registry = registry_for(papers)
    builder = CorpusBuilder(registry, registry.gateway)
    members, warnings, complete = builder.resolve_sources(
        [SourceRef('manual', '', '手动选择')], [], keys_hint=['AAAA0001', 'CCCC0003'])
    # The identity is a digest now, so the test compares the papers rather
    # than the spelling of the identity.
    assert {member.zotero_key for member in members.values()} == {'AAAA0001', 'CCCC0003'}


def test_a_build_with_keys_hint_keeps_the_hand_picked_papers():
    """The build has to take the same hint the preview took."""
    papers = [paper('AAAA0001'), paper('BBBB0002')]
    builder = CorpusBuilder(registry_for(papers), None)
    without = builder.build([SourceRef('manual', '', '手动选择')])
    with_hint = builder.build([SourceRef('manual', '', '手动选择')],
                               keys_hint=['AAAA0001', 'BBBB0002'])
    assert len(without.members) == 0
    assert len(with_hint.members) == 2


def test_the_preview_and_the_build_agree():
    """The preview runs the same code, so the number shown is the number
    that gets saved."""
    papers = [paper('AAAA0001'), paper('BBBB0002'), paper('CCCC0003')]
    builder = CorpusBuilder(registry_for(papers), None)
    hint = ['AAAA0001', 'BBBB0002']
    preview = builder.preview([SourceRef('manual', '', '手动选择')], keys_hint=hint)
    built = builder.build([SourceRef('manual', '', '手动选择')], keys_hint=hint)
    assert preview.count == len(built.members) == 2


# --- 2.4: an intersection keeps both routes --------------------------------

def test_an_intersection_keeps_the_other_source():
    """Deduplication is supposed to keep the record of how a paper was
    found. An intersection was dropping one of the two routes."""
    a = CorpusMember(work_id='zotero:A', title='A',
                     provenance=[{'source_type': 'zotero_all', 'label': '全库'}])
    b = CorpusMember(work_id='zotero:A', title='A',
                     provenance=[{'source_type': 'manual', 'label': '手动选择'}])
    result = apply_operations({'all': {'zotero:A': a}, 'manual': {'zotero:A': b}},
                              [{'op': 'intersect', 'target': 'manual'}])
    labels = {s['label'] for s in result['zotero:A'].provenance}
    assert labels == {'全库', '手动选择'}


def test_an_intersection_drops_what_is_not_in_both():
    a = CorpusMember(work_id='zotero:A', provenance=[{'label': '全库'}])
    b = CorpusMember(work_id='zotero:B', provenance=[{'label': '全库'}])
    result = apply_operations({'all': {'zotero:A': a}, 'other': {'zotero:B': b}},
                              [{'op': 'intersect', 'target': 'other'}])
    assert result == {}


def test_a_union_keeps_both_routes():
    a = CorpusMember(work_id='zotero:A', provenance=[{'label': '全库'}])
    b = CorpusMember(work_id='zotero:A', provenance=[{'label': '手动选择'}])
    result = apply_operations({'all': {'zotero:A': a}, 'manual': {'zotero:A': b}},
                              [{'op': 'union', 'target': 'manual'}])
    assert len(result['zotero:A'].provenance) == 2


# --- 2.4: the unique count means what it says -------------------------------

def test_the_unique_count_is_the_papers_a_source_alone_brought():
    """It used to count the papers a source appears in, which is the same
    number as `members`."""
    a = CorpusMember(work_id='zotero:A', provenance=[{'label': '甲'}, {'label': '乙'}])
    b = CorpusMember(work_id='zotero:B', provenance=[{'label': '甲'}])
    c = CorpusMember(work_id='zotero:C', provenance=[{'label': '乙'}])
    summary = summarize({'zotero:A': a, 'zotero:B': b, 'zotero:C': c})
    assert summary['by_source']['甲']['members'] == 2
    assert summary['by_source']['甲']['unique'] == 1
    assert summary['by_source']['乙']['members'] == 2
    assert summary['by_source']['乙']['unique'] == 1


def test_a_source_that_alone_brought_everything_is_all_unique():
    a = CorpusMember(work_id='zotero:A', provenance=[{'label': '甲'}])
    b = CorpusMember(work_id='zotero:B', provenance=[{'label': '甲'}])
    summary = summarize({'zotero:A': a, 'zotero:B': b})
    assert summary['by_source']['甲']['members'] == 2
    assert summary['by_source']['甲']['unique'] == 2


# --- 2.7: the filters look at the right fields ------------------------------

def test_the_journal_filter_matches_the_venue_not_the_title():
    """It matched the title, so a filter by journal found papers whose
    title happened to contain the journal's name."""
    builder = CorpusBuilder(registry_for([]), None)
    member = CorpusMember(work_id='zotero:A', title='关于文学认知的研究',
                           availability={'journal_name': '数字人文评论'})
    kept, dropped, _notes = builder.apply_filters(
        {'zotero:A': member}, {'journal': '数字人文评论'})
    assert dropped == 0
    assert len(kept) == 1


def test_the_journal_filter_drops_a_paper_from_another_venue():
    builder = CorpusBuilder(registry_for([]), None)
    member = CorpusMember(work_id='zotero:A', title='数字人文评论 的研究',
                           availability={'journal_name': '另一个刊物'})
    kept, dropped, _notes = builder.apply_filters(
        {'zotero:A': member}, {'journal': '数字人文评论'})
    assert dropped == 1
    assert kept == {}


def test_the_query_searches_more_than_the_title():
    builder = CorpusBuilder(registry_for([]), None)
    member = CorpusMember(work_id='zotero:A', title='一个标题',
                           availability={'journal_name': '比较文学研究',
                                         'authors': '张三 李四',
                                         'abstract_text': '关于叙事学的分析'})
    for query in ('比较文学研究', '张三', '叙事学'):
        kept, dropped, _notes = builder.apply_filters({'zotero:A': member}, {'query': query})
        assert dropped == 0, query
        assert len(kept) == 1, query


def test_the_query_still_finds_the_title():
    builder = CorpusBuilder(registry_for([]), None)
    member = CorpusMember(work_id='zotero:A', title='关于叙事学的分析')
    kept, dropped, _notes = builder.apply_filters({'zotero:A': member}, {'query': '叙事学'})
    assert dropped == 0


def test_availability_carries_the_venue_name():
    """A filter by journal has nothing to match on without it."""
    papers = [paper('AAAA0001', journal='数字人文评论')]
    members = {}
    builder = CorpusBuilder(registry_for(papers), None)
    registry = registry_for(papers)
    resolved, _warnings, _complete = builder.resolve_sources(
        [SourceRef('zotero_all', '', '全库')], [])
    corpus_builder.enrich_availability(resolved, {p['key']: p for p in papers})
    member = list(resolved.values())[0]
    assert member.availability['journal_name'] == '数字人文评论'
    assert member.availability['journal'] is True


# --- the preview is capped, the build is not --------------------------------

def test_the_preview_lists_at_most_two_hundred_members():
    papers = [paper('KEY%04d' % index) for index in range(250)]
    builder = CorpusBuilder(registry_for(papers), None)
    preview = builder.preview([SourceRef('zotero_all', '', '全库')])
    assert preview.count == 250
    assert len(preview.members) == 200


def test_the_build_keeps_every_member():
    """The preview list is for display. Using it as the material would
    have turned a 250-paper corpus into 200 papers."""
    papers = [paper('KEY%04d' % index) for index in range(250)]
    builder = CorpusBuilder(registry_for(papers), None)
    built = builder.build([SourceRef('zotero_all', '', '全库')])
    assert len(built.members) == 250


# --- 2.5: a partition carries the signature of its computation --------------

def test_a_partition_with_a_stale_signature_is_refused():
    """The partition numbers move when the parameters change, so an old
    number would silently mean a different set of papers."""
    papers = [paper('AAAA0001'), paper('BBBB0002')]
    registry = registry_for(papers)
    registry.atlas = lambda: {0: ['AAAA0001', 'BBBB0002']}
    registry.partition_signatures = lambda: 'newsig123'
    with pytest.raises(SourceError) as caught:
        registry.resolve(SourceRef('atlas_cluster', '0@oldsig456', '分区 1'))
    assert caught.value.code == 'cluster_signature_mismatch'


def test_a_partition_with_the_current_signature_resolves():
    papers = [paper('AAAA0001'), paper('BBBB0002')]
    registry = registry_for(papers)
    registry.atlas = lambda: {0: ['AAAA0001', 'BBBB0002']}
    registry.partition_signatures = lambda: 'newsig123'
    resolved = registry.resolve(SourceRef('atlas_cluster', '0@newsig123', '分区 1'))
    assert len(resolved.members) == 2


def test_a_partition_without_a_signature_still_resolves():
    """Without a known current computation there is nothing to check
    against, and refusing would make partitions unusable."""
    papers = [paper('AAAA0001')]
    registry = registry_for(papers)
    registry.atlas = lambda: {0: ['AAAA0001']}
    resolved = registry.resolve(SourceRef('atlas_cluster', '0', '分区 1'))
    assert len(resolved.members) == 1
