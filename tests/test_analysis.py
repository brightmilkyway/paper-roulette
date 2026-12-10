import json
from pathlib import Path

import httpx
import pytest

from paper_roulette.analysis import (
    AnalysisError, Analyzer, BATCH_HEADINGS, MAX_INPUT_CHARS, MAX_RESPONSE_BYTES,
    PAPER_HEADINGS, CHECK_SECTION, _endpoint,
)


@pytest.fixture
def settings(monkeypatch, tmp_path):
    # Never consult the real home or keys, and never reach a real endpoint.
    monkeypatch.setattr(Path, 'home', classmethod(lambda cls: tmp_path))
    root = tmp_path / '.dsh'
    (root / 'profiles' / 'web').mkdir(parents=True)
    (root / 'profiles' / 'web' / 'cordis.patch.yml').write_text(
        '- id: llm\n  config:\n    providers:\n      deepseek-backup:\n'
        '        apiKeyEnv: RENAMED_KEY\n        baseURL: https://mock.invalid\n', encoding='utf-8')
    (root / '.credentials.yaml').write_text('refs:\n  RENAMED_KEY: test-secret-value\n', encoding='utf-8')
    return root


def citation(key='A', quote='A useful finding', page=1, source='pdf'):
    return {'key': key, 'quote': quote, 'page': page, 'source': source}


def claim(text='The authors report a finding.', kind='source', refs=None):
    return {'text': text, 'kind': kind, 'evidence': [citation()] if refs is None else refs}


def report(headings=PAPER_HEADINGS, claims=None):
    return {'sections': [{'heading': h, 'claims': [claim()] if claims is None else claims} for h in headings]}


#: The step names the mock structure reports, and the headings the mock
#: final answer uses. They have to agree: the final call is asked for these
#: headings by name, and a mismatch would silently fall back to the
#: "not enough material" claim in every section.
MOCK_STEPS = (('提出研究问题', 'questioning'), ('报告发现', 'evidencing'),
              ('与既有工作对照', 'contesting'))


def structure(steps=None):
    """A structure answer. The pages must be ones the evidence contains."""
    if steps is None:
        steps = [{'name': name, 'pages': [1], 'role': role, 'does': '这一步做了什么。'}
                 for name, role in MOCK_STEPS]
    return {'is_structured': True, 'steps': steps}


def stage_handler(payload):
    """Answer the stage this request belongs to.

    The stage is read from the task text rather than from a call counter,
    because a retry makes the counter lie about which stage is running.
    """
    messages = json.dumps(payload.get('messages'), ensure_ascii=False)
    # Each marker is a phrase only that stage uses. Matching on 还原 alone
    # would catch the final task too, which says the structure has already
    # been reconstructed.
    if '摘取最多' in messages:
        return response({'claims': [claim()]})
    if '你要还原' in messages:
        return response(structure())
    if '互相独立' in messages:
        return response(classification())
    if '不要给总分' in messages:
        return response(evaluation())
    if '存在哪些关系' in messages:
        return response({'edges': []})
    # The narrative layer: a plan, then prose written against it. The write
    # marker is checked first because the write task quotes the plan it was
    # given, so it also contains the word the plan marker matches on.
    if '按给定的论述规划写正文' in messages:
        return response(narrative_paragraphs())
    if '论述规划' in messages:
        return response(narrative_plan())
    return response(report(headings=tuple(name for name, _ in MOCK_STEPS) + (CHECK_SECTION,)))


def narrative_plan():
    """A plan over the claims the mock report actually has.

    The mock report carries one claim, so the plan uses one beat. An earlier
    version of this fixture assigned a second beat to `s1.c2`, which does not
    exist — and the planner correctly refused the whole plan, because a plan may
    not introduce claims. The fixture was wrong, not the check.
    """
    return {'central_question': 'What changes in this paper?',
            'thesis': 'The paper argues that the setting changes the result.',
            'discourse_mode': 'reconstruct the argument in the paper’s own order',
            'beats': [{'id': 'b1', 'purpose': 'state the question and the answer',
                       'move': 'frame', 'claims': ['s1.c1'], 'after': 'then',
                       'ends_with': 'the reader knows what is being claimed'}],
            'uncertainties': [], 'limitations': []}


def narrative_paragraphs():
    """Prose that cites only the claims the fixture plan assigned."""
    return {'paragraphs': [
        {'beat': 'b1',
         'text': 'The paper asks what changes when the setting changes, and answers that '
                 'the setting is what carries the effect. That answer is stated early and '
                 'the rest of the paper works out what follows from it, without extending '
                 'the claim further than the material allows.',
         'claim_refs': ['s1.c1']},
    ]}


