#!/usr/bin/env python3
"""Replay a strategy over historical bars and report what it would have done.

Every fill is charged the spread. This matters more than anything else in the
engine: a strategy that looks profitable at zero cost and unprofitable at a
realistic spread is unprofitable, and the difference is often the entire edge.
"""

import argparse
import csv
import os

from journal import Trade, format_summary, summarize
from strategy import FLAT, LONG, SHORT, Bar, MovingAverageCross

DEFAULT_SPREAD = 0.0002  # 2 pips on a 5-decimal pair
DEFAULT_SIZE = 10000.0


def load_bars(path: str) -> list:
    """Read OHLC bars from a CSV with timestamp,open,high,low,close columns."""
    with open(path, newline="") as fh:
        return [
            Bar(
                timestamp=row["timestamp"].strip(),
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
            )
            for row in csv.DictReader(fh)
        ]


def run_backtest(bars, strategy, size=DEFAULT_SIZE, spread=DEFAULT_SPREAD) -> dict:
    """Replay `strategy` over `bars`, returning the trades it would have taken.

    Fills happen at the close of the bar that produced the signal, crossing the
    spread: you buy at the ask and sell at the bid. Any position still open when
    the data runs out is closed on the final bar, so nothing is left unrealised.
    """
    half = spread / 2.0

    def buy_at(close):
        return close + half  # you pay the ask

    def sell_at(close):
        return close - half  # you receive the bid

    position = FLAT
    entry_price = 0.0
    entry_stamp = ""
    trades = []
    equity = []
    running = 0.0
    history = []

    def close_position(bar):
        nonlocal position, running
        exit_price = sell_at(bar.close) if position == LONG else buy_at(bar.close)
        trade = Trade(
            date=entry_stamp,
            pair=getattr(strategy, "pair", "BACKTEST"),
            direction=position,
            entry=entry_price,
            exit_price=exit_price,
            size=size,
            notes="{} -> {}".format(entry_stamp, bar.timestamp),
        )
        trades.append(trade)
        running += trade.pnl
        equity.append(running)
        position = FLAT

    for bar in bars:
        history.append(bar)
        target = strategy.on_bar(bar, history)
        if target == position:
            continue
        if position != FLAT:
            close_position(bar)
        if target != FLAT:
            position = target
            entry_price = buy_at(bar.close) if target == LONG else sell_at(bar.close)
            entry_stamp = bar.timestamp

    if position != FLAT and bars:
        close_position(bars[-1])

    return {
        "strategy": strategy.name,
        "bars": len(bars),
        "trades": trades,
        "equity": equity,
        "max_drawdown": max_drawdown(equity),
        "stats": summarize(trades),
    }


def max_drawdown(equity: list) -> float:
    """Largest peak-to-trough dip in the cumulative P/L curve. Zero or negative."""
    peak = 0.0
    worst = 0.0
    for point in equity:
        peak = max(peak, point)
        worst = min(worst, point - peak)
    return worst


def format_result(result: dict) -> str:
    lines = [
        "Strategy:      {}".format(result["strategy"]),
        "Bars replayed: {}".format(result["bars"]),
        "",
        format_summary(result["stats"]),
    ]
    if result["trades"]:
        lines.append("Max drawdown:  {:.2f}".format(result["max_drawdown"]))
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bars", help="CSV of historical bars")
    parser.add_argument("--fast", type=int, default=10)
    parser.add_argument("--slow", type=int, default=30)
    parser.add_argument("--size", type=float, default=DEFAULT_SIZE)
    parser.add_argument(
        "--spread",
        type=float,
        default=DEFAULT_SPREAD,
        help="round-trip spread in price units (default 0.0002 = 2 pips)",
    )
    args = parser.parse_args(argv)

    if not os.path.exists(args.bars):
        parser.error("no such file: {}".format(args.bars))

    strategy = MovingAverageCross(fast=args.fast, slow=args.slow)
    result = run_backtest(
        load_bars(args.bars), strategy, size=args.size, spread=args.spread
    )
    print(format_result(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
