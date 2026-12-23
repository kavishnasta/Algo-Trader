"""
ProfitMax — End-of-Day Position & Trade Reconciler
Performs cross-verification between local SQLite trade journal and broker position book.
Detects phantom open positions, missing exits, and out-of-sync fill quantities.
"""
import sqlite3
from typing import Dict, Any, List
from datetime import datetime
from loguru import logger
from config.settings import settings


class PositionReconciler:
    """
    Reconciles open database trades against active broker position book.
    """

    def reconcile(self) -> Dict[str, Any]:
        """
        Run position reconciliation.
        """
        logger.info("=== STARTING POSITION RECONCILIATION ===")

        # 1. Fetch DB open trades
        db_open_trades = self._get_db_open_trades()
        db_symbols = {t["symbol"].replace(".NS", ""): t for t in db_open_trades}

        # 2. Fetch Broker open positions
        broker_positions = self._get_broker_open_positions()
        broker_symbols = {p["symbol"].replace(".NS", ""): p for p in broker_positions if p.get("qty", 0) != 0}

        # 3. Identify mismatches
        in_db_not_broker = set(db_symbols.keys()) - set(broker_symbols.keys())
        in_broker_not_db = set(broker_symbols.keys()) - set(db_symbols.keys())
        matched_symbols = set(db_symbols.keys()) & set(broker_symbols.keys())

        quantity_mismatches = []
        for sym in matched_symbols:
            db_qty = db_symbols[sym]["qty"]
            broker_qty = abs(broker_symbols[sym]["qty"])
            if db_qty != broker_qty:
                quantity_mismatches.append({
                    "symbol": sym,
                    "db_qty": db_qty,
                    "broker_qty": broker_qty,
                })

        is_clean = (
            len(in_db_not_broker) == 0
            and len(in_broker_not_db) == 0
            and len(quantity_mismatches) == 0
        )

        result = {
            "status": "CLEAN" if is_clean else "DISCREPANCY_DETECTED",
            "is_clean": is_clean,
            "timestamp": datetime.now().isoformat(),
            "broker_mode": settings.BROKER_MODE,
            "counts": {
                "db_open_count": len(db_symbols),
                "broker_open_count": len(broker_symbols),
                "matched_count": len(matched_symbols),
            },
            "discrepancies": {
                "open_in_db_missing_in_broker": list(in_db_not_broker),
                "open_in_broker_missing_in_db": list(in_broker_not_db),
                "quantity_mismatches": quantity_mismatches,
            }
        }

        if is_clean:
            logger.info("=== RECONCILIATION CLEAN — All positions match ===")
        else:
            logger.warning(f"=== RECONCILIATION DISCREPANCY DETECTED: {result['discrepancies']} ===")

        return result

    def _get_db_open_trades(self) -> List[Dict[str, Any]]:
        """Fetch open trades from profitmax.db."""
        try:
            conn = sqlite3.connect("profitmax.db")
            conn.row_factory = sqlite3.Row
            c = conn.cursor()
            c.execute("SELECT id, symbol, qty, fill_price, action FROM trades WHERE status='OPEN'")
            rows = [dict(row) for row in c.fetchall()]
            conn.close()
            return rows
        except Exception as e:
            logger.error(f"Failed to fetch DB open trades: {e}")
            return []

    def _get_broker_open_positions(self) -> List[Dict[str, Any]]:
        """Fetch open positions from active broker."""
        try:
            from execution.broker_factory import get_broker
            broker = get_broker(settings.BROKER_MODE)
            if hasattr(broker, "get_positions"):
                return broker.get_positions()
        except Exception as e:
            logger.error(f"Failed to fetch broker positions: {e}")
        return []


reconciler = PositionReconciler()
