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



def fmt_inr(v):
    sign = "-" if v < 0 else ""
    av = abs(v)
    if av >= 1e7:
        return f"{sign}₹{av/1e7:.2f} Cr"
    if av >= 1e5:
        return f"{sign}₹{av/1e5:.2f} L"
    return f"{sign}₹{av:,.0f}"


def kpi_card(title, value, sub, tone="muted"):
    st.markdown(f"""
    <div class="kpi-card">
      <div class="kpi-title">{title}</div>
      <div class="kpi-val">{value}</div>
      <div class="kpi-sub {tone}">{sub}</div>
    </div>
    """, unsafe_allow_html=True)

if page == "Overview":
   
    n_orders = len(fdf)
    gross_gmv = float(fdf["gmv"].sum())
    net_gmv = gross_gmv + float(fdf["refund_gmv"].sum())
    aov = gross_gmv / n_orders
    total_cm = float(fdf["var_cm"].sum()) - fixed_night_cost
    cm_per_order = total_cm / n_orders
    on_time_pct = 100.0 * float(fdf["on_time"].mean())
    cust_orders = fdf.groupby("customer_id", observed=True).size()
    repeat_pct = 100.0 * float((cust_orders >= 2).mean())

   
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
             
    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
    bot_left, bot_right = st.columns([1.08, 1.0], gap="medium")

    city_palette = {
        "Bengaluru": "#6C7CFF",
        "Mumbai": "#38BDF8",
        "Gurugram": "#FBBF24",
        "Hyderabad": "#FB7185",
    }

 
    with bot_left:
        with st.container(border=True):
            st.markdown("<div style='font-size:15px; font-weight:600; margin-bottom:6px;'>City Order Momentum</div>", unsafe_allow_html=True)
            stat_col, chart_col = st.columns([0.85, 2.15], gap="small")

            city_wk = (
                fdf.groupby(["week_num", "city"], observed=True)["order_id"]
                .count().reset_index(name="orders").sort_values("week_num")
            )
            city_wk["label"] = "W" + city_wk["week_num"].astype(str)
            city_tot = fdf.groupby("city", observed=True).agg(orders=("order_id", "count"), var_cm=("var_cm", "sum")).reset_index()

            with stat_col:
                for _, row in city_tot.sort_values("orders", ascending=False).iterrows():
                    c_name = row["city"]
                    share = 100.0 * row["orders"] / n_orders
                    c_stores = int(stores_df[(stores_df["city"] == c_name) & (stores_df["night_enabled"])].shape[0])
                    c_fixed = c_stores * len(launch_wks) * 7 * NIGHT_STORE_COST * arm_share if ("00-04 Night" in sel_bands and launch_wks) else 0.0
                    c_cm = (row["var_cm"] - c_fixed) / row["orders"] if row["orders"] > 0 else 0.0
                    tone = "up" if c_cm >= 0 else "down"
                    st.markdown(f"""
                    <div style="border-left: 3px solid {city_palette.get(c_name, '#6C7CFF')}; padding-left: 10px; margin: 10px 0;">
                      <div style="font-size:14px; font-weight:700; color:#F9FAFB;">{share:.1f}% <span class="{tone}" style="font-size:11px;">₹{c_cm:+.0f}/ord</span></div>
                      <div style="font-size:12px; color:#8B8CA8;">{c_name}</div>
                    </div>
                    """, unsafe_allow_html=True)

            with chart_col:
                fig_line = go.Figure()
                for c_name in [c for c in city_palette if c in sel_cities]:
                    sub = city_wk[city_wk["city"] == c_name]
                    fig_line.add_trace(go.Scatter(
                        x=sub["label"], y=sub["orders"], name=c_name,
                        mode="lines+markers",
                        line=dict(color=city_palette[c_name], width=2.6, shape="spline", smoothing=0.8),
                        marker=dict(size=5),
                        hovertemplate=f"{c_name} %{{x}}: <b>%{{y:,}}</b><extra></extra>",
                    ))
                fig_line.update_layout(
                    height=245, showlegend=False,
                    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                    margin=dict(l=4, r=8, t=10, b=6),
                    xaxis=dict(showgrid=False, tickfont=dict(color="#8B8CA8")),
                    yaxis=dict(side="right", showgrid=True, gridcolor="rgba(148,163,184,0.08)", tickfont=dict(color="#8B8CA8")),
                )
                st.plotly_chart(fig_line, width="stretch", config={"displayModeBar": False})

    
    with bot_right:
        with st.container(border=True):
            st.markdown("<div style='font-size:15px; font-weight:600; margin-bottom:6px;'>Cost &amp; Subsidy Breakdown</div>", unsafe_allow_html=True)
            d_left, d_mid, d_right = st.columns([0.9, 1.5, 1.0], vertical_alignment="center")

            rider_cost_tot = float(fdf["rider_cost_per_order"].sum())
            pkg_cost_tot = float(n_orders * 7.0)
            disc_cost_tot = float(fdf["discount"].sum())
            store_cost_tot = float(fixed_night_cost)
            total_ops_cost = rider_cost_tot + pkg_cost_tot + disc_cost_tot + store_cost_tot
            refund_pct = 100.0 * abs(float(fdf["refund_gmv"].sum())) / gross_gmv if gross_gmv > 0 else 0.0
            fee_rev_tot = float(fdf["delivery_fee"].sum())

            with d_left:
                for val_txt, lbl in [
                    (f"₹{total_ops_cost/n_orders:,.1f}", "cost per order"),
                    (f"{refund_pct:.2f}%", "refund rate"),
                    (fmt_inr(fee_rev_tot), "delivery fees"),
                ]:
                    st.markdown(f"<div style='margin:10px 0;'><div style='font-size:15px; font-weight:700; color:#F9FAFB;'>{val_txt}</div><div style='font-size:11px; color:#8B8CA8;'>{lbl}</div></div>", unsafe_allow_html=True)

            donut_items = [
                ("Rider Payouts", rider_cost_tot, "#6C7CFF"),
                ("Night Store Fixed", store_cost_tot, "#A78BFA"),
                ("Promo Discounts", disc_cost_tot, "#F472B6"),
                ("Packaging (₹7)", pkg_cost_tot, "#FBBF24"),
            ]
            with d_mid:
                fig_donut = go.Figure(go.Pie(
                    labels=[x[0] for x in donut_items],
                    values=[x[1] for x in donut_items],
                    hole=0.66, sort=False, textinfo="none",
                    marker=dict(colors=[x[2] for x in donut_items], line=dict(color="#16152B", width=5)),
                    hovertemplate="%{label}: <b>₹%{value:,.0f}</b> (%{percent})<extra></extra>",
                ))
                fig_donut.add_annotation(
                    text=f"<b>{fmt_inr(total_ops_cost)}</b>", x=0.5, y=0.5,
                    showarrow=False, font=dict(size=18, color="#F9FAFB"),
                )
                fig_donut.update_layout(
                    height=230, showlegend=False,
                    paper_bgcolor="rgba(0,0,0,0)", margin=dict(l=4, r=4, t=4, b=4),
                )
                st.plotly_chart(fig_donut, width="stretch", config={"displayModeBar": False})

            with d_right:
                for name, val, col_hex in donut_items:
                    st.markdown(f"""
                    <div style="border-left: 3px solid {col_hex}; padding-left: 8px; margin: 9px 0;">
                      <div style="font-size:11px; color:#8B8CA8;">{name}</div>
                      <div style="font-size:13px; font-weight:700; color:#F9FAFB;">{fmt_inr(val)}</div>
                    </div>
                    """, unsafe_allow_html=True)

   
    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
    with st.container(border=True):
        dd_head, dd_city_box = st.columns([2.6, 1.0], vertical_alignment="center")
        with dd_head:
            st.markdown("<div style='font-size:15px; font-weight:600;'>Store-Level Drill-Down</div>", unsafe_allow_html=True)
        with dd_city_box:
            drill_city = st.selectbox("Inspect City", sel_cities, label_visibility="collapsed")

        sub_c = fdf[fdf["city"] == drill_city]
        st_agg = (
            sub_c.groupby("store_id", observed=True)
            .agg(Orders=("order_id", "count"), gmv=("gmv", "sum"), ref=("refund_gmv", "sum"),
                 on_time=("on_time", "mean"), var_cm=("var_cm", "sum"))
            .reset_index()
        )
        st_tbl = stores_df[stores_df["city"] == drill_city].merge(st_agg, on="store_id", how="left").fillna(0)
        n_nights = len(launch_wks) * 7 if ("00-04 Night" in sel_bands and launch_wks) else 0
        st_tbl["Fixed Cost"] = st_tbl["night_enabled"].apply(lambda x: n_nights * NIGHT_STORE_COST * arm_share if x else 0.0)
        st_tbl["Net GMV"] = st_tbl["gmv"] + st_tbl["ref"]
        st_tbl["On-Time %"] = st_tbl["on_time"] * 100.0
        st_tbl["CM / Order"] = st_tbl.apply(lambda r: (r["var_cm"] - r["Fixed Cost"]) / r["Orders"] if r["Orders"] > 0 else 0.0, axis=1)
        st_tbl["Total CM"] = st_tbl["var_cm"] - st_tbl["Fixed Cost"]

        st.dataframe(
            st_tbl[["store_id", "night_enabled", "Orders", "Net GMV", "On-Time %", "CM / Order", "Total CM"]].rename(
                columns={"store_id": "Store ID", "night_enabled": "Night Enabled"}
            ),
            width="stretch", hide_index=True,
            column_config={
                "Orders": st.column_config.NumberColumn(format="%d"),
                "Net GMV": st.column_config.NumberColumn(format="₹%,.0f"),
                "On-Time %": st.column_config.NumberColumn(format="%.1f%%"),
                "CM / Order": st.column_config.NumberColumn(format="₹%+.2f"),
                "Total CM": st.column_config.NumberColumn(format="₹%+,.0f"),
            },
        )
        # --- BLOCK 6A: DATA QUALITY AUDIT (M1) & THE 12 QUESTIONS (M3) ---
