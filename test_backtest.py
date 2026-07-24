#!/usr/bin/env python3
"""Tests for backtest.py and strategy.py. Run with: python3 -m unittest -v"""

import os
import tempfile
import unittest

import backtest
from backtest import load_bars, max_drawdown, run_backtest
from strategy import FLAT, LONG, SHORT, AlwaysFlat, Bar, MovingAverageCross

SIZE = 10000.0
SPREAD = 0.0002


def bars_from(closes):
    """Build bars from a list of closes; OHLC are all the same for simplicity."""
    return [
        Bar(timestamp="t{}".format(i), open=c, high=c, low=c, close=c)
        for i, c in enumerate(closes)
    ]


class TestMovingAverageCross(unittest.TestCase):
    def test_rejects_fast_window_not_shorter_than_slow(self):
        with self.assertRaises(ValueError):
            MovingAverageCross(fast=30, slow=30)
        with self.assertRaises(ValueError):
            MovingAverageCross(fast=40, slow=30)

    def test_stays_flat_until_slow_window_is_full(self):
        strategy = MovingAverageCross(fast=2, slow=3)
        bars = bars_from([1.0, 2.0])
        self.assertEqual(strategy.on_bar(bars[0], bars[:1]), FLAT)
        self.assertEqual(strategy.on_bar(bars[1], bars[:2]), FLAT)

    def test_goes_long_when_fast_crosses_above_slow(self):
        strategy = MovingAverageCross(fast=2, slow=3)
        bars = bars_from([1.0, 2.0, 3.0])
        self.assertEqual(strategy.on_bar(bars[-1], bars), LONG)

    def test_goes_short_when_fast_crosses_below_slow(self):
        strategy = MovingAverageCross(fast=2, slow=3)
        bars = bars_from([5.0, 4.0, 3.0])
        self.assertEqual(strategy.on_bar(bars[-1], bars), SHORT)

    def test_long_only_mode_sits_out_instead_of_shorting(self):
        strategy = MovingAverageCross(fast=2, slow=3, allow_short=False)
        bars = bars_from([5.0, 4.0, 3.0])
        self.assertEqual(strategy.on_bar(bars[-1], bars), FLAT)


class TestRunBacktest(unittest.TestCase):
    def test_a_strategy_that_never_trades_produces_nothing(self):
        result = run_backtest(bars_from([1.0, 2.0, 3.0]), AlwaysFlat())
        self.assertEqual(result["trades"], [])
        self.assertEqual(result["stats"]["count"], 0)
        self.assertEqual(result["max_drawdown"], 0.0)

    def test_empty_bar_list_is_handled(self):
        result = run_backtest([], MovingAverageCross(fast=2, slow=3))
        self.assertEqual(result["trades"], [])
        self.assertEqual(result["bars"], 0)

    def test_rising_market_produces_one_profitable_long(self):
        result = run_backtest(
            bars_from([1.0, 2.0, 3.0, 4.0, 5.0]),
            MovingAverageCross(fast=2, slow=3, allow_short=False),
            size=SIZE,
            spread=0.0,
        )
        (trade,) = result["trades"]
        self.assertEqual(trade.direction, LONG)
        self.assertAlmostEqual(trade.entry, 3.0)
        self.assertAlmostEqual(trade.exit_price, 5.0)
        self.assertAlmostEqual(trade.pnl, 2.0 * SIZE)

    def test_falling_market_produces_one_profitable_short(self):
        result = run_backtest(
            bars_from([5.0, 4.0, 3.0, 2.0, 1.0]),
            MovingAverageCross(fast=2, slow=3),
            size=SIZE,
            spread=0.0,
        )
        (trade,) = result["trades"]
        self.assertEqual(trade.direction, SHORT)
        self.assertAlmostEqual(trade.pnl, 2.0 * SIZE)

    def test_open_position_is_closed_on_the_final_bar(self):
        bars = bars_from([1.0, 2.0, 3.0, 4.0, 5.0])
        result = run_backtest(
            bars,
            MovingAverageCross(fast=2, slow=3, allow_short=False),
            size=SIZE,
            spread=0.0,
        )
        # Nothing left unrealised: the one trade exits at the last close.
        self.assertEqual(len(result["trades"]), 1)
        self.assertAlmostEqual(result["trades"][0].exit_price, bars[-1].close)

    def test_reversal_closes_the_old_position_and_opens_the_new_one(self):
        # Up then decisively down: long first, then flipped short.
        result = run_backtest(
            bars_from([1.0, 2.0, 3.0, 4.0, 1.0, 0.5, 0.2]),
            MovingAverageCross(fast=2, slow=3),
            size=SIZE,
            spread=0.0,
        )
        directions = [t.direction for t in result["trades"]]
        self.assertEqual(directions, [LONG, SHORT])