def classification():
    """A three-axis answer. One axis carries two labels on purpose.

    A single label per axis would not test the thing the axes exist for: that
    a paper can be more than one kind of thing at once.
    """
    return {'document_genres': [{'label': 'research_article', 'confidence': 0.9},
                                {'label': 'conference_paper', 'confidence': 0.4}],
            'knowledge_operations': [{'label': 'empirical_testing', 'confidence': 0.8}],
            'evidence_regimes': [{'label': 'statistical', 'confidence': 0.7}],
            'research_profiles': [{'profile': 'empirical', 'confidence': 0.85}]}


def evaluation():
    """An evaluation answer covering the empirical dimensions."""
    return {'dimensions': [
        {'key': key, 'verdict': 'partial', 'reason': '演示性判断。', 'evidence': []}
        for key in ('design_quality', 'measurement_validity', 'robustness', 'bias_risk')]}


def response(data, *, finish='stop', usage=None):
    return httpx.Response(200, json={
        'choices': [{'message': {'content': json.dumps(data)}, 'finish_reason': finish}],
        'usage': usage or {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15,
                           'prompt_tokens_details': {'cached_tokens': 2}},
    })


def analyzer(handler, env=None):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return Analyzer(client=client, environ={} if env is None else env)


def paper(key='A'):
    return {'key': key, 'title': 'Test paper', 'authors': ['Author'], 'year': 2026}


def evidence(text='A useful\n finding is reported.'):
    return {'key': 'A', 'coverage': 'fulltext', 'pages': [{'page': 1, 'text': text, 'label': 'printed 99'}],
            'abstract': '', 'total_pages': 1, 'warnings': [], 'fingerprint': 'hash'}


def test_status_loads_dynamic_key_reference_without_network_or_secret(settings):
    ai = analyzer(lambda r: pytest.fail('status must not call the network'))
    assert ai.status() == {'ready': True, 'provider': 'deepseek-backup', 'model': 'deepseek-flash',
                           'base_url': 'https://mock.invalid'}
    assert 'test-secret' not in json.dumps(ai.status())
    assert 'test-secret' not in repr(ai._settings)


@pytest.mark.parametrize('base,expected', [
    ('https://mock.invalid', 'https://mock.invalid/v1/chat/completions'),
    ('https://mock.invalid/v1', 'https://mock.invalid/v1/chat/completions'),
    ('https://mock.invalid/proxy', 'https://mock.invalid/proxy/v1/chat/completions'),
    ('https://mock.invalid/v1/chat/completions', 'https://mock.invalid/v1/chat/completions'),
])
def test_endpoint_normalization(base, expected):
    assert _endpoint(base) == expected


def test_environment_overrides_and_requests(settings):
    calls = []

    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload)
        assert str(request.url) == 'https://override.invalid/v1/chat/completions'
        assert request.headers['Authorization'] == 'Bearer override-secret'
        assert payload['model'] == 'test-model'
        assert payload['response_format'] == {'type': 'json_object'}
        # The stage order: extract (6000), structure (4000), classify (2000),
        # evaluate (3000), report (16000), relations (2500), then the narrative
        # layer: plan (3000) and write (8000).
        assert payload['max_tokens'] == {1: 6000, 2: 4000, 3: 2000, 4: 3000,
                                         5: 16000, 6: 2500, 7: 3000,
                                         8: 8000}.get(len(calls), 16000)
        assert sum(len(m['content']) for m in payload['messages']) <= MAX_INPUT_CHARS
        return stage_handler(payload)

    ai = analyzer(handler, {'PAPER_ROULETTE_AI_BASE_URL': 'https://override.invalid/v1/',
                            'PAPER_ROULETTE_AI_MODEL': 'test-model', 'PAPER_ROULETTE_AI_API_KEY': 'override-secret'})
    result = ai.analyze(paper(), evidence(), 'What changes?', related=[{'key': 'B', 'title': 'Related',
                                                                 'abstract': 'Secret related fulltext view'}])
    # Eight stages: extraction, structure, classification, evaluation, relations,
    # the report itself, then the narrative layer's plan and write.
    assert len(calls) == 8
    # The headings now come from the paper's own reconstructed structure.
    assert [s['heading'] for s in result['sections']] == [
        '提出研究问题', '报告发现', '与既有工作对照', CHECK_SECTION]
    assert [step['role'] for step in result['structure']] == ['questioning', 'evidencing', 'contesting']
    assert all(s['claims'][0]['kind'] == 'source' for s in result['sections'])
    ref = result['sections'][0]['claims'][0]['evidence'][0]
    assert ref['page'] == 1 and ref['verified'] is True
    assert 'label' not in ref
    assert 'Secret related fulltext view' not in json.dumps(calls)
    # Eight calls now: the six analysis stages plus the narrative plan and
    # write. The mock answers each with a fixed usage of 10 prompt / 2 cached.
    assert result['usage']['prompt_tokens'] == 80
    assert result['usage']['prompt_tokens_details']['cached_tokens'] == 16
    assert len(result['audit']['requests']) == 8
    assert 'override-secret' not in json.dumps(result)
    assert any('物理页' in w for w in result['warnings'])


