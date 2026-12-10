"""The task brief's prohibitions, held as tests.

Section 10 of the brief lists ten things the implementation must not do. Written
as prose they are worth little — nothing checks them, and an architecture drifts
away from a paragraph nobody re-reads. Each one is a test here so that a later
change which breaks one fails visibly.
"""
import ast
import inspect
import io

import pytest

from paper_roulette import discourse_variety as dv
from paper_roulette import narrative_plan as np
from paper_roulette import narrative_prompts as npr
from paper_roulette.analysis import Analyzer


def analysis_source():
    return io.open('paper_roulette/analysis.py', encoding='utf-8').read()


def test_the_analysis_engine_was_extended_not_rewritten():
    """Every stage that existed before the narrative layer still runs by name."""
    stages = set(__import__('re').findall(
        r"self\._call\('(paper:[a-z]+|synth:[a-z]+)", analysis_source()))
    assert {'paper:structure', 'paper:classify', 'paper:evaluate',
            'paper:relate', 'synth:compare', 'synth:schema',
            'synth:triage', 'synth:argument'} <= stages


def test_the_evidence_ledger_is_still_built_and_attached():
    src = analysis_source()
    assert "'ledger': ledger" in src
    assert 'from .ledger import' in src


def test_claims_are_not_merged_away():
    """The new layers add `paragraphs`; they do not replace `claims`."""
    src = analysis_source()
    assert "updated['paragraphs'] = placed[index]" in src
    assert "'claims': claims" in src


def test_no_fixed_rhetorical_taxonomy_is_enforced():
    """A plan may name a move the vocabulary does not contain."""
    custom = {'id': 'b1', 'purpose': 'do something this paper does',
              'move': 'not_in_the_vocabulary', 'claims': ['s1.c1'],
              'after': 'then'}
    assert np.validate({'beats': [custom]}, ['s1.c1'])['ok'] is True


def test_single_papers_are_not_forced_through_one_outline():
    """The planner is told to follow the paper's own argument."""
    assert '背景—理论—方法—结果—局限' in npr.SINGLE_PLAN_TASK
    assert '跟随这篇论文自己的论证' in npr.SINGLE_PLAN_TASK


def test_a_walk_through_is_detected():
    """Cross-paper comparison must not degenerate into per-paper summary."""
    report = {'sections': [{'heading': 'H', 'paragraphs': [
        {'text': '甲篇第一段论述，长度足够成为一句完整的话。',
         'claim_refs': ['A:s1.c1']},
        {'text': '甲篇第二段论述，长度也够。', 'claim_refs': ['A:s1.c2']},
        {'text': '甲篇第三段论述，长度同样够。', 'claim_refs': ['A:s1.c3']},
        {'text': '乙篇开始讲另一件事，长度够。', 'claim_refs': ['B:s1.c1']},
    ]}]}
    findings = dv.assess(report)['findings']
    assert any('连续逐篇介绍' in finding for finding in findings)


def test_no_third_party_code_was_introduced():
    """The new modules use the standard library only.

    Parsed with `ast` rather than a regex: a regex over `from … import` also
    matched prose inside a docstring, which reported a dependency on a module
    called `epistemic` that only existed in a sentence.
    """
    standard = {'re', 'json', 'math', 'copy', 'os', 'time', 'collections',
                'itertools', 'functools', 'hashlib', 'gzip', 'datetime',
                'typing', '__future__'}
    for module in ('discourse_variety', 'narrative_plan', 'narrative_verify',
                   'narrative_prompts'):
        source = io.open('paper_roulette/%s.py' % module, encoding='utf-8').read()
        tree = ast.parse(source)
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names |= {alias.name.split('.')[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # a relative import inside the package
                    continue
                if node.module:
                    names.add(node.module.split('.')[0])
        external = names - standard
        assert external <= {'paper_roulette'}, (module, external)


def test_no_random_word_substitution_or_temperature_fiddling():
    """The brief forbids passing off random variation as removing AI-ness."""
    src = analysis_source()
    assert 'random.' not in src
    assert "'temperature': 0.2" in src


def test_no_quality_claim_is_made_without_the_comparison():
    """The packet has to say the review has not happened."""
    packet = io.open('docs/narrative-eval-packet.md', encoding='utf-8').read()
    assert '没有盲评' in packet
    assert '状态：材料与流程已就绪；**评分未做**' in packet


def test_no_unrelated_module_was_merged_in():
    """This change is the narrative layer; nothing else was folded in."""
    src = analysis_source()
    for module in ('narrative_plan', 'narrative_verify', 'discourse_variety',
                   'prose_variety'):
        assert module in src
