#!/usr/bin/env python3
"""Strategy interface and a couple of reference implementations.

A strategy is a function of market history to a *target position*. It says what
it wants to be holding right now — long, short, or flat — and the backtester
works out which trades that implies. Strategies never place orders themselves,
which is what makes them testable.
"""

from dataclasses import dataclass

LONG = "long"
SHORT = "short"
FLAT = "flat"


@dataclass
class Bar:
    """One OHLC candle."""

    timestamp: str
    open: float
    high: float
    low: float
    close: float


class Strategy:
    """Base class. Subclass and implement on_bar."""

    name = "unnamed"

    def on_bar(self, bar: Bar, history: list) -> str:
        """Return the position wanted after this bar: LONG, SHORT, or FLAT.

        `history` includes `bar` as its last element, so history[-1] is bar.
        A strategy may only look at history — anything else is lookahead bias,
        which is the fastest way to build a backtest that lies to you.
        """
        raise NotImplementedError


class AlwaysFlat(Strategy):
    """Does nothing. Useful as a control when testing the harness."""

    name = "always-flat"

    def on_bar(self, bar, history):
        return FLAT


class MovingAverageCross(Strategy):
    """Textbook fast/slow SMA crossover.

    This is a demonstration of the interface, not a recommendation — plain MA
    crossover is well known to perform poorly on its own once spread costs are
    taken into account. It is here because it is easy to reason about and easy
    to test against.
    """

    def __init__(self, fast: int = 10, slow: int = 30, allow_short: bool = True):
        if fast >= slow:
            raise ValueError("fast window must be shorter than slow window")
        self.fast = fast
        self.slow = slow
        self.allow_short = allow_short
        self.name = "ma-cross-{}-{}".format(fast, slow)

    def on_bar(self, bar, history):
        if len(history) < self.slow:
            return FLAT  # not enough data to form the slow average yet
        closes = [b.close for b in history]
        fast_ma = sum(closes[-self.fast :]) / self.fast
        slow_ma = sum(closes[-self.slow :]) / self.slow
        if fast_ma > slow_ma:
            return LONG
        if fast_ma < slow_ma:
            return SHORT if self.allow_short else FLAT
        return FLAT
