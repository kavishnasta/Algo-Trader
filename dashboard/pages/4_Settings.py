import streamlit as st

st.set_page_config(page_title="Settings | ProfitMax v4", layout="wide")

st.title("⚙️ System Settings")

st.subheader("Capital & Risk Allocation")
capital = st.number_input("Total Capital (₹)", value=100000)
circuit_daily = st.slider("Daily Circuit Breaker (%)", 1.0, 5.0, 2.0)
circuit_weekly = st.slider("Weekly Circuit Breaker (%)", 2.0, 10.0, 4.5)

st.subheader("Strategy Allocations")
col1, col2 = st.columns(2)
with col1:
    st.number_input("Bucket A: Weekly Iron Condor", value=55000)
    st.number_input("Bucket B: Monthly Momentum", value=25000)
with col2:
    st.number_input("Bucket B: Supertrend Pullback", value=12000)
    st.number_input("Bucket B: BB Squeeze Breakout", value=8000)

st.markdown("---")
st.subheader("API Keys (View Only)")
st.text("TELEGRAM_TOKEN: ******************")
st.text("TELEGRAM_CHAT_ID: ******************")
st.text("OPENALGO_KEY: ******************")

st.button("Save Configuration", type="primary")
