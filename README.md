# HTF AVWAP

An intraday trend-pullback strategy built on weekly anchored VWAPs, with a backtest engine that avoids lookahead and fills conservatively.

Markets look chaotic, but disorder isn't the same as an absence of structure. James Gleick's *Chaos: Making a New Science* got me thinking about that line, and this repo tests one idea against it: does price respect the previous week's high and low, through an anchored VWAP?

Every result is checked against the things that fool backtests: spreads, years the settings never saw, shuffled data, random filters and the number of settings tried. Most of what looked like an edge didn't survive. What did is small, and the README says how small.

The aim isn't to make the data say yes. It's to build a method that can tell when the answer is no.

## The idea

Each week, two VWAPs are anchored to the previous week's high and low bars. When the 50 EMA crosses above the upper VWAP, the market has accepted prices above last week's range. The strategy waits for the first Stochastic RSI pullback in that move, then enters with the trend. The short side mirrors this below the lower VWAP.

| Piece | Rule |
| --- | --- |
| Trend | EMA 50 above the upper weekly AVWAP (long) or below the lower one (short) |
| Trigger | `B1` (momentum): Stoch RSI %K crosses back below 80 in a long, above 20 in a short (75–85 and 15–25 per asset). `B2` (dip-buyer): %K crosses up through 20–25 in a long, down through 75–80 in a short. Levels are set per asset |
| One shot per move | Only the first trigger after the EMA cross can trade, and only within 25–50 bars of it |
| Invalidation | Setup cancelled if any bar in the move closes back through the VWAP |
| Volume gate (Z gate) | Optional: the trigger bar's volume z-score must reach a minimum (0.0 or 0.5). Used on the `B2` assets |
| Channel gate | Optional: the gap between the two VWAPs must be at least 0.5–2 ATR |
| Time filters | Monday only 10:00–17:00 UTC with a channel of at least 2 ATR; New York open (09:00–10:30) skipped, or scored by the ML filter |
| ML filter | Optional: a LightGBM + CatBoost model scores each signal, and low scores are skipped |
| Exit | Stop 1.5–3 × ATR(14), target 1.5–3.5R, set per asset (1.5 ATR and 2R by default) |
| S/R target | Optional (`--sr-tp`): pull the target 0.25 ATR in front of the first daily/weekly pivot or monthly high/low before it, if that still leaves at least 1R |

The original system ran four variants. `configs.json` records which one each asset used:

| Variant | What it is | Assets traded |
|---|---|---|
| **B1 + ML** | momentum trigger, ML filter on | US100, US500, US30, DE40, J225, gold, silver, USDJPY, AUDJPY, AMZN, NVDA, TSLA |
| **B1** | momentum trigger, no ML | Brent, KWEB |
| **B2** | dip-buyer trigger with the volume gate, no ML | EURJPY, GBPJPY, SMH |
| **B2 + ML** | dip-buyer trigger with ML | none (only one inactive asset used it) |

## Backtest honesty

- Signals are computed only from bars that have closed. `test_no_lookahead.py` checks this: adding future bars must not change any earlier signal.
- Entry is at the **next** bar's open. If the data has `ask_*` columns, longs fill on the ask and shorts on the bid.
- **Gaps are filled at the open.** If a bar opens beyond the stop or target, the trade exits at that open, so an overnight gap through a stop can cost well over 1R.
- If one bar touches both the stop and the target, it counts as a stop.
- Results are in R (multiples of the initial risk), so they don't depend on account size.
- **Inverted channel** (fixed 2026-12-09): when the upper AVWAP sits below the lower one, EMA 50 can be above the upper line and below the lower one at once. The wave is now the one whose cross came last; before, the code only looked for a long wave there and missed some shorts (on 2 years of Capital.com 15m data, without the ML filter: 23 shorts on six assets, no long changed). `test_no_lookahead.py` covers it. The results below were produced before this fix.

## Results

All results below come from this repo's code, run the way the original system traded: tuned settings, ML filter and support/resistance targets (`--asset <name> --ml --sr-tp`). Each trade is shown three ways, with the same signals each time, so you can compare against your own broker's costs:

