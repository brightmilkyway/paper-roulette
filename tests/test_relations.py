"""Relations between claims, and verdicts about comparisons.

Two vocabularies that must not be confused, and one rule that carries the most
weight: a verdict that does not assert a disagreement may not carry a
disagreement type. The impossible combinations are the ones that read as
findings, so they are refused in code rather than left to a prompt.
"""
import pytest

from paper_roulette import argument_graph as ag
from paper_roulette import relations as rel


# --- the two vocabularies stay apart ----------------------------------------

def test_a_verdict_is_not_a_relation():
    """`not_comparable` is a verdict because it has no two ends."""
    assert 'not_comparable' in rel.VERDICTS
    assert 'not_comparable' not in rel.RELATIONS
    assert 'not_comparable' not in ag.RELATIONS


def test_the_two_vocabularies_do_not_share_a_key():
    """A shared key would let one be passed where the other belongs."""
    shared = set(rel.RELATIONS) & set(rel.VERDICTS)
    assert shared == set(), shared


def test_every_relation_carries_a_criterion():
    for key, spec in rel.RELATIONS.items():
        assert spec.get('name'), key
        assert spec.get('criterion'), key


def test_every_disagreement_type_names_its_nearest_neighbour():
    """A type is only usable if you can tell it from the one it is confused
    with."""
    for key, spec in rel.DISAGREEMENT_TYPES.items():
        assert spec.get('name'), key
        assert spec.get('definition'), key
        assert spec.get('nearest_neighbour'), key


def test_the_relation_vocabulary_matches_the_graph_module():
    """One source: the graph derives its names from this module."""
    assert set(ag.RELATIONS) == set(rel.RELATIONS)
    for key, name in ag.RELATIONS.items():
        assert name == rel.RELATIONS[key]['name']


# --- verdict normalisation --------------------------------------------------

def test_every_new_verdict_survives_normalisation():
    for key in rel.VERDICTS:
        assert rel.verdict(key) == key


def test_the_old_labels_map_onto_the_new_ones():
    """Reports written before the change stay readable."""
    assert rel.verdict('real_conflict') == 'genuine_disagreement'
    assert rel.verdict('scale_mismatch') == 'not_comparable'
    assert rel.verdict('concept_mismatch') == 'not_comparable'
    assert rel.verdict('insufficient_evidence') == 'insufficient_evidence'
    assert rel.verdict('complementary') == 'complementary'


def test_an_unknown_verdict_is_undetermined_not_a_disagreement():
    """A typo must not invent a controversy."""
    for value in ('', None, 'conflict', 'disagreement', 42):
        assert rel.verdict(value) == 'undetermined'


def test_the_two_reasons_for_not_comparable_are_kept_apart():
    """The old labels said *why*; that is now the reason, not the verdict."""
    assert rel.verdict('scale_mismatch') == rel.verdict('concept_mismatch')
    assert rel.not_comparable_reason('scale_mismatch') != \
        rel.not_comparable_reason('concept_mismatch')
    assert rel.not_comparable_reason('scale_mismatch')


def test_a_legacy_value_is_recognised_as_such():
    assert rel.is_legacy('real_conflict')
    assert not rel.is_legacy('genuine_disagreement')
    assert not rel.is_legacy('nonsense')


# --- the combinations that cannot hold --------------------------------------

def test_complementary_findings_are_not_a_disagreement():
    assert not rel.combination_is_possible('complementary', 'empirical')
    assert not rel.combination_is_possible('complementary', 'interpretive')


def test_not_comparable_carries_no_disagreement_type():
    for kind in rel.DISAGREEMENT_TYPES:
        assert not rel.combination_is_possible('not_comparable', kind), kind


def test_insufficient_evidence_asserts_no_disagreement():
    assert not rel.combination_is_possible('insufficient_evidence', 'empirical')
    assert not rel.combination_is_possible('undetermined', 'conceptual')


def test_a_genuine_disagreement_may_carry_a_type():
    for kind in rel.DISAGREEMENT_TYPES:
        assert rel.combination_is_possible('genuine_disagreement', kind), kind


def test_an_unknown_type_is_refused():
    assert not rel.combination_is_possible('genuine_disagreement', 'made_up')
    assert not rel.combination_is_possible('genuine_disagreement', 'vibes')


def test_an_empty_type_is_allowed():
    """Not every contrast is a typed disagreement."""
    assert rel.combination_is_possible('genuine_disagreement', '')
    assert rel.combination_is_possible('not_comparable', None)


# --- check_pair, the entry point --------------------------------------------

def test_check_pair_reports_a_contradiction_rather_than_keeping_it():
    """Silently keeping one half would present the contradiction as a result."""
    checked = rel.check_pair('complementary', 'empirical')
    assert checked['verdict'] == 'complementary'
    assert checked['type'] == ''
    assert checked['problem'], 'the reader must be told the type was dropped'


