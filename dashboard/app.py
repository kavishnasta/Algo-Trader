import streamlit as st
import pandas as pd
import time
import os

st.set_page_config(page_title="ProfitMax v4 | Command Center", layout="wide", page_icon="⚡")

st.markdown("""
<style>
    .metric-card {
        background-color: #1a1a2e;
        border-left: 4px solid #00d4ff;
        padding: 15px;
        border-radius: 5px;
        box-shadow: 0 4px 6px rgba(0, 0, 0, 0.3);
    }
    .metric-value { font-size: 24px; font-weight: bold; color: #e0e0e0; }
    .metric-label { font-size: 14px; color: #888; text-transform: uppercase; }
    h1, h2, h3 { color: #00d4ff; }
</style>
""", unsafe_allow_html=True)

st.title("⚡ ProfitMax v4 — Command Center")
st.markdown("Live execution monitoring and high-level system health.")

# Top Metrics
col1, col2, col3, col4 = st.columns(4)

with col1:
    st.markdown('<div class="metric-card"><div class="metric-label">System Status</div><div class="metric-value" style="color:#2ed573">🟢 ONLINE (PAPER)</div></div>', unsafe_allow_html=True)
with col2:
    st.markdown('<div class="metric-card"><div class="metric-label">Today P&L</div><div class="metric-value" style="color:#2ed573">+ ₹1,240.50</div></div>', unsafe_allow_html=True)
with col3:
    st.markdown('<div class="metric-card"><div class="metric-label">Month P&L</div><div class="metric-value" style="color:#2ed573">+ ₹3,450.00</div></div>', unsafe_allow_html=True)
with col4:
    st.markdown('<div class="metric-card"><div class="metric-label">Target Progress</div><div class="metric-value">69% (₹5k Goal)</div></div>', unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)

# Regime Info
st.subheader("🌐 Current Market Regime")
rcol1, rcol2, rcol3, rcol4 = st.columns(4)
rcol1.metric("Nifty Trend", "BULL", delta="Above EMA50/200")
rcol2.metric("India VIX", "14.2", "Normal")
rcol3.metric("FII 3D Trend", "BUYING", "+1.2k Cr")
rcol4.metric("Risk Multiplier", "1.0x", "Max Allocation")

st.markdown("---")

# Recent Alerts
st.subheader("🔔 Recent System Events")
alerts = [
    {"time": "14:15", "type": "TRADE_OPEN", "msg": "BOUGHT 120 INFY (SupertrendPullback) @ ₹1420.50"},
    {"time": "12:30", "type": "TRAILING_STOP", "msg": "Moved INFY Stop to Breakeven (₹1420.50)"},
    {"time": "09:45", "type": "TRADE_CLOSE", "msg": "CLOSED 50 RELIANCE (Target Hit) for +₹850.00"},
    {"time": "09:15", "type": "SYSTEM", "msg": "Morning Data Hub fetch completed."},
]

for a in alerts:
    color = "green" if a["type"] in ["TRADE_OPEN", "TRADE_CLOSE"] else "blue"
    st.markdown(f"**[{a['time']}]** :{color}[{a['type']}] — {a['msg']}")
