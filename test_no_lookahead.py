"""Checks: signals never change when future bars are added, a same-bar SL+TP hit counts as a loss,
and a bar that opens through the stop exits at its open.

    python test_no_lookahead.py
"""
import numpy as np
import pandas as pd

from backtest import synthetic_bars
from htf_avwap.signals import generate_signals, wave_direction
from htf_avwap.engine import simulate_trades


def test_signals_ignore_future_bars():
    full = synthetic_bars(6_000, seed=1)
    _, l_full, s_full = generate_signals(full)
    assert l_full.any() or s_full.any(), 'no signals at all: test data is too short to mean anything'
    for cut in (3_000, 4_500):
        _, l_cut, s_cut = generate_signals(full.iloc[:cut].copy())
        assert (l_cut == l_full[:cut]).all() and (s_cut == s_full[:cut]).all(), f'lookahead at cut {cut}'


def test_sr_targets_ignore_future_bars():
    full = synthetic_bars(8_000, seed=2)
    d_full, l_full, s_full = generate_signals(full, {'sr_take_profit': True})
    sig = l_full | s_full
    assert sig.any()
    for cut in (4_000, 6_000):
        d_cut, _, _ = generate_signals(full.iloc[:cut].copy(), {'sr_take_profit': True})
        a, b = d_full['target_rr'].values[:cut][sig[:cut]], d_cut['target_rr'].values[sig[:cut]]
        assert np.allclose(a, b), f'S/R target uses future bars at cut {cut}'
    assert (d_full['target_rr'].values[sig] <= 2.0 + 1e-9).all() and (d_full['target_rr'].values[sig] >= 1.0 - 1e-9).all()


def test_inverted_channel_follows_latest_cross():
    # upper AVWAP (10) below lower (12): EMA crosses above upper at bar 5 (long wave), then above lower and back
    # below it at bar 8 (short wave). At bar 10 EMA is above upper and below lower; the later cross (short) decides.
    ema = np.array([9, 9, 9, 9, 9, 11, 13, 13, 11, 11, 11], float)
    up, lo = np.full(11, 10.0), np.full(11, 12.0)
    assert wave_direction(10, ema, up, lo) == (8, False)
    assert wave_direction(7, ema, up, lo) == (5, True)      # above both lines: only the long wave exists
    assert wave_direction(4, ema, up, lo) is None           # EMA below upper, never crossed below lower: no wave


def test_same_bar_sl_and_tp_is_a_loss():
    df = pd.DataFrame({'time': pd.date_range('2024-01-01', periods=4, freq='15min'),
                       'open': [100.] * 4, 'high': [100., 100., 120., 100.], 'low': [100., 100., 80., 100.],
                       'close': [100.] * 4, 'atr14': [1.] * 4})
    trades = simulate_trades(df, np.array([True, False, False, False]), np.zeros(4, bool))
    assert trades[0].exit_reason == 'SL' and trades[0].r_return == -1.0


def test_gap_through_stop_fills_at_open():
    # long at 100, ATR 1 -> stop 98.5; the next bar opens at 95, so the loss is (95 - 100) / 1.5 = -3.33R, not -1R
    df = pd.DataFrame({'time': pd.date_range('2024-01-01', periods=4, freq='15min'),
                       'open': [100., 100., 95., 95.], 'high': [100., 100., 95., 95.], 'low': [100., 100., 94., 95.],
                       'close': [100., 100., 95., 95.], 'atr14': [1.] * 4})
    t = simulate_trades(df, np.array([True, False, False, False]), np.zeros(4, bool))[0]
    assert t.exit_reason == 'SL_GAP' and abs(t.r_return - (-5 / 1.5)) < 1e-9, (t.exit_reason, t.r_return)


if __name__ == '__main__':
    test_signals_ignore_future_bars()
    test_sr_targets_ignore_future_bars()
    test_inverted_channel_follows_latest_cross()
    test_same_bar_sl_and_tp_is_a_loss()
    test_gap_through_stop_fills_at_open()
    print('ok')
