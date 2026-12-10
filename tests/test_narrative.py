"""The narrative layer: planning, writing, and checking the prose.

The unit under test is not "does the model write well" — that is a question for
a reader. What is tested here is the machinery that decides what the report is
allowed to say: a plan may not invent claims, prose may not outrun its evidence,
and when a paragraph fails it is dropped rather than kept.

The failure this layer exists for was measured before it was built: 58 claims
in a cross-paper report, 32 of them using one sentence template, four sections
of exactly five. The reports were accurate and unreadable, because nothing had
decided what the report was arguing.
"""
import inspect

import pytest

from paper_roulette import narrative_plan as np
from paper_roulette import narrative_verify as nv


def claim(kind='source', text='The authors report a finding.', verified=True):
    return {'text': text, 'kind': kind,
            'evidence': [{'key': 'A', 'page': 1, 'quote': 'q', 'verified': verified}]}


def card_with(*claims):
    """A report with one section holding the given claims."""
    return {'title': 'T', 'sections': [{'heading': 'H', 'claims': list(claims)}]}


def plan_with(*beats):
    plan = np.empty_plan()
    plan['beats'] = list(beats)
    return plan


def beat(beat_id='b1', purpose='say something', claims=('s1.c1',), after='then'):
    return {'id': beat_id, 'purpose': purpose, 'move': 'frame',
            'claims': list(claims), 'after': after, 'ends_with': 'next'}


# --- the plan ---------------------------------------------------------------

def test_an_empty_plan_has_every_field_so_callers_need_no_special_case():
    plan = np.empty_plan()
    for key in ('schema_version', 'mode', 'central_question', 'thesis',
                'discourse_mode', 'beats', 'uncertainties', 'limitations',
                'warnings'):
        assert key in plan


def test_a_plan_without_beats_is_refused():
    result = np.validate(np.empty_plan(), [])
    assert result['ok'] is False
    assert '没有任何论述单元' in result['problems'][0]


def test_a_beat_without_a_purpose_is_a_heading_not_a_paragraph():
    result = np.validate(plan_with(beat(purpose='')), ['s1.c1'])
    assert result['ok'] is False
    assert any('没有说明这一段要完成什么论述任务' in p for p in result['problems'])


def test_a_plan_may_not_invent_a_claim():
    """The planner reads material; it does not produce analysis."""
    result = np.validate(plan_with(beat(claims=('s1.c9',))), ['s1.c1', 's1.c2'])
    assert result['ok'] is False
    assert any('不存在的论断' in p for p in result['problems'])


def test_a_valid_plan_passes():
    result = np.validate(plan_with(beat()), ['s1.c1'])
    assert result['ok'] is True
    assert not result['problems']


def test_duplicate_beat_ids_are_refused():
    result = np.validate(plan_with(beat('b1'), beat('b1')), ['s1.c1'])
    assert result['ok'] is False
    assert any('重复' in p for p in result['problems'])


def test_a_long_plan_is_warned_about_not_blocked():
    """Ten-plus beats usually means a template, but it is not always wrong."""
    beats = [beat('b%d' % i, claims=('s1.c1',), after='then') for i in range(12)]
    result = np.validate(plan_with(*beats), ['s1.c1'])
    assert result['ok'] is True
    assert any('套模板' in w for w in result['warnings'])


def test_a_plan_that_never_advances_is_warned_about():
    beats = [beat('b%d' % i, claims=('s1.c1',), after='then') for i in range(5)]
    result = np.validate(plan_with(*beats), ['s1.c1'])
    assert any('并列罗列' in w for w in result['warnings'])


def test_a_plan_may_name_its_own_move():
    """No fixed taxonomy: the failure being fixed is material forced into one."""
    custom = beat()
    custom['move'] = 'something_this_paper_does'
    result = np.validate(plan_with(custom), ['s1.c1'])
    assert result['ok'] is True


def test_the_prompt_carries_what_each_profile_is_not_only_what_it_is():
    from paper_roulette.analysis import CLASSIFY_TASK
    assert '是什么' in CLASSIFY_TASK and '不是什么' in CLASSIFY_TASK


# --- salvaging a broken plan ------------------------------------------------
#
# Measured 2026-12-10: on a three-paper synthesis one beat cited a claim id that
# did not exist. The whole plan was discarded and a report with a workable plan
# for six of its seven beats was published as a flat claim list — the exact
# outcome the narrative layer exists to prevent. Validation still reports the
# plan as unusable; the response to that is now to repair it, not to drop it.

