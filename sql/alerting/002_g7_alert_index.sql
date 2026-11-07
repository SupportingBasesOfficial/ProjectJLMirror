BEGIN;

-- Index to accelerate list-alerts queries ordered by opened_at DESC.
CREATE INDEX IF NOT EXISTS idx_alerting_alert_opened_at
  ON alerting.alert(opened_at DESC);

-- Index for active-alert lookups by tenant (tenant_id + opened_at covers the
-- most common filter pattern: WHERE tenant_id=? AND resolved_at IS NULL
-- ORDER BY opened_at DESC).
CREATE INDEX IF NOT EXISTS idx_alerting_alert_tenant_opened
  ON alerting.alert(tenant_id, opened_at DESC)
  WHERE resolved_at IS NULL;

COMMIT;
