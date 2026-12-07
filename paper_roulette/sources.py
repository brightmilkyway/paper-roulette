"""The source registry: where material comes from, and how it is fetched.

Every feature that needs material goes through this. The point is that
"expand a Zotero collection into papers" is written once, so a collection
means the same thing whether it is being projected, reviewed, or drawn from.

Each source resolves to the same shape — a map of work_id to member, plus a
statement of how complete the answer is. Completeness is declared rather
than assumed: a source that could not see everything it should says so, and
the interface says so too. That is the same rule the rest of the project
follows, where a truncated library is refused rather than sampled from.
"""
from __future__ import annotations

import re

from .corpus import CorpusMember, SourceRef, work_id_for

KEY = re.compile(r'^[A-Z0-9]{8}$')


class SourceError(Exception):
    def __init__(self, message: str, code: str = 'source_error'):
        self.message = str(message)
        self.code = code
        super().__init__(self.message)


class ResolvedSource:
    """What one source produced, and how far it can be trusted."""

    __slots__ = ('members', 'warnings', 'complete', 'label')

    def __init__(self, members=None, warnings=None, complete=True, label=''):
        self.members = members or {}
        self.warnings = warnings or []
        self.complete = complete
        self.label = label


def expand_collection_keys(keys, collections) -> set:
    """A collection and everything under it.

    Zotero collections nest, and "the papers in this collection" means the
    whole subtree — that is what the draw mode does, and what the interface
    says. One definition, so the two cannot drift apart again.
    """
    scope = {str(key).strip() for key in keys if str(key).strip()}
    if not scope:
        return scope
    parents = {str(c.get('key') or ''): str(c.get('parentCollection') or '')
               for c in (collections or [])}
    while True:
        expanded = scope | {key for key, parent in parents.items() if parent in scope}
        if expanded == scope:
            return scope
        scope = expanded


def _member(paper, provenance) -> CorpusMember:
    """One paper as a corpus member, with what is known about its materials.

    The availability table is what the capability check reads, so it is
    filled in from the bibliographic record here rather than left to each
    source to remember. The vector and fulltext rows are the exceptions:
    only the index and the PDF reader can say, and they are filled in later
    by whoever knows them.
    """
    key = str(paper.get('key') or '')
    doi = str(paper.get('doi') or '')
    availability = {
        'metadata': bool(paper.get('title')),
        'abstract': bool((paper.get('abstract') or '').strip()),
        'vector': False,      # filled in by the caller that knows the index
        # Full text: available, unavailable, or unknown. A bare False
        # would say "there is none" about a library where most of it does.
        'fulltext': paper.get('fulltext', 'unknown'),
        'year': paper.get('year'),
        'item_type': paper.get('item_type', ''),
        'journal': bool((paper.get('journal') or '').strip()),
        # The venue's name, not only whether there is one: a filter by
        # journal has nothing to match on otherwise.
        'journal_name': str(paper.get('journal') or ''),
        'authors': ' '.join(paper.get('authors') or []),
        'abstract_text': str(paper.get('abstract') or ''),
        'tags': bool(paper.get('tags')),
    }
    from .corpus import aliases_for
    return CorpusMember(
        work_id=work_id_for(zotero_key=key, doi=doi),
        zotero_key=key,
        aliases=aliases_for(zotero_key=key, doi=doi),
        doi=doi,
        title=str(paper.get('title') or ''),
        provenance=[provenance],
        availability=availability,
    )


