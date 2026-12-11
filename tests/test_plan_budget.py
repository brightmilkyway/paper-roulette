"""A raised ceiling has to buy more material, or the setting does nothing.

The defect these tests exist for: the request ceiling became configurable while
the planner's payload budget stayed hardcoded at 12,000. On the four-paper
scenario that handed the planner 24 of 110 claims, and the plan it produced
covered 15% of the material — which is why the paragraphs were short. Raising
the setting would have changed nothing.

The general rule, which is what is really being tested: **every budget derived
from the ceiling must move with it.** A configurable ceiling beside a fixed
internal budget is a setting that lies.
"""
import json

from paper_roulette import limits, narrative_prompts as np


def cards(n=4, claims_each=30):
    out = []
    for i in range(n):
        key = 'PAPER%d' % i
        claims = [{'text': '第 %d 篇的第 %d 条论断，内容长到足以占用真实字符位置。' % (i, j),
                   'kind': 'inference', 'evidence': []} for j in range(claims_each)]
        out.append({'source_keys': [key], 'title': '论文 %d' % i, 'kind': 'paper',
                    'sections': [{'heading': 'H', 'claims': claims}],
                    'structure': [], 'argument_graph': {'edges': []}, 'ledger': {}})
    return out


def test_the_default_plan_budget_is_derived_from_the_default_ceiling():
    budget = np._plan_budget(limits.Limits())
    # The whole request must fit: payload + system prompt + task.
    from paper_roulette import analysis
    total = budget + len(analysis._SYSTEM) + len(np.BATCH_PLAN_TASK)
    assert total <= limits.DEFAULTS['input_chars'], (budget, total)
    # And it must be more than the old hardcoded 12,000, or the fix did nothing.
    assert budget > 12_000, budget


def test_raising_the_ceiling_raises_the_plan_budget():
    small = np._plan_budget(limits.Limits(input_chars='16000'))
    large = np._plan_budget(limits.Limits(input_chars='64000'))
    assert large > small


def test_removing_the_ceiling_stops_the_plan_trimming_too():
    """Otherwise the request goes out untrimmed while the payload is still cut
    to a default the user removed — the worst of both."""
    budget = np._plan_budget(limits.Limits(input_chars='0'))
    assert budget >= limits.NO_CEILING


def test_a_raised_ceiling_gives_the_planner_more_claims():
    """The measured case: four papers, 30 claims each, 110 available."""
    payload = cards()
    offered_default = np.plan_data_batch(
        payload, {}, [], {}, budget=np._plan_budget(limits.Limits(input_chars='16000')))
    offered_large = np.plan_data_batch(
        payload, {}, [], {}, budget=np._plan_budget(limits.Limits(input_chars='64000')))
    assert len(offered_large['claims']) > len(offered_default['claims']), (
        len(offered_default['claims']), len(offered_large['claims']))


def test_every_paper_is_still_represented_at_a_raised_ceiling():
    """More room must not reintroduce the card-order bias: the first paper must
    not take the whole increase."""
    payload = cards(n=4, claims_each=30)
    offered = np.plan_data_batch(
        payload, {}, [], {}, budget=np._plan_budget(limits.Limits(input_chars='64000')))
    counts = {}
    for row in offered['claims']:
        counts[row['paper']] = counts.get(row['paper'], 0) + 1
    assert len(counts) == 4, counts
    assert max(counts.values()) - min(counts.values()) <= 1, counts


def test_the_plan_payload_never_exceeds_its_budget_when_it_can_fit():
    """The trim loop must actually land under the budget for a normal payload."""
    payload = cards(n=4, claims_each=12)
    budget = np._plan_budget(limits.Limits())
    offered = np.plan_data_batch(payload, {}, [], {}, budget=budget)
    assert len(json.dumps(offered, ensure_ascii=False)) <= budget


def test_a_single_paper_keeps_all_its_claims_at_the_default():
    """Measured 2026-12-11: a paper produced 28-31 claims averaging 61-67
    characters, so nothing should be dropped."""
    claims = [{'text': '第 %d 条论断，长度接近真实。' % i, 'kind': 'inference',
               'evidence': []} for i in range(31)]
    card = {'title': 'T', 'kind': 'paper', 'coverage': 'fulltext',
            'sections': [{'heading': 'H', 'claims': claims}],
            'structure': [], 'argument_graph': {'edges': []}, 'ledger': {}}
    offered = np.plan_data_single(card, budget=np._plan_budget(limits.Limits()))
    assert len(offered['claims']) == 31


def test_the_single_paper_payload_also_fits_its_budget():
    claims = [{'text': '第 %d 条论断，' % i + '内容' * 200, 'kind': 'inference',
               'evidence': []} for i in range(80)]
    card = {'title': 'T', 'kind': 'paper', 'coverage': 'fulltext',
            'sections': [{'heading': 'H', 'claims': claims}],
            'structure': [], 'argument_graph': {'edges': []}, 'ledger': {}}
    budget = np._plan_budget(limits.Limits(input_chars='16000'))
    offered = np.plan_data_single(card, budget=budget)
    assert len(json.dumps(offered, ensure_ascii=False)) <= budget
