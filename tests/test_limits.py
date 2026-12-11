"""The configurable size limits.

The point of these tests is that the defaults behave exactly as the constants did
— a configurable limit that changes behaviour when nobody configured anything is
a regression wearing a feature's clothes — and that raising or removing one does
what the settings page says it does.
"""
import pytest

from paper_roulette import limits


def test_the_defaults_are_the_old_constants():
    """Nobody configured anything: the numbers must be what they always were."""
    from paper_roulette import analysis
    resolved = limits.Limits()
    assert resolved.source_limit == analysis.MAX_SOURCE_CHARS
    assert resolved.input_limit == analysis.MAX_INPUT_CHARS
    assert resolved.has_input_guard is True
    assert resolved.problem == ''


def test_a_stage_budget_is_unchanged_at_multiplier_one():
    resolved = limits.Limits()
    assert resolved.tokens_for(6000) == 6000
    assert resolved.tokens_for(2000) == 2000


def test_a_requested_budget_below_the_floor_is_lifted_to_it():
    """No stage is left small enough to be cut off mid-JSON, even if a call site
    asks for less. The floor is the tool's, not the caller's."""
    resolved = limits.Limits()
    assert resolved.tokens_for(900) == limits.MIN_STAGE_TOKENS


def test_the_multiplier_scales_every_stage():
    resolved = limits.Limits(output_tokens='2.5')
    assert resolved.tokens_for(6000) == 15000
    assert resolved.tokens_for(2000) == 5000


def test_no_stage_is_scaled_below_a_usable_floor():
    """A stage cut off mid-JSON is worse than a long one: it costs a retry and,
    if the cut happens to parse, an answer that is adopted."""
    resolved = limits.Limits(output_tokens='0.05')
    assert resolved.tokens_for(6000) == limits.MIN_STAGE_TOKENS


def test_a_zero_multiplier_means_let_the_provider_decide():
    resolved = limits.Limits(output_tokens='0')
    assert resolved.tokens_for(6000) == 0


def test_clearing_a_box_restores_the_default_but_typing_zero_removes_the_guard():
    """These are different actions and must stay different: one undoes a change,
    the other lifts a safety guard."""
    cleared = limits.Limits(input_chars='')
    typed_zero = limits.Limits(input_chars='0')
    assert cleared.has_input_guard is True
    assert cleared.input_limit == limits.DEFAULTS['input_chars']
    assert typed_zero.has_input_guard is False


def test_removing_the_guard_also_stops_the_trim_loops():
    """Otherwise a user who asked for more room silently gets less: the request
    goes out untruncated while the payload is still trimmed to the default."""
    removed = limits.Limits(input_chars='0')
    assert removed.trimming_budget == limits.NO_CEILING
    kept = limits.Limits(input_chars='32000')
    assert kept.trimming_budget == 32000


def test_an_unusably_small_input_limit_is_reported_not_silently_clamped():
    resolved = limits.Limits(input_chars='500')
    assert '低于可用的下限' in resolved.problem
    assert resolved.input_limit == limits.DEFAULTS['input_chars']


def test_a_source_limit_of_zero_means_read_the_whole_paper():
    resolved = limits.Limits(source_chars='0')
    assert resolved.source_limit == 0


def test_underscores_and_commas_are_accepted():
    """People write 90_000 and 90,000 as well as 90000."""
    assert limits.Limits(source_chars='90_000').source_limit == 90000
    assert limits.Limits(source_chars='90,000').source_limit == 90000


@pytest.mark.parametrize('value', ['abc', '12.5', '-1', 'NaN'])
def test_a_bad_value_is_reported_and_the_defaults_stand(value):
    resolved = limits.Limits(source_chars=value) if value != 'NaN' else \
        limits.Limits(output_tokens=value)
    assert resolved.problem
    # And the tool still works on defaults rather than refusing to start.
    assert resolved.source_limit == limits.DEFAULTS['source_chars']


def test_the_analyzer_resolves_limits_once_per_run():
    """Two stages in one analysis must not disagree about the ceiling."""
    from paper_roulette.analysis import Analyzer
    analyzer = Analyzer()
    assert analyzer.limits is analyzer.limits
    assert analyzer.limits.describe()['input_guard'] is True
