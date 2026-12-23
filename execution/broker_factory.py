"""
ProfitMax — Broker Factory
Returns the correct broker client based on BROKER_MODE setting.
Supports: paper, openalgo (Alice Blue + 30 others), kite (direct Zerodha).
"""
from loguru import logger

try:
    from config.settings import settings
except ImportError:
    class _Fallback:
        BROKER_MODE = "paper"
        OPENALGO_BASE_URL = "http://localhost:5000"
        OPENALGO_API_KEY = ""
    settings = _Fallback()


class BaseBroker:
    """Interface all brokers must implement."""

    def execute(self, signal, qty: int) -> dict:
        raise NotImplementedError

    def get_positions(self) -> list:
        return []

    def get_funds(self) -> dict:
        return {}

    def square_off_all(self) -> dict:
        return {"status": "not_implemented"}

    @property
    def fills(self) -> list:
        return []


def get_broker(mode: str = None) -> BaseBroker:
    """
    Factory: returns broker based on mode.
    Args:
        mode: "paper" | "openalgo" | "kite". Defaults to settings.BROKER_MODE.
    """
    broker_mode = (mode or settings.BROKER_MODE).lower().strip()

    if broker_mode == "aliceblue":
        from execution.aliceblue_client import aliceblue_client
        logger.info("Broker: ALICE BLUE ANT API v2 (Direct)")
        return aliceblue_client

    elif broker_mode == "openalgo":
        from execution.openalgo_client import OpenAlgoClient
        logger.info(f"Broker: OPENALGO → {settings.OPENALGO_BASE_URL}")
        return OpenAlgoClient()

    elif broker_mode == "kite":
        try:
            from execution.kite_client import KiteConnectClient
            logger.info("Broker: ZERODHA KITE CONNECT (direct)")
            return KiteConnectClient()
        except ImportError:
            logger.error("kiteconnect not installed. Run: pip install kiteconnect")
            raise

    else:
        logger.info("Broker: PAPER MODE (simulated execution)")
        from execution.paper_broker import PaperBroker
        return PaperBroker()


# Available broker options for dashboard dropdown
BROKER_OPTIONS = [
    {"value": "aliceblue", "label": "🟢 Alice Blue (Direct ANT API · Zero API Fee · ₹15/trade)", "description": "Direct connection to Alice Blue servers with flat ₹15 brokerage."},
    {"value": "openalgo", "label": "🌐 OpenAlgo Bridge (Alice Blue + 30 Brokers)", "description": "Self-hosted bridge for Alice Blue, Angel One, Upstox, etc."},
    {"value": "kite", "label": "🔷 Zerodha Kite Connect (Direct API)", "description": "Official Kite Connect REST API for Zerodha accounts."},
    {"value": "paper", "label": "📝 Paper Trading (Simulated)", "description": "Live market stream with virtual execution and exact Zerodha tax modeling."},
]
