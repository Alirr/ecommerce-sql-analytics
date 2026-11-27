-- 03. RFM customer segmentation
-- Skills: chained CTEs, NTILE scoring, CASE rules, window function over an aggregate
-- Question: Who are our best customers, and who is slipping away?
--
-- Recency  = days since last delivered order (NTILE, 5 = most recent)
-- Frequency = number of delivered orders (fixed bands: many customers tie on small counts,
--             and NTILE splits ties arbitrarily, so explicit bands are more honest)
-- Monetary = total delivered revenue (NTILE, 5 = highest spend)

WITH snapshot AS (
    SELECT date(MAX(order_date), '+1 day') AS snap_date FROM orders
),
customer_rfm AS (
    SELECT
        ot.customer_id,
        CAST(julianday((SELECT snap_date FROM snapshot)) - julianday(MAX(ot.order_date)) AS INTEGER) AS recency_days,
        COUNT(*)           AS frequency,
        SUM(ot.revenue)    AS monetary
    FROM order_totals ot
    WHERE ot.status = 'delivered'
    GROUP BY ot.customer_id
),
scored AS (
    SELECT
        *,
        NTILE(5) OVER (ORDER BY recency_days DESC) AS r_score,
        CASE WHEN frequency >= 6 THEN 5
             WHEN frequency >= 4 THEN 4
             WHEN frequency  = 3 THEN 3
             WHEN frequency  = 2 THEN 2
             ELSE 1 END                            AS f_score,
        NTILE(5) OVER (ORDER BY monetary)          AS m_score
    FROM customer_rfm
),
segmented AS (
    SELECT
        *,
        CASE
            WHEN r_score >= 4 AND f_score >= 4 THEN 'Champions'
            WHEN f_score >= 4                   THEN 'Loyal'
            WHEN r_score <= 2 AND f_score >= 3  THEN 'At risk'
            WHEN r_score >= 4 AND f_score <= 2  THEN 'New / promising'
            WHEN r_score <= 2 AND f_score <= 2  THEN 'Lost'
            ELSE 'Needs attention'
        END AS segment
    FROM scored
)
SELECT
    segment,
    COUNT(*)                                                          AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)                AS pct_customers,
    ROUND(AVG(recency_days), 0)                                       AS avg_recency_days,
    ROUND(AVG(frequency), 1)                                          AS avg_orders,
    ROUND(SUM(monetary), 0)                                           AS revenue,
    ROUND(100.0 * SUM(monetary) / SUM(SUM(monetary)) OVER (), 1)      AS pct_revenue
FROM segmented
GROUP BY segment
ORDER BY revenue DESC;
