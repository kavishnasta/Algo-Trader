"""
ProfitMax — NSE Live Data Fetcher
Fetches Delivery %, Put-Call Ratio (PCR), and FII/DII flow from NSE.
"""
import pandas as pd
import requests
import json
import time
import os
from datetime import datetime
from loguru import logger

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br",
}

CACHE_DIR = os.path.join(os.path.dirname(__file__), "cache")
os.makedirs(CACHE_DIR, exist_ok=True)

def _get_session():
    session = requests.Session()
    session.headers.update(HEADERS)
    try:
        session.get("https://www.nseindia.com", timeout=10)
    except Exception as e:
        logger.exception(f"Failed to get NSE cookies: {e}")
    return session

def get_delivery_pct(symbol: str, from_date: str, to_date: str) -> pd.DataFrame:
    sym = symbol.replace(".NS", "")
    cache_file = os.path.join(CACHE_DIR, f"delivery_{sym}_{to_date}.json")
    if os.path.exists(cache_file):
        try:
            return pd.read_json(cache_file)
        except:
            pass

    session = _get_session()
    url = f"https://www.nseindia.com/api/historical/securityArchives?from={from_date}&to={to_date}&symbol={sym}&dataType=priceVolumeDeliverable&series=EQ"
    
    for _ in range(3):
        try:
            res = session.get(url, timeout=10)
            if res.status_code == 200:
                data = res.json()
                if "data" in data:
                    df = pd.DataFrame(data["data"])
                    if not df.empty and "COP_DELIV_QTY" in df.columns and "COP_TOTTRDQTY" in df.columns:
                        df["delivery_pct"] = pd.to_numeric(df["COP_DELIV_QTY"]) / pd.to_numeric(df["COP_TOTTRDQTY"])
                    df.to_json(cache_file)
                    return df
            time.sleep(1)
        except Exception as e:
            logger.warning(f"NSE Delivery fetch failed for {sym}: {e}")
            time.sleep(2)
    return pd.DataFrame()

def get_pcr_nifty() -> float:
    cache_file = os.path.join(CACHE_DIR, "pcr_nifty.json")
    if os.path.exists(cache_file):
        mtime = os.path.getmtime(cache_file)
        if time.time() - mtime < 900:  # 15 min cache
            with open(cache_file, "r") as f:
                return json.load(f).get("pcr", 1.0)

    session = _get_session()
    url = "https://www.nseindia.com/api/option-chain-indices?symbol=NIFTY"
    for _ in range(3):
        try:
            res = session.get(url, timeout=10)
            if res.status_code == 200:
                data = res.json()
                tot_ce = data["records"]["totalCE"]["openInterest"]
                tot_pe = data["records"]["totalPE"]["openInterest"]
                pcr = round(tot_pe / tot_ce, 2) if tot_ce > 0 else 1.0
                with open(cache_file, "w") as f:
                    json.dump({"pcr": pcr, "time": time.time()}, f)
                return pcr
            time.sleep(1)
        except Exception as e:
            logger.warning(f"NSE PCR fetch failed: {e}")
            time.sleep(2)
    return 1.0

def get_fii_dii_flow() -> dict:
    cache_file = os.path.join(CACHE_DIR, "fii_flow_today.json")
    today_str = datetime.now().strftime("%Y-%m-%d")
    if os.path.exists(cache_file):
        with open(cache_file, "r") as f:
            data = json.load(f)
            if data.get("date") == today_str:
                return data

    session = _get_session()
    url = "https://www.nseindia.com/api/fiidiiTradeReact"
    for _ in range(3):
        try:
            res = session.get(url, timeout=10)
            if res.status_code == 200:
                data = res.json()
                fii_net = 0
                dii_net = 0
                for item in data:
                    if item.get("category") == "FII/FPI *":
                        fii_net = float(item.get("buyValue", 0)) - float(item.get("sellValue", 0))
                    elif item.get("category") == "DII **":
                        dii_net = float(item.get("buyValue", 0)) - float(item.get("sellValue", 0))
                res_dict = {
                    "fii_net": fii_net,
                    "dii_net": dii_net,
                    "fii_buying": fii_net > 0,
                    "date": today_str
                }
                with open(cache_file, "w") as f:
                    json.dump(res_dict, f)
                return res_dict
            time.sleep(1)
        except Exception as e:
            logger.warning(f"NSE FII flow fetch failed: {e}")
            time.sleep(2)
    return {"fii_net": 0, "dii_net": 0, "fii_buying": True, "date": today_str}
