"""Regressions for the batch narrative path.

Both defects here were found by running the four-paper synthesis, and neither
was visible to a unit test written before it: one was a payload that exceeded a
request ceiling, the other a map that could not be built from the data the
report actually carries.
"""
import inspect
import json

from paper_roulette import narrative_prompts as np


def cards(n=4, claims_each=6):
    """Cards shaped like real batch claims: mostly inferences, no `refs`."""
    out = []
    for i in range(n):
        key = 'PAPER%d' % i
        claims = []
        for j in range(claims_each):
            claims.append({
                'text': '第 %d 篇的第 %d 条论断，内容足够长以便占用真实字符。' % (i, j),
                'kind': 'inference',
                'evidence': [],
            })
        out.append({'source_keys': [key], 'title': '论文 %d' % i,
                    'kind': 'paper', 'sections': [{'heading': 'H', 'claims': claims}],
                    'structure': [], 'argument_graph': {'edges': []}, 'ledger': {}})
    return out


def test_the_batch_plan_payload_fits_the_request_ceiling():
    """Measured 2026-12-09: the payload was 15,725 chars against a 16,000 limit
    shared with the system prompt and the task, so the request was refused and
    the report fell back to the claim list with no plan at all."""
    from paper_roulette.analysis import MAX_INPUT_CHARS
    data = np.plan_data_batch(cards(), {}, [], {})
    size = len(json.dumps(data, ensure_ascii=False))
    assert size + len(np.BATCH_PLAN_TASK) + 600 <= MAX_INPUT_CHARS, size


def test_trimming_keeps_the_decisions_and_shrinks_the_claims():
    """The comparability judgement and conflict verdicts are what the planner
    reasons from, so they survive trimming in full."""
    comparability = {'judged': True, 'comparable': True,
                     'basis': 'x' * 500,
                     'not_comparable': [{'a': 'A', 'b': 'B', 'why': 'y' * 150}]}
    conflicts = {'genuine_disagreement': [{'text': 'z' * 200, 'pairs': []}]}
    data = np.plan_data_batch(cards(), comparability, ['dim'], conflicts)
    assert data['comparability']['judged'] is True
    assert data['comparability']['basis']
    assert data['conflicts']['genuine_disagreement']
    # And the claims were cut down to make room.
    assert len(data['claims']) <= 80


def test_a_claim_home_can_be_built_from_cards_with_no_evidence():
    """Batch claims are mostly inferences with no evidence, so a map rebuilt
    from `evidence[].key` would be nearly empty and every paragraph would be
    dropped. Measured: that is exactly what happened."""
    from paper_roulette.analysis import _claim_home
    sections = [{'heading': 'A', 'claims': [{}, {}]},
                {'heading': 'B', 'claims': [{}]}]
    home = _claim_home(cards(), sections)
    assert 'PAPER0:s1.c1' in home
    assert 'PAPER0:s1.c1' in home and isinstance(home['PAPER0:s1.c1'], int)


def test_paragraphs_attach_using_the_supplied_map():
    from paper_roulette.analysis import _attach_paragraphs_batch
    sections = [{'heading': 'A', 'claims': [{}, {}]},
                {'heading': 'B', 'claims': [{}]}]
    home = {'PAPER0:s1.c1': 0, 'PAPER1:s1.c1': 1}
    paragraphs = [{'text': '讲第一篇的一段论述，长度足够。', 'claim_refs': ['PAPER0:s1.c1']},
                  {'text': '讲第二篇的一段论述，长度也足够。', 'claim_refs': ['PAPER1:s1.c1']}]
    out = _attach_paragraphs_batch(sections, paragraphs, home)
    assert out[0]['paragraphs'][0]['text'].startswith('讲第一篇')
    assert out[1]['paragraphs'][0]['text'].startswith('讲第二篇')


def test_a_paragraph_with_no_resolvable_ref_is_dropped_not_placed():
    from paper_roulette.analysis import _attach_paragraphs_batch
    sections = [{'heading': 'A', 'claims': [{}]}]
    out = _attach_paragraphs_batch(
        sections, [{'text': 'x' * 50, 'claim_refs': ['NOPE:s9.c9']}], {})
    assert 'paragraphs' not in out[0]


