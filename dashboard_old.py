import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import os
import glob

st.set_page_config(page_title="ProfitMax Research Dashboard", layout="wide", page_icon="📈")

# Custom CSS for premium dark theme look
st.markdown("""
<style>
    .metric-card {
        background-color: #1a1a2e;
        border-left: 4px solid #00d4ff;
        padding: 15px;
        border-radius: 5px;
        box-shadow: 0 4px 6px rgba(0, 0, 0, 0.3);
    }
    .metric-value {
        font-size: 24px;
        font-weight: bold;
        color: #e0e0e0;
    }
    .metric-label {
        font-size: 14px;
        color: #888;
        text-transform: uppercase;
    }
    .st-emotion-cache-1y4p8pa {
        padding-top: 2rem;
    }
    h1, h2, h3 {
        color: #00d4ff;
    }
</style>
""", unsafe_allow_html=True)

st.title("📈 ProfitMax Research Dashboard")
st.markdown("Monitor and analyze 10-year automated trading research results.")

@st.cache_data
def load_latest_data():
    report_dir = "report/output"
    if not os.path.exists(report_dir):
        return None, None
    
    # Find the latest report directory
    subdirs = glob.glob(os.path.join(report_dir, "report_*"))
    if not subdirs:
        return None, None
    
    latest_dir = max(subdirs, key=os.path.getmtime)
    
    trades_path = os.path.join(latest_dir, "all_trades.csv")
    ranking_path = os.path.join(latest_dir, "master_ranking.csv")
    
    trades_df = pd.DataFrame()
    ranking_df = pd.DataFrame()
    
    if os.path.exists(trades_path):
        trades_df = pd.read_csv(trades_path)
        if 'Entry Time' in trades_df.columns:
            trades_df['Entry Time'] = pd.to_datetime(trades_df['Entry Time'])
        if 'Exit Time' in trades_df.columns:
            trades_df['Exit Time'] = pd.to_datetime(trades_df['Exit Time'])
            
    if os.path.exists(ranking_path):
        ranking_df = pd.read_csv(ranking_path)
        
    return trades_df, ranking_df

trades_df, ranking_df = load_latest_data()

if trades_df is None or trades_df.empty:
    st.warning("No trading data found. Please run the research pipeline first.")
    st.stop()

# ─── Sidebar Filters ──────────────────────────────────────
st.sidebar.header("⚙️ Filters")

all_strategies = ["All"] + list(trades_df['Strategy'].unique())
selected_strategy = st.sidebar.selectbox("Select Strategy", all_strategies)

all_symbols = ["All"] + list(trades_df['Symbol'].unique())
selected_symbol = st.sidebar.selectbox("Select Symbol", all_symbols)

min_date = trades_df['Entry Time'].min()
max_date = trades_df['Entry Time'].max()
date_range = st.sidebar.date_input("Select Date Range", [min_date, max_date], min_value=min_date, max_value=max_date)

# Apply filters
filtered_trades = trades_df.copy()

if selected_strategy != "All":
    filtered_trades = filtered_trades[filtered_trades['Strategy'] == selected_strategy]

if selected_symbol != "All":
    filtered_trades = filtered_trades[filtered_trades['Symbol'] == selected_symbol]

if len(date_range) == 2:
    start_date, end_date = date_range
    start_date = pd.to_datetime(start_date)
    end_date = pd.to_datetime(end_date)
    filtered_trades = filtered_trades[(filtered_trades['Entry Time'] >= start_date) & (filtered_trades['Entry Time'] <= end_date)]

# ─── KPIs ─────────────────────────────────────────────────
total_trades = len(filtered_trades)
winning_trades = len(filtered_trades[filtered_trades['PnL'] > 0])
win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0
total_pnl = filtered_trades['PnL'].sum()
avg_pnl = filtered_trades['PnL'].mean() if total_trades > 0 else 0
total_fees = filtered_trades['Fees'].sum()

st.header("📊 Performance Overview")
col1, col2, col3, col4 = st.columns(4)

with col1:
    st.markdown(f'<div class="metric-card"><div class="metric-label">Total Trades</div><div class="metric-value">{total_trades}</div></div>', unsafe_allow_html=True)
with col2:
    color = "#2ed573" if win_rate >= 40 else "#ff4757"
    st.markdown(f'<div class="metric-card"><div class="metric-label">Win Rate</div><div class="metric-value" style="color:{color}">{win_rate:.1f}%</div></div>', unsafe_allow_html=True)
with col3:
    color = "#2ed573" if total_pnl > 0 else "#ff4757"
    st.markdown(f'<div class="metric-card"><div class="metric-label">Total Net PnL (₹)</div><div class="metric-value" style="color:{color}">{total_pnl:,.2f}</div></div>', unsafe_allow_html=True)
with col4:
    color = "#2ed573" if avg_pnl > 0 else "#ff4757"
    st.markdown(f'<div class="metric-card"><div class="metric-label">Average PnL per Trade (₹)</div><div class="metric-value" style="color:{color}">{avg_pnl:,.2f}</div></div>', unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)

# ─── Cumulative PnL Chart ────────────────────────────────
st.subheader("📈 Cumulative PnL Over Time")
if not filtered_trades.empty:
    chart_data = filtered_trades.sort_values('Exit Time').copy()
    chart_data['Cumulative PnL'] = chart_data['PnL'].cumsum()
    
    fig = px.area(chart_data, x='Exit Time', y='Cumulative PnL', 
                  title=f"Cumulative PnL for {selected_strategy if selected_strategy != 'All' else 'All Strategies'}",
                  color_discrete_sequence=['#00d4ff'])
    fig.update_layout(
        plot_bgcolor='rgba(0,0,0,0)',
        paper_bgcolor='rgba(0,0,0,0)',
        font_color='#e0e0e0',
        xaxis_title="Date",
        yaxis_title="Cumulative Profit/Loss (₹)",
        hovermode="x unified"
    )
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("No trades match the selected filters.")

# ─── Strategy Ranking ────────────────────────────────────
if not ranking_df.empty and selected_strategy == "All":
    st.markdown("---")
    st.subheader("🏆 Master Strategy Ranking")
    
    # Format the ranking DataFrame for better display
    display_ranking = ranking_df.copy()
    if 'Score' in display_ranking.columns:
        display_ranking['Score'] = display_ranking['Score'].round(4)
    if 'Verdict' in display_ranking.columns:
        def color_verdict(val):
            color = '#2ed573' if val == 'KEEP' else '#ff4757'
            return f'color: {color}; font-weight: bold'
        
        st.dataframe(display_ranking.style.map(color_verdict, subset=['Verdict']), use_container_width=True, hide_index=True)

# ─── Trade Ledger ────────────────────────────────────────
st.markdown("---")
st.subheader("📝 Trade Ledger")
if not filtered_trades.empty:
    # Format PnL columns
    display_trades = filtered_trades.sort_values('Entry Time', ascending=False).copy()
    
    # Apply coloring to PnL
    def color_pnl(val):
        try:
            if float(val) > 0:
                return 'color: #2ed573'
            elif float(val) < 0:
                return 'color: #ff4757'
            return ''
        except:
            return ''

    st.dataframe(
        display_trades.style.map(color_pnl, subset=['PnL', 'PnL %']),
        use_container_width=True,
        hide_index=True
    )
    
    # Provide a CSV download button
    csv = display_trades.to_csv(index=False).encode('utf-8')
    st.download_button(
        label="Download Filtered Trades as CSV",
        data=csv,
        file_name='filtered_trades.csv',
        mime='text/csv',
    )
else:
    st.info("No trades to display.")