- **No spread:** fills at a single price.
- **Capital.com spread:** for 2024–26, Capital.com's own bid/ask quotes in the data. For 2014–22, each asset's median Capital.com spread from those quotes, as a percentage of price. For stocks this median includes overnight quotes, which are much wider than in the cash session, so it's a pessimistic case for stocks.
- **eToro spread:** a snapshot of eToro's quoted spread for each asset, taken in Nov 2026, as a percentage of price.

Spread doesn't shrink a stop or a target. It moves where they are hit, so some trades flip from win to loss. Drawdowns are measured on all trades in the order they closed, all assets combined.

### Out of sample: 2014 – 2022

The settings and model were tuned on 2024–26, so 2014–2022 is data they never saw. The run covers the 12 assets the original system traded that have 2014–22 data, on 15m bars.

| Assets | Trades | No spread | Capital.com spread | eToro spread |
|---|---|---|---|---|
| **All 12** | 2,578 | **+205.4R**, DD 78.3R | **−306.1R**, DD 307.1R | **+117.6R**, DD 93.0R |
| FX + gold (USDJPY, AUDJPY, gold) | 496 | +89.7R, DD 24.4R | +68.5R, DD 24.4R | +87.0R, DD 24.4R |
| Indices (US100, US500, J225, DE40 to mid-2020) | 961 | +96.6R, DD 32.0R | +49.0R, DD 36.8R | +70.2R, DD 34.6R |
| Stocks (AMZN, TSLA, NVDA, SMH, KWEB) | 1,120 | +19.2R, DD 84.6R | −423.6R, DD 423.6R | −39.7R, DD 97.7R |
| **Win rate, all 12** | | **32.0%** | 26.9% | **31.1%** |

The worst drawdown for all 12 (no spread or eToro spread) ran from December 2014 to June 2016. The longest losing streak is 20–21 trades.

By year, all 12 assets:

| | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|---|
| No spread | +56 | **−45** | +28 | +67 | +31 | +51 | **−40** | +35 | +24 |
| Capital.com spread | −39 | −82 | −35 | −5 | −35 | 0 | −62 | −18 | −29 |
| eToro spread | +39 | **−58** | +24 | +56 | +24 | +41 | **−45** | +27 | +11 |

By asset:

| Asset | Trades | No spread | Capital.com spread | eToro spread |
|---|---|---|---|---|
| US100 | 273 | +63.9R | +58.2R | +58.2R |
| USDJPY | 174 | +32.4R | +27.0R | +32.5R |
| Gold | 84 | +29.4R | +22.8R | +26.7R |
| AUDJPY | 238 | +27.9R | +18.7R | +27.9R |
| J225 | 271 | +33.8R | +7.4R | +16.8R |
| DE40 | 140 | +14.0R | +10.4R | +10.3R |
| US500 | 277 | −15.1R | −27.0R | −15.1R |
| AMZN | 196 | +8.3R | −32.7R | +5.1R |
| NVDA | 186 | −1.1R | −26.2R | −3.6R |
| KWEB | 329 | +22.0R | **−299.4R** | −6.8R |
| SMH | 197 | +11.3R | −38.9R | −12.7R |
| TSLA | 212 | −21.3R | −26.4R | −21.7R |

**What this says:**
- **FX, gold and indices survive any of these spreads.** Together they make +186R with no spread, +118R at Capital.com's spreads and +157R at eToro's, with drawdowns of 24–37R per group.
- **Stocks depend entirely on your broker, and lose at both.** At Capital.com's median spreads they lose 424R, almost all of it on KWEB, whose Capital.com spread is 0.39% of price against 0.04% at eToro. At eToro's spreads they lose 40R.
- **The edge is small.** On FX, gold and indices it's about +0.08–0.13R per trade, depending on spread. Across all 12 assets at eToro's spreads it's +0.05R per trade, with a 31% win rate, two losing years in nine and a 93R drawdown.
- **Support/resistance targets** raise the win rate by 3–4 points and cut the drawdown. Without them (`--sr-tp` off), the all-12 eToro result is +136.9R at a 27.8% win rate with a 105.5R drawdown. The higher total without them all comes from stocks; FX, gold and indices make more with them on.

### In sample: Nov 2024 – Nov 2026

