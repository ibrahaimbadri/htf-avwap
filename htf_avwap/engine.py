import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import List, Optional

@dataclass
class Trade:
    entry_idx: int
    entry_time: str
    direction: str  # 'LONG' or 'SHORT'
    entry_price: float
    sl_price: float
    tp_price: float
    risk_dist: float
    exit_idx: Optional[int] = None
    exit_time: Optional[str] = None
    exit_price: Optional[float] = None
    exit_reason: Optional[str] = None # 'TP', 'SL', 'WEEK_END', 'OPEN'
    r_return: float = 0.0
    pnl_pct: float = 0.0
    bars_held: int = 0

def simulate_trades(
    df: pd.DataFrame,
    long_signals: np.ndarray,
    short_signals: np.ndarray,
    atr_mult: float = 1.5,
    rr_ratio: float = 2.0,
    close_at_week_end: bool = False,
    allow_reentry_same_direction: bool = False
) -> List[Trade]:
    """
    Simulates execution of trades without lookahead bias.
    - Signal at bar t close -> Entry executed at bar t+1 Open (using ask for long, bid for short if available).
    - SL placed at entry_price +/- (atr_mult * atr[t]).
    - TP placed at entry_price +/- (risk_dist * rr_ratio), or the bar's df['target_rr'] when that column is set.
    - A bar that opens beyond the SL or TP exits at its open (gap fill), so a gap can cost more than 1R.
    - Otherwise checks high/low of subsequent bars. If both hit in same bar, counts as SL (conservative).
    """
    n = len(df)
    times = df['time'].values
    opens = df['open'].values
    highs = df['high'].values
    lows = df['low'].values
    closes = df['close'].values
    atrs = df['atr14'].values
    
    # Check for ask/bid columns
    has_spread = 'ask_open' in df.columns and 'ask_high' in df.columns
    if has_spread:
        ask_opens = df['ask_open'].values
        ask_highs = df['ask_high'].values
        ask_lows = df['ask_low'].values
        bid_opens = df['open'].values
        bid_highs = df['high'].values
        bid_lows = df['low'].values
    else:
        ask_opens = opens
        ask_highs = highs
        ask_lows = lows
        bid_opens = opens
        bid_highs = highs
        bid_lows = lows

    week_ids = df['week_id'].values if 'week_id' in df.columns else None
    # per-signal reward:risk (e.g. a target pulled in front of an S/R level); falls back to rr_ratio
    target_rr = df['target_rr'].values if 'target_rr' in df.columns else None

    def rr_at(i):
        return target_rr[i] if target_rr is not None and not np.isnan(target_rr[i]) else rr_ratio

    trades: List[Trade] = []
    active_trade: Optional[Trade] = None
    
    for i in range(n - 1):
        # 1. Manage active trade first
        if active_trade is not None:
            active_trade.bars_held += 1
            curr_week = week_ids[i] if week_ids is not None else None
            prev_week = week_ids[i-1] if week_ids is not None else None
            
            # Weekend close check if enabled
            if close_at_week_end and curr_week is not None and prev_week is not None and curr_week != prev_week:
                # Exiting on week boundary open
                active_trade.exit_idx = i
                active_trade.exit_time = str(times[i])
                if active_trade.direction == 'LONG':
                    active_trade.exit_price = bid_opens[i]
                    pnl = active_trade.exit_price - active_trade.entry_price
                    active_trade.r_return = pnl / active_trade.risk_dist
                else:
                    active_trade.exit_price = ask_opens[i]
                    pnl = active_trade.entry_price - active_trade.exit_price
                    active_trade.r_return = pnl / active_trade.risk_dist
                active_trade.exit_reason = 'WEEK_END'
                trades.append(active_trade)
                active_trade = None
                continue

            # Gap fill: a bar that opens beyond the stop or target exits at that open, not at the level
            # (an overnight gap through a stop costs more than 1R; one through the target pays more than RR)
            t = active_trade
            is_long = t.direction == 'LONG'
            o = bid_opens[i] if is_long else ask_opens[i]
            gap_sl = o <= t.sl_price if is_long else o >= t.sl_price
            gap_tp = o >= t.tp_price if is_long else o <= t.tp_price
            if gap_sl or gap_tp:
                t.exit_idx, t.exit_time, t.exit_price = i, str(times[i]), o
                t.exit_reason = 'SL_GAP' if gap_sl else 'TP_GAP'
                t.r_return = ((o - t.entry_price) if is_long else (t.entry_price - o)) / t.risk_dist
                trades.append(t)
                active_trade = None

            # Intrabar TP / SL check
            if active_trade is None:
                pass
            elif active_trade.direction == 'LONG':
                bar_low = bid_lows[i]
                bar_high = bid_highs[i]
                
                hit_sl = bar_low <= active_trade.sl_price
                hit_tp = bar_high >= active_trade.tp_price
                
                if hit_sl and hit_tp:
                    # Conservative assumption: hit SL
                    active_trade.exit_idx = i
                    active_trade.exit_time = str(times[i])
                    active_trade.exit_price = active_trade.sl_price
                    active_trade.exit_reason = 'SL'
                    active_trade.r_return = -1.0
                    trades.append(active_trade)
                    active_trade = None
                elif hit_sl:
                    active_trade.exit_idx = i
                    active_trade.exit_time = str(times[i])
                    active_trade.exit_price = active_trade.sl_price
                    active_trade.exit_reason = 'SL'
                    active_trade.r_return = -1.0
                    trades.append(active_trade)
                    active_trade = None
                elif hit_tp:
                    active_trade.exit_idx = i
                    active_trade.exit_time = str(times[i])
                    active_trade.exit_price = active_trade.tp_price
                    active_trade.exit_reason = 'TP'
                    active_trade.r_return = abs(active_trade.tp_price - active_trade.entry_price) / active_trade.risk_dist
                    trades.append(active_trade)
                    active_trade = None
            else: # SHORT
                bar_low = ask_lows[i]
                bar_high = ask_highs[i]
                
                hit_sl = bar_high >= active_trade.sl_price
                hit_tp = bar_low <= active_trade.tp_price
                
                if hit_sl and hit_tp:
                    active_trade.exit_idx = i
                    active_trade.exit_time = str(times[i])
                    active_trade.exit_price = active_trade.sl_price
                    active_trade.exit_reason = 'SL'
                    active_trade.r_return = -1.0
                    trades.append(active_trade)
                    active_trade = None
                elif hit_sl:
                    active_trade.exit_idx = i
                    active_trade.exit_time = str(times[i])
                    active_trade.exit_price = active_trade.sl_price
                    active_trade.exit_reason = 'SL'
                    active_trade.r_return = -1.0
                    trades.append(active_trade)
                    active_trade = None
                elif hit_tp:
                    active_trade.exit_idx = i
                    active_trade.exit_time = str(times[i])
                    active_trade.exit_price = active_trade.tp_price
                    active_trade.exit_reason = 'TP'
                    active_trade.r_return = abs(active_trade.tp_price - active_trade.entry_price) / active_trade.risk_dist
                    trades.append(active_trade)
                    active_trade = None

        # 2. Check for new entry signal on bar i (to enter at Open of bar i+1)
        if active_trade is None or allow_reentry_same_direction:
            # Need valid ATR
            if np.isnan(atrs[i]) or atrs[i] <= 0:
                continue
                
            entry_idx = i + 1
            if long_signals[i]:
                entry_p = ask_opens[entry_idx]
                risk = atr_mult * atrs[i]
                sl_p = entry_p - risk
                tp_p = entry_p + (risk * rr_at(i))
                active_trade = Trade(
                    entry_idx=entry_idx,
                    entry_time=str(times[entry_idx]),
                    direction='LONG',
                    entry_price=entry_p,
                    sl_price=sl_p,
                    tp_price=tp_p,
                    risk_dist=risk
                )
            elif short_signals[i]:
                entry_p = bid_opens[entry_idx]
                risk = atr_mult * atrs[i]
                sl_p = entry_p + risk
                tp_p = entry_p - (risk * rr_at(i))
                active_trade = Trade(
                    entry_idx=entry_idx,
                    entry_time=str(times[entry_idx]),
                    direction='SHORT',
                    entry_price=entry_p,
                    sl_price=sl_p,
                    tp_price=tp_p,
                    risk_dist=risk
                )
                
    # If still active at end of data, close at final bar close
    if active_trade is not None:
        active_trade.exit_idx = n - 1
        active_trade.exit_time = str(times[-1])
        if active_trade.direction == 'LONG':
            active_trade.exit_price = bid_opens[-1]
            pnl = active_trade.exit_price - active_trade.entry_price
            active_trade.r_return = pnl / active_trade.risk_dist
        else:
            active_trade.exit_price = ask_opens[-1]
            pnl = active_trade.entry_price - active_trade.exit_price
            active_trade.r_return = pnl / active_trade.risk_dist
        active_trade.exit_reason = 'DATA_END'
        trades.append(active_trade)
        
    return trades

