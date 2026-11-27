-- 01. Monthly revenue, growth and trend
-- Skills: CTE, GROUP BY, LAG, moving average and running total window functions
-- Question: How fast is the business growing, and when are the peaks?

WITH monthly AS (
    SELECT
        strftime('%Y-%m', order_date)  AS month,
        COUNT(*)                       AS orders,
        COUNT(DISTINCT customer_id)    AS active_customers,
        SUM(revenue)                   AS revenue
    FROM order_totals
    WHERE status = 'delivered'
    GROUP BY strftime('%Y-%m', order_date)
)
SELECT
    month,
    orders,
    active_customers,
    ROUND(revenue, 0)                                              AS revenue,
    ROUND(revenue / orders, 0)                                     AS avg_order_value,
    ROUND(100.0 * (revenue - LAG(revenue) OVER (ORDER BY month))
                / LAG(revenue) OVER (ORDER BY month), 1)           AS mom_growth_pct,
    ROUND(AVG(revenue) OVER (ORDER BY month
                             ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 0) AS revenue_3m_moving_avg,
    ROUND(SUM(revenue) OVER (ORDER BY month), 0)                   AS cumulative_revenue
FROM monthly
ORDER BY month;
