"""Outbox dispatcher worker.

Claims pending outbox messages from system.async_outbox_dispatch and delivers
them to the configured ALERTING_WEBHOOK_URL (or logs if not configured).

Uses at-least-once semantics: a claim expires after 30s and the row reverts to
pending if not marked published, allowing redispatch. After _MAX_ATTEMPTS the
row is quarantined for manual review.
"""

from __future__ import annotations

import json
import logging
import socket
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone

import psycopg
from psycopg.rows import dict_row

from app.config import settings

logger = logging.getLogger(__name__)

_CLAIM_TTL_SECONDS = 30
_MAX_ATTEMPTS = 5
_WORKER_ID = f"outbox-dispatcher@{socket.gethostname()}"


def run_outbox_dispatcher() -> None:
    """Run the outbox dispatcher loop."""
    logger.info("Starting outbox dispatcher worker (interval=%ds)", settings.worker_outbox_dispatch_interval)
    while True:
        try:
            _dispatch_cycle()
        except Exception:
            logger.exception("Outbox dispatch cycle failed")
        time.sleep(settings.worker_outbox_dispatch_interval)


def _dispatch_cycle() -> None:
    """Claim the next pending outbox message and dispatch it."""
    if settings.is_development:
        logger.debug("Outbox dispatch cycle (no-op in dev mode — outbox is in-memory)")
        return

    with psycopg.connect(settings.database_migration_url, row_factory=dict_row) as conn:
        row = _claim_next(conn)
        if row is None:
            return

        record_id = row["outbox_record_id"]
        attempt = row["attempt_count"] + 1
        logger.info("Dispatching outbox record %s (attempt %d)", record_id, attempt)

        try:
            receipt = _deliver(row)
            _mark_published(conn, record_id, receipt)
            logger.info("Outbox record %s published (receipt=%s)", record_id, receipt)
        except Exception as exc:
            if attempt >= _MAX_ATTEMPTS:
                _quarantine(conn, record_id, error_class=type(exc).__name__)
                logger.error("Outbox record %s quarantined after %d attempts: %s", record_id, attempt, exc)
            else:
                _release(conn, record_id)
                logger.warning("Outbox record %s dispatch failed (attempt %d), released: %s", record_id, attempt, exc)


def _claim_next(conn: psycopg.Connection) -> dict | None:
    """Atomically claim the next dispatchable row. Returns None if nothing is pending."""
    with conn.cursor() as cur:
        cur.execute(
            """
            WITH candidate AS (
                SELECT d.outbox_record_id
                  FROM system.async_outbox_dispatch d
                 WHERE (d.state = 'pending'
                        AND (d.next_attempt_at IS NULL OR d.next_attempt_at <= NOW()))
                    OR (d.state = 'claimed' AND d.claim_expires_at < NOW())
                 ORDER BY d.outbox_record_id
                 LIMIT 1
                 FOR UPDATE OF d SKIP LOCKED
            )
            UPDATE system.async_outbox_dispatch d
               SET state            = 'claimed',
                   claim_owner      = %s,
                   claim_generation  = d.claim_generation + 1,
                   claim_expires_at  = NOW() + INTERVAL '%s seconds',
                   attempt_count     = d.attempt_count + 1,
                   updated_at        = NOW()
              FROM candidate
             WHERE d.outbox_record_id = candidate.outbox_record_id
            RETURNING d.outbox_record_id, d.attempt_count
            """,
            (_WORKER_ID, _CLAIM_TTL_SECONDS),
        )
        dispatch_row = cur.fetchone()
        if dispatch_row is None:
            conn.commit()
            return None

        record_id = dispatch_row["outbox_record_id"]
        cur.execute(
            """
            SELECT m.outbox_record_id,
                   m.message_class,
                   m.contract_name,
                   m.contract_version,
                   m.producer,
                   m.tenant_id,
                   m.subject_type,
                   m.subject_id,
                   m.correlation_id,
                   m.serialization_profile_id,
                   encode(m.encoded_payload, 'escape') AS encoded_payload,
                   m.committed_at,
                   d.attempt_count
              FROM system.async_outbox_message m
              JOIN system.async_outbox_dispatch d USING (outbox_record_id)
             WHERE m.outbox_record_id = %s
            """,
            (record_id,),
        )
        full_row = cur.fetchone()
        conn.commit()
        return full_row


def _deliver(row: dict) -> str:
    """Deliver the message to ALERTING_WEBHOOK_URL or log it. Returns a receipt ref."""
    webhook_url = settings.alerting_webhook_url
    payload = {
        "outbox_record_id": row["outbox_record_id"],
        "message_class": row["message_class"],
        "contract_name": row["contract_name"],
        "contract_version": row["contract_version"],
        "producer": row["producer"],
        "tenant_id": row["tenant_id"],
        "subject_type": row["subject_type"],
        "subject_id": row["subject_id"],
        "correlation_id": row["correlation_id"],
        "serialization_profile_id": row["serialization_profile_id"],
        "encoded_payload": row["encoded_payload"],
        "committed_at": str(row["committed_at"]),
    }
    body = json.dumps(payload).encode("utf-8")

    if not webhook_url:
        logger.info(
            "No ALERTING_WEBHOOK_URL configured — logging outbox record %s: contract=%s/%s",
            row["outbox_record_id"],
            row["contract_name"],
            row["contract_version"],
        )
        return f"log:{row['outbox_record_id']}"

    req = urllib.request.Request(
        webhook_url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        receipt_body = resp.read(256).decode("utf-8", errors="replace").strip()
    return receipt_body or f"http:{resp.status}"


def _mark_published(conn: psycopg.Connection, record_id: int, receipt: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE system.async_outbox_dispatch
               SET state             = 'published',
                   claim_owner       = NULL,
                   claim_expires_at  = NULL,
                   published_at      = NOW(),
                   broker_receipt_ref = %s,
                   updated_at        = NOW()
             WHERE outbox_record_id = %s
            """,
            (receipt[:1024], record_id),
        )
    conn.commit()


def _release(conn: psycopg.Connection, record_id: int) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE system.async_outbox_dispatch
               SET state            = 'pending',
                   claim_owner      = NULL,
                   claim_expires_at = NULL,
                   next_attempt_at  = NOW() + INTERVAL '30 seconds',
                   updated_at       = NOW()
             WHERE outbox_record_id = %s
            """,
            (record_id,),
        )
    conn.commit()


def _quarantine(conn: psycopg.Connection, record_id: int, error_class: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE system.async_outbox_dispatch
               SET state            = 'quarantined',
                   claim_owner      = NULL,
                   claim_expires_at = NULL,
                   last_error_class = %s,
                   updated_at       = NOW()
             WHERE outbox_record_id = %s
            """,
            (error_class, record_id),
        )
    conn.commit()
