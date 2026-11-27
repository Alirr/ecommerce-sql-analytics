-- 05. Acquisition channel performance
-- Skills: LEFT JOIN (keep customers with no orders), conditional aggregation, NULLIF
-- Question: Which channels bring customers who buy, come back and spend?

WITH customer_stats AS (
    SELECT
        c.customer_id,
        c.acquisition_channel,
        COUNT(ot.order_id)           AS orders,
        COALESCE(SUM(ot.revenue), 0) AS revenue
    FROM customers c
    LEFT JOIN order_totals ot
           ON ot.customer_id = c.customer_id
          AND ot.status = 'delivered'
    GROUP BY c.customer_id, c.acquisition_channel
)
SELECT
    acquisition_channel                                                       AS channel,
    COUNT(*)                                                                  AS customers,
    ROUND(100.0 * SUM(orders >= 1) / COUNT(*), 1)                             AS pct_who_purchased,
    ROUND(100.0 * SUM(orders >= 2) / NULLIF(SUM(orders >= 1), 0), 1)          AS repeat_rate_pct,
    ROUND(1.0 * SUM(orders) / NULLIF(SUM(orders >= 1), 0), 2)                 AS orders_per_buyer,
    ROUND(SUM(revenue) / COUNT(*), 0)                                         AS revenue_per_customer,
    ROUND(SUM(revenue), 0)                                                    AS total_revenue
FROM customer_stats
GROUP BY acquisition_channel
ORDER BY revenue_per_customer DESC;
