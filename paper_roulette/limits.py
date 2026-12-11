"""How much the tool is allowed to read and write in one model call.

Why this is a module and not four constants
--------------------------------------------

These numbers used to be module constants in `analysis.py`, and three of them
are used in nine places. That was fine while they never changed. It stops being
fine the moment they become configurable: if each call site read the setting
itself, two calls in the same analysis could see different budgets — the
structure probe would measure against the old ceiling and the extraction stage
against the new one — and the failure would look like a model problem rather
than a configuration one. Reading them through one object keeps a single run
self-consistent.

What each one does, and what raising it costs
---------------------------------------------

`source_chars` — how much of a paper's text is read at all. Measured on the ten
papers in `runtime-data/corpus`: the longest is 81,730 characters, so the 90,000
default has never truncated anything here. It matters for a book or a long
thesis, where it silently drops the tail. Raising it means more extraction
chunks, which means more calls and more time, which is the honest trade.

`input_chars` — the ceiling on one request. This is a *guard*, not a target: a
request over it is refused before it is sent, which is the behaviour that keeps
an oversized prompt from being silently truncated by a gateway. Setting it to 0
removes the guard, and then an oversized request goes out and what comes back is
whatever the provider decides — including a truncated answer that still parses
and is therefore adopted. That is why removing it is available but not the
default, and why the settings page says what it costs.

`output_tokens` — the ceiling on one answer. This is a *multiplier* over each
stage's own budget rather than one number, because the stages genuinely differ:
extraction answers are long lists and a boundary check is a few fields. Scaling
them together is the useful knob; setting twenty numbers individually is not a
setting, it is a config file.

A value of `None` means "not configured" and falls back to the default, while an
explicit `0` means "no limit" for that knob. The two are kept distinct on
purpose: clearing the box in the settings page restores the default, while
typing 0 removes the guard. Collapsing them would make "undo my change" and "let
oversized requests through" the same gesture.
"""
from __future__ import annotations

#: Below this, a request cannot carry even the system prompt and a task, so the
#: value is treated as a mistake rather than a preference. Reported, not clamped
#: silently: someone who typed 500 should be told why nothing works.
MIN_USABLE_INPUT_CHARS = 2_000

#: No stage is allowed below this, whatever the multiplier. A stage cut off
#: mid-JSON produces a truncated answer, which is worse than a long one: it
#: costs a retry and, if the cut happens to parse, can be adopted.
MIN_STAGE_TOKENS = 1_000

#: Stands in for "no ceiling" in comparisons, rather than 0. Every trim loop
#: reads `<= budget`, and 0 would say "nothing fits" — the opposite of what
#: removing the limit means.
NO_CEILING = 10 ** 12

DEFAULTS = {
    'source_chars': 90_000,
    'input_chars': 16_000,
    'output_tokens': 1.0,
}


class LimitsError(Exception):
    """A configured limit that cannot be used, with the reason."""


