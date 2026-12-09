"""How one claim bears on another, and what a disagreement is about.

Two vocabularies, kept apart because they answer different questions and mixing
them was the mistake the design documents warn about:

* **Relations** say how one node bears on another: this claim supports that
  one, this one qualifies it, this one rebuts it. A relation has two ends.
* **Verdicts** say what a *comparison* between two papers amounts to —
  genuine disagreement, different perspectives, complementary, not comparable,
  insufficient evidence, undetermined. A verdict is not a relation: it governs
  whether a contrast enters the conclusions at all.

The reason `not_comparable` is a verdict and not a relation is in
docs/schemas/cross-paper-relations.md §2, and the short form is that it has no
two ends. The case where two papers cannot be compared is usually the case
where no alignment can be found — writing it as an edge would mean inventing a
`from` and a `to` for an alignment that does not exist.

Disagreement *types* sit on a third axis: they say what a disagreement is about
(empirical, conceptual, interpretive, normative, explanatory, methodological,
historiographical) rather than what the verdict is. A pair can have a type and
a verdict at once, and some combinations are impossible — there is no
disagreement about nothing.

Everything here is this project's own vocabulary; see
docs/compliance-remediation.md.
"""
from __future__ import annotations

#: Relation key -> name and the operational test. The test is written so two
#: readers marking the same pair tend to agree, and so the near neighbours are
#: told apart by the test rather than by taste.
RELATIONS: dict[str, dict[str, str]] = {
    'supports': {
        'name': '支持',
        'criterion': '去掉它，被支持的那条论断的可信度会下降。',
    },
    'challenges': {
        'name': '挑战',
        'criterion': '指出对方的一处弱点，但不主张对方不成立。判不出强度时选它。',
    },
    'rebuts': {
        'name': '反驳',
        'criterion': '主张对方不成立或不可接受。比挑战强：它给出的是否定的结论。',
    },
    'qualifies': {
        'name': '限定',
        'criterion': '接受对方，同时缩小其适用范围或加上条件。',
    },
    'defines': {
        'name': '定义',
        'criterion': '一端给出术语的含义，另一端使用该术语。',
    },
    'interprets': {
        'name': '阐释',
        'criterion': '对同一材料给出一个解释性判断。与「支持」之别：这里增加的是读法，不是理由。',
    },
    'derives_from': {
        'name': '推导自',
        'criterion': '一端是从另一端推出的结果，另一端是前提。',
    },
    'instantiates': {
        'name': '具体体现',
        'criterion': '一端是另一端的案例、实现或语料。',
    },
    'responds_to': {
        'name': '回应',
        'criterion': '一端针对另一端提出的问题作答或商榷。',
    },
    'extends': {
        'name': '扩展',
        'criterion': '在对方的框架内增加对象、范围或情形，不改动框架本身。',
    },
    'refines': {
        'name': '修正',
        'criterion': '改对方的操作化、测量或机制细节，对方的框架保留。',
    },
    'reinterprets': {
        'name': '重新阐释',
        'criterion': '用新材料或新视角，对对方处理过的对象给出不同解释。',
    },
    'reframes': {
        'name': '重新界定',
        'criterion': '改变对方所处的问题框架或范畴划分。',
    },
    'synthesizes': {
        'name': '综合',
        'criterion': '把若干条论断合并为一个更高层的论断。',
    },
    'complements': {
        'name': '互补',
        'criterion': '两端各覆盖对方没有的部分，方向上不对立。',
    },
    'analogizes': {
        'name': '类比迁移',
        'criterion': '把一端的结构或机制从原领域搬到另一领域，迁移本身是主张。',
    },
}

#: The four that all describe "changing what the other one said", told apart
#: only by the layer of the change. Kept named so a prompt can require that at
#: most one of them holds for a given pair.
REVISION_RELATIONS: tuple[str, ...] = ('extends', 'refines', 'reinterprets', 'reframes')

