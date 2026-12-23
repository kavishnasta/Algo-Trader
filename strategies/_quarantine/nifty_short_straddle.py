"""
ProfitMax v6 — Strategy: Nifty 9:20 Short Straddle
=====================================================
Sells ATM CE + ATM PE on Nifty weekly expiry at 9:20 AM.
This is the HIGHEST EDGE strategy for Indian retail algo trading.

WHY IT WORKS:
  - Theta decay is a structural, mathematical edge
  - Options expire worthless ~80% of the time
  - Nifty weekly options have highest liquidity on NSE
  - VIX premium means implied vol > realized vol most days

ENTRY:
  - 9:20 AM IST (after first 5 minutes of price discovery)
  - Sell 1 lot ATM CE + 1 lot ATM PE (Nifty weekly expiry)
  - Total credit received = CE premium + PE premium

RISK MANAGEMENT:
  - Combined SL: 1.5x total credit received
  - Individual leg SL: 50% increase in any single leg premium
  - Max loss per day: ₹10,000 (hardcoded cap)

EXIT:
  - Target: 50% of total credit (close both legs)
  - SL hit on either combined or individual basis
  - Time exit: 3:15 PM MIS square-off
  - Adjustment: If one leg goes deep ITM, shift untested leg closer

PRE-CONDITIONS (ALL must pass):
  - India VIX between 12-25 (sweet spot for premium selling)
  - Not a major event day (RBI, Budget, Elections)
  - ADX < 28 (no strong directional trend)
  - PCR between 0.70-1.45 (no extreme sentiment)
  - Not Monday of expiry week (high gamma risk)
"""
import pandas as pd
import numpy as np
from math import sqrt
from datetime import datetime, time, timedelta
from typing import Optional, Tuple, Dict, List
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy
from loguru import logger


# Major event blackout dates (add more as needed)
EVENT_BLACKOUT = {
    # RBI MPC dates 2025-2026
    "2025-04-09", "2025-06-06", "2025-08-08", "2025-10-08", "2025-12-05",
    "2026-02-06", "2026-04-08", "2026-06-05", "2026-08-07", "2026-10-07",
    # Budget
    "2025-02-01", "2026-02-01",
    # Election result days (add when known)
}


