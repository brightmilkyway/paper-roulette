"""The argument graph, and the rules that keep its claims honest.

The structure exists so that a report can say what a paper claims, whose claim
it is, and what backs it up. The tests concentrate on the checks that a prompt
cannot enforce: attribution staying separate from epistemic status, and an
inference never being presented as the author's own statement.
"""
from paper_roulette import argument_graph as ag


def quote(page=3, text='a verbatim sentence', key='AB12'):
    return {'key': key, 'page': page, 'quote': text, 'source': 'pdf'}


# --- nodes ------------------------------------------------------------------

def test_a_node_keeps_its_text_type_and_span():
    node = ag.node('n1', 'claim', '作者的核心主张', evidence=[quote()])
    assert node['id'] == 'n1' and node['type'] == 'claim'
    assert node['span'] == {'page': 3, 'quote': 'a verbatim sentence'}


def test_a_node_without_a_id_or_text_is_not_a_node():
    assert ag.node('', 'claim', 'text') is None
    assert ag.node('n1', 'claim', '') is None
    assert ag.node(None, 'claim', None) is None


def test_an_unknown_type_is_dropped_and_reported():
    warnings = []
    assert ag.node('n1', 'vibes', 'text', warnings=warnings) is None
    assert warnings and 'vibes' in warnings[0]


def test_an_unknown_attribution_becomes_unknown_never_the_author():
    """The single most important default in this module.

    An attribution the vocabulary does not recognise must not fall back to
    `author`: that would put words in a real person's mouth on the strength of
    a typo.
    """
    node = ag.node('n1', 'claim', 'text', attribution='the writer, obviously')
    assert node['attribution'] == 'unknown'


def test_an_unknown_epistemic_status_becomes_uncertain():
    node = ag.node('n1', 'claim', 'text', epistemic_status='probably true')
    assert node['epistemic_status'] == 'uncertain'


def test_a_node_with_no_evidence_has_no_span():
    """None, not an empty object: an empty span reads as a located passage."""
    node = ag.node('n1', 'assumption', '作者未说出的假设')
    assert node['span'] is None
    assert node['evidence'] == []


def test_an_out_of_range_confidence_is_none():
    for value in (5, -2, 'high', None, True):
        assert ag.node('n1', 'claim', 't', confidence=value)['confidence'] is None


# --- edges ------------------------------------------------------------------

def test_an_edge_needs_both_ends_and_a_known_relation():
    assert ag.edge('a', 'b', 'supports') is not None
    assert ag.edge('a', 'b', 'vibes') is None
    assert ag.edge('a', 'a', 'supports') is None
    assert ag.edge('', 'b', 'supports') is None


def test_not_comparable_is_not_an_edge():
    """It is a verdict about a comparison, not a relation with two ends."""
    assert ag.edge('a', 'b', 'not_comparable') is None


def test_an_edge_to_a_node_that_does_not_exist_is_refused():
    warnings = []
    assert ag.edge('a', 'ghost', 'supports', node_ids={'a'},
                   warnings=warnings) is None
    assert warnings and '图外' in warnings[0]


def test_build_keeps_only_the_edges_whose_ends_survived():
    """A node dropped for a bad type must not leave a dangling edge."""
    graph = ag.build(
        [{'id': 'a', 'type': 'claim', 'text': 'A'},
         {'id': 'bad', 'type': 'nonsense', 'text': 'B'}],
        [{'from': 'a', 'to': 'bad', 'relation': 'supports'}])
    assert [node['id'] for node in graph['nodes']] == ['a']
    assert graph['edges'] == []


def test_build_refuses_a_self_referencing_edge():
    graph = ag.build([{'id': 'a', 'type': 'claim', 'text': 'A'}],
                     [{'from': 'a', 'to': 'a', 'relation': 'supports'}])
    assert graph['edges'] == []


def test_two_edges_are_kept_when_both_hold():
    """A relation is directed; mutual influence is two edges, not one."""
    graph = ag.build(
        [{'id': 'a', 'type': 'claim', 'text': 'A'}, {'id': 'b', 'type': 'claim', 'text': 'B'}],
        [{'from': 'a', 'to': 'b', 'relation': 'supports'},
         {'from': 'b', 'to': 'a', 'relation': 'qualifies'}])
    assert len(graph['edges']) == 2


