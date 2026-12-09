"""Reading schema v1 records without rewriting them.

The migration rule from the AGRA proposal §21 is that old data is interpreted,
never rewritten: a report written last week stays exactly as it was written, and
the reader layer supplies what v2 adds. That keeps every step reversible — drop
this module and the old records are still there, untouched.

Two things this module deliberately does **not** do:

* **It does not guess.** The old `no_evidence` never distinguished "the author
  did not report it" from "we did not find it", and a v1 `kind` of `unknown`
  meant "could not be judged". Both are carried forward as unresolved, with a
  flag, rather than being filled in with a plausible value.
* **It does not map the old role labels.** `OWN` (the paper's own work) could
  be any of three roles in the new vocabulary, so a mapping that looks
  convincing would be a guess wearing a table's clothes. Old roles become
  empty with `needs_review`; the step itself, its name and its pages survive.

The output shape is the v2 shape, so callers do not branch on the version — the
absence is carried by `migrated` and `needs_review` instead.
"""
from __future__ import annotations

from . import argument_graph, document_profile, field_status

#: What this module can tell a caller about a record it read.
V1 = '1'
V2 = '2.0'


def version_of(record: object) -> str:
    """Which schema a stored record was written with.

    A record without a version is v1 by definition: v2 always writes one.
    """
    if isinstance(record, dict):
        marker = str(record.get('schema_version') or '').strip()
        if marker.startswith('2'):
            return V2
    return V1


def is_v1(record: object) -> bool:
    return version_of(record) == V1


def coverage_object(legacy: object, evidence: object = None) -> dict:
    """The v2 coverage object from a v1 coverage string, or from evidence.

    Two cases, and they differ on what is known. With evidence in hand the
    page counts and readability come from it, so `full_text` means what it says
    — readable pages were actually seen. With only the legacy string, the
    record's own claim is carried across (`fulltext` stays `full_text: true`)
    because that is what the record asserted, while the page counts stay None:
    they were never written and are not inferred from the highest page number,
    which is where the text reached rather than how long the paper is.

    Returning `full_text: false` for a record that says `fulltext` would also
    contradict the field next to it, and a reader who sees the two disagree has
    no way to tell which one the tool meant.
    """
    if isinstance(legacy, dict):
        return legacy
    if evidence is None:
        marker = str(legacy or '').strip()
        return {'metadata': bool(marker),
                'abstract': marker in ('abstract', 'fulltext'),
                'full_text': marker == 'fulltext',
                'pages_read': None,
                'total_pages': None}
    return document_profile.coverage(evidence)


def migrate_field(entry: object) -> dict:
    """One ledger field, in v2 shape.

    The status is normalised, and a `no_evidence` leaves a `needs_review` mark
    behind because it was genuinely ambiguous. Everything else is carried
    across unchanged, including the quote and the page.
    """
    if not isinstance(entry, dict):
        return {'value': '', 'status': field_status.UNCERTAIN, 'evidence': [],
                'needs_review': True, 'migrated': True}
    raw_status = entry.get('status')
    return {
        'value': str(entry.get('value') or ''),
        'status': field_status.normalise(raw_status),
        'evidence': [item for item in (entry.get('evidence') or [])
                     if isinstance(item, dict)],
        # Only `no_evidence` was ambiguous; a `grounded` or `uncertain` field
        # says exactly what it meant and needs no review.
        'needs_review': field_status.needs_review(raw_status),
        'migrated': is_v1(entry),
    }


def migrate_ledger(ledger: object, *, evidence: object = None) -> dict:
    """A v1 ledger in v2 shape.

    Already-v2 ledgers come back with their fields normalised and nothing else
    changed, so this is safe to call on either version.
    """
    source = ledger if isinstance(ledger, dict) else {}
    fields = {str(name): migrate_field(entry)
              for name, entry in (source.get('fields') or {}).items()}
    counts = field_status.count_by_status(fields)
    version = version_of(source)
    warnings = [str(item) for item in (source.get('warnings') or [])]
    if version == V1:
        warnings.append('该账本为迁移所得：缺失状态已按六值规范归一，'
                        '旧记录未区分「作者未报告」与「未找到」的字段已标 needs_review。')
    return {
        'schema_version': '2.0',
        'paper_key': str(source.get('paper_key') or ''),
        'title': str(source.get('title') or ''),
        'kind': str(source.get('kind') or 'unknown'),
        'coverage': source.get('coverage'),
        'coverage_object': coverage_object(source.get('coverage'), evidence),
        'document_profile': source.get('document_profile')
        or document_profile.build(source.get('paper_key') or '',
                                  kind=source.get('kind'), evidence=evidence),
        'question': str(source.get('question') or ''),
        'fields': fields,
        'filled': counts[field_status.PRESENT],
        'total': len(fields),
        'status_counts': counts,
        'coverage_ratio': source.get('coverage_ratio'),
        'warnings': list(dict.fromkeys(warnings)),
        'migrated': version == V1,
        'needs_review': any(entry['needs_review'] for entry in fields.values()),
    }


def migrate_steps(structure: object) -> list[dict]:
    """A v1 step list, with the old role labels cleared rather than mapped.

    The step's name, pages and description are the substance and are kept. The
    role is cleared: the old vocabulary grouped steps by attribution and the
    new one by what the step does, and the two do not line up. `needs_review`
    records that the role was dropped rather than absent.
    """
    out: list[dict] = []
    for index, raw in enumerate(structure if isinstance(structure, list) else [], 1):
        if not isinstance(raw, dict):
            continue
        name = str(raw.get('name') or '').strip()
        if not name:
            continue
        out.append({'order': int(raw.get('order') or index),
                    'name': name,
                    'pages': [page for page in (raw.get('pages') or [])
                              if isinstance(page, int) and not isinstance(page, bool)],
                    # A v1 role was one of the replaced labels; a v2 role is
                    # already a new key and is kept.
                    'role': str(raw.get('role') or '') if raw.get('role') in _NEW_ROLES else '',
                    'does': str(raw.get('does') or ''),
                    'role_needs_review': bool(raw.get('role')) and raw.get('role') not in _NEW_ROLES})
    return out


