
"""Privacy-safe Streamlit dashboard for Zippto Night Owl."""

from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

LAUNCH = pd.Timestamp("2026-09-28")
NIGHT_STORE_COST = 2300.0

st.set_page_config(page_title="Zippto Night Owl", layout="wide")

st.title("Zippto Night Owl | Night delivery economics")
st.caption(
    "Delivered, non-test orders since 28 Sep 2026 | IST | "
    "Refunds linked to original orders"
)

# Load privacy-safe aggregate data
summary_path = DATA / "dashboard_summary.csv"

if not summary_path.exists():
    st.error("Dashboard data not found. Run prepare_dashboard_data.py first.")
    st.stop()

df = pd.read_csv(summary_path)
stores = pd.read_csv(DATA / "stores.csv")
exp_path = DATA / "experiment_group_summary.csv"
audit_path = DATA / "data_quality_audit.csv"
weekly_path = DATA / "weekly_experiment.csv"

if df.empty:
    st.warning("The dashboard dataset is empty.")
    st.stop()

# Clean types
df["week"] = pd.to_numeric(df["week"], errors="coerce").astype(int)

stores["night_enabled"] = (
    stores["night_enabled"]
    .astype(str)
    .str.strip()
    .str.lower()
    .isin(["true", "1", "yes", "y"])
)

cities = sorted(df["city_clean"].dropna().unique().tolist())
weeks = sorted(df["week"].dropna().unique().tolist())
groups = [
    g for g in ["free_delivery", "control"]
    if g in df["experiment_group"].dropna().unique()
]

# Sidebar filters
with st.sidebar:
    st.header("Filters")

    selected_cities = st.multiselect(
        "City", cities, default=cities
    )

    selected_bands = st.multiselect(
        "Hour band", ["night", "day"], default=["night", "day"]
    )

    selected_weeks = st.multiselect(
        "Launch week", weeks, default=weeks
    )

    selected_groups = st.multiselect(
        "Experiment group", groups, default=groups
    )

if not selected_cities or not selected_bands or not selected_weeks or not selected_groups:
    st.info("Select at least one city, hour band, week and experiment group.")
    st.stop()

# Calculate selected calendar nights
max_week = int(df["week"].max())
max_date = LAUNCH + pd.Timedelta(days=(7 * max_week) - 1)

selected_dates = set()

for week in selected_weeks:
    start = LAUNCH + pd.Timedelta(days=7 * (int(week) - 1))
    end = min(start + pd.Timedelta(days=6), max_date)

    if start <= end:
        selected_dates.update(
            pd.date_range(start, end, freq="D")
        )

calendar_nights = len(selected_dates)

# Apply filters
base = df[
    df["city_clean"].isin(selected_cities)
    & df["week"].isin(selected_weeks)
].copy()

selected_all_night = base[base["band"] == "night"]

filtered = base[
    base["band"].isin(selected_bands)
    & base["experiment_group"].isin(selected_groups)
].copy()

selected_night = filtered[filtered["band"] == "night"]

if filtered.empty:
    st.warning("No orders match the selected filters.")

# Fixed store costs
store_counts = (
    stores[stores["night_enabled"]]
    .groupby("city")
    .size()
    .to_dict()
)

fixed_cost_all = sum(
    store_counts.get(city, 0)
    for city in selected_cities
) * calendar_nights * NIGHT_STORE_COST

# Allocate fixed cost based on selected experiment group's share
# of night orders, using all experiment groups as the denominator.
all_night_orders = selected_all_night["orders"].sum()
selected_night_orders = selected_night["orders"].sum()

group_share = (
    selected_night_orders / all_night_orders
    if all_night_orders else 0
)

allocated_fixed_cost = fixed_cost_all * group_share

# KPI calculations
orders = filtered["orders"].sum()
gmv = filtered["gmv"].sum()
net_revenue = filtered["net_revenue"].sum()

variable_cost = (
    filtered["rider_cost"].sum()
    + filtered["packaging_cost"].sum()
)

contribution = net_revenue - variable_cost - allocated_fixed_cost

on_time_orders = filtered["on_time_orders"].sum()

on_time_pct = (
    on_time_orders / orders * 100
    if orders else 0
)

aov = gmv / orders if orders else 0

night_orders = selected_night["orders"].sum()

st.caption(
    f"Selected calendar period: {calendar_nights} nights | "
    f"Enabled-store fixed cost: Rs. {fixed_cost_all:,.0f} | "
    f"Allocated fixed cost: Rs. {allocated_fixed_cost:,.0f}"
)

kpis = st.columns(6)

