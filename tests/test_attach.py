"""Putting a report into Zotero.

Where a report goes follows from what it is about, so a report on one
paper becomes a note under it and a report on several becomes a standalone
note with a short pointer on each. These tests hold that split, the
marker that makes attaching twice an update, and the wording that keeps a
machine's reading distinguishable from the reader's own.
"""
import json

import pytest

from paper_roulette import attach


def report(report_id='abc123def456', keys=('AAAA0001',), title='测试报告',
           coverage='fulltext', model='test-model'):
    return {
        'id': report_id,
        'created': '2026-12-06T12:00:00+00:00',
        'paper_keys': list(keys),
        'result': {
            'title': title, 'coverage': coverage, 'model': model,
            'warnings': ['仅基于可用的部分 PDF 文本。'],
            'sections': [{'heading': '提出研究问题',
                          'claims': [{'text': '作者把问题界定为 X。', 'kind': 'source',
                                      'evidence': [{'key': keys[0] if keys else '',
                                            'page': 1,
                                                    'quote': 'a quote', 'source': 'pdf',
                                                    'verified': True}]}]}],
        },
    }


def papers(*keys):
    return [{'key': key, 'title': '示例文献 %s 的标题足够长' % key, 'present': True}
            for key in keys]


# --- the marker ---------------------------------------------------------------

def test_the_marker_can_be_found_again():
    text = '正文\n\n%s\n\n更多' % attach.marker('abc123def456')
    assert attach.find_marker(text) == 'abc123def456'


def test_a_note_without_a_marker_yields_nothing():
    assert attach.find_marker('普通笔记') is None
    assert attach.find_marker('') is None
    assert attach.find_marker(None) is None


def test_the_marker_survives_the_note_sanitiser():
    """It must be plain text.

    An HTML comment is escaped to `&lt;!-- ... --&gt;` on the way into
    Zotero, so a marker written that way is invisible to this module after
    the round trip and the recovery path does not exist. Verified against
    a real note, which is how the escaping was found.
    """
    body = attach.marker('abc123def456')
    # Nothing a sanitiser would escape, and nothing Markdown would eat.
    for dangerous in ('<', '>', '&', '*', '_', '`', '[', ']'):
        assert dangerous not in body, '标记里的 %r 会被转义或当格式吃掉' % dangerous
    assert attach.find_marker(body) == 'abc123def456'


def test_the_body_carries_its_own_heading():
    """`notes update` has no title flag, so replacing the text would drop
    the heading that `notes create --title` added. The heading lives in the
    body instead, and creating and updating produce the same note."""
    body = attach.note_body(report(), papers('AAAA0001'))
    first = body.splitlines()[0]
    assert first.startswith('# ')
    assert '阅读报告' in first


def test_the_pointer_body_carries_its_own_heading():
    body = attach.pointer_body(report(keys=('A', 'B')), papers('A'))
    assert body.splitlines()[0].startswith('# ')
    assert '参与' in body.splitlines()[0]


def test_the_marker_sits_at_the_end():
    """Where it does not disturb reading or the heading."""
    body = attach.note_body(report(), papers('AAAA0001'))
    assert body.rstrip().endswith(attach.marker('abc123def456'))


# --- what the note says about itself ------------------------------------------

def test_the_note_says_it_was_written_by_a_machine():
    """In a year it must not be mistaken for the reader's own thinking."""
    body = attach.note_body(report())
    assert '机器阅读' in body
    assert '不是你的笔记' in body


def test_the_provenance_names_the_model_and_the_coverage():
    body = attach.note_body(report())
    assert 'test-model' in body
    assert '全文' in body


def test_the_provenance_carries_the_warnings():
    body = attach.note_body(report())
    assert '仅基于可用的部分 PDF 文本' in body


def test_coverage_is_written_in_words():
    assert '仅摘要' in attach.note_body(report(coverage='abstract'))
    assert '部分全文' in attach.note_body(report(coverage='partial'))
    assert '仅题录' in attach.note_body(report(coverage='metadata'))


