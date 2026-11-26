#!/usr/bin/env python3
"""
CLI Pipeline Runner for Bangladesh Research Directory (BRD).

Supports scheduled and manual execution of:
- `initial_live_sync`: Discovers real Bangladeshi researchers from ORCID Public API v3.0,
  enriches their works via Crossref & PubMed, and syncs Bangladesh publications.
- `orcid_discovery`
- `pubmed_crossref_sync`
- `source_monitor`
- `duplicate_scan`
- `integrity_check`
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import psycopg

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from processing.identity_resolution import scan_database_for_duplicates  # noqa: E402
from workflows.pipeline_jobs import (  # noqa: E402
    enrich_researcher_from_scholarly_apis,
    run_integrity_and_staleness_checks,
    run_orcid_bangladesh_discovery_job,
    run_pubmed_and_crossref_topic_sync,
    run_source_monitoring_job,
)


def load_database_url() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    env_file = ROOT_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.strip().startswith("DATABASE_URL="):
                return line.split("=", 1)[1].strip()
    return "postgresql://brd_user:brd_secure_password@localhost:5432/brd_db"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run BRD data collection and maintenance workflows.")
    parser.add_argument(
        "command",
        choices=[
            "initial_live_sync",
            "orcid_discovery",
            "pubmed_crossref_sync",
            "source_monitor",
            "duplicate_scan",
            "integrity_check",
        ],
    )
    args = parser.parse_args()
    db_url = load_database_url()

    with psycopg.connect(db_url) as conn:
        if args.command == "initial_live_sync":
            print("[1/4] Discovering real Bangladeshi researchers via ORCID Public API v3.0...")
            orcid_res = run_orcid_bangladesh_discovery_job(
                conn,
                institution_queries=[
                    "University of Dhaka",
                    "Bangladesh University of Engineering and Technology",
                    "Bangladesh Agricultural University",
                    "icddr,b",
                    "North South University",
                    "University of Rajshahi",
                    "Jahangirnagar University",
                    "BRAC University",
                ],
                rows_per_query=4,
                approve_orcid_profiles=True,
            )
            print("ORCID discovery summary:", json.dumps(orcid_res))

            print("[2/4] Enriching published ORCID researcher profiles with Crossref & PubMed publications...")
            enriched_count = 0
            for rid in orcid_res.get("researcher_ids", [])[:12]:
                enrich_researcher_from_scholarly_apis(conn, rid)
                enriched_count += 1
            print(f"Enriched {enriched_count} researcher profiles.")

            print("[3/4] Synchronizing real Bangladesh publications from PubMed & Crossref...")
            pub_res = run_pubmed_and_crossref_topic_sync(conn, max_per_topic=5)
            print("Publication sync summary:", json.dumps(pub_res))

            print("[4/4] Running duplicate detection & database integrity checks...")
            dup_res = scan_database_for_duplicates(conn)
            integ_res = run_integrity_and_staleness_checks(conn)
            print("Duplicate scan:", json.dumps(dup_res))
            print("Integrity check:", json.dumps(integ_res))

        elif args.command == "orcid_discovery":
            print(json.dumps(run_orcid_bangladesh_discovery_job(conn, rows_per_query=5, approve_orcid_profiles=False), indent=2))
        elif args.command == "pubmed_crossref_sync":
            print(json.dumps(run_pubmed_and_crossref_topic_sync(conn, max_per_topic=6), indent=2))
        elif args.command == "source_monitor":
            print(json.dumps(run_source_monitoring_job(conn, limit=5), indent=2))
        elif args.command == "duplicate_scan":
            print(json.dumps(scan_database_for_duplicates(conn), indent=2))
        elif args.command == "integrity_check":
            print(json.dumps(run_integrity_and_staleness_checks(conn), indent=2))


if __name__ == "__main__":
    main()