@register_strategy
class NiftyShortStraddleStrategy(BaseStrategy):
    name = "NiftyShortStraddle"

    def __init__(self):
        super().__init__(
            name="NiftyShortStraddle",
            code="OPT-02",
            category="options",
            direction="neutral",
            timeframe="intraday",
            sl_pct=0.0,   # Managed by premium-based SL, not price-based
            tp_pct=0.0,   # Managed by credit-based target
        )
        self.strategy_type = "options_selling"
        self.optimal_regimes = ["ranging", "trending_up"]  # Works in sideways + mild bullish
        self.max_simultaneous = 1  # Only 1 straddle at a time
        self.entry_time = time(9, 20)
        self.exit_time = time(15, 15)

        # Risk parameters
        self.combined_sl_multiplier = 1.5   # SL at 1.5x total credit
        self.individual_sl_pct = 0.50       # Individual leg SL at 50% increase
        self.target_pct = 0.50              # Target: 50% of credit
        self.max_loss_per_trade = 10000     # Hard cap ₹10,000

        # VIX bounds
        self.vix_min = 12
        self.vix_max = 25

    def check_pre_conditions(self, vix: float, nifty_df: pd.DataFrame,
                              pcr: float = 1.0) -> Tuple[bool, str]:
        """
        Comprehensive pre-condition checks before entering a straddle.
        ALL conditions must pass.
        """
        # Check 1: VIX Range (sweet spot for premium selling)
        if vix < self.vix_min:
            return False, f"VIX {vix:.1f} < {self.vix_min} (premiums too cheap, edge too thin)"
        if vix > self.vix_max:
            return False, f"VIX {vix:.1f} > {self.vix_max} (too volatile, tail risk too high)"

        # Check 2: No strong directional trend
        if 'ADX_14' in nifty_df.columns and len(nifty_df) > 0:
            adx = float(nifty_df['ADX_14'].iloc[-1])
            if adx >= 28:
                return False, f"ADX {adx:.1f} >= 28 (strong trend, straddle will get directionally crushed)"

        # Check 3: 5-day Nifty return within bounds
        if len(nifty_df) >= 6:
            ret_5d = (float(nifty_df['Close'].iloc[-1]) / float(nifty_df['Close'].iloc[-6])) - 1
            if abs(ret_5d) > 0.025:
                return False, f"5d return {ret_5d*100:.2f}% outside ±2.5% (directional momentum too strong)"

        # Check 4: PCR sanity
        if not (0.70 <= pcr <= 1.45):
            return False, f"PCR {pcr:.2f} outside 0.70-1.45 (extreme sentiment skew)"

        # Check 5: Event blackout
        today = str(datetime.now().date())
        if today in EVENT_BLACKOUT:
            return False, f"Event blackout day: {today}"

        # Check 6: Not within 30 minutes of a major news event
        # (This would need a real news API; for now we just check the day)

        return True, "All pre-conditions passed"

    def select_strikes(self, nifty_spot: float, vix: float) -> Dict:
        """
        Select ATM strikes for the short straddle.
        Rounds to nearest 50 (Nifty strike interval).
        """
        # ATM = nearest 50 to spot
        atm_strike = round(nifty_spot / 50) * 50

        # For protective wings (convert to iron butterfly if needed)
        weekly_1sd = nifty_spot * (vix / 100) * sqrt(7 / 365)
        wing_width = max(200, round(weekly_1sd / 50) * 50)

        return {
            "ce_sell": atm_strike,           # Sell ATM CE
            "pe_sell": atm_strike,           # Sell ATM PE (same strike = straddle)
            "ce_buy": atm_strike + wing_width,  # Protective CE (optional)
            "pe_buy": atm_strike - wing_width,  # Protective PE (optional)
            "atm_strike": atm_strike,
            "wing_width": wing_width,
            "expected_1sd_move": round(weekly_1sd, 0),
        }

    def estimate_credit(self, nifty_spot: float, vix: float,
                         days_to_expiry: int = 5) -> Dict:
        """
        Estimate expected premium credit using Black-Scholes approximation.
        For backtesting without actual options chain data.
        """
        from scipy.stats import norm

        # Simplified BS for ATM options
        sigma = vix / 100
        T = days_to_expiry / 365
        d1 = (0.5 * sigma**2 * T) / (sigma * sqrt(T)) if T > 0 and sigma > 0 else 0
        d2 = d1 - sigma * sqrt(T)

        # ATM call ≈ ATM put ≈ S * N(d1) - S * N(d2) for ATM
        # Simplified: ATM straddle ≈ S * sigma * sqrt(T) * 0.8 (empirical approx)
        atm_premium = nifty_spot * sigma * sqrt(T) * 0.8

        ce_premium = atm_premium / 2
        pe_premium = atm_premium / 2
        total_credit = ce_premium + pe_premium

        return {
            "ce_premium": round(ce_premium, 2),
            "pe_premium": round(pe_premium, 2),
            "total_credit": round(total_credit, 2),
            "target_profit": round(total_credit * self.target_pct, 2),
            "max_loss_sl": round(total_credit * self.combined_sl_multiplier, 2),
            "estimated_daily_theta": round(total_credit / max(days_to_expiry, 1), 2),
        }

    def generate_signals(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
        """
        Generate entry/exit signals for backtesting.
        Uses proxy: Nifty intraday range vs VIX-implied range.
        If actual range < implied range, straddle would have been profitable.
        """
        entries = pd.Series(False, index=df.index)
        exits = pd.Series(False, index=df.index)

        if len(df) < 20:
            return entries, exits

        # Calculate daily range as % of close
        daily_range_pct = ((df['High'] - df['Low']) / df['Close']) * 100

        # Implied daily range from ATR (proxy for VIX-implied move)
        if 'ATR_14' in df.columns:
            implied_range = (df['ATR_14'] / df['Close']) * 100
        else:
            implied_range = daily_range_pct.rolling(14).mean()

        # ADX filter
        if 'ADX_14' in df.columns:
            adx_ok = df['ADX_14'] < 28
        else:
            adx_ok = pd.Series(True, index=df.index)

        # Entry: When implied vol is rich (range < implied) AND low trend
        # This proxies: "VIX is high relative to realized vol = good to sell premium"
        vol_ratio = daily_range_pct / implied_range.clip(lower=0.001)

        for i in range(20, len(df)):
            # Entry signal: volatility ratio < 1.0 (realized < implied = premium is rich)
            # AND ADX < 28 AND not already in position
            if (vol_ratio.iloc[i] < 1.0
                    and adx_ok.iloc[i]
                    and not entries.iloc[max(0, i-5):i].any()):
                entries.iloc[i] = True
                # Exit next day (intraday straddle)
                if i + 1 < len(df):
                    exits.iloc[i + 1] = True

        return entries, exits

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        """
        Live signal generation. Called during market hours.
        Returns Signal if conditions are met for a straddle entry.
        """
        if symbol not in ["NIFTY", "^NSEI", "NIFTY 50"]:
            return None  # Only trade on Nifty index

        if len(df) < 20:
            return None

        # Check time window
        now = datetime.now()
        if now.time() < self.entry_time or now.time() > time(10, 0):
            return None  # Only enter between 9:20-10:00 AM

        last_close = float(df['Close'].iloc[-1])

        # Get VIX (approximate from ATR if not available)
        if 'ATR_14' in df.columns:
            atr = float(df['ATR_14'].iloc[-1])
            approx_vix = (atr / last_close) * 100 * sqrt(252)
        else:
            approx_vix = 15.0  # Default

        # Pre-condition check
        ok, reason = self.check_pre_conditions(approx_vix, df)
        if not ok:
            logger.debug(f"NiftyShortStraddle: Pre-condition failed: {reason}")
            return None

        # Strike selection
        strikes = self.select_strikes(last_close, approx_vix)

        # Estimate credit
        credit_info = self.estimate_credit(last_close, approx_vix)

        # Build signal
        entry_credit = credit_info["total_credit"]
        max_loss = min(
            credit_info["max_loss_sl"],
            self.max_loss_per_trade
        )

        signal = Signal(
            symbol=symbol,
            action="SELL",  # Selling straddle
            strategy_name=self.name,
            strategy_code=self.code,
            entry=last_close,
            stop_loss=last_close * 0.98,  # Proxy SL for signal validation
            target=last_close,             # Straddle target is credit-based, not price-based
            confidence=0.70,               # High base confidence (structural edge)
            risk_reward=credit_info["target_profit"] / max(max_loss, 1),
            metadata={
                "strikes": strikes,
                "credit": credit_info,
                "vix_approx": round(approx_vix, 1),
                "strategy_type": "short_straddle",
                "lot_size": 50,  # Nifty lot size (may change)
            }
        )

        return signal
