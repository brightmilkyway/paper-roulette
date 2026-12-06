"""Put a report into Zotero, next to the literature it is about.

The tool's own database is the working copy. A report someone wants to keep
belongs with the papers, because that is where they will look for it in a
year — and because Zotero syncs and the tool's own directory does not.

Where a report goes follows from what it is about:

* A report on one paper is about that paper, so it becomes a child note
  under it.
* A report on several papers is about the group, and Zotero has no home for
  a group of items. It becomes a standalone note, and each paper it covers
  gets a short pointer to it.

A multi-paper report is not copied under every paper it mentions. A
measured six-paper report is about 87 KB of Markdown; six copies is half a
megabyte of notes, and three quarters of the text is about the other
papers anyway. The pointer is what belongs beside the paper — the fact
that a comparison exists and how to reach it.

Nothing is written unless someone asks. Reading this tool never touches the
library; writing does, and it needs Zotero running.
"""
from __future__ import annotations

import re

from .export import report_markdown

#: Marks a note as this tool's, so a note whose key was lost can be found
#: again. It is plain text on purpose: the note sanitiser escapes an HTML
#: comment to `&lt;!-- ... --&gt;`, so an invisible marker would be
#: invisible to this module too. It sits at the end, where it does not
#: interfere with reading or with the heading.
MARKER = 'Paper Roulette 报告标记：%s'
MARKER_RE = re.compile(r'Paper Roulette 报告标记：([0-9a-f]{6,64})')

#: Zotero's own tags, so a user can find everything this tool wrote.
TAG = 'Paper Roulette'

#: A title longer than this is unreadable in Zotero's note list.
MAX_TITLE_CHARS = 120


def marker(report_id: str) -> str:
    return MARKER % str(report_id)


def find_marker(text: str):
    """The report id a note claims to hold, or None."""
    match = MARKER_RE.search(str(text or ''))
    return match.group(1) if match else None


def _coverage_words(coverage) -> str:
    """How much of the paper was read, in words.

    An unrecognised value shows as unmarked rather than as itself: the raw
    value tells the reader nothing and leaks the tool's own vocabulary.
    """
    return {'fulltext': '全文', 'partial': '部分全文', 'abstract': '仅摘要',
            'metadata': '仅题录', 'mixed': '各篇范围不一',
            'external': '外部目录文献'}.get(str(coverage or ''), '未标注')


