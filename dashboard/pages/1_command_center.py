import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
import streamlit as st
import pandas as pd
from sqlalchemy import create_engine
from config.settings import settings
import time
from dashboard.theme import apply_premium_theme, metric_card

st.set_page_config(page_title="ProfitMax — Command Center", layout="wide")
apply_premium_theme()

engine = create_engine(settings.DB_URL)
 
# ── TOP BAR
c1,c2,c3,c4 = st.columns(4)
try:
    daily = pd.read_sql("SELECT * FROM trades WHERE date(timestamp)=date('now') AND status='CLOSED'", engine)
    open_ = pd.read_sql("SELECT * FROM trades WHERE status='OPEN'", engine)
    daily_pnl = daily["pnl"].sum()
    
    pnl_color = "#3fb950" if daily_pnl >= 0 else "#f85149"
    c1.markdown(metric_card("Today P&L", f"₹{daily_pnl:,.0f}", pnl_color), unsafe_allow_html=True)
    c2.markdown(metric_card("Trades Today", len(daily), "#58a6ff"), unsafe_allow_html=True)
    c3.markdown(metric_card("Open Positions", len(open_), "#d2a8ff"), unsafe_allow_html=True)
    
    win_rate = f'{(daily["pnl"]>0).mean()*100:.0f}%' if len(daily) else '0%'
    wr_color = "#3fb950" if len(daily) and (daily["pnl"]>0).mean() >= 0.5 else "#f85149"
    c4.markdown(metric_card("Win Rate Today", win_rate, wr_color), unsafe_allow_html=True)
except Exception as e:
    st.error(f"Failed to load metrics: {e}")
 
st.divider()
 
# ── SIGNAL FEED + OPEN POSITIONS
left, right = st.columns([3,2])
 
with left:
    st.subheader('📡 Signal Feed — Last 24h')
    try:
        signals = pd.read_sql("SELECT * FROM trades ORDER BY timestamp DESC LIMIT 50", engine)
        if len(signals):
            signals['ml_score'] = signals['ml_score'].round(2)
            st.dataframe(signals[['timestamp','symbol','action','strategy',
                                   'fill_price','stop_loss','target','ml_score','pnl']],
                         use_container_width=True)
        else:
            st.info('No signals yet today')
    except Exception as e:
        st.error(f'Error: {e}')
 
with right:
    st.subheader('📊 Open Positions')
    try:
        open_pos = pd.read_sql("SELECT * FROM trades WHERE status='OPEN'", engine)
        if len(open_pos):
            st.dataframe(open_pos[['symbol','action','strategy','fill_price','stop_loss','target','qty']],
                         use_container_width=True)
        else:
            st.success('No open positions')
    except Exception as e:
        st.error(f'{e}')
