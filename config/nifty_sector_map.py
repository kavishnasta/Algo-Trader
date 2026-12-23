"""
ProfitMax v3 — Nifty 50 Sector Map
Used for sector-neutral position caps in Monthly Momentum and correlation checks.
"""

SECTOR_MAP = {
    "HDFCBANK.NS": "banking", "ICICIBANK.NS": "banking",
    "KOTAKBANK.NS": "banking", "AXISBANK.NS": "banking",
    "SBIN.NS": "banking", "INDUSINDBK.NS": "banking",
    "TCS.NS": "it", "INFY.NS": "it", "WIPRO.NS": "it",
    "HCLTECH.NS": "it", "TECHM.NS": "it",
    "RELIANCE.NS": "energy", "ONGC.NS": "energy", "NTPC.NS": "energy",
    "POWERGRID.NS": "energy", "BPCL.NS": "energy",
    "HINDUNILVR.NS": "fmcg", "ITC.NS": "fmcg", "NESTLEIND.NS": "fmcg",
    "BRITANNIA.NS": "fmcg",
    "MARUTI.NS": "auto", "TATAMOTORS.NS": "auto", "M&M.NS": "auto",
    "BAJAJ-AUTO.NS": "auto", "HEROMOTOCO.NS": "auto",
    "SUNPHARMA.NS": "pharma", "DRREDDY.NS": "pharma",
    "CIPLA.NS": "pharma", "DIVISLAB.NS": "pharma",
    "LT.NS": "infra", "ULTRACEMCO.NS": "infra", "GRASIM.NS": "infra",
    "BAJFINANCE.NS": "finance", "BAJAJFINSV.NS": "finance",
    "HDFCLIFE.NS": "insurance", "SBILIFE.NS": "insurance",
    "ASIANPAINT.NS": "consumer", "TITAN.NS": "consumer",
    "JSWSTEEL.NS": "metals", "TATASTEEL.NS": "metals",
    "ADANIENT.NS": "conglomerate", "ADANIPORTS.NS": "infra",
    "APOLLOHOSP.NS": "healthcare", "BHARTIARTL.NS": "telecom",
    "COALINDIA.NS": "mining", "EICHERMOT.NS": "auto",
    "HINDALCO.NS": "metals", "SHRIRAMFIN.NS": "finance",
    "TATACONSUM.NS": "fmcg", "LTIM.NS": "it",
}

def get_sector(symbol: str) -> str:
    """Returns sector for a symbol. Defaults to 'other'."""
    return SECTOR_MAP.get(symbol, SECTOR_MAP.get(symbol.replace('.NS','') + '.NS', 'other'))
