"""
PostgreSQL Connection Pool & RLS Role Session Context Manager.
Sets `app.current_user_role` per request so PostgreSQL Row Level Security policies
actively enforce public vs administrative visibility boundaries.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from apps.api.config import get_settings

_pool: ConnectionPool | None = None


def get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        settings = get_settings()
        _pool = ConnectionPool(
            conninfo=settings.database_url,
            min_size=2,
            max_size=16,
            open=True,
            kwargs={"row_factory": dict_row},
        )
    return _pool


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def db_session(role: str = "public_visitor") -> Iterator[Any]:
    pool = get_pool()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT set_config('app.current_user_role', %s, false);", (role,))
        try:
            yield conn
        finally:
            with conn.cursor() as cur:
                cur.execute("SELECT set_config('app.current_user_role', 'public_visitor', false);")
