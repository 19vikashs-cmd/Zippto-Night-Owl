"""Streamlit dashboard for Zippto Night Owl."""
from pathlib import Path
import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
LAUNCH = pd.Timestamp("2026-09-28")
NIGHT_STORE_COST = 2300.0

st.set_page_config(page_title="Zippto Night Owl", layout="wide")
st.title("Zippto Night Owl | Night delivery economics")
st.caption("Delivered, non-test orders since 28 Sep 2026 • IST • refunds linked to original orders")

file = DATA / "cleaned_since_launch.csv"
if not file.exists():
    st.error("Processed data not found. Run `python analysis.py` first.")
    st.stop()

df = pd.read_csv(file, parse_dates=["created_at_ist", "date"])
stores = pd.read_csv(DATA / "stores.csv")
if df.empty:
    st.warning("The processed dataset is empty.")
    st.stop()

cities = sorted(df["city_clean"].dropna().unique().tolist())
weeks = sorted(df["week"].dropna().astype(int).unique().tolist())
groups = [g for g in ["free_delivery", "control"] if g in df["experiment_group"].dropna().unique()]

with st.sidebar:
    st.header("Filters")
    selected_cities = st.multiselect("City", cities, default=cities)
    selected_bands = st.multiselect("Hour band", ["night", "day"], default=["night", "day"])
    selected_weeks = st.multiselect("Launch week", weeks, default=weeks)
    selected_groups = st.multiselect("Experiment group", groups, default=groups)

# Use the calendar, not observed order dates, to count every selected store-night.
max_date = df["date"].max().normalize()
selected_dates = set()
for wk in selected_weeks:
    start = LAUNCH + pd.Timedelta(days=7 * (int(wk) - 1))
    end = min(start + pd.Timedelta(days=6), max_date)
    if start <= end:
        selected_dates.update(pd.date_range(start, end, freq="D"))

base = df[
    df["city_clean"].isin(selected_cities) &
    df["week"].isin(selected_weeks)
].copy()
selected_all_night = base[base["band"] == "night"]
filtered = base[
    base["band"].isin(selected_bands) &
    base["experiment_group"].isin(selected_groups)
].copy()
selected_night = filtered[filtered["band"] == "night"]

if not selected_cities or not selected_weeks or not selected_bands or not selected_groups:
    st.info("Select at least one city, week, hour band and experiment group.")
    st.stop()
if filtered.empty:
    st.warning("No orders match the selected filters. Store-night costs are still counted for the selected calendar period.")

# Fixed store cost is incurred on every enabled store-night, even with zero orders.
store_counts = stores[stores["night_enabled"].astype(bool)].groupby("city").size().to_dict()
calendar_nights = len(selected_dates)
fixed_cost_all_selected_cities = sum(store_counts.get(c, 0) for c in selected_cities) * calendar_nights * NIGHT_STORE_COST

# If only one experiment arm is selected, allocate fixed costs to that arm by its share of night orders.
selected_group_share = len(selected_night) / len(selected_all_night) if len(selected_all_night) else 0.0
allocated_fixed_cost = fixed_cost_all_selected_cities * selected_group_share

if not filtered.empty:
    net_revenue = filtered["net_revenue"].sum()
    variable_cost = filtered["rider_cost"].sum() + filtered["packaging_cost"].sum()
    contribution = net_revenue - variable_cost - allocated_fixed_cost
    order_count = len(filtered)
    aov = filtered["gmv"].mean()
    on_time = filtered["on_time"].astype(bool).mean() * 100
else:
    net_revenue = variable_cost = contribution = aov = on_time = 0.0
    order_count = 0

night_customers = selected_night.groupby("customer_id").size()
repeat_rate = night_customers.ge(2).mean() * 100 if len(night_customers) else 0.0

st.caption(
    f"Selected calendar period: {calendar_nights} nights • "
    f"Enabled-store fixed cost before experiment-arm allocation: ₹{fixed_cost_all_selected_cities:,.0f} • "
    f"Allocated fixed cost: ₹{allocated_fixed_cost:,.0f}"
)

kpis = st.columns(6)
kpis[0].metric("Delivered orders", f"{order_count:,}")
kpis[1].metric("GMV", f"₹{filtered['gmv'].sum():,.0f}" if order_count else "₹0")
kpis[2].metric("AOV (GMV)", f"₹{aov:,.2f}" if order_count else "—")
kpis[3].metric("Contribution / order", f"₹{contribution / order_count:,.2f}" if order_count else "—")
kpis[4].metric("On-time", f"{on_time:.1f}%" if order_count else "—")
kpis[5].metric("Night repeat", f"{repeat_rate:.1f}%")

left, right = st.columns(2)
with left:
    st.subheader("Orders by launch week")
    weekly = filtered.groupby(["week", "band"], as_index=False).agg(orders=("order_id", "count"))
    if not weekly.empty:
        st.plotly_chart(px.bar(weekly, x="week", y="orders", color="band", barmode="group"), use_container_width=True)
with right:
    st.subheader("Orders by city")
    city_mix = filtered.groupby(["city_clean", "band"], as_index=False).agg(orders=("order_id", "count"))
    if not city_mix.empty:
        st.plotly_chart(px.bar(city_mix, x="city_clean", y="orders", color="band", barmode="group"), use_container_width=True)

st.subheader("Contribution margin by city and hour band")
margin = filtered.groupby(["city_clean", "band"], as_index=False).agg(
    orders=("order_id", "count"), net_revenue=("net_revenue", "sum"),
    rider_cost=("rider_cost", "sum"), packaging=("packaging_cost", "sum")
)
margin["variable_cm"] = margin["net_revenue"] - margin["rider_cost"] - margin["packaging"]
margin["allocated_store_cost"] = 0.0
for idx, row in margin.iterrows():
    if row["band"] != "night":
        continue
    city_all_night = selected_all_night[selected_all_night["city_clean"] == row["city_clean"]]
    city_selected_night = selected_night[selected_night["city_clean"] == row["city_clean"]]
    share = len(city_selected_night) / len(city_all_night) if len(city_all_night) else 0.0
    city_fixed = store_counts.get(row["city_clean"], 0) * calendar_nights * NIGHT_STORE_COST
    margin.loc[idx, "allocated_store_cost"] = city_fixed * share
margin["contribution_margin"] = margin["variable_cm"] - margin["allocated_store_cost"]
margin["cm_per_order"] = margin["contribution_margin"] / margin["orders"]
st.dataframe(margin, use_container_width=True, hide_index=True)

st.subheader("Experiment readout")
summary_path = DATA / "experiment_group_summary.csv"
if summary_path.exists():
    exp_summary = pd.read_csv(summary_path)
    st.dataframe(exp_summary, use_container_width=True, hide_index=True)
else:
    st.info("Run `python experiment_readout.py` to create the experiment summary.")

st.subheader("Order-level drill-down")
show_cols = ["order_id", "customer_id", "city_clean", "created_at_ist", "band", "week",
             "experiment_group", "gmv", "discount", "delivery_fee", "refund_gmv", "on_time",
             "contribution_margin_full_loaded"]
st.dataframe(filtered[show_cols].sort_values("created_at_ist", ascending=False), use_container_width=True, hide_index=True)
st.download_button("Download filtered orders", filtered.to_csv(index=False).encode("utf-8"),
                   "zippto_filtered_orders.csv", "text/csv")

st.subheader("Data-quality audit")
audit_path = DATA / "data_quality_audit.csv"
if audit_path.exists():
    st.dataframe(pd.read_csv(audit_path), use_container_width=True, hide_index=True)
