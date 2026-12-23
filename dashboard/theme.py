import streamlit as st

def apply_premium_theme():
    st.markdown("""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
        
        /* Global font and background */
        html, body, [class*="css"] {
            font-family: 'Inter', sans-serif;
            background-color: #0d1117;
            color: #c9d1d9;
        }

        /* Sidebar Styling */
        section[data-testid="stSidebar"] {
            background-color: #161b22;
            border-right: 1px solid #30363d;
        }
        
        /* Metric Cards */
        div[data-testid="stMetricValue"] {
            font-size: 2.2rem;
            font-weight: 700;
            color: #58a6ff;
            text-shadow: 0 0 10px rgba(88, 166, 255, 0.2);
        }
        div[data-testid="stMetricLabel"] {
            font-weight: 600;
            color: #8b949e;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            font-size: 0.85rem;
        }
        div[data-testid="metric-container"] {
            background: linear-gradient(145deg, #1f242c, #161b22);
            border: 1px solid #30363d;
            border-radius: 12px;
            padding: 20px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.4);
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }
        div[data-testid="metric-container"]:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 25px rgba(0,0,0,0.6);
            border-color: #58a6ff;
        }

        /* DataFrames */
        .stDataFrame {
            border: 1px solid #30363d;
            border-radius: 8px;
            overflow: hidden;
            box-shadow: 0 4px 15px rgba(0,0,0,0.3);
        }
        
        /* Buttons */
        .stButton>button {
            background: linear-gradient(90deg, #238636, #2ea043);
            color: white;
            border: none;
            border-radius: 6px;
            font-weight: 600;
            padding: 0.5rem 1rem;
            box-shadow: 0 4px 10px rgba(46, 160, 67, 0.4);
            transition: all 0.2s ease;
        }
        .stButton>button:hover {
            transform: scale(1.02);
            box-shadow: 0 6px 15px rgba(46, 160, 67, 0.6);
        }

        /* Headers */
        h1, h2, h3 {
            color: #f0f6fc;
            font-weight: 700;
            letter-spacing: -0.5px;
        }
        
        /* Dividers */
        hr {
            border-color: #30363d;
        }
        
        /* Alerts */
        .stAlert {
            border-radius: 8px;
            border: none;
            box-shadow: 0 4px 15px rgba(0,0,0,0.2);
        }
        </style>
    """, unsafe_allow_html=True)

def metric_card(title, value, color="#58a6ff"):
    return f"""
    <div style="
        background: linear-gradient(145deg, #1f242c, #161b22);
        border: 1px solid #30363d;
        border-radius: 12px;
        padding: 20px;
        box-shadow: 0 4px 20px rgba(0,0,0,0.4);
        text-align: center;
        margin-bottom: 1rem;
    ">
        <div style="font-size: 0.85rem; font-weight: 600; color: #8b949e; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 5px;">
            {title}
        </div>
        <div style="font-size: 2.2rem; font-weight: 700; color: {color}; text-shadow: 0 0 10px {color}40;">
            {value}
        </div>
    </div>
    """
