"""Detecting prose that collapsed into a production line.

The failure was measured before this module existed: 58 sentences, 32 of them
using one template that a prompt had mandated, four sections of exactly five
sentences, 30 sentences opening with a paper identifier. So the tests are built
from that real shape rather than from invented examples.
"""
import pytest
import inspect

from paper_roulette import prose_variety as pv

#: The measured failure: 32 sentences sharing one two-layer shape.
COLLAPSED = '''201213792 交付的是闭式解，复现只需代入参数；260319940 交付的是建模管线。差别在于前者可重算，后者需重走流程，这意味着两类可复现性不可用同一标准衡量。
241010075 交付的是训练流程，效率由数值表支撑；240601021 交付的是示范性组合。差别在于前者以指标自证，后者以限定自证，这意味着可复现性的含义随交付物分化。
201213792 的边界写在参数条件里；260319940 的边界落在语料上。差别在于前者换参数仍成立，后者须重新校准，这意味着迁移方式不同。
241010075 以基准指标对比同类方法；260319940 以随机基线对比输出信息量。差别在于前者比开销，后者比解释，这意味着效果在不同学科指向不同对象。
201213792 把近似条件写成显式假设；240601021 把有效性前提默认为真。差别在于前者可外部复核，后者需读者重建，这意味着假设的可见性有层级差异。
260319940 用多链共识处理小语料不稳；241010075 用行列更新降低显存。差别在于前者稳解释，后者稳数值，这意味着两者解决的不是同一类不稳定。'''


def report(*texts):
    """A report with one claim per sentence, split across sections."""
    claims = [{'text': text, 'kind': 'inference', 'evidence': []} for text in texts]
    return {'sections': [{'heading': 'H', 'claims': claims}]}


def healthy():
    """Sentences of genuinely varied shape and length."""
    return report(
        '论文以计算情感分析能否增益文学解读为核心问题。',
        '作者承认词表方法覆盖不了文学情感的全部机制，因此把定量结果降为支持性证据，'
        '这一点在方法部分与讨论部分各说了一次，措辞不同。',
        '语料从 Project Gutenberg 取源，用 chapterize 剔除法律文本。',
        '值得注意的是合作安排：领域专家与计算专家在各环节共同参与。',
        '至于情感强度与叙事强度的区分，作者给的例子是《铁路》里的沉默场景，'
        '那一处计算分数很低但叙事重心明显，作者据此说明两者的差别不能被工具替代。',
        '作者没有报告独立的复现结果。',
        '结论部分重申了三个限制。',
    )


COLLAPSED_SENTENCES = [line for line in COLLAPSED.splitlines() if line.strip()]


# --- the failure is caught --------------------------------------------------

def test_the_measured_failure_is_flagged_for_rewrite():
    result = pv.assess(report(*COLLAPSED_SENTENCES))
    assert result['level'] == 'rewrite'
    assert result['score'] >= 3


def test_the_two_layer_share_is_measured():
    share = pv.two_layer_share(COLLAPSED_SENTENCES)
    assert share >= 0.9, share


def test_the_shared_template_is_named():
    found = pv.shared_ngrams(COLLAPSED_SENTENCES)
    assert found
    grams = {row['ngram'] for row in found}
    assert any('差别在于' in gram for gram in grams), grams


def test_repeated_openers_are_detected():
    info = pv.prefix_uniformity(COLLAPSED_SENTENCES)
    assert info['share'] >= 0.3
    assert info['count'] >= 2


def test_uniform_sections_are_detected():
    claims = [{'text': t, 'kind': 'inference', 'evidence': []}
              for t in COLLAPSED_SENTENCES]
    block = {'sections': [{'heading': 'A', 'claims': claims[:2]},
                          {'heading': 'B', 'claims': claims[2:4]},
                          {'heading': 'C', 'claims': claims[4:6]}]}
    assert pv.section_uniformity(block)['uniform'] is True


def test_a_healthy_report_is_not_flagged():
    """A false positive here would spend a rewrite call on good prose."""
    result = pv.assess(healthy())
    assert result['level'] == '', result['findings']
    assert result['score'] == 0


# --- the metrics themselves -------------------------------------------------

def test_length_spread_is_lower_for_uniform_claims():
    uniform = ['一' * 100, '二' * 100, '三' * 100]
    varied = ['短', '二' * 100, '三' * 400]
    assert pv.length_spread(uniform) < pv.length_spread(varied)


