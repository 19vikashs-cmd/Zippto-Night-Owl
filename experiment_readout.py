"""User-level experiment analysis with confidence intervals and pre-period checks."""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
LAUNCH = pd.Timestamp("2026-09-28")
df = pd.read_csv(DATA / "cleaned_since_launch.csv", parse_dates=["created_at_ist"])
assignment = pd.read_csv(DATA / "source" / "experiment_assignment.csv").drop_duplicates("customer_id")
raw = pd.read_csv(DATA / "source" / "orders.csv")

# Recreate pre-launch delivered orders from the cleaned raw source using the same timezone rule.
raw["utc"] = raw["created_at"].astype(str).str.endswith("Z")
raw["created_at_ist"] = pd.to_datetime(raw["created_at"].astype(str).str.replace("Z", "", regex=False), format="mixed", errors="coerce")
raw.loc[raw["utc"], "created_at_ist"] += pd.Timedelta(hours=5, minutes=30)
raw["rank"] = raw["source_system"].map({"app": 0, "legacy_pos": 1}).fillna(2)
raw = raw.sort_values(["order_id", "rank"]).drop_duplicates("order_id")
pre = raw[(raw["status"] == "DELIVERED") & (~raw["is_test"].astype(bool)) & (raw["created_at_ist"] < LAUNCH)]
pre_user = pre.groupby("customer_id").agg(pre_orders=("order_id", "count"), pre_gmv=("gmv", "sum"))

night = df[df["band"] == "night"].copy()
user = assignment[["customer_id", "experiment_group"]].merge(
    night.groupby("customer_id").agg(
        night_orders=("order_id", "count"), night_gmv=("gmv", "sum"),
        variable_cm=("net_revenue", "sum")
    ).reset_index(), on="customer_id", how="left"
)
user = user.merge(night.groupby("customer_id")["rider_cost"].sum().rename("rider_cost"), on="customer_id", how="left")
user = user.merge(night.groupby("customer_id")["packaging_cost"].sum().rename("packaging_cost"), on="customer_id", how="left")
for col in ["night_orders", "night_gmv", "variable_cm", "rider_cost", "packaging_cost"]:
    user[col] = user[col].fillna(0.0)
user["converted"] = (user["night_orders"] > 0).astype(int)
user["variable_cm"] = user["variable_cm"] - user["rider_cost"] - user["packaging_cost"]
fixed_total = float(df["store_cost_per_order_full_period"].sum())
fixed_per_night_order = fixed_total / max(len(night), 1)
user["allocated_fixed_store_cost"] = user["night_orders"] * fixed_per_night_order
user["fully_loaded_cm"] = user["variable_cm"] - user["allocated_fixed_store_cost"]
user = user.merge(pre_user, on="customer_id", how="left").fillna({"pre_orders": 0, "pre_gmv": 0})


def welch_diff(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    diff = x.mean() - y.mean()
    vx, vy = x.var(ddof=1), y.var(ddof=1)
    se2 = vx / len(x) + vy / len(y)
    se = np.sqrt(se2)
    dfree = se2**2 / ((vx / len(x))**2 / (len(x)-1) + (vy / len(y))**2 / (len(y)-1))
    crit = stats.t.ppf(0.975, dfree)
    p = 2 * stats.t.sf(abs(diff / se), dfree) if se else 1.0
    return diff, diff - crit * se, diff + crit * se, p


def bootstrap_mean_diff(x, y, reps=4000, seed=20261227):
    rng = np.random.default_rng(seed)
    x, y = np.asarray(x, float), np.asarray(y, float)
    sims = np.empty(reps)
    for i in range(reps):
        sims[i] = rng.choice(x, len(x), replace=True).mean() - rng.choice(y, len(y), replace=True).mean()
    return np.quantile(sims, [0.025, 0.975])

metrics = ["night_orders", "converted", "fully_loaded_cm", "pre_orders", "pre_gmv"]
rows = []
for metric in metrics:
    free = user.loc[user.experiment_group == "free_delivery", metric]
    control = user.loc[user.experiment_group == "control", metric]
    diff, lo, hi, p = welch_diff(free, control)
    rows.append({"metric": metric, "free_mean": free.mean(), "control_mean": control.mean(),
                 "difference_free_minus_control": diff, "ci95_low": lo, "ci95_high": hi, "p_value_welch": p})

# AOV is conditional on placing at least one night order; bootstrap the purchaser-level difference.
purchasers = user[user.night_orders > 0].copy()
purchasers["aov"] = purchasers.night_gmv / purchasers.night_orders
fa = purchasers.loc[purchasers.experiment_group == "free_delivery", "aov"]
ca = purchasers.loc[purchasers.experiment_group == "control", "aov"]
aov_diff = fa.mean() - ca.mean()
aov_ci = bootstrap_mean_diff(fa, ca)
rows.append({"metric": "purchaser_aov", "free_mean": fa.mean(), "control_mean": ca.mean(),
             "difference_free_minus_control": aov_diff, "ci95_low": aov_ci[0], "ci95_high": aov_ci[1],
             "p_value_welch": welch_diff(fa, ca)[3]})

metric_table = pd.DataFrame(rows)
metric_table.to_csv(DATA / "experiment_metric_tests.csv", index=False)
user.to_csv(DATA / "experiment_user_level.csv", index=False)

summary = user.groupby("experiment_group").agg(
    assigned_users=("customer_id", "nunique"), night_orders=("night_orders", "sum"),
    converters=("converted", "sum"), night_gmv=("night_gmv", "sum"),
    variable_contribution=("variable_cm", "sum"), allocated_fixed_store_cost=("allocated_fixed_store_cost", "sum"),
    fully_loaded_contribution=("fully_loaded_cm", "sum")
)
summary["night_orders_per_assigned_user"] = summary.night_orders / summary.assigned_users
summary["night_conversion_pct"] = 100 * summary.converters / summary.assigned_users
summary["aov"] = summary.night_gmv / summary.night_orders
summary["fully_loaded_cm_per_assigned_user"] = summary.fully_loaded_contribution / summary.assigned_users
summary["fully_loaded_cm_per_order"] = summary.fully_loaded_contribution / summary.night_orders
summary.to_csv(DATA / "experiment_group_summary.csv")

weekly = night.copy()
weekly["week"] = ((weekly["created_at_ist"].dt.normalize() - LAUNCH).dt.days // 7) + 1
weekly_counts = weekly.groupby(["week", "experiment_group"]).size().unstack(fill_value=0)
for grp in ["free_delivery", "control"]:
    if grp not in weekly_counts:
        weekly_counts[grp] = 0
users_by_group = assignment.groupby("experiment_group").customer_id.nunique()
weekly_counts["free_orders_per_user"] = weekly_counts["free_delivery"] / users_by_group["free_delivery"]
weekly_counts["control_orders_per_user"] = weekly_counts["control"] / users_by_group["control"]
weekly_counts["lift_pct"] = 100 * (weekly_counts["free_orders_per_user"] / weekly_counts["control_orders_per_user"] - 1)
weekly_counts.reset_index().to_csv(DATA / "weekly_experiment.csv", index=False)

print("EXPERIMENT GROUP SUMMARY")
print(summary.round(4).to_string())
print("\nUSER-LEVEL TESTS (free delivery minus control)")
print(metric_table.round(6).to_string(index=False))
print("\nWEEKLY FREQUENCY LIFT")
print(weekly_counts.round(4).to_string())
print("\nSaved experiment_metric_tests.csv, experiment_user_level.csv, experiment_group_summary.csv, weekly_experiment.csv")