#: Types of disagreement: what the papers are disagreeing *about*.
DISAGREEMENT_TYPES: dict[str, dict[str, str]] = {
    'empirical': {
        'name': '实证分歧',
        'definition': '对同一研究问题、同一被测构念，结果方向不同或互斥。',
        'nearest_neighbour': '与阐释分歧之别在争的对象：这里争的是数据方向，不是同一批数据的读法。',
    },
    'conceptual': {
        'name': '概念分歧',
        'definition': '同一术语被赋予不同定义，或对某概念是否成立判断不同。',
        'nearest_neighbour': '与「不可比」之别在后果：定义不同但仍能对齐比较对象时才算分歧。',
    },
    'interpretive': {
        'name': '阐释分歧',
        'definition': '面对同一材料，双方给出不同且不能同时成立的解释。',
        'nearest_neighbour': '与方法论分歧之别在层次：这里争的是材料说了什么，不是材料怎么取得。',
    },
    'normative': {
        'name': '规范分歧',
        'definition': '对「应当如何」的立场不同，经验证据无法单独裁决。',
        'nearest_neighbour': '与实证分歧之别在可裁决性：后者可由数据裁决。',
    },
    'explanatory': {
        'name': '解释竞争',
        'definition': '对同一现象给出两个竞争机制，双方共享同一批证据。',
        'nearest_neighbour': '与阐释分歧之别在对象：这里争的是因果机制。',
    },
    'methodological': {
        'name': '方法论分歧',
        'definition': '对同一问题该用什么方法、如何操作化、按什么证据标准有不同主张。',
        'nearest_neighbour': '与实证分歧之别在层次：这里争的是方法是否恰当，不是结果。',
    },
    'historiographical': {
        'name': '史学分歧',
        'definition': '对史料取舍、来源可信度或历史因果给出不同重建。',
        'nearest_neighbour': '与阐释分歧之别在对象：这里的对象是历史过程与史料评价。',
    },
}

#: Verdicts about a comparison. Not relations: a verdict decides whether a
#: contrast enters the report at all.
VERDICTS: dict[str, dict[str, str]] = {
    'genuine_disagreement': {
        'name': '真实分歧',
        'meaning': '双方在同一对象上给出不能同时成立的判断。',
    },
    'different_perspectives': {
        'name': '视角不同',
        'meaning': '看的是同一对象的两个侧面，各自成立。',
    },
    'complementary': {
        'name': '互补',
        'meaning': '各覆盖对方没有的部分，方向不对立。',
    },
    'not_comparable': {
        'name': '不可比',
        'meaning': '对象、尺度或概念对不齐，比较本身不成立。',
    },
    'insufficient_evidence': {
        'name': '证据不足以判定',
        'meaning': '现有材料不足以判断是哪一种。',
    },
    'undetermined': {
        'name': '暂时无法判断',
        'meaning': '材料够，但本次裁决没有得出结论；与证据不足不同。',
    },
}

#: What the existing implementation called these, so old reports stay
#: readable. `scale_mismatch` and `concept_mismatch` both mean "cannot be
#: compared", which is now one verdict with a reason; they are kept as the
#: reason value.
LEGACY_VERDICT_MAP: dict[str, str] = {
    'real_conflict': 'genuine_disagreement',
    'complementary': 'complementary',
    'insufficient_evidence': 'insufficient_evidence',
    'scale_mismatch': 'not_comparable',
    'concept_mismatch': 'not_comparable',
}

#: The reason a pair was judged not comparable. The old labels survive here
#: rather than as verdicts, because they say *why* rather than *what*.
NOT_COMPARABLE_REASONS: dict[str, str] = {
    'scale_mismatch': '尺度或对象不同，不可互证',
    'concept_mismatch': '同一术语不同定义，不可直接对比',
    'other': '其他不可比的原因',
}

#: Verdicts that do not assert a disagreement, so they may not carry a
#: disagreement type. "A disagreement about nothing" is not a thing.
_VERDICTS_WITHOUT_TYPE = ('complementary', 'not_comparable', 'different_perspectives')

#: Types that no verdict of `complementary` can carry, because complementary
#: findings are by definition not a disagreement.
_INCOMPATIBLE: tuple[tuple[str, str], ...] = (
    ('complementary', 'empirical'),
    ('complementary', 'interpretive'),
    ('complementary', 'explanatory'),
    ('complementary', 'historiographical'),
    ('different_perspectives', 'empirical'),
    ('not_comparable', '*'),
    ('insufficient_evidence', '*'),
    ('undetermined', '*'),
)


def relation(key: object) -> dict:
    """A relation's specification, or an empty dict for an unknown key."""
    return dict(RELATIONS.get(str(key or '')) or {})


def disagreement_type(key: object) -> dict:
    """A disagreement type's specification, or an empty dict."""
    return dict(DISAGREEMENT_TYPES.get(str(key or '')) or {})