elif page == "Data & 12 Qs":
    d_left, d_right = st.columns([0.95, 1.35], gap="medium")

    with d_left:
        with st.container(border=True):
            st.markdown("<div style='font-size:15px; font-weight:600; margin-bottom:6px;'>Raw-to-Clean Data Funnel</div>", unsafe_allow_html=True)
            fig_fun = go.Figure(go.Funnel(
                y=[
                    "Raw orders.csv",
                    "Deduplicated (-3,702)",
                    "Non-Test (-900)",
                    "Non-Cancelled (-8,661)",
                    "Clean Delivered (-10,005 Ref)",
                ],
                x=[340249, 336547, 335647, 326986, 316981],
                textinfo="value+percent initial",
                marker=dict(color=["#2F2E57", "#4F5BD5", "#6C7CFF", "#A78BFA", "#34D399"]),
            ))
            fig_fun.update_layout(
                height=310, showlegend=False,
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=8, r=8, t=8, b=8),
                font=dict(color="#CBD5E1", size=11),
            )
            st.plotly_chart(fig_fun, width="stretch", config={"displayModeBar": False})

    with d_right:
        with st.container(border=True):
            st.markdown("<div style='font-size:15px; font-weight:600; margin-bottom:6px;'>M1 Data Quality Issue Log (Before → After)</div>", unsafe_allow_html=True)
                       dq_df = pd.DataFrame([
                {
                    "Issue": "Mixed UTC & IST timestamps",
                    "Affected": "102,224 raw rows",
                    "Fix Applied": "Added +05:30 IST shift to legacy_pos before night/launch tagging",
                    "Before → After": "102,224 UTC → 0 UTC",
                },
                {
                    "Issue": "Dirty city spellings",
                    "Affected": "102,359 raw rows",
                    "Fix Applied": "Mapped 13 variants (BLR, Bombay, Gurgaon, spaces) to 4 cities",
                    "Before → After": "13 variants → 4 cities",
                },
                {
                    "Issue": "Duplicate order rows",
                    "Affected": "3,702 extra rows",
                    "Fix Applied": "ROW_NUMBER() by order_id (catches 2,569 cross-system/spelling dups)",
                    "Before → After": "340,249 → 336,547",
                },
                {
                    "Issue": "Test orders",
                    "Affected": "917 raw (900 dedup)",
                    "Fix Applied": "Filtered is_test = False (absent from experiment_assignment)",
                    "Before → After": "336,547 → 335,647",
                },
                {
                    "Issue": "Cancelled orders",
                    "Affected": "8,661 dedup rows",
                    "Fix Applied": "Excluded status = 'CANCELLED' (all have NULL delivered_minutes)",
                    "Before → After": "335,647 → 326,986",
                },
                {
                    "Issue": "Negative refund rows",
                    "Affected": "10,005 clean rows",
                    "Fix Applied": "Stripped '-R' suffix to link each refund to parent delivered order",
                    "Before → After": "316,981 delivered + 10,005 refunds",
                },
            ])


