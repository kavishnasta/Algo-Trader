"""
ProfitMax — Order Manager
Manages order lifecycle, bracket orders, stop-loss / target placement,
and order status reconciliation between engine and active broker.
"""
from typing import Dict, Any, Optional, List
from datetime import datetime
from loguru import logger
from config.settings import settings


class OrderManager:
    """
    Handles bracket orders, trailing stop updates, and order reconciliation.
    """

    def __init__(self, broker=None):
        self.broker = broker
        self.active_orders: Dict[str, Dict[str, Any]] = {}

    def set_broker(self, broker):
        """Update active broker instance."""
        self.broker = broker

    def place_entry_with_sl_target(
        self,
        signal,
        qty: int,
    ) -> Dict[str, Any]:
        """
        Place an entry trade and track target / stop loss parameters.
        """
        if not self.broker:
            from execution.broker_factory import get_broker
            self.broker = get_broker(settings.BROKER_MODE)

        # 1. Execute entry order through active broker
        fill_result = self.broker.execute(signal, qty)

        if not fill_result or fill_result.get("status") != "FILLED":
            logger.warning(f"OrderManager: Entry fill failed for {signal.symbol}: {fill_result}")
            return fill_result or {"status": "FAILED", "symbol": signal.symbol}

        fill_price = float(fill_result.get("fill_price", getattr(signal, "entry", 0)))

        order_info = {
            "symbol": signal.symbol,
            "action": signal.action,
            "qty": qty,
            "entry_price": fill_price,
            "stop_loss": getattr(signal, "stop_loss", 0.0),
            "target": getattr(signal, "target", 0.0),
            "strategy": getattr(signal, "strategy_name", "unknown"),
            "order_id": fill_result.get("order_id", f"paper_{int(datetime.now().timestamp())}"),
            "broker": fill_result.get("broker", settings.BROKER_MODE),
            "status": "OPEN",
            "created_at": datetime.now().isoformat(),
        }

        self.active_orders[signal.symbol] = order_info
        logger.info(f"OrderManager: Managed position registered for {signal.symbol} @ ₹{fill_price:.2f}")

        return fill_result

    def check_exits(self, symbol: str, current_price: float, high: float, low: float) -> Optional[Dict[str, Any]]:
        """
        Check if an active order has touched Stop Loss or Target.
        """
        if symbol not in self.active_orders:
            return None

        order = self.active_orders[symbol]
        action = order["action"]
        entry = order["entry_price"]
        sl = order["stop_loss"]
        tp = order["target"]
        qty = order["qty"]

        exit_triggered = None
        exit_price = current_price
        reason = None

        if action == "BUY":
            if sl > 0 and low <= sl:
                exit_triggered = "SL_HIT"
                exit_price = sl
                reason = "stop_loss_hit"
            elif tp > 0 and high >= tp:
                exit_triggered = "TARGET_HIT"
                exit_price = tp
                reason = "target_hit"
        else:
            if sl > 0 and high >= sl:
                exit_triggered = "SL_HIT"
                exit_price = sl
                reason = "stop_loss_hit"
            elif tp > 0 and low <= tp:
                exit_triggered = "TARGET_HIT"
                exit_price = tp
                reason = "target_hit"

        if exit_triggered:
            exit_action = "SELL" if action == "BUY" else "BUY"
            logger.info(f"OrderManager: Exit triggered for {symbol} ({exit_triggered}) @ ₹{exit_price:.2f}")

            # Execute exit on broker
            if hasattr(self.broker, "execute"):
                exit_fill = self.broker.execute(exit_action, symbol, qty, exit_price, 0)
            else:
                exit_fill = {"status": "FILLED", "fill_price": exit_price}

            order["status"] = "CLOSED"
            order["exit_price"] = exit_fill.get("fill_price", exit_price)
            order["exit_reason"] = reason
            order["closed_at"] = datetime.now().isoformat()

            del self.active_orders[symbol]
            return order

        return None

    def reconcile_with_broker(self) -> Dict[str, Any]:
        """
        Reconcile internal order state with broker open positions.
        """
        if not self.broker or not hasattr(self.broker, "get_positions"):
            return {"status": "skipped", "message": "Broker does not support get_positions"}

        try:
            broker_positions = self.broker.get_positions()
            broker_symbols = {p.get("symbol", "").replace(".NS", "") for p in broker_positions if p.get("qty", 0) != 0}
            managed_symbols = set(self.active_orders.keys())

            mismatches = {
                "in_broker_not_managed": list(broker_symbols - managed_symbols),
                "managed_not_in_broker": list(managed_symbols - broker_symbols),
            }

            return {
                "status": "reconciled",
                "broker_positions_count": len(broker_positions),
                "managed_positions_count": len(managed_symbols),
                "mismatches": mismatches,
            }
        except Exception as e:
            logger.error(f"OrderManager reconciliation error: {e}")
            return {"status": "error", "error": str(e)}


order_manager = OrderManager()
