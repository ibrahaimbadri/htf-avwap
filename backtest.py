"""Backtest the HTF AVWAP strategy on one OHLCV CSV.

    python backtest.py data.csv [--strategy B1|B2] [--atr-mult 1.5] [--rr 2.0] [--trades out.csv]
    python backtest.py data.csv --asset GOLD        # tuned settings from configs.json
    python backtest.py data.csv --asset GOLD --ml   # plus the optional ML filter
    python backtest.py data.csv --asset GOLD --ml --sr-tp   # plus support/resistance targets, as the original ran
    python backtest.py --demo        # synthetic random-walk data, no download needed

CSV columns: time (UTC), open, high, low, close, volume. 15-minute bars are what the strategy was built on.
Optional ask_open/ask_high/ask_low columns make the engine fill longs on the ask and shorts on the bid.
"""
import argparse
import json
import pathlib
from dataclasses import asdict

import numpy as np
import pandas as pd

from htf_avwap.signals import generate_signals
from htf_avwap.engine import simulate_trades, compute_performance_metrics


def load_csv(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = [c.lower() for c in df.columns]
    t = pd.to_datetime(df['time'], utc=True)
    df['time'] = t.dt.tz_localize(None)  # naive UTC, as the indicators expect
    return df.sort_values('time').reset_index(drop=True)


def synthetic_bars(n: int = 20_000, seed: int = 0) -> pd.DataFrame:
    """Random walk with no edge in it: a sane strategy should land near 0R here after costs."""
    rng = np.random.default_rng(seed)
    time = pd.date_range('2024-01-01', periods=n, freq='15min')
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.001, n)))
    open_ = np.r_[close[0], close[:-1]]
    wick = np.abs(rng.normal(0, 0.0007, n)) * close
    return pd.DataFrame({'time': time, 'open': open_, 'close': close,
                         'high': np.maximum(open_, close) + wick, 'low': np.minimum(open_, close) - wick,
                         'volume': rng.integers(100, 1000, n).astype(float)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('csv', nargs='?')
    ap.add_argument('--demo', action='store_true')
    ap.add_argument('--asset', help='use this asset\'s tuned settings from configs.json (overrides the three below)')
    ap.add_argument('--strategy', default='B1', choices=['B1', 'B2'])
    ap.add_argument('--atr-mult', type=float, default=1.5)
    ap.add_argument('--rr', type=float, default=2.0)
    ap.add_argument('--sr-tp', action='store_true', help='pull each target in front of the first support/resistance level')
    ap.add_argument('--ml', action='store_true', help='apply the optional ML filter (needs lightgbm and catboost)')
    ap.add_argument('--trades', help='write the trade list to this CSV')
    a = ap.parse_args()
    if not a.demo and not a.csv:
        ap.error('give a CSV path or --demo')

    cfg = {'strategy': a.strategy, 'atr_mult': a.atr_mult, 'rr_ratio': a.rr}
    if a.asset:
        cfgs = json.load(open(pathlib.Path(__file__).with_name('configs.json')))
        if a.asset not in cfgs:
            ap.error(f'unknown asset; choose from {", ".join(cfgs)}')
        cfg = cfgs[a.asset]
    cfg = {**cfg, 'sr_take_profit': a.sr_tp}
    df = synthetic_bars() if a.demo else load_csv(a.csv)
    model = None
    if a.ml:
        from htf_avwap.ml import SignalModel
        model = SignalModel()
    df, longs, shorts = generate_signals(df, cfg, model)
    trades = simulate_trades(df, longs, shorts, atr_mult=cfg['atr_mult'], rr_ratio=cfg['rr_ratio'])
    for key, val in compute_performance_metrics(trades).items():
        print(f'{key:>16}: {val}')
    if a.trades:
        pd.DataFrame([asdict(t) for t in trades]).to_csv(a.trades, index=False)
        print(f'trades written to {a.trades}')


if __name__ == '__main__':
    main()