def test_connective_counts_report_rates_not_a_blacklist():
    """Every connective is legitimate prose; the rate is the signal."""
    counts = pv.connective_counts(COLLAPSED_SENTENCES)
    assert counts.get('差别在于', 0) >= 5
    # A healthy report may use some of them without being flagged.
    assert pv.connective_counts(pv.sentences_of(healthy()))


def test_latin_text_is_measured_on_words_not_characters():
    """Character n-grams over English mostly measure the alphabet."""
    assert pv.uses_latin('This is a sentence written in English.')
    assert not pv.uses_latin('这是一句中文。')
    grams = pv.units_of('the quick brown fox jumps', 2)
    assert 'the quick' in grams


def test_a_mixed_report_does_not_crash():
    mixed = report('这是中文。', 'This is English.', '混合 mixed 文本。')
    result = pv.assess(mixed)
    assert result['metrics']['sentences'] == 3


def test_an_empty_report_assesses_quietly():
    result = pv.assess({'sections': []})
    assert result['level'] == ''
    assert result['score'] == 0


def test_malformed_input_does_not_raise():
    for value in (None, {}, {'sections': None}, {'sections': [{}]},
                  {'sections': [{'claims': None}]}):
        assert pv.assess(value)['score'] == 0


# --- a borrowed metric that did not survive adaptation ----------------------

def test_cr_pos_is_not_in_the_module():
    """A borrowed metric was removed after three failed adaptations.

    Shaib et al. (EMNLP 2024) measure structural templates by comparing the
    compressed length of POS-tag sequences. Three adaptations to this tool all
    failed: character classes flattened Chinese into one tag; coarse
    clause-length buckets reported 0.81 repetition on varied test prose; fine
    buckets reported 0.03 on a genuinely collapsed report.

    The third attempt is why the metric is gone rather than retuned. Inspecting
    the 32 template sentences directly showed every one has a *distinct*
    clause-length signature — they share a rhetorical move, not a length
    pattern. No bucket size fixes that; the measure and the failure are on
    different levels.
    """
    assert not hasattr(pv, 'cr_pos')
    assert not hasattr(pv, 'CR_POS_ALERT')
    collapsed = ([line for line in COLLAPSED.splitlines() if line.strip()] * 6)[:36]
    result = pv.assess(report(*collapsed))
    assert not any('CR-POS' in finding for finding in result['findings'])


def test_the_signals_that_do_work_catch_the_collapse():
    """The check still fires on the measured failure without that metric."""
    collapsed = ([line for line in COLLAPSED.splitlines() if line.strip()] * 6)[:36]
    result = pv.assess(report(*collapsed))
    assert result['level'] == 'rewrite'
    joined = ' '.join(result['findings'])
    assert '固定文字' in joined or '两层句式' in joined
    assert 'key 开头' in joined


# --- the advice -------------------------------------------------------------

def test_the_advice_says_what_to_do_not_which_words_to_avoid():
    """Telling a model not to use a phrase produces the same prose minus the
    phrase, which is not what is wanted."""
    advice = pv.advice(pv.assess(report(*COLLAPSED_SENTENCES)))
    assert advice
    assert '不要用固定句式' in advice
    # It must protect the content while changing the words.
    assert '不新增论断' in advice
    assert '证据引用' in advice


def test_healthy_prose_gets_no_advice():
    assert pv.advice(pv.assess(healthy())) == ''


# --- the stage is wired in --------------------------------------------------

def test_the_synthesis_runs_the_check_and_records_it():
    import inspect
    from paper_roulette.analysis import Analyzer
    source = inspect.getsource(Analyzer._synthesize)
    assert 'prose_variety.assess' in source
    assert 'prose_variety' in source
    # The verdict travels with the report rather than living only in warnings.
    assert "'prose_variety'" in source


def test_a_rewrite_may_not_change_what_was_found():
    """The guard the rewrite stage must carry."""
    from paper_roulette.analysis import Analyzer
    source = inspect.getsource(Analyzer._smooth_prose)
    # Counts and order are fixed; evidence is carried over by position.
    assert 'len(rows) != len(originals)' in source
    assert 'replacement = dict(claim)' in source
    assert 'rewritten' in source