class SourceRegistry:
    """Resolves a source into members."""

    def __init__(self, gateway, store=None, atlas=None):
        self.gateway = gateway
        self.store = store
        #: An optional callable returning {cluster_id: [keys]} for the current
        #: Atlas computation. Supplied by the caller rather than imported, so
        #: this module does not depend on the map's internals.
        self.atlas = atlas

    def resolve(self, source, keys_hint=None) -> ResolvedSource:
        """Fetch one source's members."""
        if isinstance(source, dict):
            source = SourceRef(**source)
        handler = {
            'zotero_all': self._zotero_all,
            'zotero_collection': self._zotero_collection,
            'atlas_cluster': self._atlas_cluster,
            'venue': self._venue,
            'manual': self._manual,
            'corpus': self._corpus,
            'history': self._history,
        }.get(source.source_type)
        if handler is None:
            raise SourceError('未知的来源类型：%s' % source.source_type, 'unknown_source')
        return handler(source, keys_hint)

    #: Set by the caller to a callable returning the current partition
    #: signature. Without it a partition cannot be checked, and a source
    #: that names one is resolved by number alone.
    partition_signatures = None

    def partition_signature(self) -> str:
        """The signature of the current Atlas computation, if known."""
        if self.partition_signatures is None:
            return ''
        try:
            return str(self.partition_signatures() or '')
        except Exception:
            return ''

    # --- the sources --------------------------------------------------------

    def _zotero_all(self, source, keys_hint):
        papers = self.gateway.items()
        provenance = {'source_type': 'zotero_all', 'source_id': '', 'label': '全库'}
        members = {}
        for paper in papers:
            member = _member(paper, provenance)
            if member.work_id:
                members[member.work_id] = member
        return ResolvedSource(members, label='全库')

    def _zotero_collection(self, source, keys_hint):
        papers = self.gateway.items()
        wanted = set()
        for key in (source.source_id or '').split(','):
            key = key.strip()
            if key:
                wanted.add(key)
        if not wanted:
            raise SourceError('没有指定合集。', 'empty_source')
        # The whole subtree, not just the named collection: the draw mode
        # and the interface both say "含其子合集".
        expanded = True
        try:
            wanted = expand_collection_keys(wanted, self.gateway.collections())
        except Exception:
            # Without the tree, matching the named keys is still better than
            # refusing — but the answer is narrower, and it has to say so
            # rather than look like the whole subtree.
            expanded = False
        collection_warnings = [] if expanded else ['读不到合集树，只匹配了指定的合集，未含其子合集。']
        provenance = {'source_type': 'zotero_collection', 'source_id': source.source_id,
                      'label': source.label or 'Zotero 合集'}
        members = {}
        for paper in papers:
            collections = set(paper.get('collections') or [])
            if collections & wanted:
                member = _member(paper, provenance)
                if member.work_id:
                    members[member.work_id] = member
        return ResolvedSource(members, label=provenance['label'],
                              warnings=collection_warnings, complete=expanded)

    def _atlas_cluster(self, source, keys_hint):
        """A partition of the semantic map.

        A partition is not a durable object: it is the output of one
        clustering run, and the cluster numbers move when the parameters
        change. So the source id carries the signature of the computation it
        came from, and the caller is expected to freeze the member list when
        it saves a corpus. That is how an unstable result becomes a stable
        reference.
        """
        if self.atlas is None:
            raise SourceError('语义地图尚未就绪，无法取用分区。', 'atlas_unavailable')
        raw = str(source.source_id or '')
        given_signature = ''
        if '@' in raw:
            raw, given_signature = raw.split('@', 1)
            given_signature = given_signature.strip()
        try:
            cluster_id = int(raw)
        except (TypeError, ValueError):
            raise SourceError('分区编号无法识别。', 'bad_cluster') from None
        buckets = self.atlas()
        # A partition number means a different set of papers after the
        # parameters change, so the signature decides whether this source
        # still means what it meant when it was chosen.
        if given_signature:
            current = self.partition_signature()
            if current and given_signature != current:
                raise SourceError(
                    '这个分区来自另一次计算（%s），当前计算是 %s。'
                    '分区编号会随参数变化而重新分配，所以旧的「分区 %d」'
                    '现在可能是另一组文献。请重新选择分区，或改用快照。'
                    % (given_signature, current, cluster_id + 1),
                    'cluster_signature_mismatch')
        if cluster_id not in buckets:
            available = sorted(buckets)
            raise SourceError('分区 %d 在当前计算中不存在（现有分区：%s）。'
                              % (cluster_id, '、'.join(str(a) for a in available) or '无'),
                              'cluster_missing')
        papers = {p['key']: p for p in self.gateway.items()}
        provenance = {'source_type': 'atlas_cluster', 'source_id': source.source_id,
                      'label': source.label or ('Atlas 分区 %d' % (cluster_id + 1))}
        members = {}
        missing = 0
        for key in buckets[cluster_id]:
            paper = papers.get(key)
            if paper is None:
                missing += 1
                continue
            member = _member(paper, provenance)
            if member.work_id:
                members[member.work_id] = member
        warnings = []
        if missing:
            warnings.append('%d 篇已不在文库中，未计入。' % missing)
        return ResolvedSource(members, warnings=warnings, complete=not missing,
                              label=provenance['label'])

    def _venue(self, source, keys_hint):
        """Papers from one publication venue.

        Venues are fragmented: this library has 328 of them and most hold a
        handful of papers. The interface has to say how many there are, or
        the user will think the filter is broken.
        """
        venue = (source.source_id or '').strip()
        if not venue:
            raise SourceError('没有指定刊物。', 'empty_source')
        papers = self.gateway.items()
        provenance = {'source_type': 'venue', 'source_id': venue,
                      'label': source.label or venue}
        members = {}
        without_venue = 0
        for paper in papers:
            name = str(paper.get('journal') or '').strip()
            if not name:
                without_venue += 1
                continue
            if name.casefold() != venue.casefold():
                continue
            member = _member(paper, provenance)
            if member.work_id:
                members[member.work_id] = member
        warnings = []
        complete = True
        if without_venue:
            # The venue name is what this source matches on, so a paper
            # without one is outside its reach. That is a limit on what
            # the filter can see, and the collection has to say so.
            warnings.append('%d 篇没有刊名，未参与刊物筛选。' % without_venue)
            complete = False
        if len(members) <= 5:
            warnings.append('该刊物只有 %d 篇。' % len(members))
        return ResolvedSource(members, warnings=warnings, complete=complete,
                              label=provenance['label'])

    def _manual(self, source, keys_hint):
        """Papers the user picked by hand."""
        keys = list(keys_hint or [])
        papers = {p['key']: p for p in self.gateway.items()}
        provenance = {'source_type': 'manual', 'source_id': source.source_id,
                      'label': source.label or '手动选择'}
        members = {}
        missing = 0
        for key in keys:
            paper = papers.get(key)
            if paper is None:
                missing += 1
                continue
            member = _member(paper, provenance)
            if member.work_id:
                members[member.work_id] = member
        warnings = ['%d 篇已不在文库中，未计入。' % missing] if missing else []
        return ResolvedSource(members, warnings=warnings, complete=not missing,
                              label=provenance['label'])

    def _corpus(self, source, keys_hint):
        """An existing corpus, used as a source."""
        if self.store is None:
            raise SourceError('没有可用的存储。', 'no_store')
        corpus = self.store.corpus(source.source_id)
        if corpus is None:
            raise SourceError('研究集合不存在。', 'corpus_missing')
        provenance = {'source_type': 'corpus', 'source_id': source.source_id,
                      'label': source.label or corpus.get('name') or '已有研究集合'}
        members = {}
        for record in corpus.get('members') or []:
            member = CorpusMember(
                work_id=record.get('work_id', ''),
                zotero_key=record.get('zotero_key', ''),
                doi=record.get('doi', ''),
                title=record.get('title', ''),
                provenance=[provenance] + list(record.get('provenance') or []),
                availability=dict(record.get('availability') or {}))
            if member.work_id:
                members[member.work_id] = member
        return ResolvedSource(members, label=provenance['label'])

    def _history(self, source, keys_hint):
        """A previous draw or visit, used as a source.

        The records can be named: the source's id is a list of record ids,
        and a kind is still accepted — "the draws", "the visits". A record
        that was asked for and cannot be used is reported, because a
        collection built from it should say that it holds fewer papers
        than were asked for.
        """
        if self.store is None:
            raise SourceError('没有可用的存储。', 'no_store')
        papers = {p['key']: p for p in self.gateway.items()}
        requested = source.source_id or 'draw'
        provenance = {'source_type': 'history', 'source_id': requested,
                      'label': source.label or '抽取记录'}
        members = {}
        warnings = []
        rows = self.store.history(limit=500)
        # A list of record ids, or a kind.
        wanted_ids = set()
        kind = None
        for part in str(requested).split(','):
            part = part.strip()
            if not part:
                continue
            if part.isdigit():
                wanted_ids.add(part)
            else:
                kind = part
        seen = []
        for row in rows:
            record_id = str(row.get('id') or '')
            if wanted_ids:
                if record_id not in wanted_ids:
                    continue
            elif kind and row.get('kind') != kind:
                continue
            key = str(row.get('paper_key') or '')
            paper = papers.get(key)
            if paper is None:
                warnings.append('记录 %s 的文献已不在文库里，未纳入。' % (record_id or '?'))
                continue
            member = _member(paper, provenance)
            if member.work_id:
                members[member.work_id] = member
                seen.append(record_id)
        missing = wanted_ids - set(seen)
        for record_id in sorted(missing):
            warnings.append('找不到记录 %s。' % record_id)
        if wanted_ids and missing:
            # Some of the records asked for are not there, so the answer is
            # not the whole of what was asked for.
            return ResolvedSource(members, warnings=warnings, complete=False,
                                  label=provenance['label'])
        return ResolvedSource(members, warnings=warnings, label=provenance['label'])
