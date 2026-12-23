import streamlit as st

st.set_page_config(page_title="System Logs | ProfitMax v4", layout="wide")

st.title("📜 Live System Logs")

# Mock logs for demonstration
logs = """
2026-05-04 09:15:00.000 | INFO | STARTUP: ProfitMax v4 Engine Online
2026-05-04 09:15:02.141 | INFO | DATA: Downloaded latest NSE Delivery file
2026-05-04 09:15:03.455 | INFO | ML: Feature engineering completed
2026-05-04 09:16:11.233 | INFO | SIGNAL: SupertrendPullback on INFY - ML Score 0.72
2026-05-04 09:16:12.800 | INFO | ORDER: Placed BUY limit for 120 INFY at 1420.50
2026-05-04 09:16:15.912 | INFO | BROKER: Order 2394821 filled
2026-05-04 12:30:00.000 | INFO | RISK: Trailing stop moved to breakeven for INFY
2026-05-04 14:15:22.000 | WARNING | MARKET: Nifty dropped 1.2%. VIX rising to 16.5.
2026-05-04 15:30:00.000 | INFO | ENGINE: Trading session closed. 1 position open.
"""

st.code(logs, language="log")

st.button("Refresh Logs")
st.button("Clear Logs", type="secondary")