# --- the attribution / epistemic separation ---------------------------------

def test_an_explicit_author_statement_with_verified_evidence_is_a_source():
    entry = {'attribution': 'author', 'epistemic_status': 'explicit'}
    assert ag.grounded(entry, evidence_is_verified=True) == 'source'


def test_the_same_statement_without_verified_evidence_is_not_a_source():
    entry = {'attribution': 'author', 'epistemic_status': 'explicit'}
    assert ag.grounded(entry, evidence_is_verified=False) == 'inference'


def test_an_inferred_author_position_is_never_a_source():
    entry = {'attribution': 'author', 'epistemic_status': 'inferred'}
    assert ag.grounded(entry, evidence_is_verified=True) == 'inference'


def test_a_system_synthesis_is_an_inference_even_with_evidence():
    """Our own conclusion is ours, however well evidenced."""
    entry = {'attribution': 'system_synthesis', 'epistemic_status': 'explicit'}
    assert ag.grounded(entry, evidence_is_verified=True) == 'inference'


def test_a_cited_author_is_a_source_because_the_paper_really_does_quote_them():
    entry = {'attribution': 'cited_author', 'epistemic_status': 'explicit'}
    assert ag.grounded(entry, evidence_is_verified=True) == 'source'


def test_an_unknown_attribution_is_uncertain():
    entry = {'attribution': 'unknown', 'epistemic_status': 'explicit'}
    assert ag.grounded(entry, evidence_is_verified=True) == 'uncertain'


# --- the audit --------------------------------------------------------------

def test_evidence_quoting_a_paper_that_does_not_exist_is_removed():
    graph = ag.build([{'id': 'a', 'type': 'claim', 'text': 'A',
                       'evidence': [quote(key='GHOST')]}], [])
    audited = ag.audit(graph, known_keys={'AB12'})
    assert audited['nodes'][0]['evidence'] == []
    assert audited['audit']['changes']
    # The claim is kept, downgraded rather than deleted: it may still be worth
    # reporting as something the tool inferred.
    assert audited['nodes'][0]['kind'] != 'source'


def test_evidence_that_fails_verbatim_verification_is_removed():
    graph = ag.build([{'id': 'a', 'type': 'claim', 'text': 'A',
                       'evidence': [quote(text='not on the page')]}], [])
    verified = {('AB12', 'pdf', 3, 'a different sentence')}
    audited = ag.audit(graph, verified=verified, known_keys={'AB12'})
    assert audited['nodes'][0]['evidence'] == []


def test_verified_evidence_keeps_the_node_grounded():
    graph = ag.build([{'id': 'a', 'type': 'claim', 'text': 'A',
                       'attribution': 'author', 'epistemic_status': 'explicit',
                       'evidence': [quote()]}], [])
    verified = {('AB12', 'pdf', 3, 'a verbatim sentence')}
    audited = ag.audit(graph, verified=verified, known_keys={'AB12'})
    assert audited['nodes'][0]['kind'] == 'source'
    assert audited['audit']['grounded_nodes'] == 1


def test_an_omitted_attribution_is_unknown_not_the_author():
    """A model that does not say who is speaking has not said it is the author.

    The default is `unknown` in one place, not `author`, because defaulting to
    `author` would attribute a claim to a real person on the strength of a
    missing field. An explicit `author` is still honoured.
    """
    assert ag.node('n1', 'claim', 'text')['attribution'] == 'unknown'
    assert ag.node('n1', 'claim', 't', attribution='author')['attribution'] == 'author'
    built = ag.build([{'id': 'n1', 'type': 'claim', 'text': 'text'}], [])
    assert built['nodes'][0]['attribution'] == 'unknown'