def test_a_coverage_value_with_no_translation_is_not_shown_raw():
    """`mixed` reached a real note as the bare word."""
    assert '各篇范围不一' in attach.note_body(report(coverage='mixed'))


def test_an_unknown_coverage_value_says_so_rather_than_leaking_itself():
    row = report(coverage='something-new')
    header = attach.provenance(row['result'], row['created'], 1)
    assert '未标注' in header
    assert 'something-new' not in header
    # The export's YAML block is for machines and keeps the raw value.
    assert 'something-new' in attach.note_body(row)


def test_repeated_warnings_are_shown_once():
    """Three phrasings of the PDF-page caveat buried the rest."""
    row = report()
    row['result']['warnings'] = [
        '页码为 PDF 物理页（从 1 起）；印刷页码未知。',
        '引用页码均为 PDF 物理页（从1开始），不是印刷页码。',
        '页码为 PDF 物理页（从1起），不是印刷页码。',
        '材料范围只覆盖了部分页面。',
    ]
    kept = attach._distinct_warnings(row['result'])
    assert any('部分页面' in line for line in kept), '有信息的那条不能被挤掉'
    # The header block, not the whole note: the export renderer lists the
    # warnings in the report body as well, and that is its own business.
    header = attach.provenance(row['result'], row['created'], 1)
    assert header.count('不是印刷页码') <= 1
    assert '部分页面' in header


def test_warnings_are_capped():
    row = report()
    row['result']['warnings'] = ['完全不同的事情 %d' % index for index in range(10)]
    assert len(attach._distinct_warnings(row['result'])) <= 3


def test_no_warnings_means_no_line():
    row = report()
    row['result']['warnings'] = []
    assert '生成时的提示' not in attach.note_body(row)


def test_the_body_carries_the_report_itself():
    body = attach.note_body(report())
    assert '作者把问题界定为 X。' in body


def test_the_body_carries_the_marker():
    assert attach.find_marker(attach.note_body(report())) == 'abc123def456'


def test_the_body_does_not_render_the_report_a_second_way():
    """The export module renders; this module only wraps."""
    from paper_roulette.export import report_markdown
    rendered = report_markdown(report())
    assert rendered.strip() in attach.note_body(report())


# --- titles -------------------------------------------------------------------

def test_a_single_paper_report_is_a_reading_report():
    assert attach.note_title(report()['result'], papers('AAAA0001')).startswith('阅读报告：')


def test_a_multi_paper_report_says_how_many():
    title = attach.note_title(report(keys=('A', 'B', 'C'))['result'], papers('A', 'B', 'C'))
    assert title.startswith('对比报告：')
    assert '3 篇' in title


def test_a_very_long_title_is_capped():
    result = report(title='长' * 400)['result']
    assert len(attach.note_title(result, papers('A'))) <= attach.MAX_TITLE_CHARS


# --- the plan -----------------------------------------------------------------

def test_one_paper_means_a_child_note():
    plan = attach.plan(report(), papers('AAAA0001'))
    assert plan['target'] == 'child'
    assert [step['kind'] for step in plan['steps']] == ['child']


def test_several_papers_mean_a_standalone_note_and_pointers():
    row = report(keys=('A', 'B', 'C'))
    plan = attach.plan(row, papers('A', 'B', 'C'))
    assert plan['target'] == 'standalone'
    kinds = [step['kind'] for step in plan['steps']]
    assert kinds[0] == 'standalone'
    assert kinds.count('pointer') == 3


def test_pointers_can_be_turned_off():
    row = report(keys=('A', 'B'))
    plan = attach.plan(row, papers('A', 'B'), pointers=False)
    assert [step['kind'] for step in plan['steps']] == ['standalone']


