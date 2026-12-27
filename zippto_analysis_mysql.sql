-- Zippto Night Owl | MySQL 8.0 analysis
-- MySQL-compatible copy of zippto_analysis.sql.
-- Original PostgreSQL file is intentionally left unchanged.
--
-- Import the supplied CSVs into:
-- orders_raw, stores, experiment_assignment, customers, riders, cost_rider_by_hour.
-- Use TINYINT(1) for is_test and night_enabled.
-- Cost assumptions: gross margin 22%, packaging Rs 7/order,
-- night store cost Rs 2,300/store/night.
-- Timestamp rule: legacy_pos values ending in Z are UTC (+05:30);
-- app timestamps are already IST. Store master city is authoritative.

DROP TEMPORARY TABLE IF EXISTS deduped_orders;
DROP TEMPORARY TABLE IF EXISTS delivered_clean;
DROP TEMPORARY TABLE IF EXISTS refunds_clean;
DROP TEMPORARY TABLE IF EXISTS since_launch;
DROP TEMPORARY TABLE IF EXISTS launch_store_cost;
DROP TEMPORARY TABLE IF EXISTS night_totals;
DROP TEMPORARY TABLE IF EXISTS q12_user_orders;
DROP TEMPORARY TABLE IF EXISTS q12_rates;

CREATE TEMPORARY TABLE deduped_orders AS
WITH parsed AS (
    SELECT
        o.*,
        CASE
            WHEN RIGHT(o.created_at, 1) = 'Z'
                THEN CAST(LEFT(o.created_at, 19) AS DATETIME)
                     + INTERVAL 5 HOUR + INTERVAL 30 MINUTE
            ELSE CAST(o.created_at AS DATETIME)
        END AS created_at_ist,
        ROW_NUMBER() OVER (
            PARTITION BY o.order_id
            ORDER BY CASE WHEN o.source_system = 'app' THEN 0 ELSE 1 END
        ) AS rn
    FROM orders_raw AS o
)
SELECT
    p.*,
    s.city AS city_clean,
    s.night_enabled
FROM parsed AS p
LEFT JOIN stores AS s
    ON p.store_id = s.store_id
WHERE p.rn = 1;

CREATE TEMPORARY TABLE delivered_clean AS
SELECT *
FROM deduped_orders
WHERE status = 'DELIVERED'
  AND is_test = FALSE;

CREATE TEMPORARY TABLE refunds_clean AS
SELECT
    REGEXP_REPLACE(order_id, '-R$', '') AS base_order_id,
    SUM(gmv) AS refund_gmv
FROM deduped_orders
WHERE status = 'REFUNDED'
  AND is_test = FALSE
GROUP BY REGEXP_REPLACE(order_id, '-R$', '');

CREATE TEMPORARY TABLE since_launch AS
SELECT
    d.*,
    HOUR(d.created_at_ist) AS hour_ist,
    CASE
        WHEN HOUR(d.created_at_ist) BETWEEN 0 AND 3 THEN 'night'
        ELSE 'day'
    END AS hour_band,
    COALESCE(r.refund_gmv, 0) AS refund_gmv,
    d.gmv + COALESCE(r.refund_gmv, 0) AS net_gmv,
    0.22 * (d.gmv - d.discount + COALESCE(r.refund_gmv, 0))
        + d.delivery_fee AS net_revenue,
    rc.rider_cost_per_order,
    7.0 AS packaging_cost,
    (CAST(d.delivered_minutes AS DECIMAL(10,2)) <= CAST(d.promised_minutes AS DECIMAL(10,2))) AS on_time,
    DATE_SUB(
        DATE(d.created_at_ist),
        INTERVAL WEEKDAY(d.created_at_ist) DAY
    ) AS week_start
FROM delivered_clean AS d
LEFT JOIN refunds_clean AS r
    ON r.base_order_id = d.order_id