**The settings and model were tuned on this period, so these numbers flatter the system.** 15m bars, crypto on 1h.

| Assets | Trades | No spread | Capital.com spread | eToro spread |
|---|---|---|---|---|
| **The 17 the original system traded** | 912 | **+295.5R**, DD 32.6R | **+77.8R**, DD 55.8R | **+260.7R**, DD 33.5R |
| Win rate, the 17 | | 37.0% | 31.2% | 35.9% |
| All 33 in `configs.json` | 1,763 | +417.4R, DD 46.8R | −110.2R, DD 178.8R | +249.7R, DD 49.1R |

By year, the 17 at eToro spreads: Nov–Dec 2024 −17R, 2025 +117R, 2026 +161R.

| Asset | Trades | No spread | Capital.com spread | eToro spread |
|---|---|---|---|---|
| KWEB | 72 | +65.6R | −50.0R | +60.7R |
| OIL_BRENT | 68 | +34.9R | +34.9R* | +22.8R |
| J225 | 54 | +33.0R | +32.9R | +32.9R |
| SMH | 73 | +24.2R | −4.8R | +22.3R |
| AMZN | 35 | +21.8R | +9.9R | +21.7R |
| US100 | 51 | +21.3R | +18.1R | +18.1R |
| NVDA | 45 | +18.8R | −9.7R | +9.8R |
| US500 | 48 | +18.3R | +18.2R | +18.3R |
| SILVER | 57 | +17.0R | +13.5R | +13.5R |
| DE40 | 58 | +12.4R | +12.4R | +12.4R |
| AUDJPY | 66 | +10.8R | +4.3R | +10.8R |
| GOLD | 14 | +6.2R | +6.1R | +6.1R |
| TSLA | 47 | +3.5R | +1.7R | +3.5R |
| EURJPY | 72 | +3.3R | −3.4R | +3.3R |
| US30 | 59 | +3.2R | +3.2R | +3.2R |
| GBPJPY | 67 | +3.1R | −7.5R | +3.1R |
| USDJPY | 26 | −2.0R | −2.0R | −2.0R |

\* No Capital.com quotes in this file, so no spread is charged in that column.

Compare the two periods: on the tuned period the 17 assets make +0.29R per trade at eToro spreads; on the 2014–22 data they never saw, +0.05R. Most of the in-sample edge is fitting.

### Does the ML filter help?

Turning on `--ml` changes two things: it drops low-scoring signals, and it trades New York open signals that plain B1 skips. The two tests below separate those effects on 2014–22, which the model never saw. Exits and eToro spreads are the same in every run.

**B1 without the filter**, all 12 assets, support/resistance targets, eToro spreads:

| | With ML | B1 alone |
|---|---|---|
| All 12 | +117.6R, DD 93R, 2,578 trades | +112.9R, DD 135R, 5,042 trades |
| R per trade | +0.046 | +0.022 |
| Win rate | 31.1% | 30.1% |
| FX + gold | +87.0R, DD 24R | +44.9R, DD 36R |
| Indices | +70.2R, DD 35R | +72.7R, DD 68R |
| Stocks | −39.7R, DD 98R | −4.8R, DD 80R |

B1 alone keeps about 96% of the net R. The filter halves the trades and cuts drawdown by about 40R; it helps FX and gold, does nothing for indices (their data has no volume) and hurts stocks.

**The model's picks against random picks** (`ml_vs_random.py`). Every B1 candidate is listed with neither gate and simulated on its own; a skipped candidate counts as 0R. The random runs keep the same number of signals as the model in each session bucket (New York open and four 6-hour UTC bands), 10,000 times.

| R per original candidate | Gold (367 candidates) | USDJPY (501 candidates) |
|---|---|---|
| Take every candidate | −0.047 | +0.056 |
| Plain B1 (New York open skipped) | +0.009 | +0.058 |
| ML picks | +0.073 (84 kept) | +0.065 (174 kept) |
| Random, same count per bucket (median) | +0.003 | +0.020 |
| ML beats this share of random runs | 96.9% | 90.1% |
| *Outside the New York open only (the sessions plain B1 trades):* | 337 candidates | 461 candidates |
| ML picks | +0.091 (80 kept) | +0.074 (169 kept) |
| Random, same count per bucket (median) | +0.012 | +0.022 |
| ML beats this share of random runs | 97.6% | 92.2% |

