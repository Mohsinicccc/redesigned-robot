#!/usr/bin/env python3
"""Tests for risk.py. Run with: python3 -m unittest -v"""

import unittest

from risk import RiskLimits, RiskManager


def manager(**overrides):
    params = {"starting_equity": 10000.0}
    params.update(overrides)
    return RiskManager(RiskLimits(**params))


class TestRiskLimitsValidation(unittest.TestCase):
    def test_rejects_non_positive_equity(self):
        with self.assertRaises(ValueError):
            RiskLimits(starting_equity=0)
        with self.assertRaises(ValueError):
            RiskLimits(starting_equity=-100)

    def test_rejects_fractions_outside_zero_to_one(self):
        with self.assertRaises(ValueError):
            RiskLimits(starting_equity=1000, risk_per_trade=0)
        with self.assertRaises(ValueError):
            RiskLimits(starting_equity=1000, risk_per_trade=1.5)
        with self.assertRaises(ValueError):
            RiskLimits(starting_equity=1000, max_drawdown=-0.1)

    def test_rejects_zero_open_positions(self):
        with self.assertRaises(ValueError):
            RiskLimits(starting_equity=1000, max_open_positions=0)


class TestPositionSizing(unittest.TestCase):
    def test_sizes_so_a_stop_out_costs_exactly_the_risk_budget(self):
        # 1% of 10,000 = $100 at risk; stop is $8 away -> 12.5 shares.
        rm = manager(risk_per_trade=0.01)
        self.assertAlmostEqual(rm.position_size(entry=100.0, stop=92.0), 12.5)

    def test_loss_at_the_stop_equals_the_risk_budget(self):
        # Concentration cap lifted so the risk budget is what binds.
        rm = manager(risk_per_trade=0.02, max_position_fraction=1.0)
        entry, stop = 50.0, 47.0
        shares = rm.position_size(entry, stop)
        self.assertAlmostEqual(shares * (entry - stop), 10000.0 * 0.02)

    def test_wider_stop_means_smaller_position(self):
        rm = manager()
        tight = rm.position_size(entry=100.0, stop=99.0)
        wide = rm.position_size(entry=100.0, stop=95.0)
        self.assertGreater(tight, wide)

    def test_works_the_same_for_a_stop_above_entry(self):
        # Short trade: stop sits above the entry. Distance is what matters.
        rm = manager()
        long_size = rm.position_size(entry=100.0, stop=98.0)
        short_size = rm.position_size(entry=100.0, stop=102.0)
        self.assertAlmostEqual(long_size, short_size)

    def test_concentration_cap_overrides_a_very_tight_stop(self):
        # A 1-cent stop would imply 10,000 shares of a $100 stock ($1M notional).
        # The 25% cap holds it to $2,500 -> 25 shares.
        rm = manager(risk_per_trade=0.01, max_position_fraction=0.25)
        self.assertAlmostEqual(rm.position_size(entry=100.0, stop=99.99), 25.0)

    def test_stop_equal_to_entry_is_rejected(self):
        with self.assertRaises(ValueError):
            manager().position_size(entry=100.0, stop=100.0)

    def test_non_positive_entry_is_rejected(self):
        with self.assertRaises(ValueError):
            manager().position_size(entry=0.0, stop=1.0)

    def test_wiped_out_account_sizes_to_zero_rather_than_going_negative(self):
        rm = manager()
        rm.record_close(-10000.0)
        self.assertEqual(rm.position_size(entry=100.0, stop=98.0), 0.0)

    def test_size_scales_down_as_equity_falls(self):
        rm = manager()
        before = rm.position_size(entry=100.0, stop=98.0)
        rm.record_close(-5000.0)
        after = rm.position_size(entry=100.0, stop=98.0)
        self.assertAlmostEqual(after, before / 2)


