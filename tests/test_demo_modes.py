"""The demo library has to support every draw mode.

Demo mode is what a first-time user sees. A mode that works against the real
library but fails here is a mode nobody discovers.
"""
import pytest

from paper_roulette.demo import DemoGateway


def test_the_demo_library_answers_the_two_tail_query():
    """Without this the "similar and dissimilar" draw was a 500 in demo mode."""
    gateway = DemoGateway()
    result = gateway.semantic_tails('一个想法', tail=5)
    assert result['similar_tail']
    assert result['dissimilar_tail']
    assert len(result['similar_tail']) == 5
    assert result['scored_items'] == len(DemoGateway().items())


def test_the_two_tails_are_different_papers():
    gateway = DemoGateway()
    result = gateway.semantic_tails('一个想法', tail=5)
    near = {row['key'] for row in result['similar_tail']}
    far = {row['key'] for row in result['dissimilar_tail']}
    assert near != far


def test_the_demo_distances_are_deterministic():
    first = DemoGateway().semantic_tails('同一个想法', tail=3)
    second = DemoGateway().semantic_tails('同一个想法', tail=3)
    assert first['similar_tail'] == second['similar_tail']
    assert first['dissimilar_tail'] == second['dissimilar_tail']


def test_the_demo_query_must_say_something():
    from paper_roulette.zotero import IntegrationError
    with pytest.raises(IntegrationError):
        DemoGateway().semantic_tails('   ')


def test_the_demo_query_cannot_reach_another_library():
    from paper_roulette.zotero import IntegrationError
    with pytest.raises(IntegrationError):
        DemoGateway().semantic_tails('一个想法', allowed_keys=['ZZZZ9999'])


def test_the_demo_says_the_distances_are_synthetic():
    """A distance made of hashes must not be presented as a real measurement."""
    result = DemoGateway().semantic_tails('一个想法', tail=3)
    assert any('不反映真实语义' in warning for warning in result['warnings'])


def test_the_demo_library_has_a_range_of_types():
    """The type picker has to show more than one row in demo mode."""
    from collections import Counter
    counts = Counter(paper.get('item_type') for paper in DemoGateway().items())
    assert len(counts) >= 3, counts


def test_the_demo_library_has_tags_for_the_word_cloud():
    from collections import Counter
    tags = Counter()
    for paper in DemoGateway().items():
        for tag in paper.get('tags') or []:
            tags[tag] += 1
    assert len(tags) >= 20, len(tags)
