"""Bar-by-bar signal generation for the HTF AVWAP strategy.

For each closed bar i it asks the same question a live scanner asks at that bar's close,
using only bars 0..i, so signals carry no lookahead (see test_no_lookahead.py).

Setup:
  trend   EMA(50) above the upper weekly AVWAP (long) / below the lower weekly AVWAP (short)
  wave    bars since EMA crossed that AVWAP; only the FIRST trigger in a wave can trade
  trigger Stoch RSI %K pullback (B1: crosses back below 80 in a long, above 20 in a short;
          B2: crosses up through 25 in a long, down through 75 in a short)
  filters max bars since the cross, strict close invalidation, optional volume z-score and
          minimum AVWAP channel width, Monday 10:00-17:00 UTC with a 2-ATR channel,
          and the 09:00-10:30 New York open skipped (or, with the optional ML model, scored).
"""
import numpy as np
import pandas as pd

from .indicators import (compute_htf_anchored_vwaps, calculate_ema, calculate_atr,
                         calculate_stoch_rsi, ny_minutes, NY_OPEN_WINDOW, NY_RTH)
from .levels import build_sr_context, sr_levels_at, level_take_profit

DEFAULT_CFG = {
    'strategy': 'B1',            # 'B1' or 'B2'
    'avwap_src_mode': 'close',   # 'close', 'hlc3' or 'extreme'
    'ema_length': 50,
    'b1_ob_level': 80.0,
    'os_thresh': 25.0,
    'ob_thresh': 75.0,
    'invalidation': 'strict',    # 'strict' or 'loose'
    'max_wait_bars': 50,
    'vol_z_min': None,
    'vol_z_lookback': 20,
    'min_avwap_gap_atr': 0.0,
    'skip_ny_open': True,
    'ml_filter_in_original': False,
    'sr_take_profit': False,     # pull the target in front of the first support/resistance level (as the original did)
    'rth_only': False,
    'atr_mult': 1.5,
    'rr_ratio': 2.0,
}


