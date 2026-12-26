-- =====================================================================
-- olist-revenue-sla-intelligence
-- Analytical Views for Power BI & Executive Reporting (DuckDB SQL)
-- =====================================================================

-- 1. Seller SLA & Review Performance View
CREATE OR REPLACE VIEW vw_seller_sla AS
SELECT
    s.seller_id,
    s.seller_city,
    s.seller_state,
    s.seller_macro_region,
    COUNT(DISTINCT fo.order_id) AS total_orders,
    ROUND(SUM(foi.price), 2) AS total_gmv,
    ROUND(SUM(foi.freight_value), 2) AS total_freight,
    ROUND(AVG(foi.freight_to_price_ratio), 4) AS avg_freight_to_price_ratio,
    ROUND(AVG(fo.delivery_days_actual), 2) AS avg_delivery_days,
    ROUND(
        100.0 * SUM(CASE WHEN fo.delivery_performance_flag = 'Late' THEN 1 ELSE 0 END)
        / NULLIF(COUNT(DISTINCT fo.order_id), 0),
        2
    ) AS late_delivery_rate_pct,
    ROUND(AVG(fo.review_score), 2) AS avg_review_score,
    ROUND(
        100.0 * SUM(fo.is_low_review)
        / NULLIF(COUNT(DISTINCT fo.order_id), 0),
        2
    ) AS low_review_rate_pct
FROM fact_order_items foi
INNER JOIN fact_orders fo
    ON foi.order_id = fo.order_id
INNER JOIN dim_sellers s
    ON foi.seller_id = s.seller_id
WHERE fo.order_status = 'delivered'
GROUP BY
    s.seller_id,
    s.seller_city,
    s.seller_state,
    s.seller_macro_region;


-- 2. RFM Customer Segmentation View (Unique Customer Grain)
CREATE OR REPLACE VIEW vw_customer_rfm AS
WITH max_dt AS (
    SELECT MAX(order_purchase_timestamp) AS snapshot_date
    FROM fact_orders
    WHERE order_status = 'delivered'
),
base AS (
    SELECT
        c.customer_unique_id,
        MAX(c.customer_state) AS customer_state,
        MAX(c.customer_macro_region) AS customer_macro_region,
        DATE_DIFF('day', MAX(fo.order_purchase_timestamp), (SELECT snapshot_date FROM max_dt)) AS recency_days,
        COUNT(DISTINCT fo.order_id) AS frequency,
        ROUND(SUM(fo.total_payment_value), 2) AS monetary
    FROM fact_orders fo
    INNER JOIN dim_customers c
        ON fo.customer_id = c.customer_id
    WHERE fo.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),
scored AS (
    SELECT
        *,
        NTILE(5) OVER (ORDER BY recency_days DESC) AS r_score,
        NTILE(5) OVER (ORDER BY frequency ASC) AS f_score,
        NTILE(5) OVER (ORDER BY monetary ASC) AS m_score
    FROM base
)
SELECT
    *,
    CONCAT(r_score, f_score, m_score) AS rfm_cell,
    CASE
        WHEN r_score >= 4 AND f_score >= 4 AND m_score >= 4 THEN 'Champions'
        WHEN r_score >= 3 AND f_score >= 3 THEN 'Loyal Customers'
        WHEN r_score >= 4 AND f_score <= 2 THEN 'Recent Buyers'
        WHEN r_score <= 2 AND f_score >= 3 THEN 'At Risk'
        WHEN r_score <= 2 AND f_score <= 2 THEN 'Hibernating / Lost'
        ELSE 'Need Attention'
    END AS customer_segment
FROM scored;


-- 3. Monthly Cohort Retention View
CREATE OR REPLACE VIEW vw_monthly_cohort_retention AS
WITH customer_orders AS (
    SELECT
        c.customer_unique_id,
        DATE_TRUNC('month', fo.order_purchase_timestamp)::DATE AS order_month
    FROM fact_orders fo
    INNER JOIN dim_customers c
        ON fo.customer_id = c.customer_id
    WHERE fo.order_status = 'delivered'
),
cohorts AS (
    SELECT
        customer_unique_id,
        MIN(order_month) AS cohort_month
    FROM customer_orders
    GROUP BY customer_unique_id
),
activity AS (
    SELECT
        co.customer_unique_id,
        ch.cohort_month,
        co.order_month,
        DATE_DIFF('month', ch.cohort_month, co.order_month) AS month_number
    FROM customer_orders co
    INNER JOIN cohorts ch
        ON co.customer_unique_id = ch.customer_unique_id
)
SELECT
    cohort_month,
    month_number,
    COUNT(DISTINCT customer_unique_id) AS active_customers
FROM activity
GROUP BY cohort_month, month_number
ORDER BY cohort_month, month_number;
