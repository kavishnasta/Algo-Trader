"""
ProfitMax — Earnings Calendar
Tracks historical and upcoming quarterly result dates for Nifty 50 stocks.
Used to filter out trades right before high-volatility earnings announcements.
"""
from datetime import datetime, date
from loguru import logger

EARNINGS_CALENDAR = {
    "RELIANCE.NS": ["2025-01-20", "2025-04-18", "2025-07-21", "2025-10-20"],
    "HDFCBANK.NS": ["2025-01-16", "2025-04-15", "2025-07-17", "2025-10-16"],
    "TCS.NS": ["2025-01-10", "2025-04-12", "2025-07-11", "2025-10-10"],
    "INFY.NS": ["2025-01-12", "2025-04-13", "2025-07-18", "2025-10-12"],
    "ICICIBANK.NS": ["2025-01-25", "2025-04-26", "2025-07-26", "2025-10-25"],
    "HINDUNILVR.NS": ["2025-01-19", "2025-04-24", "2025-07-20", "2025-10-19"],
    "KOTAKBANK.NS": ["2025-01-22", "2025-04-28", "2025-07-22", "2025-10-22"],
    "AXISBANK.NS": ["2025-01-24", "2025-04-25", "2025-07-25", "2025-10-24"],
    "LT.NS": ["2025-01-30", "2025-05-08", "2025-07-25", "2025-10-30"],
    "BAJFINANCE.NS": ["2025-01-29", "2025-04-25", "2025-07-26", "2025-10-26"],
    "WIPRO.NS": ["2025-01-12", "2025-04-19", "2025-07-13", "2025-10-18"],
    "HCLTECH.NS": ["2025-01-12", "2025-04-26", "2025-07-12", "2025-10-12"],
    "SBIN.NS": ["2025-02-03", "2025-05-09", "2025-08-04", "2025-11-04"],
    "ASIANPAINT.NS": ["2025-01-17", "2025-05-09", "2025-07-25", "2025-10-26"],
    "MARUTI.NS": ["2025-01-31", "2025-04-26", "2025-07-31", "2025-10-27"],
    "NTPC.NS": ["2025-01-29", "2025-05-24", "2025-07-29", "2025-10-28"],
    "POWERGRID.NS": ["2025-02-07", "2025-05-22", "2025-07-26", "2025-11-07"],
    "ONGC.NS": ["2025-02-10", "2025-05-20", "2025-08-11", "2025-11-10"],
    "TITAN.NS": ["2025-01-31", "2025-05-03", "2025-08-02", "2025-11-03"],
    "SUNPHARMA.NS": ["2025-01-31", "2025-05-22", "2025-08-01", "2025-11-01"],
}

def get_days_to_next_earnings(symbol: str) -> int:
    """Returns number of days to next upcoming earnings."""
    if symbol not in EARNINGS_CALENDAR:
        return 90  # Default to 90 days if unknown
        
    dates = [datetime.strptime(d, "%Y-%m-%d").date() for d in EARNINGS_CALENDAR[symbol]]
    today = date.today()
    
    future_dates = [d for d in dates if d >= today]
    if not future_dates:
        return 90
        
    next_date = min(future_dates)
    return (next_date - today).days

def is_near_earnings(symbol: str, days_buffer: int = 3) -> bool:
    """Returns True if today is within days_buffer of any earnings date."""
    days_to_next = get_days_to_next_earnings(symbol)
    return days_to_next <= days_buffer
