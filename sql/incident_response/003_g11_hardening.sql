BEGIN;

-- ── 1. Ensure updated_at column exists on application_error_event ───────────
-- g11_complete_action references updated_at in an UPDATE. If the DO block in
-- 001_incident_response.sql was skipped (trigger already existed), the column
-- might not have been added. This is an idempotent safety net.
ALTER TABLE incident_response.application_error_event
  ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW();

-- ── 2. Fix g11_complete_action — remove explicit updated_at from UPDATE ──────
-- The trigger trg_ir_event_updated_at already sets updated_at on every UPDATE.
-- Removing the explicit SET avoids the column dependency and duplicated work.
CREATE OR REPLACE FUNCTION incident_response.g11_complete_action(
  p_tenant_id    TEXT,
  p_request_id   TEXT,
  p_executor_id  TEXT,
  p_result_state TEXT,
  p_provider_ref TEXT,
  p_failure_class TEXT
) RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, incident_response
AS $$
DECLARE v_event_id TEXT;
BEGIN
  UPDATE incident_response.action_request
  SET status=p_result_state, provider_ref=p_provider_ref,
      failure_class=p_failure_class, claimed_until=NULL,
      updated_at=NOW()
  WHERE request_id=p_request_id AND tenant_id=p_tenant_id
    AND claimed_by=p_executor_id AND status='dispatching'
  RETURNING event_id INTO v_event_id;
  IF NOT FOUND THEN RETURN jsonb_build_object('state','conflict'); END IF;
  -- Mark parent event 'processed' when no pending/dispatching actions remain.
  -- The trigger handles updated_at automatically.
  UPDATE incident_response.application_error_event
  SET status='processed'
  WHERE event_id=v_event_id
    AND NOT EXISTS (
      SELECT 1 FROM incident_response.action_request
      WHERE event_id=v_event_id
        AND status IN ('pending','dispatching')
    );
  RETURN jsonb_build_object('state',p_result_state,'request_id',p_request_id);
END;
$$;

-- ── 3. Add SET search_path to all other G11 SECURITY DEFINER functions ───────

CREATE OR REPLACE FUNCTION incident_response.g11_get_policy(p_tenant_id TEXT)
RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, incident_response
AS $$
DECLARE v_row incident_response.policy;
BEGIN
  SELECT * INTO v_row FROM incident_response.policy WHERE tenant_id=p_tenant_id;
  IF NOT FOUND THEN RETURN NULL; END IF;
  RETURN jsonb_build_object(
    'tenant_id',v_row.tenant_id,
    'severity_threshold',v_row.severity_threshold,
    'auto_open_ticket',v_row.auto_open_ticket,
    'manual_override_only',v_row.manual_override_only,
    'notify_channels',v_row.notify_channels,
    'automation_triggers',v_row.automation_triggers,
    'updated_by',v_row.updated_by,
    'updated_at',v_row.updated_at
  );
END;
$$;

CREATE OR REPLACE FUNCTION incident_response.g11_upsert_policy(
  p_tenant_id TEXT, p_policy JSONB, p_actor_principal_id TEXT
) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, incident_response
AS $$
DECLARE
  v_threshold TEXT := COALESCE(p_policy->>'severity_threshold','HIGH');
  v_auto      BOOLEAN := COALESCE((p_policy->>'auto_open_ticket')::boolean, FALSE);
  v_manual    BOOLEAN := COALESCE((p_policy->>'manual_override_only')::boolean, FALSE);
  v_notify    JSONB   := COALESCE(p_policy->'notify_channels','[]'::jsonb);
  v_auto_tr   JSONB   := COALESCE(p_policy->'automation_triggers','[]'::jsonb);
BEGIN
  IF v_threshold NOT IN ('LOW','MEDIUM','HIGH','CRITICAL') THEN
    RAISE EXCEPTION 'g11.invalid_severity_threshold:%',v_threshold;
  END IF;
  INSERT INTO incident_response.policy
    (tenant_id,severity_threshold,auto_open_ticket,manual_override_only,
     notify_channels,automation_triggers,updated_by,updated_at)
  VALUES
    (p_tenant_id,v_threshold,v_auto,v_manual,v_notify,v_auto_tr,p_actor_principal_id,NOW())
  ON CONFLICT (tenant_id) DO UPDATE SET
    severity_threshold   = EXCLUDED.severity_threshold,
    auto_open_ticket     = EXCLUDED.auto_open_ticket,
    manual_override_only = EXCLUDED.manual_override_only,
    notify_channels      = EXCLUDED.notify_channels,
    automation_triggers  = EXCLUDED.automation_triggers,
    updated_by           = EXCLUDED.updated_by,
    updated_at           = EXCLUDED.updated_at;
  RETURN incident_response.g11_get_policy(p_tenant_id);
