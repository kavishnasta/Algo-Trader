"""
ProfitMax v5 — HY12: EMA Pullback (21/200 variant)
Price above EMA200 + pullback to EMA21 + bullish rejection.
The "institutional dip buyer" strategy.
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class HY12_EMA_Pullback_Long(BaseStrategy):
    """
    EMA Pullback Long.
    Entry: Price > EMA200 + EMA21 > EMA50 > EMA200 + Low touches EMA21
    + Close above EMA21 + RSI 40-55 + Low volume pullback.
    """
    name = "EMA Pullback Long"

    def __init__(self):
        super().__init__(name=self.name, code="HY-12", category="hybrid",
                         sl_pct=0.02, tp_pct=0.04, direction="long", timeframe="1d")
        self.optimal_regimes = ["trending_up"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c = df["Close"]
        ema21 = df["EMA_21"] if "EMA_21" in df.columns else df.get("EMA_20", c.ewm(span=21).mean())
        ema50 = df["EMA_50"]
        ema200 = df["EMA_200"]

        # Triple alignment
        aligned = (ema21 > ema50) & (ema50 > ema200)

        # Pullback to EMA21 zone
        atr = df["ATR_14"]
        near_ema21 = (df["Low"] <= ema21 + 0.5 * atr) & (c > ema21)

        # RSI cooling
        rsi_ok = (df["RSI_14"] >= 38) & (df["RSI_14"] <= 55)

        # Low volume = healthy pullback
        low_vol = df["Vol_Ratio"] < 1.2

        # MACD histogram positive or turning positive
        macd_ok = df["MACD_Hist"] > df["MACD_Hist"].shift(1)

        entries = aligned & near_ema21 & rsi_ok & low_vol & macd_ok
        exits = (c < ema50) | (df["RSI_14"] > 75)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 220:
            return None
        prev = df.iloc[-2]
        curr = df.iloc[-1]

        ema21 = prev.get("EMA_21", prev.get("EMA_20", 0))
        ema50 = prev["EMA_50"]
        ema200 = prev["EMA_200"]

        aligned = ema21 > ema50 > ema200
        atr = prev["ATR_14"] if "ATR_14" in prev.index else prev["Close"] * 0.02
        near_ema21 = (prev["Low"] <= ema21 + 0.5 * atr) and (prev["Close"] > ema21)
        rsi_ok = 38 <= prev["RSI_14"] <= 55
        low_vol = prev.get("Vol_Ratio", 1.0) < 1.2
        macd_turning = prev.get("MACD_Hist", 0) > df["MACD_Hist"].iloc[-3]

        if aligned and near_ema21 and rsi_ok and low_vol and macd_turning:
            entry = curr["Close"]
            sig = Signal(
                action="BUY", symbol=symbol, entry=entry,
                stop_loss=round(entry - 1.5 * atr, 2),
                target=round(entry + 3.0 * atr, 2),
                confidence=0.80, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"EMA21 pullback in uptrend | RSI={prev['RSI_14']:.0f} | EMA aligned"
            )
            return sig if sig.is_valid(1.5) else None
        return None


@register_strategy
class HY12_EMA_Pullback_Short(BaseStrategy):
    """
    EMA Pullback Short — mirror variant.
    Price < EMA200 + rally to EMA21 + bearish rejection.
    """
    name = "EMA Pullback Short"

    def __init__(self):
        super().__init__(name=self.name, code="HY-12S", category="hybrid",
                         sl_pct=0.02, tp_pct=0.04, direction="short", timeframe="1d")
        self.optimal_regimes = ["trending_down"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c = df["Close"]
        ema21 = df["EMA_21"] if "EMA_21" in df.columns else df.get("EMA_20", c.ewm(span=21).mean())
        ema50 = df["EMA_50"]
        ema200 = df["EMA_200"]

        # Inverse alignment
        aligned = (ema21 < ema50) & (ema50 < ema200)

        # Rally to EMA21 zone
        atr = df["ATR_14"]
        near_ema21 = (df["High"] >= ema21 - 0.5 * atr) & (c < ema21)

        # RSI in rally zone
        rsi_ok = (df["RSI_14"] >= 45) & (df["RSI_14"] <= 62)

        # Low volume rally
        low_vol = df["Vol_Ratio"] < 1.2

        entries = aligned & near_ema21 & rsi_ok & low_vol
        exits = (c > ema50) | (df["RSI_14"] < 25)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 220:
            return None
        prev = df.iloc[-2]
        curr = df.iloc[-1]

        ema21 = prev.get("EMA_21", prev.get("EMA_20", 0))
        ema50 = prev["EMA_50"]
        ema200 = prev["EMA_200"]

        aligned = ema21 < ema50 < ema200
        atr = prev["ATR_14"] if "ATR_14" in prev.index else prev["Close"] * 0.02
        near_ema21 = (prev["High"] >= ema21 - 0.5 * atr) and (prev["Close"] < ema21)
        rsi_ok = 45 <= prev["RSI_14"] <= 62
        low_vol = prev.get("Vol_Ratio", 1.0) < 1.2

        if aligned and near_ema21 and rsi_ok and low_vol:
            entry = curr["Close"]
            sig = Signal(
                action="SELL", symbol=symbol, entry=entry,
                stop_loss=round(entry + 1.5 * atr, 2),
                target=round(entry - 3.0 * atr, 2),
                confidence=0.72, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"EMA21 rally in downtrend | RSI={prev['RSI_14']:.0f} | EMA inverse"
            )
            return sig if sig.is_valid(1.5) else None
        return None