kpis[0].metric("Delivered orders", f"{orders:,.0f}")
kpis[1].metric("GMV", f"Rs. {gmv:,.0f}")
kpis[2].metric("AOV (GMV)", f"Rs. {aov:,.2f}")
kpis[3].metric(
    "Contribution / order",
    f"Rs. {contribution / orders:,.2f}" if orders else "N/A"
)
kpis[4].metric("On-time", f"{on_time_pct:.1f}%")
kpis[5].metric("Night orders", f"{night_orders:,.0f}")

# Weekly and city charts
left, right = st.columns(2)

with left:
    st.subheader("Orders by launch week")

    weekly = (
        filtered.groupby(["week", "band"], as_index=False)
        ["orders"].sum()
    )

    if not weekly.empty:
        st.plotly_chart(
            px.bar(
                weekly,
                x="week",
                y="orders",
                color="band",
                barmode="group",
                labels={"week": "Launch week", "orders": "Orders"}
            ),
            use_container_width=True
        )

with right:
    st.subheader("Orders by city")

    city_mix = (
        filtered.groupby(["city_clean", "band"], as_index=False)
        ["orders"].sum()
    )

    if not city_mix.empty:
        st.plotly_chart(
            px.bar(
                city_mix,
                x="city_clean",
                y="orders",
                color="band",
                barmode="group",
                labels={"city_clean": "City", "orders": "Orders"}
            ),
            use_container_width=True
        )

# Contribution margin by city and hour band
st.subheader("Contribution margin by city and hour band")

margin = (
    filtered.groupby(["city_clean", "band"], as_index=False)
    .agg(
        orders=("orders", "sum"),
        net_revenue=("net_revenue", "sum"),
        rider_cost=("rider_cost", "sum"),
        packaging=("packaging_cost", "sum")
    )
)

margin["variable_cm"] = (
    margin["net_revenue"]
    - margin["rider_cost"]
    - margin["packaging"]
)

margin["allocated_store_cost"] = 0.0

for idx, row in margin.iterrows():
    if row["band"] != "night":
        continue

    city_all_night = selected_all_night[
        selected_all_night["city_clean"] == row["city_clean"]
    ]["orders"].sum()

    city_selected_night = selected_night[
        selected_night["city_clean"] == row["city_clean"]
    ]["orders"].sum()

    share = (
        city_selected_night / city_all_night
        if city_all_night else 0
    )

    city_fixed_cost = (
        store_counts.get(row["city_clean"], 0)
        * calendar_nights
        * NIGHT_STORE_COST
    )

    margin.loc[idx, "allocated_store_cost"] = city_fixed_cost * share

margin["contribution_margin"] = (
    margin["variable_cm"] - margin["allocated_store_cost"]
)

margin["cm_per_order"] = (
    margin["contribution_margin"] / margin["orders"]
)

st.dataframe(
    margin.round(2),
    use_container_width=True,
    hide_index=True
)

# Experiment results
st.subheader("Experiment readout")

if exp_path.exists():
    exp_summary = pd.read_csv(exp_path)
    st.dataframe(
        exp_summary.round(3),
        use_container_width=True,
        hide_index=True
    )

# Weekly experiment trend
if weekly_path.exists():
    st.subheader("Weekly free-delivery experiment trend")

    weekly_exp = pd.read_csv(weekly_path)

    st.plotly_chart(
        px.line(
            weekly_exp,
            x="week",
            y="lift_pct",
            markers=True,
            labels={
                "week": "Launch week",
                "lift_pct": "Frequency lift (%)"
            }
        ),
        use_container_width=True
    )

# Aggregate drill-down instead of individual orders
st.subheader("Aggregate performance drill-down")

display_cols = [
    "city_clean",
    "band",
    "week",
    "experiment_group",
    "orders",
    "gmv",
    "net_revenue",
    "rider_cost",
    "packaging_cost",
    "on_time_orders"
]

st.dataframe(
    filtered[display_cols].sort_values(
        ["week", "city_clean", "band"]
    ),
    use_container_width=True,
    hide_index=True
)

st.download_button(
    "Download filtered aggregate data",
    filtered[display_cols].to_csv(index=False).encode("utf-8"),
    "zippto_filtered_aggregate_data.csv",
    "text/csv"
)

# Data quality audit
st.subheader("Data-quality audit")

if audit_path.exists():
    audit = pd.read_csv(audit_path)
    st.dataframe(
        audit,
        use_container_width=True,
        hide_index=True
    )

st.caption(
    "Privacy note: This public dashboard displays aggregated data only. "
    "Individual order and customer records are not displayed or downloadable."
)
