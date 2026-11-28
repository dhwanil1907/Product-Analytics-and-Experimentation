"""
E-Commerce Product Analytics Dashboard
Run with: streamlit run dashboard/app.py
"""

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Allow `from queries import ...` when run from project root or dashboard/
sys.path.insert(0, str(Path(__file__).resolve().parent))
import queries as q

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="E-Commerce Analytics",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ---------------------------------------------------------------------------
# Colour palette (consistent across all charts)
# ---------------------------------------------------------------------------

PALETTE = ["#6366F1", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6"]
BAND_LABELS = {
    "under_50": "< $50",
    "50_to_200": "$50–$200",
    "200_to_500": "$200–$500",
    "over_500": "> $500",
}
BAND_ORDER = ["under_50", "50_to_200", "200_to_500", "over_500"]
# Postgres EXTRACT(DOW): 0 = Sunday, computed in UTC.
DOW_LABELS = {0: "Sun", 1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri", 6: "Sat"}
DOW_ORDER = [1, 2, 3, 4, 5, 6, 0]  # Mon..Sun for display

# Filled at the end of the script, once every query has run (or been served from cache).
banner = st.container()

# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------

tab_overview, tab_how, tab_funnel, tab_cohorts, tab_retention, tab_revenue = st.tabs(
    ["📈 Overview", "⚙️ How It Works", "🔽 Funnel", "📅 Cohorts", "🔁 Retention", "💰 Revenue"]
)


# ===========================================================================
# TAB 1 — OVERVIEW
# ===========================================================================

with tab_overview:
    st.title("E-Commerce Product Analytics")
    st.caption("REES46 multi-category store · Oct–Nov 2019 · 1% user sample, 1.09M raw events · PostgreSQL + Python")

    ov = q.get_overview().iloc[0]
    funnel = q.get_funnel_overall().iloc[0]

    st.markdown("### Key Metrics")
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Total Users", f"{int(ov['total_users']):,}")
    c2.metric("Buyers", f"{int(ov['buyers']):,}")
    c3.metric("Total Revenue", f"${float(ov['total_revenue']):,.0f}")
    c4.metric("Events (clean)", f"{int(ov['total_events']):,}")
    c5.metric("Sessions", f"{int(ov['total_sessions']):,}")
    c6.metric("Products", f"{int(ov['products']):,}")

    st.divider()
    st.markdown("### Conversion Funnel at a Glance")
    ca, cb, cc, cd = st.columns(4)
    ca.metric("View → Cart", f"{float(funnel['view_to_cart_pct'])}%")
    cb.metric(
        "Cart → Purchase", f"{float(funnel['cart_to_purchase_pct'])}%",
        help="Buyers who also added to cart / users who added to cart.",
    )
    cc.metric(
        "Overall CVR (Conversion Rate)", f"{float(funnel['overall_conversion_pct'])}%",
        help="Purchasers / viewers (users who viewed a product).",
    )
    cd.metric("Unique Buyers", f"{int(funnel['purchasers']):,}")

    st.divider()
    st.markdown("### Key Insight")
    band_ins = q.get_funnel_by_price_band().set_index("price_band")
    never_cart = 100 - float(funnel["view_to_cart_pct"])
    best_band = band_ins["cart_to_purchase_pct"].idxmax()
    worst_band = band_ins["cart_to_purchase_pct"].idxmin()
    price_txt = (
        f" Cart → purchase is highest in the {BAND_LABELS.get(best_band, best_band)} band "
        f"({band_ins.loc[best_band, 'cart_to_purchase_pct']}%) and lowest in the "
        f"{BAND_LABELS.get(worst_band, worst_band)} band "
        f"({band_ins.loc[worst_band, 'cart_to_purchase_pct']}%); it does not fall steadily with price."
    )
    st.info(
        f"**The biggest drop is view → cart.** {never_cart:.1f}% of viewers never add anything to "
        f"cart. Of users who do, {float(funnel['cart_to_purchase_pct'])}% go on to buy "
        f"(buyers who also carted; counting every buyer, "
        f"{float(funnel['cart_to_purchase_unnested_pct'])}%, shown for transparency)."
        f"{price_txt} Why this happens is a hypothesis to test, not something this data shows."
    )


# ===========================================================================
# TAB 2 — HOW IT WORKS
# ===========================================================================

with tab_how:
    st.title("How This Project Works")
    st.markdown(
        "A full analytics pipeline — from raw CSV data to an interactive dashboard. "
        "Here is how all the pieces connect."
    )

    st.markdown("### Pipeline")
    st.graphviz_chart(
        """
        digraph pipeline {
            rankdir=LR;
            node [fontname="Arial", fontsize=12, style=filled, shape=box, margin="0.3,0.1"]
            edge [fontname="Arial", fontsize=10, color="#64748B"]

            CSV    [label="events.csv\\n1.09M rows (1% user sample)",           fillcolor="#DCFCE7", color="#16A34A"]
            LOAD   [label="etl/load.py\\nLoad raw events",    fillcolor="#DBEAFE", color="#2563EB"]
            RAW    [label="raw_events\\n(Postgres)",           fillcolor="#EDE9FE", color="#7C3AED"]
            PROF   [label="etl/profile.py\\nData quality",    fillcolor="#FEF9C3", color="#CA8A04"]
            BUILD  [label="etl/build_dims.py\\nDedupe + star schema", fillcolor="#DBEAFE", color="#2563EB"]
            DIM_U  [label="dim_users\\n53K rows",             fillcolor="#EDE9FE", color="#7C3AED"]
            DIM_P  [label="dim_products\\n81K rows",           fillcolor="#EDE9FE", color="#7C3AED"]
            FCT_S  [label="fct_sessions\\n228K rows",          fillcolor="#EDE9FE", color="#7C3AED"]
            FCT_E  [label="fct_events\\n1.09M rows",            fillcolor="#EDE9FE", color="#7C3AED"]
            SQL    [label="SQL Analysis\\n02–05_*.sql",        fillcolor="#FEE2E2", color="#DC2626"]
            DASH   [label="Streamlit\\nDashboard",             fillcolor="#DCFCE7", color="#16A34A"]

            CSV   -> LOAD
            LOAD  -> RAW
            RAW   -> PROF  [style=dashed, label="  audit only"]
            RAW   -> BUILD
            BUILD -> DIM_U
            BUILD -> DIM_P
            BUILD -> FCT_S
            BUILD -> FCT_E
            DIM_U -> SQL
            DIM_P -> SQL
            FCT_S -> SQL
            FCT_E -> SQL
            SQL   -> DASH
        }
        """,
        use_container_width=True,
    )

    st.divider()
    st.markdown("### Star Schema — How the Database Tables Connect")
    st.graphviz_chart(
        """
        digraph schema {
            rankdir=TB;
            node [fontname="Arial", fontsize=11, style=filled, shape=record, margin="0.2,0.1"]
            edge [fontname="Arial", fontsize=10, color="#64748B"]

            fct_events [
                label="{fct_events | event_time\\l event_type\\l product_id FK\\l user_id FK\\l user_session FK\\l price\\l}",
                fillcolor="#EDE9FE", color="#7C3AED"
            ]
            dim_users [
                label="{dim_users | user_id PK\\l first_seen\\l first_purchase\\l cohort_week\\l}",
                fillcolor="#DBEAFE", color="#2563EB"
            ]
            dim_products [
                label="{dim_products | product_id PK\\l brand\\l category\\l price_band\\l}",
                fillcolor="#DBEAFE", color="#2563EB"
            ]
            fct_sessions [
                label="{fct_sessions | session_id PK\\l user_id FK\\l session_start\\l session_duration\\l event_count\\l converted\\l}",
                fillcolor="#FEF9C3", color="#CA8A04"
            ]

            fct_events -> dim_users     [label=" user_id"]
            fct_events -> dim_products  [label=" product_id"]
            fct_events -> fct_sessions  [label=" user_session"]
            fct_sessions -> dim_users   [label=" user_id"]
        }
        """,
        use_container_width=True,
    )

    st.divider()
    st.markdown("### Step-by-Step — click each step to expand")
    steps = [
        ("1. Ingest", "etl/load.py",
         "Reads `data/events.csv` (1.09M rows: every event of a hash-selected 1% of users, built by `etl/sample.py`) and bulk-inserts into `raw_events` without any cleaning. "
         "Goal: land data as-is before touching it."),
        ("2. Profile", "etl/profile.py",
         "Runs 7 automated checks: null counts per column, exact duplicates, near-duplicates within 1 second, "
         "sessions spanning midnight, price anomalies (zero / negative), event type distribution, date range."),
        ("3. Build Star Schema", "etl/build_dims.py",
         "Removes 1,653 duplicate rows, 1 row with no session id and 826 rows of products with no "
         "positive price (2,480 rows, 1,093,329 → 1,090,849), "
         "then builds `dim_users` (53K), `dim_products` (81K), "
         "`fct_sessions` (228K), and the analysis-ready `fct_events` (1.09M). "
         "Timestamps are handled in UTC."),
        ("4. Analyse", "sql/02–05_*.sql",
         "Four SQL files: **02** funnel by price band / day of week · "
         "**03** weekly cohort D7/D30 · **04** repeat purchase rates · "
         "**05** revenue per buyer / avg item price / revenue quintiles. "
         "Weekdays and cohort weeks are computed in UTC (weekday 0 = Sunday)."),
        ("5. Visualise", "dashboard/app.py",
         "This Streamlit app — reads Postgres when `DB_URL` is set, otherwise the saved CSV exports in "
         "`dashboard/data/` (see the banner at the top), and renders everything as interactive charts."),
    ]
    for title, file, desc in steps:
        with st.expander(f"**{title}** — `{file}`"):
            st.markdown(desc)


# ===========================================================================
# TAB 3 — FUNNEL
# ===========================================================================

with tab_funnel:
    st.title("Conversion Funnel")

    st.markdown("### Overall: View → Cart → Purchase")
    row = q.get_funnel_overall().iloc[0]

    fig_f = go.Figure(go.Funnel(
        y=["Viewed a product", "Added to cart", "Purchased"],
        x=[row["viewers"], row["cart_adders"], row["purchasers"]],
        textinfo="value+percent initial",
        marker=dict(color=["#6366F1", "#10B981", "#F59E0B"]),
        connector=dict(line=dict(color="#CBD5E1", width=1)),
    ))
    fig_f.update_layout(margin=dict(t=20, b=20), height=300)
    st.plotly_chart(fig_f, use_container_width=True)
    st.caption(
        "The funnel is user-level over the whole period and is not time-ordered: a user counts at a "
        "stage if they ever did that action. Cart → purchase counts only buyers who also added to "
        f"cart ({int(row['purchasers_from_cart']):,} of {int(row['purchasers']):,} buyers), "
        f"so it is {row['cart_to_purchase_pct']}% rather than {row['cart_to_purchase_unnested_pct']}%."
    )

    st.divider()
    st.markdown("### By Price Band")

    band_df = q.get_funnel_by_price_band().copy()
    band_df["label"] = band_df["price_band"].map(BAND_LABELS).fillna(band_df["price_band"])
    band_df["label"] = pd.Categorical(
        band_df["label"],
        categories=[BAND_LABELS[b] for b in BAND_ORDER if b in band_df["price_band"].values],
        ordered=True,
    )
    band_df = band_df.sort_values("label")

    col1, col2 = st.columns(2)
    with col1:
        fig_vc = px.bar(
            band_df, x="label", y="view_to_cart_pct",
            title="View → Cart %",
            labels={"label": "Price Band", "view_to_cart_pct": "Rate (%)"},
            color="label", color_discrete_sequence=PALETTE, text="view_to_cart_pct",
        )
        fig_vc.update_traces(texttemplate="%{text}%", textposition="outside")
        fig_vc.update_layout(showlegend=False, height=340)
        st.plotly_chart(fig_vc, use_container_width=True)

    with col2:
        fig_cp = px.bar(
            band_df, x="label", y="cart_to_purchase_pct",
            title="Cart → Purchase %",
            labels={"label": "Price Band", "cart_to_purchase_pct": "Rate (%)"},
            color="label", color_discrete_sequence=PALETTE, text="cart_to_purchase_pct",
        )
        fig_cp.update_traces(texttemplate="%{text}%", textposition="outside")
        fig_cp.update_layout(showlegend=False, height=340)
        st.plotly_chart(fig_cp, use_container_width=True)

    best_row = band_df.loc[band_df["cart_to_purchase_pct"].idxmax()]
    worst_row = band_df.loc[band_df["cart_to_purchase_pct"].idxmin()]
    st.caption(
        "Cart → purchase (buyers who also carted) is highest in "
        f"{best_row['label']} ({best_row['cart_to_purchase_pct']}%) and lowest in "
        f"{worst_row['label']} ({worst_row['cart_to_purchase_pct']}%). "
        "It is not monotonic in price. Bands are not adjusted for product category. "
        "Price is not shown to be the cause."
    )

    st.divider()
    st.markdown("### By Day of Week")
    dow_df = q.get_funnel_by_dow().copy()
    dow_df["day"] = dow_df["dow"].map(DOW_LABELS)
    dow_df["day"] = pd.Categorical(
        dow_df["day"], categories=[DOW_LABELS[d] for d in DOW_ORDER], ordered=True
    )
    dow_df = dow_df.sort_values("day")

    fig_dow = px.line(
        dow_df, x="day", y="view_to_purchase_pct", markers=True,
        labels={"day": "Day of Week", "view_to_purchase_pct": "View → Purchase (%)"},
        color_discrete_sequence=["#6366F1"],
    )
    fig_dow.update_layout(height=300)
    st.plotly_chart(fig_dow, use_container_width=True)
    mid = dow_df[dow_df["dow"].isin([2, 3, 4])]
    wkend = dow_df[dow_df["dow"].isin([6, 0])]
    diff_pp = (
        100 * mid["purchasers"].sum() / mid["viewers"].sum()
        - 100 * wkend["purchasers"].sum() / wkend["viewers"].sum()
    )
    st.caption(
        f"Pooled Tue–Thu view → purchase is {abs(diff_pp):.2f} percentage points "
        f"{'higher' if diff_pp >= 0 else 'lower'} than Sat–Sun. "
        "Its uncertainty is understated because the same users "
        "repeat across days. Days are in UTC. The window includes Black Friday (Fri 2019-11-29) "
        "and the weekend after it, which are not separated out."
    )


# ===========================================================================
# TAB 4 — COHORTS
# ===========================================================================

with tab_cohorts:
    st.title("Weekly Cohorts: Purchase After First Visit")
    st.markdown(
        "Each cohort = users who first appeared in a given week. "
        "The rate is the share who **made a purchase on day 1–N after their first visit** "
        "(N = 7 or 30). This is not retention and not repeat purchase."
    )

    cohorts_df = q.get_cohorts().copy()
    cohorts_df["cohort_week"] = pd.to_datetime(cohorts_df["cohort_week"]).dt.strftime("%Y-%m-%d")

    st.markdown("### Purchase on Day 1–N Heatmap")
    heat_df = cohorts_df.rename(columns={
        "d7_rate_pct": "Day 1-7", "d30_rate_pct": "Day 1-30"
    }).set_index("cohort_week")[["Day 1-7", "Day 1-30"]].T

    fig_heat = px.imshow(
        heat_df,
        color_continuous_scale="Blues",
        labels=dict(x="Cohort Week", y="Window", color="Rate (%)"),
        aspect="auto",
        text_auto=".2f",
    )
    # Incomplete (NaN) cells stay blank in both the fill and the text.
    fig_heat.update_traces(hoverongaps=False)
    fig_heat.update_layout(height=220)
    st.plotly_chart(fig_heat, use_container_width=True)

    st.divider()
    st.markdown("### Full Table")
    display_df = cohorts_df[[
        "cohort_week", "cohort_size",
        "returned_d7", "d7_rate_pct",
        "returned_d30", "d30_rate_pct",
    ]].rename(columns={
        "cohort_week": "Cohort Week", "cohort_size": "Size",
        "returned_d7": "Bought day 1-7", "d7_rate_pct": "Day 1-7 %",
        "returned_d30": "Bought day 1-30", "d30_rate_pct": "Day 1-30 %",
    })
    rate_cols = ["Day 1-7 %", "Day 1-30 %"]
    st.dataframe(
        display_df.style
        .background_gradient(subset=rate_cols, cmap="Blues")
        .format("{:.2f}", subset=rate_cols, na_rep="–"),
        use_container_width=True, hide_index=True,
    )
    n_incomplete = int((~cohorts_df["d30_complete"].astype(bool)).sum())
    st.caption(
        "A rate is blank (–) when the cohort cannot be observed for the full window. "
        f"{n_incomplete} of {len(cohorts_df)} cohorts are incomplete for day 1-30. "
        "A 60-day window is not observable in two months of data, so it is not shown. "
        "The first cohort (week of 2019-09-30) is left-censored: the data starts on Oct 1, so users "
        "who were already active look new and its size is inflated. "
        "Most day 1-30 purchasers are first-time buyers: 3,000 of 3,885 (77%) made their "
        "first-ever purchase on that later day."
    )


# ===========================================================================
# TAB 5 — RETENTION
# ===========================================================================

with tab_retention:
    st.title("Retention & Repeat Purchase")

    activity = q.get_buyer_activity().iloc[0]

    st.markdown("### Buyer Activity After First Purchase")
    c1, c2, c3 = st.columns(3)
    c1.metric("Buyers with a full 30-day window", f"{int(activity['first_time_buyers']):,}")
    c2.metric(
        "Return visit within 7 days", f"{float(activity['active_d7_pct'])}%",
        help="Any event in a different session that starts at least 24 hours after the first purchase.",
    )
    c3.metric(
        "Return visit within 30 days", f"{float(activity['active_d30_pct'])}%",
        help="Any event in a different session that starts at least 24 hours after the first purchase.",
    )

    st.divider()
    st.markdown("### Repeat purchase within 30 days (new session, 24h+ after the first purchase), by first-purchase price band")

    repeat_df = q.get_repeat_rates().copy()
    repeat_df["label"] = repeat_df["first_purchase_band"].map(BAND_LABELS).fillna(
        repeat_df["first_purchase_band"]
    )

    col1, col2 = st.columns([2, 1])
    with col1:
        fig_r = px.bar(
            repeat_df, x="label", y="repeat_rate_pct",
            color="label", color_discrete_sequence=PALETTE,
            labels={"label": "First Purchase Band", "repeat_rate_pct": "Repeat purchase within 30d (%)"},
            text="repeat_rate_pct",
        )
        fig_r.update_traces(texttemplate="%{text}%", textposition="outside")
        fig_r.update_layout(showlegend=False, height=360, yaxis=dict(range=[0, float(repeat_df["repeat_rate_pct"].max()) * 1.25]))
        st.plotly_chart(fig_r, use_container_width=True)

    with col2:
        st.dataframe(
            repeat_df[["label", "first_time_buyers", "returned_buyers", "repeat_rate_pct"]].rename(
                columns={
                    "label": "Band", "first_time_buyers": "Buyers (n)",
                    "returned_buyers": "Repeated", "repeat_rate_pct": "Rate %",
                }
            ),
            use_container_width=True, hide_index=True,
        )

    top = repeat_df.sort_values("repeat_rate_pct", ascending=False)
    hi, lo = top.iloc[0], top.iloc[-1]
    small = repeat_df.sort_values("first_time_buyers").iloc[0]
    st.caption(
        f"Base: buyers with a full 30-day window after their first purchase. A repeat or return must be "
        "in a new session starting at least 24 hours after it, because the source splits one shopping "
        "trip into several sessions (about 20% of buyers have another session within an hour). "
        f"Highest repeat rate: {hi['label']} ({hi['repeat_rate_pct']}%, n={int(hi['first_time_buyers']):,}); "
        f"lowest: {lo['label']} ({lo['repeat_rate_pct']}%, n={int(lo['first_time_buyers']):,}). "
        f"{small['label']} has few buyers (n={int(small['first_time_buyers']):,}), "
        "so its rate is imprecise."
    )


# ===========================================================================
# TAB 6 — REVENUE
# ===========================================================================

with tab_revenue:
    st.title("Revenue Segmentation")

    st.markdown("### Revenue per Buyer & Avg Item Price by Price Band")
    st.caption(
        "Revenue per buyer = total spend ÷ buyers in the band (non-buyers excluded) · "
        "Avg item price = revenue ÷ purchase events (each event is one item, not one order)"
    )
    arpu_df = q.get_arpu_by_band().copy()
    arpu_df["label"] = arpu_df["price_band"].map(BAND_LABELS).fillna(arpu_df["price_band"])

    col1, col2 = st.columns(2)
    with col1:
        fig_arpu = px.bar(
            arpu_df, x="label", y="revenue_per_buyer", title="Revenue per buyer",
            color="label", color_discrete_sequence=PALETTE,
            labels={"label": "Price Band", "revenue_per_buyer": "Revenue per buyer ($)"}, text="revenue_per_buyer",
        )
        fig_arpu.update_traces(texttemplate="$%{text:,.0f}", textposition="outside")
        fig_arpu.update_layout(showlegend=False, height=340)
        st.plotly_chart(fig_arpu, use_container_width=True)

    with col2:
        fig_aov = px.bar(
            arpu_df, x="label", y="avg_item_price", title="Avg item price",
            color="label", color_discrete_sequence=PALETTE,
            labels={"label": "Price Band", "avg_item_price": "Avg item price ($)"}, text="avg_item_price",
        )
        fig_aov.update_traces(texttemplate="$%{text:,.0f}", textposition="outside")
        fig_aov.update_layout(showlegend=False, height=340)
        st.plotly_chart(fig_aov, use_container_width=True)

    st.divider()
    st.markdown("### Revenue per Buyer by Product Category")
    cat_df = q.get_arpu_by_category().copy()
    cat_df = cat_df[cat_df["category"] != "(no category)"].head(10)

    fig_cat = px.bar(
        cat_df.sort_values("revenue_per_buyer", ascending=True),
        x="revenue_per_buyer", y="category", orientation="h",
        color="total_revenue", color_continuous_scale="Blues",
        labels={"revenue_per_buyer": "Revenue per buyer ($)", "category": "Category", "total_revenue": "Revenue ($)"},
        text="revenue_per_buyer",
    )
    fig_cat.update_traces(texttemplate="$%{text:,.0f}", textposition="outside")
    fig_cat.update_layout(height=380)
    st.plotly_chart(fig_cat, use_container_width=True)
    all_cat = q.get_arpu_by_category()
    top_cat = all_cat.sort_values("total_revenue", ascending=False).iloc[0]
    top_cat_share = 100 * top_cat["total_revenue"] / all_cat["total_revenue"].sum()
    st.caption(
        f"One category ({top_cat['category']}) provides most of the revenue: {top_cat_share:.1f}% "
        "of total revenue across all categories."
    )

    st.divider()
    st.markdown("### Revenue Concentration — Who Drives the Most Spend?")
    quint_df = q.get_quintiles().copy()
    quint_df["label"] = quint_df["quintile"].map({
        1: "Top 20%", 2: "2nd 20%", 3: "3rd 20%", 4: "4th 20%", 5: "Bottom 20%"
    })

    col1, col2 = st.columns([1, 1])
    with col1:
        fig_pie = px.pie(
            quint_df, values="revenue", names="label",
            color_discrete_sequence=PALETTE, hole=0.45,
        )
        fig_pie.update_traces(textinfo="percent+label")
        fig_pie.update_layout(height=360, showlegend=False)
        st.plotly_chart(fig_pie, use_container_width=True)

    with col2:
        st.write("")
        st.write("")
        st.dataframe(
            quint_df[["label", "users", "revenue", "revenue_pct"]].rename(
                columns={
                    "label": "Segment", "users": "Users",
                    "revenue": "Revenue ($)", "revenue_pct": "Share %",
                }
            ),
            use_container_width=True, hide_index=True,
        )
        top_share = float(quint_df.loc[quint_df["quintile"] == 1, "revenue_pct"].iloc[0])
        st.info(f"Top 20% of buyers drive **{top_share:.1f}%** of total revenue.")


# ===========================================================================
# DATA SOURCE BANNER (rendered at the top via the container created above)
# ===========================================================================

_sources, _failures = q.data_status()
with banner:
    if _failures:
        details = "; ".join(f"{name}: {msg}" for name, msg in sorted(_failures.items()))
        st.warning(
            f"Database query failed for {len(_failures)} query(ies), using saved CSV exports instead. "
            f"{details}"
        )
    if "csv" in _sources:
        st.info(
            "This dashboard is showing saved sample exports from `dashboard/data/` (generated from "
            "the full pipeline, 2019-10-01 to 2019-11-30 data (1% user sample), regenerated with "
            "`dashboard/export_data.py`). No live database is connected."
        )
    elif "db" in _sources:
        st.caption("Data source: live PostgreSQL database.")
