#!/usr/bin/env python3
"""Tests for journal.py. Run with: python3 -m unittest -v"""

import os
import tempfile
import unittest

import journal
from journal import Trade


def make_trade(direction="long", entry=1.0850, exit_price=1.0875, size=10000):
    return Trade(
        date="2026-07-24",
        pair="EURUSD",
        direction=direction,
        entry=entry,
        exit_price=exit_price,
        size=size,
    )


class TestPnl(unittest.TestCase):
    def test_long_profits_when_price_rises(self):
        self.assertAlmostEqual(make_trade().pnl, 25.0)

    def test_long_loses_when_price_falls(self):
        trade = make_trade(entry=1.0875, exit_price=1.0850)
        self.assertAlmostEqual(trade.pnl, -25.0)

    def test_short_profits_when_price_falls(self):
        trade = make_trade(direction="short", entry=1.0875, exit_price=1.0850)
        self.assertAlmostEqual(trade.pnl, 25.0)

    def test_short_loses_when_price_rises(self):
        trade = make_trade(direction="short", entry=1.0850, exit_price=1.0875)
        self.assertAlmostEqual(trade.pnl, -25.0)

    def test_pnl_scales_with_size(self):
        self.assertAlmostEqual(make_trade(size=20000).pnl, 50.0)

    def test_breakeven_is_not_a_win(self):
        trade = make_trade(entry=1.0850, exit_price=1.0850)
        self.assertEqual(trade.pnl, 0.0)
        self.assertFalse(trade.is_win)


class TestParseRow(unittest.TestCase):
    def row(self, **overrides):
        base = {
            "date": "2026-07-24",
            "pair": "EURUSD",
            "direction": "long",
            "entry": "1.0850",
            "exit": "1.0875",
            "size": "10000",
            "notes": "",
        }
        base.update(overrides)
        return base

    def test_normalises_direction_and_pair_casing(self):
        trade = journal.parse_row(self.row(direction=" LONG ", pair=" eurusd "))
        self.assertEqual(trade.direction, "long")
        self.assertEqual(trade.pair, "EURUSD")

    def test_converts_numeric_fields_to_float(self):
        trade = journal.parse_row(self.row())
        self.assertIsInstance(trade.entry, float)
        self.assertIsInstance(trade.exit_price, float)
        self.assertIsInstance(trade.size, float)

    def test_rejects_unknown_direction(self):
        with self.assertRaises(ValueError):
            journal.parse_row(self.row(direction="sideways"))

    def test_notes_are_optional(self):
        row = self.row()
        del row["notes"]
        self.assertEqual(journal.parse_row(row).notes, "")


class TestLogRoundTrip(unittest.TestCase):
    def setUp(self):
        handle, self.path = tempfile.mkstemp(suffix=".csv")
        os.close(handle)
        os.unlink(self.path)  # we want the path, not the file

    def tearDown(self):
        if os.path.exists(self.path):
            os.unlink(self.path)

    def test_missing_log_reads_as_empty(self):
        self.assertEqual(journal.load_trades(self.path), [])

    def test_appended_trade_reads_back_identically(self):
        original = make_trade()
        journal.append_trade(original, self.path)
        (restored,) = journal.load_trades(self.path)
        self.assertEqual(restored.pair, original.pair)
        self.assertEqual(restored.direction, original.direction)
        self.assertAlmostEqual(restored.entry, original.entry)
        self.assertAlmostEqual(restored.exit_price, original.exit_price)
        self.assertAlmostEqual(restored.pnl, original.pnl)

    def test_header_is_written_only_once(self):
        journal.append_trade(make_trade(), self.path)
        journal.append_trade(make_trade(direction="short"), self.path)
        with open(self.path) as fh:
            lines = [line for line in fh if line.strip()]
        self.assertEqual(len(lines), 3)  # header + two trades
        self.assertTrue(lines[0].startswith("date,"))
        self.assertEqual(len(journal.load_trades(self.path)), 2)

    def test_notes_containing_commas_survive_the_round_trip(self):
        trade = make_trade()
        trade.notes = "faded the spike, then it kept going"
        journal.append_trade(trade, self.path)
        (restored,) = journal.load_trades(self.path)
        self.assertEqual(restored.notes, trade.notes)


class TestSummarize(unittest.TestCase):
    def setUp(self):
        # +25, +35, -23  -> the worked example in the README
        self.trades = [
            make_trade(entry=1.0850, exit_price=1.0875),
            make_trade(entry=1.2700, exit_price=1.2735),
            make_trade(direction="short", entry=1.0900, exit_price=1.0923),
        ]

    def test_empty_log_summarises_to_zeros_without_dividing_by_zero(self):
        stats = journal.summarize([])
        self.assertEqual(stats["count"], 0)
        self.assertEqual(stats["win_rate"], 0.0)
        self.assertEqual(stats["total_pnl"], 0)
        self.assertEqual(stats["profit_factor"], 0.0)

    def test_counts_and_rates(self):
        stats = journal.summarize(self.trades)
        self.assertEqual(stats["count"], 3)
        self.assertEqual(stats["wins"], 2)
        self.assertEqual(stats["losses"], 1)
        self.assertAlmostEqual(stats["win_rate"], 2 / 3)

    def test_pnl_aggregates(self):
        stats = journal.summarize(self.trades)
        self.assertAlmostEqual(stats["total_pnl"], 37.0)
        self.assertAlmostEqual(stats["avg_win"], 30.0)
        self.assertAlmostEqual(stats["avg_loss"], -23.0)
        self.assertAlmostEqual(stats["profit_factor"], 60.0 / 23.0)

    def test_profit_factor_guards_against_a_lossless_run(self):
        stats = journal.summarize([make_trade()])
        self.assertEqual(stats["losses"], 0)
        self.assertEqual(stats["profit_factor"], 0.0)


class TestFormatSummary(unittest.TestCase):
    def test_empty_log_gets_a_friendly_message(self):
        self.assertEqual(
            journal.format_summary(journal.summarize([])), "No trades logged yet."
        )

    def test_summary_reports_each_statistic(self):
        text = journal.format_summary(journal.summarize([make_trade()]))
        self.assertIn("Trades:        1", text)
        self.assertIn("Win rate:      100.0%", text)
        self.assertIn("Total P/L:     +25.00", text)


if __name__ == "__main__":
    unittest.main()
