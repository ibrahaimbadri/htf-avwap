# HTF AVWAP

An intraday trend-pullback strategy built on weekly anchored VWAPs, with a backtest engine that avoids lookahead and fills conservatively.

## The idea

Each week, two VWAPs are anchored to the previous week's high and low bars. When the 50 EMA crosses above the upper VWAP, the market has accepted prices above last week's range. The strategy waits for the first Stochastic RSI pullback in that move, then enters with the trend. The short side mirrors this below the lower VWAP.

| Piece | Rule |
| --- | --- |
| Trend | EMA 50 above the upper weekly AVWAP (long) or below the lower one (short) |
| Trigger | Stoch RSI %K crosses back below 80 in a long, above 20 in a short (`B1`); `B2` is the oversold-bounce variant |
| One shot per move | Only the first trigger after the EMA cross can trade, and only within 50 bars of it |
| Invalidation | Setup cancelled if any bar in the move closes back through the VWAP |
| Time filters | Monday only 10:00–17:00 UTC with a channel of at least 2 ATR; New York open (09:00–10:30) skipped |
| Exit | Stop 1.5 × ATR(14), target 2R by default |

## Backtest honesty

- Signals are computed only from bars that have closed. `test_no_lookahead.py` checks this: adding future bars must not change any earlier signal.
- Entry is at the **next** bar's open. If the data has `ask_*` columns, longs fill on the ask and shorts on the bid.
- If one bar touches both the stop and the target, it counts as a stop.
- Results are in R (multiples of the initial risk), so they don't depend on account size.

## Results, honestly

The original system was tuned on recent data, so its recent numbers are in-sample and are not quoted here. On data it had never seen, the full version (with per-asset parameters and an ML filter, neither included here) gave:

- **2014–2022, USDJPY / gold / AUDJPY, 15m:** +0.16R per trade over 485 trades (t ≈ 1.8). Only 4 of 9 years were positive.
- **2014–2022, US500 / US100 / DE40 / J225:** +0.07R per trade over 1,011 trades. 2 of 9 years were negative.
- **Apr 2022 – Nov 2024:** a losing period (profit factor 0.95, every year negative).

Summary: the edge is small and comes in lumps, and trading costs can wipe it out. Treat this repository as a research tool, not a money printer.

## Test it with your own broker

Costs differ a lot between brokers and instruments, so the numbers above won't carry over. Run the backtest on your own broker's data:

- Export 15-minute bid bars as `open`/`high`/`low`/`close`. Add the matching `ask_open`/`ask_high`/`ask_low` columns, and the engine will pay the spread on every entry and exit.
- Commissions, financing and per-trade fees are not modelled. Subtract them from each trade's R in the `--trades` output.
- Check the results on a demo account before you trust them with money.

## Use

```
pip install -r requirements.txt
python test_no_lookahead.py
python backtest.py --demo
python backtest.py your_data.csv --strategy B1 --atr-mult 1.5 --rr 2.0 --trades trades.csv
```

`--demo` runs on a synthetic random walk with no edge in it. A result near zero there is the expected outcome.

The CSV needs these columns: `time` (UTC), `open`, `high`, `low`, `close`, `volume`, on 15-minute bars. No data ships with the repo; use your own broker's export or a free source such as Dukascopy.

`htf_avwap_indicator.pine` draws the same AVWAP lines and EMA crosses in TradingView.

## Layout

```
htf_avwap/indicators.py   weekly anchored VWAPs, EMA, ATR, Stoch RSI
htf_avwap/signals.py      bar-by-bar entry rules
htf_avwap/engine.py       trade simulator and R metrics
backtest.py               command-line runner
test_no_lookahead.py      lookahead and fill checks
```

Not investment advice. Past results, in-sample or out, don't predict future ones.
