"""
ProfitMax — Institutional Cross-Sectional Alpha Ranker
======================================================
Daily multi-factor ranking engine that scores all Nifty 50 stocks every morning.
Only allows strategy execution on Top-Decile (Top 10%) highest-conviction stocks,
filtering out weak, lagging stocks to boost overall portfolio win-rate.

Factors:
  1. 20-Day Momentum & Trend Vector (35% weight)
  2. Volume Force & Volatility Ratio (25% weight)
  3. RSI Trend Quality (20% weight)
  4. Breakout Compression / Squeeze Release (20% weight)
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional
from loguru import logger


class CrossSectionalRanker:
    """
    Ranks the entire universe of stocks daily to pick the highest-alpha candidates.
    """

    def __init__(self, top_n: int = 10):
        self.top_n = top_n

    def compute_stock_quant_score(self, df: pd.DataFrame) -> Dict[str, float]:
        """
        Computes composite quant factor scores for a single stock DataFrame.
        """
        if len(df) < 50:
            return {"score": 0.0, "momentum": 0.0, "volume_ratio": 1.0, "trend_quality": 0.0}

        close = df["Close"]
        vol = df["Volume"]

        # 1. 20-Day Momentum
        ret_20d = float(close.iloc[-1] / close.iloc[-21] - 1.0) if len(close) > 21 else 0.0
        mom_score = np.clip(ret_20d * 500.0, -50.0, 50.0) + 50.0  # 0 to 100

        # 2. Trend Vector (EMA alignment: Price > EMA20 > EMA50)
        ema20 = close.ewm(span=20, adjust=False).mean()
        ema50 = close.ewm(span=50, adjust=False).mean()
        curr_c = close.iloc[-1]
        curr_e20 = ema20.iloc[-1]
        curr_e50 = ema50.iloc[-1]

        trend_pts = 0
        if curr_c > curr_e20: trend_pts += 35
        if curr_e20 > curr_e50: trend_pts += 35
        if curr_c > curr_e50: trend_pts += 30
        trend_score = float(trend_pts)

        # 3. Volume Force (Current Vol / 20-Day SMA Vol)
        vol_sma20 = vol.rolling(20).mean()
        vol_ratio = float(vol.iloc[-1] / vol_sma20.iloc[-1]) if not np.isnan(vol_sma20.iloc[-1]) and vol_sma20.iloc[-1] > 0 else 1.0
        vol_score = np.clip(vol_ratio * 40.0, 0.0, 100.0)

        # 4. RSI Quality (Optimal swing zone: 50 - 70)
        if "RSI_14" in df.columns:
            rsi = df["RSI_14"].iloc[-1]
        else:
            delta = close.diff()
            gain = delta.where(delta > 0, 0).rolling(14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
            rs = gain / loss.replace(0, np.nan)
            rsi = 100 - (100 / (1 + rs)).iloc[-1]
        
        rsi_val = float(rsi) if not np.isnan(rsi) else 50.0
        if 50 <= rsi_val <= 68:
            rsi_score = 90.0
        elif 40 <= rsi_val < 50:
            rsi_score = 65.0
        elif rsi_val > 70:
            rsi_score = 40.0  # Overbought
        else:
            rsi_score = 30.0

        # Composite Multi-Factor Score (0 to 100)
        composite = (
            0.35 * mom_score +
            0.25 * trend_score +
            0.20 * vol_score +
            0.20 * rsi_score
        )

        return {
            "score": round(float(composite), 1),
            "momentum_20d_pct": round(ret_20d * 100, 2),
            "volume_ratio": round(vol_ratio, 2),
            "rsi": round(rsi_val, 1),
            "trend_score": trend_score,
        }

    def rank_universe(self, all_data: Dict[str, pd.DataFrame]) -> List[Dict[str, any]]:
        """
        Ranks all stocks in the universe and returns sorted alpha leaderboard.
        """
        scored_stocks = []
        for symbol, df in all_data.items():
            try:
                metrics = self.compute_stock_quant_score(df)
                scored_stocks.append({
                    "symbol": symbol.replace(".NS", ""),
                    "raw_symbol": symbol,
                    "score": metrics["score"],
                    "momentum": metrics["momentum_20d_pct"],
                    "vol_ratio": metrics["volume_ratio"],
                    "rsi": metrics["rsi"],
                    "current_price": round(float(df["Close"].iloc[-1]), 2),
                })
            except Exception as e:
                logger.warning(f"Error scoring {symbol}: {e}")

        # Sort descending by composite score
        scored_stocks.sort(key=lambda x: x["score"], reverse=True)

        for i, item in enumerate(scored_stocks):
            item["rank"] = i + 1
            item["is_top_decile"] = i < self.top_n
            item["tier"] = "PRIME" if i < 5 else "TIER-1" if i < 15 else "NEUTRAL" if i < 35 else "LAGGING"

        return scored_stocks


# Singleton instance
cross_sectional_ranker = CrossSectionalRanker(top_n=10)