def test_one_bad_reference_does_not_cost_the_whole_plan():
    good = beat('b1', claims=('s1.c1',))
    bad = beat('b2', claims=('s1.c9',))
    result = np.salvage(plan_with(good, bad), ['s1.c1', 's1.c2'])
    assert [b['id'] for b in result['beats']] == ['b1']
    assert any('无法使用' in w for w in result['warnings'])


def test_salvage_keeps_the_good_references_of_a_partly_bad_beat():
    """A beat citing one real and one invented claim keeps the real one.

    Dropping the beat outright would discard prose that is grounded.
    """
    partial = beat('b1', claims=('s1.c1', 's1.c9'))
    result = np.salvage(plan_with(partial), ['s1.c1'])
    assert [b['id'] for b in result['beats']] == ['b1']
    assert result['beats'][0]['claims'] == ['s1.c1']


def test_salvage_drops_a_beat_that_has_nothing_left():
    result = np.salvage(plan_with(beat('b1', claims=('s1.c9',))), ['s1.c1'])
    assert result['beats'] == []


def test_a_beat_without_a_purpose_is_dropped_even_if_it_has_claims():
    result = np.salvage(plan_with(beat('b1', purpose='')), ['s1.c1'])
    assert result['beats'] == []


def test_duplicate_ids_are_renamed_rather_than_dropped():
    """The beat is still usable; only the identifier collided."""
    result = np.salvage(plan_with(beat('b1'), beat('b1')), ['s1.c1'])
    assert len(result['beats']) == 2
    assert len({b['id'] for b in result['beats']}) == 2


def test_salvage_of_an_empty_plan_stays_empty_and_says_so():
    result = np.salvage(np.empty_plan(), [])
    assert result['beats'] == []
    assert result['warnings']


def test_a_salvaged_plan_passes_validation_on_what_remains():
    """The repair has to produce something writable, not merely fewer things."""
    plan = plan_with(beat('b1', claims=('s1.c1',)), beat('b2', claims=('s1.c9',)))
    repaired = np.salvage(plan, ['s1.c1'])
    assert np.validate(repaired, ['s1.c1'])['ok'] is True


def test_a_paragraph_lands_where_most_of_its_claims_are_not_where_its_first_ref_is():
    """Measured 2026-12-11 on the SEIR paper: the report's opening paragraph —
    which states the paper's aim — was filed under 「结构之外的必要核对」,
    because that catch-all section's claim happened to be the first ref in its
    list. A catch-all collects unrelated claims, so "first ref" is not evidence
    of what a paragraph is about.
    """
    from paper_roulette.analysis import _attach_paragraphs
    sections = [{'heading': '论文的目标', 'claims': [{}, {}]},
                {'heading': '结构之外的必要核对', 'claims': [{}]}]
    paragraphs = [{'text': '这一段的主题是论文的目标。' * 3,
                   'claim_refs': ['s3.c1', 's1.c1', 's1.c2']}]
    out = _attach_paragraphs(sections, paragraphs)
    assert 'paragraphs' not in out[1]
    assert out[0]['paragraphs'][0]['text'].startswith('这一段的主题是论文的目标')


def test_a_paragraph_follows_its_beats_section_when_a_plan_says_so():
    """The plan already recorded where the report is; that beats any count."""
    from paper_roulette.analysis import _attach_paragraphs
    sections = [{'heading': 'A', 'claims': [{}]},
                {'heading': 'B', 'claims': [{}]}]
    plan = {'beats': [{'id': 'b1', 'purpose': 'p', 'claims': ['s2.c1']}]}
    out = _attach_paragraphs(
        sections, [{'beat': 'b1', 'text': '一段论述，长度足够。',
                    'claim_refs': ['s1.c1']}], plan)
    assert 'paragraphs' not in out[0]
    assert out[1]['paragraphs'][0]['text'] == '一段论述，长度足够。'


def test_the_planner_salvages_instead_of_clearing_beats():
    """Pinned at the call site: clearing `beats` is the defect, not a detail."""
    from paper_roulette.analysis import Analyzer
    for method in (Analyzer.plan_narrative, Analyzer.plan_narrative_batch,
                   Analyzer.replan_narrative_batch):
        source = inspect.getsource(method)
        assert "plan['beats'] = []" not in source, method.__name__
        assert 'salvage' in source, method.__name__


