"""
ProfitMax v6 — Strategy: BankNifty OTM Short Strangle
=======================================================
Sells OTM CE + OTM PE on BankNifty weekly expiry.
BankNifty options have the HIGHEST implied volatility premium on NSE.

WHY BANKNIFTY:
  - Higher IV than Nifty = fatter premiums = more theta decay per day
  - Weekly expiry = fast time decay (theta accelerates near expiry)
  - Most liquid options market in India after Nifty

ENTRY:
  - 9:30 AM IST (after initial 15min volatility settles)
  - Sell 1σ OTM CE + 1σ OTM PE (using VIX-implied standard deviation)
  - Buy protective wings at 2σ (converts to Iron Condor for defined risk)

RISK MANAGEMENT:
  - Combined SL: 2x total credit received
  - Individual leg SL: 60% increase in any single leg
  - Max loss: capped by protective wings (Iron Condor max loss = wing width - credit)
  - Hard cap: ₹15,000 per trade

EXIT:
  - Target: 50% of total credit
  - SL hit
  - Time exit: 3:15 PM MIS square-off
"""
import pandas as pd
import numpy as np
from math import sqrt
from datetime import datetime, time
from typing import Optional, Tuple, Dict
from strategies.base import BaseStrategy, Signal
from strategies.registry import register_strategy
from loguru import logger