def test_a_node_that_lost_its_evidence_is_downgraded_but_kept():
    graph = ag.build(
        [{'id': 'a', 'type': 'claim', 'text': 'A', 'evidence': [quote(key='GHOST')]},
         {'id': 'b', 'type': 'claim', 'text': 'B'}],
        [{'from': 'a', 'to': 'b', 'relation': 'supports'}])
    audited = ag.audit(graph, known_keys={'AB12'})
    # The claim survives — it may still be worth reporting as ours — but it is
    # no longer presented as a sourced statement.
    assert audited['nodes'][0]['kind'] != 'source'
    assert audited['nodes'][0]['evidence'] == []
    assert len(audited['edges']) == 1


# --- projection from verified claims ----------------------------------------

def test_projection_names_the_author_only_where_a_quote_verifies():
    sections = [{'heading': '主要发现', 'claims': [
        {'text': '有引文的发现', 'kind': 'source', 'evidence': [quote()]},
        {'text': 'AI 的推断', 'kind': 'inference', 'evidence': []},
    ]}]
    graph = ag.from_sections(sections, paper_key='AB12')
    first, second = graph['nodes']
    assert first['attribution'] == 'author'
    assert second['attribution'] == 'system_synthesis'
    # The node type follows the claim's own kind. A heading must not override
    # it: an unverified inference sitting under 「主要发现」 would otherwise be
    # typed as the paper's conclusion.
    assert first['type'] == 'claim'
    assert second['type'] == 'inference'


def test_projection_does_not_invent_edges():
    """Proposing a relation needs a judgement no stage has made yet."""
    graph = ag.from_sections([{'heading': '主要发现', 'claims': [
        {'text': 'A', 'kind': 'source', 'evidence': [quote()]},
        {'text': 'B', 'kind': 'source', 'evidence': [quote()]}]}], paper_key='AB12')
    assert graph['edges'] == []
    assert any('论证关系' in w for w in graph['warnings'])


def test_projection_marks_a_hedged_claim_as_uncertain():
    graph = ag.from_sections([{'heading': '隐含假设', 'claims': [
        {'text': '一个假设', 'kind': 'uncertain', 'evidence': []}]}], paper_key='AB12')
    assert graph['nodes'][0]['epistemic_status'] == 'uncertain'
    assert graph['nodes'][0]['type'] == 'assumption'


def test_projection_of_nothing_is_an_empty_graph():
    graph = ag.from_sections([], paper_key='AB12')
    assert graph['nodes'] == [] and graph['edges'] == []
    assert ag.is_empty(graph)


def test_every_projected_node_says_what_kind_of_claim_it_is():
    """Regression: a projected node carried `kind=None`.

    Only `audit` set it, so a graph that never reached the audit step had
    nodes whose kind was absent — and a reader could not tell a sourced claim
    from an inferred one, which is the distinction the graph exists for.
    """
    sections = [{'heading': '主要发现', 'claims': [
        {'text': '有引文', 'kind': 'source', 'evidence': [quote()]},
        {'text': '推断', 'kind': 'inference', 'evidence': []},
        {'text': '待核', 'kind': 'uncertain', 'evidence': []}]}]
    graph = ag.from_sections(sections, paper_key='AB12')
    kinds = [node.get('kind') for node in graph['nodes']]
    assert kinds == ['source', 'inference', 'uncertain']
    assert None not in kinds


def test_a_card_without_a_graph_is_empty_not_argumentless():
    """Every card written before this existed reads this way."""
    assert ag.is_empty(None)
    assert ag.is_empty({})
    assert ag.is_empty({'nodes': [], 'edges': []})
    assert not ag.is_empty({'nodes': [{'id': 'n1'}]})


def test_the_public_view_carries_names_not_keys():
    graph = ag.from_sections([{'heading': '主要发现', 'claims': [
        {'text': 'A', 'kind': 'source', 'evidence': [quote()]}]}], paper_key='AB12')
    public = ag.to_public(graph)
    assert public['present'] is True
    assert public['nodes'][0]['type_name'] == ag.NODE_TYPES['claim']
    assert public['nodes'][0]['attribution'] == ag.ATTRIBUTIONS['author']


def test_the_public_view_of_no_graph_says_so():
    public = ag.to_public(None)
    assert public == {'present': False, 'nodes': [], 'edges': []}