elif page == "CFO Memo":
    m_left, m_right = st.columns([1.4, 1.0], gap="medium")

    with m_left:
        with st.container(border=True):
            st.markdown("""
            <div style="border-left: 3px solid #6C7CFF; padding-left: 12px; margin-bottom: 14px;">
              <div style="font-size:11px; text-transform:uppercase; letter-spacing:0.06em; color:#A5B4FC; font-weight:600;">M6 · Executive Decision Brief</div>
              <div style="font-size:18px; font-weight:700; color:#F9FAFB;">Conditional Keep: End Free Delivery &amp; Focus on Bengaluru + Mumbai</div>
            </div>
            """, unsafe_allow_html=True)

            st.markdown("""
**Decision:** Do **not** shut down Night Owl nationwide, and do **not** keep free night delivery.
1. **End the free-delivery waiver immediately** and restore the standard ₹25 night fee across all users.
2. **Retain night operations in Bengaluru and Mumbai**, where order density already exceeds break-even under paid delivery.
3. **Pause or consolidate Hyderabad and Gurugram** (cut from 4 night stores per city to a 1-store pilot hub until density reaches ≥38 orders/store-night).

**Three Pieces of Evidence**
* **1. Losses are concentrated in two thin cities (-₹6.32L total over 8 weeks):** Night delivery averages **-₹21.52/order** due to ₹58 rider payouts, ₹2,300/store-night fixed costs, and smaller baskets (₹475 vs. ₹575 day). However, **Hyderabad (-₹52.14/order, 22.6 orders/store-night)** and **Gurugram (-₹50.65/order, 23.4/store-night)** drive **84% (-₹5.29L)** of total burn, while **Bengaluru (-₹1.77)** and **Mumbai (-₹9.41)** are near break-even despite subsidizing half of all users.
* **2. Free delivery triggered a novelty spike, not a lasting habit:** Across 42,000 cleanly randomized users (SRM *p*=0.339, pre-launch *p*=0.826), weekly order lift collapsed from **+36.6% in Week 9 to -0.03% in Week 16**. It failed to lift night conversion (*p*=0.377) or AOV (*p*=0.707), while slashing night variable margin by **-31.0% (-₹12.48/user, *p*<10⁻⁴⁷)** and total margin by **-₹7.47/user (*p*=0.020)**.
* **3. Paid night orders are already profitable at Tier-1 density:** Control orders generate **+₹61.99 variable CM/order**, setting break-even at **37.1 orders/store-night** (`₹2,300 / ₹61.99`). Bengaluru (45.0) and Mumbai (40.1) already clear that bar with an **85.7% repeat rate** and **80.3% on-time SLA**—ending the waiver flips both cities cash-positive immediately.

**Key Risks & Mitigations**
* **Churn when ending free delivery:** Replace blanket free delivery with a **₹600+ Minimum Order Value (MOV) threshold** to lift AOV instead of subsidizing small baskets.
* **Elevated night refunds (2.72% vs. 1.81% day):** Audit night pick-pack accuracy and late-night stockouts; closing the gap to daytime levels recovers ~₹1.27L per 8 weeks.
* **Competitor loss in Hyderabad/Gurugram:** Test 1 consolidated dark-store hub per city before committing to a full exit.
            """)

    with m_right:
        with st.container(border=True):
            st.markdown("<div style='font-size:15px; font-weight:600; margin-bottom:10px;'>M7 · AI Judgment &amp; Verification Log</div>", unsafe_allow_html=True)
            for border_col, heading, body in [
                (
                    "#6C7CFF",
                    "1. Where AI Helped",
                    "Accelerated schema profiling, DuckDB/PostgreSQL CTE drafting, statistical test scaffolding (SRM chi-square, Welch t-tests, 95% CIs), and custom Plotly/Streamlit layout iteration.",
                ),
                (
                    "#34D399",
                    "2. How Every Number Was Verified",
                    "Dual-engine reconciliation: every one of the 12 questions was computed independently in DuckDB SQL and Pandas and matched to the exact decimal. Invariant checks confirmed 0 city-to-store mismatches, 0 monetary conflicts inside duplicates, and exact 56-night delivered boundaries.",
                ),
                (
                    "#FB7185",
                    "3. Where Naive / AI Logic Was Wrong (and Caught)",
                    "Standard exact-row deduplication caught only 1,133 duplicates—missing 2,569 hidden duplicates logged across mismatched city spellings (Mumbai vs mumbai) and dual timestamps (legacy_pos UTC vs app IST shifted by +05:30). Also, a direct order_id join matched 0 refunds because refund IDs carried a '-R' suffix, and 36 refunds spilled onto 2026-11-23 (which would have inflated store-nights from 56 to 57). Profiling raw edge cases caught all three before computing Q1–Q12.",
                ),
            ]:
                st.markdown(f"""
                <div style="border-left: 3px solid {border_col}; background: #111024; border-radius: 8px; padding: 12px 14px; margin-bottom: 12px;">
                  <div style="font-size:13px; font-weight:700; color:#F9FAFB; margin-bottom:4px;">{heading}</div>
                  <div style="font-size:12.5px; color:#CBD5E1; line-height:1.5;">{body}</div>
                </div>
                """, unsafe_allow_html=True)




