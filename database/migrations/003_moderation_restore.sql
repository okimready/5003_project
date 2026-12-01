USE campusconnect;
-- Record restore operations as well as takedowns; existing records were takedowns.
ALTER TABLE moderation_actions
  ADD COLUMN action ENUM('take_down','restore') NOT NULL DEFAULT 'take_down' AFTER target_id;
