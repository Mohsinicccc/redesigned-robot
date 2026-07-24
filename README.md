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

## Backtesting

`backtest.py` replays a strategy over historical bars and reports what it would have
done. Bars are a CSV with `timestamp,open,high,low,close`:

```bash
python3 backtest.py eurusd.csv --fast 10 --slow 30 --spread 0.0002
```

**Every fill is charged the spread**, and this is the point of the whole thing. Here is
the same strategy over the same 2,000 bars, run twice:

| Spread          | Trades | Win rate | Total P/L | Profit factor |
| --------------- | ------ | -------- | --------- | ------------- |
| 0 (unrealistic) | 73     | 37.0%    | -40.30    | 0.93          |
| 2 pips (real)   | 73     | 35.6%    | -186.30   | 0.72          |

The difference is exactly 73 trades × 2 pips × 10,000 units = 146.00. A backtest that
skips costs will tell you a losing strategy is nearly breakeven. Most published retail
backtests skip costs.

### Writing a strategy

Subclass `Strategy` and return the position you want to hold — `LONG`, `SHORT`, or
`FLAT`. The engine works out the trades:

```python
from strategy import Strategy, LONG, FLAT

class BuyTheDip(Strategy):
    name = "buy-the-dip"

    def on_bar(self, bar, history):
        if len(history) < 20:
            return FLAT
        average = sum(b.close for b in history[-20:]) / 20
        return LONG if bar.close < average * 0.999 else FLAT
```

`history` ends at the current bar, and that is all a strategy is allowed to see. Peeking
at future bars — lookahead bias — is the fastest way to build a backtest that lies to
you, so the engine never hands them over.

`MovingAverageCross` ships as a reference implementation. It is there because it is easy
to test, not because it makes money — as the table above shows, it doesn't.

## Running the tests

```bash
python3 -m unittest -v
```

The suite uses only `unittest` from the standard library, so there's nothing to install.

## Strategy notes

`forex_day_trading_strategy.png` is the strategy diagram this journal is meant to
track against.
