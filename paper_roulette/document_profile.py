"""Three questions about a paper that one label cannot answer.

The ledger used to classify each paper into exactly one of five kinds:
theoretical, empirical, method, review, unknown. The classification itself was
careful — it abstains to ``unknown`` when the signals are weak or tied, on the
principle that guessing between two kinds is worse than admitting the record
does not say (see ``ledger.classify_paper``).

What one value cannot carry is that the three questions are independent:

* **What is this text?** A conference paper can report an empirical study.
* **What is the author doing?** A single article can build a theory and argue
  for a norm at the same time.
* **What does the claim rest on?** Formal derivation, archival documents and
  interviews are three different kinds of support.

"Forcing a paper into one mutually exclusive box" makes two of the three
answers disappear, and which two depends on which box won. The AGRA proposal's
§9 asks for three independent multi-label axes; this module implements them.

Design rules that matter more than the vocabulary:

1. **Multi-label.** A paper gets as many labels as it genuinely has. The
   single-label case is a result of judging, not a structural limit.
2. **Per-label confidence, and confidence is not truth.** It is the model's
   self-assessment. A low value is a reason to show the label with a caveat,
   not to hide it.
3. **Abstention is available.** An empty list is a valid, honest answer.
4. **Provisional versus confirmed.** A label inferred from a title and an
   abstract must be marked ``provisional`` and never presented as the result
   of reading the full text (proposal §10).
5. **The vocabularies are this project's own.** Review typologies in the
   literature are not reproduced here; only the general idea that texts can
   be typed is shared, and that is not something a licence covers. The
   axis values below were chosen for this tool. See
   docs/compliance-remediation.md.

`needs_review` is deliberately part of every label: when the answer came from
a migrated record or from thin material, the reader is told to check it rather
than being shown a confident-looking axis.
"""
from __future__ import annotations

from .field_status import is_full_coverage

#: The three axes, in the order they are decided. Metadata is consulted first
#: because it is always available; the body signals can only refine it.
AXES: tuple[str, ...] = ('document_genres', 'knowledge_operations', 'evidence_regimes')

#: Axis key -> Chinese name, for display and for the prompt.
AXIS_LABELS: dict[str, str] = {
    'document_genres': '文本类型',
    'knowledge_operations': '知识活动',
    'evidence_regimes': '证据制度',
}

#: The question each axis answers. Kept as a single sentence because that
#: sentence is what the reader is actually being told.
AXIS_QUESTIONS: dict[str, str] = {
    'document_genres': '作者写的是什么文本？',
    'knowledge_operations': '作者正在进行什么知识活动？',
    'evidence_regimes': '作者依据什么建立主张？',
}

#: Allowed values per axis. A label outside its axis is dropped rather than
#: kept: an invented value cannot be counted, filtered or compared, so it is
#: noise that looks like data.
VOCABULARY: dict[str, dict[str, str]] = {
    'document_genres': {
        'research_article': '研究论文',
        'review_article': '综述论文',
        'essay': '论说文',
        'book_chapter': '书籍章节',
        'conference_paper': '会议论文',
        'dissertation': '学位论文',
        'research_report': '研究报告',
        'method_resource_paper': '方法或资源论文',
    },
    'knowledge_operations': {
        'empirical_testing': '实证检验',
        'interpretation': '阐释',
        'theory_construction': '理论建构',
        'theory_synthesis': '理论综合',
        'conceptual_analysis': '概念分析',
        'normative_argument': '规范性论证',
        'historical_explanation': '历史解释',
        'method_development': '方法开发',
        'evidence_synthesis': '证据综合',
        'formal_derivation': '形式推导',
        'speculative_reasoning': '思辨推理',
    },
    'evidence_regimes': {
        'empirical': '经验材料',
        'experimental': '实验',
        'statistical': '统计',
        'interview_observational': '访谈或观察',
        'textual': '文本',
        'archival': '档案',
        'historical': '史料',
        'conceptual': '概念',
        'formal_mathematical': '形式或数学',
        'computational': '计算',
        'mixed': '混合',
    },
}

#: The eight core research profiles plus the two composable modules. These
#: decide which fields get extracted and which evaluation applies; see
#: docs/schemas/research-profiles.md for the full specification.
PROFILES: dict[str, str] = {
    'empirical': '实证研究',
    'qualitative_mixed': '定性与混合方法',
    'theoretical_conceptual': '理论与概念研究',
    'philosophical_normative': '哲学与规范研究',
    'interpretive_humanities': '阐释与人文研究',
    'historical_archival': '历史与档案研究',
    'literature_review_synthesis': '综述与知识综合',
    'methods_models_resources': '方法、模型与资源',
}

#: Composable modules. A module is not a profile: it adds fields to whichever
#: profile is already loaded.
MODULES: dict[str, str] = {
    'formal': '形式研究',
    'speculative': '思辨与未来研究',
}

