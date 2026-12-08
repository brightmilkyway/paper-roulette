"""The port and the library, and the connection test.

ADR-018 said the connection endpoint had never been checked against a
real configuration written through the page, and that the port and the
library identity were not settings. Both are now.

The tests here do not call the AI service — they check that a
configuration written through the page is the one that is then read back,
that the library identity is taken from the settings rather than being
hard-coded, and that the port setting exists and reaches the start
script's own reading of it.
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from paper_roulette import settings
from paper_roulette.zotero import _configured_library


def test_the_port_is_a_setting():
    field = settings.FIELD_BY_KEY.get('app.port')
    assert field is not None, '端口应当是一个设置项'
    assert field['env'] == 'PAPER_ROULETTE_PORT'
    assert field['live'] is False, '端口改了要重启'


def test_the_library_identity_is_a_setting():
    for key, env in (('zotero.library_type', 'PAPER_ROULETTE_ZOTERO_LIBRARY_TYPE'),
                     ('zotero.library_id', 'PAPER_ROULETTE_ZOTERO_LIBRARY_ID')):
        field = settings.FIELD_BY_KEY.get(key)
        assert field is not None, '%s 应当是一个设置项' % key
        assert field['env'] == env


def test_the_personal_library_is_the_default(monkeypatch):
    monkeypatch.setattr(settings, '_LAID_IN', set())
    monkeypatch.delenv('PAPER_ROULETTE_ZOTERO_LIBRARY_TYPE', raising=False)
    monkeypatch.delenv('PAPER_ROULETTE_ZOTERO_LIBRARY_ID', raising=False)
    assert _configured_library() == {'type': 'user', 'id': 0}


def test_a_group_library_can_be_named(monkeypatch):
    monkeypatch.setattr(settings, '_LAID_IN', set())
    monkeypatch.setenv('PAPER_ROULETTE_ZOTERO_LIBRARY_TYPE', 'group')
    monkeypatch.setenv('PAPER_ROULETTE_ZOTERO_LIBRARY_ID', '7')
    assert _configured_library() == {'type': 'group', 'id': 7}


def test_an_unusable_library_value_falls_back(monkeypatch):
    """A typo in the settings must not take the tool down."""
    monkeypatch.setattr(settings, '_LAID_IN', set())
    monkeypatch.setenv('PAPER_ROULETTE_ZOTERO_LIBRARY_TYPE', 'nonsense')
    monkeypatch.setenv('PAPER_ROULETTE_ZOTERO_LIBRARY_ID', 'not a number')
    assert _configured_library() == {'type': 'user', 'id': 0}


def test_the_start_script_reads_the_port():
    """The port is a setting, so the script asks the application for it."""
    script = (pathlib.Path(__file__).resolve().parent.parent / 'start.ps1').read_text(
        encoding='utf-8')
    assert 'app.port' in script, '启动脚本应当从设置里读端口'
    # The parameter still wins, so `start.ps1 -Port 3292` keeps working.
    assert '-Port 3292' in script or '$Port -eq 0' in script


def test_the_settings_page_offers_the_three():
    keys = {field['key'] for field in settings.FIELDS}
    assert {'app.port', 'zotero.library_type', 'zotero.library_id'} <= keys


def test_a_written_configuration_reads_back_as_written(monkeypatch, tmp_path):
    """What the page writes is what the page then shows.

    This is the part ADR-018 said had never been checked: the endpoint
    exists, but nothing had confirmed that a configuration written through
    it is the one that is read back — and the source shown next to it has
    to say where it came from.
    """
    import json

    monkeypatch.setattr(settings, '_LAID_IN', set())
    config = tmp_path / 'config.json'
    monkeypatch.setattr(settings, 'CONFIG_PATH', config)
    for name in ('PAPER_ROULETTE_AI_MODEL', 'PAPER_ROULETTE_AI_BASE_URL',
                 'PAPER_ROULETTE_AI_API_KEY'):
        monkeypatch.delenv(name, raising=False)

    result = settings.save({'ai.model': 'a-model-name', 'ai.base_url': 'https://example.invalid/v1'})
    assert 'ai.model' in result['saved']
    assert json.loads(config.read_text(encoding='utf-8'))['ai.model'] == 'a-model-name'

    value, source = settings.effective('ai.model')
    assert value == 'a-model-name'
    assert source == 'settings', '来源必须说得出是这一页写的'

    described = settings.describe()
    entries = {field['key']: field
                for group in described['groups'] for field in group['fields']}
    assert entries['ai.model']['value'] == 'a-model-name'
    assert entries['ai.model']['source'] == 'settings'


def test_the_environment_wins_over_the_file(monkeypatch, tmp_path):
    """The precedence the page says it has: environment, then the page."""
    import json

    monkeypatch.setattr(settings, '_LAID_IN', set())
    config = tmp_path / 'config.json'
    monkeypatch.setattr(settings, 'CONFIG_PATH', config)
    config.write_text(json.dumps({'ai.model': 'from-the-file'}), encoding='utf-8')
    monkeypatch.setenv('PAPER_ROULETTE_AI_MODEL', 'from-the-environment')

    value, source = settings.effective('ai.model')
    assert value == 'from-the-environment'
    assert source == 'env'
