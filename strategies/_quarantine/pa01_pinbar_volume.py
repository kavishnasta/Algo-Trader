"""
ProfitMax v5 — PA01: Pinbar + Volume Reversal
Long lower tail at support with volume confirmation.
Mirror: Short upper tail at resistance.
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class PA01_PinbarVolume(BaseStrategy):
    """
    Bullish Pinbar at Support with Volume.
    Entry: Lower shadow > 2× body + Price near 20-day low + Volume > 1.5× avg + RSI < 40
    Exit: RSI > 60 or price drops below pinbar low.
    """
    name = "Pinbar Volume"

    def __init__(self):
        super().__init__(name=self.name, code="PA-01", category="pa",
                         sl_pct=0.02, tp_pct=0.04, direction="long", timeframe="1d")
        self.optimal_regimes = ["trending_up", "ranging"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c, o, h, l = df["Close"], df["Open"], df["High"], df["Low"]
        body = (c - o).abs()
        lower_shadow = pd.concat([o, c], axis=1).min(axis=1) - l

        # Condition 1: Pinbar — lower shadow > 2× body
        is_pinbar = (lower_shadow > 2 * body) & (body > 0)

        # Condition 2: Near support — price within 3% of 20-day low
        low_20 = l.rolling(20).min()
        near_support = (l <= low_20 * 1.03)

        # Condition 3: Volume surge
        vol_surge = df["Vol_Ratio"] > 1.5

        # Condition 4: RSI oversold zone
        rsi_ok = df["RSI_14"] < 40

        entries = is_pinbar & near_support & vol_surge & rsi_ok
        exits = (df["RSI_14"] > 60) | (c < l.shift(1))

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 25:
            return None
        prev = df.iloc[-2]
        curr = df.iloc[-1]

        body = abs(prev["Close"] - prev["Open"])
        lower_shadow = min(prev["Open"], prev["Close"]) - prev["Low"]

        is_pinbar = lower_shadow > 2 * body and body > 0
        low_20 = df["Low"].iloc[-22:-2].min()
        near_support = prev["Low"] <= low_20 * 1.03
        vol_surge = prev.get("Vol_Ratio", 1.0) > 1.5
        rsi_ok = prev["RSI_14"] < 40

        if is_pinbar and near_support and vol_surge and rsi_ok:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02
            sig = Signal(
                action="BUY", symbol=symbol, entry=entry,
                stop_loss=round(prev["Low"] - 0.2 * atr, 2),
                target=round(entry + 3.0 * atr, 2),
                confidence=0.75, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"Bullish pinbar at support | RSI={prev['RSI_14']:.0f}"
            )
            return sig if sig.is_valid(1.5) else None
        return None


@register_strategy
class PA01_Short_PinbarVolume(BaseStrategy):
    """
    Bearish Pinbar at Resistance — SHORT variant.
    Upper shadow > 2× body + Near 20-day high + Volume > 1.5× avg + RSI > 60
    """
    name = "Short Pinbar Volume"

    def __init__(self):
        super().__init__(name=self.name, code="PA-01S", category="pa",
                         sl_pct=0.02, tp_pct=0.04, direction="short", timeframe="1d")
        self.optimal_regimes = ["trending_down", "ranging"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c, o, h, l = df["Close"], df["Open"], df["High"], df["Low"]
        body = (c - o).abs()
        upper_shadow = h - pd.concat([o, c], axis=1).max(axis=1)

        is_pinbar = (upper_shadow > 2 * body) & (body > 0)
        high_20 = h.rolling(20).max()
        near_resist = h >= high_20 * 0.97
        vol_surge = df["Vol_Ratio"] > 1.5
        rsi_high = df["RSI_14"] > 60

        entries = is_pinbar & near_resist & vol_surge & rsi_high
        exits = (df["RSI_14"] < 40) | (c > h.shift(1))

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 25:
            return None
        prev = df.iloc[-2]
        curr = df.iloc[-1]

        body = abs(prev["Close"] - prev["Open"])
        upper_shadow = prev["High"] - max(prev["Open"], prev["Close"])

        is_pinbar = upper_shadow > 2 * body and body > 0
        high_20 = df["High"].iloc[-22:-2].max()
        near_resist = prev["High"] >= high_20 * 0.97
        vol_surge = prev.get("Vol_Ratio", 1.0) > 1.5
        rsi_high = prev["RSI_14"] > 60

        if is_pinbar and near_resist and vol_surge and rsi_high:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02
            sig = Signal(
                action="SELL", symbol=symbol, entry=entry,
                stop_loss=round(prev["High"] + 0.2 * atr, 2),
                target=round(entry - 3.0 * atr, 2),
                confidence=0.70, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"Bearish pinbar at resistance | RSI={prev['RSI_14']:.0f}"
            )
            return sig if sig.is_valid(1.5) else None
        return None
