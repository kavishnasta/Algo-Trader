"""
ProfitMax — OpenAlgo REST API Client
Wraps OpenAlgo's unified API for 30+ live brokers.
Same interface as PaperBroker — toggle via BROKER_MODE in .env.
"""
import requests
from loguru import logger

try:
    from config.settings import settings
except ImportError:
    class _FallbackSettings:
        OPENALGO_BASE_URL = "http://localhost:5000"
        OPENALGO_API_KEY = ""
    settings = _FallbackSettings()

try:
    from tenacity import retry, stop_after_attempt, wait_exponential
    HAS_TENACITY = True
except ImportError:
    HAS_TENACITY = False
    logger.warning('tenacity not installed — no retry on API calls')


class OpenAlgoClient:
    """
    Wraps OpenAlgo REST API with retry + timeout.
    Same interface as PaperBroker — toggle via BROKER_MODE in .env.
    """

    def __init__(self):
        self.base = settings.OPENALGO_BASE_URL.rstrip('/')
        self.headers = {
            "Content-Type": "application/json",
            "x-api-key": settings.OPENALGO_API_KEY,
        }
        self._fills = []
        logger.info(f'OpenAlgo client connected: {self.base}')

    def execute(self, action: str, symbol: str, qty: int,
                price: float, stop_loss: float) -> dict:
        """
        Execute a live trade via OpenAlgo.

        Args:
            action: "BUY" or "SELL"
            symbol: Stock symbol (e.g., "RELIANCE.NS")
            qty: Number of shares
            price: Intended execution price
            stop_loss: Stop loss price

        Returns:
            dict with fill details
        """
        # Convert symbol format: RELIANCE.NS → RELIANCE
        nse_symbol = symbol.replace('.NS', '').replace('.BSE', '')

        payload = {
            "apikey": settings.OPENALGO_API_KEY,
            "strategy": "ProfitMax",
            "symbol": nse_symbol,
            "action": action,
            "exchange": "NSE",
            "pricetype": "MARKET",
            "product": "MIS",     # Intraday. Use "CNC" for delivery
            "quantity": str(qty),
            "price": "0",         # Market order
            "trigger_price": "0",
        }

        try:
            resp = self._post_with_retry(f'{self.base}/api/v1/placeorder', payload)
            data = resp.json()
            logger.info(f'OpenAlgo order: {action} {qty}x{nse_symbol} → {data}')

            fill = {
                'action': action,
                'symbol': symbol,
                'qty': qty,
                'fill_price': price,  # Market order — use current price as estimate
                'trade_value': price * qty,
                'charges': 40,        # Estimated — update from actual fills
                'slippage_pct': 0,
                'stop_loss': stop_loss,
                'status': 'FILLED' if data.get('status') == 'success' else 'FAILED',
                'order_id': data.get('orderid', ''),
            }
            self._fills.append(fill)
            return fill

        except Exception as e:
            logger.exception(f'OpenAlgo execution failed: {e}')
            return {
                'action': action, 'symbol': symbol, 'qty': qty,
                'fill_price': 0, 'status': 'FAILED',
                'reason': str(e),
            }

    def _post_with_retry(self, url: str, payload: dict, max_retries: int = 3):
        """POST with retry logic (uses tenacity if available)."""
        for attempt in range(max_retries):
            try:
                resp = requests.post(url, json=payload, headers=self.headers, timeout=5)
                resp.raise_for_status()
                return resp
            except Exception as e:
                if attempt == max_retries - 1:
                    raise
                logger.warning(f'OpenAlgo API retry {attempt + 1}/{max_retries}: {e}')
                import time
                time.sleep(2 ** attempt)

    def get_positions(self) -> list:
        """Get current open positions."""
        try:
            resp = requests.get(f'{self.base}/api/v1/positions',
                                headers=self.headers, timeout=5)
            return resp.json().get('data', [])
        except Exception as e:
            logger.exception(f'Failed to get positions: {e}')
            return []

    def get_funds(self) -> dict:
        """Get available funds."""
        try:
            resp = requests.get(f'{self.base}/api/v1/funds',
                                headers=self.headers, timeout=5)
            return resp.json().get('data', {})
        except Exception as e:
            logger.exception(f'Failed to get funds: {e}')
            return {}

    @property
    def fills(self) -> list:
        return self._fills.copy()

    def get_daily_summary(self) -> dict:
        """Returns summary of today's trades."""
        total_charges = sum(f['charges'] for f in self._fills)
        return {
            'total_fills': len(self._fills),
            'total_charges': round(total_charges, 2),
            'fills': self._fills,
        }
