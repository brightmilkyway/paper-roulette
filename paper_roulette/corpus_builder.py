"""The corpus builder: sources and set operations into one body of material.

The preview and the build run the same code. That is the point: if they ran
separately, the count the user sees while choosing would be a guess, and a
guess that turns out wrong is worse than no number at all.

The operations run in the order they are written, over work_id sets, so
"collection A union partition B, minus what I have already analysed" is one
expression rather than three steps the user has to sequence by hand.
"""
from __future__ import annotations

from .corpus import Corpus, CorpusMember, Preview, SourceRef, apply_operations, fingerprint, merge_members, summarize
from .sources import SourceError, SourceRegistry

#: Filters the builder understands. Each is applied after the set operations.
FILTER_KEYS = ('year_from', 'year_to', 'item_types', 'journal', 'query',
               'has_abstract', 'has_vector', 'exclude_keys')


class CorpusBuilder:
    def __init__(self, registry: SourceRegistry, gateway=None, atlas_clusters=None,
                 indexed_keys=None):
        self.registry = registry
        self.gateway = gateway
        #: A callable returning {cluster_id: [keys]} for the current Atlas
        #: computation. Supplied by the caller, so this module stays
        #: independent of the map's internals.
        self.atlas_clusters = atlas_clusters
        if atlas_clusters is not None:
            self.registry.atlas = atlas_clusters
        #: The papers that have a semantic vector. The registry cannot know
        #: this; the index can. Without it the capability check would say
        #: that no paper can be projected, which is the opposite of the truth.
        self.indexed_keys = indexed_keys or (lambda: set())

    # --- the pieces ---------------------------------------------------------

    def resolve_sources(self, sources, operations, keys_hint=None) -> dict:
        """Fetch each source and apply the operations to the results."""
        resolved = {}
        warnings = []
        complete = True
        for source in sources:
            reference = source if isinstance(source, SourceRef) else SourceRef(**source)
            result = self.registry.resolve(reference, keys_hint)
            resolved[reference.key()] = result.members
            warnings.extend('%s：%s' % (reference.label or reference.source_type, message)
                            for message in result.warnings)
            if not result.complete:
                complete = False
        members = apply_operations(resolved, operations)
        self.mark_vectors(members)
        return members, warnings, complete

    def mark_vectors(self, members: dict) -> None:
        """Record which members have a semantic vector."""
        try:
            keys = self.indexed_keys()
        except Exception:
            keys = set()
        if not keys:
            return
        for member in members.values():
            member.availability['vector'] = member.zotero_key in keys

    def apply_filters(self, members: dict, filters: dict) -> tuple:
        """Apply the conditions. Returns (kept, dropped_count, notes)."""
        if not filters:
            return members, 0, []
        year_from = filters.get('year_from')
        year_to = filters.get('year_to')
        item_types = set(filters.get('item_types') or [])
        journal = (filters.get('journal') or '').casefold()
        query = (filters.get('query') or '').casefold()
        exclude = set(filters.get('exclude_keys') or [])
        wants_abstract = filters.get('has_abstract')
        wants_vector = filters.get('has_vector')

        kept = {}
        for work_id, member in members.items():
            if work_id in exclude or member.zotero_key in exclude:
                continue
            year = self._year_of(member)
            if year_from is not None and (year is None or year < int(year_from)):
                continue
            if year_to is not None and (year is None or year > int(year_to)):
                continue
            if item_types and member.availability.get('item_type') not in item_types:
                continue
            if journal and journal not in _venue_of(member).casefold():
                continue
            if query and not _matches_query(member, query):
                continue
            if wants_abstract and not member.availability.get('abstract'):
                continue
            if wants_vector and not member.availability.get('vector'):
                continue
            kept[work_id] = member
        return kept, len(members) - len(kept), []

    @staticmethod
    def _year_of(member: CorpusMember):
        return member.availability.get('year')

    # --- the two entry points ----------------------------------------------

    def preview(self, sources, operations=None, filters=None, keys_hint=None) -> Preview:
        """What a combination would produce, without saving it."""
        members, warnings, complete = self.resolve_sources(sources, operations or [], keys_hint)
        members, dropped, notes = self.apply_filters(members, filters or {})
        warnings.extend(notes)
        summary = summarize(members)
        preview = Preview(count=len(members), warnings=warnings, complete=complete)
        preview.by_source = summary['by_source']
        preview.availability = summary['availability']
        preview.members = [
            {'work_id': work_id, 'title': member.title,
             'zotero_key': member.zotero_key,
             'sources': [s.get('label') or s.get('source_type') for s in member.provenance]}
            for work_id, member in list(members.items())[:200]]
        preview.multi_source = summary['multi_source']
        if dropped:
            preview.warnings.append('%d 篇被筛选条件排除。' % dropped)
        return preview

    def build(self, sources, operations=None, filters=None, *, name='', description='',
              membership_mode='live', keys_hint=None, corpus_id=None) -> Corpus:
        """Resolve the material and record it as a corpus."""
        members, warnings, complete = self.resolve_sources(sources, operations or [], keys_hint)
        members, dropped, notes = self.apply_filters(members, filters or {})
        corpus = Corpus(
            corpus_id=corpus_id or '',
            name=name or '未命名研究集合',
            description=description,
            membership_mode=membership_mode,
            sources=[s if isinstance(s, SourceRef) else SourceRef(**s) for s in sources],
            filters=dict(filters or {}),
            operations=list(operations or []),
            corpus_fingerprint=fingerprint(members.keys()),
            # What the sources could not see, and whether they saw
            # everything. The collection keeps both.
            warnings=warnings + list(notes),
            complete=complete,
        )
        corpus.members = [self._record(member) for member in members.values()]
        return corpus

    @staticmethod
    def _record(member: CorpusMember) -> dict:
        return {
            'work_id': member.work_id,
            'zotero_key': member.zotero_key,
            'doi': member.doi,
            'title': member.title,
            # The other names this work is known by, so that a paper found
            # by one route is recognisable by the other.
            'aliases': member.aliases,
            'provenance': member.provenance,
            'availability': member.availability,
        }


