"""Synchronous psycopg3 database wrappers for BFF servers.

Replaces the dev-only ``Pg`` class (subprocess docker exec psql) with a real
psycopg3 connection that works in production. The connection URL is read from
the DATABASE_URL environment variable.

Usage::

    from apps.shared.bff_db import PsycopgDb

    db = PsycopgDb()
    rows = db.fetchall("SELECT ... FROM ... WHERE tenant_id = %s", tenant_id)
    db.execute("SELECT monitoring.some_function(%s, %s)", arg1, arg2)
"""

from __future__ import annotations

import os
import re
from typing import Any

import psycopg


_DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://jlmirror_app:app_password@localhost:5432/jlmirror",
)


class PsycopgDb:
    """Thin synchronous psycopg3 wrapper for BFF read operations."""

    def __init__(self, database_url: str | None = None) -> None:
        self._url = database_url or _DATABASE_URL

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(self._url, row_factory=psycopg.rows.dict_row)

    def fetchone(self, sql: str, *params: Any) -> dict | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return cur.fetchone()

    def fetchall(self, sql: str, *params: Any) -> list[dict]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return cur.fetchall()

    def execute(self, sql: str, *params: Any) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
            conn.commit()

    def execute_returning(self, sql: str, *params: Any) -> dict | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                row = cur.fetchone()
            conn.commit()
        return row

    def script(self, sql: str, params: dict[str, Any]) -> str:
        """Execute a psycopg3 query with %(name)s placeholders, return first column of first row."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                row = cur.fetchone()
                if row is None:
                    return ""
                return str(next(iter(row.values())))


class PsycopgPg:
    """Drop-in replacement for the BFF ``Pg`` class (subprocess docker exec psql).

    Implements the same ``query(sql, **variables)`` interface but uses psycopg3
    instead of subprocess. The SQL uses psql ``:'var'`` placeholder syntax which
    is automatically converted to psycopg3 ``%(var)s`` named placeholders.

    The BEGIN / COMMIT wrappers and SET LOCAL statements in the existing query
    blocks are handled by splitting the SQL on ``;`` and executing each
    statement within a single psycopg3 transaction.
    """

    _PSQL_VAR = re.compile(r":'(\w+)'")
    _SKIP = frozenset({"BEGIN", "COMMIT"})

    def __init__(self, database_url: str | None = None) -> None:
        self._url = database_url or _DATABASE_URL

    def query(self, sql: str, **variables: str) -> str:
        pg_sql = self._PSQL_VAR.sub(r"%(\1)s", sql)
        stmts = [
            s.strip()
            for s in pg_sql.split(";")
            if s.strip() and s.strip().upper() not in self._SKIP
        ]
        result: str = ""
        with psycopg.connect(self._url) as conn:
            with conn.cursor() as cur:
                for stmt in stmts:
                    has_params = "%(" in stmt
                    cur.execute(stmt, variables if has_params else None)
                    if cur.description:
                        row = cur.fetchone()
                        result = str(row[0]) if row and row[0] is not None else ""
        return result
