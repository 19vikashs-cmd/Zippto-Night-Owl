
"""Reproducible Zippto Night Owl cleaning and analysis pipeline."""

from pathlib import Path
import json
import zipfile

import pandas as pd
import numpy as np


# ============================================================
# 1. PATHS AND CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SOURCE_ZIP = DATA / "source_dataset.zip"
EXTRACT = DATA / "source"

LAUNCH = pd.Timestamp("2026-09-28 00:00:00")

DATA.mkdir(exist_ok=True)
EXTRACT.mkdir(exist_ok=True)

with zipfile.ZipFile(SOURCE_ZIP) as zf:
    zf.extractall(EXTRACT)


# ============================================================
# 2. LOAD SOURCE DATA
# ============================================================

raw = pd.read_csv(EXTRACT / "orders.csv")
stores = pd.read_csv(EXTRACT / "stores.csv")
assignments = pd.read_csv(EXTRACT / "experiment_assignment.csv")

with open(EXTRACT / "cost_sheet.json", encoding="utf-8") as f:
    costs = json.load(f)

rider_costs = (
    pd.read_csv(EXTRACT / "cost_rider_by_hour.csv")
    .set_index("hour")["rider_cost_per_order"]
)


# ============================================================
# 3. DATA TYPE CLEANING
# ============================================================

def to_bool(series):
    """Safely convert common boolean representations."""
    return (
        series.astype(str)
        .str.strip()
        .str.lower()
        .isin(["true", "1", "yes", "y"])
    )


raw["is_test"] = to_bool(raw["is_test"])
stores["night_enabled"] = to_bool(stores["night_enabled"])

raw["gmv"] = pd.to_numeric(raw["gmv"], errors="coerce").fillna(0)
raw["discount"] = pd.to_numeric(
    raw["discount"], errors="coerce"
).fillna(0)

raw["utc_stamped"] = (
    raw["created_at"].astype(str).str.endswith("Z")
)

# Legacy POS timestamps are UTC.
# App timestamps are already IST.
raw["created_at_ist"] = pd.to_datetime(
    raw["created_at"].astype(str).str.replace(
        "Z", "", regex=False
    ),
    format="mixed",
    errors="coerce"
)

raw.loc[raw["utc_stamped"], "created_at_ist"] += (
    pd.Timedelta(hours=5, minutes=30)
)


# ============================================================
# 4. RAW DATA QUALITY COUNTS
# ============================================================

raw_row_count = len(raw)

utc_rows = int(raw["utc_stamped"].sum())

invalid_timestamp_rows = int(
    raw["created_at_ist"].isna().sum()
)

test_rows_raw = int(raw["is_test"].sum())

status_before = raw["status"].value_counts().to_dict()

delivered_before = status_before.get("DELIVERED", 0)
cancelled_before = status_before.get("CANCELLED", 0)
refunded_before = status_before.get("REFUNDED", 0)


# ============================================================
# 5. CITY SPELLING AUDIT
# ============================================================

city_master = stores[
    ["store_id", "city"]
].rename(columns={"city": "city_clean"})

city_comparison = raw[
    ["store_id", "city"]
].merge(
    city_master,
    on="store_id",
    how="left",
    validate="many_to_one"
)

raw_city_normalized = (
    city_comparison["city"].fillna("").astype(str)
    .str.strip().str.lower()
)

master_city_normalized = (
    city_comparison["city_clean"].fillna("").astype(str)
    .str.strip().str.lower()
)

city_correction_rows_raw = int(
    (raw_city_normalized != master_city_normalized).sum()
)

# These corrections will be applied using the store master below.


# ============================================================
# 6. DUPLICATE HANDLING
# ============================================================

exact_duplicate_rows = int(raw.duplicated().sum())

# Prefer app records when multiple sources contain the same order.
raw["source_rank"] = (
    raw["source_system"]
    .map({"app": 0, "legacy_pos": 1})
    .fillna(2)
)

raw = raw.sort_values(
    ["order_id", "source_rank"]
).copy()

raw_unique = raw.drop_duplicates(
    "order_id", keep="first"
).copy()

unique_order_ids = raw_unique["order_id"].nunique()

