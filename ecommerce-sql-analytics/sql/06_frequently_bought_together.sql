-- 06. Products frequently bought together (market-basket pairs)
-- Skills: self-join, avoiding duplicate pairs with a < b, ranking by count
-- Question: Which products are bought in the same order, to inform bundles and cross-sell?

WITH pairs AS (
    SELECT
        a.product_id AS product_a_id,
        b.product_id AS product_b_id,
        COUNT(*)     AS orders_together
    FROM order_items a
    JOIN order_items b
      ON a.order_id = b.order_id
     AND a.product_id < b.product_id          -- each pair once, never a product with itself
    JOIN orders o ON o.order_id = a.order_id
    WHERE o.status = 'delivered'
    GROUP BY a.product_id, b.product_id
)
SELECT
    pa.name      AS product_a,
    pb.name      AS product_b,
    pairs.orders_together,
    CASE WHEN pa.category = pb.category THEN 'same category' ELSE 'cross-category' END AS pair_type
FROM pairs
JOIN products pa ON pa.product_id = pairs.product_a_id
JOIN products pb ON pb.product_id = pairs.product_b_id
ORDER BY pairs.orders_together DESC, product_a, product_b
LIMIT 10;