def _new_roles() -> frozenset:
    # Imported here rather than joined at import time so that a card reader
    # does not drag the analysis module in with it.
    from .argument_roles import STEP_ROLES
    return frozenset(STEP_ROLES)


_NEW_ROLES = _new_roles()


def migrate_card(card: object, *, evidence: object = None) -> dict:
    """A stored analysis card in v2 shape, readable whichever version it is.

    Already-v2 cards are returned with their new structures normalised, so a
    caller can read one shape without checking the version first.
    """
    source = card if isinstance(card, dict) else {}
    version = version_of(source)
    result = dict(source)
    result['schema_version'] = '2.0'
    result['migrated'] = version == V1
    if isinstance(source.get('ledger'), dict):
        result['ledger'] = migrate_ledger(source['ledger'], evidence=evidence)
    if isinstance(source.get('structure'), list):
        result['structure'] = migrate_steps(source['structure'])
    # A card written before the graph existed has none. That is a fact about
    # the record, not a claim that the paper has no argument, so the empty
    # graph says which it is.
    if not isinstance(source.get('argument_graph'), dict):
        result['argument_graph'] = {'schema_version': '2.0', 'paper_key': '',
                                    'nodes': [], 'edges': [],
                                    'present': False,
                                    'warnings': ['该卡片写于论证图谱之前，没有图谱数据；'
                                                 '这不代表论文没有论证。']}
    if version == V1:
        result.setdefault('warnings', [])
        if isinstance(result['warnings'], list):
            result['warnings'] = list(result['warnings'])
    return result


def migrate_report(stored: object) -> dict:
    """A whole stored report in v2 shape, whichever version it was written as.

    Handles both shapes a report can have: a single-paper card, and a batch
    report carrying a `cards` list. The batch's cards are migrated too, because
    the frontend renders each of them under a disclosure and would otherwise
    show old vocabulary inside a new report.

    A batch report predates comparability analysis and the new verdict
    vocabulary, and it says so rather than looking like a report that ran and
    found nothing.
    """
    if not isinstance(stored, dict):
        return {}
    result = dict(stored)
    kind = str(result.get('kind') or '')
    legacy = is_v1(stored)
    # Set on every path, including the batch and screening branches: a caller
    # that cannot tell whether a record was migrated cannot tell whether an
    # empty field means "not judged" or "judged and found empty".
    result['migrated'] = legacy

    if isinstance(result.get('cards'), list):
        result['cards'] = [migrate_card(card) for card in result['cards']
                           if isinstance(card, dict)]

    if kind == 'batch':
        if not isinstance(result.get('comparability'), dict):
            result['comparability'] = {
                'comparable': True, 'basis': '', 'pairs': [], 'not_comparable': [],
                'note': '这份报告写于可比性分析之前，未做该判断；'
                        '按全部可比处理，但不代表当时的工具检查过可比性。',
                'judged': False}
        # The old five verdict names are read through the mapping in
        # `relations`, so an old report's conflicts still say what they meant.
        conflicts = result.get('conflicts')
        if isinstance(conflicts, dict):
            from . import relations
            migrated: dict[str, list] = {}
            for name, rows in conflicts.items():
                target = relations.verdict(name)
                bucket = migrated.setdefault(target, [])
                for row in rows if isinstance(rows, list) else []:
                    if not isinstance(row, dict):
                        continue
                    entry = dict(row)
                    if relations.is_legacy(name):
                        entry['legacy'] = True
                        entry.setdefault('reason', relations.not_comparable_reason(name))
                    bucket.append(entry)
            result['conflicts'] = migrated
            if any(relations.is_legacy(name) for name in conflicts):
                result.setdefault('warnings', [])
                if isinstance(result['warnings'], list):
                    result['warnings'] = list(result['warnings'])
                    result['warnings'].append(
                        '这份报告的分歧分类写于裁决词表更新之前，已按新词表读取；'
                        '「尺度/概念不同」现分别记入不可比的原因。')

    elif kind == 'screen':
        # A screening result from before the §15 fields existed has none of
        # them. They are reported as unjudged rather than absent, so the
        # interface can say the fields were not assessed.
        picks = result.get('picks')
        if isinstance(picks, list):
            for pick in picks:
                if not isinstance(pick, dict):
                    continue
                for field in ('likely_research_profile', 'knowledge_contribution',
                              'argumentative_approach', 'research_relevance'):
                    pick.setdefault(field, '未评估（该报告写于此字段之前）')
                pick.setdefault('provisional', True)
                pick.setdefault('judgement_basis', 'title_and_abstract')

    else:
        result = migrate_card(result)
    result['reading_note'] = reading_note(stored)
    return result


def reading_note(record: object) -> str:
    """One sentence for the reader about what a migrated record does not say.

    Kept short because it goes on screen next to the thing it qualifies.
    """
    if not is_v1(record):
        return ''
    return ('此条目写于 schema v2 之前，已按新规范读取：'
            '缺失状态中无法判定的部分标为存疑，角色分类已清空。')


def is_empty_graph_card(card: object) -> bool:
    """Whether a card predates the graph, and therefore has none."""
    if not isinstance(card, dict):
        return True
    return argument_graph.is_empty(card.get('argument_graph'))
