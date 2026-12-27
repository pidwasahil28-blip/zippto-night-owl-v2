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

st.markdown("""
<style>
  .brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 17px; color: #F9FAFB; }
  .brand-dots {
      width: 24px; height: 14px; border-radius: 999px;
      background: linear-gradient(90deg, #6C7CFF 50%, #A5B4FC 50%);
      display: inline-block;
  }
  div[data-testid="stVerticalBlockBorderWrapper"] {
      background: #16152B; border: 1px solid #262544 !important;
      border-radius: 16px !important; padding: 14px 18px !important;
  }
</style>
""", unsafe_allow_html=True)

col_brand, col_nav = st.columns([1.2, 3.8], vertical_alignment="center")
with col_brand:
    st.markdown('<div class="brand"><span class="brand-dots"></span>Zippto Night Owl</div>', unsafe_allow_html=True)
with col_nav:
    page = st.segmented_control(
        "Nav",
        options=["Overview", "Unit Economics", "Experiment", "Data & 12 Qs", "CFO Memo"],
        default="Overview",
        label_visibility="collapsed",
    ) or "Overview"

st.markdown("<div style='height: 12px'></div>", unsafe_allow_html=True)


h_title, f1, f2, f3, f4 = st.columns([1.3, 1.1, 1.1, 1.0, 1.0], vertical_alignment="bottom")
with h_title:
    st.markdown(f"<h2 style='margin:0; font-size:26px; font-weight:700;'>{page}</h2>", unsafe_allow_html=True)

all_cities = sorted(stores_df["city"].unique().tolist())
band_order = ["00-04 Night", "04-06 Early Morning", "06-12 Morning", "12-18 Afternoon", "18-22 Evening Peak", "22-24 Late Evening"]
all_bands = [b for b in band_order if b in orders_df["hour_band"].astype(str).unique()]

with f1:
    sel_cities = st.multiselect("Cities", all_cities, default=all_cities)
with f2:
    sel_bands = st.multiselect("Hour Bands", all_bands, default=all_bands)
with f3:
    sel_groups = st.multiselect("Experiment Group", ["control", "free_delivery"], default=["control", "free_delivery"])
with f4:
    wk_range = st.slider("Weeks (W9+ = Launch)", 1, 16, (9, 16))


if not sel_cities or not sel_bands or not sel_groups:
    st.info("Select at least one City, Hour Band, and Experiment Group above.")
    st.stop()

fdf = orders_df[
    orders_df["city"].isin(sel_cities)
    & orders_df["hour_band"].isin(sel_bands)
    & orders_df["experiment_group"].isin(sel_groups)
    & orders_df["week_num"].between(wk_range[0], wk_range[1])
].copy()

launch_wks = [w for w in range(wk_range[0], wk_range[1] + 1) if w >= 9]
night_stores_active = int(stores_df[stores_df["night_enabled"] & stores_df["city"].isin(sel_cities)].shape[0])
city_exp = exp_df[exp_df["city"].isin(sel_cities)]
arm_share = 1.0 if len(sel_groups) == 2 else float(city_exp["experiment_group"].isin(sel_groups).mean())

fixed_night_cost = (
    night_stores_active * (len(launch_wks) * 7) * NIGHT_STORE_COST * arm_share
    if ("00-04 Night" in sel_bands and len(launch_wks) > 0)
    else 0.0
)


st.caption(f"Filtered: {len(fdf):,} orders | Night Store Fixed Cost: ₹{fixed_night_cost:,.0f}")

