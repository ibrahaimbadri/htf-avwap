"""Does the ML filter pick better B1 candidates than random picks of the same size?

    python ml_vs_random.py gold.csv --asset GOLD [--spread 0.00005] [--seeds 10000]

Lists every B1 candidate with neither the New York open skip nor the ML filter, simulates each one on its own
(skipped = 0R), then compares the model's picks with random picks that keep the same count in each session bucket.
Use data the model was not trained on (it was fitted on Nov 2024 - Nov 2026). Needs lightgbm and catboost.
"""
import argparse
import json
import pathlib

import numpy as np
import pandas as pd

from backtest import load_csv
from htf_avwap.signals import generate_signals
from htf_avwap.engine import simulate_trades
from htf_avwap.ml import SignalModel
from htf_avwap.indicators import ny_minutes, NY_OPEN_WINDOW


def bucket(t):
    if NY_OPEN_WINDOW[0] <= ny_minutes(t) < NY_OPEN_WINDOW[1]:
        return 'NY open'
    return ['00-06 UTC', '06-12 UTC', '12-18 UTC', '18-24 UTC'][t.hour // 6]


def candidates(df, cfg, spread, window=20000):
    cfg = {**cfg, 'sr_take_profit': True, 'ml_filter_in_original': False, 'skip_ny_open': False}
    d, L, S = generate_signals(df, cfg, None)
    m = SignalModel()
    m.prepare(d, int(cfg.get('vol_z_lookback', 20)))
    if spread:
        for x in ('open', 'high', 'low'):
            d['ask_' + x] = d[x] * (1 + spread)
    rows = []
    for i in np.flatnonzero(L | S):
        is_long, t = bool(L[i]), pd.Timestamp(d['time'].iloc[i])
        b = bucket(t)
        p = m.score(i, is_long, float(cfg.get('lgb_weight', 0.5)))
        need = m.ny_open_threshold if b == 'NY open' else float(cfg.get('ml_prob_threshold', m.threshold))
        s = d.iloc[i:i + window].reset_index(drop=True)  # ponytail: one trade per slice; a trade open past `window` bars is dropped
        one, none = np.zeros(len(s), bool), np.zeros(len(s), bool)
        one[0] = True
        tr = simulate_trades(s, one if is_long else none, none if is_long else one,
                             atr_mult=cfg['atr_mult'], rr_ratio=cfg['rr_ratio'])
        if tr and tr[0].exit_time is not None:
            rows.append((t, b, p, p >= need, tr[0].r_return))
    return pd.DataFrame(rows, columns=['time', 'bucket', 'p', 'ml_pick', 'r'])


def random_picks(x, seeds, rng):
    """Net R per candidate for `seeds` random picks keeping the model's count in each bucket."""
    out = np.zeros(seeds)
    for _, g in x.groupby('bucket'):
        k, r = int(g.ml_pick.sum()), g.r.values
        if k:
            idx = np.argpartition(rng.random((seeds, len(r))), k - 1, axis=1)[:, :k]
            out += r[idx].sum(1)
    return out / len(x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('csv')
    ap.add_argument('--asset', required=True)
    ap.add_argument('--spread', type=float, default=0.0, help='spread as a fraction of price, if the CSV has no ask columns')
    ap.add_argument('--seeds', type=int, default=10000)
    a = ap.parse_args()
    cfg = json.load(open(pathlib.Path(__file__).with_name('configs.json')))[a.asset]
    x = candidates(load_csv(a.csv), cfg, a.spread)
    n = len(x)
    rnd = random_picks(x, a.seeds, np.random.default_rng(0))
    ml = x.r[x.ml_pick].sum() / n
    print(x.groupby('bucket').agg(candidates=('r', 'size'), ml_kept=('ml_pick', 'sum')).to_string())
    print(f'R per original candidate ({n} candidates, skips = 0)')
    print(f'  take all               {x.r.sum() / n:+.4f}')
    print(f'  plain B1 (skip NY open) {x.r[x.bucket != "NY open"].sum() / n:+.4f}')
    print(f'  ML picks ({int(x.ml_pick.sum())} kept)     {ml:+.4f}')
    print(f'  random, same count per bucket: median {np.median(rnd):+.4f}, 5-95% '
          f'[{np.percentile(rnd, 5):+.4f}, {np.percentile(rnd, 95):+.4f}]')
    print(f'  ML beats {(rnd < ml).mean() * 100:.1f}% of {a.seeds} random runs')


if __name__ == '__main__':
    main()
