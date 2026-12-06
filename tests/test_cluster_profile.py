"""Naming a partition.

The bar for a name is low on purpose: it is a line that lets someone decide
whether to look inside. These tests hold that line — every partition gets a
name, the wording does not overclaim, and a partition the model could not
name still gets something readable rather than a blank.
"""
import numpy as np
import pytest

from paper_roulette import cluster_profile as cp


PAPERS = [
    {'key': 'AAAA0001', 'title': 'Memory Is Not a Recording', 'year': 2024,
     'journal': 'J', 'tags': ['memory'], 'abstract': 'How memory works in reading.'},
    {'key': 'BBBB0002', 'title': 'Modelling Other Minds', 'year': 2023,
     'journal': 'J', 'tags': ['cognition'], 'abstract': 'Models of other minds.'},
]


# --- what the model is told --------------------------------------------------

def test_the_task_says_every_partition_gets_a_name():
    task, _ = cp.prompts()
    assert '每个分区都要有名字' in task


def test_the_task_says_the_name_is_a_rough_direction():
    task, _ = cp.prompts()
    assert '不需要经得起推敲' in task or '不需要' in task


def test_the_task_asks_for_a_hedged_phrasing():
    """「大致在讨论」 rather than 「该分区的主题是」."""
    task, _ = cp.prompts()
    assert '大致在讨论' in task


def test_the_task_allows_saying_the_papers_have_little_in_common():
    task, _ = cp.prompts()
    assert '没有共同点' in task or '不同方向' in task


def test_the_task_confines_the_evidence_level():
    task, _ = cp.prompts()
    assert 'evidence_backed' in task and 'partially_supported' in task


def test_the_shape_is_a_json_object():
    _, shape = cp.prompts()
    assert 'topic_label' in shape and 'json' in shape.lower()


# --- choosing what to show the model ----------------------------------------

def test_representative_papers_come_from_the_partition():
    matrix = np.eye(6, dtype=np.float32)
    keys = ['K%d' % index for index in range(6)]
    labels = np.array([0, 0, 0, 1, 1, 1])
    chosen = cp.representative_papers(matrix, keys, labels, 1)
    assert chosen
    assert set(chosen) <= {'K3', 'K4', 'K5'}


def test_a_single_paper_partition_still_yields_a_paper():
    matrix = np.eye(3, dtype=np.float32)
    keys = ['A', 'B', 'C']
    labels = np.array([0, 1, 1])
    assert cp.representative_papers(matrix, keys, labels, 0) == ['A']


def test_representative_papers_cap_at_the_limit():
    matrix = np.eye(10, dtype=np.float32)
    keys = ['K%d' % index for index in range(10)]
    labels = np.zeros(10, dtype=int)
    chosen = cp.representative_papers(matrix, keys, labels, 0, limit=6)
    assert len(chosen) <= 6


def test_an_empty_partition_yields_nothing():
    matrix = np.eye(2, dtype=np.float32)
    assert cp.representative_papers(matrix, ['A', 'B'], np.array([0, 0]), 5) == []


def test_the_input_carries_titles_tags_and_abstracts():
    data = cp.build_profile_input(0, 2, PAPERS)
    assert data['partition'] == 1
    assert data['paper_count'] == 2
    assert data['papers'][0]['title'] == 'Memory Is Not a Recording'
    assert data['papers'][0]['tags'] == ['memory']
    assert 'abstract' in data['papers'][0]


def test_a_wide_partition_is_flagged_as_wide():
    data = cp.build_profile_input(0, 10, PAPERS, spread=0.6)
    assert 'internal_spread' in data
    assert 'note' in data


def test_a_tight_partition_is_not_flagged():
    data = cp.build_profile_input(0, 10, PAPERS, spread=0.05)
    assert 'note' not in data


# --- reading the answer -------------------------------------------------------

def test_a_normal_answer_is_kept():
    profile = cp.normalise({'topic_label': '这组论文大致在讨论记忆',
                            'summary': '关于记忆。', 'keywords': ['记忆', '阅读'],
                            'coherence': 0.5, 'evidence_level': 'evidence_backed'},
                           0, 4)
    assert profile['topic_label'] == '这组论文大致在讨论记忆'
    assert profile['keywords'] == ['记忆', '阅读']
    assert profile['coherence'] == 0.5
    assert profile['evidence_level'] == 'evidence_backed'
    assert profile['partition'] == 1
    assert profile['paper_count'] == 4


def test_a_refused_name_still_produces_something_readable():
    """A partition the interface cannot name is one the user cannot read."""
    profile = cp.normalise({'topic_label': '', 'summary': ''}, 2, 7)
    assert profile['topic_label']
    assert '3' in profile['topic_label']
    assert '7' in profile['topic_label']


