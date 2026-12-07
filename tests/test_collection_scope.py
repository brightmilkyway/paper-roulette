"""One meaning for "a Zotero collection".

The draw mode expanded a collection to include everything under it, and the
corpus registry matched the collection's own key only. So the same word
meant two different sets of papers depending on which feature asked.

In this library that is not a small difference: the top-level collection
`01_Knowledge` holds no papers directly — it is a container — and 729 under
it. Building a corpus from it used to produce an empty collection.
"""
import pytest

from paper_roulette.sources import expand_collection_keys

COLLECTIONS = [
    {'key': 'PARENT01', 'name': 'Parent', 'parentCollection': False},
    {'key': 'CHILD001', 'name': 'Child', 'parentCollection': 'PARENT01'},
    {'key': 'CHILD002', 'name': 'Child two', 'parentCollection': 'PARENT01'},
    {'key': 'GRANDCH1', 'name': 'Grandchild', 'parentCollection': 'CHILD001'},
    {'key': 'OTHER001', 'name': 'Elsewhere', 'parentCollection': False},
]


def test_a_collection_includes_everything_under_it():
    scope = expand_collection_keys({'PARENT01'}, COLLECTIONS)
    assert scope == {'PARENT01', 'CHILD001', 'CHILD002', 'GRANDCH1'}


def test_a_child_includes_its_own_children():
    scope = expand_collection_keys({'CHILD001'}, COLLECTIONS)
    assert scope == {'CHILD001', 'GRANDCH1'}


def test_an_unrelated_collection_is_not_pulled_in():
    scope = expand_collection_keys({'PARENT01'}, COLLECTIONS)
    assert 'OTHER001' not in scope


def test_siblings_are_not_included():
    scope = expand_collection_keys({'CHILD001'}, COLLECTIONS)
    assert 'CHILD002' not in scope


def test_several_collections_expand_together():
    scope = expand_collection_keys({'PARENT01', 'OTHER001'}, COLLECTIONS)
    assert scope == {'PARENT01', 'CHILD001', 'CHILD002', 'GRANDCH1', 'OTHER001'}


def test_an_empty_name_expands_to_nothing():
    assert expand_collection_keys(set(), COLLECTIONS) == set()
    assert expand_collection_keys({'', '  '}, COLLECTIONS) == set()


def test_a_leaf_collection_is_just_itself():
    assert expand_collection_keys({'OTHER001'}, COLLECTIONS) == {'OTHER001'}


def test_a_missing_tree_does_not_lose_the_named_collection():
    """Without the tree, the named collection still resolves."""
    assert expand_collection_keys({'PARENT01'}, None) == {'PARENT01'}


def test_a_collection_that_points_at_itself_terminates():
    """A malformed tree must not loop forever."""
    looped = [{'key': 'A', 'parentCollection': 'B'}, {'key': 'B', 'parentCollection': 'A'}]
    assert expand_collection_keys({'A'}, looped) == {'A', 'B'}
