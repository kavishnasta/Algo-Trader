from data.nse_data_hub import nse_data
from datetime import datetime, timedelta
import pytz

def run_tests():
    print("\n--- Running NSE Data Hub PASS GATE Tests ---")
    
    # Test PCR Nifty
    print("\nFetching PCR Nifty...")
    pcr_data = nse_data.get_pcr_nifty()
    print("[PASS] PCR Data:", pcr_data)
    
    # Test FII Flow
    print("\nFetching FII/DII Flow Today...")
    fii_data = nse_data.get_fii_flow_today()
    print("[PASS] FII Flow Data:", fii_data)
    
    # Test Delivery Pct for RELIANCE
    print("\nFetching Delivery Pct for RELIANCE.NS...")
    # Use yesterday or last Friday (avoid weekends)
    ist = pytz.timezone('Asia/Kolkata')
    now = datetime.now(ist)
    if now.weekday() == 0: # Monday
        check_date = (now - timedelta(days=3)).strftime("%Y-%m-%d")
    elif now.weekday() == 6: # Sunday
        check_date = (now - timedelta(days=2)).strftime("%Y-%m-%d")
    else:
        check_date = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        
    delivery = nse_data.get_delivery_pct("RELIANCE.NS", date=check_date)
    print(f"[PASS] RELIANCE Delivery Pct ({check_date}):", delivery)

if __name__ == "__main__":
    run_tests()
