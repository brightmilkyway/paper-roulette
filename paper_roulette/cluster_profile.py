"""Naming what a partition of the semantic map is about.

The map can say "partition 3, 150 papers". What the user wants to know is
what those papers are about, so the interface can offer a direction rather
than a number.

The bar for the name is low on purpose. It is a line of text that lets
someone decide whether to look inside, not a finding that stands up to
scrutiny. So every partition gets a name, including a partition of two
papers: a partition the interface cannot name is a partition the user cannot
read, and that is worse than a name that turns out to be slightly off.

What the model is told:

- The job is a rough direction, not a discovery.
- Every partition gets a name. Small ones too.
- The wording should be "this group is roughly about X", not "the theme of
  this partition is X".
- If the papers really have nothing in common, say so that way — "these
  look like several different directions" — rather than inventing a theme.

The evidence level is recorded alongside, because a name derived from
titles and tags is a reading of the bibliography, not a fact about the
papers. It can be `evidence_backed` or `partially_supported` and nothing
stronger; anything that needs checking belongs in a batch review or a
bridge, which is where the tool sends it.
"""
from __future__ import annotations

import hashlib
import json

#: The stages this module can be at. A name that claims more than the
#: bibliography can support is downgraded rather than dropped, so the
#: interface still shows something and the state stays visible.
EVIDENCE_LEVELS = ('evidence_backed', 'partially_supported', 'analogy',
                   'speculative', 'challenged')

#: What a name derived from titles, tags and abstracts may claim.
ALLOWED_LEVELS = ('evidence_backed', 'partially_supported')

_TASK = """你要为语义空间里的一个分区起一个名字。

这个名字的用途很具体：用户在地图上扫一眼，看到这行字，就大致知道这一堆论文在聊什么，从而决定要不要点进去看。它不是检索词，也不需要经得起推敲。

请遵守：
1. 每个分区都要有名字，包括只有两三篇的分区。宁可给一个稍粗但有用的名字，也不要因为不够确定就交白卷。
2. 措辞用「这组论文大致在讨论 X」这种口吻，不要用「该分区的主题是 X」——后者听起来像定论。
3. 如果这些论文确实没有共同点，就照实说「这组论文看起来覆盖了几个不同方向」，不要硬凑一个主题。
4. 关键词给 3 到 6 个。摘要写一句话，说明这组论文大致在做什么。
5. coherence 表示内部一致性（0 到 1）；uncertainty 说明这个命名有多没把握。
6. evidence_level 只能是 evidence_backed 或 partially_supported。这个名字是从题录、标签和摘要读出来的，不是在原文里验证过的结论。"""

_SHAPE = """请只返回 JSON，格式如下：
{"topic_label": "简短主题名",
 "summary": "一句话说明",
 "keywords": ["词1", "词2"],
 "coherence": 0.0,
 "uncertainty": "什么让这个命名没把握（没有就说空字符串）",
 "evidence_level": "evidence_backed"}"""


def cluster_key(cluster_id: int, member_keys) -> str:
    """A key for the cache: the partition's identity, not just its number.

    The cluster numbers move when the parameters change, so a number alone
    would let one partition's name be served for another's.
    """
    digest = hashlib.sha256()
    digest.update(str(int(cluster_id)).encode())
    for key in sorted(member_keys):
        digest.update(str(key).encode())
        digest.update(b'\x00')
    return digest.hexdigest()[:16]


def profile_cache_key(corpus_fingerprint: str, k, method: str, cluster_mode: str,
                      cluster_id: int, member_keys, prompt_version: str, model: str) -> str:
    """Everything that has to change for the name to be stale."""
    parts = [corpus_fingerprint, str(k), str(method), str(cluster_mode),
             cluster_key(cluster_id, member_keys), prompt_version, str(model)]
    return 'cluster_profile:' + hashlib.sha256('|'.join(parts).encode()).hexdigest()[:32]


PROMPT_VERSION = 'v1'


