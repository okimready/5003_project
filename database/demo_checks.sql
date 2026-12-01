USE campusconnect;
-- Run after: python -m scripts.seed_demo
SELECT u.user_id,u.username,s.completed_sales,s.avg_handoff_hours,s.avg_rating,s.refunds,s.refund_rate
FROM v_seller_credit s JOIN users u ON u.user_id=s.seller_id
WHERE u.email='seed-seller@campusconnect.test';

SELECT category_name,listings_7d,sales_7d,avg_sale_price_7d
FROM v_category_trend ORDER BY sales_7d DESC,category_id;

-- A correct wallet has balances equal to the sum of its append-only ledger entries.
-- This query should return zero rows.
SELECT a.user_id,a.available_balance,a.held_balance,
       COALESCE(SUM(CASE WHEN e.bucket='available' THEN e.amount_delta ELSE 0 END),0) AS ledger_available,
       COALESCE(SUM(CASE WHEN e.bucket='held' THEN e.amount_delta ELSE 0 END),0) AS ledger_held
FROM wallet_accounts a LEFT JOIN wallet_entries e ON e.user_id=a.user_id
GROUP BY a.user_id,a.available_balance,a.held_balance
HAVING available_balance<>ledger_available OR held_balance<>ledger_held;

-- The unique generated active-product key enforces this; it should return zero rows.
SELECT product_id,COUNT(*) AS active_orders FROM orders
WHERE status IN ('requested','awaiting_payment','awaiting_handoff','awaiting_confirmation','refunding','completed')
GROUP BY product_id HAVING COUNT(*)>1;

-- The one-unit campus listing can be found by compound filters.
EXPLAIN SELECT product_id,title,price FROM products
WHERE status='available' AND category_id=1 AND item_condition='like_new'
  AND pickup_location_id=1 AND price BETWEEN 0 AND 5
ORDER BY price LIMIT 20;