def test_check_pair_keeps_a_possible_combination():
    checked = rel.check_pair('genuine_disagreement', 'methodological')
    assert checked['type'] == 'methodological'
    assert checked['problem'] == ''


def test_check_pair_carries_the_reason_for_not_comparable():
    checked = rel.check_pair('not_comparable', '', 'concept_mismatch')
    assert checked['verdict'] == 'not_comparable'
    assert checked['reason']
    assert '定义' in checked['reason']


def test_check_pair_marks_a_legacy_verdict():
    checked = rel.check_pair('real_conflict', '')
    assert checked['verdict'] == 'genuine_disagreement'
    assert checked['legacy'] is True


def test_check_pair_normalises_a_missing_verdict_to_undetermined():
    """No verdict reached is a state of its own, not evidence-insufficiency."""
    checked = rel.check_pair('', '')
    assert checked['verdict'] == 'undetermined'
    assert checked['legacy'] is False


# --- the prompt -------------------------------------------------------------

def test_the_prompt_carries_both_vocabularies_and_the_rule_joining_them():
    lines = '\n'.join(rel.prompt_lines())
    for key in rel.VERDICTS:
        assert key in lines
    for key in rel.DISAGREEMENT_TYPES:
        assert key in lines
    # The rule matters more than the lists: a model given two lists will pair
    # them wrongly unless told which pairs are impossible.
    assert '不得' in lines


# --- intra-paper edges ------------------------------------------------------

NODES = [
    {'id': 'n1', 'type': 'claim', 'text': '作者主张。'},
    {'id': 'n2', 'type': 'evidence', 'text': '数据显示。'},
    {'id': 'n3', 'type': 'qualification', 'text': '只在小样本下成立。'},
]


def graph():
    return ag.build(NODES, [])


def test_edges_are_added_over_the_nodes_that_exist():
    result = ag.add_edges(graph(), [
        {'from': 'n2', 'to': 'n1', 'relation': 'supports', 'why': '数据支持主张'}])
    assert len(result['edges']) == 1
    edge = result['edges'][0]
    assert edge['relation'] == 'supports'
    assert edge['why'] == '数据支持主张'
    # An edge the tool inferred is the tool's, not the author's.
    assert edge['attribution'] == 'system_synthesis'


def test_an_edge_to_a_node_outside_the_graph_is_refused():
    warnings = []
    result = ag.add_edges(graph(), [{'from': 'n1', 'to': 'ghost', 'relation': 'supports'}],
                          warnings=warnings)
    assert result['edges'] == []
    assert warnings


def test_a_self_referencing_edge_is_refused():
    warnings = []
    result = ag.add_edges(graph(), [{'from': 'n1', 'to': 'n1', 'relation': 'supports'}],
                          warnings=warnings)
    assert result['edges'] == []
    assert warnings


def test_not_comparable_is_refused_as_an_edge():
    warnings = []
    result = ag.add_edges(graph(), [{'from': 'n1', 'to': 'n2',
                                     'relation': 'not_comparable'}], warnings=warnings)
    assert result['edges'] == []
    assert warnings


def test_two_revision_layers_on_one_pair_are_refused():
    """They answer the same question, so two of them is a contradiction."""
    warnings = []
    result = ag.add_edges(graph(), [
        {'from': 'n1', 'to': 'n3', 'relation': 'refines'},
        {'from': 'n1', 'to': 'n3', 'relation': 'extends'}], warnings=warnings)
    assert len(result['edges']) == 1
    assert result['edges'][0]['relation'] == 'refines'
    assert any('改动层次' in w for w in warnings)


def test_two_different_relations_between_the_same_pair_are_kept():
    """A claim can both support and qualify another."""
    result = ag.add_edges(graph(), [
        {'from': 'n2', 'to': 'n1', 'relation': 'supports'},
        {'from': 'n3', 'to': 'n1', 'relation': 'qualifies'}])
    assert len(result['edges']) == 2


def test_no_edges_is_a_result_not_a_failure():
    """A paper whose claims stand alone yields none, and that is fine."""
    result = ag.add_edges(graph(), [], warnings=[])
    assert result['edges'] == []
    assert result['nodes'], 'the nodes must survive'


def test_adding_edges_to_an_empty_graph_changes_nothing():
    empty = ag.build([], [])
    assert ag.add_edges(empty, [{'from': 'a', 'to': 'b', 'relation': 'supports'}]) == empty


def test_the_prompt_shows_nodes_without_their_attribution():
    """Showing which claims are 'ours' invites relating the attributions
    rather than the claims."""
    rows = ag.relation_prompt(ag.build(NODES, [])['nodes'])
    assert rows
    for row in rows:
        assert set(row) == {'id', 'type', 'text'}
