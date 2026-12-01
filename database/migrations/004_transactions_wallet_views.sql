USE campusconnect;
-- Apply once after 003. Existing orders remain in their equivalent stages.
ALTER TABLE products
  ADD COLUMN item_condition ENUM('new','like_new','good','fair') NOT NULL DEFAULT 'good' AFTER price,
  ADD COLUMN pickup_location_id BIGINT NULL AFTER item_condition,
  ADD CONSTRAINT fk_products_pickup_location FOREIGN KEY (pickup_location_id) REFERENCES locations(location_id);

ALTER TABLE orders DROP INDEX uq_active_order_product, DROP COLUMN active_product_id;
ALTER TABLE orders
  MODIFY COLUMN status ENUM('pending','accepted','requested','awaiting_payment','awaiting_handoff','awaiting_confirmation','completed','cancelled','refunding','refunded','rejected') NOT NULL DEFAULT 'requested';
UPDATE orders SET status='requested' WHERE status='pending';
UPDATE orders SET status='awaiting_payment' WHERE status='accepted';
ALTER TABLE orders
  MODIFY COLUMN status ENUM('requested','awaiting_payment','awaiting_handoff','awaiting_confirmation','completed','cancelled','refunding','refunded','rejected') NOT NULL DEFAULT 'requested',
  ADD COLUMN paid_at DATETIME NULL AFTER accepted_at,
  ADD COLUMN handed_off_at DATETIME NULL AFTER paid_at,
  ADD COLUMN refund_requested_at DATETIME NULL AFTER handed_off_at,
  ADD COLUMN refunded_at DATETIME NULL AFTER refund_requested_at,
  ADD COLUMN active_product_id BIGINT GENERATED ALWAYS AS
    (CASE WHEN status IN ('requested','awaiting_payment','awaiting_handoff','awaiting_confirmation','refunding','completed')
          THEN product_id ELSE NULL END) STORED AFTER status,
  ADD UNIQUE KEY uq_active_order_product (active_product_id);

CREATE TABLE wallet_accounts (
  user_id BIGINT PRIMARY KEY,
  available_balance DECIMAL(12,2) NOT NULL DEFAULT 0,
  held_balance DECIMAL(12,2) NOT NULL DEFAULT 0,
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  CHECK (available_balance >= 0), CHECK (held_balance >= 0)
) ENGINE=InnoDB;

CREATE TABLE wallet_entries (
  entry_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  user_id BIGINT NOT NULL,
  order_id BIGINT NULL,
  event_type ENUM('initial','top_up','payment_hold','hold_release','settlement','refund') NOT NULL,
  bucket ENUM('available','held') NOT NULL,
  amount_delta DECIMAL(12,2) NOT NULL,
  balance_after DECIMAL(12,2) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  FOREIGN KEY (order_id) REFERENCES orders(order_id),
  KEY idx_wallet_entries_user (user_id,entry_id),
  CHECK (amount_delta <> 0), CHECK (balance_after >= 0)
) ENGINE=InnoDB;

CREATE TABLE order_events (
  event_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  order_id BIGINT NOT NULL,
  actor_id BIGINT NULL,
  action VARCHAR(40) NOT NULL,
  from_status VARCHAR(40) NULL,
  to_status VARCHAR(40) NOT NULL,
  note VARCHAR(500) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (order_id) REFERENCES orders(order_id),
  FOREIGN KEY (actor_id) REFERENCES users(user_id),
  KEY idx_order_events_order (order_id,event_id)
) ENGINE=InnoDB;

CREATE TABLE order_reviews (
  order_id BIGINT PRIMARY KEY,
  rating TINYINT NOT NULL,
  comment VARCHAR(500) NOT NULL DEFAULT '',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (order_id) REFERENCES orders(order_id),
  CHECK (rating BETWEEN 1 AND 5)
) ENGINE=InnoDB;

INSERT INTO wallet_accounts (user_id,available_balance)
  SELECT user_id,500 FROM users;
INSERT INTO wallet_entries (user_id,event_type,bucket,amount_delta,balance_after)
  SELECT user_id,'initial','available',500,500 FROM users;
INSERT INTO order_events (order_id,actor_id,action,from_status,to_status,created_at)
  SELECT order_id,buyer_id,'legacy_import',NULL,status,created_at FROM orders;

CREATE INDEX idx_products_search ON products(status,category_id,item_condition,pickup_location_id,price);

CREATE OR REPLACE VIEW v_seller_credit AS
SELECT u.user_id AS seller_id,u.username,
       COALESCE(SUM(o.status='completed'),0) AS completed_sales,
       ROUND(AVG(CASE WHEN o.status='completed' AND o.paid_at IS NOT NULL AND o.handed_off_at IS NOT NULL
                      THEN TIMESTAMPDIFF(MINUTE,o.paid_at,o.handed_off_at)/60 END),1) AS avg_handoff_hours,
       ROUND(AVG(CASE WHEN o.status='completed' THEN rv.rating END),2) AS avg_rating,
       COALESCE(SUM(o.status='refunded'),0) AS refunds,
       COALESCE(ROUND(100*SUM(o.status='refunded')/NULLIF(SUM(o.status IN ('completed','refunded')),0),1),0) AS refund_rate
FROM users u LEFT JOIN products p ON p.seller_id=u.user_id
LEFT JOIN orders o ON o.product_id=p.product_id
LEFT JOIN order_reviews rv ON rv.order_id=o.order_id
GROUP BY u.user_id,u.username;

CREATE OR REPLACE VIEW v_category_trend AS
SELECT c.category_id,c.category_name,COALESCE(l.listings_7d,0) AS listings_7d,
       COALESCE(s.sales_7d,0) AS sales_7d,s.avg_sale_price_7d
FROM categories c
LEFT JOIN (SELECT category_id,COUNT(*) AS listings_7d FROM products
           WHERE created_at>=CURDATE()-INTERVAL 6 DAY GROUP BY category_id) l ON l.category_id=c.category_id
LEFT JOIN (SELECT p.category_id,COUNT(*) AS sales_7d,ROUND(AVG(o.transaction_price),2) AS avg_sale_price_7d
           FROM orders o JOIN products p ON p.product_id=o.product_id
           WHERE o.status='completed' AND o.completed_at>=CURDATE()-INTERVAL 6 DAY
           GROUP BY p.category_id) s ON s.category_id=c.category_id;
