"""Why a field has no value — six answers, because they are six different facts.

The ledger records, for each field of a paper's research portrait, either a
value with a verbatim quote or an explicit emptiness. The emptiness used to
have one name, ``no_evidence``, which merged two facts that a reader has to
be able to tell apart:

* **The author did not report it.** We read the paper; the paper does not say.
  That is a finding about the paper.
* **We did not find it.** We read part of the paper, or the material was thin,
  and the absence says nothing about the paper at all.

Reporting the second as the first is the error this module exists to prevent,
and it is the one an over-eager summary makes: "the paper does not report a
sample size" when the truth is "we only had the abstract".

The vocabulary follows the AGRA proposal's §11.5 and is implemented here:
``present`` / ``not_applicable`` / ``not_reported`` / ``not_found`` /
``source_incomplete`` / ``uncertain``.

Two rules carry the weight:

1. ``not_reported`` requires **full-text coverage**. Without it, the honest
   answer is ``source_incomplete``. The check is enforced in code, not left to
   whoever writes the report.
2. The old three-value vocabulary is still readable. ``grounded`` becomes
   ``present``. ``no_evidence`` cannot be mapped mechanically — it never said
   which of the two facts it meant — so it becomes ``uncertain`` with
   ``needs_review``, which is a visible "we do not know", rather than a guess.
   See docs/schemas/migration-plan.md.
"""
from __future__ import annotations

#: A value was found and is carried by a verbatim quote.
PRESENT = 'present'
#: The question does not apply to this kind of research. A philosophical paper
#: has no sample size; that is not a gap in the paper.
NOT_APPLICABLE = 'not_applicable'
#: The author did not report it. Only honest with full-text coverage.
NOT_REPORTED = 'not_reported'
#: Not found in the material that was read.
NOT_FOUND = 'not_found'
#: The material cannot answer the question at all (abstract or metadata only).
SOURCE_INCOMPLETE = 'source_incomplete'
#: The material is ambiguous, or the old vocabulary did not say which it meant.
UNCERTAIN = 'uncertain'

#: The order matters for display: what we know first, then the reasons we do
#: not, worst case last.
ALL_STATUSES = (PRESENT, NOT_APPLICABLE, NOT_REPORTED, NOT_FOUND,
                SOURCE_INCOMPLETE, UNCERTAIN)

#: Chinese name per status, for the interface and the report.
STATUS_LABELS: dict[str, str] = {
    PRESENT: '有证据',
    NOT_APPLICABLE: '不适用',
    NOT_REPORTED: '作者未报告',
    NOT_FOUND: '已读材料中未找到',
    SOURCE_INCOMPLETE: '材料不足以判断',
    UNCERTAIN: '存疑',
}

#: Coverage values that mean the whole readable text was available.
FULL_COVERAGE = ('fulltext',)

#: The three-value vocabulary this replaces, kept so old data stays readable.
LEGACY_STATUSES = ('grounded', 'uncertain', 'no_evidence')

#: Statuses that mean "we could not answer", as opposed to "the answer is
#: that there is nothing". The distinction drives the wording of a report:
#: the first group is about the tool, the second about the paper.
UNANSWERED = (NOT_FOUND, SOURCE_INCOMPLETE, UNCERTAIN)


def is_full_coverage(coverage: object) -> bool:
    """Whether the material covered the whole readable text.

    Accepts either the legacy string or a v2 coverage object, because both
    kinds of record are in the database at once.
    """
    if isinstance(coverage, dict):
        return bool(coverage.get('full_text'))
    return str(coverage or '').strip() in FULL_COVERAGE


def absence_status(coverage: object, *, applicable: bool = True) -> str:
    """The honest name for "this field has no value", given the coverage.

    This is the one place that decides between ``not_reported`` and the
    reasons it is not that. A caller that wants to say "the author did not
    report this" has to come through here, so the full-text requirement cannot
    be forgotten at a call site.
    """
    if not applicable:
        return NOT_APPLICABLE
    if not is_full_coverage(coverage):
        return SOURCE_INCOMPLETE
    return NOT_REPORTED


def normalise(status: object) -> str:
    """Map any status, old or new, onto the six-value vocabulary."""
    value = str(status or '').strip()
    if value in ALL_STATUSES:
        return value
    if value == 'grounded':
        return PRESENT
    # `no_evidence` never distinguished "the author did not say" from "we did
    # not find it", so it cannot be resolved into one of them.
    if value == 'no_evidence':
        return UNCERTAIN
    return UNCERTAIN


def needs_review(status: object) -> bool:
    """Whether the old vocabulary forced a guess that a reader should check.

    True only for a migrated ``no_evidence``: it is the single case where the
    record genuinely did not say which fact it meant.
    """
    return str(status or '').strip() == 'no_evidence'


def is_grounded(status: object) -> bool:
    """Whether this status means a verified quote is behind the value."""
    return normalise(status) == PRESENT


def describe(status: object) -> str:
    """Chinese label for a status, for display."""
    return STATUS_LABELS.get(normalise(status), STATUS_LABELS[UNCERTAIN])


def count_by_status(fields: dict) -> dict[str, int]:
    """How many fields fell into each status. Used by the report summary."""
    counts = {status: 0 for status in ALL_STATUSES}
    for entry in (fields or {}).values():
        if isinstance(entry, dict):
            counts[normalise(entry.get('status'))] += 1
    return counts