# --- claim ids --------------------------------------------------------------

def test_claim_ids_are_positional_and_stable():
    card = card_with(claim(), claim(), claim())
    assert np.claim_ids_of(card) == ['s1.c1', 's1.c2', 's1.c3']
    assert list(np.claims_by_id(card)) == ['s1.c1', 's1.c2', 's1.c3']


def test_claim_ids_survive_malformed_input():
    assert np.claim_ids_of(None) == []
    assert np.claim_ids_of({'sections': [{'claims': None}]}) == []


def test_the_structure_summary_passes_through_what_was_already_reconstructed():
    """The report follows the paper's argument, and that is already recorded."""
    card = {'structure': [{'order': 1, 'name': 'ask', 'role': 'questioning',
                           'does': 'sets the question', 'pages': [1]}]}
    steps = np.structure_summary(card)
    assert steps[0]['name'] == 'ask'
    assert steps[0]['role'] == 'questioning'


def test_relations_are_read_from_the_graph_not_re_derived():
    graph = {'edges': [{'from': 'n1', 'to': 'n2', 'relation': 'supports',
                        'why': 'because'}]}
    edges = np.relations_summary(graph)
    assert edges[0]['relation'] == 'supports'


# --- rendering --------------------------------------------------------------

def test_the_plan_renders_as_instructions_not_a_field_dump():
    plan = plan_with(beat())
    plan['central_question'] = 'What is this paper doing?'
    rendered = np.render_plan(plan)
    assert '这份报告要回答的问题' in rendered
    assert '第 1 段' in rendered
    # A field dump would print the raw key names.
    assert 'central_question' not in rendered


def test_rendering_survives_an_empty_plan():
    assert isinstance(np.render_plan(np.empty_plan()), str)


# --- verification -----------------------------------------------------------

def prose(text='A paragraph long enough to be an argument rather than a heading.',
          refs=('s1.c1',), beat_id='b1'):
    return {'beat': beat_id, 'text': text, 'claim_refs': list(refs)}


def test_a_paragraph_citing_a_claim_that_does_not_exist_is_rejected():
    check = nv.check_paragraphs([prose(refs=['s1.c9'])], plan_with(beat()),
                                {'s1.c1': claim()})
    assert check['ok'] is False
    assert 1 in check['rejected']


def test_a_paragraph_may_not_reach_beyond_what_the_plan_assigned():
    """Prose cannot widen its own evidence base."""
    check = nv.check_paragraphs(
        [prose(refs=['s1.c2'])], plan_with(beat(claims=('s1.c1',))),
        {'s1.c1': claim(), 's1.c2': claim()})
    assert check['ok'] is False
    assert any('没有分配给它的论断' in p for p in check['problems'])


def test_a_paragraph_with_no_claim_refs_cannot_be_checked_and_is_dropped():
    check = nv.check_paragraphs([prose(refs=[])], plan_with(beat()),
                                {'s1.c1': claim()})
    assert check['ok'] is False
    assert any('没有标注它用了哪些论断' in p for p in check['problems'])


def test_a_source_claim_without_a_verified_quotation_is_refused():
    """The guarantee the claim layer had must survive into prose."""
    check = nv.check_paragraphs(
        [prose()], plan_with(beat()), {'s1.c1': claim(verified=False)})
    assert check['ok'] is False
    assert any('没有通过核验的引文' in p for p in check['problems'])


def test_an_inference_may_not_be_dressed_as_the_authors_words():
    """The exact error that separating attribution from epistemic status prevents."""
    check = nv.check_paragraphs(
        [prose(text='作者指出这是一个重要发现，而且理由充分得足以成为一段论述。')],
        plan_with(beat()), {'s1.c1': claim(kind='inference')})
    assert check['ok'] is False
    assert any('推断不能冒充作者的话' in p for p in check['problems'])


def test_a_gap_must_stay_a_gap():
    check = nv.check_paragraphs(
        [prose(text='这个结论已经确立，材料支持得很充分，没有任何疑问存在于此。')],
        plan_with(beat()), {'s1.c1': claim(kind='uncertain')})
    assert check['ok'] is False
    assert any('不确定性标记被删掉了' in p for p in check['problems'])