def verdict(key: object) -> str:
    """Normalise a verdict, including the labels the old code used.

    An unrecognised value becomes `undetermined` rather than a disagreement:
    a typo must not invent a controversy, and `undetermined` is exactly the
    state for "no conclusion was reached".
    """
    name = str(key or '').strip().lower()
    if name in VERDICTS:
        return name
    return LEGACY_VERDICT_MAP.get(name, 'undetermined')


def is_legacy(key: object) -> bool:
    """Whether this value came from the old vocabulary."""
    name = str(key or '').strip().lower()
    return name in LEGACY_VERDICT_MAP and name not in VERDICTS


def not_comparable_reason(key: object) -> str:
    """Why a pair was judged not comparable, or an empty string."""
    name = str(key or '').strip().lower()
    return NOT_COMPARABLE_REASONS.get(name, '')


def combination_is_possible(verdict_key: object, type_key: object) -> bool:
    """Whether a verdict and a disagreement type can hold together.

    Enforced rather than assumed, because the impossible combinations are the
    ones that read as findings: a pair marked `complementary` and also
    `empirical disagreement` says two opposite things, and the reader has no
    way to tell which the tool meant.
    """
    name = verdict(verdict_key)
    kind = str(type_key or '').strip().lower()
    if not kind:
        return True
    if kind not in DISAGREEMENT_TYPES:
        return False
    for bad_verdict, bad_type in _INCOMPATIBLE:
        if name != bad_verdict:
            continue
        if bad_type == '*' or bad_type == kind:
            return False
    return True


def readable_reason(value: object) -> str:
    """A reason as prose.

    A legacy code (`concept_mismatch`) is a key, not a sentence. Passing it
    through untranslated puts a token where the reader expects an explanation,
    which is how the old vocabulary leaked into reports.
    """
    text = str(value or '').strip()
    return NOT_COMPARABLE_REASONS.get(text.lower(), text)


def check_pair(verdict_key: object, type_key: object, reason: object = '') -> dict:
    """Normalise one cross-paper verdict, with its reason and type.

    Returns ``{'verdict', 'type', 'reason', 'legacy', 'problem'}``. A
    `problem` is set when the combination cannot hold; the caller decides
    whether to drop the type or the contrast, and either way the reader is
    told, because silently keeping one half would present the contradiction as
    a result.
    """
    name = verdict(verdict_key)
    kind = str(type_key or '').strip().lower()
    problem = ''
    if kind and not combination_is_possible(name, kind):
        problem = ('裁决「%s」与分歧类型「%s」不能同时成立，已去掉分歧类型。'
                   % (VERDICTS[name]['name'],
                      DISAGREEMENT_TYPES.get(kind, {}).get('name', kind)))
        kind = ''
    if name in _VERDICTS_WITHOUT_TYPE and kind:
        problem = problem or '该裁决不主张分歧，已去掉分歧类型。'
        kind = ''
    return {'verdict': name,
            'type': kind,
            # A legacy code like `concept_mismatch` is a key, not prose. It is
            # translated so the reader sees why rather than a token.
            'reason': readable_reason(reason or (not_comparable_reason(verdict_key)
                                                 if name == 'not_comparable' else ''))[:400],
            'legacy': is_legacy(verdict_key),
            'problem': problem}


def prompt_lines() -> list[str]:
    """The verdict vocabulary and the type vocabulary, for a prompt.

    Both are listed with the rule that joins them, because a model that is
    given the two lists separately will pair them wrongly.
    """
    lines = ['比较的裁决（每条对照必须给一个）：']
    for key, spec in VERDICTS.items():
        lines.append('   %s = %s（%s）' % (key, spec['name'], spec['meaning']))
    lines.append('分歧类型（只在裁决为真实分歧时给，可留空）：')
    for key, spec in DISAGREEMENT_TYPES.items():
        lines.append('   %s = %s：%s' % (key, spec['name'], spec['definition']))
    lines.append('   「不可比」「证据不足」「暂时无法判断」「互补」「视角不同」这五种裁决'
                 '**不得**带分歧类型：它们本来就不主张存在分歧。')
    lines.append('   与「不可比」不同，「证据不足」是说材料不够，「暂时无法判断」是说材料够'
                 '但本次没有得出结论——不要混用。')
    return lines
