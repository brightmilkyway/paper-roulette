"""Corpora: the research materials a task runs on.

A source is where material comes from. A corpus is the material the user
organised out of it. A task is what they then do with the corpus.

Keeping the three apart is what lets one body of material serve several
purposes: the same corpus can be projected, compared, drawn from, and used
as the two sides of a bridge, without any of those features knowing how the
material was assembled.

Two rules run through this module.

Nothing is copied. A corpus holds references — Zotero keys, DOIs, and where
each member came from — not the bibliographic records themselves. Zotero
stays the source of truth, and a paper deleted from Zotero disappears from
the corpus rather than lingering as a copy.

Deduplication does not lose provenance. The same paper reached through two
routes is one member with two sources, so the record of how the user found
it survives the merge.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field, asdict

#: The kinds of source a corpus can be built from.
SOURCE_TYPES = ('zotero_all', 'zotero_collection', 'atlas_cluster', 'venue',
                'manual', 'corpus', 'history')

#: The set operations the builder understands.
OPERATIONS = ('union', 'intersect', 'difference')

#: How a corpus's membership is decided.
MEMBERSHIP_MODES = ('live', 'snapshot')


def normalize_doi(doi: str) -> str:
    """A DOI in the form that identifies the same work.

    DOIs come in several spellings: with a resolver prefix, with a
    trailing period, in upper case. They are the same work.
    """
    value = str(doi or '').strip().lower()
    for prefix in ('https://doi.org/', 'http://doi.org/', 'https://dx.doi.org/',
                   'http://dx.doi.org/', 'doi:'):
        if value.startswith(prefix):
            value = value[len(prefix):]
            break
    return value.strip().rstrip('.')


def work_id_for(zotero_key: str = '', doi: str = '', external_id: str = '') -> str:
    """A stable identity for a work, whatever route it arrived by.

    A DOI comes first: it means the same thing in every library, so a paper
    that is in Zotero and also arrived from an external source is one
    work rather than two. Zotero's key is the fallback — it is local and
    stable across title edits, but it says nothing about the same paper in
    another library. The external id is the last resort.

    The identity is a digest rather than the identifier itself, so that
    the shape of the id does not leak where the paper came from and the
    aliases can be recorded beside it.
    """
    import hashlib
    normalized = normalize_doi(doi)
    if normalized:
        basis = 'doi:' + normalized
    elif zotero_key:
        basis = 'zotero:' + str(zotero_key)
    elif external_id:
        basis = 'external:' + str(external_id)
    else:
        return ''
    return 'work:' + hashlib.sha256(basis.encode('utf-8')).hexdigest()[:24]


def aliases_for(zotero_key: str = '', doi: str = '', external_id: str = '') -> list:
    """The other names this work is known by.

    The identity is one thing; the names are several. A paper found by
    its Zotero key can be recognised by its DOI, which is what makes the
    deduplication work when the two arrive by different routes.
    """
    out = []
    normalized = normalize_doi(doi)
    if normalized:
        out.append('doi:' + normalized)
    if zotero_key:
        out.append('zotero:' + str(zotero_key))
    if external_id:
        out.append('external:' + str(external_id))
    return out


def fingerprint(members) -> str:
    """A digest of a member set.

    Answers "are these the same papers", not "which papers are these" — for
    the second question the member list itself is the answer, which is why
    snapshots store the list and not only this.
    """
    digest = hashlib.sha256()
    for work_id in sorted(set(members)):
        digest.update(work_id.encode('utf-8'))
        digest.update(b'\x00')
    return digest.hexdigest()[:32]


@dataclass
class SourceRef:
    """One place material comes from."""
    source_type: str
    source_id: str = ''
    label: str = ''

    def __post_init__(self):
        if self.source_type not in SOURCE_TYPES:
            raise ValueError('未知的来源类型：%s' % self.source_type)

    def key(self) -> str:
        return '%s:%s' % (self.source_type, self.source_id)

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class CorpusMember:
    """One work, with the record of how it was found."""
    work_id: str
    zotero_key: str = ''
    doi: str = ''
    title: str = ''
    #: The other names this work is known by — its DOI, its Zotero key.
    #: The identity is one thing; the names are several.
    aliases: list = field(default_factory=list)
    provenance: list = field(default_factory=list)
    availability: dict = field(default_factory=list) if False else field(default_factory=dict)

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class Corpus:
    """A body of research material the user assembled."""
    corpus_id: str = ''
    name: str = ''
    description: str = ''
    membership_mode: str = MEMBERSHIP_MODES[0]
    sources: list = field(default_factory=list)
    filters: dict = field(default_factory=dict)
    operations: list = field(default_factory=list)
    corpus_version: int = 1
    corpus_fingerprint: str = ''
    #: What the sources could not see. A collection built from a source
    #: that could only reach part of the library says so here, and keeps
    #: saying so.
    warnings: list = field(default_factory=list)
    #: Whether every source resolved completely.
    complete: bool = True
    created_at: str = ''
    updated_at: str = ''

    def __post_init__(self):
        if self.membership_mode not in MEMBERSHIP_MODES:
            raise ValueError('未知的成员模式：%s' % self.membership_mode)
        if not self.corpus_id:
            self.corpus_id = uuid.uuid4().hex

    def to_json(self) -> dict:
        return {
            'corpus_id': self.corpus_id, 'name': self.name,
            'description': self.description, 'membership_mode': self.membership_mode,
            'sources': [s.to_json() if isinstance(s, SourceRef) else s for s in self.sources],
            'filters': self.filters, 'operations': self.operations,
            'corpus_version': self.corpus_version, 'corpus_fingerprint': self.corpus_fingerprint,
            'warnings': list(self.warnings), 'complete': self.complete,
            'created_at': self.created_at, 'updated_at': self.updated_at,
        }


@dataclass
class Preview:
    """What a combination would produce, before it is saved.

    The preview and the build run the same code, so the number the user sees
    while choosing is the number they get. A preview that disagreed with the
    result would be worse than no preview at all.
    """
    count: int = 0
    members: list = field(default_factory=list)
    by_source: dict = field(default_factory=dict)
    availability: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    complete: bool = True

    def to_json(self) -> dict:
        return {'count': self.count, 'members': self.members,
                'by_source': self.by_source, 'availability': self.availability,
                'warnings': self.warnings, 'complete': self.complete}


def apply_operations(members: dict, operations: list) -> dict:
    """Combine the resolved sources according to the operations.

    `members` maps a source key to its member map. `operations` says how
    they combine, in order.

    The sources and the operations are separate things, and that separation
    matters: the sources say which material is in play, the operations say
    how it combines. So "collection A and partition B" is two sources and no
    operations, while "A union B minus C" is three sources and two
    operations.

    With no operations at all the sources are unioned. An empty result would
    mean the opposite of what the user asked for.

    A member reached by two routes keeps both routes: the result is a map
    from work_id to member, and the member's provenance accumulates.
    """
    if not operations:
        return merge_members(*members.values())

    # The first source is the base the operations act on. Without this the
    # base would never enter the result, and "A union B" would return B.
    base_key = next(iter(members), None)
    if base_key is None:
        return {}
    current: dict = dict(members[base_key])

    for operation in operations:
        kind = operation.get('op')
        target = operation.get('target')
        incoming = members.get(target) or {}
        if kind == 'union':
            for work_id, member in incoming.items():
                existing = current.get(work_id)
                if existing is None:
                    current[work_id] = member
                else:
                    for source in member.provenance:
                        if source not in existing.provenance:
                            existing.provenance.append(source)
        elif kind == 'intersect':
            keep = set(current) & set(incoming)
            # A member in both sets keeps both routes. Dropping the
            # incoming provenance here would undo what deduplication is
            # for: the record of how the user found the paper.
            merged: dict = {}
            for work_id in keep:
                member = current[work_id]
                other = incoming.get(work_id)
                if other is not None:
                    for source in other.provenance:
                        if source not in member.provenance:
                            member.provenance.append(source)
                    for name, available in other.availability.items():
                        member.availability[name] = (
                            member.availability.get(name, False) or available)
                    if not member.title and other.title:
                        member.title = other.title
                merged[work_id] = member
            current = merged
        elif kind == 'difference':
            for work_id in incoming:
                current.pop(work_id, None)
        else:
            raise ValueError('未知的集合运算：%s' % kind)
    return current


def merge_members(*groups) -> dict:
    """Combine member maps, keeping every provenance record.

    The first record of a field wins, because the sources are in priority
    order and Zotero's own record is the one the application trusts.
    """
    merged: dict = {}
    for group in groups:
        for work_id, member in group.items():
            existing = merged.get(work_id)
            if existing is None:
                merged[work_id] = member
                continue
            for source in member.provenance:
                if source not in existing.provenance:
                    existing.provenance.append(source)
            for name, available in member.availability.items():
                existing.availability[name] = existing.availability.get(name, False) or available
            if not existing.title and member.title:
                existing.title = member.title
    return merged


def summarize(members: dict, sources: list = None) -> dict:
    """Counts the interface shows: how many, from where, with what."""
    by_source: dict = {}
    for work_id, member in members.items():
        for source in member.provenance:
            entry = by_source.setdefault(source.get('label') or source.get('source_type', '?'),
                                        {'members': 0, 'unique': 0})
            entry['members'] += 1
    # A source's unique contribution: the papers that reached the corpus
    # only through it. Counting the papers it appears in would give the
    # same number as `members`, and say nothing about what it brought.
    for work_id, member in members.items():
        labels = set(s.get('label') or s.get('source_type', '?')
                     for s in member.provenance)
        for label in labels:
            entry = by_source.setdefault(label, {'members': 0, 'unique': 0})
            if len(labels) == 1:
                entry['unique'] += 1
    availability: dict = {}
    for member in members.values():
        for name, available in member.availability.items():
            if name == 'fulltext':
                # Three states: there is a PDF, there is not, or it was
                # never checked. Counting "not checked" as "there is
                # none" is how the number came to say zero.
                slot = availability.setdefault(name, {'available': 0, 'unavailable': 0,
                                                      'unknown': 0, 'yes': 0, 'no': 0})
                state = str(available) if isinstance(available, str) else (
                    'available' if available else 'unavailable')
                slot[state] = slot.get(state, 0) + 1
                if state == 'available':
                    slot['yes'] += 1
                elif state == 'unavailable':
                    slot['no'] += 1
                continue
            slot = availability.setdefault(name, {'yes': 0, 'no': 0})
            slot['yes' if available else 'no'] += 1
    return {'by_source': by_source, 'availability': availability,
            'multi_source': sum(1 for m in members.values() if len(m.provenance) > 1)}