def test_a_gap_marked_as_a_gap_passes():
    check = nv.check_paragraphs(
        [prose(text='作者没有报告这一点的证据，材料不足，因此无法判断它是否成立；'
                    '报告本身对此保持沉默，读者只能把它当作一个尚未解决的问题。')],
        plan_with(beat()), {'s1.c1': claim(kind='uncertain')})
    assert check['ok'] is True


def test_a_gap_qualified_in_the_next_sentence_is_not_a_dropped_gap():
    """Measured 2026-12-11 on jcls-4754: a paragraph asserted a figure and then
    qualified it in the next sentence. The check looked only at the assertion
    and reported the uncertainty as dropped. It had not been.

    Writers put the qualification beside the assertion, so the check reads a
    neighbourhood rather than one sentence.
    """
    text = ('俄语的嵌入判别力被压到随机水平，意大利语则仍显著高于随机，约为随机的4.6–4.9倍。'
            '需要说明的是，这一组倍数与随机水平的界定依赖置换检验，具体数值应回原文核对。')
    check = nv.check_paragraphs([{'beat': 'b1', 'text': text, 'claim_refs': ['s1.c1']}],
                                plan_with(beat()),
                                {'s1.c1': claim(kind='uncertain',
                                                text='俄语降至随机水平而意大利语仍约4.6–4.9倍，'
                                                     '具体数值未在所给逐字引文中出现。')})
    assert check['ok'] is True, check['problems']


def test_declining_to_assert_counts_as_keeping_the_uncertainty():
    """「并不等于」 keeps a claim a gap as much as 「待核」 does."""
    check = nv.check_paragraphs(
        [prose(text='探针结果只说明哪些属性可解码，并不等于说明嵌入只编码了这些属性，'
                    '这一点仍需进一步检验才能确认。')],
        plan_with(beat()), {'s1.c1': claim(kind='uncertain')})
    assert check['ok'] is True, check['problems']


def test_a_gap_written_as_settled_is_still_rejected():
    """Widening the markers must not weaken the check it exists for."""
    check = nv.check_paragraphs(
        [prose(text='这个结论已经确立，材料支持得很充分，没有任何疑问存在于此。')],
        plan_with(beat()), {'s1.c1': claim(kind='uncertain')})
    assert check['ok'] is False
    assert any('不确定性标记被删掉了' in p for p in check['problems'])


def test_the_writer_is_told_how_to_mark_an_uncertain_claim():
    """The check accepts a fixed set of phrasings; the writer has to know that.

    Before this, the prompt said only 「保留不确定性」 and the check looked for
    specific words — so whether a correct paragraph survived depended on the
    writer happening to choose one of them.
    """
    from paper_roulette import narrative_prompts as npr
    assert '待核' in npr.WRITE_TASK
    assert '会被整体退回' in npr.WRITE_TASK


def test_a_heading_in_disguise_is_rejected():
    check = nv.check_paragraphs([prose(text='太短。')], plan_with(beat()),
                                {'s1.c1': claim()})
    assert check['ok'] is False
    assert any('标题而不是论述' in p for p in check['problems'])


def test_a_lost_qualifier_is_warned_about():
    """Compression that drops a condition invents a general finding."""
    qualified = claim(text='这一结论仅适用于小语料，前提是单一译本。')
    check = nv.check_paragraphs(
        [prose(text='这个结论在所有语料上都成立，毫无疑问如此，'
                    '不需要任何额外的前提就能推广到任何语言与任何时代的文本。')],
        plan_with(beat()), {'s1.c1': qualified})
    assert any('限定条件' in w for w in check['warnings'])


def test_mixing_two_papers_up_is_caught():
    """A paragraph may not attribute a finding to a paper it did not cite."""
    table = {'A:s1.c1': claim(), 'B:s1.c1': claim()}
    check = nv.check_paragraphs(
        [prose(text='B 这篇论文报告了那个发现，而且论述得相当清楚完整。',
               refs=['A:s1.c1'])],
        plan_with(beat(claims=('A:s1.c1',))), table,
        {'A:s1.c1': 'A', 'B:s1.c1': 'B'})
    # Either the plan-scope check or the attribution check must fire; both are
    # about the same error and either is enough to reject.
    assert check['ok'] is False


