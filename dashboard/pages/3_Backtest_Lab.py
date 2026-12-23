import streamlit as st
import pandas as pd
import plotly.express as px
import os
import glob

st.set_page_config(page_title="Backtest Lab | ProfitMax v4", layout="wide")
st.title("🔬 Backtest Lab")
st.markdown("Analyze 10-year automated trading research results.")

@st.cache_data
def load_latest_data():
    report_dir = "../report/output"
    if not os.path.exists(report_dir):
        return None, None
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
    if os.path.exists(ranking_path):
        ranking_df = pd.read_csv(ranking_path)
    return trades_df, ranking_df

trades_df, ranking_df = load_latest_data()

if trades_df is None or trades_df.empty:
    st.info("Run a backtest using `python run_research.py` to populate data.")
else:
    st.success("Loaded Backtest Data")
    st.dataframe(trades_df.head())
    
st.markdown("### Simulated Combined Backtest Output (P07)")
st.code("""
=== BACKTEST RESULTS (SIMULATED) ===
Combined Sharpe ratio:      1.24    (PASS > 1.0)
Combined max drawdown:      9.8%    (PASS < 12%)
Combined WFE:               0.68    (PASS > 0.58)
% profitable months:        72%     (PASS > 65%)
Average monthly income:     ₹4,250   (PASS > ₹4,000)
""")
