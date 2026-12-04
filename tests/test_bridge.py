"""Bridge Lab: the manual hypothesis workspace (ADR-006, MVP).

The MVP is manual on purpose: the user writes the hypothesis and points at
both sides' papers. These tests pin the parts that would otherwise rot — the
verdict vocabulary, the transformation vocabulary, the store round-trip, and
the question the bridge hands to a batch review.
"""
import json

import pytest

from paper_roulette import bridge
from paper_roulette.bridge import BridgeError
from paper_roulette.store import Store


def payload(**overrides):
    data = {
        'title': '从叙事学的"视角"到认知科学的"框架"',
        'hypothesis': '认知诗学里用来分析叙述者视角的框架，可能可以用在分析大模型生成文本的叙述结构上，'
                      '因为两者都在处理"谁在说、从哪里看"这个问题。',
        'source_domain': '认知诗学 / 叙事学',
        'target_domain': '计算文学 / 大模型文本分析',
        'source_keys': ['AAAA0001', 'BBBB0002'],
        'target_keys': ['CCCC0003'],
        'mappings': [{
            'source_slot': 'agent',
            'target_slot': 'agent',
            'verdict': 'functional_analogy',
            'transformation': 'concept_substituted',
            'rationale': '叙述者是文本内的说话者；模型生成的文本里，说话者是模拟出来的。',
            'source_key': 'AAAA0001',
            'target_key': 'CCCC0003',
        }],
    }
    data.update(overrides)
    return data


def test_valid_bridge_passes():
    result = bridge.validate_bridge(payload())
    assert result['title'].startswith('从叙事学')
    assert result['status'] == 'pending'
    assert result['source_keys'] == ['AAAA0001', 'BBBB0002']
    assert result['mappings'][0]['verdict'] == 'functional_analogy'


def test_a_bridge_needs_both_sides():
    with pytest.raises(BridgeError) as error:
        bridge.validate_bridge(payload(source_keys=[]))
    assert error.value.code == 'missing_source'
    with pytest.raises(BridgeError) as error:
        bridge.validate_bridge(payload(target_keys=[]))
    assert error.value.code == 'missing_target'


def test_a_bridge_needs_a_hypothesis():
    with pytest.raises(BridgeError) as error:
        bridge.validate_bridge(payload(hypothesis='  '))
    assert error.value.code == 'missing_hypothesis'


def test_every_mapping_needs_a_verdict_and_a_transformation():
    with pytest.raises(BridgeError) as error:
        bridge.validate_bridge(payload(mappings=[{'verdict': 'structural_correspondence'}]))
    assert error.value.code == 'invalid_transformation'
    with pytest.raises(BridgeError) as error:
        bridge.validate_bridge(payload(mappings=[{'transformation': 'unchanged'}]))
    assert error.value.code == 'invalid_verdict'
    with pytest.raises(BridgeError) as error:
        bridge.validate_bridge(payload(mappings=[{'verdict': 'looks_similar',
                                                   'transformation': 'unchanged'}]))
    assert error.value.code == 'invalid_verdict'


def test_status_is_one_of_three():
    for status in bridge.BRIDGE_STATUSES:
        assert bridge.validate_bridge(payload(status=status))['status'] == status
    with pytest.raises(BridgeError) as error:
        bridge.validate_bridge(payload(status='maybe'))
    assert error.value.code == 'invalid_status'


def test_counterexample_is_a_verdict_not_a_failure():
    data = bridge.validate_bridge(payload(mappings=[{
        'source_slot': 'process', 'target_slot': 'process',
        'verdict': 'counterexample_found', 'transformation': 'not_transferable'}]))
    assert data['mappings'][0]['verdict'] == 'counterexample_found'
    assert bridge.VERDICT_LABELS['counterexample_found'] == '已发现反例，不建议迁移'


def test_the_five_verdicts_and_six_transformations_are_complete():
    assert len(bridge.MAPPING_VERDICTS) == 5
    assert len(bridge.MAPPING_TRANSFORMATIONS) == 6
    assert set(bridge.VERDICT_LABELS) == set(bridge.MAPPING_VERDICTS)
    assert set(bridge.TRANSFORMATION_LABELS) == set(bridge.MAPPING_TRANSFORMATIONS)


def test_only_well_formed_keys_are_kept():
    data = bridge.validate_bridge(payload(source_keys=['AAAA0001', 'not-a-key', 'BBBB0002']))
    assert data['source_keys'] == ['AAAA0001', 'BBBB0002']


def test_the_review_question_carries_the_hypothesis_and_the_mappings():
    question = bridge.review_question(bridge.validate_bridge(payload()))
    assert '检验' in question
    assert '视角' in question
    assert '叙事学' in question and '计算文学' in question
    # The verdict and the transformation both travel with it.
    assert '功能类比' in question
    assert '概念替换' in question
    assert '反例' in question


def test_store_round_trip(tmp_path):
    store = Store(tmp_path / 'd.sqlite')
    saved = store.save_bridge(payload())
    assert saved['id']
    assert saved['status'] == 'pending'
    assert saved['source_keys'] == ['AAAA0001', 'BBBB0002']
    assert saved['mappings'][0]['verdict'] == 'functional_analogy'

    fetched = store.bridge(saved['id'])
    assert fetched['title'] == saved['title']
    assert fetched['mappings'][0]['rationale'].startswith('叙述者')

    listed = store.bridges()
    assert len(listed) == 1
    assert listed[0]['mappings'][0]['transformation'] == 'concept_substituted'


def test_store_update_keeps_the_same_id(tmp_path):
    store = Store(tmp_path / 'd.sqlite')
    saved = store.save_bridge(payload())
    updated = store.save_bridge(payload(id=saved['id'], status='refuted', notes='有反例'))
    assert updated['id'] == saved['id']
    assert updated['status'] == 'refuted'
    assert updated['notes'] == '有反例'
    assert len(store.bridges()) == 1


def test_a_refuted_bridge_is_kept_not_deleted(tmp_path):
    """A refuted hypothesis is a result: it has to stay on the record."""
    store = Store(tmp_path / 'd.sqlite')
    saved = store.save_bridge(payload(status='refuted'))
    assert store.bridge(saved['id'])['status'] == 'refuted'
    assert bridge.STATUS_LABELS['refuted'] == '已否定'


def test_summary_counts_the_verdicts(tmp_path):
    store = Store(tmp_path / 'd.sqlite')
    saved = store.save_bridge(payload(mappings=[
        {'verdict': 'structural_correspondence', 'transformation': 'unchanged'},
        {'verdict': 'counterexample_found', 'transformation': 'not_transferable'},
    ]))
    summary = bridge.bridge_summary(saved)
    assert summary['mapping_count'] == 2
    assert summary['verdicts']['counterexample_found'] == 1
    assert summary['has_counterexample'] is True
    assert summary['status_label'] == '待验证'


def test_store_requires_title_and_hypothesis(tmp_path):
    store = Store(tmp_path / 'd.sqlite')
    with pytest.raises(ValueError):
        store.save_bridge({'title': '', 'hypothesis': 'x'})
    with pytest.raises(ValueError):
        store.save_bridge({'title': 'x', 'hypothesis': ''})
