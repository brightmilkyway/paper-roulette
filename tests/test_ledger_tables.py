"""Table fragments must not be quoted as if they were the paper's words.

A PDF page with a table arrives as run-together cell fragments. Quoting one
of those as the paper's research question is worse than having no quote: it
looks like evidence and is not.
"""
from paper_roulette.ledger import _looks_like_table_fragment, _sentences


def segment(text, page=1):
    return {'source': 'pdf', 'page': page, 'text': text}


def test_pipe_separated_cells_are_dropped():
    assert _looks_like_table_fragment('表 2 A 组与 B 组文本识别正确率比较|≥ 0.75 的策略项命名')
    assert _looks_like_table_fragment('正确率|项目|数值|比例')


def test_a_table_caption_is_dropped():
    assert _looks_like_table_fragment('表 2 A 组与 B 组文本识别正确率比较')
    assert _looks_like_table_fragment('Table 3 Results by group')


def test_a_real_sentence_is_kept():
    assert not _looks_like_table_fragment('本研究以认知诗学为理论框架，通过行为实验探究读者判断。')
    assert not _looks_like_table_fragment('We conducted semi-structured interviews with students.')
    assert not _looks_like_table_fragment('The results show a significant effect of authorship cues.')


def test_a_fragment_ending_in_punctuation_is_kept():
    """The filter is conservative: ordinary prose is never dropped, even when
    it contains a number or ends in a full stop."""
    assert not _looks_like_table_fragment('表 2 的结果显示，实验组的判断正确率更高。'
                                          .replace('表 2 的结果显示，', ''))
    assert not _looks_like_table_fragment('实验组的判断正确率达到 0.82，高于对照组。')


def test_sentences_filters_table_rows_out():
    text = ('本研究以认知诗学为理论框架，通过行为实验探究读者对作者身份的判断。\n'
            '表 2 A 组与 B 组文本识别正确率比较|≥ 0.75 的策略项命名|正确率 0.82\n'
            '四、研究方法 (一) 实验材料 对照组（以下简称 A 组）')
    quotes = [row['quote'] for row in _sentences(segment(text))]
    assert any('认知诗学' in quote for quote in quotes)
    assert any('研究方法' in quote for quote in quotes)
    assert not any('策略项命名' in quote for quote in quotes), quotes