def test_the_batch_plan_gets_room_for_a_real_answer():
    """3000 tokens cut the JSON mid-object and the whole plan was refused."""
    from paper_roulette.analysis import Analyzer
    source = inspect.getsource(Analyzer.plan_narrative_batch)
    assert 'max_tokens=5000' in source


def test_every_paper_keeps_its_claims_when_the_budget_binds():
    """Measured 2026-12-10: filling the claim budget card by card gave the first
    two papers 54 of 60 slots and left the third with 6 of its 26 claims. The
    planner then invented a claim id for that paper, and the plan was refused.

    A cross-paper plan needs every paper represented, so the budget is spent in
    turns rather than in card order.
    """
    uneven = cards(n=3, claims_each=30)
    data = np.plan_data_batch(uneven, {}, [], {})
    counts = {}
    for row in data['claims']:
        counts[row['paper']] = counts.get(row['paper'], 0) + 1
    assert len(counts) == 3, counts
    # Even to within one turn each: 60 slots over 3 papers is 20 apiece.
    assert max(counts.values()) - min(counts.values()) <= 1, counts


def test_a_short_paper_does_not_lose_slots_to_a_long_one():
    """The one-sided case: a paper with 2 claims keeps both even next to a paper
    with 40."""
    short = cards(n=1, claims_each=2)
    long = cards(n=1, claims_each=40)
    long[0]['source_keys'] = ['LONGPAPER']
    data = np.plan_data_batch(short + long, {}, [], {})
    by_paper = {}
    for row in data['claims']:
        by_paper[row['paper']] = by_paper.get(row['paper'], 0) + 1
    assert by_paper.get('PAPER0') == 2, by_paper
    assert by_paper.get('LONGPAPER', 0) >= 2, by_paper


def test_uncitable_source_claims_are_not_offered_to_the_batch_planner():
    """A `source` claim with no verified quote cannot be cited — the verifier
    rejects it — so offering it invites a plan that is guaranteed to fail.

    Measured 2026-12-10 on a three-paper synthesis: the planner assigned three
    such claims to one beat, and that was one of the two paragraphs thrown away.
    The single-paper planner already withheld these; the batch planner did not.
    """
    uncitable = [{'text': '作者陈述但引文未通过核验。', 'kind': 'source', 'evidence': []}]
    citable = [{'text': '作者陈述且有已验证引文。', 'kind': 'source',
                'evidence': [{'key': 'A', 'page': 1, 'quote': 'q', 'verified': True}]},
               {'text': '这是推断，无需引文。', 'kind': 'inference', 'evidence': []}]
    cards = [{'source_keys': ['P1'], 'title': 'T', 'kind': 'paper', 'structure': [],
              'argument_graph': {'edges': []}, 'ledger': {},
              'sections': [{'heading': 'H', 'claims': uncitable + citable}]}]
    data = np.plan_data_batch(cards, {}, [], {})
    offered = {row['id'] for row in data['claims']}
    assert 'P1:s1.c1' not in offered, sorted(offered)
    assert 'P1:s1.c2' in offered
    assert 'P1:s1.c3' in offered
    # And the omission is reported, not silent.
    assert data['claims_not_citable'].get('P1') == 1


def test_the_batch_planner_is_told_that_incitable_claims_exist():
    """Withholding them is not enough: the planner must not leave a gap for them."""
    assert 'claims_not_citable' in np.BATCH_PLAN_TASK


def test_the_argument_gets_its_own_sections_named_for_what_it_does():
    """Placing paragraphs into the dimension sections misdescribed them.

    Measured 2026-12-10: `_claim_home` mapped each paper's claims onto the
    dimension sections by `cursor % len(sections)`. `DA2019:s5.c2` — that paper's
    section on Vierthaler's PCA — landed under 「证据缺口与待解问题」, and the
    heading described something the paragraph was not about. A cross-paper
    paragraph cites claims from several papers, so there is no honest answer to
    "which dimension is it in"; the plan already said what each part *does*.
    """
    from paper_roulette.analysis import narrative_sections
    plan = {'beats': [
        {'id': 'b1', 'purpose': '先说明三篇问的不是同一个问题', 'claims': ['P1:s1.c1']},
        {'id': 'b2', 'purpose': '再把这处分歧放在正确层次', 'claims': ['P2:s1.c1']},
    ]}
    cards = [
        {'source_keys': ['P1'], 'sections': [{'heading': 'A', 'claims': [
            {'text': '甲篇的论断。', 'kind': 'inference', 'evidence': []}]}]},
        {'source_keys': ['P2'], 'sections': [{'heading': 'B', 'claims': [
            {'text': '乙篇的论断。', 'kind': 'inference', 'evidence': []}]}]},
    ]
    paragraphs = [
        {'beat': 'b1', 'text': '甲与乙并不回答同一个问题。', 'claim_refs': ['P1:s1.c1']},
        {'beat': 'b2', 'text': '真正的分歧在检验层级上。', 'claim_refs': ['P2:s1.c1']},
    ]
    out = narrative_sections(plan, paragraphs, cards)
    assert [s['heading'] for s in out] == ['先说明三篇问的不是同一个问题',
                                           '再把这处分歧放在正确层次']
    assert out[0]['paragraphs'][0]['text'] == '甲与乙并不回答同一个问题。'
    # The claim travels with its namespaced id, so the reader can expand it.
    assert out[0]['claims'][0]['id'] == 'P1:s1.c1'
    assert out[1]['claims'][0]['text'] == '乙篇的论断。'


