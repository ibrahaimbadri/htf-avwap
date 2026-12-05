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

These are results for the full original system: FX, gold, indices, commodities and stocks on 15m bars, with the per-asset parameters in `configs.json` and the ML filter in `model/`. They are net of spread, with stops that gap filled at the bar's open.

| Period | Trades | Win rate | Net R | R per trade | Max drawdown |
|---|---|---|---|---|---|
| Nov 2024 – Oct 2026, **in-sample** (all tuning done here) | 984 | 37.0% | +275.0 | +0.279 | 40.2R |
| 2014 – 2022, 14 assets, never tuned on | 2,744 | 32.2% | +149.5 | +0.054 | 88.0R |
| Apr 2022 – Oct 2024, 4 assets, never tuned on | 238 | 29.0% | +2.2 | +0.009 | 36.1R |

The in-sample row flatters the system. On data it was not tuned on, the edge is about +0.05R per trade or less. In 2014–2022, 2015 and 2020 lost money and the other years were positive. Apr 2022 – Oct 2024 was roughly flat (2022 and 2023 negative, 2024 positive).

### The generic defaults

Without `--asset` and `--ml`, the code uses one generic config and no ML filter, so it does **not** reproduce the table above. Run that way on 35 assets of 15m data (Nov 2024 – Nov 2026, net of spread on the 28 assets whose data included ask prices), it lost −724R over 3,751 trades. The only clearly positive group was the US indices and J225: US100 +27R, J225 +26R, US500 +24R and US30 +11R, with 36–41% win rates. Stocks and the JPY crosses lost the most. On 2012–2022 USDJPY, AUDJPY and gold, the defaults made +0.03R per trade before any spread, which is about zero.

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
python backtest.py gold.csv --asset GOLD          # tuned settings for one asset
pip install lightgbm catboost
python backtest.py gold.csv --asset GOLD --ml     # plus the ML filter
```

`--demo` runs on a synthetic random walk with no edge in it. A result near zero there is the expected outcome.

The CSV needs these columns: `time` (UTC), `open`, `high`, `low`, `close`, `volume`, on 15-minute bars. No data ships with the repo; use your own broker's export or a free source such as Dukascopy.

`htf_avwap_indicator.pine` draws the same AVWAP lines and EMA crosses in TradingView.

## Tuned settings and the ML filter

`configs.json` holds the original system's settings for 33 assets: stop, target, trigger levels and filters. `active_in_original` marks the 17 it was trading. All of them were tuned on Nov 2024 – Oct 2026, so results on that period are in-sample.

`model/` holds the ML filter: a LightGBM + CatBoost ensemble that scores each signal from 15 bar features, saved in each library's own format (no pickles). With `--ml`, assets marked `ml_filter_in_original` keep only signals scoring at or above their threshold (0.47 by default). For every asset, signals in the New York open window need a score of at least 0.52 instead of being skipped. The model was trained on the same 2024–26 period and showed no ranking power outside it. Use it to reproduce the in-sample results, not as evidence of an edge.

## Layout

```
htf_avwap/indicators.py   weekly anchored VWAPs, EMA, ATR, Stoch RSI
htf_avwap/signals.py      bar-by-bar entry rules
htf_avwap/engine.py       trade simulator and R metrics
htf_avwap/ml.py           optional ML filter (features and scoring)
configs.json              per-asset tuned settings
model/                    LightGBM and CatBoost model files
backtest.py               command-line runner
test_no_lookahead.py      lookahead and fill checks
```

Not investment advice. Past results, in-sample or out, don't predict future ones.
