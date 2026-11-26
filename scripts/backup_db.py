#!/usr/bin/env python3
"""
Automated PostgreSQL Backup Utility for Bangladesh Research Directory.
Creates timestamped compressed pg_dump archives in gitignored `backups/`
and supports optional GPG/OpenSSL passphrase encryption via BACKUP_ENCRYPTION_KEY.
"""
from __future__ import annotations

import gzip
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKUP_DIR = ROOT_DIR / "backups"


def load_database_url() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    env_file = ROOT_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.strip().startswith("DATABASE_URL="):
                return line.split("=", 1)[1].strip()
    return "postgresql://brd_user:brd_secure_password@localhost:5432/brd_db"


def create_backup() -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    raw_sql = BACKUP_DIR / f"brd_backup_{ts}.sql"
    gz_path = BACKUP_DIR / f"brd_backup_{ts}.sql.gz"

    db_url = load_database_url()
    subprocess.run(["pg_dump", "--no-owner", "--no-privileges", "-f", str(raw_sql), db_url], check=True)

    with raw_sql.open("rb") as f_in, gzip.open(gz_path, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    raw_sql.unlink(missing_ok=True)

    enc_key = os.environ.get("BACKUP_ENCRYPTION_KEY", "").strip()
    if enc_key and shutil.which("openssl"):
        enc_path = Path(f"{gz_path}.enc")
        subprocess.run(
            [
                "openssl", "enc", "-aes-256-cbc", "-salt", "-pbkdf2",
                "-in", str(gz_path),
                "-out", str(enc_path),
                "-pass", f"env:BACKUP_ENCRYPTION_KEY",
            ],
            check=True,
        )
        gz_path.unlink(missing_ok=True)
        return enc_path

    return gz_path


if __name__ == "__main__":
    out = create_backup()
    print(f"Backup created successfully: {out}")
