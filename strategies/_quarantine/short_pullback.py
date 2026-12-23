"""
ProfitMax v5 — CORE01 Short Pullback
Mirror of Trend Pullback for downtrending markets.
Trade WITH the downtrend. Enter on rally (short pullback).
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class CORE01_Short_Pullback(BaseStrategy):
    """
    Short Trend Pullback.
    Entry: EMA20 < EMA50 (downtrend) + Price rallies into EMA20 zone
    + RSI 45-62 (rally zone) + Low volume rally + Close below EMA20.
    """
    name = "CORE01_Short_Pullback"

    def __init__(self):
        super().__init__(name=self.name, code="CORE-01S", category="core",
                         sl_pct=0.02, tp_pct=0.04, direction="short", timeframe="1d")
        self.optimal_regimes = ["trending_down"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c = df["Close"]
        ema20, ema50 = df["EMA_20"], df["EMA_50"]
        rsi = df["RSI_14"]
        vol_ratio = df.get("Vol_Ratio", pd.Series(1, index=df.index))
        atr = df["ATR_14"]

        # Downtrend: EMA 20 < EMA 50
        downtrend = ema20 < ema50

        # Rally: price rallies to EMA 20 zone (within 1 ATR above)
        near_ema20 = (df["High"] >= ema20 - 0.5 * atr) & (c < ema20)

        # RSI rally: 45-62 zone (not oversold, just bouncing)
        rsi_rally = (rsi >= 45) & (rsi <= 62)

        # Low volume on rally (institutions not buying)
        low_vol_rally = vol_ratio < 1.2

        entries = downtrend & near_ema20 & rsi_rally & low_vol_rally
        exits = (c > ema50) | (rsi < 25)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 60:
            return None
        prev = df.iloc[-2]
        curr = df.iloc[-1]

        downtrend = prev["EMA_20"] < prev["EMA_50"]
        atr = prev["ATR_14"] if "ATR_14" in prev.index else prev["Close"] * 0.02
        near_ema20 = (prev["High"] >= prev["EMA_20"] - 0.5 * atr) and (prev["Close"] < prev["EMA_20"])
        rsi_rally = 45 <= prev["RSI_14"] <= 62
        vol_ok = prev.get("Vol_Ratio", 1) < 1.2

        if downtrend and near_ema20 and rsi_rally and vol_ok:
            entry = curr["Close"]
            sl = entry + 1.5 * atr
            tp = entry - 2.5 * atr
            sig = Signal(
                action="SELL", symbol=symbol, entry=entry,
                stop_loss=round(sl, 2), target=round(tp, 2),
                confidence=0.75, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"Short pullback to EMA20 | RSI={prev['RSI_14']:.0f} | EMA20<EMA50"
            )
            return sig if sig.is_valid(1.5) else None
        return None
