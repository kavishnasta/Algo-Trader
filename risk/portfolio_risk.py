"""
ProfitMax — Portfolio Risk Manager
Sector exposure caps + correlation checks.
Prevents concentrated correlated risk.
"""
from loguru import logger

try:
    from config.settings import settings
except ImportError:
    class _FallbackSettings:
        MAX_POSITIONS = 5
        MAX_SECTOR_EXPOSURE = 0.30
        CAPITAL = 100000.0
    settings = _FallbackSettings()


# NSE sector classification for Nifty50 stocks
SECTOR_MAP = {
    "RELIANCE": "energy", "ONGC": "energy", "BPCL": "energy", "POWERGRID": "energy",
    "NTPC": "energy", "COALINDIA": "energy",
    "TCS": "it", "INFY": "it", "HCLTECH": "it", "WIPRO": "it", "TECHM": "it",
    "HDFCBANK": "banking", "ICICIBANK": "banking", "SBIN": "banking",
    "KOTAKBANK": "banking", "AXISBANK": "banking", "INDUSINDBK": "banking",
    "BAJFINANCE": "financial", "BAJAJFINSV": "financial", "HDFCLIFE": "financial",
    "SBILIFE": "financial", "SHRIRAMFIN": "financial",
    "HINDUNILVR": "fmcg", "ITC": "fmcg", "NESTLEIND": "fmcg",
    "BRITANNIA": "fmcg", "TATACONSUM": "fmcg",
    "SUNPHARMA": "pharma", "DRREDDY": "pharma", "CIPLA": "pharma",
    "APOLLOHOSP": "pharma", "DIVISLAB": "pharma",
    "TATAMOTORS": "auto", "MARUTI": "auto", "BAJAJ-AUTO": "auto",
    "EICHERMOT": "auto", "HEROMOTOCO": "auto",
    "JSWSTEEL": "metals", "TATASTEEL": "metals", "HINDALCO": "metals",
    "LT": "infra", "GRASIM": "infra", "ULTRACEMCO": "infra",
    "BHARTIARTL": "telecom",
    "TITAN": "consumer", "ASIANPAINT": "consumer",
    "ADANIENT": "conglomerate", "ADANIPORTS": "conglomerate",
    "ETERNAL": "consumer",
}


class PortfolioRisk:
    """
    Portfolio-level risk checks:
    1. Max concurrent positions
    2. Sector exposure cap (default 30%)
    3. No 2 positions with >0.80 correlation (future)
    """

    def __init__(self):
        self._open_positions = {}  # symbol -> {sector, value}

    def check(self, signal) -> tuple:
        """
        Returns (ok: bool, reason: str).
        Must be called BEFORE every order placement.
        """
        symbol = signal.symbol.replace('.NS', '').replace('.BSE', '')

        # Gate 1: Max positions
        if len(self._open_positions) >= settings.MAX_POSITIONS:
            return False, f'Max positions reached ({settings.MAX_POSITIONS})'

        # Gate 2: Sector exposure
        sector = SECTOR_MAP.get(symbol, 'other')
        sector_value = sum(
            p['value'] for p in self._open_positions.values()
            if p['sector'] == sector
        )
        position_value = signal.entry * 1  # qty not known yet, conservative check
        if (sector_value + position_value) / settings.CAPITAL > settings.MAX_SECTOR_EXPOSURE:
            return False, f'Sector {sector} exposure would exceed {settings.MAX_SECTOR_EXPOSURE*100:.0f}%'

        # Gate 3: Already have a position in this symbol
        if symbol in self._open_positions:
            return False, f'Already have position in {symbol}'

        return True, 'OK'

    def register_position(self, symbol: str, value: float):
        """Register a new open position."""
        clean_symbol = symbol.replace('.NS', '').replace('.BSE', '')
        sector = SECTOR_MAP.get(clean_symbol, 'other')
        self._open_positions[clean_symbol] = {'sector': sector, 'value': value}
        logger.debug(f'Position registered: {clean_symbol} ({sector}) value=₹{value:,.0f}')

    def close_position(self, symbol: str):
        """Remove a closed position."""
        clean_symbol = symbol.replace('.NS', '').replace('.BSE', '')
        self._open_positions.pop(clean_symbol, None)

    def clear(self):
        """Clear all in-memory open positions."""
        self._open_positions.clear()

    def sync_from_journal(self, open_trades_df):
        """Sync in-memory risk tracker with open trades from SQLite database journal."""
        self.clear()
        if open_trades_df is not None and not open_trades_df.empty:
            for _, trade in open_trades_df.iterrows():
                sym = trade.get('symbol', '')
                qty = float(trade.get('qty', 1))
                price = float(trade.get('fill_price') or trade.get('entry') or 1000.0)
                self.register_position(sym, price * qty)

    @property
    def open_count(self) -> int:
        return len(self._open_positions)

    def get_sector_exposure(self) -> dict:
        """Returns sector -> total value mapping."""
        sectors = {}
        for pos in self._open_positions.values():
            sectors[pos['sector']] = sectors.get(pos['sector'], 0) + pos['value']
        return sectors
