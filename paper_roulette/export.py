"""Export findings as Markdown and HTML.

Two audiences, one source of truth:
- Markdown (with YAML front matter) for tools that keep plain text: Obsidian,
  any editor, version control.
- HTML for OneNote: it preserves heading levels, lists and blockquotes when
  pasted, and it can be printed or filed as a standalone document.
"""
from __future__ import annotations

import html as html_module

ONE_NOTE_CSS = """
:root{color-scheme:light}
body{font:16px/1.75 'Microsoft YaHei','Segoe UI',sans-serif;color:#222;background:#fff;max-width:820px;margin:0 auto;padding:32px 28px}
h1{font-size:26px;border-bottom:2px solid #d8dcd2;padding-bottom:8px}
h2{font-size:21px;margin-top:28px}
h3{font-size:17px;margin-top:22px}
blockquote{margin:10px 0;padding:8px 14px;border-left:3px solid #b8c79c;background:#f6f7f2;color:#4c5747}
.meta{color:#7a8377;font-size:13px}
.kind{display:inline-block;font-size:11px;border:1px solid #ccd4c2;border-radius:3px;padding:1px 6px;color:#78836f;margin-right:8px}
.warn{background:#faf3e4;border:1px solid #eadcc0;color:#8a6d3f;padding:8px 12px;margin:8px 0;font-size:14px}
ul,ol{padding-left:26px}
table{border-collapse:collapse;width:100%}
td,th{border:1px solid #d8dcd2;padding:6px 10px}
pre{background:#f4f5f1;padding:10px 14px;overflow:auto}
code{background:#f4f5f1;padding:1px 4px}
.toolbar{max-width:820px;margin:0 auto;padding:12px 28px 0;display:flex;gap:10px;align-items:center}
.toolbar button{padding:8px 16px;border:1px solid #456b4a;background:#456b4a;color:#fff;border-radius:4px;font-size:14px;cursor:pointer}
.toolbar button.secondary{background:#fff;color:#456b4a}
.toolbar span{font-size:13px;color:#7a8377}
"""

KIND_LABEL = {'source': '原文陈述', 'inference': 'AI 推断', 'uncertain': '待核'}
COVERAGE_LABEL = {'fulltext': '全文', 'partial': '部分全文', 'abstract': '仅摘要',
                  'metadata': '仅元数据', 'mixed': '混合'}


def _e(text):
    return html_module.escape(str(text or ''), quote=True)


def _coverage(value):
    return COVERAGE_LABEL.get(str(value or ''), str(value or ''))


def _front_matter(title, created, keys, coverage, model):
    return [
        '---',
        'title: "' + str(title or '').replace('"', "'") + '"',
        'created: "' + str(created or '') + '"',
        'paper_keys: [' + ', '.join(keys) + ']',
        'coverage: "' + str(coverage or '') + '"',
        'model: "' + str(model or '') + '"',
        '---',
        '',
    ]


def report_markdown(report):
    """Markdown export of a saved analysis report."""
    result = report['result']
    lines = _front_matter(result.get('title', '探索报告'), report['created'],
                          report['paper_keys'], result.get('coverage'), result.get('model'))
    lines.extend(['# ' + result.get('title', '探索报告'), '',
                  '生成时间：' + report['created'], '',
                  '文献标识：' + ', '.join(report['paper_keys']), ''])

    def render(value, level=2):
        lines.extend(['#' * level + ' ' + value.get('title', ''), ''])
        if value.get('coverage'):
            lines.extend(['材料范围：' + str(value['coverage']), ''])
        for warning in value.get('warnings', []):
            lines.extend(['提示：' + str(warning), ''])
        for section in value.get('sections', []):
            lines.extend(['#' * min(level + 1, 6) + ' ' + section.get('heading', ''), ''])
            # Paragraphs first when they exist. The claims still follow, because
            # an export a reader cannot check is worse than one that is longer:
            # the point of the report is that every sentence can be traced back.
            paragraphs = section.get('paragraphs') or []
            for paragraph in paragraphs:
                lines.extend([str(paragraph.get('text') or '').strip(), ''])
            if paragraphs:
                lines.extend(['<!-- 依据的论断 -->', ''])
            for claim in section.get('claims', []):
                lines.extend(['[' + claim.get('kind', 'uncertain') + '] ' + claim.get('text', ''), ''])
                for ev in claim.get('evidence', []):
                    lines.extend(['> ' + ev.get('quote', '') + '\n> — ' + ev.get('key', '')
                                  + ('，PDF 物理页 ' + str(ev['page']) if ev.get('page') else '，摘要'), ''])
        for card in value.get('cards', []):
            render(card, min(level + 1, 6))
    render(result)
    return '\n'.join(lines)