LEFT JOIN cost_rider_by_hour AS rc
    ON rc.hour = HOUR(d.created_at_ist)
WHERE d.created_at_ist >= '2026-09-28 00:00:00';

-- Q1. Clean delivered orders across the full 16-week dataset.
SELECT COUNT(*) AS delivered_orders_all_16_weeks
FROM delivered_clean;

-- Q2. Net GMV by city since launch, ranked high to low.
SELECT
    d.city_clean AS city,
    SUM(d.gmv + COALESCE(r.refund_gmv, 0)) AS net_gmv
FROM delivered_clean AS d
LEFT JOIN refunds_clean AS r
    ON r.base_order_id = d.order_id
WHERE d.created_at_ist >= '2026-09-28 00:00:00'
GROUP BY d.city_clean
ORDER BY net_gmv DESC;

-- Q3. Share of delivered orders in the 00:00-03:59 IST night window.
SELECT
    100.0 * SUM(hour_band = 'night') / NULLIF(COUNT(*), 0)
        AS night_order_share_pct
FROM since_launch;

-- Q4. Average order value (GMV) by night/day.
SELECT hour_band, AVG(gmv) AS aov_gmv
FROM since_launch
GROUP BY hour_band;

-- Q5. On-time delivery percentage by night/day.
SELECT
    hour_band,
    100.0 * AVG(on_time) AS on_time_pct
FROM since_launch
GROUP BY hour_band;

-- Shared calendar span and total fixed cost.
-- DATEDIFF + 1 counts every calendar date inclusively, even if no orders
-- occurred on a date.
SET @launch_end_date = (SELECT MAX(DATE(created_at_ist)) FROM since_launch);

CREATE TEMPORARY TABLE launch_store_cost AS
SELECT
    COUNT(*) AS enabled_stores,
    DATEDIFF(@launch_end_date, DATE('2026-09-28')) + 1 AS night_count,
    COUNT(*) * (DATEDIFF(@launch_end_date, DATE('2026-09-28')) + 1)
        * 2300.0 AS total_store_cost
FROM stores
WHERE night_enabled = TRUE;

-- Q6. Contribution margin/order by hour band, with all enabled store-nights.
WITH band_costs AS (
    SELECT
        hour_band,
        COUNT(*) AS orders,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost_per_order) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost
    FROM since_launch
    GROUP BY hour_band
)
SELECT
    b.hour_band,
    b.orders,
    b.net_revenue - b.rider_cost - b.packaging_cost
        - CASE WHEN b.hour_band = 'night' THEN f.total_store_cost ELSE 0 END
        AS total_contribution,
    (
        b.net_revenue - b.rider_cost - b.packaging_cost
        - CASE WHEN b.hour_band = 'night' THEN f.total_store_cost ELSE 0 END
    ) / NULLIF(b.orders, 0) AS contribution_per_order
FROM band_costs AS b
CROSS JOIN launch_store_cost AS f;

-- Q7. City with the most negative night contribution margin/order.
WITH city_night AS (
    SELECT
        city_clean,
        COUNT(*) AS orders,
        SUM(net_revenue - rider_cost_per_order - packaging_cost) AS variable_cm
    FROM since_launch
    WHERE hour_band = 'night'
    GROUP BY city_clean
),
city_fixed AS (
    SELECT
        s.city,
        COUNT(*) * 2300.0 * f.night_count AS store_cost
    FROM stores AS s
    CROSS JOIN launch_store_cost AS f
    WHERE s.night_enabled = TRUE
    GROUP BY s.city, f.night_count
)
SELECT
    n.city_clean AS city,
    (n.variable_cm - c.store_cost) / NULLIF(n.orders, 0)
        AS cm_per_night_order
FROM city_night AS n
JOIN city_fixed AS c
    ON c.city = n.city_clean
ORDER BY cm_per_night_order ASC
LIMIT 1;