def test_empty_input_is_refused_rather_than_passing_vacuously():
    check = nv.check_paragraphs([], plan_with(beat()), {'s1.c1': claim()})
    assert check['ok'] is False
    assert '没有生成任何段落' in check['problems'][0]


# --- partial acceptance -----------------------------------------------------

def test_one_bad_paragraph_does_not_sink_the_whole_report():
    """Measured on a real paper: two of eight paragraphs failed.

    Rejecting the report as a whole threw away six that were correct. A
    paragraph is the unit of prose, so it is the unit of rejection — what must
    not happen is a failed paragraph being kept, and that is still guaranteed.
    """
    good = prose(text='This paragraph is correct and cites what it should, at length.')
    bad = prose(text='作者指出了一条推断，而且把它写成了作者本人的话。',
                refs=['s1.c2'])
    table = {'s1.c1': claim(), 's1.c2': claim(kind='inference')}
    plan = plan_with(beat(claims=('s1.c1', 's1.c2')))
    check = nv.check_paragraphs([good, bad], plan, table)
    assert check['ok'] is True, check['problems']
    assert check['rejected'] == [2]
    kept = nv.keep_good([good, bad], check)
    assert kept == [good]


def test_a_report_whose_paragraphs_all_fail_still_falls_back():
    bad = prose(text='作者指出了一条推断，写得像定论一样不容置疑。',
                refs=['s1.c1'])
    check = nv.check_paragraphs([bad], plan_with(beat()),
                                {'s1.c1': claim(kind='inference')})
    assert check['ok'] is False
    assert nv.keep_good([bad], check) == []


def test_the_stats_say_how_much_survived():
    good = prose(text='This paragraph is correct and cites what it should, at length.')
    check = nv.check_paragraphs([good], plan_with(beat()), {'s1.c1': claim()})
    assert check['stats']['kept'] == 1
    assert check['stats']['rejected'] == 0


# --- the fallback message ---------------------------------------------------

def test_the_fallback_says_why_the_reader_sees_claims_instead_of_prose():
    check = {'problems': ['第 1 段 没有通过核验的引文。']}
    reason = nv.fallback_reason(check)
    assert '退回逐条论断' in reason
    assert '没有通过核验的引文' in reason


def test_no_fallback_message_when_nothing_failed():
    assert nv.fallback_reason({'problems': []}) == ''
    assert nv.fallback_reason({}) == ''


# --- the layer is wired in --------------------------------------------------

def test_the_single_paper_path_runs_plan_then_write_then_verify():
    from paper_roulette.analysis import Analyzer
    source = inspect.getsource(Analyzer._narrative_for_card)
    assert 'plan_narrative' in source
    assert 'write_narrative' in source
    assert 'verify_narrative' in source
    # Partial acceptance, not all-or-nothing.
    assert 'keep_good' in source


def test_the_batch_path_namespaces_claims_by_paper():
    """A bare s1.c1 is ambiguous when the report draws on several papers."""
    from paper_roulette.analysis import Analyzer
    source = inspect.getsource(Analyzer._narrative_for_batch)
    assert "'%s:%s'" in source


def test_the_narrative_layer_runs_after_the_analysis_it_reads():
    """Planning needs the graph's edges; doing it earlier plans around stale material."""
    from paper_roulette.analysis import Analyzer
    source = inspect.getsource(Analyzer._analyze)
    assert source.index('paper:relate') < source.index('_narrative_for_card')


def test_paragraphs_are_attached_to_sections_not_shown_separately():
    """The claims stay underneath, so a reader can open a paragraph and check it."""
    from paper_roulette.analysis import _attach_paragraphs
    sections = [{'heading': 'A', 'claims': [{'text': 'c1'}, {'text': 'c2'}]}]
    out = _attach_paragraphs(sections, [{'text': 'prose', 'claim_refs': ['s1.c2']}])
    assert out[0]['paragraphs'][0]['text'] == 'prose'
    # The claims are still there.
    assert len(out[0]['claims']) == 2


def test_a_paragraph_whose_claims_are_nowhere_is_dropped():
    from paper_roulette.analysis import _attach_paragraphs
    sections = [{'heading': 'A', 'claims': [{'text': 'c1'}]}]
    out = _attach_paragraphs(sections, [{'text': 'x', 'claim_refs': ['s9.c9']}])
    assert 'paragraphs' not in out[0]