def _distinct_warnings(result: dict, limit: int = 3) -> list:
    """Warnings worth repeating, without three phrasings of one thing.

    The analysis emits several near-identical notes about PDF page
    numbering. Repeating all of them in a note header buries the ones that
    carry information.
    """
    seen, out = [], []
    for warning in result.get('warnings') or []:
        line = ' '.join(str(warning).split())
        if not line:
            continue
        # A warning is a repeat when it shares most of its words with one
        # already kept.
        words = set(re.findall(r'[\u4e00-\u9fff]{2,}|[A-Za-z]{3,}', line))
        if words and any(len(words & other) >= max(3, len(words) // 2)
                         for other in seen):
            continue
        seen.append(words)
        out.append(line)
        if len(out) >= limit:
            break
    return out


def provenance(result: dict, created: str, paper_count: int) -> str:
    """What the reader must know about this note before trusting it.

    A note that does not say it was written by a machine is worse than no
    note: in a year it is indistinguishable from the reader's own thinking.
    """
    lines = ['> **这是 Paper Roulette 生成的机器阅读，不是你的笔记。**',
             '>',
             '> - 生成时间：%s' % (str(created or '')[:19] or '未知'),
             '> - 模型：%s' % (result.get('model') or '未知'),
             '> - 材料范围：%s%s' % (_coverage_words(result.get('coverage')),
                                     '（共 %d 篇）' % paper_count if paper_count > 1 else '')]
    warnings = _distinct_warnings(result)
    if warnings:
        lines.append('> - 生成时的提示：%s' % '；'.join(warnings))
    lines.extend(['>',
                  '> 删除本条笔记不会影响条目本身。',
                  ''])
    return '\n'.join(lines)


def note_title(result: dict, papers: list | None = None, report_id: str = '') -> str:
    """A title that says what the report is and which papers it covers."""
    base = str(result.get('title') or '探索报告').strip()
    papers = papers or []
    if len(papers) > 1:
        base = '对比报告：%s（%d 篇）' % (base, len(papers))
    elif len(papers) == 1:
        base = '阅读报告：%s' % base
    else:
        base = '探索报告：%s' % base
    return base[:MAX_TITLE_CHARS]


def note_body(report: dict, papers: list | None = None) -> str:
    """The note's Markdown: what it is, the report, then the marker.

    The heading is part of the body rather than left to `--title`, because
    `notes update` has no title flag and replacing the text would drop it.

    The report itself is rendered by the export module rather than by a
    second renderer here; two renderers of one thing drift apart.
    """
    result = report.get('result') or {}
    report_id = str(report.get('id') or '')
    papers = papers or []
    parts = ['# ' + note_title(result, papers), '',
             provenance(result, report.get('created'), len(papers)), '']
    parts.append(report_markdown(report))
    parts.extend(['', '---', '', marker(report_id), ''])
    return '\n'.join(parts)


def pointer_body(report: dict, papers: list | None = None,
                 standalone_key: str = '') -> str:
    """The short note left beside each paper a group report covers.

    It says the comparison exists and where to find it. It does not repeat
    the report: when you are reading one paper, most of a group report is
    about the others.
    """
    result = report.get('result') or {}
    report_id = str(report.get('id') or '')
    papers = papers or []
    title = note_title(result, papers)
    lines = ['# 参与《%s》' % title, '',
             '> **这是 Paper Roulette 生成的机器阅读，不是你的笔记。**', '>',
             '> - 生成时间：%s' % (str(report.get('created') or '')[:19] or '未知'),
             '> - 模型：%s' % (result.get('model') or '未知'),
             '>', '> 删除本条笔记不会影响条目本身。', '',
             '这篇文献参与了《%s》。' % title, '']
    if standalone_key:
        lines.append('完整对照报告：[打开](zotero://select/library/items/%s)'
                     % standalone_key)
        lines.append('')
    relevant = relevant_claims(result, papers)
    if relevant:
        lines.extend(['## 报告里点名这篇的地方', ''])
        for claim in relevant[:12]:
            lines.append('- %s' % claim)
        lines.append('')
    else:
        lines.extend(['报告里没有单独点名这篇的地方。', ''])
    lines.extend(['', '---', '', marker(report_id), ''])
    return '\n'.join(lines)


def drop_stale(stored: dict, live) -> tuple:
    """Stored note keys with the ones no longer in the library removed.

    A note the reader deleted is still in Zotero's Trash, where it accepts
    an update and reports success while remaining invisible. So a stored
    key is not proof the note exists, and using it produces a silent
    no-op: the tool says it wrote something, and nothing appears.

    `live` is the set of keys actually in the library, or None when that
    could not be determined — in which case the keys are kept, because
    guessing "deleted" would create duplicates.

    Returns (usable, dropped) so the interface can say what it rebuilt.
    """
    stored = stored or {}
    if live is None:
        return dict(stored), []
    usable = dict(stored)
    dropped = []
    for slot in ('child', 'standalone'):
        key = usable.get(slot)
        if key and key not in live:
            usable[slot] = ''
            dropped.append(key)
    pointers = dict(usable.get('pointers') or {})
    for paper_key, key in list(pointers.items()):
        if key and key not in live:
            pointers.pop(paper_key, None)
            dropped.append(key)
    usable['pointers'] = pointers
    return usable, dropped


def paper_keys_of(report: dict) -> list:
    keys = report.get('paper_keys') or []
    if isinstance(keys, str):
        import json
        try:
            keys = json.loads(keys)
        except ValueError:
            keys = []
    return [str(key) for key in keys if key]


def relevant_claims(result: dict, papers: list) -> list:
    """Claims that name the papers in question, for the pointer notes.

    Only claims that actually mention a covered work are kept: the point of
    the pointer is what the report says about *this* paper.
    """
    titles = []
    for paper in papers or []:
        title = str((paper or {}).get('title') or '').strip()
        if len(title) >= 12:
            titles.append(title)
    if not titles:
        return []
    found = []
    for section in result.get('sections') or []:
        for claim in section.get('claims') or []:
            text = str(claim.get('text') or '').strip()
            if not text:
                continue
            if any(title[:24] in text for title in titles):
                found.append(text)
    return found


def plan(report: dict, papers: list | None = None, *, pointers: bool = True,
         stored: dict | None = None) -> dict:
    """What attaching this report would write, before anything is written.

    The interface shows this so the action is never a surprise: which
    notes, under what, and how large.
    """
    papers = papers or []
    result = report.get('result') or {}
    keys = paper_keys_of(report)
    stored = stored or {}
    body = note_body(report, papers)
    target = 'standalone' if len(keys) > 1 else 'child'
    steps = []
    if target == 'standalone':
        steps.append({'kind': 'standalone', 'title': note_title(result, papers),
                      'bytes': len(body.encode('utf-8')),
                      'existing_key': stored.get('standalone') or '',
                      'action': 'update' if stored.get('standalone') else 'create'})
        if pointers:
            for paper in papers:
                pointer = pointer_body(report, [paper], stored.get('standalone') or '')
                steps.append({'kind': 'pointer', 'item_key': paper.get('key'),
                              'title': '参与《%s》' % note_title(result, papers),
                              'bytes': len(pointer.encode('utf-8')),
                              'existing_key': (stored.get('pointers') or {}).get(paper.get('key')) or '',
                              'action': 'update' if (stored.get('pointers') or {}).get(paper.get('key')) else 'create'})
    else:
        steps.append({'kind': 'child', 'item_key': keys[0] if keys else '',
                      'title': note_title(result, papers),
                      'bytes': len(body.encode('utf-8')),
                      'existing_key': stored.get('child') or '',
                      'action': 'update' if stored.get('child') else 'create'})
    total = sum(step['bytes'] for step in steps)
    # A paper the library does not have cannot take a note. `papers` always
    # lists every key the report mentions, so presence is the flag, not
    # membership of the list.
    present = {str((paper or {}).get('key')) for paper in papers
               if (paper or {}).get('present', True)}
    missing = [key for key in keys if key not in present]
    attachable = [key for key in keys if key in present]
    return {'target': target, 'steps': steps, 'total_bytes': total,
            'paper_count': len(keys),
            'attachable': len(attachable),
            'note': '写入需要 Zotero 桌面端处于运行状态。',
            'missing': missing}
