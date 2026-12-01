USE campusconnect;
-- Existing messages predate unread tracking; mark them read to avoid a false alert flood.
ALTER TABLE conversation_messages
  ADD COLUMN read_at DATETIME NULL AFTER created_at,
  ADD KEY idx_message_unread (conversation_id, read_at, sender_id);
UPDATE conversation_messages SET read_at=created_at WHERE read_at IS NULL;
