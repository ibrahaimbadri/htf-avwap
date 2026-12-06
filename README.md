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
- **Gaps are filled at the open.** If a bar opens beyond the stop or target, the trade exits at that open, so an overnight gap through a stop can cost well over 1R.
- If one bar touches both the stop and the target, it counts as a stop.
- Results are in R (multiples of the initial risk), so they don't depend on account size.

## Results

All results below are from this repo's code. They're shown **before spread** (fills at a single price) and **after spread** (longs buy at the ask, shorts sell at the bid), so you can judge them against your own broker's costs. Spread doesn't shrink a stop or a target. It moves where they are hit, so some trades flip from win to loss, and a gap can make a loss larger. Where the spread is small next to the stop (indices, gold), the two columns are close or identical.

### Out of sample: 2014 – 2022, tuned settings + ML (`--asset <name> --ml`)

The settings and model were tuned on 2024–26, so 2014–2022 is data they never saw. The run covers the 12 assets the original system traded that have 2014–22 data, on 15m bars. Spread here is a fixed percentage of price per asset, taken from a typical retail CFD spread table.

| Assets | Trades | Before spread | After spread | Win rate |
|---|---|---|---|---|
| **All 12** | 2,578 | **+210.1R** (+0.082 per trade) | **+136.9R** (+0.053 per trade) | 27.8% |
| FX + gold (USDJPY, AUDJPY, gold) | 496 | +75.1R | +75.0R | 26.8% |
| Indices (US100, US500, J225, DE40 to mid-2020) | 961 | +86.3R | +64.0R | 28.2% |
| Stocks (AMZN, TSLA, NVDA, SMH, KWEB) | 1,120 | +48.6R | −2.1R | 27.9% |

By year, all 12 after spread: 2014 +36, **2015 −69**, 2016 +10, 2017 +56, 2018 +35, 2019 +53, **2020 −44**, 2021 +29, 2022 +31. That's 7 of 9 years positive.

By asset, after spread: US100 +51, USDJPY +33, AUDJPY +22, gold +20, AMZN +19, DE40 +13, J225 +11, KWEB +9, NVDA −1, SMH −9, US500 −11, TSLA −20.

**What this says:** about +0.05R per trade after costs, with two bad years in nine. The FX, gold and index results hold up. The stocks earn nothing after spread and gaps. This is a small edge, not a money printer.

### In sample: Nov 2024 – Nov 2026, tuned settings + ML

**The settings and model were tuned on this period, so these numbers flatter the system.** The data covers 15m bars (crypto on 1h), with spread from the data vendor's quotes.

| Assets | Trades | Before spread | After spread | Win rate before / after |
|---|---|---|---|---|
| The 17 the original system traded | 912 | +311.8R (+0.34 per trade) | +91.3R (+0.10 per trade) | 33.8% / 28.5% |
| All 33 in `configs.json` | 1,762 | +441.6R (+0.25 per trade) | −110.5R (−0.06 per trade) | 33.9% / 26.5% |

By year, the 17 after spread: Nov–Dec 2024 −22R, 2025 +32R, 2026 +82R.

| Asset | ML filter | Trades | Before spread | After spread |
|---|---|---|---|---|
| J225 | yes | 54 | +37.2R | +37.1R |
| OIL_BRENT* | no | 68 | +32.0R | +32.0R |
| DE40 | yes | 58 | +23.0R | +23.0R |
| US100 | yes | 51 | +23.8R | +20.5R |
| US500 | yes | 48 | +18.5R | +18.5R |
| AMZN | yes | 35 | +30.6R | +15.2R |
| SILVER | yes | 57 | +24.0R | +10.4R |
| GOLD | yes | 14 | +8.1R | +8.1R |
| US30 | yes | 59 | +4.8R | +4.8R |
| TSLA | yes | 47 | +4.4R | +2.5R |
| AUDJPY | yes | 66 | +6.0R | −0.6R |
| EURJPY | no | 72 | +2.6R | −1.5R |
| SMH | no | 73 | +25.6R | −1.9R |
| USDJPY | yes | 26 | −2.0R | −2.0R |
| GBPJPY | no | 67 | −0.1R | −10.9R |
| NVDA | yes | 45 | +13.5R | −13.6R |
| KWEB | no | 72 | +59.9R | −50.2R |

\* No spread in the data, so its after-spread figure includes no cost.

The stock rows show how much spread matters. KWEB goes from +60R to −50R, so a broker with tighter spreads keeps much more of the before-spread column.

### Generic defaults (no `--asset`, no `--ml`)

One config for every asset, with no tuning and no ML. On 35 assets over Nov 2024 – Nov 2026 it lost about −928R over 3,751 trades after spread. Only the US indices and J225 were clearly positive: US100 +27R, J225 +27R, US500 +25R and US30 +11R. Stocks and the JPY crosses lost the most. On 2012–2022 USDJPY, AUDJPY and gold it made +0.03R per trade before spread, which is about zero. Treat the defaults as a starting point to test, not a strategy.

### Not modelled

- **Admission rules:** the original system had margin-pool rules that decided which signals it could take. They aren't applied here.
- **Moved targets:** the original sometimes moved the target to a nearby support or resistance level. This engine always uses the fixed RR target.
- **Other costs:** commissions, overnight financing and slippage beyond the spread.
- **Data quality:** the 2014–22 index data has no volume, so its VWAPs are equal-weighted.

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
