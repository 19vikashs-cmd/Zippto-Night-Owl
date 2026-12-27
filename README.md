# Zippto Night Owl — Data Analyst project

A reproducible analysis of Zippto's night grocery delivery window (00:00–03:59 IST), launched on 28 September 2026.

## Project contents

- `analysis.py` — timestamp normalization, deduplication, test-order exclusion, city cleanup, refund linking, unit economics and QA audit.
- `experiment_readout.py` — customer-level experiment analysis, confidence intervals, p-values, purchaser AOV bootstrap and weekly lift.
- `zippto_analysis.sql` — PostgreSQL views and queries for business questions Q1–Q12 plus the experiment summary.
- `answers_with_sql.md` — validated answers and interpretation.
- `app.py` — Streamlit dashboard with city/week/hour-band/experiment filters, store-night cost allocation, experiment summary and order drill-down.
- `CFO_Memo_One_Page.pdf` — executive recommendation.
- `Zippto_Night_Owl_Report.pdf` — project report.
- `data/source_dataset.zip` — original supplied v1.1 dataset.
- `data/cleaned_since_launch.csv` — processed delivered orders since launch.
- `data/data_quality_audit.csv` — row counts and cleaning checks.
- `data/experiment_metric_tests.csv` — user-level statistical test results.

## Run on Windows (PowerShell or Command Prompt)

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python analysis.py
python experiment_readout.py
streamlit run app.py
```

Open the local Streamlit URL printed in the terminal (normally `http://localhost:8501`).

## SQL setup

Create/import the supplied CSVs into PostgreSQL tables named `orders_raw`, `stores`, `experiment_assignment`, `customers`, `riders`, and `cost_rider_by_hour`. Then run `zippto_analysis.sql` in one session because it creates temporary views. The SQL uses the supplied cost sheet values: 22% gross margin on goods, ₹7 packaging per order and ₹2,300 per night-enabled store-night.

## Definitions and methodology

- Night = order timestamp from 00:00 through 03:59 IST; all other hours are day.
- Since launch = delivered-order timestamp on or after 28 September 2026, 00:00 IST.
- Only delivered, non-test orders are included in the business-question population.
- One row is retained per `order_id`, preferring the app record when duplicate source records exist.
- `legacy_pos` timestamps ending in `Z` are UTC and converted to IST (+05:30); naive app timestamps are treated as IST.
- Store master is authoritative for canonical city and night-enabled status.
- Refund rows are negative GMV records with an `-R` suffix and are linked to the original order.
- Net revenue = 22% × (GMV − discount + linked refund GMV) + delivery fee.
- Contribution margin subtracts rider cost, packaging and all night-enabled store-night costs. The store fixed cost is charged for every enabled-store night, including any zero-order nights; all 896 store-nights in this dataset had at least one night order.
- Experiment tests use the assigned customer as the unit of analysis. AOV is conditional on placing at least one night order. Fixed store cost is allocated to users in proportion to their night orders for group-level fully loaded contribution comparisons.

## Main findings

- 316,981 clean delivered orders across the 16-week dataset; 173,726 since launch.
- Night orders are 16.89% of post-launch delivered orders.
- Night contribution is **−₹24.36/order**, compared with **+₹94.88/order** during the day.
- Hyderabad has the weakest city-level night contribution at **−₹54.67/order**.
- Free delivery increased night order frequency by **14.85%**, but did not significantly increase conversion and worsened fully loaded contribution per assigned user.

## Important interpretation

The experiment is not a clear business win: frequency improved, but conversion and AOV did not show a statistically reliable improvement, while fully loaded contribution was materially worse in the free-delivery arm. The recommendation is to avoid a broad free-delivery rollout until the offer economics are redesigned and tested.