def test_bad_citations_removed_and_unsupported_source_downgraded(settings):
    bad = [citation(quote='invented phrase'), citation(key='B'), citation(page=99),
           citation(page=True), citation(source='abstract', page=1), citation(quote='A')]
    calls = []

    def handler(request):
        calls.append(request)
        return response({'claims': [claim(refs=bad)]} if len(calls) == 1 else report(claims=[claim(refs=bad)]))

    result = analyzer(handler).analyze(paper(), evidence())
    for section in result['sections']:
        assert section['claims'][0]['kind'] == 'uncertain'
        assert section['claims'][0]['evidence'] == []
    assert any('无法' in w for w in result['warnings'])
    assert any('降为待核' in w for w in result['warnings'])


def test_whitespace_normalization_is_not_fuzzy_matching(settings):
    calls = []
    refs = [citation(quote='A useful\t finding'), citation(quote='a useful finding'),
            citation(quote='A useful finding.'), citation(quote='A useful ... finding')]

    def handler(request):
        calls.append(request)
        return response({'claims': [claim(refs=refs)]} if len(calls) == 1 else report(claims=[claim(refs=refs)]))

    result = analyzer(handler).analyze(paper(), evidence())
    assert result['sections'][0]['claims'][0]['evidence'] == [dict(citation(), verified=True)]


def test_abstract_only_is_explicit_and_has_no_fictional_pages(settings):
    calls = []
    refs = [citation(quote='Abstract statement', source='abstract', page=None), citation()]

    def handler(request):
        calls.append(request)
        return response({'claims': [claim(refs=refs)]} if len(calls) == 1 else report(claims=[claim(refs=refs)]))

    result = analyzer(handler).analyze(paper(), {'key': 'A', 'coverage': 'fulltext', 'pages': [],
                                              'abstract': 'Abstract statement with findings.'})
    assert result['coverage'] == 'abstract'
    assert any('未读取全文' in w for w in result['warnings'])
    assert result['sections'][0]['claims'][0]['evidence'][0]['page'] is None
    assert len(result['sections'][0]['claims'][0]['evidence']) == 1


def test_metadata_only_does_not_fake_source(settings):
    result = analyzer(lambda r: response(report())).analyze(paper(), {'key': 'A', 'pages': []})
    assert result['coverage'] == 'metadata'
    assert all(s['claims'][0]['kind'] == 'uncertain' for s in result['sections'])
    assert any('仅有元数据' in w for w in result['warnings'])


def test_large_source_chunking_caps_total_and_each_call(settings):
    calls, lengths = [], []

    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload)
        assert sum(len(m['content']) for m in payload['messages']) <= MAX_INPUT_CHARS
        data = json.loads(payload['messages'][1]['content'])
        if 'original_sources' in data:
            lengths.append(sum(len(item['text']) for item in data['original_sources']))
            return response({'claims': [claim(kind='uncertain', refs=[])]})
        return response(report(claims=[claim(kind='uncertain', refs=[])]))

    result = analyzer(handler).analyze(paper(), evidence('x' * 100_000))
    assert sum(lengths) == 90_000
    assert len(lengths) > 5
    assert max(lengths) < 16_000
    assert result['coverage'] == 'partial'
    assert any('90000' in w for w in result['warnings'])


@pytest.mark.parametrize('status', [402, 429, 400, 401, 403])
def test_nonretryable_http_status_does_not_loop_or_leak(settings, status):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(status, text='provider error test-secret-value')

    with pytest.raises(AnalysisError) as caught:
        analyzer(handler).analyze(paper(), evidence())
    # A 400 may be retried once, but only to drop the optional `thinking`
    # field; it must never become a retry loop.
    assert len(calls) <= 2
    assert str(status) in str(caught.value)
    assert 'test-secret-value' not in str(caught.value)
    assert 'test-secret-value' not in json.dumps(caught.value.audit)
    assert len(caught.value.audit['requests']) == len(calls)


