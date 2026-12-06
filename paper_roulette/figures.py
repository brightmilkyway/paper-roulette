"""What a paper's text layer says about its figures and tables.

Many papers carry figures, and a reader wants to know which claim each one
supports. This finds that out from the text alone, and it never touches the
image.

The distinction that decides everything: a **caption** starts its own line
and describes the figure, while a **reference** sits mid-sentence and
points at it. Both look alike once the layout is gone. Looking at real
pages, a caption carries two marks together — it begins a line, and the
number is followed by a separator:

    Figure 2: RPGAgent's multi-agent framework mapped to the    <- caption
    Figure 10:Self-reported familiarity with the tools.          <- caption
    ...as shown in Figure 2. The Narrative Designer is ...       <- reference
    The UEQ results (detailed in Table 1 and visualized in ...   <- reference

So a caption needs the line start *and* the separator. Requiring a minimum
length instead was wrong twice over: Chinese carries more per character, so
a sound caption read as a fragment, and a line break with no separator is
common inside body text.

What this module will never do
------------------------------
It does not extract, crop, render or store any image. The PDF in the
library stays the only copy of the figure. The tool holds text: what the
caption says, and which pages discuss it.

That matters for more than storage. It decides what the tool may claim. A
caption is text and can be quoted; the figure itself has not been read, so
the tool must never say what it shows. The wording throughout is 「图注说」
and never 「图显示」.
"""
from __future__ import annotations

import re

#: A figure or table marker, in either language, with the usual
#: abbreviations and an optional sub-figure letter. The trailing letter is
#: only taken when nothing alphanumeric follows it, so "Figure 13a)" keeps
#: its letter while "Figure 11)" does not grow one.
MARKER = re.compile(
    r'(Fig(?:ure)?s?\.?|Tables?|图|表)\s*(\d+[a-zA-Z]?(?![a-zA-Z0-9]))',
    re.IGNORECASE)

#: The separator that marks a caption. It has to sit right after the number.
SEPARATOR = re.compile(r'\s*(?:[\.:：]|[—–-])\s*')

#: What the caption runs to: a blank line, or the next marker.
CAPTION_END = re.compile(r'\n\s*\n|\n\s*(?:Fig|Tab|图|表)', re.IGNORECASE)

#: Sentences that point at a figure rather than describe it.
POINTER = re.compile(
    r'(?:as\s+shown\s+in|as\s+illustrated\s+in|illustrated\s+in|illustrated\s+by|'
    r'as\s+described\s+in|shown\s+in|detailed\s+in|visuali[sz]ed\s+in|'
    r'visible\s+in|as\s+depicted\s+in|depicted\s+in|shown|see|in|and|of|from|'
    r'如|见|参见|详见|参照)\s*$',
    re.IGNORECASE)

#: A caption longer than this is a paragraph that happens to start with a
#: marker.
MAX_CAPTION_CHARS = 320

#: Below this a "caption" is punctuation rather than a description.
MIN_CAPTION_CHARS = 3

#: Where a sentence is cut when locating the one a reference sits in.
SENTENCE_MARKS = ('。', '！', '？', '．', '. ', '; ', '；')


def label_of(marker: str, number: str) -> tuple[str, str]:
    """A stable label and its kind, so Fig. 8 and Figure 8 are one thing."""
    text = str(marker or '').strip().lower()
    if text.startswith(('table', 'tab', '表')):
        return '表 %s' % number, 'table'
    return '图 %s' % number, 'figure'


def normalise_number(number: str) -> str:
    return str(number or '').strip().lower()


def _caption_from(text: str, position: int, end: int) -> tuple[str, bool]:
    """The caption after a marker, and whether a separator introduced it."""
    tail = text[position:end]
    separator = SEPARATOR.match(tail)
    if not separator:
        return '', False
    tail = tail[separator.end():]
    cut = CAPTION_END.search(tail)
    if cut:
        tail = tail[:cut.start()]
    return ' '.join(tail.split())[:MAX_CAPTION_CHARS], True


def _sentence_around(text: str, position: int, width: int = 160) -> str:
    """The sentence a reference sits in, so the context travels with it.

    The window is trimmed at the last sentence mark before the marker and
    the first one after, working on positions in the original text rather
    than on a slice whose indices have already shifted.
    """
    left_limit = max(0, position - width)
    right_limit = min(len(text), position + width)
    start = left_limit
    for mark in SENTENCE_MARKS:
        cut = text.rfind(mark, left_limit, position)
        if cut >= 0:
            start = max(start, cut + len(mark))
    end = right_limit
    for mark in SENTENCE_MARKS:
        cut = text.find(mark, position, right_limit)
        if cut >= 0:
            end = min(end, cut + len(mark))
    return ' '.join(text[start:end].split())


