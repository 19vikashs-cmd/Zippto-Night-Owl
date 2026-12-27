# Zippto Night Owl — Night Delivery Economics

A reproducible data analysis project evaluating Zippto's night grocery delivery window (00:00–03:59 IST), launched on 28 September 2026.

## Live Project Links

- **Live Dashboard:** https://zippto-night-owl-vikash.streamlit.app/
- **GitHub Repository:** https://github.com/19vikashs-cmd/Zippto-Night-Owl
- **Project Report:** [Zippto Night Owl Report](https://github.com/19vikashs-cmd/Zippto-Night-Owl/blob/main/Zippto_Night_Owl_Report.pdf)
- **CFO Memo:** [One-Page CFO Recommendation](https://github.com/19vikashs-cmd/Zippto-Night-Owl/blob/main/CFO_Memo_One_Page.pdf)

## Project Contents

- `analysis.py` — Timestamp normalization, deduplication, test-order exclusion, city cleanup, refund linking, unit economics and data-quality audit.
- `experiment_readout.py` — Customer-level experiment analysis, confidence intervals, p-values and weekly lift.
- `zippto_analysis_mysql.sql` — MySQL analysis queries for business questions Q1–Q12 and experiment analysis.
- `answers_with_sql.md` — Validated business answers and interpretation.
- `app.py` — Interactive Streamlit dashboard with city, week, hour-band and experiment filters, KPIs, charts and contribution-margin analysis.
- `prepare_dashboard_data.py` — Creates privacy-safe aggregated dashboard data.
- `M7_AI_Judgment.md` — AI usage, validation and human judgment documentation.
- `CFO_Memo_One_Page.pdf` — Executive recommendation.
- `Zippto_Night_Owl_Report.pdf` — Detailed project report.
- `data/dashboard_summary.csv` — Aggregated dashboard dataset.
- `data/data_quality_audit.csv` — Data-quality checks.
- `data/experiment_group_summary.csv` — Experiment group summary.
- `data/experiment_metric_tests.csv` — Statistical test results.
- `data/weekly_experiment.csv` — Weekly experiment trends.

Raw source files and individual-level processed records are kept out of the public repository.

## Run Locally on Windows

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python analysis.py
python experiment_readout.py
python prepare_dashboard_data.py
streamlit run app.py
```

Open the local Streamlit URL printed in the terminal, normally `http://localhost:8501`.

## SQL Setup

The project uses MySQL 8.0.

Import the supplied source CSVs into tables named:

- `orders_raw`
- `stores`
- `experiment_assignment`
- `customers`
- `riders`
- `cost_rider`

Create the `cost_rider_by_hour` view and run `zippto_analysis_mysql.sql` in one session because it uses temporary tables.

The analysis uses the supplied cost assumptions: 22% gross margin on goods, ₹7 packaging per order and ₹2,300 per night-enabled store-night.

## Definitions and Methodology

- Night = order timestamp from 00:00 through 03:59 IST; all other hours are day.
- Since launch = delivered-order timestamp on or after 28 September 2026, 00:00 IST.
- Only delivered, non-test orders are included in the business-question population.
- One row is retained per `order_id`, preferring the app record when duplicate source records exist.
- `legacy_pos` timestamps ending in `Z` are UTC and converted to IST (+05:30); naive app timestamps are treated as IST.
- Store master is authoritative for canonical city and night-enabled status.
- Refund rows are negative GMV records with an `-R` suffix and are linked to the original order.
- Net revenue = 22% × (GMV − discount + linked refund GMV) + delivery fee.
- Contribution margin subtracts rider cost, packaging and all night-enabled store-night costs.
- Experiment tests use assigned customers as the unit of analysis. AOV is conditional on placing at least one night order. Fixed store cost is allocated to users in proportion to their night orders for group-level fully loaded contribution comparisons.

## Main Findings

- 316,981 clean delivered orders across the 16-week dataset; 173,726 since launch.
- Night orders represent 16.89% of post-launch delivered orders.
- Night contribution is **−₹24.36 per order**, compared with **+₹94.88 per order** during the day.
- Hyderabad has the weakest city-level night contribution at **−₹54.67 per order**.
- Free delivery increased night order frequency by **14.85%**, but did not significantly improve conversion and worsened fully loaded contribution per assigned user.

## Business Recommendation

The experiment is not a clear business win. Although frequency improved, conversion and AOV did not show statistically reliable improvements, while fully loaded contribution was materially worse in the free-delivery group.

The recommendation is to avoid a broad free-delivery rollout until offer economics are redesigned and tested.

## Dashboard Privacy

The public dashboard uses aggregated data. Individual customer, order and rider records are not displayed or available for download.