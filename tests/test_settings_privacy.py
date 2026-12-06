"""The settings file must never be committable.

It holds an API key, and this repository is public. A `.gitignore` line is
easy to lose in a merge and the cost of losing it is somebody's key on
GitHub, so the rule is checked rather than remembered.

The test asks git itself, so it holds however the ignore rules are written.
"""
import subprocess
import sys

import pytest

from paper_roulette import settings


def _git_says_ignored(path: str) -> bool:
    result = subprocess.run(['git', 'check-ignore', '--no-index', path],
                            capture_output=True, text=True)
    return result.returncode == 0


def _have_git() -> bool:
    try:
        return subprocess.run(['git', 'rev-parse', '--git-dir'],
                              capture_output=True, text=True).returncode == 0
    except OSError:
        return False


@pytest.mark.skipif(not _have_git(), reason='需要 git 才能判断')
def test_the_settings_file_is_git_ignored():
    relative = settings.CONFIG_PATH.name
    assert _git_says_ignored(relative), (
        '%s 没有被 .gitignore 覆盖。它可能含 API 密钥，而本仓库是公开的。'
        % relative)


def test_the_default_settings_path_is_at_the_repository_root():
    """A config file inside runtime-data would move with the data
    directory setting, and could not be found after it changed."""
    assert settings.CONFIG_PATH.name == 'config.json'
    assert 'runtime-data' not in settings.CONFIG_PATH.parts


def test_a_key_written_to_settings_does_not_appear_in_the_description(tmp_path, monkeypatch):
    """The page must never be able to show the key, even by accident."""
    monkeypatch.setattr(settings, 'CONFIG_PATH', tmp_path / 'config.json')
    monkeypatch.setattr(settings, '_LAID_IN', set())
    settings.save({'ai.api_key': 'sk-must-not-appear'})
    import json
    described = json.dumps(settings.describe(), ensure_ascii=False)
    assert 'sk-must-not-appear' not in described
