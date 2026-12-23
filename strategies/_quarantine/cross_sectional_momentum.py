"""
📊 FACTOR-01: Cross-Sectional Momentum
Buy stocks with the strongest 6-month momentum (skip last month).
The most academically validated equity factor — Jegadeesh & Titman (1993).
"""
import pandas as pd
from typing import Optional
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy
from loguru import logger


@register_strategy
class CrossSectionalMomentum(BaseStrategy):
    name = "FACTOR01_Momentum"
    def __init__(self):
        super().__init__(
            name="FACTOR01_Momentum",
            code="FACTOR-01", category="factor",
            sl_pct=0.035, tp_pct=0.06,  # Widened from 2%/4% — 65% SL exit rate was killing returns
            direction="long", timeframe="1d",
        )
        self.optimal_regimes = ["trending_up", "ranging"]
        self._rankings = {}

    def rank_universe(self, all_data: dict):
        """Rank all stocks by 6-month momentum (skip last 21 days)."""
        momentum = {}
        for sym, df in all_data.items():
            if len(df) < 130:
                continue
            ret_6m = (df["Close"].iloc[-22] / df["Close"].iloc[-130]) - 1
            momentum[sym] = ret_6m
        sorted_stocks = sorted(momentum.items(), key=lambda x: -x[1])
        n = len(sorted_stocks)
        self._rankings = {}
        for i, (sym, ret) in enumerate(sorted_stocks):
            pct = (n - i) / n  # 1.0 = top, 0.0 = bottom
            self._rankings[sym] = {"rank_pct": pct, "return_6m": ret}
        logger.info(f"Momentum rankings: top={sorted_stocks[:3]}, bottom={sorted_stocks[-3:]}")

    def generate_signals(self, df: pd.DataFrame) -> tuple:
        c = df["Close"]
        ret = c.pct_change(126).shift(21)  # 6m return, skip last month
        entries = ret > ret.quantile(0.80)
        exits = ret < ret.quantile(0.50)
        return entries.shift(1).fillna(False), exits.shift(1).fillna(False)

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        if len(df) < 50:
            return None
        
        prev, curr = df.iloc[-2], df.iloc[-1]
        
        # Calculate 6-month momentum (or available history)
        lookback = min(130, len(df) - 2)
        if lookback < 20:
            return None
        
        ret_6m = (prev["Close"] / df["Close"].iloc[-lookback]) - 1
        
        # Check rank info or standalone momentum criteria (6m return > 8% and Close > EMA_50)
        clean_sym = symbol.replace(".NS", "")
        rank_info = self._rankings.get(clean_sym, self._rankings.get(symbol))
        
        is_top_momentum = False
        confidence = 0.75
        
        if rank_info is not None:
            is_top_momentum = rank_info["rank_pct"] >= 0.75
            confidence = 0.70 + 0.2 * rank_info["rank_pct"]
        else:
            # Standalone fallback: 6m return > 8% and Close > EMA_50
            is_top_momentum = (ret_6m >= 0.08) and (prev["Close"] > prev.get("EMA_50", prev["Close"] * 0.98))
        
        if not is_top_momentum:
            return None
        
        entry = float(curr["Close"])
        atr = float(prev.get("ATR_14", entry * 0.02))
        
        sig = Signal(
            action="BUY", symbol=symbol, entry=entry,
            stop_loss=round(entry - 2.0 * atr, 2),
            target=round(entry + 4.0 * atr, 2),
            confidence=confidence,
            strategy_name=self.name,
            timeframe=self.timeframe,
            reason=f"Top momentum leader | 6m return={ret_6m*100:.1f}%"
        )
        return sig if sig.is_valid(1.5) else None