def test_thinking_field_is_dropped_when_the_gateway_rejects_it(settings):
    """Some gateways spend the whole output budget on hidden reasoning and
    leave the answer truncated. The request asks for reasoning to be off; a
    gateway that does not know the field must not fail the stage."""
    calls = []

    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload)
        if 'thinking' in payload:
            return httpx.Response(400, json={'error': 'unknown field thinking'})
        task_text = str([m.get('content') for m in payload.get('messages', [])])
        if '摘取最多' in task_text:
            return response({'claims': [{'text': 'a claim', 'kind': 'source', 'evidence': []}]})
        if '你要还原' in task_text:
            return response(structure())
        return response(report(headings=tuple(name for name, _ in MOCK_STEPS) + (CHECK_SECTION,)))

    result = analyzer(handler).analyze(paper(), evidence())
    # A stage that asks for reasoning off carries the field on its first
    # attempt and drops it on the retry. A stage that wants reasoning — the
    # structure pass — never carries it at all.
    assert len(calls) >= 4
    dropped = [i for i, payload in enumerate(calls) if 'thinking' in payload]
    assert dropped, 'at least one stage should have asked for reasoning off'
    for index in dropped:
        assert calls[index + 1].get('thinking') is None, 'the retry should have dropped it'
    for payload in calls:
        if '你要还原' in str(payload.get('messages')):
            assert 'thinking' not in payload, 'the structure pass wants reasoning kept'
    assert result['sections']


def test_transient_status_retries_once_then_succeeds(settings, monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503)
        return stage_handler(json.loads(request.content))

    result = analyzer(handler).analyze(paper(), evidence())
    # Eight stages, plus the one retry after the 503.
    assert len(calls) == 9
    assert result['audit']['requests'][0]['http_status'] == 503


def test_timeout_retries_once_with_safe_audit(settings, monkeypatch):
    monkeypatch.setattr('paper_roulette.analysis.time.sleep', lambda seconds: None)
    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout('test-secret-value', request=request)

    with pytest.raises(AnalysisError) as caught:
        analyzer(handler).analyze(paper(), evidence())
    assert len(calls) == 2
    assert 'test-secret-value' not in json.dumps(caught.value.audit)
    assert 'test-secret-value' not in str(caught.value)


@pytest.mark.parametrize('mode', ['invalid_json', 'array', 'truncated', 'bad_schema', 'huge'])
def test_bad_model_response_rejected_without_repair_loop(settings, mode):
    """No stage keeps asking until the answer improves.

    The one exception is a JSON *syntax* slip, which is re-rolled once: measured
    2026-12-11, an extraction answer arrived complete and well-formed except for
    a single stray quote (`"page":9"`), and rejecting it outright killed a
    300-second analysis. An answer that parses but has the wrong shape is not
    re-rolled — the model understood the request and answered something else.
    """
    calls = []

    def handler(request):
        calls.append(request)
        if mode == 'invalid_json':
            return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': '{no'}}]})
        if mode == 'array':
            return response([])
        if mode == 'truncated':
            return response({'claims': []}, finish='length')
        if mode == 'bad_schema':
            return response({'claims': 'bad'})
        return httpx.Response(200, content=b'x' * (MAX_RESPONSE_BYTES + 1))

    with pytest.raises(AnalysisError) as caught:
        analyzer(handler).analyze(paper(), evidence())
    assert len(calls) == (2 if mode == 'invalid_json' else 1)
    assert len(caught.value.audit['requests']) == len(calls)


def test_a_json_syntax_slip_is_retried_once_at_the_call(settings):
    """Measured 2026-12-11: an extraction answer was complete but carried one
    stray quote (`"page":9"`). It arrived with finish_reason stop, so it was
    labelled truncated, and the caller's only recovery — split the chunk — did
    nothing for a one-page chunk. A 300-second analysis died on one character.

    Tested at `_call`, where the retry lives: the bad answer is re-rolled, never
    salvaged or repaired.
    """
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            bad = '{"claims":[{"text":"x","kind":"source","evidence":[{"key":"A","page":9","quote":"q"}]}]}'
            return httpx.Response(200, json={'choices': [
                {'finish_reason': 'stop', 'message': {'content': bad}}]})
        return response({'ok': True})

    requests = []
    result = analyzer(handler)._call('extract:1', {'x': 1}, 'task', requests)
    assert result == {'ok': True}
    assert len(calls) == 2
    assert requests[0]['error'] == 'malformed_json'
    assert requests[1].get('error') is None


def test_a_wrong_shaped_answer_is_not_retried(settings):
    """It parses; the model answered a different question. Asking again repeats it."""
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={'choices': [
            {'finish_reason': 'stop', 'message': {'content': '[]'}}]})

    requests = []
    with pytest.raises(AnalysisError):
        analyzer(handler)._call('extract:1', {'x': 1}, 'task', requests)
    assert len(calls) == 1


