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
  dormitory_id BIGINT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (dormitory_id) REFERENCES locations(location_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS categories (
  category_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  category_name VARCHAR(80) NOT NULL UNIQUE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS products (
  product_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  seller_id BIGINT NOT NULL,
  category_id BIGINT NOT NULL,
  title VARCHAR(150) NOT NULL,
  description TEXT,
  price DECIMAL(10,2) NOT NULL,
  status ENUM('available','sold','removed') NOT NULL DEFAULT 'available',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (seller_id) REFERENCES users(user_id),
  FOREIGN KEY (category_id) REFERENCES categories(category_id),
  CHECK (price > 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS orders (
  order_id BIGINT PRIMARY KEY AUTO_INCREMENT,
  product_id BIGINT NOT NULL UNIQUE,
  buyer_id BIGINT NOT NULL,
  transaction_price DECIMAL(10,2) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (product_id) REFERENCES products(product_id),
  FOREIGN KEY (buyer_id) REFERENCES users(user_id),
  CHECK (transaction_price > 0)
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
  KEY idx_message_thread (conversation_id, message_id),
  FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id) ON DELETE CASCADE,
  FOREIGN KEY (sender_id) REFERENCES users(user_id)
) ENGINE=InnoDB;