The model picks a little better than chance on both, which is borderline on two symbols. None of it comes from the New York open: the signals it admits there lost on both (4 on gold, 5 on USDJPY). Its scores rank trades only loosely; on USDJPY the lowest-scoring fifth did better than the middle three.

**Is the lower drawdown just from trading less?** Plain B1 trades on 2014–22, eToro spreads, with the same number of trades kept per asset as the filter kept, chosen at random 10,000 times:

| | Plain B1 | ML filter | Random, same count (median) | ML drawdown lower than | ML net R higher than |
|---|---|---|---|---|---|
| All 12 | +112.9R, DD 135R | +117.6R, DD 93R | +30.9R, DD 99R | 62% | 94% |
| FX + gold | +44.9R, DD 36R | +87.0R, DD 24R | +18.3R, DD 31R | 77% | 99% |
| Indices | +72.7R, DD 68R | +70.2R, DD 35R | +32.5R, DD 47R | 83% | 85% |
| Stocks | −4.8R, DD 80R | −39.7R, DD 98R | −19.6R, DD 80R | 14% | 27% |

Mostly yes: dropping half the trades at random gets drawdown down to 99R, close to the filter's 93R. Where the filter differs is profit. Random dropping halves net R; the filter keeps all of it. On stocks it's worse than random on both counts. Random dropping can't free up a later signal the way a real skip can, and the ML runs also include a few New York open trades plain B1 skips (they lost, see above), so this is approximate.

### Does the per-asset tuning do the work?

The same 12 assets on 2014–22, each run with one shared config instead of its own tune. Support/resistance targets on. Net R, max drawdown in brackets:

| | Tuned per asset | One config: B1 + ML, 2 ATR stop, 2.5R target | One config: repo defaults (1.5 ATR, 2R, no ML) |
|---|---|---|---|
| All 12, no spread | +205R (78) | +159R (64) | +214R (73) |
| All 12, eToro spreads | +118R (93) | +66R (70) | −15R (133) |
| FX + gold, eToro | +87R (24) | +80R (22) | +19R (68) |
| Indices, eToro | +70R (35) | +33R (39) | +22R (103) |
| Stocks, eToro | −40R | −47R | −56R |

Before spread, tuning adds little: the untuned defaults make as much as the tuned settings. After spread they lose, because a 1.5 ATR stop doubles the trade count and leaves each trade less room to absorb the spread. Much of what the tuning does is keep the spread small relative to each trade. FX and gold barely need it. The shared B1 + ML config is one setting for all assets, but it was chosen after seeing the 2024–26 data; the defaults were never tuned.

**Do good settings stay good?** 288 settings per asset on 2014–22 (Stoch RSI level 75/80/85 × minimum AVWAP gap 0/1/2 ATR × maximum wait 25/50 bars × ATR stop 1.5–3 × reward:risk 2–3.5), the rest of each tuned config, ML filter, S/R targets and eToro spreads unchanged. Each setting ranked on the first and second half separately:

| | Rank correlation, half 1 vs half 2 | Half 1's top 10%, average percentile in half 2 |
|---|---|---|
| AUDJPY | +0.45 | 80 |
| KWEB | +0.29 | 74 |
| US500 | +0.28 | 62 |
| J225 | +0.08 | 56 |
| AMZN, NVDA, USDJPY | −0.02 to +0.01 | 45–53 |
| SMH, DE40, gold | −0.10 to −0.19 | 56–58 |
| US100 | −0.25 | 47 |
| TSLA | −0.45 | 27 |
| Average of 12 | 0.00 | 55 (50 = chance) |

The best settings in one half say almost nothing about the other. US100, the most robust asset in every other test, ranks its settings backwards. Whatever edge there is sits in the setup (weekly AVWAP with the EMA trend, the ML filter on FX and gold), not in the exact numbers. The 288 settings share most of their trades, so each asset's correlation is noisy; the average is the figure to go by.

### How concentrated is the profit?

The tuned 2014–22 run at eToro spreads, with the best (or worst) days removed. Days are counted by exit date.

