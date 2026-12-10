"""The second layer: whether the report repeats its *organisation*.

`prose_variety` measures surface repetition and caught the failure it was built
for. This module exists because a report can pass every surface check and still
be a list — measured on the four-paper synthesis, which had varied sentence
lengths, no shared template, no repeated openers, and still walked through the
papers one at a time.
"""
import inspect

from paper_roulette import discourse_variety as dv


def paragraph(text, refs, heading='H', move='', beat=''):
    return {'text': text, 'claim_refs': refs, 'heading': heading,
            'move': move, 'beat': beat}


def report(*paragraphs):
    return {'sections': [{'heading': p['heading'], 'paragraphs': [p]}
                         for p in paragraphs]}


# --- serial treatment -------------------------------------------------------

def test_consecutive_paragraphs_on_one_paper_are_a_walk_through():
    """The "paper A says…, paper B says…" shape with the connective changed."""
    paragraphs = [
        paragraph('甲篇的做法是先建立模型再求解，论证沿推导路径推进。', ['A:s1.c1']),
        paragraph('甲篇还给出了一组数值对照，用来支撑它的解析结果。', ['A:s1.c2']),
        paragraph('甲篇最后交代了近似条件的边界，说明适用范围的限制。', ['A:s1.c3']),
        paragraph('乙篇则从概念区分入手，先界定再论证。', ['B:s1.c1']),
    ]
    runs = dv.serial_runs(paragraphs)
    assert len(runs) == 1
    assert runs[0]['paper'] == 'A'
    assert runs[0]['length'] == 3


def test_two_paragraphs_on_one_paper_is_not_a_walk_through():
    """A paragraph may need a second pass; that is not serial treatment."""
    paragraphs = [
        paragraph('甲篇先建立模型，这是它的起点。', ['A:s1.c1']),
        paragraph('甲篇随后求解，得到闭式表达。', ['A:s1.c2']),
        paragraph('乙篇从概念入手，路径不同。', ['B:s1.c1']),
        paragraph('丙篇做的是测量，又是另一种。', ['C:s1.c1']),
    ]
    assert dv.serial_runs(paragraphs) == []


def test_a_paragraph_spanning_papers_is_comparing_not_presenting():
    """This is the distinction the whole check rests on."""
    paragraphs = [
        paragraph('甲篇与乙篇在证据单位上不同：一个用解析式，一个用基准。',
                  ['A:s1.c1', 'B:s1.c1']),
        paragraph('甲篇与丙篇都关心边界，但边界的性质不一样。',
                  ['A:s1.c2', 'C:s1.c1']),
        paragraph('乙篇与丙篇的方法不可互相搬运，理由在测量对象。',
                  ['B:s1.c2', 'C:s1.c2']),
        paragraph('综合来看，四篇在「什么算证据」上分岔。', ['A:s1.c1', 'B:s1.c1']),
    ]
    assert dv.serial_runs(paragraphs) == []


def test_single_paper_refs_do_not_look_like_serial_treatment():
    """A single-paper report has one paper, so every paragraph mentions it.

    Treated as serial, every single-paper report would be flagged, which would
    make the check useless where most reports come from.
    """
    paragraphs = [paragraph('第 %d 段讲论文的一个方面。' % i, ['s1.c%d' % i])
                  for i in range(1, 6)]
    assert dv.serial_runs(paragraphs) == []


# --- repeated moves ---------------------------------------------------------

def test_consecutive_paragraphs_doing_the_same_job_are_flagged():
    paragraphs = [
        paragraph('一', ['A:s1.c1'], move='evidence'),
        paragraph('二', ['A:s1.c2'], move='evidence'),
        paragraph('三', ['B:s1.c1'], move='evidence'),
        paragraph('四', ['B:s1.c2'], move='contrast'),
    ]
    runs = dv.repeated_moves(paragraphs)
    assert len(runs) == 1
    assert runs[0]['move'] == 'evidence'
    assert runs[0]['length'] == 3


def test_the_move_can_be_read_from_the_plan():
    """A report written against a plan carries the move in the plan, not the text."""
    paragraphs = [paragraph('一', ['A:s1.c1'], beat='b1'),
                  paragraph('二', ['A:s1.c2'], beat='b2'),
                  paragraph('三', ['B:s1.c1'], beat='b3'),
                  paragraph('四', ['B:s1.c2'], beat='b4')]
    plan = {'beats': [{'id': 'b1', 'move': 'frame'}, {'id': 'b2', 'move': 'frame'},
                      {'id': 'b3', 'move': 'frame'}, {'id': 'b4', 'move': 'contrast'}]}
    runs = dv.repeated_moves(paragraphs, plan)
    assert runs and runs[0]['move'] == 'frame'


