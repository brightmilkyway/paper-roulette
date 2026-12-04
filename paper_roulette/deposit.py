"""Deposit a journal-feed entry into Zotero with a traceable provenance trail.

A bare `add doi` produces a record with no origin. This writes the origin too:
a source line in `extra`, a collection, and a child note explaining why it was kept.
"""
from __future__ import annotations

import re

from .zotero import IntegrationError

DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")


class DepositError(Exception):
    pass


def _clean_doi(value):
    doi = str(value or "").strip()
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi, flags=re.I)
    return doi if DOI_RE.match(doi) else ""


def source_line(journal, source_id):
    """A stable, greppable provenance line for Zotero's `extra` field."""
    journal = str(journal or "未标注期刊").strip()
    source_id = str(source_id or "").strip()
    return f"Journal Watch: {journal}" + (f" ({source_id})" if source_id else "")


def build_note(entry, *, translated_title, reason, journal, source_id):
    """The child note that answers 'why is this in my library?'."""
    lines = ["## 为什么留下它", ""]
    lines.append(f"- 期刊：{journal}")
    lines.append(f"- 日期：{entry.get('date') or '未提供'}")
    if entry.get("doi"):
        lines.append(f"- DOI：{entry['doi']}")
    if source_id:
        lines.append(f"- 来源：{source_id}")
    if translated_title:
        lines.append(f"- 译名：{translated_title}")
    if reason:
        lines.append(f"- 备注：{reason}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("由 Paper Roulette 记录。删除本条笔记不会影响条目本身。")
    return "\n".join(lines)


def deposit(gateway, entry, *, collection_key=None, collection_name=None, parent_key=None,
            reason="", translated_title="", source_id=""):
    """Create or enrich a Zotero item for one feed entry.

    Returns a report describing exactly what was written, so the caller can
    show the truth rather than a generic "done".
    """
    doi = _clean_doi(entry.get("doi"))
    if not doi:
        raise DepositError("这条目录没有 DOI，无法导入 Zotero。请先补全 DOI，或改用「导入文件」。")

    journal = str(entry.get("journal") or "").strip()
    actions = {"doi": doi, "created": False, "item_key": "", "collection_key": collection_key or "",
               "notes_written": [], "tags_added": [], "extra_written": False, "warnings": []}

    # 1. Exact DOI lookup first: plain `search <doi>` is fuzzy and would mislead.
    existing = gateway.find_by_doi(doi)
    if existing:
        key = existing[0].get("key")
        actions["item_key"] = key
        actions["already_in_library"] = True
    else:
        data = gateway.import_doi(doi)
        text = str(data.get("text") or "")
        match = re.search(r"Item key:\s*`?([A-Z0-9]{8})`?", text)
        key = match.group(1) if match else ""
        if not key:
            # The CLI may have created the item without reporting the key.
            found = gateway.find_by_doi(doi)
            key = found[0].get("key") if found else ""
        if not key:
            if re.search(r"not found|not on CrossRef|not resolvable", text, re.I):
                raise DepositError(
                    "Crossref 没能解析这个 DOI（可能是尚未收录或拼写有误）。"
                    "请确认 DOI，或改用「导入文件」把 PDF 存进 Zotero。")
            raise DepositError("Zotero 没有返回条目 key，无法确认导入结果。请检查 Zotero 桌面端是否在运行。")
        actions["item_key"] = key
        actions["created"] = True
        actions["already_in_library"] = False

    # 2. Collection: use the user's choice, or create one under the given parent.
    target_collection = collection_key
    if not target_collection and collection_name:
        target_collection, created = gateway.ensure_collection(collection_name, parent_key)
        if created:
            actions["warnings"].append(f"已新建合集「{collection_name}」。")
    if target_collection:
        if not gateway.collection_contains(key, target_collection):
            gateway.add_to_collection(key, target_collection)
            actions["collection_added"] = True
        else:
            actions["collection_added"] = False
    actions["collection_key"] = target_collection or ""

    # 3. Provenance in `extra` — only when the user has nothing there yet.
    line = source_line(journal or collection_name, source_id)
    current_extra = gateway.get_extra(key)
    if not current_extra:
        gateway.set_extra(key, line)
        actions["extra_written"] = True
    elif line not in current_extra:
        actions["warnings"].append("该条目的 extra 已有内容（可能是 Citation Key），未写入来源行。")

    # 4. A tag that ties the item back to this tool, added to whatever exists.
    tag = "Paper Roulette"
    try:
        gateway.add_tags(key, [tag])
        actions["tags_added"] = [tag]
    except IntegrationError as exc:
        actions["warnings"].append("标签写入失败：" + str(exc)[:160])

    # 5. The child note. Marker prevents duplicate notes on repeated imports.
    marker = "Paper Roulette"
    if not gateway.has_child_note(key, marker):
        note = build_note(entry, translated_title=translated_title, reason=reason,
                          journal=journal or collection_name or "未标注期刊", source_id=source_id)
        gateway.add_child_note(key, note)
        actions["notes_written"].append(marker)
    else:
        actions["warnings"].append("该条目已有来源笔记，未重复写入。")

    actions["warning"] = "语义索引未更新；新条目需手动跑 zotero-cli db update --fulltext 才会被语义检索召回。"
    return actions
