"""
🔵 CORE-01: Trend Pullback — THE Core Strategy
Trade WITH the trend. Enter on pullback, NOT on breakout.
Most reliable strategy in trending markets.

Logic:
    1. EMA 20 > EMA 50 (confirmed uptrend)
    2. Price pulls back INTO EMA 20 zone (Low touches or dips below EMA_20)
    3. RSI in 40-50 "pullback zone" (not oversold, just cooling off)
    4. Volume on pullback < average (low-volume pullback = healthy)
    5. Current candle closes ABOVE EMA 20 (rejection = entry)
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class TrendPullback(BaseStrategy):
    name = "CORE01_Trend_Pullback"
    def __init__(self):
        super().__init__(
            name="CORE01_Trend_Pullback",
            code="CORE-01",
            category="core",
            direction="long",
            timeframe="1d",
        )
        self.optimal_regimes = ["trending_up", "ranging"]

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c = df["Close"]
        ema20 = df["EMA_20"]
        ema50 = df["EMA_50"]
        rsi = df["RSI_14"]
        vol_ratio = df.get("Vol_Ratio", pd.Series(1, index=df.index))

        # Uptrend: EMA 20 > EMA 50
        uptrend = ema20 > ema50

        # Pullback: price dips to EMA 20 zone (within 1 ATR of EMA 20)
        atr = df["ATR_14"]
        near_ema20 = (df["Low"] <= ema20 + 0.5 * atr) & (c > ema20)

        # RSI cooling: 40-55 zone (not overbought, not oversold)
        rsi_pullback = (rsi >= 38) & (rsi <= 55)

        # Low volume on pullback (institutions not selling)
        low_vol_pullback = vol_ratio < 1.2

        entries = uptrend & near_ema20 & rsi_pullback & low_vol_pullback
        exits = (c < ema50) | (rsi > 75)  # Exit on trend break or overbought

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 60:
            return None

        prev = df.iloc[-2]
        curr = df.iloc[-1]

        # Condition 1: EMA 20 > EMA 50 (uptrend)
        uptrend = prev["EMA_20"] > prev["EMA_50"]

        # Condition 2: Price pulled back to EMA 20 zone
        atr = prev["ATR_14"]
        near_ema20 = (prev["Low"] <= prev["EMA_20"] + 0.5 * atr) and (prev["Close"] > prev["EMA_20"])

        # Condition 3: RSI in pullback zone (38-55)
        rsi_pullback = 38 <= prev["RSI_14"] <= 55

        # Condition 4: Volume not spiking (healthy pullback)
        vol_ok = prev.get("Vol_Ratio", 1) < 1.2

        if uptrend and near_ema20 and rsi_pullback and vol_ok:
            entry = curr["Close"]
            atr_val = prev["ATR_14"] if "ATR_14" in prev.index else entry * 0.02
            sl = entry - 1.5 * atr_val
            tp = entry + 2.5 * atr_val
            sig = Signal(
                action="BUY", symbol=symbol, entry=entry,
                stop_loss=round(sl, 2), target=round(tp, 2),
                confidence=0.80, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"Trend pullback to EMA20 | RSI={prev['RSI_14']:.0f} | EMA20>EMA50"
            )
            return sig if sig.is_valid(1.5) else None
        return None
