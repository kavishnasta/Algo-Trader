"""
ProfitMax v5 — HY11: Opening Range Breakout (ORB)
Trades the breakout of the first candle's range.

For daily data:
  - The "opening range" is approximated as the gap between yesterday's
    close and today's open, plus the first bar's range.
  - Long:  Close breaks above Open + 0.5×ATR (first bar was bullish)
  - Short: Close breaks below Open - 0.5×ATR (first bar was bearish)

For intraday (15m) data:
  - The opening range is the High/Low of the 9:15 candle.
  - Breakout above the OR high  → Long
  - Breakdown below the OR low  → Short

Key filters:
  - Volume > 1.5× average on the breakout bar
  - Previous day's trend alignment (EMA20 direction)
  - Gap size filter (reject gaps > 2% — too volatile, likely to fill)
"""
import pandas as pd
import numpy as np
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy


@register_strategy
class HY11_ORB_Long(BaseStrategy):
    """
    Opening Range Breakout — Long.

    On daily data:
      Entry (on bar i, conditions checked on i-1):
        1. Yesterday opened with a gap-up OR flat open
        2. Yesterday's close > yesterday's open (bullish first impression)
        3. Yesterday's close > Open + 0.38×ATR (broke above opening range)
        4. Volume > 1.5× 20-day average
        5. EMA(20) slope positive (trend filter)

    On intraday data:
      Entry: Price breaks above the first candle's high with volume.
    """
    name = "ORB Long"

    def __init__(self):
        super().__init__(
            name=self.name, code="HY-11", category="hybrid",
            sl_pct=0.015, tp_pct=0.03, direction="long", timeframe="1d"
        )
        self.optimal_regimes = ["trending_up", "ranging"]
        self.timeframe_required = "15m"  # ORB requires intraday data

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        close = df["Close"]
        open_p = df["Open"]
        high = df["High"]
        low = df["Low"]
        vol = df["Volume"]

        atr = df["ATR_14"] if "ATR_14" in df.columns else (high - low).rolling(14).mean()
        ema20 = close.ewm(span=20, adjust=False).mean()
        vol_avg = vol.rolling(20).mean()

        # Opening range (daily approximation)
        or_high = open_p + 0.38 * atr   # Upper boundary of opening range
        or_low = open_p - 0.38 * atr    # Lower boundary

        # Gap: today's open vs yesterday's close
        gap_pct = (open_p - close.shift(1)) / close.shift(1)

        # Conditions
        bullish_bar = close > open_p                    # Green candle
        broke_or_high = close > or_high                 # Broke opening range high
        vol_surge = vol > 1.5 * vol_avg                 # Volume confirmation
        trend_up = ema20 > ema20.shift(5)               # EMA slope positive
        gap_ok = gap_pct.abs() < 0.02                   # Not a crazy gap
        price_above_ema = close > ema20                  # Above EMA20

        entries = bullish_bar & broke_or_high & vol_surge & trend_up & gap_ok & price_above_ema

        # Exit: price drops below opening range low OR RSI > 70
        exits = (close < or_low)
        if "RSI_14" in df.columns:
            exits = exits | (df["RSI_14"] > 72)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 30:
            return None

        prev = df.iloc[-2]
        curr = df.iloc[-1]
        close = df["Close"]
        vol = df["Volume"]

        atr = prev["ATR_14"] if "ATR_14" in prev.index else prev["Close"] * 0.02
        ema20 = close.ewm(span=20, adjust=False).mean().iloc[-2]

        # Opening range
        or_high = prev["Open"] + 0.38 * atr

        # Gap check
        gap_pct = abs(prev["Open"] - df.iloc[-3]["Close"]) / df.iloc[-3]["Close"]

        # Volume
        vol_avg = vol.iloc[-22:-1].mean()

        bullish = prev["Close"] > prev["Open"]
        broke_or = prev["Close"] > or_high
        vol_ok = prev["Volume"] > 1.5 * vol_avg
        trend_ok = ema20 > close.ewm(span=20, adjust=False).mean().iloc[-7]
        gap_ok = gap_pct < 0.02
        above_ema = prev["Close"] > ema20

        if bullish and broke_or and vol_ok and trend_ok and gap_ok and above_ema:
            entry = curr["Close"]
            sl = round(prev["Open"] - 0.5 * atr, 2)      # Below opening range
            target = round(entry + 2.5 * atr, 2)

            sig = Signal(
                action="BUY", symbol=symbol, entry=entry,
                stop_loss=sl, target=target,
                confidence=0.72, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"ORB long breakout | Broke {or_high:.0f} | Vol {prev['Volume']/vol_avg:.1f}x"
            )
            return sig if sig.is_valid(1.5) else None
        return None


