"""Keeping credentials out of recorded material.

The failure this module exists for is not "the key leaked". It is the opposite
and quieter one: a bare `str.replace` with a short key corrupts the audit,
turning `kind` into `[REDACTED]ind`, so the record of what the tool did becomes
unreadable. Measured 2026-12-11.

The tests are in two groups, and the second matters more: redaction has to
actually remove credentials, and it must not damage anything else.
"""
import json

from paper_roulette import redact


REAL_KEY = 'sk-abcdefghijklmnopqrstuvwxyz0123456789'


# --- it must not corrupt ----------------------------------------------------

def test_a_short_key_does_not_rewrite_unrelated_text():
    """The measured defect: `api_key='k'` turned `kind` into `[REDACTED]ind`."""
    out = redact.redact({'kind': 'source', 'text': 'book keeping'}, 'k')
    assert out == {'kind': 'source', 'text': 'book keeping'}


def test_field_names_survive_a_short_key():
    out = redact.redact({'key': 'value', 'like': 1, 'ok': True}, 'o')
    assert set(out) == {'key', 'like', 'ok'}


def test_ordinary_prose_is_left_alone():
    text = '这篇论文用 kind 与 token 这类词讨论了 API 的作用，句子很长但没有密钥。'
    out = redact.redact({'text': text}, REAL_KEY)
    assert out['text'] == text


def test_a_shared_reference_is_redacted_at_each_occurrence_not_called_circular():
    """A DAG is not a cycle, and reporting one as the other loses data."""
    shared = {'api_key': REAL_KEY}
    out = redact.redact({'a': shared, 'b': shared}, REAL_KEY)
    assert out['a'] == out['b'] == {'api_key': redact.REDACTED}


def test_a_real_cycle_is_reported_rather_than_hanging():
    loop = {'name': 'x'}
    loop['self'] = loop
    out = redact.redact(loop, REAL_KEY)
    assert out['self'] == '[Circular]'


# --- it must actually redact ------------------------------------------------

def test_a_credential_is_dropped_by_field_name_whatever_its_value():
    """Fail-closed: the name says it is a secret, so the value is not examined."""
    for name in ('api_key', 'apiKey', 'api-key', 'API_KEY', 'x-api-key',
                 'authorization', 'access_token', 'password', 'client_secret'):
        out = redact.redact({name: 'anything at all'}, REAL_KEY)
        assert out[name] == redact.REDACTED, name


def test_credential_containers_are_dropped_whole():
    """A value in `env` is a credential by position, whatever it is called:
    `DATABASE_URL` carries credentials while matching no sensitive name."""
    out = redact.redact({'env': {'DATABASE_URL': 'postgres://u:p@host/db'}}, REAL_KEY)
    assert out['env'] == redact.REDACTED
    out = redact.redact({'headers': {'X-Custom': 'whatever'}}, REAL_KEY)
    assert out['headers'] == redact.REDACTED


def test_a_field_named_env_holding_a_name_survives():
    """The container rule is type-checked, and this is why.

    The settings page reports each field's environment-variable *name* under the
    key `env` — `PAPER_ROULETTE_AI_BASE_URL`, not a secret. Dropping every `env`
    would delete it. Measured 2026-12-11.
    """
    from paper_roulette import settings
    field = settings.describe()['groups'][0]['fields'][0]
    assert field['env'].startswith('PAPER_ROULETTE_')
    assert redact.redact(field, REAL_KEY)['env'] == field['env']
    # A string named `headers` is a sentence; a dict named `headers` is a bag of
    # credentials.
    assert redact.redact({'headers': 'a note about headers'}, REAL_KEY)['headers'] \
        == 'a note about headers'
    assert redact.redact({'headers': {'X': 'y'}}, REAL_KEY)['headers'] == redact.REDACTED


def test_a_variable_name_that_merely_ends_in_key_is_not_treated_as_one():
    """`key_name` holds the name of a variable, and `_is_secret_name` must not
    swallow it just because it contains `key`."""
    out = redact.redact({'key_name': 'DEEPSEEK_BACKUP_API_KEY'}, REAL_KEY)
    # The *value* is a name, not a credential, so it is kept as-is.
    assert out['key_name'] == 'DEEPSEEK_BACKUP_API_KEY'


def test_a_long_literal_is_replaced_wherever_it_appears():
    text = 'the request used %s and it worked' % REAL_KEY
    assert REAL_KEY not in redact.redact({'note': text}, REAL_KEY)['note']


def test_a_literal_shorter_than_the_floor_is_not_replaced():
    """Deliberate: a short "secret" is indistinguishable from an ordinary word,
    and replacing it is what corrupts the record."""
    literal = 'abc'
    assert not redact.redact({'note': 'abcdef'}, literal)['note'] == redact.REDACTED
    assert redact.redact({'note': 'abcdef'}, literal)['note'] == 'abcdef'


def test_known_token_shapes_are_caught_even_with_no_key_configured():
    """A credential that reached the record by another path is still removed."""
    for token, in (('sk-abcdefghijklmnopqrstuvwxyz0123456789',),
                   ('sk-ant-api03-abcdefghijklmnopqrstuvwxyz',),
                   ('ghp_abcdefghijklmnopqrstuvwxyz0123456789',),
                   ('AKIAIOSFODNN7EXAMPLE',),
                   ('xoxb-1234567890-abcdefghijkl',)):
        out = redact.redact({'note': 'used %s here' % token})
        assert token not in json.dumps(out), token


def test_a_bearer_header_surviving_as_text_is_removed():
    out = redact.redact({'line': 'Authorization: Bearer abcdefghijklmnopqrstuvwxyz123456'})
    assert 'abcdefghijklmnopqrstuvwxyz123456' not in json.dumps(out)


def test_a_private_key_block_is_removed():
    block = '-----BEGIN RSA PRIVATE KEY-----\nMIIEow…\n-----END RSA PRIVATE KEY-----'
    out = redact.redact({'pem': block})
    assert 'MIIEow' not in json.dumps(out)


# --- shape and robustness ---------------------------------------------------

def test_a_very_long_string_is_truncated_rather_than_recorded_whole():
    out = redact.redact({'answer': 'x' * 5_000})
    assert len(out['answer']) < 2_100


def test_lists_tuples_and_scalars_pass_through():
    assert redact.redact([1, 'two', None, True], REAL_KEY) == [1, 'two', None, True]
    assert redact.redact(3.5, REAL_KEY) == 3.5


def test_the_result_is_json_serialisable():
    """It goes into the audit, which is written as JSON."""
    out = redact.redact({'a': {'b': [1, 'x']}, 'c': None}, REAL_KEY)
    assert json.loads(json.dumps(out)) == out


def test_the_key_is_not_recoverable_from_a_redacted_audit():
    record = {'request': {'headers': {'Authorization': 'Bearer ' + REAL_KEY},
                          'messages': [{'content': 'the key is ' + REAL_KEY}]},
              'response': {'usage': {'total_tokens': 10}}}
    dumped = json.dumps(redact.redact(record, REAL_KEY))
    assert REAL_KEY not in dumped
    assert 'total_tokens' in dumped  # and the useful part is still there