def test_no_moves_available_means_no_finding():
    """Without a plan the check has less to go on, and says nothing rather than guessing."""
    paragraphs = [paragraph('第 %d 段。' % i, ['A:s1.c%d' % i]) for i in range(1, 5)]
    assert dv.repeated_moves(paragraphs) == []


# --- restatement ------------------------------------------------------------

def test_the_same_conclusion_twice_is_flagged():
    same = ('这四篇论文并不回答同一个问题，它们各自处理的证据单位不同，'
            '因此把它们并置比较时，能比的只有方法论层面的交付形态。')
    paragraphs = [
        paragraph(same, ['A:s1.c1']),
        paragraph('中间插一段别的内容，讲的是方法细节，与前后的判断无关。',
                  ['B:s1.c1']),
        paragraph(same, ['C:s1.c1']),
    ]
    found = dv.restatements(paragraphs)
    assert found
    assert found[0]['overlap'] >= dv.RESTATE_OVERLAP


def test_different_conclusions_are_not_restatements():
    paragraphs = [
        paragraph('甲篇的结论落在解析式上，边界由参数区间声明。', ['A:s1.c1']),
        paragraph('乙篇的结论落在基准指标上，边界由评测设置声明。', ['B:s1.c1']),
        paragraph('丙篇的结论落在解释上，边界由语料与译本声明。', ['C:s1.c1']),
    ]
    assert dv.restatements(paragraphs) == []


# --- reporting, not scoring -------------------------------------------------

def test_the_assessment_reports_findings_and_no_score():
    """A structural finding is a prompt to look, not a verdict.

    The project has already made the mistake of treating a detector's count as a
    quality score once, with CR-POS. This asserts the shape does not invite it
    again.
    """
    paragraphs = [paragraph('第 %d 段只讲甲篇。' % i, ['A:s1.c%d' % i])
                  for i in range(1, 5)]
    result = dv.assess(report(*paragraphs))
    assert 'findings' in result and 'metrics' in result
    assert 'score' not in result and 'level' not in result
    assert result['findings']


def test_a_report_with_no_findings_reports_nothing():
    paragraphs = [
        paragraph('甲篇与乙篇在证据单位上不同，一个用解析式一个用基准。',
                  ['A:s1.c1', 'B:s1.c1'], move='contrast'),
        paragraph('丙篇与丁篇的差别在语料规模，不在方法。',
                  ['C:s1.c1', 'D:s1.c1'], move='contrast'),
        paragraph('合起来看，四篇的分岔在「什么算证据」这一层。',
                  ['A:s1.c1', 'C:s1.c1'], move='synthesise'),
    ]
    result = dv.assess(report(*paragraphs))
    assert result['findings'] == []


def test_the_advice_says_replan_not_rewrite():
    """Rewording a walk-through produces a walk-through in better sentences.

    That is what the first attempt at this project actually did.
    """
    paragraphs = [paragraph('第 %d 段只讲甲篇。' % i, ['A:s1.c%d' % i])
                  for i in range(1, 5)]
    advice = dv.advice(dv.assess(report(*paragraphs)))
    assert '重新规划' in advice
    assert '不是改写句子' in advice


def test_no_findings_means_no_advice():
    assert dv.advice({'findings': []}) == ''
    assert dv.advice({}) == ''


def test_malformed_input_does_not_raise():
    for value in (None, {}, {'sections': None}, {'sections': [{}]},
                  {'sections': [{'paragraphs': None}]}):
        assert dv.assess(value)['findings'] == []


# --- wired into the batch path ----------------------------------------------

def test_the_batch_path_runs_the_second_layer():
    """Detection lives in the narrative method, which may also act on it.

    The caller used to detect as well, which meant two runs could disagree and
    the caller's had no access to whether a re-plan had happened. The assessment
    is made once, where the decision to re-plan is also made.
    """
    from paper_roulette.analysis import Analyzer
    narrative = inspect.getsource(Analyzer._narrative_for_batch)
    assert 'discourse_variety.assess' in narrative
    # It acts on the finding, not just reports it.
    assert 'replan_narrative_batch' in narrative
    # And the report still surfaces the finding and the advice.
    caller = inspect.getsource(Analyzer._synthesize)
    assert "narrative.get('discourse')" in caller
    assert 'discourse_variety.advice' in caller


def test_a_replan_is_only_kept_if_it_actually_helps():
    """A second draft with the same shape is not an improvement."""
    from paper_roulette.analysis import Analyzer
    source = inspect.getsource(Analyzer._narrative_for_batch)
    assert "len(retry_discourse['findings']) < len(discourse['findings'])" in source