| | All | No best 5 days | No best 10 | No best 20 | No worst 5 |
|---|---|---|---|---|---|
| All 12 (1,460 days) | +117.6R | +56.4R | +4.6R | −86.8R | +163.4R |
| FX + gold | +87.0R | +51.8R | +26.4R | −8.6R | +97.1R |
| Indices | +70.2R | +33.0R | +3.0R | −52.2R | +86.3R |
| Stocks | −39.7R | −91.8R | −127.0R | −187.8R | +1.5R |

Ten days, 0.7% of the total, carry the whole 12-asset result. Part of that is the shape of the strategy (a 31% win rate with 2–3.5R targets makes profit lumpy, and bad days cluster too), but it also means a small change in the market can erase the edge. FX and gold hold up best.

### What caused the 2015 and 2020 drawdowns?

The same run, split by group over the worst stretch in each year and over the max drawdown:

| | Worst 2015 stretch | Worst 2020 stretch | Max drawdown (Dec 2014 – Jun 2016) |
|---|---|---|---|
| All 12 | −62.5R | −60.1R | −93.0R |
| Stocks | −47.3R | −44.4R | −82.3R (KWEB −52R) |
| Indices | −18.0R | −19.2R | −9.0R |
| FX + gold | +2.7R | +3.5R | −1.7R |
| Win rate (31% overall) | 25% | 24% | 26% |
| Average winner (2.60R overall) | 2.46R | 2.57R | 2.47R |

Mostly chop, mostly stocks. Winners stayed the same size; fewer trades won. Losses were no more clustered than usual: in the max drawdown, 58% of the R lost came on days with two or more stops, against 56% over the whole period. Correlated pairs played a small part: US100 and US500 were both stopped on the same day 44 times over nine years (−90R), but only 19R of that fell in 2015 and 2020; USDJPY and AUDJPY 11 times (−22R). A correlation cap would have helped little here, and a plain cap on open positions already failed (see "What was tried before this config"). Dropping stocks now because they lost here would use this period for selection, so it would no longer be out of sample.

### Does the edge survive the number of configs tried? (Deflated Sharpe)

The Deflated Sharpe Ratio (Bailey & López de Prado, 2014) asks how likely a Sharpe ratio is to be real, given how many configs were tried before picking it. Per-trade R at eToro spreads. The Optuna runs kept only the winning config, not the spread of results across trials, so the smallest plausible spread was assumed (every trial with zero edge). That makes these the most generous numbers the test can give. 0.95 is the usual bar.

2024–26, the tuning period, best of about 1,000 configs per asset:

| | Trades | Sharpe per trade | Deflated Sharpe | If only one config had been tried |
|---|---|---|---|---|
| KWEB (best) | 72 | +0.28 | 0.16 | 0.99 |
| J225 | 54 | +0.28 | 0.07 | 0.99 |
| US100 / US500 | ~50 | +0.23 | 0.04–0.05 | 0.95 |
| Gold | 14 | +0.21 | 0.005 | 0.79 |
| The other 11 of the 17 | 26–73 | −0.05 to +0.19 | 0.00–0.04 | 0.41–0.95 |

No asset's in-sample result can be told apart from the best of 1,000 tries on noise. With 14–73 trades per asset there isn't enough data to show it.

2014–22, the same configs, never tuned on. The configs were fixed before this data was used, so one config counts. The last column counts the roughly 30 checks run on this period as if each had been a try; most of them didn't select anything, so the honest value is somewhere between the two:

| | Trades | Sharpe per trade | One config | ~30 tries |
|---|---|---|---|---|
| FX + gold | 496 | +0.097 | 0.99 | 0.54 |
| US100 | 273 | +0.138 | 0.99 | 0.58 |
| Gold | 84 | +0.173 | 0.955 | 0.30 |
| USDJPY | 174 | +0.106 | 0.93 | 0.24 |
| Indices | 962 | +0.044 | 0.92 | 0.23 |
| All 12 | 2,578 | +0.025 | 0.90 | 0.20 |
| Stocks | 1,120 | −0.018 | 0.28 | 0.004 |

Only FX + gold and US100 on data the configs never saw get near the bar, and only if the later checks aren't counted. Trades on different assets overlap in time, so the group figures treat them as more independent than they are. A Probability of Backtest Overfitting test would need every trial's trades, which weren't saved.