END;
$$;

CREATE OR REPLACE FUNCTION incident_response.g11_claim_dedupe(
  p_tenant_id TEXT, p_application_id TEXT, p_error_code TEXT, p_bucket_ts TEXT
) RETURNS BOOLEAN
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, incident_response
AS $$
BEGIN
  DELETE FROM incident_response.dedupe_entry WHERE expires_at < NOW();
  INSERT INTO incident_response.dedupe_entry
    (tenant_id,application_id,error_code,bucket_ts)
  VALUES (p_tenant_id,p_application_id,p_error_code,p_bucket_ts)
  ON CONFLICT DO NOTHING;
  RETURN FOUND;
END;
$$;

CREATE OR REPLACE FUNCTION incident_response.g11_store_event(
  p_tenant_id TEXT, p_application_id TEXT, p_error_code TEXT,
  p_error_message TEXT, p_occurred_at TEXT, p_source_principal_id TEXT,
  p_principal_id TEXT, p_operation TEXT, p_session_context TEXT,
  p_severity_hint TEXT, p_raw_payload JSONB
) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, incident_response
AS $$
DECLARE
  v_id TEXT := 'evt:'||encode(sha256(
    (p_tenant_id||E'\x1f'||p_application_id||E'\x1f'||p_error_code||E'\x1f'||
     p_occurred_at||E'\x1f'||p_source_principal_id||E'\x1f'||
     TO_CHAR(NOW(),'YYYYMMDDHH24MISSUS'))::bytea),'hex');
BEGIN
  INSERT INTO incident_response.application_error_event
    (event_id,tenant_id,application_id,error_code,error_message,occurred_at,
     source_principal_id,principal_id,operation,session_context,severity_hint,raw_payload)
  VALUES
    (v_id,p_tenant_id,p_application_id,p_error_code,p_error_message,p_occurred_at,
     p_source_principal_id,p_principal_id,p_operation,p_session_context,p_severity_hint,p_raw_payload);
  RETURN jsonb_build_object('event_id',v_id,'status','received');
END;
$$;

CREATE OR REPLACE FUNCTION incident_response.g11_enqueue_action(
  p_tenant_id TEXT, p_event_id TEXT, p_action_kind TEXT
) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, incident_response
AS $$
DECLARE
  v_id TEXT := 'req:'||encode(sha256(
    (p_tenant_id||E'\x1f'||p_event_id||E'\x1f'||p_action_kind||E'\x1f'||
     TO_CHAR(NOW(),'YYYYMMDDHH24MISSUS'))::bytea),'hex');
BEGIN
  INSERT INTO incident_response.action_request
    (request_id,tenant_id,event_id,action_kind)
  VALUES (v_id,p_tenant_id,p_event_id,p_action_kind);
  RETURN jsonb_build_object('request_id',v_id,'action_kind',p_action_kind,'status','pending');
END;
$$;

CREATE OR REPLACE FUNCTION incident_response.g11_list_events(p_tenant_id TEXT)
RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, incident_response
AS $$
BEGIN
  RETURN (
    SELECT COALESCE(jsonb_agg(jsonb_build_object(
      'event_id',event_id,'application_id',application_id,'error_code',error_code,
      'error_message',error_message,'occurred_at',occurred_at,
      'severity_hint',severity_hint,'status',status,'received_at',received_at
    ) ORDER BY received_at DESC),'[]'::jsonb)
    FROM incident_response.application_error_event
    WHERE tenant_id=p_tenant_id
    LIMIT 100
  );
END;
$$;

CREATE OR REPLACE FUNCTION incident_response.g11_get_event(p_tenant_id TEXT, p_event_id TEXT)
RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, incident_response
AS $$
DECLARE v_row incident_response.application_error_event;
BEGIN
  SELECT * INTO v_row
  FROM incident_response.application_error_event
  WHERE tenant_id=p_tenant_id AND event_id=p_event_id;
  IF NOT FOUND THEN RETURN NULL; END IF;
  RETURN TO_JSONB(v_row);
