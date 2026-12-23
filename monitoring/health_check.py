"""
ProfitMax — System Health & Diagnostics Engine
Inspects database connectivity, background loop status, live feed health,
broker connection state, and system resources.
"""
import os
import sqlite3
from datetime import datetime
from typing import Dict, Any
from loguru import logger
from config.settings import settings


class HealthChecker:
    """
    Performs comprehensive diagnostic checks across all engine subsystems.
    """

    def run_full_diagnostics(self) -> Dict[str, Any]:
        """Run all diagnostic checks."""
        now = datetime.now()

        db_status = self._check_database()
        feed_status = self._check_live_feed()
        broker_status = self._check_broker()
        system_status = self._check_system_resources()
        trading_status = self._check_trading_state()

        overall_healthy = (
            db_status.get("healthy", False)
            and feed_status.get("healthy", False)
            and system_status.get("healthy", False)
        )

        return {
            "status": "HEALTHY" if overall_healthy else "WARNING",
            "healthy": overall_healthy,
            "timestamp": now.isoformat(),
            "subsystems": {
                "database": db_status,
                "data_feed": feed_status,
                "broker": broker_status,
                "trading_engine": trading_status,
                "system_resources": system_status,
            }
        }

    def _check_database(self) -> Dict[str, Any]:
        """Check SQLite database health and open/closed trade counts."""
        db_file = "profitmax.db"
        if not os.path.exists(db_file):
            return {"healthy": False, "reason": f"Database file {db_file} missing"}

        try:
            conn = sqlite3.connect(db_file)
            c = conn.cursor()
            c.execute("SELECT status, COUNT(*) FROM trades GROUP BY status")
            counts = {row[0]: row[1] for row in c.fetchall()}
            conn.close()

            return {
                "healthy": True,
                "file_size_kb": round(os.path.getsize(db_file) / 1024, 1),
                "open_trades": counts.get("OPEN", 0),
                "closed_trades": counts.get("CLOSED", 0),
                "total_trades": sum(counts.values()),
            }
        except Exception as e:
            return {"healthy": False, "reason": str(e)}

    def _check_live_feed(self) -> Dict[str, Any]:
        """Check live feed cache status."""
        try:
            from data.live_feed import live_feed
            feed_info = live_feed.get_status()
            return {
                "healthy": True,
                **feed_info
            }
        except Exception as e:
            return {"healthy": False, "reason": str(e)}

    def _check_broker(self) -> Dict[str, Any]:
        """Check active broker status."""
        try:
            from execution.broker_factory import get_broker
            broker = get_broker(settings.BROKER_MODE)
            
            if hasattr(broker, "get_connection_status"):
                status_info = broker.get_connection_status()
                return {
                    "healthy": status_info.get("connected", True) or settings.BROKER_MODE == "paper",
                    "mode": settings.BROKER_MODE,
                    "details": status_info,
                }
            return {
                "healthy": True,
                "mode": settings.BROKER_MODE,
                "details": f"Broker {settings.BROKER_MODE} active",
            }
        except Exception as e:
            return {"healthy": False, "reason": str(e)}

    def _check_trading_state(self) -> Dict[str, Any]:
        """Check strategy state manager."""
        try:
            from execution.strategy_state import strategy_state
            return {
                "healthy": True,
                "is_trading": strategy_state.is_trading_active(),
                "enabled_strategies": strategy_state.get_enabled_count(),
                "total_allocated": strategy_state.get_total_allocated(),
            }
        except Exception as e:
            return {"healthy": False, "reason": str(e)}

    def _check_system_resources(self) -> Dict[str, Any]:
        """Check CPU, Memory, Disk usage safely."""
        try:
            import psutil
            cpu_pct = psutil.cpu_percent(interval=0.1)
            mem = psutil.virtual_memory()
            disk = psutil.disk_usage('.')

            healthy = cpu_pct < 90.0 and mem.percent < 90.0 and disk.percent < 95.0

            return {
                "healthy": healthy,
                "cpu_percent": cpu_pct,
                "memory_percent": mem.percent,
                "memory_available_mb": round(mem.available / (1024 * 1024), 1),
                "disk_percent": disk.percent,
            }
        except ImportError:
            return {
                "healthy": True,
                "note": "psutil not installed (system metrics fallback active)",
            }
        except Exception as e:
            return {"healthy": True, "note": f"System metrics check fallback: {e}"}


health_checker = HealthChecker()