def test_a_beat_that_produced_no_paragraph_gets_no_section():
    """An empty heading is a promise the report does not keep."""
    from paper_roulette.analysis import narrative_sections
    plan = {'beats': [{'id': 'b1', 'purpose': '有段落', 'claims': ['P1:s1.c1']},
                      {'id': 'b2', 'purpose': '被核验拒绝了', 'claims': ['P1:s1.c2']}]}
    cards = [{'source_keys': ['P1'], 'sections': [{'heading': 'A', 'claims': [
        {'text': 'x', 'kind': 'inference', 'evidence': []},
        {'text': 'y', 'kind': 'inference', 'evidence': []}]}]}]
    out = narrative_sections(plan, [
        {'beat': 'b1', 'text': '一段。', 'claim_refs': ['P1:s1.c1']}], cards)
    assert [s['heading'] for s in out] == ['有段落']


def test_the_dimension_sections_survive_below_the_argument():
    """The argument leads; the comparisons and quotes stay, or nothing is checkable."""
    from paper_roulette.analysis import _attach_paragraphs_batch
    sections = [{'heading': '某个维度', 'claims': [{'text': '对照论断'}]}]
    plan = {'beats': [{'id': 'b1', 'purpose': '先立问题', 'claims': ['P1:s1.c1']}]}
    cards = [{'source_keys': ['P1'], 'sections': [{'heading': 'A', 'claims': [
        {'text': '甲论断', 'kind': 'inference', 'evidence': []}]}]}]
    out = _attach_paragraphs_batch(
        sections, [{'beat': 'b1', 'text': '论述一段。', 'claim_refs': ['P1:s1.c1']}],
        cards=cards, plan=plan)
    assert out[0]['heading'] == '先立问题'
    assert out[1]['heading'] == '某个维度'


def test_without_a_plan_placement_falls_back_to_the_home_map():
    """An older report, or a caller that did not re-plan, keeps working."""
    from paper_roulette.analysis import _attach_paragraphs_batch
    sections = [{'heading': 'A', 'claims': [{}, {}]}]
    out = _attach_paragraphs_batch(
        sections, [{'text': '一段论述，长度足够。', 'claim_refs': ['s1.c1']}],
        claim_home={'s1.c1': 0})
    assert out[0]['paragraphs'][0]['text'] == '一段论述，长度足够。'


def test_a_heading_is_shortened_at_a_boundary_not_mid_clause():
    """A heading may be shorter than the purpose; it may not be a fragment.

    Measured 2026-12-10: cutting at a character count produced
    「确立报告的问题不是「谁对谁错」，而是三篇各自把「计算能否建立」.
    """
    from paper_roulette.analysis import _beat_heading
    long = ('确立报告的问题不是「谁对谁错」，而是三篇各自把「计算能否建立结论」'
            '落在哪一层命题上')
    heading = _beat_heading(long)
    assert heading == '确立报告的问题不是「谁对谁错」'
    assert len(heading) < len(long)
    # A purpose that already fits is passed through untouched.
    assert _beat_heading('短标题') == '短标题'


def test_the_plan_travels_with_the_batch_report():
    """Without it a reader cannot see why the report is organised as it is."""
    from paper_roulette.analysis import Analyzer
    source = inspect.getsource(Analyzer._synthesize)
    assert "'narrative_plan'" in source
