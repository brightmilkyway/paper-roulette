"""What each step of a paper's argument is doing, in a vocabulary this project owns.

Why this module exists
----------------------

The analysis reconstructs a paper's argument as a handful of steps, and each
step gets a name in the paper's own words ("提出语义对齐与设计者控制两项
设计目标"). Those names are specific to their paper, which is what makes them
good headings and what makes them incomparable across papers: two papers will
never name a step the same way, so nothing can be counted, filtered or
compared over them.

A second, small field fixes that: the step's **role**, drawn from a fixed
vocabulary. The name says what this paper did; the role says what kind of
thing the step is doing in the argument.

This vocabulary is designed here rather than borrowed. It replaced an earlier
attempt that used the role labels of Argumentative Zoning, whose papers are
licensed CC BY-NC-SA 3.0 — a NonCommercial clause, against a repository that
is Apache-2.0. See docs/compliance-remediation.md for the audit and
docs/ADR-019.md for the decision.

How this vocabulary differs from that one
-----------------------------------------

Argumentative Zoning labels *sentences* by **attribution** — whose voice is
speaking (background, someone else's work, our own work, our aim, contrast,
a basis we build on, a pointer to a section). It was designed for
computational-linguistics papers read one sentence at a time.

This tool reads whole papers, in any discipline, and reports on steps rather
than sentences. So the axis here is not attribution but **what the step does
for the argument**: posing the problem, building an answer, testing it, or
closing it down. The four families below are that axis. Nothing here is a
label set, a definition or an annotation guideline taken from that work; the
shared part is only the general idea that spans of a paper can be typed,
which is not something a licence can reserve.

Two consequences worth knowing:

* Attribution is not lost. Whether a claim is the author's, a cited author's
  or the machine's is carried by ``attribution`` and ``epistemic_status`` on
  the argument nodes (docs/schemas/argument-graph-schema.md), which is where
  it belongs: a step of a paper's argument can quote three other people and
  still be one step.
* Steps are not sentences. One step may cover several pages and mix
  functions; the role recorded is the step's dominant function, and the
  vocabulary is deliberately coarse so that two readers marking the same step
  tend to agree.

Adding a role
-------------

Add it to ``STEP_ROLE_FAMILIES`` and give it an entry in ``STEP_ROLE_SPECS``.
A role with no criterion is not yet a role — the criterion is what separates
it from its neighbour in practice, and the neighbouring roles it is confused
with have to be named, because that is the mistake a reader actually makes.
"""
from __future__ import annotations

#: The four families, in the order an argument usually moves through them.
#: Each entry is (family key, Chinese family name, the roles in it).
#: The family is what makes the vocabulary teachable: ten options in one flat
#: list is a menu, four families of two to three is a decision procedure
#: ("which part of the argument is this step doing?").
STEP_ROLE_FAMILIES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ('posing', '立题', ('situating', 'questioning')),
    ('building', '立论', ('conceptualizing', 'theorizing', 'methodizing')),
    ('testing', '检验', ('evidencing', 'interpreting', 'contesting')),
    ('closing', '收束', ('concluding', 'qualifying')),
)

#: Role key -> the Chinese name shown to the reader.
STEP_ROLES: dict[str, str] = {
    'situating': '定位问题',
    'questioning': '提出目标',
    'conceptualizing': '概念化',
    'theorizing': '建构理论',
    'methodizing': '方法化',
    'evidencing': '取证',
    'interpreting': '阐释',
    'contesting': '辩驳',
    'concluding': '收束',
    'qualifying': '限定',
}

