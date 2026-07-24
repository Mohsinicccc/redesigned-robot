# TradingJourney

A plain-text journal for logging forex day trades and reviewing how they actually went.

Trades live in a CSV so they stay readable, diffable, and portable — no database, no
dependencies beyond the Python standard library.

## Requirements

Python 3.9 or newer. Nothing else.

## Usage

Log a trade:

```bash
python3 journal.py add 2026-07-24 EURUSD long 1.0850 1.0875 10000 --notes "London open breakout"
```

See every trade you've logged:

```bash
python3 journal.py list
```

Review your stats:

```bash
python3 journal.py stats
```

```
Trades:        3
Wins/Losses:   2 / 1
Win rate:      66.7%
Total P/L:     +37.00
Avg win:       +30.00
Avg loss:      -23.00
Profit factor: 2.61
```

By default everything reads and writes `trades.csv`. Point at a different file with
`--log`, which is handy for keeping a demo account separate from a live one:

```bash
python3 journal.py --log demo.csv stats
```

## The log format

| Column      | Meaning                                     |
| ----------- | ------------------------------------------- |
| `date`      | Trade date, `YYYY-MM-DD`                    |
| `pair`      | Currency pair, e.g. `EURUSD`                |
| `direction` | `long` or `short`                           |
| `entry`     | Entry price                                 |
| `exit`      | Exit price                                  |
| `size`      | Position size in units of the base currency |
| `notes`     | Free text — your reasoning, mistakes, setup |

P/L is `(exit - entry) * size` for longs and the negative of that for shorts, expressed
in units of the quote currency.

## Running the tests

```bash
python3 -m unittest -v
```

The suite uses only `unittest` from the standard library, so there's nothing to install.

## Risk management

`risk.py` does two separate jobs: deciding how big a position can be, and deciding
whether you are allowed to open one at all.

```python
from risk import RiskLimits, RiskManager

rm = RiskManager(RiskLimits(starting_equity=10000, risk_per_trade=0.01))

shares = rm.position_size(entry=100.0, stop=92.0)   # 12.5 — a stop-out costs $100

allowed, reason = rm.can_open()
if allowed:
    rm.open_position()
    rm.record_close(pnl=-100.0, date="2026-07-24")
```

**Sizing is driven by the stop, not by conviction.** `position_size` answers "how many
shares make a stop-out cost exactly 1% of equity?" A stop is mandatory — without one,
risk is undefined, so the call raises rather than guessing. A concentration cap
(`max_position_fraction`, 25% by default) overrides the risk budget when a very tight
stop would otherwise imply an enormous position, because a gap straight through your
stop ignores it entirely.

**Two gates, deliberately blunt:**

| Gate                          | Trips at              | Clears on             |
| ----------------------------- | --------------------- | --------------------- |
| Daily loss (`max_daily_loss`) | -3% since the session open | `begin_day()` — next session |
| Drawdown (`max_drawdown`)     | -20% from peak equity | `reset()` — manual only |

Both are fractions of *current* equity, so they scale down with the account instead of
staying anchored to your starting balance.

Why this matters, on a real losing streak of ten signals over three days:

| | Final equity | Return | Trades taken |
| --- | --- | --- | --- |
| No gates | 8,290 | -17.1% | 10 of 10 |
| Gates on | 10,010 | +0.1% | 6 of 10 |

Identical signals in an identical order. The daily loss limit sat out the worst four
trades. It does not make losing strategies profitable — it stops one bad day from
deciding the account.

## Strategy notes

`forex_day_trading_strategy.png` is the strategy diagram this journal is meant to
track against.
