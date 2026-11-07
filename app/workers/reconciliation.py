"""Reconciliation worker.

Runs cross-authority reconciliation for async operations (ADR-008/009).
Releases stale claims on:
  - system.async_outbox_dispatch (expired claim_expires_at)
  - monitoring.monitoring_sync_operation (stuck claimed operations)
"""

from __future__ import annotations

import logging
import time

import psycopg
from psycopg.rows import dict_row

from app.config import settings

logger = logging.getLogger(__name__)

_SYNC_OP_CLAIM_MAX_SECONDS = 300


def run_reconciliation_worker() -> None:
    """Run the reconciliation worker loop."""
    logger.info("Starting reconciliation worker (interval=%ds)", settings.worker_reconciliation_interval)
    while True:
        try:
            _reconciliation_cycle()
        except Exception:
            logger.exception("Reconciliation cycle failed")
        time.sleep(settings.worker_reconciliation_interval)


def _reconciliation_cycle() -> None:
    """One reconciliation cycle."""
    if settings.is_development:
        logger.debug("Reconciliation cycle (no-op in dev mode)")
        return

    with psycopg.connect(settings.database_migration_url, row_factory=dict_row) as conn:
        outbox_released = _release_expired_outbox_claims(conn)
        sync_released = _release_stuck_sync_ops(conn)

    if outbox_released:
        logger.info("Reconciliation: released %d expired outbox claims", outbox_released)
    if sync_released:
        logger.info("Reconciliation: released %d stuck monitoring sync ops", sync_released)


def _release_expired_outbox_claims(conn: psycopg.Connection) -> int:
    """Reset claimed-but-expired outbox dispatch rows back to pending."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE system.async_outbox_dispatch
               SET state            = 'pending',
                   claim_owner      = NULL,
                   claim_expires_at = NULL,
                   next_attempt_at  = NOW() + INTERVAL '10 seconds',
                   updated_at       = NOW()
             WHERE state = 'claimed'
               AND claim_expires_at < NOW()
            """
        )
        count = cur.rowcount
    conn.commit()
    return count


def _release_stuck_sync_ops(conn: psycopg.Connection) -> int:
    """Reset monitoring sync operations that have been claimed for too long.

    Checks started_at (set when claim_token is first acquired) to identify ops
    that exceeded _SYNC_OP_CLAIM_MAX_SECONDS and reset them back to pending.
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE monitoring.monitoring_sync_operation
               SET state       = 'pending',
                   claim_token = NULL,
                   started_at  = NULL
             WHERE claim_token IS NOT NULL
               AND state = 'running'
               AND started_at < NOW() - INTERVAL '%s seconds'
            """,
            (_SYNC_OP_CLAIM_MAX_SECONDS,),
        )
        count = cur.rowcount
    conn.commit()
    return count
