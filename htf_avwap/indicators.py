import pandas as pd
import numpy as np

def calculate_ema(series: pd.Series, length: int) -> pd.Series:
    """Calculates Exponential Moving Average (EMA)."""
    return series.ewm(span=length, adjust=False).mean()

def calculate_atr(df: pd.DataFrame, length: int = 14) -> pd.Series:
    """Calculates Average True Range (ATR) with Wilder's RMA smoothing."""
    high = df['high']
    low = df['low']
    close = df['close']
    prev_close = close.shift(1)
    
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    atr = tr.ewm(alpha=1.0 / length, min_periods=length, adjust=False).mean()
    return atr

def calculate_stoch_rsi(df: pd.DataFrame, rsi_len: int = 14, stoch_len: int = 14, k_len: int = 3, d_len: int = 3):
    """
    Calculates Stochastic RSI (%K, %D, RSI).
    Standard TradingView parameters: 14 RSI, 14 Stoch, 3 %K, 3 %D.
    """
    close = df['close']
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    
    avg_gain = gain.ewm(alpha=1.0 / rsi_len, min_periods=rsi_len, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / rsi_len, min_periods=rsi_len, adjust=False).mean()
    
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    rsi = rsi.fillna(50.0)
    
    min_rsi = rsi.rolling(window=stoch_len).min()
    max_rsi = rsi.rolling(window=stoch_len).max()
    rsi_range = (max_rsi - min_rsi).replace(0, np.nan)
    
    raw_stoch = 100.0 * (rsi - min_rsi) / rsi_range
    raw_stoch = raw_stoch.fillna(50.0)
    
    stoch_k = raw_stoch.rolling(window=k_len).mean()
    stoch_d = stoch_k.rolling(window=d_len).mean()
    
    return stoch_k, stoch_d, rsi

def calculate_adx(df: pd.DataFrame, length: int = 14) -> pd.Series:
    """Calculates Average Directional Index (ADX) with Wilder's smoothing."""
    high = df['high']
    low = df['low']
    close = df['close']
    
    up = high.diff()
    down = -low.diff()
    
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    
    atr = tr.ewm(alpha=1.0 / length, min_periods=length, adjust=False).mean()
    plus_di = 100.0 * (pd.Series(plus_dm, index=df.index).ewm(alpha=1.0 / length, min_periods=length, adjust=False).mean() / atr.replace(0, np.nan))
    minus_di = 100.0 * (pd.Series(minus_dm, index=df.index).ewm(alpha=1.0 / length, min_periods=length, adjust=False).mean() / atr.replace(0, np.nan))
    
    dx = 100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx = dx.ewm(alpha=1.0 / length, min_periods=length, adjust=False).mean()
    return adx.fillna(20.0)

def compute_htf_anchored_vwaps(df: pd.DataFrame, src_mode: str = 'extreme') -> pd.DataFrame:
    """
    Computes High and Low Anchored VWAPs from previous week's extreme.
    
    - Defines trading week starting Sunday evening (UTC+4 shift aligns Sunday 20:00-22:00 to Monday).
    - For each trading week W:
      - Uses completed previous week W-1.
      - Finds exact 15m bar of highest High and lowest Low in week W-1.
      - Starts VWAP accumulation from those exact bars forward through week W-1 and throughout week W.
    """
    df = df.copy()
    df['time'] = pd.to_datetime(df['time'])
    df = df.sort_values('time').reset_index(drop=True)
    
    # Shift time by 4 hours to align Sunday evening market open with the new trading week
    trading_dt = df['time'] + pd.Timedelta(hours=4)
    df['iso_year'] = trading_dt.dt.isocalendar().year
    df['iso_week'] = trading_dt.dt.isocalendar().week
    df['week_id'] = df['iso_year'].astype(str) + "-W" + df['iso_week'].astype(str).str.zfill(2)
    
    unique_weeks = df['week_id'].unique()
    
    df['upper_avwap'] = np.nan
    df['lower_avwap'] = np.nan
    df['high_anchor_time'] = pd.NaT
    df['low_anchor_time'] = pd.NaT
    df['high_anchor_price'] = np.nan
    df['low_anchor_price'] = np.nan
    
    # Choose price sources
    if src_mode == 'extreme':
        high_price = df['high']
        low_price = df['low']
    elif src_mode == 'hlc3':
        high_price = (df['high'] + df['low'] + df['close']) / 3.0
        low_price = high_price
    else:
        high_price = df['close']
        low_price = df['close']
        
    vol = df['volume'].values
    high_p = high_price.values
    low_p = low_price.values
    times = df['time'].values
    
    # Vectorized O(N) hash grouping of week indices
    grouped = df.groupby('week_id', sort=False).indices
    week_indices = {w: grouped[w] for w in unique_weeks if w in grouped}
    
    for i in range(1, len(unique_weeks)):
        prev_w = unique_weeks[i - 1]
        curr_w = unique_weeks[i]
        
        prev_idx = week_indices[prev_w]
        curr_idx = week_indices[curr_w]
        
        # Ensure prev_week has enough bars (at least 20 bars to be a meaningful week)
        if len(prev_idx) < 20:
            continue
            
        prev_highs = df.loc[prev_idx, 'high']
        prev_lows = df.loc[prev_idx, 'low']
        
        max_h_val = prev_highs.max()
        min_l_val = prev_lows.min()
        
        high_bar_idx = prev_highs.idxmax()
        low_bar_idx = prev_lows.idxmin()
        
        high_exact_t = times[high_bar_idx]
        low_exact_t = times[low_bar_idx]
        
        # High AVWAP
        h_cum_pv = 0.0
        h_cum_v = 0.0
        for idx in range(high_bar_idx, prev_idx[-1] + 1):
            h_cum_pv += high_p[idx] * vol[idx]
            h_cum_v += vol[idx]
            
        for idx in curr_idx:
            h_cum_pv += high_p[idx] * vol[idx]
            h_cum_v += vol[idx]
            df.at[idx, 'upper_avwap'] = h_cum_pv / h_cum_v if h_cum_v > 0 else np.nan
            df.at[idx, 'high_anchor_time'] = high_exact_t
            df.at[idx, 'high_anchor_price'] = max_h_val
            
        # Low AVWAP
        l_cum_pv = 0.0
        l_cum_v = 0.0
        for idx in range(low_bar_idx, prev_idx[-1] + 1):
            l_cum_pv += low_p[idx] * vol[idx]
            l_cum_v += vol[idx]
            
        for idx in curr_idx:
            l_cum_pv += low_p[idx] * vol[idx]
            l_cum_v += vol[idx]
            df.at[idx, 'lower_avwap'] = l_cum_pv / l_cum_v if l_cum_v > 0 else np.nan
            df.at[idx, 'low_anchor_time'] = low_exact_t
            df.at[idx, 'low_anchor_price'] = min_l_val
            
    return df



def ny_minutes(t) -> int:
    """Minutes since midnight in New York (daylight-saving aware) for a naive-UTC timestamp."""
    t = pd.Timestamp(t).tz_localize('UTC').tz_convert('America/New_York')
    return t.hour * 60 + t.minute


NY_OPEN_WINDOW = (9 * 60, 10 * 60 + 30)   # 09:00-10:30 New York: the ML-gated opening window
NY_RTH = (9 * 60 + 30, 16 * 60)           # 09:30-16:00 New York: US cash session (rth_only assets)
