USE campusconnect;
-- Apply once to the schema from before administrator roles and staged orders.
ALTER TABLE users
  ADD COLUMN role ENUM('user','moderator','admin') NOT NULL DEFAULT 'user' AFTER password_hash;

ALTER TABLE categories
  ADD COLUMN is_active TINYINT(1) NOT NULL DEFAULT 1;

ALTER TABLE products
  MODIFY COLUMN status ENUM('available','reserved','sold','removed') NOT NULL DEFAULT 'available';

ALTER TABLE orders
  ADD COLUMN status ENUM('pending','accepted','completed','cancelled','rejected') NOT NULL DEFAULT 'completed' AFTER transaction_price,
  ADD COLUMN accepted_at DATETIME NULL AFTER created_at,
  ADD COLUMN completed_at DATETIME NULL AFTER accepted_at,
  ADD COLUMN cancelled_at DATETIME NULL AFTER completed_at,
  ADD COLUMN active_product_id BIGINT GENERATED ALWAYS AS (CASE WHEN status IN ('pending','accepted','completed') THEN product_id ELSE NULL END) STORED AFTER status;

ALTER TABLE orders ADD KEY idx_orders_product (product_id);
ALTER TABLE orders DROP INDEX product_id;
ALTER TABLE orders ADD UNIQUE KEY uq_active_order_product (active_product_id);
ALTER TABLE orders ALTER COLUMN status SET DEFAULT 'pending';
UPDATE orders SET completed_at=created_at WHERE status='completed' AND completed_at IS NULL;

CREATE TABLE IF NOT EXISTS moderation_actions (
  action_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  moderator_id BIGINT NOT NULL,
  target_type ENUM('product','ride') NOT NULL,
  target_id BIGINT NOT NULL,
  reason VARCHAR(500) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (moderator_id) REFERENCES users(user_id),
  KEY idx_moderation_target (target_type,target_id)
) ENGINE=InnoDB;
