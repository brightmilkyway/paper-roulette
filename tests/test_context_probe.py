"""Measuring how much input the configured endpoint actually accepts.

The point of the probe is not "did it answer" — several gateways accept an
oversized request, return 200, and silently drop the middle. So the probe buries
three markers at roughly 5%, 50% and 95% of a payload and asks the model to read
them back. Only a reply carrying all three proves the whole payload arrived.

These tests use a stub client: a real probe costs money and depends on a live
service, which a test must not require.
"""
import json

import httpx
import pytest

from paper_roulette.analysis import Analyzer, AnalysisError

MARKERS = ('A7K2', 'B9M4', 'C3P8')


def analyzer_replying(reply_for):
    """An analyzer whose HTTP layer answers each request via `reply_for`."""
    seen = []

    def handler(request):
        body = json.loads(request.content)
        user = body['messages'][-1]['content']
        data = json.loads(user)
        seen.append(len(data.get('text') or ''))
        content = reply_for(len(data.get('text') or ''), data.get('text') or '')
        return httpx.Response(200, json={
            'choices': [{'finish_reason': 'stop',
                         'message': {'content': json.dumps({'seen': content})}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    analyzer = Analyzer(client=client, environ={
        'PAPER_ROULETTE_AI_BASE_URL': 'https://mock.invalid/v1',
        'PAPER_ROULETTE_AI_API_KEY': 'k'})
    return analyzer, seen


def all_markers(size, text):
    return [m for m in MARKERS if m in text]


def test_a_service_that_reads_everything_reports_the_largest_size():
    analyzer, seen = analyzer_replying(all_markers)
    result = analyzer.probe_context(sizes=(4_000, 8_000, 16_000))
    assert result['ok'] is True
    assert result['detected'] >= 16_000
    assert [row['outcome'] for row in result['tried']] == ['ok', 'ok', 'ok']
    # And it really sent payloads that grow.
    assert seen == sorted(seen)


def test_a_service_that_drops_the_middle_is_caught_even_though_it_answers():
    """This is the failure the probe exists for: HTTP 200, answer present, and
    the middle of the payload gone."""
    def reply(size, text):
        # Reads the tail marker only — the classic silent truncation.
        return ['C3P8']

    analyzer, _ = analyzer_replying(reply)
    result = analyzer.probe_context(sizes=(4_000, 8_000))
    assert result['ok'] is False
    assert result['detected'] == 0
    assert result['tried'][0]['outcome'] == 'truncated'
    # And it stopped at the first failure rather than claiming the next size.
    assert len(result['tried']) == 1


def test_the_probe_can_measure_past_the_configured_ceiling():
    """Otherwise it can only ever confirm the number it was given, and raising
    the ceiling would be impossible to inform."""
    analyzer, seen = analyzer_replying(all_markers)
    analyzer.limits = analyzer.limits.__class__(input_chars='4000')
    result = analyzer.probe_context(sizes=(8_000, 16_000))
    assert result['ok'] is True, result
    assert max(seen) >= 8_000
    # The guard is put back afterwards.
    assert analyzer.limits.input_limit == 4_000


def test_the_probe_reports_what_it_cost():
    """It spends real money on the user's own account, so it says how much."""
    analyzer, _ = analyzer_replying(all_markers)
    result = analyzer.probe_context(sizes=(4_000, 8_000))
    assert 'cost_note' in result
    assert '字符' in result['cost_note']


def test_a_transport_error_stops_the_probe_and_is_reported():
    def handler(request):
        raise httpx.ConnectError('no route', request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    analyzer = Analyzer(client=client, environ={
        'PAPER_ROULETTE_AI_BASE_URL': 'https://mock.invalid/v1',
        'PAPER_ROULETTE_AI_API_KEY': 'k'})
    result = analyzer.probe_context(sizes=(4_000,))
    assert result['ok'] is False
    assert result['tried'][0]['outcome'] == 'error'


def test_an_unconfigured_endpoint_is_refused_before_any_call():
    analyzer = Analyzer(environ={})
    analyzer._settings = analyzer._settings.__class__(problem='未配置 AI 服务地址。')
    result = analyzer.probe_context()
    assert result['ok'] is False
    assert '未配置' in result['message']