def compute_performance_metrics(trades: List[Trade]) -> dict:
    """Computes comprehensive trading performance statistics."""
    if not trades:
        return {
            'total_trades': 0,
            'win_rate_pct': 0.0,
            'profit_factor': 0.0,
            'total_r': 0.0,
            'expectancy_r': 0.0,
            'max_drawdown_r': 0.0,
            'wins': 0,
            'losses': 0,
            'avg_bars_held': 0.0
        }
        
    r_returns = [t.r_return for t in trades]
    wins = [r for r in r_returns if r > 0]
    losses = [r for r in r_returns if r < 0]
    
    total_trades = len(trades)
    win_count = len(wins)
    loss_count = len(losses)
    win_rate = (win_count / total_trades) * 100.0 if total_trades > 0 else 0.0
    
    gross_profits = sum(wins)
    gross_losses = abs(sum(losses))
    profit_factor = (gross_profits / gross_losses) if gross_losses > 0 else (99.0 if gross_profits > 0 else 0.0)
    
    total_r = sum(r_returns)
    expectancy_r = total_r / total_trades if total_trades > 0 else 0.0
    
    # Calculate drawdown series in R units
    cum_r = np.cumsum(r_returns)
    running_max = np.maximum.accumulate(cum_r)
    drawdowns = running_max - cum_r
    max_dd = np.max(drawdowns) if len(drawdowns) > 0 else 0.0
    
    avg_bars = np.mean([t.bars_held for t in trades])
    
    return {
        'total_trades': total_trades,
        'win_rate_pct': round(win_rate, 2),
        'profit_factor': round(profit_factor, 2),
        'total_r': round(total_r, 2),
        'expectancy_r': round(expectancy_r, 3),
        'max_drawdown_r': round(max_dd, 2),
        'wins': win_count,
        'losses': loss_count,
        'avg_bars_held': round(avg_bars, 1)
    }
