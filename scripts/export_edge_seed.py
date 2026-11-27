#!/usr/bin/env python3
"""
Exports all verified University of Dhaka qualifying faculty (Assistant Professor+ and
>= 10 publications, imported from `du_all_faculties.csv` and enriched from `du.ac.bd`)
to `cloudflare/src/seed_data.json` and `cloudflare/public/seed_data.json`.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from fastapi.encoders import jsonable_encoder  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from apps.api.main import app  # noqa: E402
from apps.api.routers.public import get_researcher_profile  # noqa: E402


def main() -> None:
    client = TestClient(app)

    statistics = client.get("/api/v1/statistics").json()
    institutions = client.get("/api/v1/institutions?page_size=100").json()["items"]
    disciplines = client.get("/api/v1/disciplines").json()
    categories = client.get("/api/v1/categories").json()["items"]
    departments = client.get("/api/v1/departments?page_size=100").json()["items"]
    publications = client.get("/api/v1/publications?page_size=60").json()["items"]
    collaborations = client.get("/api/v1/collaborations").json()

    # Fetch all pages of qualifying DU faculty
    researchers: list[dict] = []
    page = 1
    while True:
        res_page = client.get(f"/api/v1/researchers?page_size=100&page={page}&sort_by=publications").json()
        researchers.extend(res_page["items"])
        if page >= res_page["total_pages"]:
            break
        page += 1

    # Build parent slug lookup so discipline filtering includes subdisciplines seamlessly
    id_to_disc = {str(d["id"]): d for d in disciplines.get("flat", [])}
    slug_to_parent_slug: dict[str, str] = {}
    for d in disciplines.get("flat", []):
        pid = str(d["parent_id"]) if d.get("parent_id") else None
        if pid and pid in id_to_disc:
            slug_to_parent_slug[d["slug"]] = id_to_disc[pid]["slug"]

    # Export compact profile details (appointments, qualifications, disciplines, up to 6 publications)
    profiles: dict[str, dict] = {}
    for r in researchers:
        slug = r["slug"]
        prof = jsonable_encoder(get_researcher_profile(slug))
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

        profiles[slug] = {
            "profile": prof["profile"],
            "appointments": (prof.get("appointments") or [])[:4],
            "qualifications": (prof.get("qualifications") or [])[:5],
            "disciplines": prof.get("disciplines") or [],
            "publications": (prof.get("publications") or [])[:6],
        }

    # Sync featured profiles in statistics with discipline_slugs too
    slug_map = {r["slug"]: r for r in researchers}
    statistics["recently_verified_profiles"] = [
        slug_map.get(fp["slug"], fp) for fp in (statistics.get("recently_verified_profiles") or [])
    ]

    payload = {
        "generated_from": "PostgreSQL brd_db — University of Dhaka All Qualifying Faculty (du_all_faculties.csv)",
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
