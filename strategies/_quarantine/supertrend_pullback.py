"""
ProfitMax v4 — Strategy: Supertrend Pullback
Builds on CORE01 but uses Supertrend for hard flip signals.
"""
import pandas as pd
import numpy as np
from typing import Optional, Tuple
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy
from loguru import logger


@register_strategy
class SupertrendPullbackStrategy(BaseStrategy):
    name = "SupertrendPullback"

    def __init__(self):
        super().__init__(
            name="SupertrendPullback",
            code="CORE-01v4",
            category="core",
            direction="long",
            timeframe="1d",
            sl_pct=0.03,   # Engine safety guard; strategy manages exits via internal ATR-based SL/TP
            tp_pct=0.06,
        )
        self.strategy_type = "trend_pullback"
        self.optimal_regimes = ["trending_up", "ranging"]
        self.max_simultaneous = 2
        self.atr_period = 10
        self.multiplier = 3.0

    def compute_supertrend(self, df: pd.DataFrame) -> pd.DataFrame:
        hl2 = (df['High'] + df['Low']) / 2
        atr = df['High'].combine(df['Low'], max) \
                  .combine(df['Close'].shift(), max) \
                  .sub(df['Low'].combine(df['High'], min)
                                .combine(df['Close'].shift(), min))
        atr = atr.ewm(span=self.atr_period, adjust=False).mean()

        basic_upper = hl2 + self.multiplier * atr
        basic_lower = hl2 - self.multiplier * atr

        final_upper = basic_upper.copy()
        final_lower = basic_lower.copy()
        direction = pd.Series(1, index=df.index)

        # Vectorized Supertrend is complex; we use a loop for accuracy per v4 instructions
        c_vals = df['Close'].values
        fu_vals = basic_upper.values
        fl_vals = basic_lower.values
        dir_vals = np.ones(len(df))

        for i in range(1, len(df)):
            close = c_vals[i]
            prev_c = c_vals[i-1]

            # Upper band calculation
            if fu_vals[i] < final_upper.iloc[i-1] or prev_c > final_upper.iloc[i-1]:
                final_upper.iloc[i] = fu_vals[i]
            else:
                final_upper.iloc[i] = final_upper.iloc[i-1]

            # Lower band calculation
            if fl_vals[i] > final_lower.iloc[i-1] or prev_c < final_lower.iloc[i-1]:
                final_lower.iloc[i] = fl_vals[i]
            else:
                final_lower.iloc[i] = final_lower.iloc[i-1]

            # Direction
            if close > final_upper.iloc[i]:
                dir_vals[i] = 1
            elif close < final_lower.iloc[i]:
                dir_vals[i] = -1
            else:
                dir_vals[i] = dir_vals[i-1]

        df['supertrend_dir'] = dir_vals
        df['supertrend_upper'] = final_upper
        df['supertrend_lower'] = final_lower
        return df

    def generate_signals(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
        """
        Vectorized signal generation for backtesting.
        """
        if len(df) < 100:
            return pd.Series(False, index=df.index), pd.Series(False, index=df.index)

        df = df.copy()
        df = self.compute_supertrend(df)
        
        close = df['Close']
        open_p = df['Open']
        high = df['High']
        low = df['Low']
        vol = df['Volume']
        
        ema20 = close.ewm(span=20, adjust=False).mean()
        ema50 = close.ewm(span=50, adjust=False).mean()
        ema100 = close.ewm(span=100, adjust=False).mean()
        vol_20avg = vol.rolling(20).mean()
        
        # We need ADX and ATR
        if 'ADX_14' not in df.columns:
            # simple approximation if not present (requires indicator frame)
            pass
            
        entries = pd.Series(False, index=df.index)
        exits = pd.Series(False, index=df.index)

        in_position = False
        entry_price = 0.0
        stop_loss = 0.0
        target_1 = 0.0
        target_2 = 0.0
        days_held = 0
        sold_half = False

        for i in range(100, len(df)):
            if in_position:
                days_held += 1
                curr_c = close.iloc[i]
                curr_h = high.iloc[i]
                curr_l = low.iloc[i]
                curr_st_dir = df['supertrend_dir'].iloc[i]

                # Rule 1: Supertrend flips bearish
                if curr_st_dir == -1:
                    exits.iloc[i] = True
                    in_position = False
                    continue
                
                # Rule 4: Stop hit
                if curr_l <= stop_loss:
                    exits.iloc[i] = True
                    in_position = False
                    continue
                
                # Rule 2/3: Targets
                if not sold_half and curr_h >= target_1:
                    sold_half = True
                    stop_loss = entry_price  # Move to breakeven
                    
                if curr_h >= target_2:
                    exits.iloc[i] = True
                    in_position = False
                    continue
                    
                # Rule 5: Time stop (35 days)
                if days_held >= 35:
                    exits.iloc[i] = True
                    in_position = False
                    continue
                    
            if not in_position:
                # ENTRY CONDITIONS ON i-1 and i-2 (since entry is on i)
                # i-1 = 'last closed bar' (pullback confirmation)
                # i-2 = 'pullback bar'
                if df['supertrend_dir'].iloc[i-2] == 1 and \
                   df['supertrend_dir'].iloc[i-3] == 1:
                    
                    if ema20.iloc[i-2] > ema50.iloc[i-2]:
                        if ema20.iloc[i-2] > ema20.iloc[i-7]:  # slope positive
                            
                            if low.iloc[i-2] <= ema20.iloc[i-2] * 1.015 and \
                               close.iloc[i-2] > ema50.iloc[i-2]:
                                
                                # Confirmation bar (i-1)
                                if close.iloc[i-1] > close.iloc[i-2]:
                                    
                                    # Need ADX > 20 logic here
                                    adx_ok = True
                                    if 'ADX_14' in df.columns:
                                        adx_ok = df['ADX_14'].iloc[i-2] > 20
                                        
                                    if adx_ok:
                                        entries.iloc[i] = True
                                        in_position = True
                                        entry_price = open_p.iloc[i]
                                        atr_val = df['ATR_14'].iloc[i-1] if 'ATR_14' in df.columns else entry_price * 0.02
                                        
                                        sl_dist = entry_price - (low.iloc[i-2] - 0.2 * atr_val)
                                        sl_dist = max(sl_dist, 0.5 * atr_val)
                                        sl_dist = min(sl_dist, 3.0 * atr_val)
                                        
                                        stop_loss = entry_price - sl_dist
                                        target_1 = entry_price + 2.0 * sl_dist
                                        target_2 = entry_price + 4.0 * sl_dist
                                        days_held = 0
                                        sold_half = False

        return entries, exits

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 100:
            return None

        df = self.compute_supertrend(df.copy())
        
        i = len(df) - 1  # current pending bar (i-1 is last closed bar)
        
        # ENTRY CONDITIONS ON i-1 and i-2 (last closed and previous)
        # Using negative indexing for exact match
        st = df['supertrend_dir']
        if st.iloc[-2] == 1 and st.iloc[-3] == 1 and st.iloc[-4] == 1:
            close = df['Close']
            ema20 = close.ewm(span=20, adjust=False).mean()
            ema50 = close.ewm(span=50, adjust=False).mean()
            ema100 = close.ewm(span=100, adjust=False).mean()
            
            if ema20.iloc[-2] > ema50.iloc[-2] > ema100.iloc[-2] and ema20.iloc[-2] > ema20.iloc[-7]:
                open_p = df['Open']
                low = df['Low']
                vol = df['Volume']
                vol_20avg = vol.rolling(20).mean()
                
                if low.iloc[-2] <= ema20.iloc[-2] * 1.008 and \
                   close.iloc[-2] > ema20.iloc[-2] and \
                   close.iloc[-2] > open_p.iloc[-2] and \
                   vol.iloc[-2] < vol_20avg.iloc[-2]:
                    
                    if close.iloc[-1] > close.iloc[-2] and vol.iloc[-1] > vol.iloc[-2]:
                        adx_ok = True
                        if 'ADX_14' in df.columns:
                            adx_ok = df['ADX_14'].iloc[-2] > 22 and df['ADX_14'].iloc[-2] > df['ADX_14'].iloc[-7]
                            
                        if adx_ok:
                            body = close.iloc[-2] - open_p.iloc[-2]
                            lower_shadow = open_p.iloc[-2] - low.iloc[-2]
                            is_hammer = lower_shadow > 2 * body
                            is_engulfing = close.iloc[-2] > open_p.iloc[-3] and open_p.iloc[-2] < close.iloc[-3]
                            
                            if is_hammer or is_engulfing:
                                entry_price = close.iloc[-1] # Close of the signal bar
                                atr_val = df['ATR_14'].iloc[-1] if 'ATR_14' in df.columns else entry_price * 0.02
                                
                                sl_dist = entry_price - (low.iloc[-2] - 0.2 * atr_val)
                                sl_dist = max(sl_dist, 0.8 * atr_val)
                                sl_dist = min(sl_dist, 2.0 * atr_val)
                                
                                stop_loss = round(entry_price - sl_dist, 2)
                                target_2 = round(entry_price + 3.0 * sl_dist, 2)
                                
                                # Regime Gate happens centrally
                                return Signal(
                                    action="BUY",
                                    symbol=symbol,
                                    entry=entry_price,
                                    stop_loss=stop_loss,
                                    target=target_2,
                                    confidence=0.75,
                                    strategy_name=self.name,
                                    timeframe=self.timeframe,
                                    reason="Supertrend Pullback Confirmed"
                                )
        return None
