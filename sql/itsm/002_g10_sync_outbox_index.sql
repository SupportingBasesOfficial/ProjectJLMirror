BEGIN;

-- Composite index to accelerate the incident_sync_outbox claim query:
-- WHERE (sync_state='pending' AND available_at<=NOW())
--    OR (sync_state='dispatching' AND claim_expires_at<=NOW())
CREATE INDEX IF NOT EXISTS idx_g10_sync_outbox_state_available
  ON itsm.incident_sync_outbox(sync_state, available_at)
  WHERE sync_state IN ('pending', 'dispatching');

COMMIT;
