"""Interface wording the user has explicitly rejected.

Not a style guide — a short list of expressions that were shown to the user and
came back rejected, either because they were unreadable or because they meant
something else. Each entry records what was wrong, so the next person does not
reintroduce it thinking it is clearer.

Two kinds of user-facing text are scanned, because both reach the screen:

* the interface's own copy and the settings labels and help text;
* messages that methods return for display — the measurement probe builds its
  result message and its failure message as literals and the page prints them
  verbatim.

Comments and docstrings are not scanned. A phrase in a comment is written for
whoever maintains this; the rule is about what a reader of the interface sees.
"""
import ast
import inspect
import io
import re
import textwrap

import pytest

from paper_roulette import settings

#: (phrase, why it was rejected)
REJECTED = [
    ('能吃', '「服务能吃多大」被指出是莫名其妙的表达：不知道指请求长度还是上下文窗口'),
    ('吃多大', '同上，口语化且含义不清'),
    ('最小的那次测试', '「最小」会被读成在讲字符数；要说的是这次测试有多容易通过'),
]

#: Paths whose *string literals* are user-facing.
UI_SOURCES = ('paper_roulette/static/app.js', 'paper_roulette/settings.py')

#: Methods that return messages shown to the reader as-is.
UI_METHODS = (('paper_roulette.analysis', 'Analyzer', 'probe_context'),)


def _user_facing_text(path):
    """String literals in a source file, in crude but sufficient form.

    Comments are stripped first: they exist for maintainers, and the rule being
    enforced is about what a reader of the interface sees. For Python only
    single-quoted and double-quoted one-line strings are taken, which covers
    every label and help string in `settings.py`.
    """
    text = io.open(path, encoding='utf-8').read()
    if path.endswith('.py'):
        # Drop comment lines. Docstring prose inside a string literal is left in
        # on purpose: it is documentation, and documentation is allowed to use
        # words the interface may not.
        lines = []
        for line in text.split('\n'):
            if line.lstrip().startswith('#'):
                continue
            lines.append(line)
        text = '\n'.join(lines)
        return re.findall(r"'([^'\\\n]{2,})'|\"([^\"\\\n]{2,})\"", text)
    # JavaScript: strip // comments, then take backtick and quote literals.
    text = re.sub(r'(?m)^\s*//.*$', '', text)
    text = re.sub(r'//[^\n\'"`]*$', '', text, flags=re.M)
    return re.findall(r'`([^`]{2,})`|\'([^\'\\\n]{2,})\'|"([^"\\\n]{2,})"', text)


def _literals_of_method(module_name, class_name, method_name):
    """Every string literal in one method, via `ast`.

    Parsed rather than pattern-matched so implicit concatenation is handled the
    way Python handles it: the probe's messages are written as two adjacent
    literals and reach the screen as one string.
    """
    module = __import__(module_name, fromlist=[class_name])
    method = getattr(getattr(module, class_name), method_name)
    tree = ast.parse(textwrap.dedent(inspect.getsource(method)))
    return [node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)]


@pytest.mark.parametrize('phrase,reason', REJECTED)
def test_the_rejected_expression_is_gone_from_the_interface(phrase, reason):
    offenders = []
    for path in UI_SOURCES:
        for groups in _user_facing_text(path):
            literal = next((g for g in groups if g), '')
            if phrase in literal:
                offenders.append('%s: %s' % (path, literal[:80]))
    for module_name, class_name, method_name in UI_METHODS:
        for literal in _literals_of_method(module_name, class_name, method_name):
            if phrase in literal:
                offenders.append('%s.%s: %s'
                                 % (class_name, method_name, literal[:80]))
    assert not offenders, '%s —— %s\n%s' % (phrase, reason, '\n'.join(offenders))


def test_the_probe_says_how_lenient_the_failing_test_was():
    """The failure message must describe the test, not its payload size.

    A probe ladder starts small, so the first rung is the one most likely to
    succeed. Saying which rung failed is useful; calling it 「最小」 invites the
    reader to think about character counts instead.
    """
    literals = _literals_of_method('paper_roulette.analysis', 'Analyzer',
                                   'probe_context')
    failure = next((text for text in literals if '没能完整读回' in text), '')
    assert failure, 'the probe no longer has a failure message'
    assert '最宽松' in failure, failure
    assert '最小' not in failure, failure


def test_the_measurement_button_says_what_it_measures():
    """The label has to name the quantity, not gesture at it."""
    label = next(field['label'] for field in settings.FIELDS
                 if field['key'] == 'limits.input_chars')
    assert '输入' in label or '请求' in label
    help_text = next(field['help'] for field in settings.FIELDS
                     if field['key'] == 'limits.input_chars')
    # It must point at the measurement without using the rejected phrasing.
    assert '测量可用输入长度' in help_text


def test_the_measurement_button_label_is_plain():
    """Pinned because the previous label was rejected by the user on sight."""
    source = io.open('paper_roulette/static/app.js', encoding='utf-8').read()
    assert '测量可用输入长度' in source