def test_audit_redacts_provider_echo_and_input_secret(settings):
    calls = []

    def handler(request):
        calls.append(request)
        content = {'claims': [claim(text='test-secret-value')]} if len(calls) == 1 else report(
            claims=[claim(text='test-secret-value')])
        return response(content)

    result = analyzer(handler).analyze(dict(paper(), title='test-secret-value'), evidence(), 'test-secret-value')
    assert 'test-secret-value' not in json.dumps(result)
    assert '[REDACTED]' in json.dumps(result)
    assert result['audit']['requests'][0]['request']['messages']


def make_card(key):
    ref = dict(citation(key), verified=True)
    return {'title': key, 'kind': 'paper', 'source_keys': [key], 'coverage': 'fulltext', 'warnings': [],
            'sections': [{'heading': '核心问题', 'claims': [claim(refs=[ref])]}]}


DIMENSION = {'name': '操作化方式', 'definition': 'A 与 B 把核心概念转成可观察量的方式不同',
            'output_format': '一句陈述', 'specificity': 5, 'tension': '测量工具不同'}


def schema_response():
    return {'dimensions': [DIMENSION], 'coverage_note': '可比性有限。'}


def dim_response(refs):
    return {'cells': [{'key': 'A', 'value': '用实验', 'evidence': refs[:1], 'status': 'grounded'}],
            'contrasts': [{'text': 'A 用实验，B 用语料统计，差别在于测量对象，这意味着两者不能直接互证。',
                           'pairs': [['A', 'B']], 'evidence': refs[:2],
                           'confidence': 'moderate', 'downgrades': ['relevance: 对象不同']}],
            'dimension_verdict': '两篇各用一类方法。'}


def triage_response():
    """The new verdict vocabulary: a verdict, and a reason for not-comparable.

    The old answer used a single `type` field carrying `scale_mismatch`. That
    word said *why* the pair could not be compared; the verdict is now
    `not_comparable` and the why travels separately.
    """
    return {'verdicts': [{'ref': 'dim1#1', 'verdict': 'not_comparable',
                          'not_comparable_reason': '测量对象不同',
                          'why': '测量对象不同', 'strength': 7, 'needs': '无'}]}


def argument_response():
    return {'argument': '两篇合起来覆盖了实验与语料两条路径。',
            'analytical_themes': [{'name': '双路径', 'text': '必须合起来才看到全貌。'}],
            'gaps': [{'text': '缺少跨语言的证据。', 'why_it_matters': '无法判断可推广性。'}],
            'unresolved': [{'text': '测量对象不同导致的不可比。', 'type': 'scale_mismatch'}]}


def comparability_response():
    """The comparability answer. A and B are comparable; that is the default
    case, and the tests that care about a blocked pair set their own."""
    return {'can_be_compared': True, 'basis': '两篇研究同一问题。',
            'pairs': [], 'note': ''}


def staged_handler(calls, *, assert_budget=True):
    """A model that answers each stage in turn.

    The stage is told apart by the task text where two stages send the same
    JSON shape: the comparability call and the dimension-discovery call both
    carry `papers` and nothing else.
    """
    def handler(request):
        payload = json.loads(request.content)
        data = json.loads(payload['messages'][1]['content'])
        task = json.dumps(payload['messages'], ensure_ascii=False)
        calls.append(payload)
        if assert_budget:
            assert sum(len(m['content']) for m in payload['messages']) <= MAX_INPUT_CHARS
        if '哪些之间可以比较' in task:
            return response(comparability_response())
        # The narrative layer for a batch report: plan, then prose. Checked
        # before the shapes below, because the write task quotes the plan and
        # would otherwise match on 'contrasts'.
        if '按给定的论述规划写正文' in task:
            return response({'paragraphs': [
                {'beat': 'b1',
                 'text': 'Comparing these papers turns on what each one treats as its unit '
                         'of evidence, and the difference is not a disagreement about facts '
                         'but about what would count as one.',
                 'claim_refs': ['A:s1.c1']}]})
        if '跨文献比较报告' in task and '论述规划' in task:
            return response({'central_question': 'What do these papers disagree about?',
                             'thesis': 'They do not disagree; they measure different things.',
                             'discourse_mode': 'compare by unit of evidence',
                             'beats': [{'id': 'b1', 'purpose': 'state the axis of comparison',
                                        'move': 'contrast', 'claims': ['A:s1.c1'],
                                        'after': 'then',
                                        'ends_with': 'the reader sees the axis'}],
                             'uncertainties': [], 'limitations': []})
        if '写法太整齐' in task:
            # The rewrite stage: return one rewritten sentence per input.
            return response({'claims': [('重写后：' + str(row.get('text') or ''))[:400]
                                        for row in data.get('claims') or []]})
        if 'papers' in data and 'contrasts' not in data and 'dimension' not in data and 'slices' not in data:
            return response(schema_response())
        if 'dimension' in data:
            refs = [dict(citation('A'), verified=True), dict(citation('B'), verified=True)]
            return response(dim_response(refs))
        if 'contrasts' in data and 'papers' in data:
            return response(argument_response())
        if 'contrasts' in data:
            return response(triage_response())
        return response(schema_response())
    return handler