duplicate_order_rows_removed = (
    len(raw) - unique_order_ids
)

# Exact duplicates are included within duplicate order-ID removals.
# Do not add these two counts together.


# ============================================================
# 7. CITY STANDARDIZATION
# ============================================================

raw_unique = raw_unique.merge(
    stores[
        ["store_id", "city", "night_enabled"]
    ].rename(columns={"city": "city_clean"}),
    on="store_id",
    how="left",
    validate="many_to_one"
)

city_corrections_after_dedup = int(
    (
        raw_unique["city"].fillna("").astype(str)
        .str.strip().str.lower()
        != raw_unique["city_clean"].fillna("").astype(str)
        .str.strip().str.lower()
    ).sum()
)

unmatched_store_rows = int(
    raw_unique["city_clean"].isna().sum()
)


# ============================================================
# 8. TEST ORDER EXCLUSION
# ============================================================

test_orders_unique = int(raw_unique["is_test"].sum())

analysis_orders = raw_unique[
    ~raw_unique["is_test"]
].copy()


# ============================================================
# 9. REFUND LINKAGE
# ============================================================

refund_rows = analysis_orders[
    analysis_orders["status"] == "REFUNDED"
].copy()

refund_rows["base_order_id"] = (
    refund_rows["order_id"]
    .astype(str)
    .str.replace(r"-R$", "", regex=True)
)

refund_map = (
    refund_rows.groupby("base_order_id")["gmv"]
    .sum()
)

refund_rows_raw = int(
    (raw["status"] == "REFUNDED").sum()
)

negative_refund_rows = int(
    (refund_rows["gmv"] < 0).sum()
)

# Delivered orders form the analysis population.
delivered = analysis_orders[
    analysis_orders["status"] == "DELIVERED"
].copy()

delivered["refund_gmv"] = (
    delivered["order_id"]
    .map(refund_map)
    .fillna(0.0)
)

matched_refund_rows = int(
    refund_rows["base_order_id"]
    .isin(delivered["order_id"]).sum()
)

unmatched_refund_rows = (
    len(refund_rows) - matched_refund_rows
)


# ============================================================
# 10. DELIVERED ORDERS SINCE LAUNCH
# ============================================================

since = delivered[
    delivered["created_at_ist"] >= LAUNCH
].copy()

since["hour"] = since["created_at_ist"].dt.hour

since["band"] = np.where(
    since["hour"].between(0, 3),
    "night",
    "day"
)

since["date"] = (
    since["created_at_ist"].dt.normalize()
)

since["week"] = (
    (since["date"] - LAUNCH).dt.days // 7
) + 1

since["rider_cost"] = (
    since["hour"].map(rider_costs)
)

since["packaging_cost"] = float(
    costs["packaging_cost_per_order"]
)

# Refunds are negative rows, so add them to original GMV.
since["net_gmv"] = (
    since["gmv"] + since["refund_gmv"]
)

# Net revenue after discounts.
since["net_revenue"] = (
    float(costs["gross_margin_on_goods"])
    * (
        since["gmv"]
        - since["discount"]
        + since["refund_gmv"]
    )
    + since["delivery_fee"]
)

since["on_time"] = (
    since["delivered_minutes"]
    <= since["promised_minutes"]
)

night = since[
    since["band"] == "night"
].copy()


# ============================================================
# 11. NIGHT STORE FIXED COST ALLOCATION
# ============================================================

last_service_date = (
    since["created_at_ist"].max().normalize()
)

night_count = len(
    pd.date_range(
        LAUNCH.normalize(),
        last_service_date,
        freq="D"
    )
)

enabled_stores = stores[
    stores["night_enabled"]
].copy()

night_store_cost = float(
    costs["night_store_cost_per_store_per_night_inr"]
)

fixed_store_cost = (
    len(enabled_stores)
    * night_count
    * night_store_cost
)

active_store_nights = int(
    night[
        ["store_id", "date"]
    ].drop_duplicates().shape[0]
)

expected_store_nights = (
    len(enabled_stores) * night_count
)

empty_store_nights = (
    expected_store_nights - active_store_nights
)