def _venue_of(member) -> str:
    """The publication venue of a member.

    Kept in `availability` as the venue's name, not just as a yes/no, so
    that filtering by journal means something. A filter that matches the
    title against a journal name finds papers whose title happens to
    contain it, which is not what anyone asked for.
    """
    return str(member.availability.get('journal_name') or '')


def _matches_query(member, query: str) -> bool:
    """Whether a member matches a free-text query.

    The title, the venue, the authors and the abstract are all reasonable
    places to look; the title alone was too narrow, and a query that finds
    nothing looks like a broken filter rather than an absent match.
    """
    haystacks = [member.title or '', _venue_of(member)]
    # `abstract` is a yes/no flag; the text is under `abstract_text`.
    for name in ('authors', 'abstract_text'):
        value = member.availability.get(name)
        if value:
            haystacks.append(str(value))
    return any(query in text.casefold() for text in haystacks)


def enrich_availability(members, papers_by_key, vectors=None):
    """Fill in what each member has, from the bibliographic records.

    The registry can only see the fields a source carried. The year, the
    item type and whether a vector exists are known elsewhere, and the
    capability check needs them.
    """
    for member in members.values():
        paper = papers_by_key.get(member.zotero_key)
        if not paper:
            continue
        availability = member.availability
        availability['item_type'] = paper.get('item_type', '')
        availability['year'] = paper.get('year')
        availability['metadata'] = bool(paper.get('title'))
        availability['abstract'] = bool((paper.get('abstract') or '').strip())
        availability['journal'] = bool((paper.get('journal') or '').strip())
        # The name too, not only whether there is one: a filter by journal
        # has nothing to match on otherwise.
        availability['journal_name'] = str(paper.get('journal') or '')
        availability['authors'] = ' '.join(paper.get('authors') or [])
        availability['abstract'] = bool((paper.get('abstract') or '').strip())
        availability['abstract_text'] = str(paper.get('abstract') or '')
        availability['tags'] = bool(paper.get('tags'))
    if vectors is not None:
        for member in members.values():
            member.availability['vector'] = member.zotero_key in vectors
    return members
