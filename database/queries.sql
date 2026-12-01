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
LEFT JOIN orders o ON o.product_id=p.product_id AND o.status='completed'
GROUP BY c.category_id,c.category_name ORDER BY sales DESC;

-- Seller history remains visible even when a sold item leaves public search.
SELECT o.order_id,p.title,o.transaction_price,o.status,o.completed_at
FROM orders o JOIN products p ON p.product_id=o.product_id
WHERE p.seller_id=1 ORDER BY o.created_at DESC LIMIT 50;

-- Per-conversation unread message count for a participant's inbox.
SELECT c.conversation_id,COUNT(m.message_id) AS unread_count
FROM conversations c
JOIN conversation_messages m ON m.conversation_id=c.conversation_id
WHERE (c.starter_id=1 OR c.owner_id=1)
  AND m.sender_id<>1 AND m.read_at IS NULL
GROUP BY c.conversation_id ORDER BY unread_count DESC;

-- View-backed seller and category statistics, calculated from base rows.
SELECT seller_id,username,completed_sales,avg_handoff_hours,avg_rating,refund_rate
FROM v_seller_credit WHERE seller_id=1;
SELECT category_id,category_name,listings_7d,sales_7d,avg_sale_price_7d
FROM v_category_trend ORDER BY sales_7d DESC,category_id;

-- EXPLAIN ANALYZE requires MySQL 8.0.18+; replace with EXPLAIN if unavailable.
EXPLAIN SELECT product_id,title,price FROM products
WHERE category_id=1 AND status='available' AND price BETWEEN 10 AND 200
ORDER BY price LIMIT 50;
