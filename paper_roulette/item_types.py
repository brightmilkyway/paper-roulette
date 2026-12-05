"""Literature types, as Zotero records them.

The point of drawing by type is that a library is not homogeneous. Reading a
book and reading a journal article are different activities, and so is
reading a thesis. This module gives the type filter a stable vocabulary and
Chinese labels, and reports how many items of each type the library holds so
the user can see what they are choosing from before they choose.

The vocabulary is derived from Zotero's own item types rather than invented
here, so a type that exists in a library is always selectable.
"""
from __future__ import annotations

#: Zotero item types, with the label shown in the interface. The order is the
#: order the picker shows them in: scholarly work first, then books, then
#: everything else.
ITEM_TYPES = (
    ('journalArticle', '期刊论文'),
    ('conferencePaper', '会议论文'),
    ('book', '图书'),
    ('bookSection', '书籍章节'),
    ('thesis', '学位论文'),
    ('manuscript', '手稿'),
    ('report', '报告'),
    ('document', '文档'),
    ('newspaperArticle', '报刊文章'),
)

#: Types that are pieces of a larger work rather than works in their own
#: right. Drawing one of these alone is rarely what someone means, so they are
#: still selectable but are listed after the standalone works.
CHILD_TYPES = ('bookSection', 'manuscript')

#: Labels for types that are not in the list above but appear in a library
#: (a preprint, a document type Zotero added later, and so on).
EXTRA_LABELS = {
    'preprint': '预印本',
    'presentation': '演示文稿',
    'computerProgram': '软件',
    'dataset': '数据集',
    'attachment': '附件',
    'note': '笔记',
}

LABELS = dict(ITEM_TYPES)
LABELS.update(EXTRA_LABELS)


def label_for(item_type: str) -> str:
    """The Chinese label for a Zotero item type."""
    item_type = str(item_type or '')
    if item_type in LABELS:
        return LABELS[item_type]
    # Unknown types are shown as the raw name rather than hidden: the user
    # should be able to see that the library holds something this tool does
    # not have a label for.
    return item_type or '未标注类型'


def known_types() -> list[str]:
    """The item types this interface offers, in display order."""
    return [name for name, _ in ITEM_TYPES]


def type_counts(papers: list[dict]) -> list[dict]:
    """How many items of each type the given list holds, largest first.

    Types with no items are left out — an empty row in the picker is noise.
    """
    counts: dict[str, int] = {}
    for paper in papers or []:
        if not isinstance(paper, dict):
            continue
        item_type = str(paper.get('item_type') or '').strip()
        if not item_type:
            item_type = '(未标注)'
        counts[item_type] = counts.get(item_type, 0) + 1

    order = {name: index for index, (name, _) in enumerate(ITEM_TYPES)}
    rows = [{'item_type': name, 'label': label_for(name), 'count': count}
            for name, count in counts.items()]
    rows.sort(key=lambda row: (order.get(row['item_type'], 99), -row['count'], row['label']))
    return rows


def filter_by_types(papers: list[dict], types: list[str] | None) -> list[dict]:
    """Keep only items whose type is in the selected set.

    An empty or missing selection means no type filter at all, which keeps the
    other draw modes working exactly as before.
    """
    wanted = [str(t).strip() for t in (types or []) if str(t).strip()]
    if not wanted:
        return list(papers or [])
    allowed = set(wanted)
    return [p for p in (papers or []) if str(p.get('item_type') or '').strip() in allowed]
