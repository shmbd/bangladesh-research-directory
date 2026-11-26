#!/usr/bin/env python3
"""
Database migration runner for Bangladesh Research Directory (BRD).
Applies ordered SQL migrations in database/migrations/ idempotently and tracks
checksums in schema_migrations.
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

import psycopg

ROOT_DIR = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = ROOT_DIR / "database" / "migrations"


def load_database_url() -> str:
    env_url = os.environ.get("DATABASE_URL")
    if env_url:
        return env_url
    env_file = ROOT_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and line.startswith("DATABASE_URL="):
                return line.split("=", 1)[1].strip()
    return "postgresql://brd_user:brd_secure_password@localhost:5432/brd_db"


def run_migrations() -> None:
    db_url = load_database_url()
    sql_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not sql_files:
        print("No SQL migration files found.")
        return

    with psycopg.connect(db_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version VARCHAR(128) PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    checksum VARCHAR(128)
                );
                """
            )
            cur.execute("SELECT version, checksum FROM schema_migrations;")
            applied = {row[0]: row[1] for row in cur.fetchall()}

            for sql_file in sql_files:
                version = sql_file.name
                content = sql_file.read_text(encoding="utf-8")
                checksum = hashlib.sha256(content.encode("utf-8")).hexdigest()
                if version in applied and applied[version] == checksum:
                    print(f"[SKIP] {version} (already applied)")
                    continue
                print(f"[APPLY] {version} ...")
                cur.execute(content)
                cur.execute(
                    """
                    INSERT INTO schema_migrations (version, checksum, applied_at)
                    VALUES (%s, %s, NOW())
                    ON CONFLICT (version) DO UPDATE SET checksum = EXCLUDED.checksum, applied_at = NOW();
                    """,
                    (version, checksum),
                )
                print(f"[OK] {version}")


if __name__ == "__main__":
    try:
        run_migrations()
    except Exception as exc:
        print(f"Migration failed: {exc}", file=sys.stderr)
        sys.exit(1)