### Does it beat shuffled days? (bootstrap null test)

50 fake copies of 2014–22, each built by replacing every day with a random real day of the same weekday from the same year. The bars are re-dated and chained onto the previous close. This keeps bar shapes, the intraday session pattern, overnight gaps and each year's volatility and drift. It destroys the order of days, which is what the weekly AVWAP filter is meant to pick up. Configs, ML filter and eToro spreads are unchanged.

| | Real | Shuffled mean (sd) | Real beats | z |
|---|---|---|---|---|
| FX + gold | +87.0R | +12.1R (38.7) | 98% | +1.94 |
| Indices | +70.2R | +3.1R (51.1) | 92% | +1.31 |
| Stocks | −39.7R | +24.0R (71.2) | 18% | −0.90 |
| All 12 | +117.6R | +39.2R (92.6) | 72% | +0.85 |

By asset: US100 beats all 50 copies (+58.2R against +4.8R), J225 94%, gold 92%, USDJPY 88%. KWEB, TSLA, SMH and US500 do worse than most shuffled copies.

The shuffled copies still average a profit, because each year keeps its overall drift and a trend filter collects some of it with no edge at all. That's why the real result is compared with the copies rather than with zero. FX + gold and US100 depend on the real order of days; stocks don't.

### Pre-2014: data nothing was chosen on

USDJPY and AUDJPY from Dukascopy 15-minute bid data, gold from the same feed as 2014–22, 2004 to the end of 2013. The tuned configs and ML model are unchanged; spreads are the same eToro and Capital.com figures (real spreads were wider then, so these results are flattering). The gold feed's clock ran 1 hour early before May 2011; this was checked against Dukascopy USDJPY around US data releases and corrected. Gold was used in an early experiment with an older version of the strategy, so it isn't completely untouched, but no config or the published model was chosen on it.

| | Trades | Net R (eToro) | R per trade | Win rate | Max DD | t |
|---|---|---|---|---|---|---|
| USDJPY | 183 | −11.0R | −0.060 | 26.8% | 44.3R | −0.51 |
| AUDJPY | 266 | +31.1R | +0.117 | 30.1% | 30.8R | 1.07 |
| Gold (from Jun 2004) | 110 | +29.2R | +0.265 | 34.5% | 15.3R | 1.50 |
| FX + gold | 559 | +49.3R | +0.088 | 29.9% | 48.4R | 1.20 |

Before spread: +60.2R (t = 1.45). At Capital.com spreads: +21.2R (t = 0.52). FX + gold by year: 2004 +5.7, 2005 +21.0, 2006 +9.2, 2007 −6.8, 2008 +18.8, 2009 +28.9, 2010 −3.2, 2011 +12.2, 2012 −7.8, 2013 −28.7.

Still positive, at about half the 2014–22 rate (+0.18R per trade), and not statistically significant. The individual results don't carry over: USDJPY was the best FX pair in 2014–22 and loses here, and +23.1R of gold's +29.2R came in 2008. Taken with the shuffle test and the Deflated Sharpe, the most this supports is a small edge in FX + gold, not a proven one.

### Does the Stoch RSI trigger add anything?

Each trend wave runs from the 50 EMA crossing a weekly AVWAP until it breaks back or the maximum wait runs out. Three ways of entering the same waves on 2014–22, all using only what was known at that bar: the Stoch RSI trigger, entering at the cross, and entering after a random delay drawn from the trigger's own delays (2,000 runs). 12 assets, tuned stops and targets, ML off, support/resistance targets, eToro spreads, each entry simulated on its own.

| Entry | Trades | Net R | R per trade |
|---|---|---|---|
| Stoch RSI trigger | 5,084 | +116R | +0.023 |
| At the cross | 8,957 | +179R | +0.020 |
| Random delay (median) | ~5,540 | +157R | +0.028 |

