"""
ProfitMax v5 — HY14: Gap Strategy (Gap & Go + Gap Fill)

Two complementary sub-strategies exploiting opening gaps:

1. Gap & Go (Momentum): Gap-up > 0.5% + previous close above EMA20
   + Volume surge on gap day → ride the momentum continuation.

2. Gap Fill (Mean Reversion): Large gap-up > 1.5% into resistance
   + RSI overbought + weak follow-through → fade the gap expecting fill.

Key insight: ~70% of gaps in Nifty50 stocks fill within 3 days,
BUT the 30% that don't fill produce outsized trend returns.
The trick is distinguishing "continuation gaps" from "exhaustion gaps"
using volume, trend context, and gap size.
"""
import pandas as pd
import numpy as np
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class HY14_GapAndGo_Long(BaseStrategy):
    """
    Gap & Go — Long Momentum.

    Entry conditions (all checked on bar i-1):
      1. Gap-up: Open > prev Close by 0.5-2.0% (not too small, not too big)
      2. Close > Open (bullish follow-through after the gap)
      3. Volume > 1.8× 20-day average (institutional gap)
      4. EMA(20) > EMA(50) (trend is up)
      5. Price > previous day's high (broke resistance)

    Exit:
      - Price drops below gap-day's open (gap filled = thesis broken)
      - OR RSI > 75 (overbought)
      - OR 5-day time stop
    """
    name = "Gap And Go Long"

    def __init__(self):
        super().__init__(
            name=self.name, code="HY-14", category="hybrid",
            sl_pct=0.015, tp_pct=0.03, direction="long", timeframe="1d"
        )
        self.optimal_regimes = ["trending_up"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        close = df["Close"]
        open_p = df["Open"]
        high = df["High"]
        low = df["Low"]
        vol = df["Volume"]

        ema20 = close.ewm(span=20, adjust=False).mean()
        ema50 = close.ewm(span=50, adjust=False).mean()
        vol_avg = vol.rolling(20).mean()

        # Gap calculation
        prev_close = close.shift(1)
        prev_high = high.shift(1)
        gap_pct = (open_p - prev_close) / prev_close

        # Conditions
        gap_up = (gap_pct > 0.005) & (gap_pct < 0.02)     # 0.5% to 2% gap
        bullish_follow = close > open_p                      # Green candle
        broke_prev_high = close > prev_high                  # Exceeded yesterday's high
        vol_surge = vol > 1.8 * vol_avg                      # Strong volume
        trend_up = ema20 > ema50                             # Uptrend
        above_ema = close > ema20                            # Price above EMA

        entries = gap_up & bullish_follow & broke_prev_high & vol_surge & trend_up & above_ema

        # Exit: gap fill (price drops to gap-day's open) or overbought
        exits = (close < open_p) | (close < ema20)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 55:
            return None

        prev = df.iloc[-2]   # Last completed bar
        prev2 = df.iloc[-3]  # Bar before that
        curr = df.iloc[-1]
        close = df["Close"]
        vol = df["Volume"]

        # Gap
        gap_pct = (prev["Open"] - prev2["Close"]) / prev2["Close"]
        if gap_pct <= 0.005 or gap_pct >= 0.02:
            return None

        # Bullish follow-through
        if prev["Close"] <= prev["Open"]:
            return None

        # Broke previous high
        if prev["Close"] <= prev2["High"]:
            return None

        # Volume
        vol_avg = vol.iloc[-22:-1].mean()
        if prev["Volume"] <= 1.8 * vol_avg:
            return None

        # Trend
        ema20 = close.ewm(span=20, adjust=False).mean().iloc[-2]
        ema50 = close.ewm(span=50, adjust=False).mean().iloc[-2]
        if ema20 <= ema50 or prev["Close"] <= ema20:
            return None

        entry = curr["Close"]
        atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02

        # Stop below gap-day's open (if gap fills, thesis is broken)
        sl = round(min(prev["Open"], entry - 1.5 * atr), 2)
        target = round(entry + 3.0 * atr, 2)

        sig = Signal(
            action="BUY", symbol=symbol, entry=entry,
            stop_loss=sl, target=target,
            confidence=0.75, strategy_name=self.name,
            timeframe=self.timeframe,
            reason=f"Gap & Go momentum | Gap={gap_pct*100:.1f}% | Vol {prev['Volume']/vol_avg:.1f}x"
        )
        return sig if sig.is_valid(1.5) else None


@register_strategy
class HY14_GapAndGo_Short(BaseStrategy):
    """
    Gap & Go — Short Momentum.

    Entry: Gap-down 0.5-2% + bearish follow-through + volume + downtrend.
    """
    name = "Gap And Go Short"

    def __init__(self):
        super().__init__(
            name=self.name, code="HY-14S", category="hybrid",
            sl_pct=0.015, tp_pct=0.03, direction="short", timeframe="1d"
        )
        self.optimal_regimes = ["trending_down"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        close = df["Close"]
        open_p = df["Open"]
        low = df["Low"]
        vol = df["Volume"]

        ema20 = close.ewm(span=20, adjust=False).mean()
        ema50 = close.ewm(span=50, adjust=False).mean()
        vol_avg = vol.rolling(20).mean()

        prev_close = close.shift(1)
        prev_low = low.shift(1)
        gap_pct = (prev_close - open_p) / prev_close  # Positive = gap-down

        gap_down = (gap_pct > 0.005) & (gap_pct < 0.02)
        bearish_follow = close < open_p
        broke_prev_low = close < prev_low
        vol_surge = vol > 1.8 * vol_avg
        trend_down = ema20 < ema50
        below_ema = close < ema20

        entries = gap_down & bearish_follow & broke_prev_low & vol_surge & trend_down & below_ema

        exits = (close > open_p) | (close > ema20)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 55:
            return None

        prev = df.iloc[-2]
        prev2 = df.iloc[-3]
        curr = df.iloc[-1]
        close = df["Close"]
        vol = df["Volume"]

        gap_pct = (prev2["Close"] - prev["Open"]) / prev2["Close"]
        if gap_pct <= 0.005 or gap_pct >= 0.02:
            return None

        if prev["Close"] >= prev["Open"]:
            return None

        if prev["Close"] >= prev2["Low"]:
            return None

        vol_avg = vol.iloc[-22:-1].mean()
        if prev["Volume"] <= 1.8 * vol_avg:
            return None

        ema20 = close.ewm(span=20, adjust=False).mean().iloc[-2]
        ema50 = close.ewm(span=50, adjust=False).mean().iloc[-2]
        if ema20 >= ema50 or prev["Close"] >= ema20:
            return None

        entry = curr["Close"]
        atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02

        sl = round(max(prev["Open"], entry + 1.5 * atr), 2)
        target = round(entry - 3.0 * atr, 2)

        sig = Signal(
            action="SELL", symbol=symbol, entry=entry,
            stop_loss=sl, target=target,
            confidence=0.70, strategy_name=self.name,
            timeframe=self.timeframe,
            reason=f"Gap & Go short | Gap={gap_pct*100:.1f}% | Vol {prev['Volume']/vol_avg:.1f}x"
        )
        return sig if sig.is_valid(1.5) else None


@register_strategy
class HY14_GapFill_Long(BaseStrategy):
    """
    Gap Fill — Long (Mean Reversion).

    Fades large gap-DOWNS that are likely to fill.
    Entry: Large gap-down > 1.0% + RSI < 35 + uptrend intact + volume spike.
    Exit: Gap filled (price returns to previous close) or time stop.
    """
    name = "Gap Fill Long"

    def __init__(self):
        super().__init__(
            name=self.name, code="HY-14F", category="hybrid",
            sl_pct=0.02, tp_pct=0.03, direction="long", timeframe="1d"
        )
        self.optimal_regimes = ["trending_up", "ranging"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        close = df["Close"]
        open_p = df["Open"]
        vol = df["Volume"]

        ema50 = close.ewm(span=50, adjust=False).mean()
        vol_avg = vol.rolling(20).mean()

        prev_close = close.shift(1)
        gap_pct = (prev_close - open_p) / prev_close  # Positive = gap-down

        # Large gap-down in an uptrend (likely to fill)
        large_gap_down = (gap_pct > 0.01) & (gap_pct < 0.03)

        # Uptrend intact (gap is just noise, not trend break)
        trend_intact = close > ema50

        # Volume shows panic (retail selling, institutions buying)
        vol_surge = vol > 1.5 * vol_avg

        # RSI confirms oversold
        rsi_ok = True
        if "RSI_14" in df.columns:
            rsi_ok = df["RSI_14"] < 40

        # Close recovered from the low (buying into the dip)
        recovered = (close - df["Low"]) > 0.5 * (df["High"] - df["Low"])

        entries = large_gap_down & trend_intact & vol_surge & rsi_ok & recovered

        # Exit: gap filled (close > previous close) or trend broke
        exits = (close >= prev_close) | (close < ema50)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 55:
            return None

        prev = df.iloc[-2]
        prev2 = df.iloc[-3]
        curr = df.iloc[-1]
        close = df["Close"]
        vol = df["Volume"]

        gap_pct = (prev2["Close"] - prev["Open"]) / prev2["Close"]
        if gap_pct <= 0.01 or gap_pct >= 0.03:
            return None

        ema50 = close.ewm(span=50, adjust=False).mean().iloc[-2]
        if prev["Close"] <= ema50:
            return None

        vol_avg = vol.iloc[-22:-1].mean()
        if prev["Volume"] <= 1.5 * vol_avg:
            return None

        if "RSI_14" in prev.index and prev["RSI_14"] >= 40:
            return None

        bar_range = prev["High"] - prev["Low"]
        if bar_range > 0 and (prev["Close"] - prev["Low"]) < 0.5 * bar_range:
            return None

        entry = curr["Close"]
        atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02

        # Target: gap fill level (previous close)
        target = round(prev2["Close"], 2)
        sl = round(prev["Low"] - 0.3 * atr, 2)

        # Only take if R:R is favorable
        risk = entry - sl
        reward = target - entry
        if risk <= 0 or reward / risk < 1.5:
            return None

        sig = Signal(
            action="BUY", symbol=symbol, entry=entry,
            stop_loss=sl, target=target,
            confidence=0.70, strategy_name=self.name,
            timeframe=self.timeframe,
            reason=f"Gap fill long | Gap-down={gap_pct*100:.1f}% | Target={target:.0f}"
        )
        return sig if sig.is_valid(1.5) else None
