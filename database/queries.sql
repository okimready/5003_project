USE campusconnect;
-- Replace sample identifiers before running these queries.
-- Marketplace: category + status + price range.
SELECT product_id,title,price FROM products
WHERE category_id=1 AND status='available' AND price BETWEEN 10 AND 200
ORDER BY price LIMIT 50;

-- Keyword search uses a leading wildcard and does not use the normal B-tree index.
SELECT product_id,title,price FROM products
WHERE status='available' AND title LIKE '%book%' LIMIT 50;

-- Upcoming rides on a route (range predicate on departure_time).
SELECT ride_id,departure_time,available_seats FROM rides
WHERE origin_id=1 AND destination_id=3 AND status='open'
  AND departure_time >= NOW() AND departure_time < DATE_ADD(NOW(),INTERVAL 7 DAY)
ORDER BY departure_time LIMIT 50;

-- Buyer history.
SELECT o.order_id,p.title,o.transaction_price,o.created_at
FROM orders o JOIN products p ON p.product_id=o.product_id
WHERE o.buyer_id=1 ORDER BY o.created_at DESC LIMIT 50;

-- Category sales and revenue.
SELECT c.category_name,COUNT(o.order_id) AS sales,COALESCE(SUM(o.transaction_price),0) AS revenue
FROM categories c LEFT JOIN products p ON p.category_id=c.category_id
LEFT JOIN orders o ON o.product_id=p.product_id
GROUP BY c.category_id,c.category_name ORDER BY sales DESC;

-- EXPLAIN ANALYZE requires MySQL 8.0.18+; replace with EXPLAIN if unavailable.
EXPLAIN SELECT product_id,title,price FROM products
WHERE category_id=1 AND status='available' AND price BETWEEN 10 AND 200
ORDER BY price LIMIT 50;