END;
$$;

CREATE OR REPLACE FUNCTION incident_response.g11_next_pending_action(p_tenant_id TEXT)
RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, incident_response
AS $$
DECLARE
  v_req  incident_response.action_request;
  v_evt  incident_response.application_error_event;
BEGIN
  SELECT r.* INTO v_req
  FROM incident_response.action_request r
  WHERE r.tenant_id=p_tenant_id
    AND r.status='pending'
    AND (r.claimed_until IS NULL OR r.claimed_until < NOW())
  ORDER BY r.created_at
  LIMIT 1
  FOR UPDATE SKIP LOCKED;
  IF NOT FOUND THEN RETURN NULL; END IF;
  SELECT * INTO v_evt
  FROM incident_response.application_error_event
  WHERE event_id=v_req.event_id AND tenant_id=p_tenant_id;
  RETURN jsonb_build_object(
    'request_id',v_req.request_id,'action_kind',v_req.action_kind,
    'attempts',v_req.attempts,'event',TO_JSONB(v_evt)
  );
END;
$$;

CREATE OR REPLACE FUNCTION incident_response.g11_claim_action(
  p_tenant_id TEXT, p_request_id TEXT, p_executor_id TEXT, p_claim_secs INTEGER
) RETURNS JSONB
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, incident_response
AS $$
BEGIN
  UPDATE incident_response.action_request
  SET status='dispatching', claimed_by=p_executor_id,
      claimed_until=NOW()+make_interval(secs=>p_claim_secs),
      attempts=attempts+1, updated_at=NOW()
  WHERE request_id=p_request_id AND tenant_id=p_tenant_id
    AND status='pending';
  IF NOT FOUND THEN RETURN jsonb_build_object('state','conflict'); END IF;
  RETURN jsonb_build_object('state','dispatching','request_id',p_request_id);
END;
$$;

CREATE OR REPLACE FUNCTION incident_response.g11_record_action_attempt(
  p_tenant_id TEXT, p_request_id TEXT,
  p_result_state TEXT, p_provider_ref TEXT, p_failure_reason TEXT
) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, incident_response
AS $$
BEGIN
  UPDATE incident_response.action_request
  SET provider_ref=p_provider_ref, failure_class=p_failure_reason,
      status=p_result_state, updated_at=NOW()
  WHERE request_id=p_request_id AND tenant_id=p_tenant_id;
END;
$$;

-- ── 4. Enable Row-Level Security on G11 tables ───────────────────────────────
-- SECURITY DEFINER functions already filter by tenant_id; RLS adds a
-- defence-in-depth layer against direct table access via jlmirror_app role.

ALTER TABLE incident_response.policy ENABLE ROW LEVEL SECURITY;
ALTER TABLE incident_response.policy FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS g11_policy_tenant ON incident_response.policy;
CREATE POLICY g11_policy_tenant ON incident_response.policy
  USING (tenant_id = current_setting('jlmirror.tenant_id', TRUE));

ALTER TABLE incident_response.application_error_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE incident_response.application_error_event FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS g11_event_tenant ON incident_response.application_error_event;
CREATE POLICY g11_event_tenant ON incident_response.application_error_event
  USING (tenant_id = current_setting('jlmirror.tenant_id', TRUE));

ALTER TABLE incident_response.dedupe_entry ENABLE ROW LEVEL SECURITY;
ALTER TABLE incident_response.dedupe_entry FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS g11_dedupe_tenant ON incident_response.dedupe_entry;
CREATE POLICY g11_dedupe_tenant ON incident_response.dedupe_entry
  USING (tenant_id = current_setting('jlmirror.tenant_id', TRUE));

ALTER TABLE incident_response.action_request ENABLE ROW LEVEL SECURITY;
ALTER TABLE incident_response.action_request FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS g11_action_tenant ON incident_response.action_request;
CREATE POLICY g11_action_tenant ON incident_response.action_request
  USING (tenant_id = current_setting('jlmirror.tenant_id', TRUE));

-- SECURITY DEFINER functions run as the definer (superuser), so RLS is
-- bypassed for them automatically — no policy exemption needed.

COMMIT;