@register_strategy
class BankNiftyStrangleStrategy(BaseStrategy):
    name = "BankNiftyStrangle"

    def __init__(self):
        super().__init__(
            name="BankNiftyStrangle",
            code="OPT-03",
            category="options",
            direction="neutral",
            timeframe="intraday",
            sl_pct=0.0,
            tp_pct=0.0,
        )
        self.strategy_type = "options_selling"
        self.optimal_regimes = ["ranging", "trending_up"]
        self.max_simultaneous = 1
        self.entry_time = time(9, 30)

        # Risk parameters
        self.sd_multiplier = 1.0       # Sell at 1σ OTM
        self.wing_sd = 2.0             # Buy protective wings at 2σ
        self.combined_sl_mult = 2.0    # SL at 2x credit
        self.individual_sl_pct = 0.60  # Individual leg SL at 60% increase
        self.target_pct = 0.50         # Target: 50% of credit
        self.max_loss_per_trade = 15000

        # BankNifty specifics
        self.lot_size = 15             # BankNifty lot size (as of 2025)
        self.strike_interval = 100     # BankNifty strike gap
        self.vix_min = 12
        self.vix_max = 28              # BankNifty tolerates slightly higher VIX

    def check_pre_conditions(self, vix: float, df: pd.DataFrame,
                              pcr: float = 1.0) -> Tuple[bool, str]:
        """All pre-conditions must pass before entering a strangle."""
        if vix < self.vix_min:
            return False, f"VIX {vix:.1f} < {self.vix_min} (premiums too cheap)"
        if vix > self.vix_max:
            return False, f"VIX {vix:.1f} > {self.vix_max} (too volatile for strangle)"

        if 'ADX_14' in df.columns and len(df) > 0:
            adx = float(df['ADX_14'].iloc[-1])
            if adx >= 30:
                return False, f"ADX {adx:.1f} >= 30 (strong trend, strangle will get crushed)"

        if len(df) >= 6:
            ret_5d = (float(df['Close'].iloc[-1]) / float(df['Close'].iloc[-6])) - 1
            if abs(ret_5d) > 0.03:
                return False, f"5d return {ret_5d*100:.2f}% outside ±3%"

        if not (0.65 <= pcr <= 1.50):
            return False, f"PCR {pcr:.2f} extreme"

        return True, "OK"

    def select_strikes(self, spot: float, vix: float) -> Dict:
        """Select OTM strikes at 1σ distance with protective wings at 2σ."""
        daily_sd = spot * (vix / 100) / sqrt(252)
        weekly_sd = daily_sd * sqrt(5)

        # OTM strikes at 1σ
        ce_sell = round((spot + self.sd_multiplier * weekly_sd) / self.strike_interval) * self.strike_interval
        pe_sell = round((spot - self.sd_multiplier * weekly_sd) / self.strike_interval) * self.strike_interval

        # Protective wings at 2σ
        ce_buy = round((spot + self.wing_sd * weekly_sd) / self.strike_interval) * self.strike_interval
        pe_buy = round((spot - self.wing_sd * weekly_sd) / self.strike_interval) * self.strike_interval

        # Ensure minimum distance
        if ce_sell - spot < 200:
            ce_sell += self.strike_interval
            ce_buy += self.strike_interval
        if spot - pe_sell < 200:
            pe_sell -= self.strike_interval
            pe_buy -= self.strike_interval

        return {
            "ce_sell": ce_sell, "ce_buy": ce_buy,
            "pe_sell": pe_sell, "pe_buy": pe_buy,
            "ce_wing_width": ce_buy - ce_sell,
            "pe_wing_width": pe_sell - pe_buy,
            "weekly_1sd": round(weekly_sd, 0),
        }

    def generate_signals(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
        """Proxy-based backtesting for OTM strangle."""
        entries = pd.Series(False, index=df.index)
        exits = pd.Series(False, index=df.index)

        if len(df) < 20:
            return entries, exits

        daily_range_pct = ((df['High'] - df['Low']) / df['Close']) * 100

        if 'ATR_14' in df.columns:
            implied_range = (df['ATR_14'] / df['Close']) * 100
        else:
            implied_range = daily_range_pct.rolling(14).mean()

        if 'ADX_14' in df.columns:
            adx_ok = df['ADX_14'] < 30
        else:
            adx_ok = pd.Series(True, index=df.index)

        vol_ratio = daily_range_pct / implied_range.clip(lower=0.001)

        for i in range(20, len(df)):
            if (vol_ratio.iloc[i] < 0.9
                    and adx_ok.iloc[i]
                    and not entries.iloc[max(0, i-5):i].any()):
                entries.iloc[i] = True
                if i + 1 < len(df):
                    exits.iloc[i + 1] = True

        return entries, exits

    def generate_signal(self, symbol: str, df: pd.DataFrame) -> Optional[Signal]:
        """Live signal generation for BankNifty strangle."""
        if symbol not in ["BANKNIFTY", "^NSEBANK", "NIFTY BANK"]:
            return None

        if len(df) < 20:
            return None

        now = datetime.now()
        if now.time() < self.entry_time or now.time() > time(10, 30):
            return None

        last_close = float(df['Close'].iloc[-1])

        if 'ATR_14' in df.columns:
            atr = float(df['ATR_14'].iloc[-1])
            approx_vix = (atr / last_close) * 100 * sqrt(252)
        else:
            approx_vix = 18.0

        ok, reason = self.check_pre_conditions(approx_vix, df)
        if not ok:
            return None

        strikes = self.select_strikes(last_close, approx_vix)

        # Estimate credit
        sigma = approx_vix / 100
        T = 5 / 365
        otm_premium_approx = last_close * sigma * sqrt(T) * 0.35
        total_credit = otm_premium_approx * 2

        max_loss = min(
            total_credit * self.combined_sl_mult,
            self.max_loss_per_trade
        )

        return Signal(
            symbol=symbol,
            action="SELL",
            strategy_name=self.name,
            strategy_code=self.code,
            entry=last_close,
            stop_loss=last_close * 0.97,
            target=last_close,
            confidence=0.68,
            risk_reward=round((total_credit * self.target_pct) / max(max_loss, 1), 2),
            metadata={
                "strikes": strikes,
                "total_credit_est": round(total_credit, 2),
                "max_loss_est": round(max_loss, 2),
                "vix_approx": round(approx_vix, 1),
                "strategy_type": "short_strangle_ic",
                "lot_size": self.lot_size,
            }
        )