The trigger beats only 38% of the random-delay runs. By group: about even on FX and gold (51%), slightly better on indices (70%, but entering at the cross made +184R there against the trigger's +64R), and worse on stocks (18%). Waves that go on to trigger pay well if entered at the cross (+0.21R per trade), but at the cross you can't tell them apart from waves that break early, which lose (−0.23R). On this data the edge comes from the trend filter (EMA beyond last week's range), not the pullback timing. Stops and targets were tuned around the trigger entries, which if anything favours it.

### What if the weekly anchor lands on a gap or a holiday?

The week is a calendar week (the Sunday evening open starts the new one). Each AVWAP is anchored to the exact 15-minute bar of last week's high or low and runs on through the current week without resetting at Monday's open, so a weekend gap is just more bars in the running average. Short holiday weeks are used as they are; a week with under 20 bars leaves the next week with no AVWAP. Nothing else handles these cases, so this checks whether trades suffer when the anchor bar (the high for longs, the low for shorts) was unusual. 2014–22, tuned configs, ML filter, S/R targets, eToro spreads:

| Anchor bar was | Trades | R per trade | Other trades | p |
|---|---|---|---|---|
| A gap bar (opened at least 1 ATR from the previous close) | 197 | −0.35 | +0.08 | 0.01 |
| The first bar after 2 hours or more without data | 212 | −0.02 | +0.05 | 0.65 |
| On a US holiday, 24–26 Dec, 31 Dec–2 Jan, or a day with under 60% of the usual bars | 237 | −0.05 | +0.06 | 0.44 |

Holidays and thin days make no measurable difference. Gap-bar anchors do. The 1 ATR cutoff was set before looking; the effect holds from 0.5 to 2 ATR and fades at 3 ATR and above. It's negative in 7 of the 9 years, and on 2024–26, where no setting was chosen with this in mind, the same 36 trades average −0.13R against +0.40R for the rest.

It's almost all stocks. KWEB has 105 of the 197 trades and −52R of the −68R: it's a US-listed China ETF that gaps most mornings. FX and gold anchored on a gap bar 3 times in 9 years. Skipping these weeks would add about +68R to 2014–22, mostly by cutting stock losses, so it doesn't change which assets carry the edge. It isn't in the code.

### Generic defaults (no `--asset`, no `--ml`)

One config for every asset, with no tuning and no ML. On 35 assets over Nov 2024 – Nov 2026 it lost about −928R over 3,751 trades after spread. Only the US indices and J225 were clearly positive: US100 +27R, J225 +27R, US500 +25R and US30 +11R. Stocks and the JPY crosses lost the most. On 2014–22 across the 12 assets above it made +214R before spread and −15R at eToro spreads (see "Does the per-asset tuning do the work?"). Treat the defaults as a starting point to test, not a strategy.

### Not modelled

- **Admission rules:** the original system had margin-pool rules that decided which signals it could take. They aren't applied here.
- **Other costs:** commissions, overnight financing and slippage beyond the spread.
- **Data quality:** the 2014–22 index data has no volume (every bar is 1), so its VWAPs are equal-weighted, and the ML filter's two volume inputs are flat. FX, gold and stocks have real volume. To size the effect, the five indices were rerun on 2024–26 with volume set to 1: the lines moved by about 0.5 ATR and about a third of the signals changed, but the group result barely moved (+85.7R vs +84.9R, drawdown 22.5R vs 22.1R). Single indices swung a lot (US500 +18R → +4R, DE40 +12R → +25R). So the 2014–22 index total is a fair stand-in for the real strategy, but single-index figures for that period are rough.

### What was tried before this config

The count of variants tested is the bar any new gate has to clear. It wasn't logged as it went, so this is rebuilt from the original research scripts and logs, and it's a lower bound.

- **Parameter search: about 1,000 configurations per asset.** That's the sum of the trial budgets of the Optuna and grid searches over stop, target, trigger level, max wait, EMA length, AVWAP source, channel width, volume z-score window and threshold, Monday and New York open blocks, and ML threshold and weights. Reruns weren't counted.
- **Portfolio-level searches:** 1,200 trials over position allocation and 400 over a news filter.
- **Timeframes and anchors:** 5-minute to daily bars, and daily vs weekly AVWAP anchors. 15-minute bars with weekly anchors were kept.
- **ML filters:** LightGBM alone; LightGBM + CatBoost (kept); a retrained 32-asset ensemble; a meta-classifier; Google's TimesFM 2.5 forecasting model as an extra filter. TimesFM cut trades from 224 to 66–75 and net R from 232R to 69–77R on 2024–26, so it was dropped.
- **Exits and trade management:** support/resistance targets (kept); breakeven moves, partial take-profit, ladder trailing stops, multi-wave re-entries, RR capped at 2.5, stocks flat overnight, everything flat at the weekend. None of these was adopted. The original live system did add a news blackout (no entries from 30 minutes before to 10 minutes after high-impact releases) and closed stock positions before earnings; neither is in this repo's backtest.
- **Asset and signal rules:** no shorts on indices or stocks, skipping signals whose spread costs over 0.10R, an ML floor of 0.52, a cap on open positions, and adding new assets on one shared config (seven new markets, EURUSD). All failed on data they weren't tuned on.
- **Risk and regime rules:** cutting position size during drawdowns, and regime filters meant to sit out the losing years. Both were tried on 2014–22 with indices and FX/gold combined and rejected; spreading across more uncorrelated assets reduced the losing years more than either.
- **Order flow and bar types:** cumulative delta estimated from OHLC, used as a trigger in place of Stoch RSI (2014–22: +7R vs +81R) and as a weekly or rolling agreement filter. The weekly filter nearly doubled 2014–22 but was worse on 2024–26 and on Apr 2022 – Nov 2024; the rolling one helped in only one of the three periods. Heikin-Ashi bars, as a colour filter or as the input to every indicator, roughly halved net R on both 2024–26 and 2014–22. All rejected.
- **Other strategies, tested separately with locked rules on a held-out period:** a MACD fade of strong 1-hour candles, fair-value-gap retests and the "Silver Bullet" window, and a published gold ML model. None had an edge after spread.

The rejected ideas are listed so you don't have to repeat them. Many of them failed on only one sample, so a different version might still work. If you test a new gate, count how many versions you tried. A gain that only shows up after many attempts is likely just fitting.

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
python backtest.py gold.csv --asset GOLD --ml --sr-tp   # plus support/resistance targets, as the original ran
```

`--demo` runs on a synthetic random walk with no edge in it. A result near zero there is the expected outcome.

The CSV needs these columns: `time` (UTC), `open`, `high`, `low`, `close`, `volume`, on 15-minute bars. No data ships with the repo; use your own broker's export or a free source such as Dukascopy.

Two TradingView indicators draw the same AVWAP lines and EMA crosses (paste either into Pine Editor). Each line starts at its anchor candle, marked with a diamond. `htf_avwap_indicator.pine` shows only the latest week, for live use; `htf_avwap_indicator_history.pine` shows every week, for looking back at past signals.

## Tuned settings and the ML filter

`configs.json` holds the original system's settings for 33 assets: stop, target, trigger levels and filters. `active_in_original` marks the 17 it was trading. All of them were tuned on Nov 2024 – Oct 2026, so results on that period are in-sample.

`model/` holds the ML filter: a LightGBM + CatBoost ensemble that scores each signal from 15 bar features, saved in each library's own format (no pickles). With `--ml`, assets marked `ml_filter_in_original` keep only signals scoring at or above their threshold (0.47 by default). For every asset, signals in the New York open window need a score of at least 0.52 instead of being skipped. The model was trained on the same 2024–26 period. Outside it, its edge over random picks is small (see "Does the ML filter help?"). Check it on your own data with `python ml_vs_random.py your_data.csv --asset GOLD --spread 0.00005`.

## Layout

```
htf_avwap_indicator.pine          TradingView indicator, latest week only
htf_avwap_indicator_history.pine  TradingView indicator, every week
htf_avwap/indicators.py   weekly anchored VWAPs, EMA, ATR, Stoch RSI
htf_avwap/signals.py      bar-by-bar entry rules
htf_avwap/engine.py       trade simulator and R metrics
htf_avwap/ml.py           optional ML filter (features and scoring)
htf_avwap/levels.py       optional support/resistance targets
configs.json              per-asset tuned settings
model/                    LightGBM and CatBoost model files
backtest.py               command-line runner
ml_vs_random.py           ML filter's picks against random picks of the same size
test_no_lookahead.py      lookahead and fill checks
```

Not investment advice. Past results, in-sample or out, don't predict future ones.