def representative_papers(matrix, keys, cluster_ids, cluster_id, limit=6):
    """The papers that best represent a partition.

    Chosen in the original high-dimensional space, not in the projected
    two dimensions: the projection is a picture of the space, and the
    picture is not where the distance is measured. The papers closest to
    the partition's centre are its core, and one paper further out is
    included so the model has a chance to notice that the partition is
    really two things.
    """
    import numpy as np
    if matrix is None or len(keys) == 0:
        return []
    rows = [index for index, label in enumerate(cluster_ids) if int(label) == int(cluster_id)]
    if not rows:
        return []
    subset = np.asarray([matrix[index] for index in rows], dtype=np.float64)
    norms = np.linalg.norm(subset, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms <= 0).any():
        return [keys[index] for index in rows[:limit]]
    unit = subset / norms
    centre = unit.mean(axis=0)
    centre_norm = float(np.linalg.norm(centre))
    if centre_norm <= 0:
        return [keys[index] for index in rows[:limit]]
    distances = np.clip(1.0 - (unit @ (centre / centre_norm)), 0.0, 2.0)
    order = np.argsort(distances)
    core = order[:max(1, limit - 1)]
    boundary = order[-1:] if len(order) > limit - 1 else []
    chosen = list(core) + list(boundary)
    return [keys[rows[position]] for position in chosen]


def build_profile_input(cluster_id: int, size: int, papers: list, spread: float | None = None):
    """What the model is shown about a partition."""
    entries = []
    for paper in papers:
        entry = {
            'title': str(paper.get('title') or '')[:300],
            'year': paper.get('year'),
            'journal': str(paper.get('journal') or '')[:120],
            'tags': [str(tag) for tag in (paper.get('tags') or [])][:12],
        }
        abstract = str(paper.get('abstract') or '').strip()
        if abstract:
            entry['abstract'] = abstract[:1200]
        entries.append(entry)
    payload = {
        'partition': int(cluster_id) + 1,
        'paper_count': int(size),
        'papers': entries,
    }
    if spread is not None:
        payload['internal_spread'] = round(float(spread), 4)
        if spread > 0.35:
            payload['note'] = '这组论文彼此的差异比较大，命名时不必强求统一。'
    return payload


def normalise(raw: dict, cluster_id: int, size: int) -> dict:
    """Make the model's answer into something the interface can show.

    The label is never empty. If the model refused to name it, the name is
    built from the paper count instead, because a partition the interface
    cannot name is one the user cannot read.
    """
    label = str((raw or {}).get('topic_label') or '').strip()[:80]
    summary = str((raw or {}).get('summary') or '').strip()[:400]
    keywords = [str(word).strip()[:40] for word in ((raw or {}).get('keywords') or [])
                if str(word).strip()][:6]
    level = str((raw or {}).get('evidence_level') or '').strip()
    if level not in ALLOWED_LEVELS:
        level = 'partially_supported'
    try:
        coherence = float((raw or {}).get('coherence'))
    except (TypeError, ValueError):
        coherence = 0.0
    coherence = max(0.0, min(1.0, coherence))
    if not label:
        label = '分区 %d（%d 篇）' % (int(cluster_id) + 1, int(size))
        summary = summary or '这组论文还没有一个概括性的说明。'
        level = 'partially_supported'
    return {
        'topic_label': label,
        'summary': summary,
        'keywords': keywords,
        'coherence': round(coherence, 3),
        'uncertainty': str((raw or {}).get('uncertainty') or '').strip()[:300],
        'evidence_level': level,
        'partition': int(cluster_id) + 1,
        'paper_count': int(size),
    }


def merge_user_edit(profile: dict, edited: dict) -> dict:
    """Keep the user's wording.

    The model produced a suggestion; the user owns the name. An edit is
    recorded and is not overwritten by the next refresh unless the user
    asks for a new one.
    """
    merged = dict(profile)
    for field in ('topic_label', 'summary', 'uncertainty'):
        value = str((edited or {}).get(field) or '').strip()
        if value:
            merged[field] = value[:400]
    keywords = [str(word).strip()[:40] for word in ((edited or {}).get('keywords') or [])
                if str(word).strip()][:6]
    if keywords:
        merged['keywords'] = keywords
    merged['edited_by_user'] = True
    return merged


def parse_answer(text: str) -> dict:
    """Read the model's answer."""
    if not text:
        return {}
    try:
        return json.loads(text)
    except ValueError:
        # Some gateways wrap the object in prose.
        start = text.find('{')
        end = text.rfind('}')
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except ValueError:
                return {}
    return {}


def prompts():
    """The two halves of the request, for the caller's call signature."""
    return _TASK, _SHAPE
