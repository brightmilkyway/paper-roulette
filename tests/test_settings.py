"""Settings the interface can change.

The point of these is precedence and honesty: who wins when two layers
disagree, and whether the page tells the truth about where a value came
from. A settings page that shows a value without saying which layer owns
it invites editing the wrong one.
"""
import json

import pytest

from paper_roulette import settings


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """A settings file of our own, and a clean environment.

    Without this the tests would read and write the real config.json and
    could be influenced by whatever the developer exported.
    """
    config = tmp_path / 'config.json'
    monkeypatch.setattr(settings, 'CONFIG_PATH', config)
    # Module-level on purpose, so a running process keeps it; tests must
    # not inherit the previous test's bookkeeping.
    monkeypatch.setattr(settings, '_LAID_IN', set())
    for field in settings.FIELDS:
        if field['env']:
            monkeypatch.delenv(field['env'], raising=False)
    return config


# --- precedence ---------------------------------------------------------------

def test_a_default_is_used_when_nothing_is_set(isolated):
    value, source = settings.effective('ai.model')
    assert source == 'default'
    assert value == ''


def test_the_file_beats_the_default(isolated):
    settings.save({'ai.model': 'from-file'})
    assert settings.effective('ai.model') == ('from-file', 'settings')


def test_the_environment_beats_the_file(isolated, monkeypatch):
    settings.save({'ai.model': 'from-file'})
    monkeypatch.setenv('PAPER_ROULETTE_AI_MODEL', 'from-env')
    assert settings.effective('ai.model') == ('from-env', 'env')


def test_an_empty_environment_variable_does_not_count(isolated, monkeypatch):
    """An exported-but-empty variable is how a shell clears one, and it
    should not shadow a saved value."""
    settings.save({'ai.model': 'from-file'})
    monkeypatch.setenv('PAPER_ROULETTE_AI_MODEL', '')
    assert settings.effective('ai.model') == ('from-file', 'settings')


def test_an_unknown_setting_is_refused():
    with pytest.raises(settings.SettingsError):
        settings.effective('nope.nothing')


def test_value_of_gives_a_default_for_an_unknown_key():
    assert settings.value_of('nope.nothing', 'fallback') == 'fallback'


# --- writing ------------------------------------------------------------------

def test_saving_writes_a_readable_file(isolated):
    settings.save({'ai.model': 'x'})
    assert json.loads(isolated.read_text(encoding='utf-8'))['ai.model'] == 'x'


def test_saving_one_setting_leaves_the_others_alone(isolated):
    settings.save({'ai.model': 'first', 'ai.base_url': 'https://example.test/v1'})
    settings.save({'ai.model': 'second'})
    stored = json.loads(isolated.read_text(encoding='utf-8'))
    assert stored['ai.model'] == 'second'
    assert stored['ai.base_url'] == 'https://example.test/v1'


def test_an_empty_value_clears_a_setting(isolated):
    settings.save({'ai.model': 'x'})
    settings.save({'ai.model': ''})
    assert settings.effective('ai.model') == ('', 'default')


def test_clearing_lets_the_environment_take_over(isolated, monkeypatch):
    settings.save({'ai.model': 'from-file'})
    settings.save({'ai.model': ''})
    monkeypatch.setenv('PAPER_ROULETTE_AI_MODEL', 'from-env')
    assert settings.effective('ai.model') == ('from-env', 'env')


def test_an_unknown_key_is_refused_before_anything_is_written(isolated):
    with pytest.raises(settings.SettingsError):
        settings.save({'ai.model': 'ok', 'made.up': 'no'})
    assert not isolated.exists(), '拒绝时不该留下半个文件'


def test_save_reports_what_needs_a_restart(isolated):
    result = settings.save({'data.dir': 'D:/somewhere', 'ai.model': 'x'})
    assert 'data.dir' in result['needs_restart']
    assert 'ai.model' not in result['needs_restart']


# --- secrets ------------------------------------------------------------------

def test_a_secret_is_never_read_back(isolated):
    settings.save({'ai.api_key': 'sk-secret-value'})
    described = settings.describe()
    fields = [f for group in described['groups'] for f in group['fields']]
    key = next(f for f in fields if f['key'] == 'ai.api_key')
    assert key['value'] == ''
    assert key['is_set'] is True
    assert 'sk-secret-value' not in json.dumps(described, ensure_ascii=False)


def test_saving_without_the_secret_leaves_it_alone(isolated):
    """Re-saving the page must not erase a key the person did not retype."""
    settings.save({'ai.api_key': 'sk-keep-me'})
    settings.save({'ai.model': 'other'})
    assert settings.value_of('ai.api_key') == 'sk-keep-me'


def test_an_empty_secret_also_leaves_it_alone(isolated):
    settings.save({'ai.api_key': 'sk-keep-me'})
    settings.save({'ai.api_key': ''})
    assert settings.value_of('ai.api_key') == 'sk-keep-me'


# --- describing ---------------------------------------------------------------

def test_describe_says_where_each_value_came_from(isolated, monkeypatch):
    settings.save({'ai.model': 'from-file'})
    monkeypatch.setenv('PAPER_ROULETTE_AI_BASE_URL', 'https://from-env.test/v1')
    fields = {f['key']: f for group in settings.describe()['groups']
              for f in group['fields']}
    assert fields['ai.model']['source'] == 'settings'
    assert fields['ai.base_url']['source'] == 'env'
    assert fields['zotero.cli']['source'] == 'default'


