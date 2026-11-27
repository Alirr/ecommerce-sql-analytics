-- 04. Monthly cohort retention
-- Skills: CTEs, date arithmetic, DISTINCT counts, JOIN ... USING
-- Question: Of the customers who first bought in month X, what % come back N months later?
--
-- Cohort = month of a customer's first delivered order.
-- month_index 0 is the cohort month itself (always 100%).
-- Recent cohorts have fewer observable months, so their later cells are simply absent.

WITH delivered AS (
    SELECT customer_id, date(order_date, 'start of month') AS order_month
    FROM order_totals
    WHERE status = 'delivered'
),
first_month AS (
    SELECT customer_id, MIN(order_month) AS cohort_month
    FROM delivered
    GROUP BY customer_id
),
activity AS (
    SELECT DISTINCT
        d.customer_id,
        f.cohort_month,
        (CAST(strftime('%Y', d.order_month) AS INTEGER) - CAST(strftime('%Y', f.cohort_month) AS INTEGER)) * 12
        + CAST(strftime('%m', d.order_month) AS INTEGER) - CAST(strftime('%m', f.cohort_month) AS INTEGER)
            AS month_index
    FROM delivered d
    JOIN first_month f USING (customer_id)
),
cohort_size AS (
    SELECT cohort_month, COUNT(*) AS size
    FROM first_month
    GROUP BY cohort_month
)
SELECT
    strftime('%Y-%m', a.cohort_month)                         AS cohort,
    cs.size                                                   AS cohort_size,
    a.month_index,
    COUNT(DISTINCT a.customer_id)                             AS active_customers,
    ROUND(100.0 * COUNT(DISTINCT a.customer_id) / cs.size, 1) AS retention_pct
FROM activity a
JOIN cohort_size cs USING (cohort_month)
GROUP BY a.cohort_month, cs.size, a.month_index
ORDER BY a.cohort_month, a.month_index;
