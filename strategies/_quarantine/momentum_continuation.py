"""
🟣 CORE-05: Momentum Continuation
Strong move → small pause → continuation.
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class MomentumContinuation(BaseStrategy):
    name = "CORE05_Momentum_Continuation"
    def __init__(self):
        super().__init__(
            name="CORE05_Momentum_Continuation",
            code="CORE-05", category="core",
            sl_pct=0.03, tp_pct=0.05,  # Widened from 2%/4% — 62% SL exit rate was too tight
            direction="long", timeframe="1d",
        )
        self.optimal_regimes = ["trending_up"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c, ema20, ema50, ema200 = df["Close"], df["EMA_20"], df["EMA_50"], df["EMA_200"]
        adx, rsi = df["ADX"], df["RSI_14"]
        aligned = (ema20 > ema50) & (ema50 > ema200)
        adx_strong = adx > 25
        hh = (df["High"] > df["High"].shift(1)) & (df["High"].shift(1) > df["High"].shift(2))
        hl = (df["Low"] > df["Low"].shift(1)) & (df["Low"].shift(1) > df["Low"].shift(2))
        rsi_ok = (rsi >= 50) & (rsi <= 72)
        entries = aligned & adx_strong & hh & hl & rsi_ok
        exits = (c < ema50) | (adx < 18) | (rsi > 80)
        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 220: return None
        prev, curr = df.iloc[-2], df.iloc[-1]
        aligned = (prev["EMA_20"] > prev["EMA_50"] > prev["EMA_200"])
        adx_strong = prev["ADX"] > 25
        h3 = df["High"].iloc[-5:-1]
        l3 = df["Low"].iloc[-5:-1]
        hh = all(h3.iloc[i] >= h3.iloc[i-1] for i in range(1, len(h3)))
        hl = all(l3.iloc[i] >= l3.iloc[i-1] for i in range(1, len(l3)))
        rsi_ok = 50 <= prev["RSI_14"] <= 72
        if aligned and adx_strong and hh and hl and rsi_ok:
            entry = curr["Close"]
            atr = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02
            sig = Signal(
                action="BUY", symbol=symbol, entry=entry,
                stop_loss=round(entry - 1.5 * atr, 2),
                target=round(entry + 3.0 * atr, 2),
                confidence=0.85, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"Momentum continuation | ADX={prev['ADX']:.0f} | EMA aligned"
            )
            return sig if sig.is_valid(1.5) else None
        return None
