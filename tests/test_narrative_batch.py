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


def test_the_plan_travels_with_the_batch_report():
    """Without it a reader cannot see why the report is organised as it is."""
    from paper_roulette.analysis import Analyzer
    source = inspect.getsource(Analyzer._synthesize)
    assert "'narrative_plan'" in source
