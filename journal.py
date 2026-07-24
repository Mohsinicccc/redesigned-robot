#!/usr/bin/env python3
"""A small journal for logging and reviewing forex day trades."""

import argparse
import csv
import os
from dataclasses import dataclass, field

FIELDNAMES = ["date", "pair", "direction", "entry", "exit", "size", "notes"]
DEFAULT_LOG = "trades.csv"

LONG = "long"
SHORT = "short"


@dataclass
class Trade:
    date: str
    pair: str
    direction: str
    entry: float
    exit_price: float
    size: float
    notes: str = ""

    @property
    def pnl(self) -> float:
        """Profit or loss in quote-currency units."""
        move = self.exit_price - self.entry
        if self.direction == SHORT:
            move = -move
        return move * self.size

    @property
    def is_win(self) -> bool:
        return self.pnl > 0


def parse_row(row: dict) -> Trade:
    """Build a Trade from one CSV row, normalising direction casing."""
    direction = row["direction"].strip().lower()
    if direction not in (LONG, SHORT):
        raise ValueError(
            "direction must be 'long' or 'short', got {!r}".format(row["direction"])
        )
    return Trade(
        date=row["date"].strip(),
        pair=row["pair"].strip().upper(),
        direction=direction,
        entry=float(row["entry"]),
        exit_price=float(row["exit"]),
        size=float(row["size"]),
        notes=row.get("notes", "").strip(),
    )


def load_trades(path: str = DEFAULT_LOG) -> list:
    """Read every trade from the log. A missing log is an empty log."""
    if not os.path.exists(path):
        return []
    with open(path, newline="") as fh:
        return [parse_row(row) for row in csv.DictReader(fh)]


def append_trade(trade: Trade, path: str = DEFAULT_LOG) -> None:
    """Append one trade, writing a header first if the log is new."""
    is_new = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, "a", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDNAMES)
        if is_new:
            writer.writeheader()
        writer.writerow(
            {
                "date": trade.date,
                "pair": trade.pair,
                "direction": trade.direction,
                "entry": trade.entry,
                "exit": trade.exit_price,
                "size": trade.size,
                "notes": trade.notes,
            }
        )


def summarize(trades: list) -> dict:
    """Aggregate win rate and P/L across a list of trades."""
    wins = [t.pnl for t in trades if t.is_win]
    losses = [t.pnl for t in trades if not t.is_win]
    gross_loss = abs(sum(losses))
    return {
        "count": len(trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": len(wins) / len(trades) if trades else 0.0,
        "total_pnl": sum(t.pnl for t in trades),
        "avg_win": sum(wins) / len(wins) if wins else 0.0,
        "avg_loss": sum(losses) / len(losses) if losses else 0.0,
        "profit_factor": sum(wins) / gross_loss if gross_loss else 0.0,
    }


def format_summary(stats: dict) -> str:
    if not stats["count"]:
        return "No trades logged yet."
    return "\n".join(
        [
            "Trades:        {}".format(stats["count"]),
            "Wins/Losses:   {} / {}".format(stats["wins"], stats["losses"]),
            "Win rate:      {:.1%}".format(stats["win_rate"]),
            "Total P/L:     {:+.2f}".format(stats["total_pnl"]),
            "Avg win:       {:+.2f}".format(stats["avg_win"]),
            "Avg loss:      {:+.2f}".format(stats["avg_loss"]),
            "Profit factor: {:.2f}".format(stats["profit_factor"]),
        ]
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", default=DEFAULT_LOG, help="path to the trade log CSV")
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="log a trade")
    add.add_argument("date", help="YYYY-MM-DD")
    add.add_argument("pair", help="e.g. EURUSD")
    add.add_argument("direction", choices=[LONG, SHORT])
    add.add_argument("entry", type=float)
    add.add_argument("exit", type=float)
    add.add_argument("size", type=float, help="position size in units")
    add.add_argument("--notes", default="")

    sub.add_parser("stats", help="summarise the log")
    sub.add_parser("list", help="print every logged trade")

    args = parser.parse_args(argv)

    if args.command == "add":
        trade = Trade(
            date=args.date,
            pair=args.pair.upper(),
            direction=args.direction,
            entry=args.entry,
            exit_price=args.exit,
            size=args.size,
            notes=args.notes,
        )
        append_trade(trade, args.log)
        print("Logged {} {} P/L {:+.2f}".format(trade.direction, trade.pair, trade.pnl))
        return 0

    trades = load_trades(args.log)

    if args.command == "list":
        for t in trades:
            print(
                "{}  {:<8} {:<5} {:>10.5f} -> {:>10.5f}  {:+.2f}".format(
                    t.date, t.pair, t.direction, t.entry, t.exit_price, t.pnl
                )
            )
        return 0

    print(format_summary(summarize(trades)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