def scan(pages: list) -> dict:
    """Find the figures and tables in the text, and what refers to them.

    `pages` is the shape the evidence reader produces: a list of dicts with
    a 1-based physical `page` and its `text`. Nothing here reads an image.
    """
    captions: dict[str, dict] = {}
    references: list[dict] = []
    warnings: list[str] = []

    for entry in pages or []:
        if not isinstance(entry, dict):
            continue
        number = entry.get('page')
        text = entry.get('text')
        if not isinstance(number, int) or isinstance(number, bool):
            continue
        if not isinstance(text, str) or not text.strip():
            continue

        for match in MARKER.finditer(text):
            label, kind = label_of(match.group(1), normalise_number(match.group(2)))
            # A caption begins a line: from the previous newline up to the
            # marker there is nothing but whitespace.
            line_start = text.rfind('\n', max(0, match.start() - 400), match.start()) + 1
            at_line_start = not text[line_start:match.start()].strip()
            caption_text, had_separator = _caption_from(
                text, match.end(), min(len(text), match.end() + MAX_CAPTION_CHARS))

            if at_line_start and had_separator and len(caption_text) >= MIN_CAPTION_CHARS:
                existing = captions.get(label)
                # The same figure is sometimes captioned twice, once per
                # page. Keep the richer description.
                if existing and len(existing['caption']) >= len(caption_text):
                    continue
                captions[label] = {
                    'label': label, 'kind': kind, 'number': normalise_number(match.group(2)),
                    'page': number, 'caption': caption_text, 'confidence': 'high',
                }
                continue

            before = text[max(0, match.start() - 80):match.start()]
            references.append({
                'label': label, 'kind': kind, 'number': normalise_number(match.group(2)),
                'page': number, 'sentence': _sentence_around(text, match.start()),
                'pointer_phrase': bool(POINTER.search(before)),
                'confidence': 'high' if POINTER.search(before) else 'medium',
            })

    items = []
    for label, caption in captions.items():
        related = [ref for ref in references if ref['label'] == label]
        items.append(dict(caption,
                          referenced_on=sorted({ref['page'] for ref in related}),
                          reference_count=len(related),
                          reference_sentences=related[:6]))

    # A figure referred to but never captioned is worth reporting: the text
    # talks about something this reader cannot see described.
    orphans = []
    for ref in references:
        if ref['label'] in captions:
            continue
        if not any(item['label'] == ref['label'] for item in orphans):
            orphans.append({'label': ref['label'], 'kind': ref['kind'],
                            'first_page': ref['page']})

    if orphans:
        warnings.append('有 %d 个图表在正文里被提到，但文字层里找不到它们的图注。'
                        % len(orphans))

    return {
        'items': sorted(items, key=lambda item: (item['page'], item['label'])),
        'orphans': orphans,
        'reference_total': len(references),
        'caption_total': len(items),
        'warnings': warnings,
    }


def describe_for_model(scan_result: dict, limit: int = 12) -> str:
    """The figure index as a short block of text for a model request.

    The wording is deliberate: it says what the caption says and where the
    text discusses it. It never says what the figure shows, because
    nothing here has looked at the figure.
    """
    items = (scan_result or {}).get('items') or []
    if not items:
        return ''
    lines = ['以下是这篇论文的图表清单（**只来自文字层：图注原文与提到它的页码。'
             '图本身没有被读取，不要声称知道图里画的是什么，也不要说「图显示」**）：']
    for item in items[:limit]:
        pages = '、'.join(str(page) for page in item.get('referenced_on') or [])
        line = '- %s（图注在第 %d 页，原文：「%s」）' % (
            item['label'], item['page'], item['caption'][:180])
        line += '；正文在第 %s 页提到它' % pages if pages else '；正文里没有提到它'
        lines.append(line)
    return '\n'.join(lines)


def to_public(scan_result: dict) -> dict:
    """The shape the API returns, with the honest wording attached."""
    result = scan_result or {}
    return {
        'items': result.get('items') or [],
        'orphans': result.get('orphans') or [],
        'caption_total': result.get('caption_total', 0),
        'reference_total': result.get('reference_total', 0),
        'warnings': result.get('warnings') or [],
        'note': '图表信息只来自文字层：图注原文与提到它的页码。图本身没有被读取。',
    }
