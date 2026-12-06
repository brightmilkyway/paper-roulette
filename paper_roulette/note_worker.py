"""Create a note that has no parent item.

`zotero-cli notes create` requires `--item-key`, and the layer under it
(`zotero_mcp.tools.annotations.create_note`) verifies the parent exists
before writing. That is a choice in those wrappers, not a limit of Zotero:
a note's `parentItem` is just a field, and leaving it out produces a
standalone note, which Zotero has supported since 5.0.97.

A report about a group of papers belongs to the group, not to whichever
paper happened to sort first. This worker exists so that report has a home.
It does one thing: create a standalone note. Everything the CLI can do —
child notes, updates, deletes — stays on the CLI.

It goes through `resolve_write_client`, the same resolver every write in
the tool chain uses, so it honours the same backend choice and the same
lock. It does not talk to the local API directly.
"""
from __future__ import annotations

import contextlib
import json
import re
import sys


def _redact(message: str) -> str:
    message = re.sub(r"sk-[A-Za-z0-9_-]+", "[REDACTED]", str(message))
    return re.sub(r"(?i)(api[_-]?key|authorization|token)([\s\"':=]+)([^\s,}\"]+)",
                  r"\1\2[REDACTED]", message)


def create_standalone(title: str, text: str, tags=None) -> dict:
    """Write a note with no parent item, and return its key."""
    from zotero_mcp.note_html import append_note_html, to_note_html
    from zotero_mcp.tools import _helpers

    if not str(text or '').strip():
        raise ValueError('笔记正文是空的。')

    _read_zot, write_zot, mode = _helpers.resolve_write_client(
        op_description='creating a standalone note')

    html = to_note_html(text)
    clean_title = str(title or '').strip()
    if clean_title:
        safe = (clean_title.replace('&', '&amp;')
                .replace('<', '&lt;').replace('>', '&gt;'))
        html = append_note_html(f'<h1>{safe}</h1>', html, at_start=True)

    note_data = {
        'itemType': 'note',
        # No parentItem: this is what makes the note standalone.
        'note': html,
        'tags': [{'tag': str(tag)} for tag in (tags or [])],
    }
    result = write_zot.create_items([note_data])
    if not isinstance(result, dict) or not result.get('success'):
        raise RuntimeError('Zotero 没有接受这条笔记：%s' % str(result)[:300])
    successful = result['success']
    if not successful:
        raise RuntimeError('Zotero 返回成功但没有给出笔记 key。')
    note_key = next(iter(successful.values()))
    return {'note_key': str(note_key), 'mode': str(mode)}


def run(payload: dict) -> dict:
    operation = str((payload or {}).get('operation') or '')
    if operation != 'create_standalone_note':
        raise ValueError('不认识的操作：%s' % operation[:60])
    return create_standalone(payload.get('title'), payload.get('text'),
                             payload.get('tags'))


def main():
    try:
        payload = json.load(sys.stdin)
        with contextlib.redirect_stdout(sys.stderr):
            data = run(payload)
        result = {'ok': True, 'data': data}
    except Exception as exc:
        # A closed Zotero, a group library without write access and a
        # missing credential all arrive here. Say which, in words.
        result = {'ok': False, 'error': {'code': 'note_write_failed',
                                         'message': '写入 Zotero 失败：%s'
                                                    % _redact(str(exc))[:600]}}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
