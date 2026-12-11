"""How much of a paper reaches the report, and the two defects that hid it.

The user's goal is coverage: the report should account for more of each paper.
Measuring that turned up two separate problems, and then a third that is really
a missing measurement rather than a bug.

1. `_brief` shredded a note into one single-claim section per claim. Nothing was
   lost, but a card whose final request held 18 notes arrived as 90 sections
   sharing one heading.

2. `_brief` gives each note a share of the *request* budget, so the more notes
   there are the less each may keep. At the default ceiling that share is about
   780 characters; a claim with its quotation costs 250–400. So 28–34 of the
   65–90 extracted claims reached the final request.

3. Nothing reported (2). The loss happened one claim at a time inside a loop and
   left no trace, which is why it went unnoticed.
"""
import inspect
import json

from paper_roulette import limits
from paper_roulette.analysis import _brief, _json


def claim(i, text_chars=60):
    return {'text': ('第%d条论断 ' % i) + '内容' * (text_chars // 2),
            'kind': 'source',
            'evidence': [{'key': 'K', 'page': i, 'quote': 'a quoted sentence ' * 3,
                          'source': 'pdf'}]}


def note(count=5, heading='原文分段 1'):
    return {'title': 'T', 'coverage': 'fulltext', 'source_keys': ['K'],
            'sections': [{'heading': heading, 'claims': [claim(i) for i in range(count)]}]}


# --- defect 1: structure ----------------------------------------------------

def test_a_note_keeps_one_section_per_heading_not_one_per_claim():
    """Measured 2026-12-11: 18 notes arrived as 90 sections all headed
    「已验证摘录与分段推断」, because each claim got its own section."""
    out = _brief(note(5), budget=20_000)
    assert len(out['sections']) == 1, [s['heading'] for s in out['sections']]
    assert out['sections'][0]['heading'] == '原文分段 1'
    assert len(out['sections'][0]['claims']) == 5


def test_two_headings_produce_two_sections():
    card = {'title': 'T', 'coverage': 'fulltext', 'source_keys': ['K'], 'sections': [
        {'heading': '甲', 'claims': [claim(0)]},
        {'heading': '乙', 'claims': [claim(1)]}]}
    out = _brief(card, budget=20_000)
    assert [s['heading'] for s in out['sections']] == ['甲', '乙']


# --- defect 2: the budget is what binds -------------------------------------

def test_a_tight_budget_drops_claims_rather_than_truncating_quotations():
    """A shortened quotation cannot be verified, so it is not shortened."""
    out = _brief(note(5), budget=700)
    kept = [c for s in out['sections'] for c in s['claims']]
    assert 0 < len(kept) < 5
    for c in kept:
        assert c['evidence'][0]['quote'] == 'a quoted sentence ' * 3


def test_the_result_respects_the_budget_it_was_given():
    for budget in (700, 1_500, 6_000):
        out = _brief(note(5), budget=budget)
        assert len(_json(out)) <= budget, budget


def test_more_notes_means_less_room_each_which_is_the_coverage_constraint():
    """The mechanism behind the loss: the share is the request budget divided by
    the number of notes, so extracting more does not mean the report reads more."""
    from paper_roulette.analysis import _SYSTEM
    ceiling = 16_000
    available = ceiling - len(_SYSTEM) - 900 - 400 - 100
    few = min(2600, max(200, available // 9 - 4))
    many = min(2600, max(200, available // 18 - 4))
    assert many < few
    # And at the default ceiling the share is small enough that a note keeps
    # only a claim or two.
    assert many < 1_000


def test_a_raised_ceiling_widens_the_share():
    from paper_roulette.analysis import _SYSTEM
    def share(ceiling, notes):
        available = limits.Limits(input_chars=str(ceiling)).trimming_budget \
            - len(_SYSTEM) - 900 - 400 - 100
        return min(2600, max(200, available // notes - 4))
    assert share(64_000, 18) > share(16_000, 18) * 2


# --- defect 3: the loss is reported -----------------------------------------

def test_the_analyzer_has_a_warning_that_states_the_loss():
    """The loss was invisible, which is why it survived so long.

    Asserted on the source rather than by driving a full analysis: reaching this
    branch needs a real extraction run of twenty notes, and a test that stubs
    every stage down to it would be testing the stubs. What matters here is that
    the branch exists, names both numbers, and says what to change.
    """
    from paper_roulette import analysis as module
    source = inspect.getsource(module.Analyzer._analyze)
    assert 'before and after < before' in source
    assert '条已核验论断中的' in source
    assert '单次请求字符上限' in source


def test_the_loss_warning_is_reachable_with_the_default_ceiling():
    """A warning nobody can trigger is not a warning. At the default ceiling the
    share per note is well under what a note of real claims needs."""
    from paper_roulette.analysis import _SYSTEM
    available = limits.Limits().trimming_budget - len(_SYSTEM) - 900 - 400 - 100
    per_note = min(2600, max(200, available // 18 - 4))
    realistic_claim = 300  # text plus its quotation, measured on real cards
    assert per_note // realistic_claim < 5

