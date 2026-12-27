# Zippto Night Owl — answers with SQL queries

All results below were regenerated from the supplied v1.1 source ZIP by `analysis.py`. The full PostgreSQL queries are in `zippto_analysis.sql` (Q1–Q12). The numeric answers were independently calculated and checked in Python; PostgreSQL execution is not claimed because this runtime does not have a PostgreSQL server/client. The dataset definitions are followed: delivered, non-test orders; one row per `order_id`; timestamps converted to IST; store-master city; refunds linked to original orders.

| # | Validated answer | SQL section |
|---:|---|---|
| 1 | **316,981 delivered orders** after cleaning across all 16 weeks. | Q1 |
| 2 | **Bengaluru ₹3,21,23,771.74**; **Mumbai ₹2,91,64,027.49**; **Gurugram ₹1,70,17,372.66**; **Hyderabad ₹1,68,15,852.52**. | Q2 |
| 3 | **16.89%** of delivered orders since launch were night orders (29,343 of 173,726). | Q3 |
| 4 | Night AOV **₹475.08**; day AOV **₹575.30**. | Q4 |
| 5 | Night on-time **80.31%**; day on-time **66.58%**. | Q5 |
| 6 | Night contribution margin **−₹24.36/order**; day contribution margin **+₹94.88/order**. Night fixed cost includes all 896 enabled-store nights; all 896 had at least one night order in this dataset. | Q6 |
| 7 | **Hyderabad**, at **−₹54.67 per night order**, is the most negative city. | Q7 |
| 8 | **85.72%** night repeat rate (7,687 of 8,968 night customers placed 2+ night orders). | Q8 |
| 9 | Night refund rate **2.72%**; day refund rate **1.81%**. | Q9 |
| 10 | **3,702 duplicate order rows** removed (excess rows beyond one row per `order_id`). There were 1,133 exact duplicate rows; the larger count also includes repeated IDs with differing source records. | Q10 |
| 11 | **102,224 raw rows** had UTC `Z` timestamps. | Q11 |
| 12 | Free delivery: **0.7467 night orders/assigned user**; control: **0.6501**; frequency lift **+14.85%**. | Q12 |

## Experiment interpretation

- Night order frequency is higher in free delivery: difference **+0.0966 orders per assigned user**, 95% CI **[+0.0670, +0.1262]**; Welch p-value approximately **1.66 × 10⁻¹⁰**.
- Night conversion is **21.53%** for free delivery versus **21.18%** for control; the difference is **+0.35 percentage points** and is not statistically significant (95% CI **[−0.43, +1.14] pp**, p = **0.377**).
- Purchaser AOV is almost unchanged: **₹473.89** free delivery versus **₹474.34** control (difference **−₹0.45**, bootstrap 95% CI **[−₹6.41, +₹5.60]**, p = **0.884**).
- Fully loaded contribution per assigned user is **−₹26.73** in free delivery versus **−₹7.22** in control. Difference **−₹19.52** (95% CI **[−₹20.67, −₹18.37]**). The free-delivery group therefore generated more night orders but worse fully loaded contribution.
- Pre-launch delivered orders/user and GMV/user are balanced between groups (Welch p = **0.826** and **0.534**, respectively), which is a useful pre-period balance check, not proof that every possible confounder is absent.

## Unit-economics calculation

Night store fixed cost = **16 night-enabled stores × 56 nights × ₹2,300 = ₹20,60,800**. Contribution margin is calculated as:

`22% × (GMV − discount + linked refund GMV) + delivery fee − rider cost − ₹7 packaging − night store fixed cost`.

The fixed store cost is deducted once from the night total and then divided by night orders for the per-order metric. It is not treated as an incremental cost caused by each extra order.

## Reproduce

```bash
python analysis.py
python experiment_readout.py
```

The two commands regenerate the cleaned dataset, data-quality audit, city margin tables, experiment user-level table, statistical tests and weekly experiment output. Run the dashboard with `streamlit run app.py`.