def test_the_plan_reports_the_size_before_writing():
    plan = attach.plan(report(keys=('A', 'B')), papers('A', 'B'))
    assert plan['total_bytes'] > 0
    assert all(step['bytes'] > 0 for step in plan['steps'])


def test_the_plan_says_writing_needs_zotero_running():
    assert 'Zotero' in attach.plan(report(), papers('AAAA0001'))['note']


def test_a_stored_key_turns_a_create_into_an_update():
    stored = {'child': 'NOTEKEY1'}
    plan = attach.plan(report(), papers('AAAA0001'), stored=stored)
    assert plan['steps'][0]['action'] == 'update'
    assert plan['steps'][0]['existing_key'] == 'NOTEKEY1'


def test_a_stored_standalone_key_turns_it_into_an_update():
    stored = {'standalone': 'NOTEKEY2'}
    plan = attach.plan(report(keys=('A', 'B')), papers('A', 'B'), stored=stored)
    assert plan['steps'][0]['action'] == 'update'
    assert plan['steps'][0]['existing_key'] == 'NOTEKEY2'


def test_the_plan_names_the_papers_that_are_gone():
    row = report(keys=('A', 'GONE0001'))
    plan = attach.plan(row, papers('A'))
    assert plan['missing'] == ['GONE0001']


def test_a_report_with_no_keys_is_treated_as_single():
    row = report(keys=())
    assert attach.plan(row, [])['target'] == 'child'


# --- the pointer note ---------------------------------------------------------

def test_the_pointer_says_which_comparison_this_paper_was_in():
    row = report(keys=('A', 'B'))
    body = attach.pointer_body(row, papers('A'), 'STANDALONE1')
    assert '参与了' in body
    assert attach.find_marker(body) == 'abc123def456'


def test_the_pointer_links_to_the_standalone_note():
    row = report(keys=('A', 'B'))
    body = attach.pointer_body(row, papers('A'), 'STANDALONE1')
    assert 'zotero://select/library/items/STANDALONE1' in body


def test_the_pointer_is_far_smaller_than_the_report():
    """A group report under every paper is most of a megabyte; the pointer
    is what belongs beside one paper."""
    row = report(keys=('A', 'B', 'C', 'D', 'E', 'F'))
    full = len(attach.note_body(row, papers('A', 'B', 'C', 'D', 'E', 'F')).encode('utf-8'))
    pointer = len(attach.pointer_body(row, papers('A'), 'S1').encode('utf-8'))
    assert pointer < full


def test_a_pointer_without_a_standalone_key_still_reads():
    body = attach.pointer_body(report(keys=('A', 'B')), papers('A'))
    assert '参与了' in body
    assert 'zotero://' not in body


def test_the_pointer_also_says_it_was_written_by_a_machine():
    body = attach.pointer_body(report(keys=('A', 'B')), papers('A'))
    assert '机器阅读' in body


# --- claims that name a paper -------------------------------------------------

def _claiming_report():
    row = report(keys=('A', 'B'))
    row['result']['sections'] = [
        {'heading': '对照', 'claims': [
            {'text': '两篇都用了同一套量表。', 'kind': 'inference', 'evidence': []},
            {'text': '示例文献 AAAA0001 的标题足够长把判断建立在小样本上。',
             'kind': 'source', 'evidence': []},
            {'text': '另一条不点名任何文献的论断。', 'kind': 'inference', 'evidence': []},
        ]},
    ]
    return row


def test_only_claims_naming_a_paper_are_picked_up():
    found = attach.relevant_claims(_claiming_report()['result'], papers('AAAA0001'))
    assert len(found) == 1
    assert 'AAAA0001' in found[0]


def test_a_short_title_is_not_used_for_matching():
    """Matching on a two-word title would pull in everything."""
    result = _claiming_report()['result']
    assert attach.relevant_claims(result, [{'key': 'A', 'title': '知识'}]) == []


