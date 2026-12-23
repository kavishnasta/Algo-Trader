"""
ProfitMax v5 — Paper Broker
Simulated execution with realistic slippage and exact Zerodha fees.
"""
import random
from datetime import datetime
import yfinance as yf
from loguru import logger
import pytz

IST = pytz.timezone('Asia/Kolkata')

try:
    from backtest.india_fees import calculate_total_fees
except ImportError:
    def calculate_total_fees(entry_price, exit_price, qty, segment="delivery"):
        return entry_price * qty * 0.001

class PaperBroker:
    def __init__(self, journal=None):
        self.journal = journal
        self._fills = []

    def execute(self, signal, qty: int) -> dict | None:
        """
        Execute a simulated trade.
        Args:
            signal: Signal object with symbol, action, entry, stop_loss, target, strategy_name
            qty: Number of shares to trade
        Returns:
            dict with fill details including 'status' field
        """
        fallback = getattr(signal, 'entry', 1000.0)
        ltp = self._get_live_ltp(signal.symbol, fallback_price=fallback)

        if signal.strategy_name == "WeeklyIronCondor":
            fill_price = ltp
            fill_prob = 0.95
        else:
            limit = ltp * 1.0005 if signal.action == "BUY" else ltp * 0.9995
            fill_prob = 0.85
            fill_price = limit

        filled = random.random() < fill_prob
        if not filled:
            logger.info(f"PAPER: Limit order not filled — {signal.symbol}")
            return {"status": "NOT_FILLED", "symbol": signal.symbol, "qty": qty}

        # Apply slippage
        slippage = random.uniform(0.0002, 0.0008)
        if signal.action == "BUY":
            actual_fill = fill_price * (1 + slippage)
        else:
            actual_fill = fill_price * (1 - slippage)

        charges = calculate_total_fees(actual_fill, actual_fill, qty, segment="delivery")

        trade = {
            "symbol":     signal.symbol,
            "action":     signal.action,
            "qty":        qty,
            "fill_price": round(actual_fill, 2),
            "charges":    charges,
            "timestamp":  datetime.now(IST).isoformat(),
            "mode":       "PAPER",
            "strategy":   getattr(signal, 'strategy_name', 'unknown'),
            "ml_score":   getattr(signal, 'ml_score', 0.0),
            "status":     "FILLED",
        }
        self._fills.append(trade)
        return trade

    def _get_live_ltp(self, symbol: str, fallback_price: float = 1000.0) -> float:
        yf_symbol = symbol if ("." in symbol or "^" in symbol) else f"{symbol}.NS"
        try:
            ticker = yf.Ticker(yf_symbol)
            hist = ticker.history(period="1d", interval="1m")
            if not hist.empty:
                return float(hist['Close'].iloc[-1])
        except Exception:
            pass
        return float(fallback_price) if fallback_price else 1000.0

    def get_daily_summary(self) -> dict:
        """Returns summary of today's trades."""
        total_charges = sum(f['charges'] for f in self._fills)
        return {
            'total_fills': len(self._fills),
            'total_charges': round(total_charges, 2),
            'fills': self._fills,
        }