def report_html_body(report):
    """The report as an HTML fragment, ready to paste into OneNote."""
    result = report['result']
    parts = ['<h1>' + _e(result.get('title', '探索报告')) + '</h1>',
             '<p class="meta">生成时间：' + _e(report['created']) + ' ｜ 文献标识：'
             + _e(', '.join(report['paper_keys'])) + '</p>']

    def render(value):
        if value.get('coverage'):
            parts.append('<p class="meta">材料范围：' + _e(value['coverage']) + '</p>')
        for warning in value.get('warnings', []):
            parts.append('<p class="warn">' + _e(warning) + '</p>')
        for section in value.get('sections', []):
            parts.append('<h2>' + _e(section.get('heading', '')) + '</h2>')
            # Paragraphs first, claims after: the same order as the screen, so
            # a pasted report reads the same way as the one in the app.
            for paragraph in section.get('paragraphs') or []:
                parts.append('<p class="para">'
                             + _e(str(paragraph.get('text') or '').strip()) + '</p>')
            if section.get('paragraphs'):
                parts.append('<p class="meta">以下为依据的论断</p>')
            for claim in section.get('claims', []):
                kind = claim.get('kind', 'uncertain')
                parts.append('<p><span class="kind">' + _e(KIND_LABEL.get(kind, kind))
                             + '</span>' + _e(claim.get('text', '')) + '</p>')
                for ev in claim.get('evidence', []):
                    location = ('PDF 物理页 ' + str(ev['page'])) if ev.get('page') else '摘要'
                    parts.append('<blockquote>' + _e(ev.get('quote', ''))
                                 + '<br><span class="meta">— ' + _e(ev.get('key', ''))
                                 + ' · ' + _e(location) + '</span></blockquote>')
        for card in value.get('cards', []):
            parts.append('<h3>' + _e(card.get('title', '')) + '</h3>')
            render(card)
    render(result)
    return '\n'.join(parts)


def report_html(report, *, standalone=True):
    """A standalone HTML document; paste into OneNote or print to PDF."""
    body = report_html_body(report)
    if not standalone:
        return body
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>' + _e(report['result'].get('title', '探索报告')) + '</title>'
            '<style>' + ONE_NOTE_CSS + '</style></head><body>'
            '<div class="toolbar"><button id="copy">复制到 OneNote</button>'
            '<button id="print" class="secondary">打印或存为 PDF</button>'
            '<span>复制后直接粘贴到 OneNote，标题层级与引用会保留。</span></div>'
            '<article>' + body + '</article>'
            '<script src="/static/export.js"></script></body></html>')


def note_markdown(paper, note):
    """Markdown export of one reading note, with the bibliographic record."""
    meta = [paper.get('title', ''), ' / '.join(paper.get('authors', []) or []),
            str(paper.get('year') or ''), paper.get('journal', ''),
            ('DOI: ' + paper['doi']) if paper.get('doi') else '']
    lines = ['---',
             'title: "' + str(paper.get('title', '')).replace('"', "'") + '"',
             'paper_key: ' + str(paper.get('key', '')),
             '---', '',
             '# ' + str(paper.get('title', '')), '',
             '> ' + ' · '.join(x for x in meta if x), '',
             '## 我的笔记', '', str(note or ''), '']
    return '\n'.join(lines)


def note_html(paper, note, *, standalone=True):
    """HTML export of one reading note, for OneNote."""
    meta = [paper.get('title', ''), ' / '.join(paper.get('authors', []) or []),
            str(paper.get('year') or ''), paper.get('journal', ''),
            ('DOI: ' + paper['doi']) if paper.get('doi') else '']
    body = ('<h1>' + _e(paper.get('title', '')) + '</h1>'
            '<p class="meta">' + _e(' · '.join(x for x in meta if x)) + '</p>'
            '<h2>我的笔记</h2>'
            '<p>' + _e(note or '').replace('\n', '<br>') + '</p>')
    if not standalone:
        return body
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>' + _e(paper.get('title', '笔记')) + '</title>'
            '<style>' + ONE_NOTE_CSS + '</style></head><body>'
            '<div class="toolbar"><button id="copy">复制到 OneNote</button>'
            '<button id="print" class="secondary">打印或存为 PDF</button>'
            '<span>复制后直接粘贴到 OneNote。</span></div>'
            '<article>' + body + '</article>'
            '<script src="/static/export.js"></script></body></html>')
