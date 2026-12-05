"""Two checks: signals never change when future bars are added, and a same-bar SL+TP hit counts as a loss.

    python test_no_lookahead.py
"""
import numpy as np
import pandas as pd

from backtest import synthetic_bars
from htf_avwap.signals import generate_signals
from htf_avwap.engine import simulate_trades


def test_signals_ignore_future_bars():
    full = synthetic_bars(6_000, seed=1)
    _, l_full, s_full = generate_signals(full)
    assert l_full.any() or s_full.any(), 'no signals at all: test data is too short to mean anything'
    for cut in (3_000, 4_500):
        _, l_cut, s_cut = generate_signals(full.iloc[:cut].copy())
        assert (l_cut == l_full[:cut]).all() and (s_cut == s_full[:cut]).all(), f'lookahead at cut {cut}'


def test_same_bar_sl_and_tp_is_a_loss():
    df = pd.DataFrame({'time': pd.date_range('2024-01-01', periods=4, freq='15min'),
                       'open': [100.] * 4, 'high': [100., 100., 120., 100.], 'low': [100., 100., 80., 100.],
                       'close': [100.] * 4, 'atr14': [1.] * 4})
    trades = simulate_trades(df, np.array([True, False, False, False]), np.zeros(4, bool))
    assert trades[0].exit_reason == 'SL' and trades[0].r_return == -1.0


if __name__ == '__main__':
    test_signals_ignore_future_bars()
    test_same_bar_sl_and_tp_is_a_loss()
    print('ok')
