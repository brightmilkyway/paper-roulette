import pytest

from paper_roulette import export

REPORT = {
    'id': 'R1',
    'created': '2026-12-03T12:00:00+00:00',
    'paper_keys': ['ABCD1234', 'EFGH5678'],
    'result': {
        'title': '多文献横向综合',
        'coverage': 'mixed',
        'model': 'deepseek-flash',
        'warnings': ['页码为 PDF 物理页。'],
        'sections': [
            {'heading': '整体概览', 'claims': [
                {'text': '一句推断', 'kind': 'inference',
                 'evidence': [{'key': 'ABCD1234', 'page': 11, 'quote': '原文片段',
                               'source': 'pdf', 'verified': True}]},
                {'text': '无证据的原文陈述', 'kind': 'source', 'evidence': []},
            ]},
        ],
        'cards': [
            {'title': '逐篇：论文一', 'coverage': 'partial', 'warnings': [], 'source_keys': ['ABCD1234'],
             'sections': [{'heading': '核心问题', 'claims': [
                 {'text': '卡片的论断', 'kind': 'uncertain', 'evidence': []}]}]},
        ],
    },
}

PAPER = {'key': 'ABCD1234', 'title': 'A "Quoted" Title', 'authors': ['林明'],
         'year': 2026, 'journal': '比较文学', 'doi': '10.1234/abc'}


def test_markdown_has_front_matter_and_sections():
    md = export.report_markdown(REPORT)
    assert md.startswith('---\n')
    assert 'paper_keys: [ABCD1234, EFGH5678]' in md
    assert 'coverage: "mixed"' in md
    assert '## 整体概览' in md
    assert '[inference] 一句推断' in md
    assert '> 原文片段' in md
    assert 'PDF 物理页 11' in md
    assert '逐篇：论文一' in md


def test_markdown_escapes_quotes_in_title():
    md = export.report_markdown({'created': 'x', 'paper_keys': [], 'result': {'title': 'He said "hi"'}})
    assert 'title: "He said \'hi\'"' in md


def test_html_contains_headings_and_evidence():
    html = export.report_html_body(REPORT)
    assert '<h1>多文献横向综合</h1>' in html
    assert '<h2>整体概览</h2>' in html
    assert '<blockquote>原文片段' in html
    assert 'PDF 物理页 11' in html
    assert 'AI 推断' in html and '原文陈述' in html


def test_html_escapes_markup_in_content():
    html = export.report_html_body({'created': 'x', 'paper_keys': [], 'result': {
        'title': '<script>alert(1)</script>', 'sections': []}})
    assert '<script>' not in html
    assert '&lt;script&gt;' in html


def test_standalone_html_has_copy_button():
    html = export.report_html(REPORT)
    assert '<!doctype html>' in html
    assert 'id="copy"' in html
    assert '复制到 OneNote' in html


def test_note_markdown_and_html():
    md = export.note_markdown(PAPER, '一个想法\n第二行')
    assert md.startswith('---\n')
    assert 'paper_key: ABCD1234' in md
    assert '## 我的笔记' in md
    assert '一个想法' in md
    html = export.note_html(PAPER, '一个想法')
    assert '<h2>我的笔记</h2>' in html
    assert '一个想法' in html


def test_note_html_escapes():
    html = export.note_html(PAPER, '<img onerror=alert(1)>')
    assert '<img' not in html
    assert '&lt;img' in html
