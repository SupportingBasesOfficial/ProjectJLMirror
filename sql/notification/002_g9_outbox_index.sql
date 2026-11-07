BEGIN;

-- Composite index to accelerate the outbox claim query:
-- WHERE state IN ('admitted') AND available_at <= NOW()
-- ORDER BY available_at, created_at
CREATE INDEX IF NOT EXISTS idx_g9_dispatch_outbox_state_available
  ON notification.notification_dispatch_outbox(state, available_at)
  WHERE state IN ('admitted', 'processing');

COMMIT;
