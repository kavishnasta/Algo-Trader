"""
ProfitMax v5 — PA04: Three White Soldiers / Three Black Crows
Strong momentum confirmation patterns.
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class PA04_ThreeWhiteSoldiers(BaseStrategy):
    """
    Three White Soldiers — 3 consecutive bullish candles closing near highs.
    + Escalating volume + Price above EMA50 + RSI 45-70.
    """
    name = "Three White Soldiers"

    def __init__(self):
        super().__init__(name=self.name, code="PA-04", category="pa",
                         sl_pct=0.025, tp_pct=0.05, direction="long", timeframe="1d")
        self.optimal_regimes = ["trending_up", "ranging"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c, o = df["Close"], df["Open"]
        body = c - o
        upper_shadow = df["High"] - c

        # 3 consecutive bullish candles
        bull_1 = body.shift(2) > 0
        bull_2 = body.shift(1) > 0
        bull_3 = body > 0

        # Each close higher than previous
        higher_close = (c > c.shift(1)) & (c.shift(1) > c.shift(2))

        # Close near high (upper shadow < 30% of body)
        near_high_1 = upper_shadow.shift(2) < 0.3 * body.shift(2)
        near_high_2 = upper_shadow.shift(1) < 0.3 * body.shift(1)
        near_high_3 = upper_shadow < 0.3 * body

        # Volume escalating
        vol = df["Volume"]
        vol_up = (vol > vol.shift(1)) & (vol.shift(1) > vol.shift(2))

        # Above EMA50
        above_ema50 = c > df["EMA_50"]

        # RSI not overbought
        rsi_ok = (df["RSI_14"] >= 45) & (df["RSI_14"] <= 70)

        entries = (bull_1 & bull_2 & bull_3 & higher_close &
                   near_high_1 & near_high_2 & near_high_3 &
                   vol_up & above_ema50 & rsi_ok)

        exits = (c < df["EMA_20"]) | (df["RSI_14"] > 78)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 10:
            return None

        bars = [df.iloc[-4], df.iloc[-3], df.iloc[-2]]
        curr = df.iloc[-1]

        # Check all 3 bars are bullish with close near high
        for bar in bars:
            body = bar["Close"] - bar["Open"]
            if body <= 0:
                return None
            upper_shadow = bar["High"] - bar["Close"]
            if upper_shadow > 0.3 * body:
                return None

        # Higher closes
        if not (bars[2]["Close"] > bars[1]["Close"] > bars[0]["Close"]):
            return None

        # Volume escalating
        if not (bars[2].get("Volume", 0) > bars[1].get("Volume", 0) > bars[0].get("Volume", 0)):
            return None

        # Above EMA50, RSI ok
        if bars[2]["Close"] <= bars[2].get("EMA_50", 0):
            return None
        if not (45 <= bars[2]["RSI_14"] <= 70):
            return None

        entry = curr["Close"]
        atr = bars[2]["ATR_14"] if "ATR_14" in bars[2].index else entry * 0.02
        sig = Signal(
            action="BUY", symbol=symbol, entry=entry,
            stop_loss=round(bars[0]["Low"] - 0.2 * atr, 2),
            target=round(entry + 3.0 * atr, 2),
            confidence=0.78, strategy_name=self.name,
            timeframe=self.timeframe,
            reason=f"Three White Soldiers with escalating volume"
        )
        return sig if sig.is_valid(1.5) else None


@register_strategy
class PA04_ThreeBlackCrows(BaseStrategy):
    """
    Three Black Crows — SHORT variant.
    3 consecutive bearish candles closing near lows with escalating volume.
    """
    name = "Three Black Crows"

    def __init__(self):
        super().__init__(name=self.name, code="PA-04S", category="pa",
                         sl_pct=0.025, tp_pct=0.05, direction="short", timeframe="1d")
        self.optimal_regimes = ["trending_down", "ranging"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c, o = df["Close"], df["Open"]
        body = o - c  # Bearish body = Open - Close
        lower_shadow = c - df["Low"]

        bear_1 = body.shift(2) > 0
        bear_2 = body.shift(1) > 0
        bear_3 = body > 0

        lower_close = (c < c.shift(1)) & (c.shift(1) < c.shift(2))
        near_low_1 = lower_shadow.shift(2) < 0.3 * body.shift(2)
        near_low_2 = lower_shadow.shift(1) < 0.3 * body.shift(1)
        near_low_3 = lower_shadow < 0.3 * body

        vol = df["Volume"]
        vol_up = (vol > vol.shift(1)) & (vol.shift(1) > vol.shift(2))
        below_ema50 = c < df["EMA_50"]
        rsi_ok = (df["RSI_14"] >= 30) & (df["RSI_14"] <= 55)

        entries = (bear_1 & bear_2 & bear_3 & lower_close &
                   near_low_1 & near_low_2 & near_low_3 &
                   vol_up & below_ema50 & rsi_ok)
        exits = (c > df["EMA_20"]) | (df["RSI_14"] < 22)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 10:
            return None

        bars = [df.iloc[-4], df.iloc[-3], df.iloc[-2]]
        curr = df.iloc[-1]

        for bar in bars:
            body = bar["Open"] - bar["Close"]
            if body <= 0:
                return None
            lower_shadow = bar["Close"] - bar["Low"]
            if lower_shadow > 0.3 * body:
                return None

        if not (bars[2]["Close"] < bars[1]["Close"] < bars[0]["Close"]):
            return None

        if not (bars[2].get("Volume", 0) > bars[1].get("Volume", 0)):
            return None

        if bars[2]["Close"] >= bars[2].get("EMA_50", float('inf')):
            return None

        entry = curr["Close"]
        atr = bars[2]["ATR_14"] if "ATR_14" in bars[2].index else entry * 0.02
        sig = Signal(
            action="SELL", symbol=symbol, entry=entry,
            stop_loss=round(bars[0]["High"] + 0.2 * atr, 2),
            target=round(entry - 3.0 * atr, 2),
            confidence=0.72, strategy_name=self.name,
            timeframe=self.timeframe,
            reason="Three Black Crows with escalating volume"
        )
        return sig if sig.is_valid(1.5) else None
