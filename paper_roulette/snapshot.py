"""Snapshots: what material an analysis actually ran on.

A report that says "these 126 papers disagree" has to be able to answer, a
year later, which 126 papers those were. A live corpus cannot answer that,
because it follows the library as it changes.

So every analysis records a snapshot: the full list of members, the
parameters, and a fingerprint. The fingerprint answers "are these the same
papers"; the list answers "which papers are these". Storing only the
fingerprint would make the snapshot a hash rather than a record.

Nothing is copied. A snapshot holds keys and provenance, not the papers
themselves, so Zotero stays the source of truth. The consequence is that a
paper deleted from Zotero leaves a gap in the snapshot rather than a
duplicate of itself, and the interface has to say so rather than showing a
blank.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from .corpus import fingerprint


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_snapshot(members, *, corpus_id='', corpus_version=0, parameters=None,
                   source='library', extra_keys=None) -> dict:
    """A snapshot of a body of material.

    `members` is a list of dicts with at least work_id and zotero_key. The
    extra keys are papers that were in the analysis without coming from a
    corpus — the seed paper of a related draw, or an external record.
    """
    records = []
    for member in members or []:
        records.append({
            'work_id': member.get('work_id', ''),
            'zotero_key': member.get('zotero_key', ''),
            'doi': member.get('doi', ''),
            'title': str(member.get('title') or '')[:1000],
            'provenance': member.get('provenance') or [],
            'availability': member.get('availability') or {},
        })
    for key in extra_keys or []:
        if not key:
            continue
        if any(record['zotero_key'] == key for record in records):
            continue
        records.append({'work_id': 'zotero:%s' % key, 'zotero_key': key, 'doi': '',
                        'title': '', 'provenance': [], 'availability': {}})
    work_ids = [record['work_id'] for record in records if record['work_id']]
    return {
        'corpus_id': corpus_id or '',
        'corpus_version': int(corpus_version or 0),
        'corpus_fingerprint': fingerprint(work_ids),
        'members': records,
        'member_count': len(records),
        'captured_at': now(),
        'parameters': parameters or {},
        'source': source,
    }


def snapshot_from_keys(keys, *, corpus_id='', corpus_version=0, parameters=None,
                       source='library', titles=None) -> dict:
    """A snapshot of a plain list of keys, for material that has no corpus."""
    titles = titles or {}
    members = [{'work_id': 'zotero:%s' % key, 'zotero_key': key, 'doi': '',
                'title': titles.get(key, ''), 'provenance': [], 'availability': {}}
               for key in dict.fromkeys(keys)]
    return build_snapshot(members, corpus_id=corpus_id, corpus_version=corpus_version,
                          parameters=parameters, source=source)


def compare_to_library(snapshot, papers_by_key) -> dict:
    """Which of the snapshot's papers are no longer in the library.

    A snapshot outlives the papers in it. This says so plainly rather than
    letting the interface show a gap with no explanation.
    """
    members = snapshot.get('members') or []
    missing = []
    present = 0
    for member in members:
        key = member.get('zotero_key') or ''
        if not key:
            continue
        if key in papers_by_key:
            present += 1
        else:
            missing.append({'zotero_key': key, 'title': member.get('title', '')})
    return {
        'present': present,
        'missing': missing,
        'missing_count': len(missing),
        'total': len(members),
        'complete': not missing,
    }


def same_material(one, other) -> bool:
    """Whether two snapshots describe the same papers."""
    if not one or not other:
        return False
    return one.get('corpus_fingerprint') == other.get('corpus_fingerprint')


def describe(snapshot) -> dict:
    """A short description of a snapshot, for a list view."""
    if not snapshot:
        return {}
    members = snapshot.get('members') or []
    return {
        'member_count': len(members),
        'fingerprint': snapshot.get('corpus_fingerprint', ''),
        'captured_at': snapshot.get('captured_at', ''),
        'corpus_id': snapshot.get('corpus_id', ''),
        'corpus_version': snapshot.get('corpus_version', 0),
        'source': snapshot.get('source', ''),
        'parameters': snapshot.get('parameters') or {},
    }