def test_no_papers_means_no_claims():
    assert attach.relevant_claims(_claiming_report()['result'], []) == []


def test_the_pointer_lists_the_claims_that_name_the_paper():
    body = attach.pointer_body(_claiming_report(), papers('AAAA0001'))
    assert '报告里点名这篇的地方' in body
    assert '小样本' in body


def test_the_pointer_says_so_when_nothing_names_the_paper():
    body = attach.pointer_body(_claiming_report(), papers('ZZZZ9999'))
    assert '没有单独点名这篇' in body


# --- a deleted note is not an updateable one ----------------------------------

def test_a_key_whose_note_is_gone_is_dropped():
    stored = {'standalone': 'GONE0001', 'child': '', 'pointers': {}}
    usable, dropped = attach.drop_stale(stored, {'OTHERKEY'})
    assert usable['standalone'] == ''
    assert dropped == ['GONE0001']


def test_a_key_whose_note_is_there_is_kept():
    stored = {'standalone': 'THERE001', 'child': '', 'pointers': {}}
    usable, dropped = attach.drop_stale(stored, {'THERE001'})
    assert usable['standalone'] == 'THERE001'
    assert dropped == []


def test_a_gone_pointer_is_dropped_and_a_live_one_is_kept():
    stored = {'standalone': '', 'child': '',
              'pointers': {'AAAA0001': 'GONE0002', 'BBBB0002': 'THERE002'}}
    usable, dropped = attach.drop_stale(stored, {'THERE002'})
    assert usable['pointers'] == {'BBBB0002': 'THERE002'}
    assert dropped == ['GONE0002']


def test_not_knowing_keeps_every_key():
    """Guessing "deleted" would silently create duplicates, which is worse
    than trying a key and reporting the failure."""
    stored = {'standalone': 'MAYBE001', 'child': '', 'pointers': {'A': 'MAYBE002'}}
    usable, dropped = attach.drop_stale(stored, None)
    assert usable['standalone'] == 'MAYBE001'
    assert usable['pointers'] == {'A': 'MAYBE002'}
    assert dropped == []


def test_dropping_leaves_the_rest_of_the_row_alone():
    stored = {'standalone': 'GONE0001', 'child': 'THERE003',
              'pointers': {'A': 'THERE004'}}
    usable, dropped = attach.drop_stale(stored, {'THERE003', 'THERE004'})
    assert usable['child'] == 'THERE003'
    assert usable['pointers'] == {'A': 'THERE004'}
    assert dropped == ['GONE0001']


def test_a_dropped_key_turns_the_plan_into_a_create():
    """The interface must not promise an update that will not happen."""
    row = report(keys=('A', 'B'))
    stale = {'standalone': 'GONE0001', 'pointers': {'A': 'GONE0002', 'B': 'GONE0003'}}
    usable, _dropped = attach.drop_stale(stale, set())
    plan = attach.plan(row, papers('A', 'B'), stored=usable)
    assert all(step['action'] == 'create' for step in plan['steps'])


def test_an_empty_stored_row_is_fine():
    usable, dropped = attach.drop_stale({}, {'ANYTHING'})
    assert dropped == []
    assert usable.get('pointers') == {}


def test_none_as_a_stored_row_is_fine():
    usable, dropped = attach.drop_stale(None, set())
    assert dropped == []


# --- reading paper keys off a stored row --------------------------------------

def test_paper_keys_come_back_from_a_json_string():
    """Stored rows carry the keys as JSON, not as a list."""
    assert attach.paper_keys_of({'paper_keys': json.dumps(['A', 'B'])}) == ['A', 'B']


def test_paper_keys_already_a_list_are_kept():
    assert attach.paper_keys_of({'paper_keys': ['A']}) == ['A']


def test_broken_paper_keys_yield_nothing_rather_than_raising():
    assert attach.paper_keys_of({'paper_keys': 'not json'}) == []
    assert attach.paper_keys_of({}) == []