-- Q8. Of customers with >=1 night order, percentage with 2+ night orders.
WITH per_customer AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM since_launch
    WHERE hour_band = 'night'
    GROUP BY customer_id
)
SELECT
    100.0 * SUM(night_orders >= 2) / NULLIF(COUNT(*), 0)
        AS night_repeat_rate_pct
FROM per_customer;

-- Q9. Refunded GMV as a percentage of original delivered GMV by order band.
SELECT
    hour_band,
    100.0 * SUM(-refund_gmv) / NULLIF(SUM(gmv), 0) AS refund_rate_pct
FROM since_launch
GROUP BY hour_band;

-- Q10. Duplicate order rows removed = excess rows beyond one row per order_id.
SELECT
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM orders_raw;

-- Q11. Raw source rows whose timestamp has a UTC Z suffix.
SELECT COUNT(*) AS utc_stamped_raw_rows
FROM orders_raw
WHERE RIGHT(created_at, 1) = 'Z';

-- Q12. Night orders per assigned user and free-delivery frequency lift.
CREATE TEMPORARY TABLE q12_user_orders AS
SELECT
    a.experiment_group,
    a.customer_id,
    COUNT(s.order_id) AS night_orders
FROM experiment_assignment AS a
LEFT JOIN since_launch AS s
    ON s.customer_id = a.customer_id
   AND s.hour_band = 'night'
GROUP BY a.experiment_group, a.customer_id;

CREATE TEMPORARY TABLE q12_rates AS
SELECT
    experiment_group,
    AVG(night_orders) AS night_orders_per_assigned_user
FROM q12_user_orders
GROUP BY experiment_group;

SELECT
    experiment_group,
    night_orders_per_assigned_user,
    100.0 * (
        MAX(CASE WHEN experiment_group = 'free_delivery'
                 THEN night_orders_per_assigned_user END) OVER ()
        / NULLIF(
            MAX(CASE WHEN experiment_group = 'control'
                     THEN night_orders_per_assigned_user END) OVER (),
            0
        ) - 1
    ) AS frequency_lift_pct
FROM q12_rates;

-- Materialize night order count separately to avoid reopening since_launch.
CREATE TEMPORARY TABLE night_totals AS
SELECT COUNT(*) AS night_orders
FROM since_launch
WHERE hour_band = 'night';

-- M4. Experiment user-level readout. Fully loaded CM allocates shared fixed
-- store cost across night orders in proportion to each user's night orders.
WITH user_orders AS (
    SELECT
        a.customer_id,
        a.experiment_group,
        COUNT(s.order_id) AS night_orders,
        COALESCE(SUM(s.gmv), 0) AS night_gmv,
        COALESCE(
            SUM(s.net_revenue - s.rider_cost_per_order - s.packaging_cost),
            0
        ) AS variable_cm
    FROM experiment_assignment AS a
    LEFT JOIN since_launch AS s
        ON s.customer_id = a.customer_id
       AND s.hour_band = 'night'
    GROUP BY a.customer_id, a.experiment_group
),
user_level AS (
    SELECT
        u.*,
        u.variable_cm
            - u.night_orders * f.total_store_cost
              / NULLIF(n.night_orders, 0) AS fully_loaded_cm
    FROM user_orders AS u
    CROSS JOIN launch_store_cost AS f
    CROSS JOIN night_totals AS n
)
SELECT
    experiment_group,
    COUNT(*) AS assigned_users,
    AVG(night_orders > 0) AS night_conversion,
    AVG(night_orders) AS night_orders_per_assigned_user,
    SUM(night_gmv) / NULLIF(SUM(night_orders), 0) AS purchaser_aov,
    AVG(variable_cm) AS variable_cm_per_assigned_user,
    AVG(fully_loaded_cm) AS fully_loaded_cm_per_assigned_user
FROM user_level
GROUP BY experiment_group;

-- Statistical confidence intervals and p-values are calculated in
-- experiment_readout.py using customer-level observations.
-- Do not treat order rows as independent users.