def test_describe_groups_the_fields(isolated):
    names = [group['name'] for group in settings.describe()['groups']]
    assert 'AI 服务' in names
    assert 'Zotero' in names


def test_describe_names_every_environment_variable(isolated):
    fields = [f for group in settings.describe()['groups'] for f in group['fields']]
    assert all(f['env'] for f in fields)


def test_a_boolean_reads_as_a_boolean(isolated):
    settings.save({'app.demo': True})
    assert settings.effective('app.demo') == (True, 'settings')
    assert settings.value_of('app.demo') is True


def test_a_boolean_environment_variable_is_understood(isolated, monkeypatch):
    monkeypatch.setenv('PAPER_ROULETTE_DEMO', 'true')
    assert settings.effective('app.demo') == (True, 'env')
    monkeypatch.setenv('PAPER_ROULETTE_DEMO', '0')
    assert settings.effective('app.demo') == (False, 'env')


# --- a corrupt file -----------------------------------------------------------

def test_a_corrupt_file_is_reported_not_replaced(isolated):
    """It may hold the only copy of a key; overwriting it silently would
    destroy something the person cannot retype."""
    isolated.write_text('{not json at all', encoding='utf-8')
    with pytest.raises(settings.SettingsError):
        settings.read_file()
    assert isolated.read_text(encoding='utf-8') == '{not json at all'


# --- reaching subprocesses ----------------------------------------------------

def test_settings_become_environment_variables_for_children(isolated):
    settings.save({'ai.model': 'child-model'})
    assert settings.env_for_child()['PAPER_ROULETTE_AI_MODEL'] == 'child-model'


def test_an_unset_setting_is_not_handed_to_children(isolated):
    assert 'PAPER_ROULETTE_AI_MODEL' not in settings.env_for_child()


def test_applying_to_the_environment_does_not_override_it(isolated, monkeypatch):
    settings.save({'ai.model': 'from-file'})
    monkeypatch.setenv('PAPER_ROULETTE_AI_MODEL', 'from-env')
    settings.apply_to_environment()
    assert settings.os.environ['PAPER_ROULETTE_AI_MODEL'] == 'from-env'


def test_applying_to_the_environment_fills_the_gaps(isolated, monkeypatch):
    settings.save({'ai.model': 'from-file'})
    settings.apply_to_environment()
    assert settings.os.environ['PAPER_ROULETTE_AI_MODEL'] == 'from-file'
    monkeypatch.delenv('PAPER_ROULETTE_AI_MODEL', raising=False)


def test_refresh_live_overwrites_what_startup_lay_in(isolated, monkeypatch):
    """Startup uses setdefault so it cannot clobber; a save has to win over
    the value startup laid in earlier, or the page would claim to be live
    while the old endpoint was still in use."""
    settings.save({'ai.model': 'first'})
    settings.apply_to_environment()
    settings.save({'ai.model': 'second'})
    settings.refresh_live()
    assert settings.os.environ['PAPER_ROULETTE_AI_MODEL'] == 'second'
    monkeypatch.delenv('PAPER_ROULETTE_AI_MODEL', raising=False)


def test_a_laid_in_value_is_not_credited_to_the_environment(isolated, monkeypatch):
    """Startup writes settings into the environment. The page must not then
    claim the person had exported them — that would send them to edit the
    wrong layer."""
    settings.save({'ai.model': 'from-file'})
    settings.apply_to_environment()
    try:
        assert settings.effective('ai.model') == ('from-file', 'settings')
    finally:
        monkeypatch.delenv('PAPER_ROULETTE_AI_MODEL', raising=False)
        settings._LAID_IN.discard('PAPER_ROULETTE_AI_MODEL')


def test_a_real_environment_variable_is_still_credited_to_it(isolated, monkeypatch):
    monkeypatch.setenv('PAPER_ROULETTE_AI_MODEL', 'from-env')
    settings.save({'ai.model': 'from-file'})
    settings.apply_to_environment()
    assert settings.effective('ai.model') == ('from-env', 'env')


def test_clearing_a_laid_in_value_removes_it_from_the_environment(isolated, monkeypatch):
    settings.save({'ai.model': 'from-file'})
    settings.apply_to_environment()
    settings.save({'ai.model': ''})
    settings.refresh_live()
    try:
        assert 'PAPER_ROULETTE_AI_MODEL' not in settings.os.environ
    finally:
        settings._LAID_IN.discard('PAPER_ROULETTE_AI_MODEL')


def test_clearing_leaves_a_real_environment_variable_alone(isolated, monkeypatch):
    monkeypatch.setenv('PAPER_ROULETTE_AI_MODEL', 'from-env')
    settings.save({'ai.model': 'from-file'})
    settings.save({'ai.model': ''})
    settings.refresh_live()
    assert settings.os.environ['PAPER_ROULETTE_AI_MODEL'] == 'from-env'


def test_refresh_live_leaves_paths_alone(isolated):
    """A path already opened by this process cannot change under it."""
    touched = settings.refresh_live()
    assert 'data.dir' not in touched
    assert 'zotero.data_dir' not in touched
