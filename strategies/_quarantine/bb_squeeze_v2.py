"""
ProfitMax v4 — Strategy: BB Squeeze v2
Volatility expansion breakout strategy.
"""
import pandas as pd
import numpy as np
from typing import Optional, Tuple
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy
from scipy.stats import percentileofscore
from loguru import logger


@register_strategy
class BBSqueezeV2Strategy(BaseStrategy):
    name = "BBSqueezeV2"

    def __init__(self):
        super().__init__(
            name="BBSqueezeV2",
            code="VOL-01v2",
            category="volatility",
            direction="long",
            timeframe="1d",
            sl_pct=0.03,   # Engine safety guard; strategy manages exits via internal ATR-based SL/TP
            tp_pct=0.06,
        )
        self.strategy_type = "breakout"
        self.optimal_regimes = ["trending_up", "ranging"]
        self.max_simultaneous = 1

    def compute_squeeze(self, df: pd.DataFrame) -> pd.DataFrame:
        close = df['Close']
        high = df['High']
        low = df['Low']
        
        # Bollinger Bands (20, 2)
        bb_mid = close.rolling(20).mean()
        bb_std = close.rolling(20).std()
        bb_upper = bb_mid + 2 * bb_std
        bb_lower = bb_mid - 2 * bb_std
        bb_width = (bb_upper - bb_lower) / bb_mid

        # Keltner Channels (20, 1.5)
        kc_mid = close.ewm(span=20, adjust=False).mean()
        
        # Approximate ATR if not in frame
        if 'ATR_14' in df.columns:
            kc_atr = df['ATR_14'].rolling(20).mean()  # Smooth ATR
        else:
            tr = pd.concat([high - low, 
                            (high - close.shift()).abs(), 
                            (low - close.shift()).abs()], axis=1).max(axis=1)
            kc_atr = tr.ewm(span=14, adjust=False).mean().rolling(20).mean()
            
        kc_upper = kc_mid + 1.5 * kc_atr
        kc_lower = kc_mid - 1.5 * kc_atr

        squeeze_on = (bb_upper < kc_upper) & (bb_lower > kc_lower)
        
        # Consecutive squeeze bars
        # This gives a rolling count of True values
        squeeze_bars = squeeze_on.groupby((~squeeze_on).cumsum()).cumsum()
        
        # BB width percentile
        bb_width_pctile = pd.Series(index=df.index, dtype=float)
        for i in range(126, len(bb_width)):
            window = bb_width.iloc[i-126:i]
            val = bb_width.iloc[i]
            if not np.isnan(val) and not window.isna().all():
                pct = percentileofscore(window.dropna(), val)
                bb_width_pctile.iloc[i] = pct
                
        df['squeeze_bars'] = squeeze_bars
        df['bb_width_pctile'] = bb_width_pctile
        df['bb_upper'] = bb_upper
        return df

    def generate_signals(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
        """
        Vectorized signal generation for backtesting.
        """
        if len(df) < 150:
            return pd.Series(False, index=df.index), pd.Series(False, index=df.index)

        df = df.copy()
        df = self.compute_squeeze(df)
        
        close = df['Close']
        high = df['High']
        low = df['Low']
        vol = df['Volume']
        
        vol_50d_avg = vol.rolling(50).mean()
        vol_10d_max = vol.rolling(10).max()
        
        # weekly EMA20
        weekly_close = close.resample('W').last().dropna()
        weekly_ema20 = weekly_close.ewm(span=20, adjust=False).mean()
        weekly_ema20_aligned = weekly_ema20.reindex(df.index, method='ffill')
        weekly_ema20_aligned_shift4 = weekly_ema20.shift(4).reindex(df.index, method='ffill')
        
        entries = pd.Series(False, index=df.index)
        exits = pd.Series(False, index=df.index)
        
        in_position = False
        entry_price = 0.0
        stop_loss = 0.0
        target = 0.0
        
        for i in range(150, len(df)):
            if in_position:
                curr_c = close.iloc[i]
                curr_l = low.iloc[i]
                
                if curr_l <= stop_loss:
                    exits.iloc[i] = True
                    in_position = False
                    continue
                    
                if curr_c >= target:
                    exits.iloc[i] = True
                    in_position = False
                    continue
                    
            if not in_position:
                sqz_bars = df['squeeze_bars'].iloc[i-2]
                pctile = df['bb_width_pctile'].iloc[i-2]
                
                if sqz_bars >= 4 and pctile < 30:
                    bb_up = df['bb_upper'].iloc[i-2]
                    
                    if close.iloc[i-2] > bb_up and close.iloc[i-2] > close.iloc[i-3]:
                        if vol.iloc[i-2] > 1.5 * vol_50d_avg.iloc[i-2] and \
                           vol.iloc[i-2] >= vol_10d_max.iloc[i-2]:
                            
                            # Direction confirmation
                            rsi_ok = True
                            macd_ok = True
                            if 'RSI_14' in df.columns:
                                rsi_ok = 50 < df['RSI_14'].iloc[i-2] < 75
                            if 'MACD_Hist' in df.columns:
                                macd_ok = df['MACD_Hist'].iloc[i-2] > 0
                                
                            if rsi_ok and macd_ok and close.iloc[i-2] > close.iloc[i-7]:
                                # Weekly trend
                                if weekly_ema20_aligned.iloc[i-2] > weekly_ema20_aligned_shift4.iloc[i-2] and \
                                   close.iloc[i-2] > weekly_ema20_aligned.iloc[i-2]:
                                    
                                    # ADX
                                    adx_ok = True
                                    if 'ADX_14' in df.columns:
                                        adx_ok = df['ADX_14'].iloc[i-2] > 18
                                        
                                    if adx_ok:
                                        # 52w high proximity check (avoid buying into resistance)
                                        high_52w = high.iloc[i-252:i-2].max() if i > 252 else high.iloc[:i-2].max()
                                        dist_to_high = (high_52w - close.iloc[i-2]) / close.iloc[i-2]
                                        
                                        if dist_to_high > 0.015:
                                            entries.iloc[i] = True
                                            in_position = True
                                            entry_price = df['Open'].iloc[i]
                                            atr_val = df['ATR_14'].iloc[i-2] if 'ATR_14' in df.columns else entry_price * 0.02
                                            
                                            stop_loss = min(low.iloc[i-2], entry_price - 1.2 * atr_val)
                                            target = entry_price + 3.5 * atr_val

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 150:
            return None

        df = self.compute_squeeze(df.copy())
        
        sqz_bars = df['squeeze_bars'].iloc[-2]
        pctile = df['bb_width_pctile'].iloc[-2]
        
        if sqz_bars >= 4 and pctile < 30:
            close = df['Close']
            bb_up = df['bb_upper'].iloc[-2]
            
            if close.iloc[-2] > bb_up and close.iloc[-2] > close.iloc[-3]:
                vol = df['Volume']
                vol_50d_avg = vol.rolling(50).mean()
                vol_10d_max = vol.rolling(10).max()
                
                if vol.iloc[-2] > 1.5 * vol_50d_avg.iloc[-2] and \
                   vol.iloc[-2] >= vol_10d_max.iloc[-2]:
                    
                    rsi_ok = True
                    macd_ok = True
                    if 'RSI_14' in df.columns:
                        rsi_ok = 50 < df['RSI_14'].iloc[-2] < 75
                    if 'MACD_Hist' in df.columns:
                        macd_ok = df['MACD_Hist'].iloc[-2] > 0
                        
                    if rsi_ok and macd_ok and close.iloc[-2] > close.iloc[-7]:
                        weekly_close = close.resample('W').last().dropna()
                        weekly_ema20 = weekly_close.ewm(span=20, adjust=False).mean()
                        
                        if len(weekly_ema20) > 4:
                            if weekly_ema20.iloc[-1] > weekly_ema20.iloc[-4] and \
                               close.iloc[-2] > weekly_ema20.iloc[-1]:
                                
                                adx_ok = True
                                if 'ADX_14' in df.columns:
                                    adx_ok = df['ADX_14'].iloc[-2] > 18
                                    
                                if adx_ok:
                                    high = df['High']
                                    high_52w = high.iloc[-252:-2].max() if len(high) > 252 else high.iloc[:-2].max()
                                    dist_to_high = (high_52w - close.iloc[-2]) / close.iloc[-2]
                                    
                                    if dist_to_high > 0.015:
                                        entry_price = close.iloc[-1]
                                        atr_val = df['ATR_14'].iloc[-2] if 'ATR_14' in df.columns else entry_price * 0.02
                                        
                                        stop_loss = round(min(df['Low'].iloc[-2], entry_price - 1.2 * atr_val), 2)
                                        target = round(entry_price + 3.5 * atr_val, 2)
                                        
                                        return Signal(
                                            action="BUY",
                                            symbol=symbol,
                                            entry=entry_price,
                                            stop_loss=stop_loss,
                                            target=target,
                                            confidence=0.8,
                                            strategy_name=self.name,
                                            timeframe=self.timeframe,
                                            reason="BB Squeeze Breakout Confirmed"
                                        )
        return None
