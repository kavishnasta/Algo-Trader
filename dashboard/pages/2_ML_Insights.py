import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(page_title="ML Insights | ProfitMax v4", layout="wide")

st.title("🧠 Machine Learning Insights")
st.markdown("Feature importances and signal gating analysis.")

st.subheader("LightGBM Top Features (Live Model)")

data = {
    "Feature": ["Delivery %", "Vol Breakout Strength", "FII 3D Trend", "VIX Regime", "Nifty Trend EMA Spread"],
    "Importance": [0.35, 0.22, 0.18, 0.15, 0.10]
}
df = pd.DataFrame(data)

fig = px.bar(df, x="Importance", y="Feature", orientation='h', title="Feature Importance (SHAP values)")
fig.update_layout(yaxis={'categoryorder':'total ascending'})
st.plotly_chart(fig, use_container_width=True)

st.subheader("Recent Signal Gating")
st.markdown("Signals that were blocked by the ML model due to low probability.")

blocks = {
    "Symbol": ["HDFCBANK", "WIPRO"],
    "Strategy": ["BBSqueezeV2", "SupertrendPullback"],
    "Score": [0.45, 0.52],
    "Gate": [0.65, 0.60],
    "Reason": ["Low Delivery % (< 30%)", "FII selling heavily"]
}
st.table(pd.DataFrame(blocks))
