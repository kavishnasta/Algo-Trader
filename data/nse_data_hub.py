"""
ProfitMax v4 — NSE Data Hub
Fetches Delivery Volume, PCR, and FII/DII flow from NSE.
"""
import os
import io
import json
import requests
import pandas as pd
from datetime import datetime, timedelta
from loguru import logger
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

CACHE_DIR = os.path.join(os.path.dirname(__file__), "cache")
os.makedirs(CACHE_DIR, exist_ok=True)

try:
    from config.nifty_sector_map import QUALITY_STOCKS
except ImportError:
    QUALITY_STOCKS = ["RELIANCE.NS"]


def load_json(path):
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return None

def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

def cache_valid(path, hours=0, minutes=0):
    if not os.path.exists(path):
        return False
    mtime = os.path.getmtime(path)
    ttl = hours * 3600 + minutes * 60
    return (datetime.now().timestamp() - mtime) < ttl

def get_nse_session():
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
    })
    try:
        session.get("https://www.nseindia.com", timeout=10, verify=False)
    except:
        pass
    return session

def get_all_delivery_pct(date_str: str = None) -> dict:
    if date_str is None:
        # NSE typically updates EOD by 7 PM, if it's weekend, look back further. We'll use latest valid weekday.
        dt = datetime.now()
        if dt.hour < 18:
            dt = dt - timedelta(days=1)
        if dt.weekday() == 5:
            dt = dt - timedelta(days=1)
        elif dt.weekday() == 6:
            dt = dt - timedelta(days=2)
        date_str = dt.strftime("%d%m%Y")

    cache_file = os.path.join(CACHE_DIR, f"delivery_{date_str}.json")
    if os.path.exists(cache_file):
        return load_json(cache_file)

    url = f"https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{date_str}.csv"
    
    session = get_nse_session()
    try:
        r = session.get(url, timeout=15, verify=False)
        if r.status_code != 200:
            logger.warning(f"Failed to fetch delivery data for {date_str}, status {r.status_code}")
            return {}
        
        df = pd.read_csv(io.StringIO(r.text))
        df.columns = df.columns.str.strip()
        
        result = {}
        for _, row in df.iterrows():
            sym = str(row['SYMBOL']).strip() + ".NS"
            if sym in QUALITY_STOCKS:
                total = float(row.get('TTL_TRD_QNTY', 0))
                deliv = float(row.get('DELIV_QTY', 0))
                if total > 0:
                    result[sym] = round(deliv / total, 3)
                    
        save_json(cache_file, result)
        return result
    except Exception as e:
        logger.error(f"Error fetching delivery pct: {e}")
        return {}

def get_pcr_nifty() -> dict:
    cache_file = os.path.join(CACHE_DIR, "pcr_current.json")
    if cache_valid(cache_file, minutes=15):
        return load_json(cache_file)

    url = "https://www.nseindia.com/api/option-chain-indices?symbol=NIFTY"
    try:
        session = get_nse_session()
        r = session.get(url, timeout=10, verify=False)
        if r.status_code != 200:
            return {"pcr": 1.0, "sentiment": "neutral", "timestamp": datetime.now().isoformat()}
            
        data = r.json()
        total_pe_oi = sum(
            item['PE']['openInterest']
            for item in data['records']['data'] if 'PE' in item
        )
        total_ce_oi = sum(
            item['CE']['openInterest']
            for item in data['records']['data'] if 'CE' in item
        )

        pcr = round(total_pe_oi / total_ce_oi, 2) if total_ce_oi else 1.0
        sentiment = ("bearish_extreme" if pcr < 0.70 else
                     "bullish_extreme" if pcr > 1.30 else "neutral")

        result = {"pcr": pcr, "sentiment": sentiment,
                  "timestamp": datetime.now().isoformat()}
        save_json(cache_file, result)
        return result
    except Exception as e:
        logger.error(f"Error fetching PCR: {e}")
        return {"pcr": 1.0, "sentiment": "neutral", "timestamp": datetime.now().isoformat()}

def get_fii_flow() -> dict:
    cache_file = os.path.join(CACHE_DIR, "fii_flow_today.json")
    if cache_valid(cache_file, hours=12):
        return load_json(cache_file)

    url = "https://www.nseindia.com/api/fiidiiTradeReact"
    try:
        session = get_nse_session()
        r = session.get(url, timeout=10, verify=False)
        if r.status_code != 200:
            return _fii_fallback()
            
        data = r.json()
        history = []
        for row in data[:5]:
            history.append({
                "date": row.get("date",""),
                "fii_net": float(row.get("fiiNetTradedValue", 0)),
                "dii_net": float(row.get("diiNetTradedValue", 0)),
            })

        last3 = [h["fii_net"] for h in history[:3]]
        buys  = sum(1 for v in last3 if v > 0)
        trend = ("buying" if buys >= 2 else
                 "selling" if buys <= 1 else "neutral")

        result = {
            "fii_today": history[0]["fii_net"] if history else 0,
            "fii_buying": history[0]["fii_net"] > 0 if history else True,
            "fii_3day_trend": trend,
            "last_3_days": last3,
            "history": history,
            "timestamp": datetime.now().isoformat(),
        }
        save_json(cache_file, result)
        return result
    except Exception as e:
        logger.error(f"Error fetching FII flow: {e}")
        return _fii_fallback()

def _fii_fallback():
    return {
        "fii_today": 0,
        "fii_buying": True,
        "fii_3day_trend": "neutral",
        "last_3_days": [0, 0, 0],
        "history": [],
        "timestamp": datetime.now().isoformat(),
    }

if __name__ == "__main__":
    print("Testing NSE Data Hub...")
    deliv = get_all_delivery_pct()
    print("Delivery % (first 5):", list(deliv.items())[:5])
    print("PCR:", get_pcr_nifty())
    print("FII Flow:", get_fii_flow())
