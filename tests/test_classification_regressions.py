"""Two classification defects found by the first real four-paper run.

Both were only visible by running on real papers. The unit tests were green
before and after, because they feed the classifier a tidy fixture rather than
the messy input the pipeline actually produces.
"""
import inspect

from paper_roulette import document_profile as dp
from paper_roulette.analysis import Analyzer, _opening_text


# --- defect 1: a derivation digest reads as "methods paper" -----------------

def test_the_classifier_is_given_the_papers_own_opening():
    """The digest says what a paper derives, not what it is.

    Measured 2026-12-09: a SEIR epidemic-model paper was classified
    `methods_models_resources` on every attempt, because the per-page digest
    of a mathematical paper is a list of derivations — "linearise", "take the
    Laplace transform", "eliminate the fast mode" — and a list of derivations
    reads as a method.
    """
    assert 'paper_opening' in inspect.getsource(Analyzer.classify)


def test_the_opening_is_the_abstract_and_first_pages():
    evidence = {
        'abstract': 'We analytically study the SEIR model.',
        'pages': [{'page': 1, 'text': 'The aim is to provide simple expressions.'},
                  {'page': 2, 'text': 'We formulate the model.'},
                  {'page': 3, 'text': 'Results.'}],
    }
    opening = _opening_text(evidence)
    assert '摘要：' in opening
    assert 'SEIR' in opening
    assert '第 1 页' in opening
    assert 'The aim is to provide' in opening


def test_the_opening_survives_missing_material():
    """No abstract, no pages: an empty string, not an exception."""
    assert _opening_text({}) == ''
    assert _opening_text({'pages': []}) == ''
    assert _opening_text(None) == ''


def test_the_opening_is_bounded():
    """A whole paper must not be pasted into the prompt."""
    evidence = {'abstract': 'x' * 5000,
                'pages': [{'page': n, 'text': 'y' * 3000} for n in range(1, 10)]}
    opening = _opening_text(evidence, limit=6000)
    assert len(opening) <= 6400, len(opening)


# --- defect 2: a bare label is a magnet ------------------------------------

def test_each_profile_says_what_it_is_and_is_not():
    """A bare label lets any paper that mentions a method be a methods paper."""
    for key in dp.PROFILES:
        definition = dp.PROFILE_DEFINITIONS.get(key)
        assert definition, key
        assert definition.get('is'), key
        assert definition.get('not'), key


def test_the_methods_profile_explicitly_disclaims_the_confusion():
    """The misclassification was always the same one, so the definition names it."""
    not_text = dp.PROFILE_DEFINITIONS['methods_models_resources']['not']
    assert '用了方法' in not_text
    assert '提到方法开发' in not_text


def test_the_prompt_carries_both_halves_of_each_definition():
    lines = '\n'.join(dp.prompt_lines())
    assert '是什么' in lines and '不是什么' in lines
    for key in dp.PROFILES:
        assert key in lines


def test_the_prompt_names_a_concrete_counterexample():
    """An abstract rule was ignored; naming the concrete case changed the answer.

    Measured: the rule "the axis answers must be consistent with the profile"
    did not change the classification, while naming the literary-case-study
    counterexample did, on three of three attempts.
    """
    from paper_roulette.analysis import CLASSIFY_TASK
    assert '研究对象' in CLASSIFY_TASK
    assert '计算细读' in CLASSIFY_TASK or '细读' in CLASSIFY_TASK
    # The decision rule has to be an ordered test, not a preference.
    assert '判别句' in CLASSIFY_TASK


def test_the_opening_outranks_the_digest_in_the_instruction():
    """Two sources of equal weight made the answer unstable."""
    from paper_roulette.analysis import CLASSIFY_TASK
    assert '以 paper_opening 为准' in CLASSIFY_TASK


# --- defect 3: one truncation lost the structure permanently ----------------

def test_a_truncated_structure_is_retried_not_abandoned():
    """A single overflow used to fall straight back to the fixed dimensions.

    Measured 2026-12-09: a formula-dense paper overflowed even 4000 tokens.
    The extraction stage already retries a length-stopped answer with a
    tighter ask; the structure pass did not, so one overflow permanently
    produced the template ADR-015 exists to remove.
    """
    source = inspect.getsource(Analyzer.discover_structure)
    assert ':retry' in source, 'the structure pass must retry a truncated answer'
    assert '返回 3 到 5 步' in source, 'the retry must ask for less, not the same'
