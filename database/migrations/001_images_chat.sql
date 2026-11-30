USE campusconnect;
-- Apply once to a database created before product images and chat were added.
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
