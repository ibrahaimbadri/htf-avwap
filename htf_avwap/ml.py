"""Optional ML filter: a LightGBM + CatBoost ensemble that scores each signal from 15 bar features.

Trained on Nov 2024 - Oct 2026 signals of the original system. It has shown no ranking power outside that
period, so treat it as a way to reproduce the in-sample results, not as an edge.
Needs `pip install lightgbm catboost`; the model files are their native formats, not pickles.
"""
import json
import pathlib

import numpy as np
import pandas as pd

from .indicators import calculate_atr, calculate_adx

MODEL_DIR = pathlib.Path(__file__).resolve().parent.parent / 'model'


class SignalModel:
    def __init__(self, model_dir=MODEL_DIR):
        import lightgbm
        import catboost
        meta = json.loads((model_dir / 'meta.json').read_text())
        self.features = meta['features']
        self.threshold = meta['threshold']
        self.ny_open_threshold = meta['ny_open_threshold']
        self.lgb = lightgbm.Booster(model_file=str(model_dir / 'lightgbm.txt'))
        self.cat = catboost.CatBoostClassifier()
        self.cat.load_model(str(model_dir / 'catboost.cbm'))

    def prepare(self, df: pd.DataFrame, vz_len: int) -> None:
        """Series the features need; all causal, so values at bar i use bars 0..i only."""
        self._atr50 = calculate_atr(df, 50).values
        self._adx = calculate_adx(df, 14).values
        self._vmean = df['volume'].rolling(vz_len).mean().values
        self._df = df

    def score(self, i: int, is_long: bool, lgb_weight: float = 0.5) -> float:
        d = self._df
        c, o, h, l = d['close'].values, d['open'].values, d['high'].values, d['low'].values
        atr, ema, up, lo = d['atr14'].values, d['ema50'].values, d['upper_avwap'].values, d['lower_avwap'].values
        t = pd.Timestamp(d['time'].iloc[i])
        vm, a50 = self._vmean[i], self._atr50[i]
        row = {
            'direction': 1 if is_long else -1,
            'stoch_k': d['stoch_k'].values[i], 'stoch_d': d['stoch_d'].values[i],
            'vol_ratio': d['volume'].values[i] / (vm if vm > 0 else 1.0),
            'volatility_ratio': atr[i] / (a50 if a50 > 0 else atr[i]),
            'ema_slope': (ema[i] - ema[max(0, i - 5)]) / atr[i],
            'dist_vwap': ((c[i] - up[i]) if is_long else (lo[i] - c[i])) / atr[i],
            'hour': t.hour, 'dayofweek': t.dayofweek, 'vol_z': d['vol_z'].values[i],
            'adx14': self._adx[i] if not np.isnan(self._adx[i]) else 20.0,
            'mom_3': (c[i] - c[max(0, i - 3)]) / atr[i], 'mom_8': (c[i] - c[max(0, i - 8)]) / atr[i],
            'candle_efficiency': abs(c[i] - o[i]) / max(h[i] - l[i], 1e-8),
            'vwap_channel_width': (up[i] - lo[i]) / atr[i],
        }
        X = pd.DataFrame([row])[self.features].astype(float).fillna(0.0)
        p_lgb = float(self.lgb.predict(X)[0])
        p_cat = float(self.cat.predict_proba(X)[0, 1])
        return lgb_weight * p_lgb + (1 - lgb_weight) * p_cat