store_cost_per_night_order = (
    fixed_store_cost / max(len(night), 1)
)

since["store_cost_per_order_full_period"] = np.where(
    since["band"] == "night",
    store_cost_per_night_order,
    0.0
)


# ============================================================
# 12. CONTRIBUTION MARGIN
# ============================================================

since["contribution_margin_full_loaded"] = (
    since["net_revenue"]
    - since["rider_cost"]
    - since["packaging_cost"]
    - since["store_cost_per_order_full_period"]
)


# ============================================================
# 13. EXPERIMENT GROUP
# ============================================================

customer_groups = (
    assignments.drop_duplicates("customer_id")
    .set_index("customer_id")["experiment_group"]
)

since["experiment_group"] = (
    since["customer_id"].map(customer_groups)
)


# ============================================================
# 14. DETAILED DATA QUALITY AUDIT
# ============================================================

status_after = raw_unique[
    "status"
].value_counts().to_dict()

delivered_after = status_after.get("DELIVERED", 0)
cancelled_after = status_after.get("CANCELLED", 0)
refunded_after = status_after.get("REFUNDED", 0)

quality_checks = [
    ("raw_order_rows", raw_row_count),
    ("exact_duplicate_rows", exact_duplicate_rows),
    ("duplicate_order_rows_removed", duplicate_order_rows_removed),
    ("unique_order_ids_after_dedup", unique_order_ids),

    ("utc_stamped_raw_rows", utc_rows),
    ("invalid_timestamp_rows", invalid_timestamp_rows),

    ("test_order_rows_raw", test_rows_raw),
    ("unique_test_orders_excluded", test_orders_unique),

    ("city_spelling_correction_rows_raw", city_correction_rows_raw),
    ("city_spelling_correction_rows_after_dedup", city_corrections_after_dedup),
    ("unmatched_store_rows_after_dedup", unmatched_store_rows),

    ("delivered_rows_before_dedup", delivered_before),
    ("delivered_rows_after_dedup", delivered_after),

    ("cancelled_rows_before_dedup", cancelled_before),
    ("cancelled_rows_after_dedup", cancelled_after),

    ("refunded_rows_before_dedup", refunded_before),
    ("refunded_rows_after_dedup", refunded_after),

    ("refund_rows_raw", refund_rows_raw),
    ("refund_rows_after_test_exclusion", len(refund_rows)),
    ("negative_refund_rows", negative_refund_rows),
    ("refund_rows_linked_to_delivered_orders", matched_refund_rows),
    ("unmatched_refund_rows", unmatched_refund_rows),

    ("delivered_non_test_all_weeks", len(delivered)),
    ("delivered_since_launch", len(since)),
    ("night_delivered_since_launch", len(night)),
    ("day_delivered_since_launch", int((since["band"] == "day").sum())),

    ("night_enabled_stores", len(enabled_stores)),
    ("launch_nights_costed", night_count),
    ("launch_store_nights_costed", expected_store_nights),
    ("active_store_nights_with_orders", active_store_nights),
    ("empty_store_nights", empty_store_nights),

    ("total_night_store_fixed_cost_inr", fixed_store_cost),
]

quality = pd.DataFrame(
    quality_checks,
    columns=["check", "value"]
)

quality.to_csv(
    DATA / "data_quality_audit.csv",
    index=False
)


# ============================================================
# 15. EXPORT CLEANED DATA
# ============================================================

since.to_csv(
    DATA / "cleaned_since_launch.csv",
    index=False
)

stores.to_csv(
    DATA / "stores.csv",
    index=False
)


# ============================================================
# 16. CITY-WISE NET GMV
# ============================================================

city_gmv = (
    since.groupby("city_clean", as_index=False)
    ["net_gmv"].sum()
    .sort_values("net_gmv", ascending=False)
)

city_gmv.to_csv(
    DATA / "city_net_gmv.csv",
    index=False
)


# ============================================================
# 17. CITY-WISE NIGHT CONTRIBUTION MARGIN
# ============================================================

city_night = night.groupby(
    "city_clean"
).agg(
    orders=("order_id", "count"),
    variable_cm=("net_revenue", "sum")
)

