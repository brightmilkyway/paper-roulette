"""What a paper claims, who is claiming it, and what backs it up.

The report reconstructs a paper's argument as a sequence of steps. That answers
"how does this paper move", which is what the reader needs to follow it, but it
cannot answer three other questions a reader asks next:

* What is the paper's **claim**, as opposed to the moves it makes getting there?
* **Whose** claim is it? An author reporting someone else's position and an
  author asserting their own are different, and a machine's inference is a
  third thing again.
* What **relation** does a piece of evidence stand in to the claim it is next
  to — does it support it, qualify it, or merely appear nearby?

This module is the data model for those answers, plus the mechanical checks
that keep them honest. It is the AGRA proposal's §11, implemented.

The one rule worth stating on its own is the separation in §4 of
``attribution`` from ``epistemic_status``. Attribution says who is speaking;
epistemic status says what kind of knowledge claim it is. Merging them loses
the difference between:

* a *cited author's* **explicitly stated** position (the paper quotes somebody),
* the *author's* position **inferred** by us (the paper implies it), and
* the *system's* **synthesis** across several papers.

Those three are not interchangeable, and no amount of care in a prompt makes
them stay apart — a prompt is a request, not a constraint. So the rules below
are enforced on the way back in, at the point where a model's answer becomes a
stored object.

This structure is new. Cards that predate it carry no graph, which is not a
defect: see ``is_empty`` and the migration notes in docs/schemas/migration-plan.md.
"""
from __future__ import annotations

from .relations import RELATIONS as _RELATION_SPECS

#: Node types. Not every paper has every type: a theory-building paper may have
#: concepts, assumptions, inferences and claims and no empirical evidence node
#: at all. A missing type is not a gap unless the profile says it should exist.
NODE_TYPES: dict[str, str] = {
    'claim': '核心主张',
    'subclaim': '子主张',
    'premise': '前提',
    'evidence': '支持材料',
    'concept': '概念或定义',
    'assumption': '假设',
    'inference': '推理过程',
    'objection': '异议',
    'counterexample': '反例',
    'qualification': '适用范围或限定',
    'interpretation': '阐释性判断',
    'conclusion': '结论',
    'contribution': '知识贡献',
}

#: Who is making the claim. Separate from epistemic status on purpose.
ATTRIBUTIONS: dict[str, str] = {
    'author': '本文作者',
    'cited_author': '被引作者',
    'reviewer': '综述者的判断',
    'system_synthesis': '本工具的综合',
    'unknown': '无法判定',
}

#: What kind of knowledge claim it is.
EPISTEMIC_STATUSES: dict[str, str] = {
    'explicit': '文中明确写出',
    'inferred': '由材料推断',
    'uncertain': '材料不足以判定',
    'disputed': '文中存在争议',
    'not_reported': '作者未报告',
}

#: Relations between nodes. Owned by `relations`, which also carries the
#: criterion for each; derived here rather than duplicated, so the two cannot
#: drift. The intra-paper subset is the whole vocabulary: every relation can
#: hold inside one paper as well as across two.
RELATIONS: dict[str, str] = {key: spec['name'] for key, spec in _RELATION_SPECS.items()}

#: The four that describe which layer of the other claim was changed. Kept
#: here as well because the graph is where the "at most one per pair" rule is
#: enforced.
REVISION_RELATIONS: tuple[str, ...] = ('extends', 'refines', 'reinterprets', 'reframes')

#: The strongest claim a node can carry without a verified quotation. Only an
#: explicitly attributed statement by a named source may be called `source` in
#: the report; everything the tool concluded is an inference.
_GROUNDED_ATTRIBUTIONS = ('author', 'cited_author')

#: A node with no quote is allowed only when its type explains the absence.
#: An assumption is what the paper never states; a system synthesis is ours.
_SELF_EXPLANATORY_TYPES = ('assumption', 'inference', 'contribution')


def _text(value: object, limit: int) -> str:
    return str(value or '').strip()[:limit]