#: The old single-value kinds and the profile each maps onto. Four map
#: directly, because the old values were already research types.
#:
#: `unknown` is absent on purpose: its whole meaning was "this could not be
#: judged", and mapping it onto a profile would manufacture the judgement that
#: failed in the first place.
KIND_TO_PROFILE: dict[str, str] = {
    'theoretical': 'theoretical_conceptual',
    'empirical': 'empirical',
    'method': 'methods_models_resources',
    'review': 'literature_review_synthesis',
}

#: Label status. `provisional` is the only honest status for a label derived
#: from title and abstract alone.
PROVISIONAL = 'provisional'
CONFIRMED = 'confirmed'
NEEDS_REVIEW = 'needs_review'

#: The highest number of labels one axis will keep. Beyond this the list stops
#: being a judgement and starts being a hedge.
MAX_LABELS_PER_AXIS = 4


def _confidence(value: object) -> float | None:
    """A self-assessed confidence, or None.

    Out-of-range or non-numeric values become None rather than being clamped:
    a confidence of 7 on a 0-1 scale did not mean "certain", it meant the
    field was filled in wrongly, and 1.0 would read as certainty.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not 0.0 <= number <= 1.0:
        return None
    return round(number, 4)


def label(axis: str, value: object, confidence: object = None, *,
          evidence: list | None = None, needs_review: bool = False) -> dict | None:
    """One label, or None when it is not a value this axis has.

    An unknown value is dropped, not kept as free text. The axes exist so that
    two papers can be compared along them; a label nobody else can have makes
    the axis useless while looking populated.
    """
    if axis not in VOCABULARY:
        return None
    key = str(value or '').strip().lower()
    if key not in VOCABULARY[axis]:
        return None
    return {'label': key, 'confidence': _confidence(confidence),
            'evidence': list(evidence or []), 'needs_review': bool(needs_review)}


def axis_labels(axis: str, values: object, *, needs_review: bool = False) -> list[dict]:
    """Normalise one axis's labels, dropping what does not belong.

    Accepts the shapes a model tends to produce: a list of dicts, a list of
    plain strings, or a single string.
    """
    if values is None:
        return []
    if isinstance(values, (str, dict)):
        values = [values]
    if not isinstance(values, list):
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for entry in values:
        if isinstance(entry, dict):
            item = label(axis, entry.get('label') or entry.get('value'),
                         entry.get('confidence'), evidence=entry.get('evidence'),
                         needs_review=needs_review or bool(entry.get('needs_review')))
        else:
            item = label(axis, entry, None, needs_review=needs_review)
        if item and item['label'] not in seen:
            seen.add(item['label'])
            out.append(item)
        if len(out) >= MAX_LABELS_PER_AXIS:
            break
    return out


def profiles(values: object, *, status: str = PROVISIONAL) -> list[dict]:
    """Normalise the profile list. One main profile, plus any modules."""
    if values is None:
        return []
    if isinstance(values, (str, dict)):
        values = [values]
    if not isinstance(values, list):
        return []
    out: list[dict] = []
    for entry in values:
        if not isinstance(entry, dict):
            entry = {'profile': entry}
        name = str(entry.get('profile') or entry.get('value') or '').strip().lower()
        if name not in PROFILES:
            continue
        modules = [str(m).strip().lower() for m in (entry.get('modules') or [])]
        out.append({'profile': name,
                    'confidence': _confidence(entry.get('confidence')),
                    'status': str(entry.get('status') or status),
                    'modules': [m for m in modules if m in MODULES]})
        break  # one main profile
    # Modules given on their own are kept as a profile-less module list rather
    # than dropped: a paper can be read formally before its type is settled.
    return out


def coverage(evidence: object) -> dict:
    """The v2 coverage object, from the evidence a paper was read with.

    `pages_read` and `total_pages` stay None when unknown. Zero would read as
    "no pages were read", which is a different and often false statement.
    """
    source = evidence if isinstance(evidence, dict) else {}
    legacy = str(source.get('coverage') or '').strip()
    pages = source.get('pages') if isinstance(source.get('pages'), list) else []
    pages_read = len([page for page in pages
                      if isinstance(page, dict) and page.get('text')]) or None
    total = source.get('total_pages')
    if not isinstance(total, int) or isinstance(total, bool) or total < 1:
        total = None
    abstract = str(source.get('abstract') or '').strip()
    return {'metadata': bool(source.get('key') or source.get('title')),
            'abstract': bool(abstract),
            'full_text': legacy == 'fulltext' and bool(pages_read),
            'pages_read': pages_read,
            'total_pages': total}


def from_legacy_kind(kind: object) -> list[dict]:
    """The profile a v1 `kind` maps onto, for records already on disk.

    `unknown` and anything unrecognised produce an empty list with
    ``needs_review``: the old value meant "could not be judged", and inventing
    a profile now would be the same guess it declined to make.
    """
    name = KIND_TO_PROFILE.get(str(kind or '').strip().lower())
    if not name:
        return []
    return [{'profile': name, 'confidence': None, 'status': NEEDS_REVIEW, 'modules': []}]


def status_for(coverage: object) -> str:
    """`confirmed` only when the whole readable text was available.

    A judgement from a title and an abstract is a judgement about a title and
    an abstract. Calling it confirmed would let a provisional label be read as
    the result of reading the paper (proposal §10).
    """
    return CONFIRMED if is_full_coverage(coverage) else PROVISIONAL


def from_answer(answer: object, *, document_id: str = '',
                evidence: object = None) -> dict:
    """A model's answer, normalised into a DocumentProfile.

    Deliberately takes no `kind` and maps nothing from it. Filling a missing
    profile from the old single kind here looked convenient and was wrong: it
    made "the model answered" and "we fell back to the old kind" produce the
    same object, so the caller could not tell which had happened. The caller
    that wants the fallback asks for it explicitly (see
    ``Analyzer.classify``), and marks it.
    """
    answer = answer if isinstance(answer, dict) else {}
    axes = {axis: answer.get(axis) for axis in AXES}
    return build(document_id,
                 axes=axes if any(axes.values()) else None,
                 profile_list=answer.get('research_profiles'),
                 evidence=evidence,
                 status=status_for((evidence or {}).get('coverage')
                                   if isinstance(evidence, dict) else None))


def build(document_id: str, *, kind: object = None, axes: dict | None = None,
          profile_list: object = None, evidence: object = None,
          status: str = PROVISIONAL, warnings: list | None = None) -> dict:
    """Assemble a DocumentProfile.

    Two ways in, and they are not equivalent. A caller with a model answer
    passes `axes` and `profile_list`; a caller reading an old record passes
    `kind` and gets the mapping plus `needs_review`. The `status` field says
    which happened, so a provisional classification is never mistaken for a
    full-text finding.
    """
    axes = axes if isinstance(axes, dict) else {}
    # A migrated record has no axis values at all, and that absence must be
    # visible: an empty list plus needs_review says "not judged", whereas an
    # empty list alone reads as "judged and found to be none of these".
    migrated = bool(kind) and not axes
    result: dict = {'schema_version': '2.0', 'document_id': str(document_id or '')}
    for axis in AXES:
        result[axis] = axis_labels(axis, axes.get(axis), needs_review=migrated)
    result['research_profiles'] = profiles(profile_list, status=status)
    if not result['research_profiles'] and kind:
        result['research_profiles'] = from_legacy_kind(kind)
    result['coverage'] = coverage(evidence)
    result['warnings'] = list(warnings or [])
    if migrated:
        result['warnings'].append('该条目的三轴分类为迁移所得：旧记录只有单一类型，'
                                  '未做三轴判断，需人工确认。')
    result['migrated'] = migrated
    return result


def prompt_lines() -> list[str]:
    """The vocabulary as prompt lines, axis by axis.

    Each axis is introduced by the question it answers, because that question
    is how a person decides which axis a signal belongs to.
    """
    lines: list[str] = []
    for axis in AXES:
        lines.append('%s（%s）：' % (AXIS_LABELS[axis], AXIS_QUESTIONS[axis]))
        lines.append('   ' + ' / '.join('%s = %s' % (key, gloss)
                                        for key, gloss in VOCABULARY[axis].items()))
    lines.append('研究画像（可多选，可加模块）：')
    lines.append('   ' + ' / '.join('%s = %s' % (key, gloss)
                                    for key, gloss in PROFILES.items()))
    lines.append('   模块：' + ' / '.join('%s = %s' % (key, gloss)
                                          for key, gloss in MODULES.items()))
    return lines


def describe(axis: str, value: object) -> str:
    """Chinese name for a label, for display."""
    return VOCABULARY.get(axis, {}).get(str(value or ''), '')


def is_multi_label(profile: dict) -> bool:
    """Whether more than one axis carries more than one label.

    Used by the report to say that a paper is genuinely mixed rather than
    quietly picking one of its faces.
    """
    return sum(1 for axis in AXES
               if len(profile.get(axis) or []) > 1) >= 1


def summary(profile: dict) -> dict:
    """A compact view for the interface: names, not keys."""
    return {
        'genres': [describe('document_genres', item['label'])
                   for item in profile.get('document_genres') or []],
        'operations': [describe('knowledge_operations', item['label'])
                       for item in profile.get('knowledge_operations') or []],
        'regimes': [describe('evidence_regimes', item['label'])
                    for item in profile.get('evidence_regimes') or []],
        'profiles': [PROFILES.get(item['profile'], item['profile'])
                     for item in profile.get('research_profiles') or []],
        'provisional': any(item.get('status') == PROVISIONAL
                           for item in profile.get('research_profiles') or []),
        'needs_review': bool(profile.get('migrated')) or any(
            item.get('needs_review')
            for axis in AXES for item in profile.get(axis) or []),
    }