def test_an_empty_answer_still_produces_a_name():
    profile = cp.normalise({}, 0, 3)
    assert profile['topic_label']


def test_a_claim_stronger_than_the_bibliography_allows_is_downgraded():
    """A name read off titles and tags is not a verified finding."""
    profile = cp.normalise({'topic_label': 'X', 'evidence_level': 'speculative'}, 0, 2)
    assert profile['evidence_level'] == 'partially_supported'


def test_a_missing_evidence_level_defaults_to_the_weaker_one():
    profile = cp.normalise({'topic_label': 'X'}, 0, 2)
    assert profile['evidence_level'] == 'partially_supported'


def test_coherence_is_clamped():
    assert cp.normalise({'coherence': 5}, 0, 2)['coherence'] == 1.0
    assert cp.normalise({'coherence': -3}, 0, 2)['coherence'] == 0.0
    assert cp.normalise({'coherence': 'not a number'}, 0, 2)['coherence'] == 0.0


def test_keywords_are_capped():
    profile = cp.normalise({'topic_label': 'X', 'keywords': ['a', 'b', 'c', 'd', 'e', 'f', 'g']},
                           0, 2)
    assert len(profile['keywords']) == 6


def test_the_uncertainty_is_kept():
    profile = cp.normalise({'topic_label': 'X', 'uncertainty': '题录太少'}, 0, 2)
    assert profile['uncertainty'] == '题录太少'


# --- the wrong model output ---------------------------------------------------

def test_an_answer_wrapped_in_prose_is_read():
    assert cp.parse_answer('here you go: {"topic_label": "X"} done')['topic_label'] == 'X'


def test_plain_json_is_read():
    assert cp.parse_answer('{"a": 1}') == {'a': 1}


def test_nonsense_yields_an_empty_object():
    assert cp.parse_answer('no json here') == {}
    assert cp.parse_answer('') == {}


# --- caching ------------------------------------------------------------------

def test_the_cache_key_follows_the_partition_members():
    """Cluster numbers move when the parameters change."""
    one = cp.profile_cache_key('fp', 8, 'umap', 'kmeans', 3, ['A', 'B'], cp.PROMPT_VERSION, 'm')
    two = cp.profile_cache_key('fp', 8, 'umap', 'kmeans', 3, ['A', 'C'], cp.PROMPT_VERSION, 'm')
    assert one != two


def test_the_cache_key_follows_the_corpus():
    one = cp.profile_cache_key('fp1', 8, 'umap', 'kmeans', 3, ['A'], cp.PROMPT_VERSION, 'm')
    two = cp.profile_cache_key('fp2', 8, 'umap', 'kmeans', 3, ['A'], cp.PROMPT_VERSION, 'm')
    assert one != two


def test_the_cache_key_follows_the_parameters_and_the_model():
    base = dict(corpus_fingerprint='fp', k=8, method='umap', cluster_mode='kmeans',
                cluster_id=3, member_keys=['A'], prompt_version=cp.PROMPT_VERSION, model='m')
    one = cp.profile_cache_key(**base)
    assert cp.profile_cache_key(**(base | {'k': 12})) != one
    assert cp.profile_cache_key(**(base | {'model': 'other'})) != one
    assert cp.profile_cache_key(**(base | {'prompt_version': 'v2'})) != one


def test_the_same_partition_gives_the_same_key():
    """Member order must not matter, or the cache never hits."""
    one = cp.profile_cache_key('fp', 8, 'umap', 'kmeans', 3, ['A', 'B'], cp.PROMPT_VERSION, 'm')
    two = cp.profile_cache_key('fp', 8, 'umap', 'kmeans', 3, ['B', 'A'], cp.PROMPT_VERSION, 'm')
    assert one == two


# --- the user owns the name ---------------------------------------------------

def test_an_edit_keeps_the_users_wording():
    profile = cp.normalise({'topic_label': '模型给的名字', 'summary': '模型的说明'}, 0, 3)
    edited = cp.merge_user_edit(profile, {'topic_label': '我改的名字'})
    assert edited['topic_label'] == '我改的名字'
    assert edited['edited_by_user'] is True


def test_an_edit_leaves_the_fields_it_does_not_touch():
    profile = cp.normalise({'topic_label': '模型的', 'summary': '模型的说明',
                            'keywords': ['a']}, 0, 3)
    edited = cp.merge_user_edit(profile, {'topic_label': '我改的'})
    assert edited['summary'] == '模型的说明'
    assert edited['keywords'] == ['a']


def test_an_empty_edit_does_not_wipe_the_name():
    profile = cp.normalise({'topic_label': '模型的'}, 0, 3)
    edited = cp.merge_user_edit(profile, {'topic_label': '   '})
    assert edited['topic_label'] == '模型的'
