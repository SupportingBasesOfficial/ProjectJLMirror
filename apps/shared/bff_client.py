"""HMAC-signing HTTP client for BFF → FastAPI internal calls.

Usage:
    from apps.shared.bff_client import ApiClient

    client = ApiClient()  # reads BFF_API_URL and BFF_INTERNAL_SECRET from env
    result = client.post(
        "/api/v1/monitoring/sources",
        body={"display_name": "...", ...},
        principal_id="principal-a",
        tenant_id="tenant:prod-123",
    )

The client signs every request with:
    HMAC-SHA256(BFF_INTERNAL_SECRET, "{METHOD}\\n{PATH}\\n{TS}\\n{PRINCIPAL}\\n{TENANT}")

and attaches X-BFF-Principal / X-BFF-Tenant / X-BFF-Ts / X-BFF-Sig headers.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
from http.client import HTTPConnection, HTTPSConnection
from urllib.parse import urlparse


class ApiClient:
    """Synchronous HMAC-signed client for BFF → FastAPI calls."""

    def __init__(
        self,
        base_url: str | None = None,
        secret: str | None = None,
    ) -> None:
        self._base_url = (base_url or os.environ.get("BFF_API_URL", "http://localhost:8000")).rstrip("/")
        self._secret = secret or os.environ.get("BFF_INTERNAL_SECRET", "")
        if not self._secret:
            raise RuntimeError("BFF_INTERNAL_SECRET is not set")

    def _sign(self, *, method: str, path: str, principal_id: str, tenant_id: str) -> dict[str, str]:
        ts = str(int(time.time()))
        message = f"{method}\n{path}\n{ts}\n{principal_id}\n{tenant_id}"
        sig = hmac.new(
            self._secret.encode("utf-8"),
            message.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return {
            "X-BFF-Principal": principal_id,
            "X-BFF-Tenant": tenant_id,
            "X-BFF-Ts": ts,
            "X-BFF-Sig": sig,
        }

    def _connection(self):
        parsed = urlparse(self._base_url)
        if parsed.scheme == "https":
            return HTTPSConnection(parsed.hostname, parsed.port or 443, timeout=30)
        return HTTPConnection(parsed.hostname, parsed.port or 80, timeout=30)

    def post(
        self,
        path: str,
        body: dict,
        *,
        principal_id: str,
        tenant_id: str,
    ) -> dict:
        payload = json.dumps(body).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Content-Length": str(len(payload)),
            **self._sign(method="POST", path=path, principal_id=principal_id, tenant_id=tenant_id),
        }
        conn = self._connection()
        try:
            conn.request("POST", path, body=payload, headers=headers)
            resp = conn.getresponse()
            data = resp.read().decode("utf-8")
        finally:
            conn.close()
        if resp.status >= 400:
            raise RuntimeError(f"API {resp.status} {path}: {data[:500]}")
        return json.loads(data)

    def get(
        self,
        path: str,
        *,
        principal_id: str,
        tenant_id: str,
    ) -> dict:
        headers = self._sign(method="GET", path=path, principal_id=principal_id, tenant_id=tenant_id)
        conn = self._connection()
        try:
            conn.request("GET", path, headers=headers)
            resp = conn.getresponse()
            data = resp.read().decode("utf-8")
        finally:
            conn.close()
        if resp.status >= 400:
            raise RuntimeError(f"API {resp.status} {path}: {data[:500]}")
        return json.loads(data)
