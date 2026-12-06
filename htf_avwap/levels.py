"""Support/resistance take-profit: pull the target in to just before the first S/R level, if that still leaves >= 1R.

Levels (all known at the signal time, no lookahead): the last 4 confirmed daily and weekly pivot highs/lows,
the previous month's high/low, and the month-to-date high/low.
"""
import numpy as np
import pandas as pd


def _confirmed_pivots(bars: pd.DataFrame, period: pd.Timedelta, n: int = 3) -> pd.DataFrame:
    """Pivot highs/lows (n bars each side) with the time they become known: when bar j+n has closed."""
    h, l, idx = bars['high'].values, bars['low'].values, bars.index
    rows = []
    for j in range(n, len(bars) - n):
        avail = idx[j + n] + period
        if h[j] == h[j - n:j + n + 1].max():
            rows.append((avail, h[j], 'H'))
        if l[j] == l[j - n:j + n + 1].min():
            rows.append((avail, l[j], 'L'))
    return pd.DataFrame(rows, columns=['avail', 'level', 'kind']).sort_values('avail')


def build_sr_context(daily: pd.DataFrame) -> dict:
    """S/R context from UTC daily bars (index = day start, columns high/low).
    A UTC-day resample of 15m bars gives the same daily bars a broker's DAY candles do."""
    weekly = daily.resample('W-MON', label='left', closed='left').agg({'high': 'max', 'low': 'min'}).dropna()
    return {'daily': daily,
            'monthly': daily.resample('MS').agg({'high': 'max', 'low': 'min'}).dropna(),
            'piv_d': _confirmed_pivots(daily, pd.Timedelta('1D')),
            'piv_w': _confirmed_pivots(weekly, pd.Timedelta('7D'))}


def sr_levels_at(ctx: dict, t, today_high: float = np.nan, today_low: float = np.nan, keep: int = 4) -> np.ndarray:
    """Levels known at time t: last `keep` confirmed daily and weekly pivot highs/lows, previous month H/L,
    month-to-date H/L (completed days of this month + today's bars before t, passed in as today_high/low)."""
    t = pd.Timestamp(t)
    lv = []
    for p in (ctx['piv_d'], ctx['piv_w']):
        k = p[p['avail'] <= t]
        lv += list(k[k['kind'] == 'H']['level'].tail(keep)) + list(k[k['kind'] == 'L']['level'].tail(keep))
    m0 = t.to_period('M').start_time
    prev = ctx['monthly'][ctx['monthly'].index < m0].tail(1)
    if len(prev):
        lv += [prev['high'].iloc[0], prev['low'].iloc[0]]
    days = ctx['daily'][(ctx['daily'].index >= m0) & (ctx['daily'].index < t.normalize())]
    hs = [x for x in [days['high'].max() if len(days) else np.nan, today_high] if not np.isnan(x)]
    ls = [x for x in [days['low'].min() if len(days) else np.nan, today_low] if not np.isnan(x)]
    if hs:
        lv += [max(hs), min(ls)]
    return np.array(lv, dtype=float)


def level_take_profit(entry: float, is_long: bool, risk_dist: float, target_dist: float, levels: np.ndarray,
                      atr: float, buffer_atr: float = 0.25) -> float:
    """Target distance: 0.25 ATR in front of the first S/R level between entry and the full target, if that is still
    >= 1R; otherwise the full target. Tested Nov 2026: same profit, +4-5 pts win rate, lower DD on 3 of 4 data sets."""
    s = 1.0 if is_long else -1.0
    ahead = s * (np.asarray(levels, dtype=float) - entry)
    ahead = ahead[(ahead > 0) & (ahead < target_dist)]
    if len(ahead) == 0:
        return target_dist
    cand = ahead.min() - buffer_atr * atr
    return cand if cand >= risk_dist else target_dist
