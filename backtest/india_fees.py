"""
ProfitMax Research — India Fee Model (Zerodha exact cost model)
4-segment fee structure for Indian equity markets.
"""


def calculate_total_fees(entry_price: float, exit_price: float, qty: int, segment: str = "intraday") -> float:
    """
    Calculates total transaction cost for a round-trip trade on Zerodha.

    Segments:
        intraday   — 0.03% brokerage (max ₹20/order) + STT + charges
        delivery   — zero brokerage + STT 0.1% + charges
        futures    — 0.03% or ₹20/order + STT 0.02%
        options    — flat ₹20/order + STT 0.1% on sell

    Returns total fees in INR.
    """
    buy_value = entry_price * qty
    sell_value = exit_price * qty
    turnover = buy_value + sell_value

    if segment == "intraday":
        # Brokerage: 0.03% or ₹20/order, whichever is lower
        brokerage = min(buy_value * 0.0003, 20) + min(sell_value * 0.0003, 20)
        # STT: 0.025% on sell side
        stt = sell_value * 0.00025
        # Exchange charges: NSE 0.00345%
        exchange = turnover * 0.0000345
        # SEBI charges: 0.0001%
        sebi = turnover * 0.000001
        # Stamp duty: 0.003% on buy
        stamp = buy_value * 0.00003
        # GST: 18% on (brokerage + exchange + SEBI)
        gst = (brokerage + exchange + sebi) * 0.18

    elif segment == "delivery":
        brokerage = 0  # Zero brokerage
        stt = turnover * 0.001  # 0.1% both sides
        exchange = turnover * 0.0000345
        sebi = turnover * 0.000001
        stamp = buy_value * 0.00015
        gst = (brokerage + exchange + sebi) * 0.18

    elif segment == "futures":
        brokerage = min(buy_value * 0.0003, 20) + min(sell_value * 0.0003, 20)
        stt = sell_value * 0.0002  # 0.02% sell side
        exchange = turnover * 0.0000019
        sebi = turnover * 0.000001
        stamp = buy_value * 0.00002
        gst = (brokerage + exchange + sebi) * 0.18

    elif segment == "options":
        brokerage = 40  # ₹20 per order × 2
        stt = sell_value * 0.001  # 0.1% sell side (on premium)
        exchange = turnover * 0.0005
        sebi = turnover * 0.000001
        stamp = buy_value * 0.00003
        gst = (brokerage + exchange + sebi) * 0.18

    else:
        return turnover * 0.001  # fallback 0.1%

    total = brokerage + stt + exchange + sebi + stamp + gst
    return round(total, 2)


def get_fee_pct(segment: str = "intraday") -> float:
    """Returns approximate fee as a percentage for quick estimates."""
    fee_map = {
        "intraday": 0.000225,   # ~0.0225%
        "delivery": 0.00111,    # ~0.111%
        "futures": 0.00015,     # ~0.015%
        "options": 0.0012,      # ~0.12%
    }
    return fee_map.get(segment, 0.001)

def get_slippage(symbol: str, trade_value: float) -> float:
    """Calculates realistic slippage based on symbol liquidity and trade size."""
    large_caps = [
        "RELIANCE", "HDFCBANK", "TCS", "INFY", "ICICIBANK", 
        "HINDUNILVR", "KOTAKBANK", "AXISBANK", "LT", "BAJFINANCE", 
        "WIPRO", "HCLTECH", "SBIN", "ASIANPAINT", "MARUTI", 
        "NTPC", "POWERGRID", "ONGC", "TITAN", "SUNPHARMA"
    ]
    sym = symbol.replace('.NS', '')
    if sym in large_caps:
        if trade_value < 500000:
            return 0.0005
        else:
            return 0.0008
    else:
        return 0.0015