def test_synthesis_discovers_dimensions_and_keeps_original_cards(settings):
    cards = [make_card(chr(65 + n)) for n in range(6)]
    calls = []
    result = analyzer(staged_handler(calls)).synthesize(cards, 'Where do these methods differ?')
    # Comparability, one schema call, one per dimension, then triage and
    # argument — plus the sameness rewrite (this fixture's canned contrasts
    # really are repetitive) and the narrative plan and write.
    assert len(calls) == 8, [json.loads(c['messages'][1]['content']).keys() for c in calls]
    stages = [row['stage'] for row in result['audit']['requests']]
    assert 'narrative:plan' in stages and 'narrative:write' in stages
    # The rewrite is a separate stage and is recorded as such.
    assert any(row['stage'] == 'synth:smooth' for row in result['audit']['requests'])
    assert result['cards'] == cards
    assert len(result['source_keys']) == 6
    assert result['kind'] == 'batch'
    assert result['dimensions'] == ['操作化方式']
    # The argument leads, named for what each planned part does; the discovered
    # dimension follows as the evidence base. Measured 2026-12-10: placing the
    # paragraphs *inside* the dimension section gave them a heading that
    # described something they were not about, because a cross-paper paragraph
    # cites claims from several papers and has no single dimension.
    headings = [s['heading'] for s in result['sections']]
    assert headings[0] == 'state the axis of comparison', headings
    assert '操作化方式' in headings
    # The discovered dimension replaces the old fixed heading list.
    assert '整体概览' not in headings
    dimension = next(s for s in result['sections'] if s['heading'] == '操作化方式')
    assert dimension['claims'][0]['kind'] == 'inference'
    assert result['matrix']['cells'][0]['key'] == 'A'


def test_synthesis_reports_conflicts_separately_from_incomparables(settings):
    cards = [make_card('A'), make_card('B')]
    calls = []
    result = analyzer(staged_handler(calls)).synthesize(cards)
    headings = [s['heading'] for s in result['sections']]
    assert '不可比（尺度/对象/概念）' in headings
    assert '综合论证' in headings
    assert '证据缺口与待解问题' in headings
    assert result['conflicts']['not_comparable']
    # It was judged not comparable, so it must not be reported as a conflict.
    assert result['conflicts']['genuine_disagreement'] == []
    # The reason travels with the verdict rather than replacing it.
    assert result['conflicts']['not_comparable'][0]['reason'] == '测量对象不同'
    assert result['conflicts']['not_comparable'][0]['resolved'] is True


def test_synthesis_drops_single_paper_contrasts(settings):
    """A 'contrast' naming only one paper is what produces per-paper listing."""
    cards = [make_card('A'), make_card('B')]

    def handler(request):
        payload = json.loads(request.content)
        data = json.loads(payload['messages'][1]['content'])
        if 'dimension' in data:
            refs = [dict(citation('A'), verified=True)]
            return response({'cells': [], 'contrasts': [
                {'text': '只有 A 这么做。', 'pairs': [['A', 'A']], 'evidence': refs,
                 'confidence': 'low', 'downgrades': []},
                {'text': 'A 与 B 不同。', 'pairs': [['A', 'B']], 'evidence': refs, 'confidence': 'low',
                 'downgrades': []}], 'dimension_verdict': ''})
        if 'contrasts' in data and 'papers' in data:
            return response(argument_response())
        if 'contrasts' in data:
            return response({'verdicts': []})
        return response(schema_response())
    result = analyzer(handler).synthesize(cards)
    # No verdict was reached for these contrasts, so they are `undetermined` —
    # not `insufficient_evidence`. The material was there; the adjudication
    # simply did not happen, and those are different statements.
    conf_texts = [c['text'] for c in result['conflicts']['undetermined']]
    assert '只有 A 这么做。' not in conf_texts
    assert any('A 与 B 不同。' in t for t in conf_texts)
    assert result['conflicts']['insufficient_evidence'] == []
    assert all(row['resolved'] is False for row in result['conflicts']['undetermined'])
    assert any('只涉及单篇论文' in w for w in result['warnings'])