def add_indicators(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    df = compute_htf_anchored_vwaps(df, src_mode=cfg['avwap_src_mode'])
    df['ema50'] = calculate_ema(df['close'], int(cfg['ema_length']))
    df['atr14'] = calculate_atr(df, 14)
    df['stoch_k'], df['stoch_d'], _ = calculate_stoch_rsi(df)
    vz = int(cfg['vol_z_lookback'])
    vol = df['volume']
    std = vol.rolling(vz).std().replace(0, np.nan)
    df['vol_z'] = ((vol - vol.rolling(vz).mean()) / std).fillna(0.0)
    return df


def wave_direction(i: int, ema, up, lo):
    """(cross_index, is_long) of the wave bar i belongs to, or None.

    With an inverted channel (upper AVWAP below the lower one) EMA 50 can sit above the upper line and below the
    lower one at once; the wave is then the one whose cross came last (a same-bar tie goes long).
    """
    waves = []
    if ema[i] > up[i]:
        c = next((j for j in range(i, 0, -1) if ema[j] > up[j] and ema[j-1] <= up[j-1]), None)
        if c is not None:
            waves.append((c, 1, True))
    if ema[i] < lo[i]:
        c = next((j for j in range(i, 0, -1) if ema[j] < lo[j] and ema[j-1] >= lo[j-1]), None)
        if c is not None:
            waves.append((c, 0, False))
    if not waves:
        return None
    cross, _, is_long = max(waves)
    return cross, is_long


def generate_signals(df: pd.DataFrame, cfg: dict = None, model=None):
    """Returns (df_with_indicators, long_signals, short_signals) as boolean arrays.

    model: an htf_avwap.ml.SignalModel, or None. With it, assets whose config has ml_filter_in_original
    keep only signals scoring >= ml_prob_threshold, and the New York open window is traded at >= 0.52.
    """
    cfg = {**DEFAULT_CFG, **(cfg or {})}
    df = add_indicators(df, cfg)
    if model is not None:
        model.prepare(df, int(cfg['vol_z_lookback']))
    n = len(df)
    ema, up, lo = df['ema50'].values, df['upper_avwap'].values, df['lower_avwap'].values
    close, atr, k, vz = df['close'].values, df['atr14'].values, df['stoch_k'].values, df['vol_z'].values
    times = pd.to_datetime(df['time'])
    strict = cfg['invalidation'] == 'strict'
    vz_min, min_gap, max_wait = cfg['vol_z_min'], float(cfg['min_avwap_gap_atr']), int(cfg['max_wait_bars'])
    b2 = cfg['strategy'] == 'B2'
    ob, os_ = float(cfg['b1_ob_level']), 100.0 - float(cfg['b1_ob_level'])
    b2_os, b2_ob = float(cfg['os_thresh']), float(cfg['ob_thresh'])

    def gap_atr(j):
        return abs(up[j] - lo[j]) / (atr[j] if atr[j] > 0 else 1.0)

    def trigger(j, is_long):
        if b2:
            return (k[j-1] <= b2_os < k[j]) if is_long else (k[j-1] >= b2_ob > k[j])
        return (k[j-1] >= ob > k[j]) if is_long else (k[j-1] <= os_ < k[j])

    longs, shorts = np.zeros(n, bool), np.zeros(n, bool)
    for i in range(60, n):
        if vz_min is not None and vz[i] < vz_min:
            continue
        g = gap_atr(i)
        if min_gap > 0 and g < min_gap:
            continue
        t = times.iloc[i]
        if t.dayofweek == 0 and (t.hour < 10 or t.hour >= 17 or g < max(min_gap, 2.0)):
            continue
        ny_t = ny_minutes(t)
        in_ny_open = NY_OPEN_WINDOW[0] <= ny_t < NY_OPEN_WINDOW[1]
        if in_ny_open and model is None and cfg['skip_ny_open']:
            continue  # without the model this window is skipped; with it, it needs a score >= 0.52
        if cfg['rth_only'] and not (NY_RTH[0] <= ny_t < NY_RTH[1]):
            continue

        wave = wave_direction(i, ema, up, lo)
        if wave is None:
            continue
        cross, is_long = wave
        if i - cross > max_wait:
            continue
        if strict and (close[i] < up[i] if is_long else close[i] > lo[i]):
            continue
        if not trigger(i, is_long):
            continue

        ok = True
        for j in range(cross, i):  # wave integrity: no break and no earlier valid trigger in this wave
            broke = (ema[j] < up[j] or (strict and close[j] < up[j])) if is_long else \
                    (ema[j] > lo[j] or (strict and close[j] > lo[j]))
            if broke:
                ok = False
                break
            if vz_min is not None and vz[j] < vz_min:
                continue
            if min_gap > 0 and gap_atr(j) < min_gap:
                continue
            if trigger(j, is_long):
                ok = False
                break
        if ok and model is not None and (in_ny_open or cfg['ml_filter_in_original']):
            p = model.score(i, is_long, float(cfg.get('lgb_weight', 0.5)))
            need = model.ny_open_threshold if in_ny_open else float(cfg.get('ml_prob_threshold', model.threshold))
            ok = p >= need
        if ok:
            (longs if is_long else shorts)[i] = True

    if cfg['sr_take_profit']:
        df['target_rr'] = _sr_targets(df, longs, shorts, float(cfg['atr_mult']), float(cfg['rr_ratio']))
    return df, longs, shorts


def _sr_targets(df: pd.DataFrame, longs, shorts, atr_mult: float, rr: float) -> np.ndarray:
    """Per-signal reward:risk after pulling the target in front of the first S/R level (NaN on bars with no signal)."""
    t = pd.DatetimeIndex(pd.to_datetime(df['time']))
    hi, lo, close, atr = df['high'].values, df['low'].values, df['close'].values, df['atr14'].values
    daily = pd.DataFrame({'high': hi, 'low': lo}, index=t).resample('1D').agg({'high': 'max', 'low': 'min'}).dropna()
    ctx = build_sr_context(daily)
    day0 = np.searchsorted(t.values, t.normalize().values)  # first bar of each bar's UTC day
    out = np.full(len(df), np.nan)
    for i in np.flatnonzero(longs | shorts):
        d0 = day0[i]  # today's bars before the signal bar
        lv = sr_levels_at(ctx, t[i], hi[d0:i].max() if d0 < i else np.nan, lo[d0:i].min() if d0 < i else np.nan)
        risk = atr[i] * atr_mult
        out[i] = level_take_profit(close[i], bool(longs[i]), risk, risk * rr, lv, atr[i]) / risk
    return out
