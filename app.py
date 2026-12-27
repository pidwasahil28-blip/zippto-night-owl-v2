from pathlib import Path
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", layout="wide", initial_sidebar_state="collapsed")


st.markdown("""
<style>
  #MainMenu, footer, header[data-testid="stHeader"] { visibility: hidden; height: 0; }
  .block-container { padding: 1.4rem 2.2rem; max-width: 1440px; }
  .kpi-card {
      background: #16152B; border: 1px solid #262544; border-radius: 16px;
      padding: 18px 20px; height: 132px;
      display: flex; flex-direction: column; justify-content: space-between;
  }
  .kpi-title { color: #9CA3AF; font-size: 13px; }
  .kpi-val   { color: #F9FAFB; font-size: 28px; font-weight: 700; }
  .kpi-sub   { font-size: 12px; font-weight: 500; }
  .up { color: #34D399; } .down { color: #FB7185; } .muted { color: #8B8CA8; }
</style>
""", unsafe_allow_html=True)

NIGHT_STORE_COST = 2300.0

@st.cache_data
def load_clean_data():
    d = Path(__file__).resolve().parent / "data"
    return (
        pd.read_parquet(d / "orders_clean.parquet"),
        pd.read_parquet(d / "stores.parquet"),
        pd.read_parquet(d / "experiment.parquet"),
    )

orders_df, stores_df, exp_df = load_clean_data()
st.write(f"Connected: {len(orders_df):,} clean orders | {len(stores_df)} stores | {len(exp_df):,} users")