def test_synthesis_rejects_shell_dimensions(settings):
    """空壳标题（概览/比较/分歧/互补）不得成为维度。"""
    cards = [make_card('A'), make_card('B')]

    def handler(request):
        payload = json.loads(request.content)
        data = json.loads(payload['messages'][1]['content'])
        if 'dimension' in data:
            return response({'cells': [], 'contrasts': [], 'dimension_verdict': ''})
        if 'contrasts' in data and 'papers' in data:
            return response(argument_response())
        if 'contrasts' in data:
            return response({'verdicts': []})
        return response({'dimensions': [
            {'name': '整体概览', 'definition': 'x', 'specificity': 5},
            {'name': '理论承诺', 'definition': '两篇对心智的承诺不同', 'specificity': 4}],
            'coverage_note': ''})
    result = analyzer(handler).synthesize(cards)
    assert result['dimensions'] == ['理论承诺']


def test_synthesis_drops_over_generic_dimensions(settings):
    cards = [make_card('A'), make_card('B')]

    def handler(request):
        payload = json.loads(request.content)
        data = json.loads(payload['messages'][1]['content'])
        if 'dimension' in data:
            return response({'cells': [], 'contrasts': [], 'dimension_verdict': ''})
        if 'contrasts' in data and 'papers' in data:
            return response(argument_response())
        if 'contrasts' in data:
            return response({'verdicts': []})
        return response({'dimensions': [dict(DIMENSION, name='年份', specificity=1),
                                        dict(DIMENSION, name='样本尺度', specificity=5)],
                         'coverage_note': ''})
    result = analyzer(handler).synthesize(cards)
    assert result['dimensions'] == ['样本尺度']
    assert any('过于泛化' in w for w in result['warnings'])


def test_synthesis_drops_invented_quotes(settings):
    cards = [make_card('A'), make_card('B')]

    def handler(request):
        payload = json.loads(request.content)
        data = json.loads(payload['messages'][1]['content'])
        if 'dimension' in data:
            bad = [citation(quote='The authors report a finding.'), citation(key='C'), citation(page=2)]
            return response({'cells': [], 'contrasts': [
                {'text': 'A 与 B 不同。', 'pairs': [['A', 'B']], 'evidence': bad,
                 'confidence': 'low', 'downgrades': []}], 'dimension_verdict': ''})
        if 'contrasts' in data and 'papers' in data:
            return response(argument_response())
        if 'contrasts' in data:
            return response({'verdicts': []})
        return response(schema_response())
    result = analyzer(handler).synthesize(cards)
    section = result['sections'][0]
    assert section['claims'][0]['evidence'] == []
    assert any('无法在指定来源中逐字验证' in w for w in result['warnings'])


def test_synthesis_does_not_promote_explicitly_unverified_input(settings):
    card = make_card('A')
    card['sections'][0]['claims'][0]['evidence'][0]['verified'] = False
    result = analyzer(lambda r: response(schema_response())).synthesize([card])
    assert result['sections'][0]['claims'][0]['kind'] == 'uncertain'
    assert result['sections'][0]['claims'][0]['evidence'] == []


def test_synthesis_survives_a_failing_stage(settings):
    """单阶段失败要降级，不能拖垮整份报告。"""
    cards = [make_card('A'), make_card('B')]

    def handler(request):
        payload = json.loads(request.content)
        data = json.loads(payload['messages'][1]['content'])
        if 'dimension' in data:
            return httpx.Response(500, text='boom')
        if 'contrasts' in data:
            return httpx.Response(500, text='boom')
        return response(schema_response())
    result = analyzer(handler).synthesize(cards)
    assert result['kind'] == 'batch'
    assert result['sections']
    assert any('失败' in w for w in result['warnings'])


@pytest.mark.parametrize('cards', [[], [make_card('A')] * 31, [{'kind': 'batch', 'sections': []}]])
def test_invalid_batch_fails_before_request(settings, cards):
    with pytest.raises(AnalysisError):
        analyzer(lambda r: pytest.fail('must not call')).synthesize(cards)


def test_missing_credentials_is_honest_not_fake(settings):
    (settings / '.credentials.yaml').write_text('refs: {}', encoding='utf-8')
    ai = analyzer(lambda r: pytest.fail('must not call'))
    assert ai.status()['ready'] is False
    with pytest.raises(AnalysisError) as caught:
        ai.analyze(paper(), evidence())
    assert caught.value.audit['requests'] == []