def _as_int(value) -> int | None:
    """An integer, or None for "unset". Raises on anything that is neither.

    Negative values are refused rather than treated as "no limit": -1 as a
    character budget would compare as "less than everything" and quietly drop
    every page, which looks from the outside like a paper with no text.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        raise LimitsError('限制值不能是布尔值。')
    if isinstance(value, int):
        number = value
    else:
        text = str(value).strip()
        if not text:
            return None
        try:
            # Accept 90_000 and 90000 and 90,000: people write all three.
            number = int(text.replace('_', '').replace(',', '').replace(' ', ''))
        except ValueError:
            raise LimitsError('「%s」不是一个整数。' % str(value)[:40]) from None
    if number < 0:
        raise LimitsError('限制值不能是负数（填 0 表示不限）。')
    return number


def _as_multiplier(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise LimitsError('倍数不能是布尔值。')
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        raise LimitsError('「%s」不是一个数字。' % str(value)[:40]) from None
    if number != number or number in (float('inf'), float('-inf')):
        raise LimitsError('倍数必须是有限数字。')
    if number < 0:
        raise LimitsError('倍数不能是负数。')
    return number


class Limits:
    """The resolved limits for one run.

    Constructed once per analyzer, so every stage in a run measures against the
    same numbers. `problem` is set — rather than an exception raised — when a
    value is unusable, because a wrong setting should degrade to the default
    with a message the settings page can show, not stop the tool from starting.
    """

    def __init__(self, source_chars=None, input_chars=None, output_tokens=None):
        problem = ''
        try:
            self.source_chars = _as_int(source_chars)
            self.input_chars = _as_int(input_chars)
            self.output_tokens = _as_multiplier(output_tokens)
        except LimitsError as exc:
            problem = str(exc)
            self.source_chars = self.input_chars = self.output_tokens = None

        # A value below the usable floor is a mistake, not a preference.
        if self.input_chars is not None and 0 < self.input_chars < MIN_USABLE_INPUT_CHARS:
            problem = problem or (
                '单次请求字符上限设为 %d，低于可用的下限 %d，已按默认值 %d 处理。'
                % (self.input_chars, MIN_USABLE_INPUT_CHARS, DEFAULTS['input_chars']))
            self.input_chars = None
        self.problem = problem

    # -- resolved values -----------------------------------------------------
    #
    # `0` means "no limit" and `None` means "not configured". The two are kept
    # distinct on purpose: clearing the box restores the default, while typing 0
    # removes the guard. Collapsing them would make "undo my change" and "let
    # oversized requests through" the same action.

    @property
    def source_limit(self) -> int:
        """Characters of a paper to read. 0 = read all of it."""
        if self.source_chars is None:
            return DEFAULTS['source_chars']
        return self.source_chars

    @property
    def input_limit(self) -> int:
        """Ceiling on one request. 0 = no ceiling."""
        if self.input_chars is None:
            return DEFAULTS['input_chars']
        return self.input_chars

    @property
    def has_input_guard(self) -> bool:
        return self.input_limit > 0

    @property
    def trimming_budget(self) -> int:
        """The ceiling the trim-until-it-fits loops should measure against.

        When the guard is on this is the real ceiling. When someone removes the
        guard, trimming has to stop as well: the loops exist only to get under
        the ceiling, and a version that kept trimming to the default while
        sending without a guard would silently ignore the setting — the worst of
        both, since the user asked for more room and got less.
        """
        if not self.has_input_guard:
            return NO_CEILING
        return self.input_limit

    def tokens_for(self, requested: int) -> int:
        """Scale a stage's own budget by the configured multiplier. 0 = no ceiling.

        The stage budgets stay where they are — at the call site, next to the
        prompt they belong to — because a table here would be a second source of
        truth for seventeen numbers that would drift from the first. What is
        configurable is the *scale*, which is the knob a person actually wants.

        A multiplier of 0 returns 0, meaning "do not send max_tokens at all and
        let the provider decide". That is a real option on gateways whose default
        is generous, and a trap on ones whose default is small, which is why it
        is opt-in.
        """
        multiplier = 1.0 if self.output_tokens is None else self.output_tokens
        if multiplier == 0:
            return 0
        if not requested:
            return 0
        return max(MIN_STAGE_TOKENS, int(requested * multiplier))

    def describe(self) -> dict:
        """What the settings page and the report's audit should show."""
        return {
            'source_chars': self.source_limit,
            'input_chars': self.input_limit,
            'output_multiplier': 1.0 if self.output_tokens is None else self.output_tokens,
            'input_guard': self.has_input_guard,
            'problem': self.problem,
        }


def from_settings(value_of) -> Limits:
    """Build from the settings module, tolerating an unreadable settings file.

    `value_of` is passed in rather than imported so this module does not depend
    on `settings`, which imports back into the app. A settings file that cannot
    be read should leave the tool on its defaults, not stop it.
    """
    def read(key):
        try:
            return value_of(key)
        except Exception:
            return None
    return Limits(source_chars=read('limits.source_chars'),
                  input_chars=read('limits.input_chars'),
                  output_tokens=read('limits.output_tokens'))
