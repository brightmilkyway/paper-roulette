"""Interface wording the user has explicitly rejected.

Not a style guide — a short list of expressions that were shown to the user and
came back rejected, either because they were unreadable or because they meant
something else. Each entry records what was wrong, so the next person does not
reintroduce it thinking it is clearer.

The scan is deliberately narrow: it looks at strings the user actually sees —
settings labels and help text, and the interface's own copy — not at comments or
docstrings, which are written for whoever maintains this.
"""
import io
import re

import pytest

from paper_roulette import settings

#: (phrase, why it was rejected)
REJECTED = [
    ('能吃', '「服务能吃多大」被指出是莫名其妙的表达：不知道指请求长度还是上下文窗口'),
    ('吃多大', '同上，口语化且含义不清'),
]

#: Paths whose *string literals* are user-facing.
UI_SOURCES = ('paper_roulette/static/app.js', 'paper_roulette/settings.py')


def _user_facing_text(path):
    """String literals in a source file, in crude but sufficient form.

    Comments are stripped first: they exist for maintainers, and the rule being
    enforced is about what a reader of the interface sees. For Python only
    single-quoted and double-quoted one-line strings are taken, which covers
    every label and help string in `settings.py`.
    """
    text = io.open(path, encoding='utf-8').read()
    if path.endswith('.py'):
        # Drop comment lines and docstrings' prose is left alone on purpose:
        # they are separated by the fact that only *quoted* text is searched,
        # and a phrase inside a docstring is documentation, not interface copy.
        lines = []
        for line in text.split('\n'):
            stripped = line.lstrip()
            if stripped.startswith('#'):
                continue
            lines.append(line)
        text = '\n'.join(lines)
        return re.findall(r"'([^'\\\n]{2,})'|\"([^\"\\\n]{2,})\"", text)
    # JavaScript: strip // comments, then take backtick and quote literals.
    text = re.sub(r'(?m)^\s*//.*$', '', text)
    text = re.sub(r'//[^\n\'"`]*$', '', text, flags=re.M)
    return re.findall(r'`([^`]{2,})`|\'([^\'\\\n]{2,})\'|"([^"\\\n]{2,})"', text)


@pytest.mark.parametrize('phrase,reason', REJECTED)
def test_the_rejected_expression_is_gone_from_the_interface(phrase, reason):
    offenders = []
    for path in UI_SOURCES:
        for groups in _user_facing_text(path):
            literal = next((g for g in groups if g), '')
            if phrase in literal:
                offenders.append('%s: %s' % (path, literal[:80]))
    assert not offenders, '%s —— %s\n%s' % (phrase, reason, '\n'.join(offenders))


def test_the_measurement_button_says_what_it_measures():
    """The label has to name the quantity, not gesture at it."""
    label = next(field['label'] for field in settings.FIELDS
                 if field['key'] == 'limits.input_chars')
    assert '输入' in label or '请求' in label
    help_text = next(field['help'] for field in settings.FIELDS
                     if field['key'] == 'limits.input_chars')
    # It must point at the measurement without using the rejected phrasing.
    assert '测量可用输入长度' in help_text


def test_the_measurement_button_label_is_plain(tmp_path):
    """Pinned because the previous label was rejected by the user on sight."""
    source = io.open('paper_roulette/static/app.js', encoding='utf-8').read()
    assert '测量可用输入长度' in source
