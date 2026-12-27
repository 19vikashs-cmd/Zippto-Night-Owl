import pandas as pd
from pathlib import Path

data = Path("data")
df = pd.read_csv(data / "cleaned_since_launch.csv")

summary = (
    df.groupby(
        ["city_clean", "band", "week", "experiment_group"],
        as_index=False
    )
    .agg(
        orders=("order_id", "count"),
        gmv=("gmv", "sum"),
        net_revenue=("net_revenue", "sum"),
        rider_cost=("rider_cost", "sum"),
        packaging_cost=("packaging_cost", "sum"),
        on_time_orders=("on_time", "sum"),
        customer_count=("customer_id", "nunique")
    )
)

summary.to_csv(data / "dashboard_summary.csv", index=False)

print("Dashboard summary created.")
print("Rows:", len(summary))
print("Columns:", summary.columns.tolist())
print(summary.head())
