"""
ProfitMax — Institutional Sector Correlation & Concentration Shield
===================================================================
Maps all Nifty 50 constituents to their industry sectors and enforces
dynamic sector exposure caps. Prevents holding multiple correlated stocks
in the same sector (e.g. 4 private banks) during macro shock events.
"""

from typing import Dict, List, Optional
from loguru import logger

# Exact NSE Sector Mappings for Nifty 50
NIFTY50_SECTOR_MAP: Dict[str, str] = {
    # Private & PSU Banks
    "HDFCBANK": "Banking", "ICICIBANK": "Banking", "KOTAKBANK": "Banking",
    "AXISBANK": "Banking", "SBIN": "Banking", "INDUSINDBK": "Banking", "BANKBARODA": "Banking",

    # Financial Services / NBFC
    "BAJFINANCE": "Financials", "BAJAJFINSV": "Financials", "HDFCLIFE": "Financials",
    "SBILIFE": "Financials", "SHRIRAMFIN": "Financials", "CHOLAFIN": "Financials",

    # Information Technology
    "TCS": "IT", "INFY": "IT", "WIPRO": "IT", "HCLTECH": "IT",
    "TECHM": "IT", "LTIM": "IT",

    # Oil, Gas & Energy
    "RELIANCE": "Energy", "ONGC": "Energy", "NTPC": "Energy",
    "POWERGRID": "Energy", "BPCL": "Energy", "COALINDIA": "Energy", "ADANIGREEN": "Energy",

    # Automobiles & Auto Ancillaries
    "TATAMOTORS": "Auto", "MARUTI": "Auto", "M&M": "Auto",
    "BAJAJ-AUTO": "Auto", "EICHERMOT": "Auto", "HEROMOTOCO": "Auto",

    # Pharmaceuticals & Healthcare
    "SUNPHARMA": "Pharma", "DRREDDY": "Pharma", "CIPLA": "Pharma",
    "APOLLOHOSP": "Pharma", "DIVISLAB": "Pharma", "LUPIN": "Pharma",

    # Fast Moving Consumer Goods (FMCG)
    "HINDUNILVR": "FMCG", "ITC": "FMCG", "NESTLEIND": "FMCG",
    "BRITANNIA": "FMCG", "TATACONSUM": "FMCG", "DABUR": "FMCG",

    # Metals & Mining
    "TATASTEEL": "Metals", "JSWSTEEL": "Metals", "HINDALCO": "Metals",
    "VEDL": "Metals", "JINDALSTEL": "Metals",

    # Infrastructure & Conglomerates
    "LT": "Infrastructure", "ADANIENT": "Infrastructure", "ADANIPORTS": "Infrastructure",
    "ULTRACEMCO": "Infrastructure", "GRASIM": "Infrastructure",

    # Consumer Durables & Telecom
    "TITAN": "Consumer", "ASIANPAINT": "Consumer", "BHARTIARTL": "Telecom",
    "TRENT": "Consumer", "BEL": "Defense",
}


class SectorCorrelationShield:
    """
    Prevents portfolio overconcentration in any single market sector.
    """

    def __init__(self, max_positions_per_sector: int = 2, max_sector_capital_pct: float = 0.30):
        self.max_positions_per_sector = max_positions_per_sector
        self.max_sector_capital_pct = max_sector_capital_pct

    def get_sector(self, symbol: str) -> str:
        """Returns the sector for a symbol."""
        clean_sym = symbol.replace(".NS", "").replace(".BSE", "").upper()
        return NIFTY50_SECTOR_MAP.get(clean_sym, "Diversified")

    def can_open_position(
        self,
        symbol: str,
        current_open_positions: List[Dict[str, any]],
        new_trade_value: float = 100000.0,
        total_portfolio_capital: float = 1400000.0
    ) -> Tuple[bool, str]:
        """
        Evaluates whether opening a new position violates sector concentration limits.
        """
        target_sector = self.get_sector(symbol)

        # Count current positions in the target sector
        sector_positions_count = 0
        sector_capital_used = 0.0

        for pos in current_open_positions:
            pos_sym = pos.get("symbol", "")
            if self.get_sector(pos_sym) == target_sector:
                sector_positions_count += 1
                pos_val = float(pos.get("entry", 0.0)) * float(pos.get("qty", 1))
                sector_capital_used += pos_val

        # Rule 1: Max Position Count per Sector
        if sector_positions_count >= self.max_positions_per_sector:
            return (
                False,
                f"Sector cap reached: {target_sector} already has {sector_positions_count} open positions (Max: {self.max_positions_per_sector})"
            )

        # Rule 2: Max Capital Exposure per Sector
        new_sector_exposure_pct = (sector_capital_used + new_trade_value) / total_portfolio_capital
        if new_sector_exposure_pct > self.max_sector_capital_pct:
            return (
                False,
                f"Sector capital cap reached: {target_sector} exposure would be {new_sector_exposure_pct*100:.1f}% (Max: {self.max_sector_capital_pct*100:.1f}%)"
            )

        return (True, f"Sector OK: {target_sector} ({sector_positions_count}/{self.max_positions_per_sector})")


# Singleton instance
sector_shield = SectorCorrelationShield()
