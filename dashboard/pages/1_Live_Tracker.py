import streamlit as st
import pandas as pd

st.set_page_config(page_title="Live Tracker | ProfitMax v4", layout="wide")

st.title("🎯 Live Position Tracker")
st.markdown("Current open positions and their Trailing Stop status.")

# Mock data for dashboard
data = {
    "Symbol": ["INFY", "TCS", "NIFTY_IRON_CONDOR"],
    "Strategy": ["SupertrendPullback", "BBSqueezeV2", "WeeklyIronCondor"],
    "Entry": [1420.50, 3850.00, 105.00],
    "LTP": [1450.20, 3840.10, 95.00],
    "Stop Loss": [1420.50, 3800.00, 210.00],
    "Phase": ["Breakeven", "Initial", "Initial"],
    "P&L (₹)": [3564.00, -1188.00, 500.00]
}
df = pd.DataFrame(data)

def color_pnl(val):
    color = '#2ed573' if val > 0 else '#ff4757'
    return f'color: {color}; font-weight: bold'

st.dataframe(df.style.map(color_pnl, subset=['P&L (₹)']), use_container_width=True)

st.subheader("Circuit Breaker Status")
col1, col2 = st.columns(2)
col1.progress(0.15, text="Daily Loss Limit (15% consumed of 2.0%)")
col2.progress(0.05, text="Weekly Loss Limit (5% consumed of 4.5%)")