@register_strategy
class HY11_ORB_Short(BaseStrategy):
    """
    Opening Range Breakout — Short.

    Entry: Bearish bar that breaks below the opening range low
    with volume confirmation and downtrend alignment.
    """
    name = "ORB Short"

    def __init__(self):
        super().__init__(
            name=self.name, code="HY-11S", category="hybrid",
            sl_pct=0.015, tp_pct=0.03, direction="short", timeframe="1d"
        )
        self.optimal_regimes = ["trending_down", "ranging"]
        self.timeframe_required = "15m"  # ORB requires intraday data

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        close = df["Close"]
        open_p = df["Open"]
        high = df["High"]
        low = df["Low"]
        vol = df["Volume"]

        atr = df["ATR_14"] if "ATR_14" in df.columns else (high - low).rolling(14).mean()
        ema20 = close.ewm(span=20, adjust=False).mean()
        vol_avg = vol.rolling(20).mean()

        or_low = open_p - 0.38 * atr
        gap_pct = (open_p - close.shift(1)) / close.shift(1)

        bearish_bar = close < open_p
        broke_or_low = close < or_low
        vol_surge = vol > 1.5 * vol_avg
        trend_down = ema20 < ema20.shift(5)
        gap_ok = gap_pct.abs() < 0.02
        price_below_ema = close < ema20

        entries = bearish_bar & broke_or_low & vol_surge & trend_down & gap_ok & price_below_ema

        or_high = open_p + 0.38 * atr
        exits = close > or_high
        if "RSI_14" in df.columns:
            exits = exits | (df["RSI_14"] < 28)

        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 30:
            return None

        prev = df.iloc[-2]
        curr = df.iloc[-1]
        close = df["Close"]
        vol = df["Volume"]

        atr = prev["ATR_14"] if "ATR_14" in prev.index else prev["Close"] * 0.02
        ema20 = close.ewm(span=20, adjust=False).mean().iloc[-2]

        or_low = prev["Open"] - 0.38 * atr
        gap_pct = abs(prev["Open"] - df.iloc[-3]["Close"]) / df.iloc[-3]["Close"]
        vol_avg = vol.iloc[-22:-1].mean()

        bearish = prev["Close"] < prev["Open"]
        broke_or = prev["Close"] < or_low
        vol_ok = prev["Volume"] > 1.5 * vol_avg
        trend_ok = ema20 < close.ewm(span=20, adjust=False).mean().iloc[-7]
        gap_ok = gap_pct < 0.02
        below_ema = prev["Close"] < ema20

        if bearish and broke_or and vol_ok and trend_ok and gap_ok and below_ema:
            entry = curr["Close"]
            sl = round(prev["Open"] + 0.5 * atr, 2)
            target = round(entry - 2.5 * atr, 2)

            sig = Signal(
                action="SELL", symbol=symbol, entry=entry,
                stop_loss=sl, target=target,
                confidence=0.68, strategy_name=self.name,
                timeframe=self.timeframe,
                reason=f"ORB short breakdown | Broke {or_low:.0f} | Vol {prev['Volume']/vol_avg:.1f}x"
            )
            return sig if sig.is_valid(1.5) else None
        return None
