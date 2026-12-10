"""Exports carry the paragraphs, and keep the claims checkable.

The requirement: what a reader sees on screen and what they get in Markdown,
HTML or a Zotero note must be the same report. An export that silently dropped
the paragraphs would make the narrative layer a screen-only feature; one that
dropped the claims would make the export unverifiable, which is worse.
"""
from paper_roulette import export


def report_with_paragraphs():
    return {
        'created': '2026-12-10 12:00',
        'paper_keys': ['ABCD1234'],
        'result': {
            'title': '一篇论文',
            'coverage': 'fulltext',
            'warnings': [],
            'sections': [{
                'heading': '论文提出的问题',
                'paragraphs': [{
                    'text': '论文从一个具体问题出发，这个问题决定了后面所有的选择。',
                    'claim_refs': ['s1.c1'],
                }],
                'claims': [{
                    'text': '论文以计算情感分析能否增益文学解读为核心问题。',
                    'kind': 'source',
                    'evidence': [{'key': 'ABCD1234', 'page': 1,
                                  'quote': 'What can we learn?', 'verified': True}],
                }],
            }],
        },
    }


def report_without_paragraphs():
    data = report_with_paragraphs()
    for section in data['result']['sections']:
        section.pop('paragraphs')
    return data


def test_markdown_leads_with_the_paragraph():
    text = export.report_markdown(report_with_paragraphs())
    assert '论文从一个具体问题出发' in text
    # The prose must come before the claim it rests on, or a reader meets the
    # evidence before the sentence it supports.
    assert text.index('论文从一个具体问题出发') < text.index('核心问题')


def test_markdown_keeps_the_claims_and_quotations():
    """An export nobody can check is worse than a longer one."""
    text = export.report_markdown(report_with_paragraphs())
    assert '核心问题' in text
    assert 'What can we learn?' in text


def test_html_leads_with_the_paragraph():
    body = export.report_html_body(report_with_paragraphs())
    assert '论文从一个具体问题出发' in body
    assert 'class="para"' in body


def test_html_keeps_the_claims():
    body = export.report_html_body(report_with_paragraphs())
    assert '核心问题' in body


def test_an_old_report_without_paragraphs_still_exports():
    """Compatibility is structural: the field is optional everywhere."""
    text = export.report_markdown(report_without_paragraphs())
    assert '核心问题' in text
    assert '论文从一个具体问题出发' not in text


def test_an_old_report_still_exports_html():
    body = export.report_html_body(report_without_paragraphs())
    assert '核心问题' in body
    assert 'class="para"' not in body


def test_the_zotero_report_note_carries_the_paragraph():
    """Reports reach Zotero through attach.note_body, which uses report_markdown.

    Tested at that seam rather than on note_markdown, which is for reading notes
    about a single paper and is a different export.
    """
    from paper_roulette import attach
    body = attach.note_body(report_with_paragraphs())
    assert '论文从一个具体问题出发' in body


def test_the_zotero_report_note_keeps_the_claims():
    from paper_roulette import attach
    body = attach.note_body(report_with_paragraphs())
    assert '核心问题' in body
