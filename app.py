from pathlib import Path
import pandas as pd
import streamlit as st
import plotly.graph_objects as go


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


# --- HELPER: Format large INR numbers cleanly ---
def fmt_inr(v):
    sign = "-" if v < 0 else ""
    av = abs(v)
    if av >= 1e7:
        return f"{sign}₹{av/1e7:.2f} Cr"
    if av >= 1e5:
        return f"{sign}₹{av/1e5:.2f} L"
    return f"{sign}₹{av:,.0f}"

# --- HELPER: Render one dark SaaS KPI card ---
def kpi_card(title, value, sub, tone="muted"):
    st.markdown(f"""
    <div class="kpi-card">
      <div class="kpi-title">{title}</div>
      <div class="kpi-val">{value}</div>
      <div class="kpi-sub {tone}">{sub}</div>
    </div>
    """, unsafe_allow_html=True)

if page == "Overview":
    # 1. Compute all 6 mandatory M5 KPIs from filtered data
    n_orders = len(fdf)
    gross_gmv = float(fdf["gmv"].sum())
    net_gmv = gross_gmv + float(fdf["refund_gmv"].sum())
    aov = gross_gmv / n_orders
    total_cm = float(fdf["var_cm"].sum()) - fixed_night_cost
    cm_per_order = total_cm / n_orders
    on_time_pct = 100.0 * float(fdf["on_time"].mean())
    cust_orders = fdf.groupby("customer_id", observed=True).size()
    repeat_pct = 100.0 * float((cust_orders >= 2).mean())

    # 2. Top Bento Layout: Left = 2x2 KPI Grid, Right = Highlighted Bar Chart
    left_col, right_col = st.columns([1.0, 1.15], gap="medium")

    with left_col:
        r1c1, r1c2 = st.columns(2, gap="medium")
        with r1c1:
            kpi_card("Net GMV", fmt_inr(net_gmv), f"{n_orders:,} orders · AOV ₹{aov:,.0f}", "up")
        with r1c2:
            cm_tone = "up" if cm_per_order >= 0 else "down"
            kpi_card("Margin / Order", f"₹{cm_per_order:+,.2f}", f"Total CM {fmt_inr(total_cm)}", cm_tone)

        st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

        r2c1, r2c2 = st.columns(2, gap="medium")
        with r2c1:
            sla_tone = "up" if on_time_pct >= 75 else "muted"
            kpi_card("On-Time SLA", f"{on_time_pct:.1f}%", "Delivered ≤ promised min", sla_tone)
        with r2c2:
            kpi_card("Repeat Rate (2+)", f"{repeat_pct:.1f}%", f"{len(cust_orders):,} active customers", "up")

    with right_col:
        with st.container(border=True):
            ch_head, ch_pick = st.columns([2.2, 1.0], vertical_alignment="center")
            with ch_head:
                st.markdown("<div style='font-size:15px; font-weight:600;'>Weekly Performance</div>", unsafe_allow_html=True)
            with ch_pick:
                bar_metric = st.selectbox("Metric", ["Orders", "Net GMV"], label_visibility="collapsed")

            wk = (
                fdf.groupby("week_num", observed=True)
                .agg(Orders=("order_id", "count"), gmv=("gmv", "sum"), ref=("refund_gmv", "sum"))
                .reset_index()
                .sort_values("week_num")
            )
            wk["Net GMV"] = wk["gmv"] + wk["ref"]
            wk["label"] = "W" + wk["week_num"].astype(str)

            # Highlight peak week in glowing periwinkle; mute all other weeks with diagonal stripes
            peak_idx = wk[bar_metric].idxmax()
            wk_muted = wk.drop(index=peak_idx)
            wk_peak = wk.loc[[peak_idx]]

            fig_bar = go.Figure()
            fig_bar.add_trace(go.Bar(
                x=wk_muted["label"], y=wk_muted[bar_metric], name="Other Weeks",
                marker=dict(color="#1D1C38", pattern=dict(shape="/", fgcolor="#2F2E57", solidity=0.25), cornerradius=8),
                hovertemplate="%{x}: <b>%{y:,.0f}</b><extra></extra>",
            ))
            fig_bar.add_trace(go.Bar(
                x=wk_peak["label"], y=wk_peak[bar_metric], name="Peak Week",
                marker=dict(color="#6C7CFF", cornerradius=8),
                hovertemplate="%{x} (Peak): <b>%{y:,.0f}</b><extra></extra>",
            ))
            fig_bar.update_layout(
                height=230, barmode="overlay", showlegend=False,
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=8, r=8, t=12, b=8),
                xaxis=dict(categoryorder="array", categoryarray=wk["label"].tolist(), showgrid=False, tickfont=dict(color="#8B8CA8")),
                yaxis=dict(showgrid=True, gridcolor="rgba(148,163,184,0.08)", tickfont=dict(color="#8B8CA8")),
            )
            st.plotly_chart(fig_bar, width="stretch", config={"displayModeBar": False})


