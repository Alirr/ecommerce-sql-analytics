-- 02. Top 3 products per category by gross profit
-- Skills: multi-table JOIN, RANK() with PARTITION BY, share-of-total window function
-- Question: Which products actually make money (not just revenue) in each category?

WITH product_sales AS (
    SELECT
        p.product_id,
        p.name,
        p.category,
        SUM(oi.quantity)                                      AS units_sold,
        SUM(oi.quantity * oi.unit_price)                      AS revenue,
        SUM(oi.quantity * (oi.unit_price - p.unit_cost))      AS gross_profit
    FROM order_items oi
    JOIN orders   o ON o.order_id   = oi.order_id
    JOIN products p ON p.product_id = oi.product_id
    WHERE o.status = 'delivered'
    GROUP BY p.product_id, p.name, p.category
),
ranked AS (
    SELECT
        *,
        RANK() OVER (PARTITION BY category ORDER BY gross_profit DESC)          AS rank_in_category,
        ROUND(100.0 * gross_profit / SUM(gross_profit) OVER (PARTITION BY category), 1)
                                                                                AS pct_of_category_profit
    FROM product_sales
)
SELECT
    category,
    rank_in_category,
    name,
    units_sold,
    ROUND(revenue, 0)      AS revenue,
    ROUND(gross_profit, 0) AS gross_profit,
    pct_of_category_profit
FROM ranked
WHERE rank_in_category <= 3
ORDER BY category, rank_in_category;
