"""The ledger portrait must feed the comparison stage without losing provenance.

analysis._portrait_from_ledger turns an evidence ledger into the research-design
portrait that dimension discovery and contrast generation reason over. Before
this, the stage worked on a six-field digest that had dropped every trace of
where a statement came from. These tests pin the two things that matter:
the portrait carries the quote and the page, and it degrades to the digest
rather than inventing fields when a card has no ledger.
"""
from paper_roulette import analysis


def ledger_card(**fields):
    ledger = {
        'paper_key': 'AAAA0001',
        'title': 'A Study of Something',
        'kind': 'empirical',
        'coverage': 'fulltext',
        'fields': {
            name: {'value': value, 'status': 'present',
                   'evidence': [{'key': 'AAAA0001', 'page': 4,
                                 'quote': f'verbatim sentence about {name}', 'source': 'pdf'}]}
            for name, value in fields.items()
        },
    }
    return {'kind': 'paper', 'source_keys': ['AAAA0001'], 'title': 'A Study of Something',
            'coverage': 'fulltext', 'sections': [], 'ledger': ledger}


def test_portrait_carries_the_quote_and_the_physical_page():
    card = ledger_card(research_question='研究问题：协作解释如何被操作化',
                       method='方法：半结构化访谈')
    portrait = analysis._portrait_from_ledger(card)
    assert portrait is not None
    assert portrait['key'] == 'AAAA0001'
    assert portrait['kind'] == 'empirical'
    # The value survives...
    assert '协作解释如何被操作化' in portrait['q']
    # ...and so does where it came from.
    assert 'verbatim sentence about research_question' in portrait['q']
    assert 'PDF 物理页 4' in portrait['q']
    assert '半结构化访谈' in portrait['o']


def test_findings_and_argument_structure_are_separate_keys():
    """The three-way conflation this replaced, asserted directly.

    `findings`, `argument_structure` and interdisciplinary transfer all lived
    in one key `m`, which the synthesis prompt described as transfer. A
    dimension discovered from `m` could not say which of the three it came
    from, and a paper's own argument structure is neither a finding about the
    world nor a transfer to another discipline.
    """
    card = ledger_card(findings='发现：学生把助手当共同作者',
                       argument_structure='论证：先立问题，再给框架，最后报告结果')
    portrait = analysis._portrait_from_ledger(card)
    assert 'm' not in portrait, 'the merged key must be gone'
    assert '学生把助手当共同作者' in portrait['f']
    assert '先立问题' in portrait['arg']
    # The two must not leak into each other.
    assert '先立问题' not in portrait['f']
    assert '学生把助手当共同作者' not in portrait['arg']


def test_portrait_leaves_absent_fields_empty():
    card = ledger_card(research_question='只有一个字段有证据')
    portrait = analysis._portrait_from_ledger(card)
    assert portrait['q']
    assert portrait['c'] == '' and portrait['l'] == ''
    assert portrait['f'] == '' and portrait['arg'] == ''


def test_a_migrated_no_evidence_field_is_not_quoted():
    """A field the old vocabulary left ambiguous must not pass as a finding.

    `no_evidence` migrates to `uncertain`, and the portrait only accepts
    `present`. Checking for the literal old string instead would let a
    migrated record through as if it were a verified finding.
    """
    card = ledger_card(research_question='有证据的字段')
    card['ledger']['fields']['findings'] = {
        'value': '这条不该出现', 'status': 'no_evidence', 'evidence': []}
    portrait = analysis._portrait_from_ledger(card)
    assert '这条不该出现' not in portrait['f']

    # And the same for a v2 record that simply has no quote behind it.
    card['ledger']['fields']['findings'] = {
        'value': '这条也不该出现', 'status': 'source_incomplete', 'evidence': []}
    portrait = analysis._portrait_from_ledger(card)
    assert '这条也不该出现' not in portrait['f']


def test_cards_without_a_ledger_fall_back_to_the_digest():
    card = {'kind': 'paper', 'source_keys': ['BBBB0002'], 'title': 'No ledger here',
            'coverage': 'abstract', 'sections': []}
    assert analysis._portrait_from_ledger(card) is None
    digest = analysis._digest(card)
    assert digest['key'] == 'BBBB0002'


def test_a_ledger_without_fields_is_treated_as_absent():
    card = {'kind': 'paper', 'source_keys': ['CCCC0003'], 'title': 'Empty ledger',
            'ledger': {'fields': {}}}
    assert analysis._portrait_from_ledger(card) is None


def test_fair_slices_gives_every_paper_a_turn():
    """Regression: the old global truncation starved later papers."""
    cards = []
    for index in range(30):
        claims = [{'text': f'claim {n} of paper {index}',
                   'evidence': [{'key': f'P{index:03d}', 'page': n + 1,
                                 'quote': f'quote {n} from paper {index}', 'source': 'pdf'}]}
                  for n in range(2)]
        cards.append({'kind': 'paper', 'source_keys': [f'P{index:03d}'],
                      'sections': [{'claims': claims}]})
    slices = analysis._fair_slices(cards, per_paper=6, dimension='操作化方式')
    seen = {row['key'] for row in slices}
    # Every paper must contribute; none may be crowded out by the first ones.
    assert len(seen) == 30
    # Two slices exist per paper, so the round-robin hands out exactly those.
    assert len(slices) == 60


def test_fair_slices_is_stable_across_calls():
    cards = [ledger_card(research_question='x') for _ in range(4)]
    for index, card in enumerate(cards):
        card['sections'] = [{'claims': [{'text': 'c', 'evidence': [
            {'key': card['source_keys'][0], 'page': page,
             'quote': f'q{index}-{page}', 'source': 'pdf'} for page in (1, 2)]}]}]
    first = analysis._fair_slices(cards, per_paper=6, dimension='方法')
    second = analysis._fair_slices(cards, per_paper=6, dimension='方法')
    assert [row['quote'] for row in first] == [row['quote'] for row in second]


def test_fair_slices_prefers_evidence_relevant_to_the_dimension():
    """A dimension-specific re-retrieval, not the same generic pool each time."""
    card = {
        'kind': 'paper', 'source_keys': ['DDDD0004'], 'sections': [{'claims': [
            {'text': '方法操作化', 'evidence': [{'key': 'DDDD0004', 'page': 3,
                                                'quote': 'operationalisation sentence', 'source': 'pdf'}]},
            {'text': '无关内容', 'evidence': [{'key': 'DDDD0004', 'page': 9,
                                              'quote': 'unrelated sentence', 'source': 'pdf'}]},
        ]}],
    }
    picked = analysis._fair_slices([card], per_paper=1, dimension='方法操作化')
    assert picked and picked[0]['quote'] == 'operationalisation sentence'


def test_fair_slices_of_nothing_is_empty():
    assert analysis._fair_slices([], per_paper=6) == []
    assert analysis._fair_slices([{'sections': []}], per_paper=6) == []
