"""Reading what a paper says about its figures, from the text alone.

The wording and the fixtures are invented. The shapes are the ones real
papers produce, taken from looking at actual pages: a caption begins a
line, a reference sits mid-sentence and usually carries a pointer phrase.
"""
import pytest

from paper_roulette import figures


def page(number, text):
    return {'page': number, 'text': text, 'label': 'printed %d' % number}


# --- telling a caption from a reference ---------------------------------------

def test_a_caption_is_found_at_the_start_of_a_line():
    result = figures.scan([page(3, 'body text ends here.\n\nFigure 1: A diagram of the pipeline.')])
    assert result['caption_total'] == 1
    assert result['items'][0]['caption'] == 'A diagram of the pipeline.'
    assert result['items'][0]['page'] == 3


def test_a_mid_sentence_mention_is_a_reference_not_a_caption():
    result = figures.scan([page(4, 'The stages are described, as shown in Figure 2, below.')])
    assert result['caption_total'] == 0
    assert result['reference_total'] == 1


def test_a_caption_after_body_text_on_the_same_line_is_currently_missed():
    """A known limit: two captions sharing a line.

    Some layouts put the tail of one caption and the head of the next on one
    line ("...participants. Boxes Figure 12: ..."). Position cannot separate
    those, so the second reads as a reference. Recorded rather than papered
    over.
    """
    result = figures.scan([page(9, 'scores for participants. Boxes Figure 12: Another set of scores.')])
    assert result['caption_total'] == 0


def test_an_indented_caption_still_counts():
    result = figures.scan([page(2, 'text\n     Figure 3. A short description here.')])
    assert result['caption_total'] == 1


def test_a_fragment_too_short_to_be_a_caption_is_not_one():
    result = figures.scan([page(2, '\nFigure 4\nand then the text continues.')])
    assert result['caption_total'] == 0


# --- the two languages and the abbreviations ----------------------------------

def test_chinese_captions_are_found():
    result = figures.scan([page(5, '正文结束。\n\n图 2：三阶段流程的整体结构。')])
    assert result['caption_total'] == 1
    assert result['items'][0]['kind'] == 'figure'


def test_chinese_tables_are_found():
    result = figures.scan([page(5, '正文。\n\n表 1：参与者评分结果汇总。')])
    assert result['items'][0]['kind'] == 'table'


def test_the_abbreviation_is_the_same_figure():
    result = figures.scan([page(1, '\nFig. 7: A workflow diagram for the mechanics.'),
                           page(4, 'as shown in Fig. 7, the workflow proceeds.')])
    assert result['caption_total'] == 1
    assert result['items'][0]['referenced_on'] == [4]


def test_figure_and_fig_are_one_label():
    result = figures.scan([page(1, '\nFigure 8: Architecture and data flow.'),
                           page(2, 'see Figure 8 for the flow.')])
    assert result['items'][0]['referenced_on'] == [2]


def test_a_part_letter_is_kept_apart():
    """Figure 13a is not Figure 13."""
    result = figures.scan([page(1, '\nFigure 13: A terrain variant.'),
                           page(2, '\nFigure 13a: The same variant, closer.')])
    assert result['caption_total'] == 2


# --- what the result carries --------------------------------------------------

def test_a_reference_records_which_page_it_is_on():
    result = figures.scan([page(2, '\nFigure 5: A chart of the results.'),
                           page(9, 'As illustrated in Figure 5, the trend holds.')])
    assert result['items'][0]['referenced_on'] == [9]


def test_a_reference_keeps_the_sentence_it_sits_in():
    result = figures.scan([page(2, '\nFigure 5: A chart.'),
                           page(9, 'As illustrated in Figure 5, the trend holds across groups.')])
    sentence = result['items'][0]['reference_sentences'][0]['sentence']
    assert 'trend holds' in sentence


def test_a_caption_with_no_reference_says_so():
    result = figures.scan([page(1, '\nFigure 9: A user interface.')])
    assert result['items'][0]['referenced_on'] == []
    assert result['items'][0]['reference_count'] == 0


def test_a_figure_referred_to_without_a_caption_becomes_an_orphan():
    result = figures.scan([page(3, 'The results are shown in Figure 6.')])
    assert result['items'] == []
    assert [item['label'] for item in result['orphans']] == ['图 6']
    assert result['warnings'], 'an orphan is worth saying out loud'


def test_the_same_caption_twice_keeps_the_richer_one():
    result = figures.scan([page(4, '\nFigure 2: A short one.'),
                           page(5, '\nFigure 2: A longer and more complete description of it.')])
    assert result['caption_total'] == 1
    assert 'more complete' in result['items'][0]['caption']


def test_items_come_back_in_page_order():
    result = figures.scan([page(9, '\nFigure 3: Third.'),
                           page(2, '\nFigure 1: First.'),
                           page(5, '\nFigure 2: Second.')])
    assert [item['page'] for item in result['items']] == [2, 5, 9]


def test_a_caption_is_capped_rather_than_swallowing_a_paragraph():
    long_text = '\nFigure 1: ' + ('a lot of description. ' * 60)
    result = figures.scan([page(1, long_text)])
    assert len(result['items'][0]['caption']) <= figures.MAX_CAPTION_CHARS


def test_bad_pages_are_skipped():
    result = figures.scan([None, 'x', {'page': 'no'}, {'page': 1, 'text': ''}])
    assert result['caption_total'] == 0 and result['reference_total'] == 0


# --- what the tool is allowed to claim ----------------------------------------

def test_the_note_says_the_image_was_not_read():
    for text in (figures.to_public({})['note'],):
        assert '图本身没有被读取' in text


def test_the_model_briefing_forbids_claiming_what_the_figure_shows():
    result = figures.scan([page(1, '\nFigure 1: A diagram.')])
    briefing = figures.describe_for_model(result)
    assert '图本身没有被读取' in briefing
    assert '图注原文' in briefing


def test_the_model_briefing_names_the_page_and_the_references():
    result = figures.scan([page(1, '\nFigure 1: A diagram.'),
                           page(4, 'shown in Figure 1 above.')])
    briefing = figures.describe_for_model(result)
    assert '图 1' in briefing
    assert '第 1 页' in briefing
    assert '第 4 页' in briefing


def test_a_paper_without_figures_produces_no_briefing():
    assert figures.describe_for_model(figures.scan([page(1, 'no figures here at all.')])) == ''
