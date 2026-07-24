#!/usr/bin/env python3
"""Position sizing and the limits that stop a bad day becoming a blown account.

Two jobs, kept separate:

  *Sizing*   — given where your stop is, how many shares can you buy without
               risking more than a fixed slice of equity on this one trade?
  *Gating*   — should you be allowed to open anything at all right now?

The gates are deliberately blunt. A daily loss limit pauses trading until
tomorrow; a drawdown limit stops it for good and requires a human to restart.
Nothing here tries to be clever, because the failure mode this code exists to
prevent is a system that keeps trading while it is losing.
"""

from dataclasses import dataclass


@dataclass
class RiskLimits:
    """All limits are fractions of equity, not dollar amounts, so they scale."""

    starting_equity: float
    risk_per_trade: float = 0.01  # risk 1% of equity per trade
    max_position_fraction: float = 0.25  # never put >25% of equity in one name
    max_daily_loss: float = 0.03  # pause for the day after -3%
    max_drawdown: float = 0.20  # stop entirely after -20% from peak
    max_open_positions: int = 1

    def __post_init__(self):
        if self.starting_equity <= 0:
            raise ValueError("starting_equity must be positive")
        for field_name in (
            "risk_per_trade",
            "max_position_fraction",
            "max_daily_loss",
            "max_drawdown",
        ):
            value = getattr(self, field_name)
            if not 0 < value <= 1:
                raise ValueError(
                    "{} must be between 0 and 1, got {}".format(field_name, value)
                )
        if self.max_open_positions < 1:
            raise ValueError("max_open_positions must be at least 1")


class RiskManager:
    """Tracks equity and enforces the limits. One instance per account."""

    def __init__(self, limits: RiskLimits):
        self.limits = limits
        self.equity = limits.starting_equity
        self.peak_equity = limits.starting_equity
        self.open_positions = 0
        self._day = None
        self._day_start_equity = limits.starting_equity
        self._day_pnl = 0.0
        self._day_halted = False
        self._stopped_reason = None

    # ------------------------------------------------------------------ sizing

    def position_size(self, entry: float, stop: float) -> float:
        """Shares to buy so that being stopped out costs `risk_per_trade`.

        The stop is not optional. Without one there is no defined risk, so there
        is no defensible size — hence the ValueError rather than a guess.
        """
        if entry <= 0:
            raise ValueError("entry price must be positive")
        risk_per_share = abs(entry - stop)
        if risk_per_share == 0:
            raise ValueError("stop must differ from entry, or risk is undefined")
        if self.equity <= 0:
            return 0.0

        shares = (self.equity * self.limits.risk_per_trade) / risk_per_share

        # A tight stop implies a huge position. Cap it by notional exposure so a
        # gap through the stop cannot take out more than the concentration limit.
        max_notional = self.equity * self.limits.max_position_fraction
        return min(shares, max_notional / entry)

    # ------------------------------------------------------------------ gating

    def can_open(self) -> tuple:
        """Return (allowed, reason). Reason is empty when allowed."""
        if self._stopped_reason:
            return False, self._stopped_reason
        if self._day_halted:
            return False, "daily loss limit hit — paused until tomorrow"
        if self.open_positions >= self.limits.max_open_positions:
            return False, "already holding {} position(s)".format(self.open_positions)
        return True, ""

    @property
    def is_stopped(self) -> bool:
        """True once the drawdown limit trips. Only reset() clears this."""
        return self._stopped_reason is not None

    @property
    def drawdown(self) -> float:
        """Current fraction below peak equity, as a positive number."""
        if self.peak_equity <= 0:
            return 0.0
        return max(0.0, (self.peak_equity - self.equity) / self.peak_equity)

    # ----------------------------------------------------------------- updates

    def begin_day(self, date: str) -> None:
        """Start a trading session, clearing yesterday's daily-loss pause.

        This has to be callable from outside: the pause would otherwise only
        lift inside record_close, and a halted account cannot close anything
        because it cannot open anything. A drawdown stop is unaffected — that
        one only reset() clears.
        """
        self._roll_day(date)

    def open_position(self) -> None:
        allowed, reason = self.can_open()
        if not allowed:
            raise RuntimeError("cannot open a position: {}".format(reason))
        self.open_positions += 1

    def record_close(self, pnl: float, date: str = "") -> None:
        """Book a closed trade's P/L and re-check every limit."""
        self._roll_day(date)
        self.open_positions = max(0, self.open_positions - 1)
        self.equity += pnl
        self._day_pnl += pnl
        self.peak_equity = max(self.peak_equity, self.equity)
        self._check_limits()

    def _roll_day(self, date: str) -> None:
        if date and date != self._day:
            self._day = date
            self._day_start_equity = self.equity
            self._day_pnl = 0.0
            self._day_halted = False

    def _check_limits(self) -> None:
        if self.drawdown >= self.limits.max_drawdown:
            self._stopped_reason = "max drawdown {:.1%} reached — manual restart required".format(
                self.drawdown
            )
        if self._day_start_equity > 0:
            allowed_loss = self._day_start_equity * self.limits.max_daily_loss
            if self._day_pnl <= -allowed_loss:
                self._day_halted = True

    def reset(self) -> None:
        """Clear a drawdown stop. Deliberately manual — think before calling it."""
        self._stopped_reason = None
        self._day_halted = False
        self.peak_equity = self.equity

    # ------------------------------------------------------------------ report

    def snapshot(self) -> dict:
        allowed, reason = self.can_open()
        return {
            "equity": self.equity,
            "peak_equity": self.peak_equity,
            "drawdown": self.drawdown,
            "day_pnl": self._day_pnl,
            "open_positions": self.open_positions,
            "can_open": allowed,
            "blocked_because": reason,
        }
