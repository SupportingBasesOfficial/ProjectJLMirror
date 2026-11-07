"""HMAC-based BFF authentication for internal BFF → API calls.

The BFF signs every request with HMAC-SHA256 over:
    {METHOD}\\n{PATH}\\n{TIMESTAMP}\\n{PRINCIPAL_ID}\\n{TENANT_ID}

Headers sent by the BFF:
    X-BFF-Principal  — principal_id of the authenticated browser user
    X-BFF-Tenant     — tenant_id resolved from the request path / session
    X-BFF-Ts         — Unix timestamp (seconds, string)
    X-BFF-Sig        — HMAC-SHA256 hex digest of the message above

The 30-second replay window prevents replayed requests without requiring
distributed state.
"""

from __future__ import annotations

import hashlib
import hmac
import time

from fastapi import HTTPException, status


_REPLAY_WINDOW_SECONDS = 30
_HEADER_PRINCIPAL = "x-bff-principal"
_HEADER_TENANT = "x-bff-tenant"
_HEADER_TS = "x-bff-ts"
_HEADER_SIG = "x-bff-sig"


def compute_bff_signature(
    *,
    secret: str,
    method: str,
    path: str,
    timestamp: str,
    principal_id: str,
    tenant_id: str,
) -> str:
    message = f"{method}\n{path}\n{timestamp}\n{principal_id}\n{tenant_id}"
    return hmac.new(
        secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def validate_bff_request(
    *,
    secret: str,
    method: str,
    path: str,
    principal_id: str | None,
    tenant_id: str | None,
    timestamp: str | None,
    signature: str | None,
) -> tuple[str, str]:
    """Validate a BFF-signed request. Returns (principal_id, tenant_id) on success."""
    if not all([principal_id, tenant_id, timestamp, signature]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing BFF authentication headers (X-BFF-Principal/Tenant/Ts/Sig).",
        )

    try:
        ts = int(timestamp)  # type: ignore[arg-type]
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid BFF timestamp.",
        )

    if abs(int(time.time()) - ts) > _REPLAY_WINDOW_SECONDS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="BFF request timestamp is outside the allowed window.",
        )

    expected = compute_bff_signature(
        secret=secret,
        method=method,
        path=path,
        timestamp=timestamp,  # type: ignore[arg-type]
        principal_id=principal_id,  # type: ignore[arg-type]
        tenant_id=tenant_id,  # type: ignore[arg-type]
    )
    if not hmac.compare_digest(expected, signature):  # type: ignore[arg-type]
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="BFF signature is invalid.",
        )

    return principal_id, tenant_id  # type: ignore[return-value]