#: Role key -> the full specification. ``definition`` says what the step is
#: doing; ``criterion`` is the test a reader applies to decide; ``confused_with``
#: names the role it is actually mistaken for, which is the useful warning.
STEP_ROLE_SPECS: dict[str, dict[str, str]] = {
    'situating': {
        'name': '定位问题',
        'definition': '说明这个问题从哪来：领域现状、已有做法的缺口、或一个值得解释的现象。',
        'criterion': '写的是「为什么要问这个问题」，而不是「我们怎么做」或「我们发现了什么」。',
        'confused_with': '与「提出目标」的区别：定位在铺陈问题与缺口，提出目标把问题收成一个可回答的目标。',
    },
    'questioning': {
        'name': '提出目标',
        'definition': '把问题收成一个明确的研究问题、假设或目标。',
        'criterion': '能指出一句可回答的目标句：它问的是什么、要检验什么。',
        'confused_with': '与「方法化」的区别：两者都可能提到目标，方法化关心的是「怎么答」。',
    },
    'conceptualizing': {
        'name': '概念化',
        'definition': '提出、界定或区分概念与术语，为后面的论证固定含义。',
        'criterion': '出现了对某个术语的定义、区分或重新界定。',
        'confused_with': '与「建构理论」的区别：概念化处理单个概念，建构理论把它们组织成框架或命题。',
    },
    'theorizing': {
        'name': '建构理论',
        'definition': '提出框架、模型、机制解释、命题或类型学。',
        'criterion': '给出了概念之间的关系结构，而不只是罗列概念。',
        'confused_with': '与「概念化」的区别：这里的产出是一套关系，不是一个定义。',
    },
    'methodizing': {
        'name': '方法化',
        'definition': '把问题变成可操作的设计：材料、样本、测量、步骤或分析程序。',
        'criterion': '说明了用什么材料、按什么步骤回答前面的问题。',
        'confused_with': '与「取证」的区别：方法化讲怎么做，取证讲做出来是什么。',
    },
    'evidencing': {
        'name': '取证',
        'definition': '呈现得到的结果：数据、语料发现、史料、观察或文本证据。',
        'criterion': '报告的是材料本身呈现了什么，而不是对它的解释。',
        'confused_with': '与「阐释」的区别：人文与定性研究里两者常相邻，分界是「材料说了什么」与「这意味着什么」。',
    },
    'interpreting': {
        'name': '阐释',
        'definition': '对材料作出解释性判断，给出意义、动机或深层结构。',
        'criterion': '论断超出了材料字面，需要读者的解释才能成立。',
        'confused_with': '与「取证」的区别：把解释当证据陈述，正是要避免的误判。',
    },
    'contesting': {
        'name': '辩驳',
        'definition': '处理反例、异议或竞争性解释：反驳、修正或收窄既有说法。',
        'criterion': '文中出现了与某个既有说法的对立面，并对其作出回应。',
        'confused_with': '与「定位问题」的区别：定位只指出缺口，辩驳要对具体说法给出回应。',
    },
    'concluding': {
        'name': '收束',
        'definition': '给出结论，或声明这篇论文贡献了什么。',
        'criterion': '对整篇论文作答，而不是推进其中一步。',
        'confused_with': '与「限定」的区别：收束讲成立的是什么，限定讲它在什么范围内成立。',
    },
    'qualifying': {
        'name': '限定',
        'definition': '划定适用范围、成立条件、前提或局限。',
        'criterion': '把结论的边界说清楚：在哪种条件下不成立、哪一部分没有处理。',
        'confused_with': '与「收束」的区别：限定不新增结论，只划定它的边界。',
    },
}

#: Family key -> the roles in it.
FAMILY_OF: dict[str, str] = {
    role: family for family, _, roles in STEP_ROLE_FAMILIES for role in roles
}

#: What an unrecognised role becomes. Kept as a value rather than raising:
#: the role is a bonus field, and a step with a bad role is still a step.
UNKNOWN_ROLE = ''


def normalise_role(value: object) -> str:
    """Return a known role key, or ``UNKNOWN_ROLE``.

    The model returns this field as free text, so it arrives with different
    case and stray whitespace, and occasionally as an invented label. An
    invented label is dropped rather than guessed at: the step keeps its own
    name and pages, and the report stays honest about not knowing the role.
    """
    if not isinstance(value, str):
        return UNKNOWN_ROLE
    key = value.strip().lower()
    return key if key in STEP_ROLES else UNKNOWN_ROLE


def prompt_lines() -> list[str]:
    """The vocabulary as prompt lines, family by family.

    The family name is included because it is the decision the model actually
    makes first: a step is doing one of four things, and only then which of
    the two or three roles inside that family.
    """
    lines: list[str] = []
    for family, family_name, roles in STEP_ROLE_FAMILIES:
        lines.append('%s：' % family_name)
        for role in roles:
            spec = STEP_ROLE_SPECS[role]
            lines.append('   %s = %s（%s）' % (role, spec['name'], spec['definition']))
        lines.append('')
    return lines


def role_spec(key: str) -> dict[str, str]:
    """The specification for one role, or an empty dict for an unknown key."""
    return dict(STEP_ROLE_SPECS.get(key) or {})


def describe(key: str) -> str:
    """Chinese name for a role key, for display. Empty for an unknown key."""
    return STEP_ROLES.get(key, '')
