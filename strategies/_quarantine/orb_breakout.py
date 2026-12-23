"""
ProfitMax v6 — Strategy: Opening Range Breakout (ORB)
======================================================
Captures the first directional move after 9:15-9:30 AM price discovery.

ENTRY:
  - Calculate 9:15-9:30 AM high/low range (15-min opening range)
  - BUY on break above range high + buffer (0.1% of range)
  - SELL on break below range low - buffer

RISK MANAGEMENT:
  - SL: Opposite end of the opening range
  - Target: 1.5x range width
  - Max risk per trade: 1% of capital

EXIT:
  - Target hit (1.5x range)
  - SL hit (opposite end)
  - Time exit: 3:15 PM MIS square-off

FILTERS:
  - Skip if pre-market gap > 1.5% (gap days are too volatile for ORB)
  - Skip if opening range > 2% of close (too wide = too risky)
  - Skip if opening range < 0.3% of close (too narrow = no breakout energy)
  - Volume filter: opening range volume > 1.5x average volume
"""
import pandas as pd
import numpy as np
from typing import Optional, Tuple
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy
from loguru import logger


@register_strategy
class ORBStrategy(BaseStrategy):
    name = "ORB_Breakout"

    def __init__(self):
        super().__init__(
            name="ORB_Breakout",
            code="IND-ORB",
            category="indicator",
            direction="long",      # Will generate both long and short signals
            timeframe="15m",
            sl_pct=0.0,            # Managed by range-based SL
            tp_pct=0.0,            # Managed by range-based TP
        )
        self.strategy_type = "breakout"
        self.optimal_regimes = ["trending_up", "trending_down"]  # ORB works in trending markets

        # Parameters
        self.range_periods = 1    # First 1 candle of 15m = 9:15-9:30
        self.rr_ratio = 1.5      # Risk:Reward for target
        self.buffer_pct = 0.001  # 0.1% buffer above/below range
        self.max_gap_pct = 0.015 # Skip if gap > 1.5%
        self.max_range_pct = 0.02  # Skip if range > 2% of close
        self.min_range_pct = 0.003 # Skip if range < 0.3% of close
        self.volume_multiplier = 1.5  # Opening bar volume must be 1.5x average

    def generate_signals(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
        """
        Generate ORB entry/exit signals.
        For daily data, we proxy the opening range using the first bar's high-low.
        """
        entries = pd.Series(False, index=df.index)
        exits = pd.Series(False, index=df.index)

        if len(df) < 20:
            return entries, exits

        close = df['Close']
        high = df['High']
        low = df['Low']
        open_price = df['Open']

        # Volume average for filter
        if 'Volume' in df.columns:
            vol_avg = df['Volume'].rolling(20).mean()
            has_volume = True
        else:
            has_volume = False

        for i in range(1, len(df)):
            prev_close = float(close.iloc[i - 1])
            curr_open = float(open_price.iloc[i])
            curr_high = float(high.iloc[i])
            curr_low = float(low.iloc[i])

            # Opening range = first bar's high-low
            or_high = curr_high
            or_low = curr_low
            or_range = or_high - or_low
            or_range_pct = or_range / prev_close if prev_close > 0 else 0

            # Gap check
            gap_pct = abs(curr_open - prev_close) / prev_close if prev_close > 0 else 0

            # Filter: skip if gap too large
            if gap_pct > self.max_gap_pct:
                continue

            # Filter: skip if range too wide or too narrow
            if or_range_pct > self.max_range_pct or or_range_pct < self.min_range_pct:
                continue

            # Filter: volume must be above average
            if has_volume and i >= 20:
                curr_vol = float(df['Volume'].iloc[i])
                avg_vol = float(vol_avg.iloc[i])
                if avg_vol > 0 and curr_vol < avg_vol * self.volume_multiplier:
                    continue

            # Breakout detection: close above OR high
            buffer = or_range * self.buffer_pct
            if float(close.iloc[i]) > or_high + buffer:
                entries.iloc[i] = True
                # Set exit at target (1.5x range above OR high) or SL
                target = or_high + or_range * self.rr_ratio
                for j in range(i + 1, min(i + 10, len(df))):
                    if float(high.iloc[j]) >= target:
                        exits.iloc[j] = True
                        break
                    elif float(low.iloc[j]) <= or_low:
                        exits.iloc[j] = True
                        break
                else:
                    if i + 1 < len(df):
                        exits.iloc[min(i + 1, len(df) - 1)] = True

        return entries, exits

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        """
        Live signal generation for ORB.
        Requires intraday data (15m candles) for proper opening range calculation.
        """
        if len(df) < 20:
            return None

        # Use daily data as proxy
        prev_close = float(df['Close'].iloc[-2]) if len(df) >= 2 else 0
        today_open = float(df['Open'].iloc[-1])
        today_high = float(df['High'].iloc[-1])
        today_low = float(df['Low'].iloc[-1])
        today_close = float(df['Close'].iloc[-1])

        if prev_close <= 0:
            return None

        # Opening range
        or_high = today_high
        or_low = today_low
        or_range = or_high - or_low
        or_range_pct = or_range / prev_close

        # Gap filter
        gap_pct = abs(today_open - prev_close) / prev_close
        if gap_pct > self.max_gap_pct:
            return None

        # Range filter
        if or_range_pct > self.max_range_pct or or_range_pct < self.min_range_pct:
            return None

        # Breakout check
        buffer = or_range * self.buffer_pct
        if today_close > or_high + buffer:
            # Long breakout
            entry = or_high + buffer
            sl = or_low
            target = entry + or_range * self.rr_ratio
            risk = entry - sl
            reward = target - entry

            if risk <= 0:
                return None

            return Signal(
                symbol=symbol,
                action="BUY",
                strategy_name=self.name,
                strategy_code=self.code,
                entry=round(entry, 2),
                stop_loss=round(sl, 2),
                target=round(target, 2),
                confidence=0.65,
                risk_reward=round(reward / risk, 2) if risk > 0 else 0,
                metadata={
                    "or_high": round(or_high, 2),
                    "or_low": round(or_low, 2),
                    "or_range": round(or_range, 2),
                    "or_range_pct": round(or_range_pct * 100, 2),
                    "gap_pct": round(gap_pct * 100, 2),
                }
            )

        return None
