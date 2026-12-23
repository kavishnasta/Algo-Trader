"""
ProfitMax v4 — Position Sizer
Strategy-aware sizing logic.
"""
from loguru import logger

class PositionSizer:
    def calculate_qty(self, signal, capital: float, open_positions: list, regime: dict) -> int:
        # 1. Base risk (1% of capital)
        base_risk = capital * 0.01

        # 2. Strategy risk multiplier
        STRAT_RISK = {
            "FACTOR01_Momentum":     1.50,  # Top performer (+₹5.21L PnL)
            "RSI Divergence Bull":   1.40,  # High accuracy (61.2% Win Rate, 2.86 PF)
            "MonthlyMomentum":       1.30,  # High-performing momentum (+₹2.15L PnL)
            "SupertrendPullback":    1.20,  # Supertrend pullback (+₹1.82L PnL)
            "Intraday Short Straddle": 1.30,# Options theta engine
            "Pinbar Volume":         1.10,  # Pinbar support bounce
            "Inside Bar Breakout":   1.00,  # Inside bar breakout
            "CORE05_Momentum_Continuation": 1.00,
            "EMA Pullback Long":     1.00,
            "BBSqueezeV2":           1.00,
            "CORE01_Trend_Pullback": 0.10,  # Demoted toxic strategy
            "Supertrend + ADX":      0.10,  # Demoted toxic strategy
            "Turtle Breakout Long":  0.10,  # Demoted toxic strategy
            "Volume Breakout":       0.10,  # Demoted toxic strategy
            "Support Bounce":        0.10,  # Demoted toxic strategy
            "Gap And Go Long":       0.10,  # Demoted toxic strategy
            "WeeklyIronCondor":      None,
        }
        strat_mult = STRAT_RISK.get(signal.strategy_name, 0.50)

        if strat_mult is None: # e.g. Iron Condor
            return 1 # Or whatever options sizing logic

        # 3. Regime multiplier
        regime_mult = regime.get("position_size_multiplier", 0.5)

        # 4. Correlation penalty
        breakout_open = sum(
            1 for p in open_positions
            if p.get("strategy_type", "") == "breakout"
        )
        corr_penalty = 0.70 if breakout_open >= 1 else 1.00

        # 5. Final risk amount
        final_risk = base_risk * strat_mult * regime_mult * corr_penalty

        # 6. Quantity from risk
        risk_per_share = abs(signal.entry - signal.stop_loss)
        if risk_per_share <= 0:
            return 0
        qty = int(final_risk / risk_per_share)

        # 7. Position value cap (15% of capital max)
        max_value = capital * 0.15
        if signal.entry > 0:
            qty = min(qty, int(max_value / signal.entry))

        # 8. ML upsize
        ml_score = getattr(signal, "ml_score", 0.0)
        if ml_score >= 0.80:
            qty = int(qty * 1.5)
            if signal.entry > 0:
                qty = min(qty, int(max_value / signal.entry))

        return max(qty, 0)

class TrailingStopManager:
    def update(self, symbol: str, current_price: float, position: dict) -> float:
        """Returns new stop loss. Only moves UP. Never down."""
        entry = position.get("entry", 0.0)
        atr = position.get("atr", entry * 0.02)
        stop = position.get("stop_loss", 0.0)
        high = max(position.get("highest_price", entry), current_price)
        position["highest_price"] = high

        phase = position.get("phase", "initial")
        new_stop = stop

        if current_price >= entry + atr and phase == "initial":
            new_stop = max(stop, entry)
            position["phase"] = "breakeven"
            logger.info(f"{symbol} Stop moved to breakeven")

        if current_price >= entry + 2 * atr:
            new_stop = max(stop, entry + 0.5 * atr)
            position["phase"] = "trailing"

        if current_price >= entry + 3 * atr:
            new_stop = max(stop, high - 1.5 * atr)

        position["stop_loss"] = new_stop
        return round(new_stop, 2)
