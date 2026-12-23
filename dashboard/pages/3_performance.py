import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from sqlalchemy import create_engine
from config.settings import settings
from dashboard.theme import apply_premium_theme, metric_card
 
st.set_page_config(page_title="Performance Analytics", layout="wide")
apply_premium_theme()
st.title("📈 Performance Analytics")
 
engine = create_engine(settings.DB_URL)
 
@st.cache_data(ttl=300)
def load_trades():
    return pd.read_sql("SELECT * FROM trades WHERE status='CLOSED' AND pnl IS NOT NULL", engine)
 
df = load_trades()
 
if len(df) == 0:
    st.warning('No closed trades yet. Paper trading must run first.')
    st.stop()
 
df['timestamp'] = pd.to_datetime(df['timestamp'])
df = df.sort_values('timestamp')
df['cumulative_pnl'] = df['pnl'].cumsum()
df['peak'] = df['cumulative_pnl'].cummax()
df['drawdown'] = df['cumulative_pnl'] - df['peak']
df['drawdown_pct'] = df['drawdown'] / (settings.CAPITAL + df['peak']) * 100
 
# ── METRICS ROW
total_pnl   = df['pnl'].sum()
win_rate    = (df['pnl']>0).mean()*100
avg_win     = df[df['pnl']>0]['pnl'].mean() if (df['pnl']>0).any() else 0
avg_loss    = df[df['pnl']<0]['pnl'].mean() if (df['pnl']<0).any() else 0
max_dd      = df['drawdown_pct'].min()
returns     = df.set_index('timestamp')['pnl'].resample('D').sum()
sharpe      = (returns.mean()/returns.std()*np.sqrt(252)) if returns.std()>0 else 0
 
m1,m2,m3,m4,m5,m6 = st.columns(6)
pnl_color = "#3fb950" if total_pnl >= 0 else "#f85149"
wr_color = "#3fb950" if win_rate >= 50 else "#f85149"

m1.markdown(metric_card("Total P&L", f"₹{total_pnl:,.0f}", pnl_color), unsafe_allow_html=True)
m2.markdown(metric_card("Win Rate", f"{win_rate:.1f}%", wr_color), unsafe_allow_html=True)
m3.markdown(metric_card("Sharpe Ratio", f"{sharpe:.2f}", "#58a6ff" if sharpe > 1 else "#d2a8ff"), unsafe_allow_html=True)
m4.markdown(metric_card("Max Drawdown", f"{max_dd:.1f}%", "#f85149"), unsafe_allow_html=True)
m5.markdown(metric_card("Avg Win", f"₹{avg_win:,.0f}", "#3fb950"), unsafe_allow_html=True)
m6.markdown(metric_card("Avg Loss", f"₹{avg_loss:,.0f}", "#f85149"), unsafe_allow_html=True)
 
st.divider()
 
# ── EQUITY CURVE + DRAWDOWN
st.subheader('Equity Curve & Drawdown')

fig = go.Figure()
# Equity Curve
fig.add_trace(go.Scatter(
    x=df['timestamp'], y=df['cumulative_pnl'],
    name='Cumulative P&L',
    fill='tozeroy',
    line=dict(color='#58a6ff', width=3),
    fillcolor='rgba(88, 166, 255, 0.1)'
))
# Drawdown
fig.add_trace(go.Scatter(
    x=df['timestamp'], y=df['drawdown'],
    name='Drawdown (₹)',
    line=dict(color='#f85149', width=2, dash='dot')
))

fig.update_layout(
    plot_bgcolor='rgba(0,0,0,0)',
    paper_bgcolor='rgba(0,0,0,0)',
    font=dict(color='#c9d1d9'),
    xaxis=dict(showgrid=True, gridcolor='#30363d', gridwidth=1),
    yaxis=dict(showgrid=True, gridcolor='#30363d', gridwidth=1, tickprefix='₹'),
    hovermode='x unified',
    margin=dict(l=40, r=40, t=40, b=40)
)
st.plotly_chart(fig, use_container_width=True)
 
# ── PER STRATEGY BREAKDOWN
c1, c2 = st.columns([2, 1])

with c1:
    st.subheader('Per-Strategy Breakdown')
    strat_df = df.groupby('strategy').agg(
        trades=('pnl','count'),
        total_pnl=('pnl','sum'),
        win_rate=('pnl', lambda x: (x>0).mean()*100),
        avg_pnl=('pnl','mean'),
        best=('pnl','max'),
        worst=('pnl','min')
    ).round(2).sort_values('total_pnl', ascending=False)
    
    # Styled dataframe
    st.dataframe(strat_df.style.background_gradient(cmap='RdYlGn', subset=['total_pnl', 'win_rate']), use_container_width=True)
 
with c2:
    st.subheader('Monthly Returns')
    df['month'] = df['timestamp'].dt.to_period('M').astype(str)
    monthly = df.groupby('month')['pnl'].sum().reset_index()
    monthly['color'] = monthly['pnl'].apply(lambda x: '🟢' if x>0 else '🔴')
    st.dataframe(monthly, use_container_width=True)