def _confidence(value: object) -> float | None:
    """A self-assessment on a 0-1 scale, or None. Never clamped."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return round(number, 4) if 0.0 <= number <= 1.0 else None


def node(node_id: object, node_type: object, text: object, *,
         attribution: object = 'unknown', epistemic_status: object = 'explicit',
         confidence: object = None, evidence: list | None = None,
         profile_context: object = '', warnings: list | None = None) -> dict | None:
    """One node, normalised, or None when it cannot be one.

    An unknown type or attribution is rejected rather than kept: the graph is
    meant to be countable and comparable, and free text in a typed field is
    noise that looks like data. The one thing never invented is the
    attribution — an unrecognised value becomes ``unknown``, because claiming
    the author said something is exactly the error this model prevents.
    """
    ident = _text(node_id, 80)
    body = _text(text, 2000)
    if not ident or not body:
        return None
    kind = str(node_type or '').strip().lower()
    if kind not in NODE_TYPES:
        if warnings is not None:
            warnings.append('已丢弃类型不在词表内的论证节点：%s' % kind[:40])
        return None
    who = str(attribution or '').strip().lower()
    if who not in ATTRIBUTIONS:
        who = 'unknown'
    status = str(epistemic_status or '').strip().lower()
    if status not in EPISTEMIC_STATUSES:
        status = 'uncertain'
    return {'id': ident, 'type': kind, 'text': body,
            'attribution': who, 'epistemic_status': status,
            'confidence': _confidence(confidence),
            'profile_context': _text(profile_context, 80),
            'evidence': [item for item in (evidence or []) if isinstance(item, dict)],
            'span': _span(evidence)}


def _span(evidence: object) -> dict | None:
    """The first evidence entry as a located span, or None.

    A "span" is where the node's text can be found, so the empty-evidence case
    is None rather than an empty object: an empty span would read as a located
    passage with no content.
    """
    for item in evidence if isinstance(evidence, list) else []:
        if isinstance(item, dict) and item.get('quote'):
            return {'page': item.get('page'), 'quote': str(item['quote'])[:500]}
    return None


def edge(source: object, target: object, relation: object, *,
         attribution: object = 'author', confidence: object = None,
         evidence: list | None = None, node_ids: set | None = None,
         warnings: list | None = None) -> dict | None:
    """One relation, or None when it is not usable.

    `node_ids` is the set of ids in the graph. When it is given, an edge
    pointing outside the graph is refused: a relation to a node that does not
    exist cannot be followed, and keeping it would make the graph look richer
    than the material supports.
    """
    name = str(relation or '').strip().lower()
    if name not in RELATIONS:
        if warnings is not None:
            warnings.append('已丢弃词表外的论证关系：%s' % name[:40])
        return None
    # `not_comparable` is not an edge. It is a verdict about a comparison, and
    # it has no two ends to attach to. See cross-paper-relations.md §2.
    if name == 'not_comparable':
        return None
    start, end = _text(source, 80), _text(target, 80)
    if not start or not end or start == end:
        if warnings is not None and start and start == end:
            warnings.append('已丢弃指向自身的论证关系：%s' % start)
        return None
    if node_ids is not None and (start not in node_ids or end not in node_ids):
        if warnings is not None:
            warnings.append('已丢弃指向图外节点的论证关系：%s → %s' % (start, end))
        return None
    who = str(attribution or '').strip().lower()
    return {'from': start, 'to': end, 'relation': name,
            'attribution': who if who in ATTRIBUTIONS else 'unknown',
            'confidence': _confidence(confidence),
            'evidence': [item for item in (evidence or []) if isinstance(item, dict)]}


def is_empty(graph: object) -> bool:
    """Whether a card carries no graph at all.

    True for every card written before this structure existed. The report must
    treat that as "no graph", never as "this paper has no argument".
    """
    if not isinstance(graph, dict):
        return True
    return not (graph.get('nodes') or graph.get('edges'))


def build(nodes: object, edges: object, *, paper_key: object = '',
          warnings: list | None = None) -> dict:
    """Assemble a graph from a model answer, applying every check.

    Order matters: nodes first, so that the edge check knows which ids really
    exist. An edge to a node that failed validation is an edge to nothing.
    """
    collected: list[dict] = []
    seen: set[str] = set()
    for raw in nodes if isinstance(nodes, list) else []:
        if not isinstance(raw, dict):
            continue
        item = node(raw.get('id') or raw.get('node_id'), raw.get('type'),
                    raw.get('text'), attribution=raw.get('attribution'),
                    epistemic_status=raw.get('epistemic_status'),
                    confidence=raw.get('confidence'), evidence=raw.get('evidence'),
                    profile_context=raw.get('profile_context'), warnings=warnings)
        if item and item['id'] not in seen:
            seen.add(item['id'])
            collected.append(item)

    kept: list[dict] = []
    for raw in edges if isinstance(edges, list) else []:
        if not isinstance(raw, dict):
            continue
        item = edge(raw.get('from'), raw.get('to'), raw.get('relation'),
                    attribution=raw.get('attribution'),
                    confidence=raw.get('confidence'), evidence=raw.get('evidence'),
                    node_ids=seen, warnings=warnings)
        if item:
            kept.append(item)

    return {'schema_version': '2.0', 'paper_key': str(paper_key or ''),
            'nodes': collected, 'edges': kept,
            'warnings': list(warnings or [])}


def grounded(entry: dict, *, evidence_is_verified: bool) -> str:
    """The claim kind a node may be reported as: source, inference or uncertain.

    This is the mechanical version of "do not present an inference as the
    author's own statement". It is the same decision the single-paper stage
    makes in ``analysis._validated_claims``, expressed once for the graph:

    * an author's or cited author's explicit statement, with verified evidence,
      is a source;
    * anything the tool concluded, or any statement with no verified evidence,
      is an inference or uncertain.
    """
    who = str(entry.get('attribution') or '')
    status = str(entry.get('epistemic_status') or '')
    if who == 'system_synthesis':
        return 'inference'
    if who in _GROUNDED_ATTRIBUTIONS and status == 'explicit' and evidence_is_verified:
        return 'source'
    if who in _GROUNDED_ATTRIBUTIONS and status in ('explicit', 'inferred'):
        # The claim may well be the author's, but nothing verifies where it
        # came from, so it may not be presented as a quoted fact.
        return 'inference'
    return 'uncertain'


def audit(graph: dict, *, verified: set | None = None,
          known_keys: set | None = None) -> dict:
    """Check a graph against the material, and downgrade what does not hold.

    `verified` is the set of (key, source, page, quote) citations that passed
    verbatim checking; `known_keys` is the paper keys this run may cite. An
    evidence entry failing either check is removed, and a node left without
    evidence is downgraded rather than dropped — the claim may still be worth
    reporting as an inference.

    Returns the graph plus a report of what changed, so a warning can be shown.
    """
    verified = verified if isinstance(verified, set) else set()
    known_keys = known_keys if isinstance(known_keys, set) else set()
    changes: list[str] = []
    nodes: list[dict] = []
    for entry in graph.get('nodes') or []:
        if not isinstance(entry, dict):
            continue
        kept = []
        for item in entry.get('evidence') or []:
            if not isinstance(item, dict):
                continue
            key = str(item.get('key') or '')
            if known_keys and key not in known_keys:
                changes.append('已移除引用不存在的条目 key 的证据：%s' % key[:40])
                continue
            identity = (key, str(item.get('source') or ''), item.get('page'),
                        str(item.get('quote') or ''))
            if verified and identity not in verified:
                changes.append('已移除无法逐字核验的证据。')
                continue
            kept.append(item)
        cleaned = dict(entry, evidence=kept)
        kind = grounded(cleaned, evidence_is_verified=bool(kept))
        # Always recorded, including when it is `source`. Writing it only for
        # the downgraded cases left a grounded node with no `kind` at all, so a
        # reader could not tell "this is a source" from "nobody decided".
        cleaned['kind'] = kind
        if kind != 'source' and entry.get('evidence') and not kept:
            changes.append('证据未能核验，已将该节点降级为推断或待核。')
        cleaned['span'] = _span(kept)
        nodes.append(cleaned)

    ids = {entry['id'] for entry in nodes}
    edges = [item for item in (graph.get('edges') or [])
             if isinstance(item, dict) and item.get('from') in ids and item.get('to') in ids]
    if len(edges) != len(graph.get('edges') or []):
        changes.append('已移除证据核验后失去端点的论证关系。')

    result = dict(graph, nodes=nodes, edges=edges)
    result['audit'] = {'changes': list(dict.fromkeys(changes)),
                       'nodes': len(nodes), 'edges': len(edges),
                       'grounded_nodes': sum(1 for entry in nodes if entry.get('kind') == 'source')}
    return result


#: The relation task. Asked about the nodes that were projected from verified
#: claims, so an edge can only ever join claims the reader can already check.
#: The criteria come from `relations`, which owns that vocabulary.
RELATION_TASK = (
    '下面是一篇论文已抽出的论证节点（id 与内容）。判断它们之间**存在哪些关系**。\n'
    '只返回 JSON：{"edges":[{"from":"节点 id","to":"节点 id","relation":"关系 key",'
    '"why":"为什么这两条之间是这种关系","confidence":0到1的小数}]}\n'
    '关系取值只有下列这些，不要自造；每一对节点至多一条边：\n'
    + '\n'.join('   %s = %s：%s' % (key, spec['name'], spec['criterion'])
                for key, spec in _RELATION_SPECS.items())
    + '\n\n规则：'
    '\n① **只报告材料确实支撑的关系**。两条论断只是前后出现、或同属一节，都不构成关系；'
    '找不到关系就返回空列表。'
    '\n② 方向不能省：一端是提出方，一端是被作用方。两端互相作用时写两条边。'
    '\n③ `extends`/`refines`/`reinterprets`/`reframes` 描述「改动了对方的哪一层」，'
    '同一对节点上至多成立其中一个。'
    '\n④ `challenges` 与 `rebuts` 之别在强度：说不清强度时选 `challenges`。'
    '\n⑤ 不要给节点之间编造关系来让图看起来更完整——一张只有两条边的图是合法的结果。'
)


def relation_prompt(nodes: object) -> list[dict]:
    """The nodes as the model sees them: id, type and text, nothing else.

    Attribution is deliberately left out. Asking a model to relate claims while
    showing it which are "ours" and which are the author's invites it to relate
    the attributions rather than the claims.
    """
    return [{'id': entry.get('id'), 'type': entry.get('type'),
             'text': str(entry.get('text') or '')[:400]}
            for entry in (nodes if isinstance(nodes, list) else [])
            if isinstance(entry, dict) and entry.get('id')]


def add_edges(graph: dict, raw_edges: object, *, warnings: list | None = None) -> dict:
    """Add extracted relations to a graph, with every check applied.

    Uses the same `edge` validation as a graph built from scratch, so an edge
    to a node outside the graph, a self-reference, an unknown relation and the
    pseudo-relation `not_comparable` are all refused here too.
    """
    if is_empty(graph):
        return graph
    node_ids = {entry.get('id') for entry in graph.get('nodes') or []}
    kept: list[dict] = []
    # At most one of the four "which layer did it change" relations per pair:
    # they answer the same question, so two of them on one pair is a
    # contradiction rather than more information.
    revision_pairs: dict[tuple, str] = {}
    for raw in raw_edges if isinstance(raw_edges, list) else []:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get('relation') or '').strip().lower()
        start, end = str(raw.get('from') or ''), str(raw.get('to') or '')
        if name in REVISION_RELATIONS:
            previous = revision_pairs.get((start, end))
            if previous and previous != name:
                if warnings is not None:
                    warnings.append('同一对节点上出现了两个互相排斥的改动层次（%s 与 %s），'
                                    '只保留第一个。' % (previous, name))
                continue
            revision_pairs[(start, end)] = name
        item = edge(start, end, name, attribution='system_synthesis',
                    confidence=raw.get('confidence'),
                    evidence=raw.get('evidence'), node_ids=node_ids,
                    warnings=warnings)
        if item and raw.get('why'):
            item['why'] = str(raw['why'])[:400]
        if item:
            kept.append(item)
    if not kept:
        return graph
    result = dict(graph)
    result['edges'] = list(graph.get('edges') or []) + kept
    result['relation_source'] = 'model_over_verified_nodes'
    return result


def to_public(graph: object) -> dict:
    """A display view: names rather than keys, and counts rather than lists."""
    if is_empty(graph):
        return {'present': False, 'nodes': [], 'edges': []}
    return {
        'present': True,
        'nodes': [{'id': entry.get('id'), 'type': entry.get('type'),
                   'type_name': NODE_TYPES.get(entry.get('type'), entry.get('type')),
                   'text': entry.get('text'),
                   'attribution': ATTRIBUTIONS.get(entry.get('attribution'),
                                                   entry.get('attribution')),
                   'epistemic_status': EPISTEMIC_STATUSES.get(entry.get('epistemic_status'),
                                                              entry.get('epistemic_status')),
                   'kind': entry.get('kind', ''),
                   'span': entry.get('span'),
                   'evidence': entry.get('evidence') or []}
                  for entry in graph.get('nodes') or []],
        'edges': [{'from': entry.get('from'), 'to': entry.get('to'),
                   'relation': entry.get('relation'),
                   'relation_name': RELATIONS.get(entry.get('relation'), entry.get('relation')),
                   'why': entry.get('why', ''),
                   'confidence': entry.get('confidence')}
                  for entry in graph.get('edges') or []],
    }


#: The heading a claim came from, when it names a limit or an assumption, is a
#: more specific node type than "claim" and worth keeping — but only where the
#: heading is about what the claim *is*. A "主要发现" section holds conclusions
#: and unverified inferences alike, so a heading must never override the claim's
#: own kind: doing that labelled a hedged statement as the paper's conclusion.
_HEADING_TO_TYPE: dict[str, str] = {
    '隐含假设': 'assumption',
    '局限': 'qualification',
    '结构之外的必要核对': 'qualification',
}

#: Which node type a section's claim becomes. `kind` is the analysis stage's own
#: verdict on how well the claim is supported, so it already encodes ground and
#: attribution; this only names the node.
_KIND_TO_TYPE: dict[str, str] = {
    'source': 'claim',
    'inference': 'inference',
    'uncertain': 'interpretation',
}


def from_sections(sections: object, *, paper_key: object = '',
                  structure: object = None) -> dict:
    """Project an already-verified analysis card onto a graph. No model call.

    Everything here is derived from what the single-paper stage already
    produced and already checked:

    * each claim becomes a node, typed from the heading it sits under and from
      the stage's own `kind` verdict;
    * `attribution` follows `kind`, so a claim the tool inferred is the tool's,
      never the author's — the separation this module exists for, applied to
      data that is already on disk;
    * the evidence attached to a claim is carried over unchanged, because it
      passed verbatim verification before the claim was kept at all.

    Edges are left empty. Proposing a *relation* between two claims needs a
    judgement about how they bear on each other, and no stage has made that
    judgement yet — deriving one from the order the steps happen to be in would
    be manufacturing a relation the material does not state. Recorded here as
    a gap rather than filled with an inference.
    """
    nodes: list[dict] = []
    numbered = 0
    for section in sections if isinstance(sections, list) else []:
        if not isinstance(section, dict):
            continue
        heading = _text(section.get('heading'), 120)
        for claim in section.get('claims') or []:
            if not isinstance(claim, dict):
                continue
            text = _text(claim.get('text'), 2000)
            if not text:
                continue
            kind = str(claim.get('kind') or 'uncertain')
            numbered += 1
            evidence = [item for item in (claim.get('evidence') or [])
                        if isinstance(item, dict)]
            # The author only speaks where the stage found a verified quote.
            who = 'author' if (kind == 'source' and evidence) else 'system_synthesis'
            status = {'source': 'explicit', 'inference': 'inferred'}.get(kind, 'uncertain')
            node_type = _HEADING_TO_TYPE.get(heading) or _KIND_TO_TYPE.get(kind, 'claim')
            nodes.append({'id': 'n%03d' % numbered, 'type': node_type, 'text': text,
                          'attribution': who, 'epistemic_status': status,
                          'confidence': _confidence(claim.get('confidence')),
                          'profile_context': '',
                          'evidence': evidence, 'span': _span(evidence),
                          # Carried through so a reader can tell a sourced claim
                          # from an inferred one without re-deriving it. The
                          # `audit` step recomputes it after verification; a
                          # projected node that never reaches `audit` still has
                          # to say what it is.
                          'kind': kind if kind in ('source', 'inference', 'uncertain') else 'uncertain',
                          'heading': heading})

    warnings: list[str] = []
    if nodes:
        warnings.append('节点取自已验证的论断；论证关系由后续一步单独抽取，'
                        '抽不到关系时边为空。')
    return {'schema_version': '2.0', 'paper_key': str(paper_key or ''),
            'nodes': nodes, 'edges': [], 'warnings': warnings,
            'source': 'projected_from_verified_claims'}
