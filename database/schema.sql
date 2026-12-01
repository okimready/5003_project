CREATE DATABASE IF NOT EXISTS campusconnect CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE campusconnect;

CREATE TABLE IF NOT EXISTS locations (
  location_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  location_name VARCHAR(100) NOT NULL UNIQUE,
  location_type ENUM('campus','dormitory','other') NOT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS users (
  user_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  username VARCHAR(60) NOT NULL,
  email VARCHAR(255) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('user','moderator','admin') NOT NULL DEFAULT 'user',
  dormitory_id BIGINT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (dormitory_id) REFERENCES locations(location_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS categories (
  category_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  category_name VARCHAR(80) NOT NULL UNIQUE,
  is_active TINYINT(1) NOT NULL DEFAULT 1
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS products (
  product_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  seller_id BIGINT NOT NULL,
  category_id BIGINT NOT NULL,
  title VARCHAR(150) NOT NULL,
  description TEXT,
  price DECIMAL(10,2) NOT NULL,
  item_condition ENUM('new','like_new','good','fair') NOT NULL DEFAULT 'good',
  pickup_location_id BIGINT NULL,
  status ENUM('available','reserved','sold','removed') NOT NULL DEFAULT 'available',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_products_search (status,category_id,item_condition,pickup_location_id,price),
  FOREIGN KEY (seller_id) REFERENCES users(user_id),
  FOREIGN KEY (category_id) REFERENCES categories(category_id),
  FOREIGN KEY (pickup_location_id) REFERENCES locations(location_id),
  CHECK (price > 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS orders (
  order_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  product_id BIGINT NOT NULL,
  buyer_id BIGINT NOT NULL,
  transaction_price DECIMAL(10,2) NOT NULL,
  status ENUM('requested','awaiting_payment','awaiting_handoff','awaiting_confirmation','completed','cancelled','refunding','refunded','rejected') NOT NULL DEFAULT 'requested',
  active_product_id BIGINT GENERATED ALWAYS AS (CASE WHEN status IN ('requested','awaiting_payment','awaiting_handoff','awaiting_confirmation','refunding','completed') THEN product_id ELSE NULL END) STORED,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  accepted_at DATETIME NULL,
  paid_at DATETIME NULL,
  handed_off_at DATETIME NULL,
  refund_requested_at DATETIME NULL,
  refunded_at DATETIME NULL,
  completed_at DATETIME NULL,
  cancelled_at DATETIME NULL,
  UNIQUE KEY uq_active_order_product (active_product_id),
  KEY idx_orders_product (product_id),
  FOREIGN KEY (product_id) REFERENCES products(product_id),
  FOREIGN KEY (buyer_id) REFERENCES users(user_id),
  CHECK (transaction_price > 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS wallet_accounts (
  user_id BIGINT PRIMARY KEY,
  available_balance DECIMAL(12,2) NOT NULL DEFAULT 0,
  held_balance DECIMAL(12,2) NOT NULL DEFAULT 0,
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  CHECK (available_balance >= 0),
  CHECK (held_balance >= 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS wallet_entries (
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
  CHECK (amount_delta <> 0),
  CHECK (balance_after >= 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS order_events (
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

CREATE TABLE IF NOT EXISTS order_reviews (
  order_id BIGINT PRIMARY KEY,
  rating TINYINT NOT NULL,
  comment VARCHAR(500) NOT NULL DEFAULT '',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (order_id) REFERENCES orders(order_id),
  CHECK (rating BETWEEN 1 AND 5)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS moderation_actions (
  action_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  moderator_id BIGINT NOT NULL,
  target_type ENUM('product','ride') NOT NULL,
  target_id BIGINT NOT NULL,
  action ENUM('take_down','restore') NOT NULL DEFAULT 'take_down',
  reason VARCHAR(500) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (moderator_id) REFERENCES users(user_id),
  KEY idx_moderation_target (target_type,target_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS rides (
  ride_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  driver_id BIGINT NOT NULL,
  origin_id BIGINT NOT NULL,
  destination_id BIGINT NOT NULL,
  departure_time DATETIME NOT NULL,
  total_seats INT NOT NULL,
  available_seats INT NOT NULL,
  price_per_seat DECIMAL(10,2) NOT NULL,
  status ENUM('open','cancelled','completed') NOT NULL DEFAULT 'open',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (driver_id) REFERENCES users(user_id),
  FOREIGN KEY (origin_id) REFERENCES locations(location_id),
  FOREIGN KEY (destination_id) REFERENCES locations(location_id),
  CHECK (origin_id <> destination_id),
  CHECK (total_seats BETWEEN 1 AND 8),
  CHECK (available_seats BETWEEN 0 AND total_seats),
  CHECK (price_per_seat > 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS ride_bookings (
  booking_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  ride_id BIGINT NOT NULL,
  passenger_id BIGINT NOT NULL,
  booking_price DECIMAL(10,2) NOT NULL,
  status ENUM('active','cancelled') NOT NULL DEFAULT 'active',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_ride_passenger (ride_id, passenger_id),
  FOREIGN KEY (ride_id) REFERENCES rides(ride_id),
  FOREIGN KEY (passenger_id) REFERENCES users(user_id),
  CHECK (booking_price > 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS product_images (
  image_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  product_id BIGINT NOT NULL,
  filename VARCHAR(80) NOT NULL UNIQUE,
  position TINYINT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE,
  UNIQUE KEY uq_product_position (product_id, position),
  CHECK (position BETWEEN 1 AND 4)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS conversations (
  conversation_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  subject_type ENUM('product','ride') NOT NULL,
  subject_id BIGINT NOT NULL,
  starter_id BIGINT NOT NULL,
  owner_id BIGINT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_subject_starter (subject_type, subject_id, starter_id),
  KEY idx_conversation_owner (owner_id, created_at),
  FOREIGN KEY (starter_id) REFERENCES users(user_id),
  FOREIGN KEY (owner_id) REFERENCES users(user_id),
  CHECK (starter_id <> owner_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS conversation_messages (
  message_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  conversation_id BIGINT NOT NULL,
  sender_id BIGINT NOT NULL,
  body VARCHAR(2000) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  read_at DATETIME NULL,
  KEY idx_message_thread (conversation_id, message_id),
  KEY idx_message_unread (conversation_id, read_at, sender_id),
  FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id) ON DELETE CASCADE,
  FOREIGN KEY (sender_id) REFERENCES users(user_id)
) ENGINE=InnoDB;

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
