#!/usr/bin/env python3
"""
Exports verified PostgreSQL dataset (strictly filtered for University of Dhaka initial launch:
Assistant Professor+ and >= 10 publications) to `cloudflare/src/seed_data.json` and
`cloudflare/public/seed_data.json` for Cloudflare Workers and GitHub Pages deployments.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from apps.api.main import app  # noqa: E402


def main() -> None:
    client = TestClient(app)

    statistics = client.get("/api/v1/statistics").json()
    researchers = client.get("/api/v1/researchers?page_size=100&sort_by=publications").json()["items"]
    institutions = client.get("/api/v1/institutions?page_size=100").json()["items"]
    disciplines = client.get("/api/v1/disciplines").json()
    categories = client.get("/api/v1/categories").json()["items"]
    departments = client.get("/api/v1/departments?page_size=100").json()["items"]
    publications = client.get("/api/v1/publications?page_size=100").json()["items"]
    collaborations = client.get("/api/v1/collaborations").json()

    # Build parent slug lookup so discipline filtering includes subdisciplines seamlessly
    id_to_disc = {str(d["id"]): d for d in disciplines.get("flat", [])}
    slug_to_parent_slug: dict[str, str] = {}
    for d in disciplines.get("flat", []):
        pid = str(d["parent_id"]) if d.get("parent_id") else None
        if pid and pid in id_to_disc:
            slug_to_parent_slug[d["slug"]] = id_to_disc[pid]["slug"]

    profiles: dict[str, dict] = {}
    for r in researchers:
        slug = r["slug"]
        prof = client.get(f"/api/v1/researchers/{slug}").json()
        # Trim embedded publications per profile to 25 most recent to keep bundle compact & fast
        if len(prof.get("publications") or []) > 25:
            prof["publications"] = prof["publications"][:25]
        profiles[slug] = prof

        # Attach full list of discipline slugs (including parent field slugs) for exact client/edge filtering
        dslugs: set[str] = set()
        if r.get("primary_discipline_slug"):
            s = r["primary_discipline_slug"]
            dslugs.add(s)
            if s in slug_to_parent_slug:
                dslugs.add(slug_to_parent_slug[s])
        for d in prof.get("disciplines") or []:
            s = d.get("slug")
            if s:
                dslugs.add(s)
                if s in slug_to_parent_slug:
                    dslugs.add(slug_to_parent_slug[s])
        r["discipline_slugs"] = sorted(dslugs)

    payload = {
        "generated_from": "PostgreSQL brd_db — University of Dhaka Qualifying Faculty (Asst. Prof+ & >=10 pubs)",
        "statistics": statistics,
        "researchers": researchers,
        "profiles": profiles,
        "institutions": institutions,
        "publications": publications,
        "disciplines": disciplines,
        "categories": categories,
        "departments": departments,
        "collaborations": collaborations,
    }

    src_target = ROOT_DIR / "cloudflare" / "src" / "seed_data.json"
    pub_target = ROOT_DIR / "cloudflare" / "public" / "seed_data.json"
    src_target.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    shutil.copy2(src_target, pub_target)
    print(
        f"Exported seed_data.json ({src_target.stat().st_size / 1024:.1f} KiB): "
        f"{len(researchers)} DU faculty, {len(institutions)} active institution(s), "
        f"{len(departments)} DU units."
    )


if __name__ == "__main__":
    main()