class TestDailyLossLimit(unittest.TestCase):
    def test_trading_pauses_once_the_daily_loss_is_hit(self):
        rm = manager(max_daily_loss=0.03)
        rm.record_close(-301.0, date="2026-07-24")  # -3.01% of 10,000
        allowed, reason = rm.can_open()
        self.assertFalse(allowed)
        self.assertIn("daily loss", reason)

    def test_a_loss_under_the_limit_does_not_pause(self):
        rm = manager(max_daily_loss=0.03)
        rm.record_close(-299.0, date="2026-07-24")
        self.assertTrue(rm.can_open()[0])

    def test_the_pause_lifts_on_the_next_day(self):
        rm = manager(max_daily_loss=0.03)
        rm.record_close(-400.0, date="2026-07-24")
        self.assertFalse(rm.can_open()[0])
        rm.begin_day("2026-07-25")
        self.assertTrue(rm.can_open()[0])

    def test_a_halted_account_can_still_be_restarted_the_next_day(self):
        # Regression: the pause used to be clearable only from record_close,
        # which a halted account can never reach — it cannot open to close.
        rm = manager(max_daily_loss=0.03)
        rm.record_close(-400.0, date="2026-07-24")
        self.assertFalse(rm.can_open()[0])
        rm.begin_day("2026-07-25")
        rm.open_position()  # would raise if still paused
        self.assertEqual(rm.open_positions, 1)

    def test_the_limit_follows_equity_rather_than_the_starting_balance(self):
        rm = manager(max_daily_loss=0.03, max_drawdown=0.9)
        rm.record_close(-2000.0, date="2026-07-24")  # equity now 8,000
        rm.begin_day("2026-07-25")
        rm.record_close(-200.0, date="2026-07-25")  # -2.5% of 8,000, under limit
        self.assertTrue(rm.can_open()[0])
        rm.record_close(-50.0, date="2026-07-25")  # -3.1% cumulative, over
        self.assertFalse(rm.can_open()[0])


class TestDrawdownStop(unittest.TestCase):
    def test_drawdown_is_measured_from_the_peak_not_the_start(self):
        rm = manager()
        rm.record_close(+5000.0)  # equity 15,000, new peak
        rm.record_close(-3000.0)  # equity 12,000
        self.assertAlmostEqual(rm.drawdown, 3000.0 / 15000.0)

    def test_hitting_the_drawdown_limit_stops_trading_for_good(self):
        rm = manager(max_drawdown=0.20)
        rm.record_close(-2000.0)  # -20% exactly
        self.assertTrue(rm.is_stopped)
        allowed, reason = rm.can_open()
        self.assertFalse(allowed)
        self.assertIn("max drawdown", reason)

    def test_a_new_day_does_not_clear_a_drawdown_stop(self):
        rm = manager(max_drawdown=0.20)
        rm.record_close(-2500.0, date="2026-07-24")
        rm.begin_day("2026-07-25")
        self.assertFalse(rm.can_open()[0])
        self.assertTrue(rm.is_stopped)

    def test_only_an_explicit_reset_clears_it(self):
        rm = manager(max_drawdown=0.20)
        rm.record_close(-2500.0)
        rm.reset()
        self.assertFalse(rm.is_stopped)
        self.assertTrue(rm.can_open()[0])
        self.assertAlmostEqual(rm.drawdown, 0.0)  # peak rebased to current equity

    def test_recovering_profits_reduces_the_drawdown(self):
        rm = manager(max_drawdown=0.50)
        rm.record_close(-2000.0)
        self.assertAlmostEqual(rm.drawdown, 0.20)
        rm.record_close(+1000.0)
        self.assertAlmostEqual(rm.drawdown, 0.10)


class TestConcurrentPositions(unittest.TestCase):
    def test_the_position_cap_is_enforced(self):
        rm = manager(max_open_positions=2)
        rm.open_position()
        rm.open_position()
        allowed, reason = rm.can_open()
        self.assertFalse(allowed)
        self.assertIn("already holding", reason)

    def test_closing_frees_a_slot(self):
        rm = manager(max_open_positions=1)
        rm.open_position()
        self.assertFalse(rm.can_open()[0])
        rm.record_close(+100.0)
        self.assertTrue(rm.can_open()[0])

    def test_opening_while_blocked_raises_rather_than_silently_allowing_it(self):
        rm = manager(max_open_positions=1)
        rm.open_position()
        with self.assertRaises(RuntimeError):
            rm.open_position()

    def test_position_count_never_goes_negative(self):
        rm = manager()
        rm.record_close(+50.0)
        self.assertEqual(rm.open_positions, 0)


class TestSnapshot(unittest.TestCase):
    def test_reports_state_and_the_reason_it_is_blocked(self):
        rm = manager(max_drawdown=0.20)
        rm.record_close(-2500.0, date="2026-07-24")
        snap = rm.snapshot()
        self.assertAlmostEqual(snap["equity"], 7500.0)
        self.assertAlmostEqual(snap["peak_equity"], 10000.0)
        self.assertAlmostEqual(snap["drawdown"], 0.25)
        self.assertFalse(snap["can_open"])
        self.assertIn("max drawdown", snap["blocked_because"])

    def test_a_healthy_account_reports_no_blocker(self):
        snap = manager().snapshot()
        self.assertTrue(snap["can_open"])
        self.assertEqual(snap["blocked_because"], "")


if __name__ == "__main__":
    unittest.main()