city_night["variable_cm"] -= (
    night.groupby("city_clean")["rider_cost"].sum()
)

city_night["variable_cm"] -= (
    night.groupby("city_clean")["packaging_cost"].sum()
)

city_night["enabled_stores"] = (
    city_night.index
    .map(enabled_stores.groupby("city").size())
    .fillna(0)
)

city_night["store_cost"] = (
    city_night["enabled_stores"]
    * night_count
    * night_store_cost
)

city_night["contribution_margin"] = (
    city_night["variable_cm"]
    - city_night["store_cost"]
)

city_night["cm_per_order"] = (
    city_night["contribution_margin"]
    / city_night["orders"]
)

city_night.reset_index().to_csv(
    DATA / "city_night_margin.csv",
    index=False
)


# ============================================================
# 18. CITY AND HOUR-BAND ECONOMICS
# ============================================================

hour_margin = since.groupby(
    ["city_clean", "band"],
    as_index=False
).agg(
    orders=("order_id", "count"),
    net_revenue=("net_revenue", "sum"),
    rider_cost=("rider_cost", "sum"),
    packaging_cost=("packaging_cost", "sum")
)

hour_margin["variable_cm"] = (
    hour_margin["net_revenue"]
    - hour_margin["rider_cost"]
    - hour_margin["packaging_cost"]
)

hour_margin["store_cost"] = np.where(
    hour_margin["band"].eq("night"),
    hour_margin["city_clean"]
    .map(enabled_stores.groupby("city").size())
    .fillna(0)
    * night_count
    * night_store_cost,
    0.0
)

hour_margin["contribution_margin"] = (
    hour_margin["variable_cm"]
    - hour_margin["store_cost"]
)

hour_margin["cm_per_order"] = (
    hour_margin["contribution_margin"]
    / hour_margin["orders"]
)

hour_margin.to_csv(
    DATA / "city_hour_band_margin.csv",
    index=False
)


# ============================================================
# 19. PRINT FINAL RESULTS
# ============================================================

print("\n========== ZIPPT0 DATA ANALYSIS ==========")

print(f"Raw rows: {raw_row_count:,}")
print(f"Exact duplicate rows: {exact_duplicate_rows:,}")
print(f"Duplicate order rows removed: {duplicate_order_rows_removed:,}")
print(f"Unique orders after deduplication: {unique_order_ids:,}")

print(f"\nUTC timestamp rows: {utc_rows:,}")
print(f"Invalid timestamp rows: {invalid_timestamp_rows:,}")

print(f"\nTest order rows: {test_rows_raw:,}")
print(f"Unique test orders excluded: {test_orders_unique:,}")

print(f"\nCity corrections (raw rows): {city_correction_rows_raw:,}")
print(f"City corrections (after dedup): {city_corrections_after_dedup:,}")
print(f"Unmatched store rows: {unmatched_store_rows:,}")

print(f"\nDelivered before dedup: {delivered_before:,}")
print(f"Delivered after dedup: {delivered_after:,}")
print(f"Delivered non-test orders, all weeks: {len(delivered):,}")

print(f"\nRefund rows: {refund_rows_raw:,}")
print(f"Negative refund rows: {negative_refund_rows:,}")
print(f"Refund rows linked: {matched_refund_rows:,}")
print(f"Unmatched refund rows: {unmatched_refund_rows:,}")

print(f"\nDelivered orders since launch: {len(since):,}")
print(f"Night orders since launch: {len(night):,}")
print(
    f"Night share: "
    f"{len(night) / max(len(since), 1):.2%}"
)

print(f"\nLaunch nights costed: {night_count}")
print(f"Night store fixed cost: ₹{fixed_store_cost:,.0f}")

print(
    f"Active store-nights: {active_store_nights:,} / "
    f"{expected_store_nights:,}"
)

print(f"Empty store-nights: {empty_store_nights:,}")

print("\nGenerated files:")
print(DATA / "data_quality_audit.csv")
print(DATA / "cleaned_since_launch.csv")
print(DATA / "city_net_gmv.csv")
print(DATA / "city_night_margin.csv")
print(DATA / "city_hour_band_margin.csv")

print("\n========== ANALYSIS COMPLETED ==========")
