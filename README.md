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

## Strategy notes

`forex_day_trading_strategy.png` is the strategy diagram this journal is meant to
track against.