class TestSpreadIsCharged(unittest.TestCase):
    """The whole point of the engine: costs must not be silently skipped."""

    def setUp(self):
        self.bars = bars_from([1.0, 2.0, 3.0, 4.0, 5.0])
        self.strategy = lambda: MovingAverageCross(fast=2, slow=3, allow_short=False)

    def run_with(self, spread):
        return run_backtest(
            self.bars, self.strategy(), size=SIZE, spread=spread
        )

    def test_round_trip_costs_exactly_one_spread(self):
        free = self.run_with(0.0)["stats"]["total_pnl"]
        costed = self.run_with(SPREAD)["stats"]["total_pnl"]
        self.assertAlmostEqual(free - costed, SPREAD * SIZE, places=6)

    def test_long_buys_the_ask_and_sells_the_bid(self):
        (trade,) = self.run_with(SPREAD)["trades"]
        self.assertAlmostEqual(trade.entry, 3.0 + SPREAD / 2)  # paid the ask
        self.assertAlmostEqual(trade.exit_price, 5.0 - SPREAD / 2)  # got the bid

    def test_spread_can_turn_a_winner_into_a_loser(self):
        # A one-tick move that does not cover a two-pip spread.
        bars = bars_from([1.0, 1.00005, 1.0001, 1.00015])
        result = run_backtest(
            bars,
            MovingAverageCross(fast=2, slow=3, allow_short=False),
            size=SIZE,
            spread=SPREAD,
        )
        self.assertEqual(len(result["trades"]), 1)
        self.assertLess(result["stats"]["total_pnl"], 0)


class TestMaxDrawdown(unittest.TestCase):
    def test_empty_curve_has_no_drawdown(self):
        self.assertEqual(max_drawdown([]), 0.0)

    def test_monotonic_gains_have_no_drawdown(self):
        self.assertEqual(max_drawdown([10.0, 20.0, 30.0]), 0.0)

    def test_measures_the_largest_peak_to_trough_dip(self):
        self.assertAlmostEqual(max_drawdown([10.0, 5.0, 20.0, 12.0]), -8.0)

    def test_drawdown_from_a_losing_start_is_negative(self):
        self.assertAlmostEqual(max_drawdown([-5.0, -12.0]), -12.0)


class TestLoadBars(unittest.TestCase):
    def setUp(self):
        handle, self.path = tempfile.mkstemp(suffix=".csv")
        with os.fdopen(handle, "w") as fh:
            fh.write("timestamp,open,high,low,close\n")
            fh.write("2026-07-01T09:00,1.0850,1.0860,1.0845,1.0855\n")
            fh.write("2026-07-01T09:05,1.0855,1.0870,1.0850,1.0868\n")

    def tearDown(self):
        os.unlink(self.path)

    def test_reads_every_row_as_a_bar(self):
        bars = load_bars(self.path)
        self.assertEqual(len(bars), 2)
        self.assertEqual(bars[0].timestamp, "2026-07-01T09:00")
        self.assertAlmostEqual(bars[0].close, 1.0855)
        self.assertAlmostEqual(bars[1].high, 1.0870)

    def test_prices_are_floats(self):
        bar = load_bars(self.path)[0]
        for value in (bar.open, bar.high, bar.low, bar.close):
            self.assertIsInstance(value, float)


class TestNoLookahead(unittest.TestCase):
    def test_strategy_only_ever_sees_bars_up_to_the_current_one(self):
        seen = []

        class Recorder(AlwaysFlat):
            def on_bar(self, bar, history):
                seen.append((bar.timestamp, len(history), history[-1].timestamp))
                return FLAT

        run_backtest(bars_from([1.0, 2.0, 3.0]), Recorder())
        self.assertEqual(
            seen, [("t0", 1, "t0"), ("t1", 2, "t1"), ("t2", 3, "t2")]
        )


if __name__ == "__main__":
    unittest.main()