def test_credential_url_not_exposed(settings):
    ai = analyzer(lambda r: pytest.fail('must not call'), {
        'PAPER_ROULETTE_AI_BASE_URL': 'https://user:test-secret-value@mock.invalid/?api_key=test-secret-value'})
    assert ai.status()['ready'] is False
    assert 'test-secret-value' not in json.dumps(ai.status())


def test_invalid_source_key_and_question_fail_before_request(settings):
    ai = analyzer(lambda r: pytest.fail('must not call'))
    with pytest.raises(AnalysisError):
        ai.analyze(paper(), dict(evidence(), key='B'))
    with pytest.raises(AnalysisError):
        ai.analyze(paper(), evidence(), 'x' * 2001)


def test_final_cannot_invent_an_unsent_quote_even_if_in_original(settings):
    calls = []

    def handler(request):
        calls.append(request)
        payload = json.loads(request.content)
        messages = json.dumps(payload.get('messages'), ensure_ascii=False)
        # An empty extraction means the final stage has nothing it may cite.
        if '摘取最多' in messages:
            return response({'claims': []})
        return stage_handler(payload)

    result = analyzer(handler).analyze(paper(), evidence())
    assert result['sections'][0]['claims'][0]['kind'] == 'uncertain'
    assert result['sections'][0]['claims'][0]['evidence'] == []


def test_escaped_question_and_source_still_obey_request_budget(settings):
    calls = []

    def handler(request):
        payload = json.loads(request.content)
        assert sum(len(m['content']) for m in payload['messages']) <= MAX_INPUT_CHARS
        calls.append(payload)
        data = json.loads(payload['messages'][1]['content'])
        if 'original_sources' in data:
            return response({'claims': []})
        return stage_handler(payload)

    result = analyzer(handler).analyze(paper(), evidence('a\\n' * 20000), '\\n' * 1000)
    assert result['kind'] == 'paper'
    assert len(calls) > 2


def test_synthesis_escaped_question_obeys_request_budget(settings):
    def handler(request):
        payload = json.loads(request.content)
        assert sum(len(m['content']) for m in payload['messages']) <= MAX_INPUT_CHARS
        return response(report(BATCH_HEADINGS, [claim(kind='inference')]))

    result = analyzer(handler).synthesize([make_card('A')] * 4, '\\n' * 1000)
    assert result['kind'] == 'batch'


def test_default_client_ignores_malformed_inherited_proxy(settings, monkeypatch):
    monkeypatch.setenv('NO_PROXY', '[::1]')
    monkeypatch.setenv('HTTPS_PROXY', 'http://invalid.invalid:9999')
    real_client = httpx.Client
    options = []
    calls = []

    def handler(request):
        calls.append(request)
        return stage_handler(json.loads(request.content))

    def factory(**kwargs):
        options.append(kwargs)
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr('paper_roulette.analysis.httpx.Client', factory)
    result = Analyzer(environ={}).analyze(paper(), evidence())
    assert result['kind'] == 'paper'
    # Eight stages now: extraction, structure, classification, evaluation,
    # relations, final, then the narrative plan and write.
    assert len(calls) == 8
    assert all(o['trust_env'] is False and o['proxy'] is None for o in options)


@pytest.mark.parametrize('error_type', [httpx.InvalidURL, ValueError, ImportError, OSError])
def test_explicit_app_proxy_and_initialization_failure_are_safe(settings, monkeypatch, error_type):
    options = []

    def factory(**kwargs):
        options.append(kwargs)
        raise error_type('proxy includes test-secret-value')

    monkeypatch.setattr('paper_roulette.analysis.httpx.Client', factory)
    ai = Analyzer(environ={'PAPER_ROULETTE_AI_PROXY': 'http://127.0.0.1:12451'})
    with pytest.raises(AnalysisError) as caught:
        ai.analyze(paper(), evidence())
    assert options[0]['proxy'] == 'http://127.0.0.1:12451'
    assert options[0]['trust_env'] is False
    request = caught.value.audit['requests'][0]
    assert request['error'] == 'client_initialization_failed'
    assert request['sent'] is False
    assert 'test-secret-value' not in str(caught.value)
    assert 'test-secret-value' not in json.dumps(caught.value.audit)


def test_missing_dimensions_are_explicit_uncertain(settings):
    result = analyzer(lambda r: response({'sections': [{'heading': '核心问题', 'claims': []}]})).analyze(
        paper(), {'key': 'A', 'pages': []})
    assert len(result['sections']) == 7
    assert all(s['claims'][0]['kind'] == 'uncertain' for s in result['sections'])
