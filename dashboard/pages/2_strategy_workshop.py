import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
import streamlit as st
import pandas as pd
import yfinance as yf
import plotly.graph_objects as go
from data.indicator_frame import compute_indicators
from strategies.registry import REGISTRY, load_all_strategies
from config.settings import settings
from dashboard.theme import apply_premium_theme, metric_card
 
st.set_page_config(page_title="Strategy Workshop", layout="wide")
apply_premium_theme()
st.title("🔧 Strategy Workshop")
 
load_all_strategies()
 
tab1, tab2 = st.tabs(['📊 Backtest a Strategy', '🏆 Compare Strategies'])
 
with tab1:
    col1, col2, col3 = st.columns(3)
    strategy_name = col1.selectbox('Strategy', list(REGISTRY.keys()))
    symbol        = col2.text_input('Symbol', 'RELIANCE.NS')
    period        = col3.selectbox('Period', ['1y','2y','3y','5y'])
 
    if st.button('Run Backtest', type='primary'):
        with st.spinner('Running backtest...'):
            df_raw = yf.download(symbol, period=period, interval='1d', auto_adjust=True, progress=False)
            if isinstance(df_raw.columns, pd.MultiIndex):
                df_raw.columns = df_raw.columns.droplevel(1)
            
            df     = compute_indicators(df_raw) if 'symbol' not in compute_indicators.__code__.co_varnames else compute_indicators(df_raw, symbol)
            strat  = REGISTRY[strategy_name]()
            signals, results = [], []
            for i in range(50, len(df)):
                sig = strat.generate_signal(symbol, df.iloc[:i+1])
                if sig:
                    signals.append({'date':df.index[i],'action':sig.action,
                                     'entry':sig.entry,'sl':sig.stop_loss,'target':sig.target,'rr':sig.risk_reward})
            
            st.markdown(metric_card("Total Signals Generated", len(signals), "#58a6ff"), unsafe_allow_html=True)
            
            if signals:
                sig_df = pd.DataFrame(signals)
                st.dataframe(sig_df, use_container_width=True)
                st.info(f'**Average Risk:Reward:** {sig_df["rr"].mean():.2f}', icon="ℹ️")
                
                # Plotly Chart
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=df.index, y=df['Close'], mode='lines', name='Price', line=dict(color='#8b949e', width=1)))
                
                buys = sig_df[sig_df['action'] == 'BUY']
                if not buys.empty:
                    fig.add_trace(go.Scatter(x=buys['date'], y=buys['entry'], mode='markers', name='BUY', marker=dict(color='#3fb950', size=10, symbol='triangle-up')))
                
                sells = sig_df[sig_df['action'] == 'SELL']
                if not sells.empty:
                    fig.add_trace(go.Scatter(x=sells['date'], y=sells['entry'], mode='markers', name='SELL', marker=dict(color='#f85149', size=10, symbol='triangle-down')))
                    
                fig.update_layout(
                    title=f"Signal Plot for {symbol}",
                    plot_bgcolor='rgba(0,0,0,0)',
                    paper_bgcolor='rgba(0,0,0,0)',
                    font=dict(color='#c9d1d9'),
                    xaxis=dict(showgrid=True, gridcolor='#30363d'),
                    yaxis=dict(showgrid=True, gridcolor='#30363d')
                )
                st.plotly_chart(fig, use_container_width=True)
                
            st.warning('This is a raw signal count, not a full vectorbt backtest. Use `backtest/engine.py` for accurate P&L and fees.', icon="⚠️")
 
with tab2:
    st.subheader('Side-by-side strategy comparison')
    strategies_to_compare = st.multiselect('Pick 2-4 strategies', list(REGISTRY.keys()), max_selections=4)
    symbol_c = st.text_input('Symbol to compare on', 'RELIANCE.NS', key='cmp')
    if len(strategies_to_compare) >= 2 and st.button('Compare'):
        results = []
        with st.spinner('Running comparisons...'):
            df_r = yf.download(symbol_c, period='2y', interval='1d', auto_adjust=True, progress=False)
            if isinstance(df_r.columns, pd.MultiIndex):
                df_r.columns = df_r.columns.droplevel(1)
            df_i = compute_indicators(df_r) if 'symbol' not in compute_indicators.__code__.co_varnames else compute_indicators(df_r, symbol_c)
            
            for sname in strategies_to_compare:
                s    = REGISTRY[sname]()
                sigs = sum(1 for i in range(50,len(df_i)) if s.generate_signal(symbol_c, df_i.iloc[:i+1]))
                results.append({"Strategy": sname, "Signals in 2 Years": sigs})
        
        df_res = pd.DataFrame(results)
        st.dataframe(df_res.style.bar(subset=['Signals in 2 Years'], color='#58a6ff'), use_container_width=True)
