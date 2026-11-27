#!/usr/bin/env python3
"""
Authoritative University of Dhaka (DU) Faculty Importer & Official Profile Enricher.

Reads `data/du_all_faculties.csv` (1,760 DU faculty records), enforces the strict BRD
inclusion criteria:
1. Minimum Academic Rank: Assistant Professor or higher (`Assistant Professor`,
   `Associate Professor`, `Professor` — strictly excluding `Lecturer`,
   `Assistant to Professor`, `Part-Time Teacher`, etc.).
2. Minimum Publications: `Publication Number >= 10`.

Enriches each qualifying researcher concurrently from their official `DU Profile Link`
(`https://www.du.ac.bd/body/faculty_details/...`) to populate:
- Name (`full_name`)
- Designation (`current_designation`, `Department`, `Faculty`)
- Google Scholar (`google_scholar_url`)
- ORCID iD (`orcid`)
- Research Area (`research_interests` from `#researchActivities` + mapped `disciplines`)
- Qualifications (`#educationInfo`) & sample publications (`#publicationInfo`)
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import psycopg
from bs4 import BeautifulSoup
from psycopg.rows import tuple_row

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from processing.normalization import (  # noqa: E402
    extract_honorific,
    generate_name_variants,
    infer_disciplines_from_text,
    make_researcher_slug,
    normalize_orcid,
    normalize_person_name,
    redact_sensitive_pii_text,
    validate_public_institutional_email,
)
from processing.publication_matcher import (  # noqa: E402
    link_publication_to_researcher,
    upsert_publication,
)

CSV_PATH = ROOT_DIR / "data" / "du_all_faculties.csv"
CACHE_PATH = ROOT_DIR / "data" / "du_faculty_enriched_cache.json"

# Comprehensive 84-department -> (discipline_slug, default_research_area_label) map
DEPT_TO_DISCIPLINE_AND_AREA: list[tuple[list[str], str, str]] = [
    (["microbiology"], "microbiology", "Microbiology & Microbial Sciences"),
    (["biochemistry and molecular biology"], "molecular-biology", "Biochemistry & Molecular Biology"),
    (["genetic engineering and biotechnology"], "biotechnology", "Genetic Engineering & Biotechnology"),
    (["clinical pharmacy", "pharmaceutical", "pharmacy"], "pharmaceutical-sciences", "Pharmaceutical Sciences & Pharmacology"),
    (["public health"], "public-health", "Public Health & Epidemiology"),
    (["clinical psychology", "educational and counselling psychology", "psychology", "communication disorders"], "medical-sciences", "Psychology & Behavioral Health Sciences"),
    (["fisheries"], "fisheries-and-aquaculture", "Fisheries & Aquatic Sciences"),
    (["oceanography"], "marine-sciences", "Oceanography & Marine Sciences"),
    (["botany"], "biological-sciences", "Plant Sciences & Botany"),
    (["zoology"], "biological-sciences", "Zoology & Animal Biodiversity"),
    (["soil, water"], "environmental-sciences", "Soil, Water & Environmental Sciences"),
    (["disaster science", "geography & environment", "geology", "meteorology"], "environmental-sciences", "Earth, Climate & Environmental Sciences"),
    (["computer science", "robotics and mechatronics", "management information systems"], "computer-science-and-ai", "Computer Science, AI & Information Systems"),
    (["electrical and electronic", "nuclear engineering", "applied chemistry & chemical engineering", "biomedical physics"], "engineering", "Engineering & Applied Technology"),
    (["theoretical and computational chemistry", "chemistry"], "chemistry", "Chemical Sciences"),
    (["theoretical physics", "physics"], "physics", "Physics & Theoretical Physical Sciences"),
    (["applied mathematics", "mathematics", "statistics"], "mathematics", "Mathematics & Statistical Sciences"),
    (["economics", "development studies", "finance", "accounting", "banking and insurance", "international business", "management", "marketing", "organization strategy", "tourism"], "economics", "Economics, Finance & Business Studies"),
    (["law"], "social-sciences", "Law, Jurisprudence & Legal Studies"),
    (["information science and library"], "education", "Information Science & Knowledge Management"),
    (["anthropology", "criminology", "international relations", "japanese studies", "mass communication", "peace and conflict", "political science", "population sciences", "printing and publication", "public administration", "sociology", "television, film", "women and gender"], "social-sciences", "Social Sciences, Governance & Policy Studies"),
    (["arabic", "bangla", "dance", "english", "history", "islamic", "linguistics", "music", "pali", "persian", "philosophy", "sanskrit", "theatre", "urdu", "world religions", "art history", "ceramic", "craft", "drawing", "graphic design", "oriental art", "printmaking", "sculpture"], "humanities", "Arts, Humanities & Cultural Studies"),
]


def load_database_url() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    env_file = ROOT_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.strip().startswith("DATABASE_URL="):
                return line.split("=", 1)[1].strip()
    return "postgresql://brd_user:brd_secure_password@localhost:5432/brd_db"


def classify_du_rank(raw_designation: str) -> tuple[str | None, str | None]:
    """
    Returns (display_designation, category_slug) ONLY if rank is Assistant Professor,
    Associate Professor, or Professor.
    Strictly rejects Lecturer, Assistant to Professor, Part-Time Teacher, etc.
    """
    if not raw_designation:
        return (None, None)
    clean = " ".join(raw_designation.strip().split())
    low = clean.lower()

    if "lecturer" in low or "assistant to professor" in low or "part-time" in low or "former" in low:
        return (None, None)

    if "associate professor" in low:
        return (clean, "associate-professor")
    if "assistant professor" in low:
        # Normalize duplicate "(On Study Leave) (on Study Leave)" typo in raw DU data
        clean = re.sub(r"\(On Study Leave\)\s*\(on Study Leave\)", "(On Study Leave)", clean, flags=re.I)
        return (clean, "assistant-professor")
    if "professor" in low:
        return (clean, "professor-emeritus")

    return (None, None)


def extract_scholar_url(scholar_col: str, combined_col: str) -> str | None:
    for raw in (scholar_col, combined_col):
        if not raw:
            continue
        for part in raw.split("|"):
            p = part.strip()
            if "scholar.google." in p.lower() and p.startswith("http"):
                return p
    return None


def extract_orcid_id(orcid_col: str, combined_col: str) -> str | None:
    for raw in (orcid_col, combined_col):
        if not raw:
            continue
        oid = normalize_orcid(raw)
        if oid:
            return oid
        m = re.search(r"(\d{4}-\d{4}-\d{4}-\d{3}[\dX])", raw, re.I)
        if m:
            return m.group(1).upper()
    return None


def resolve_dept_mapping(dept_name: str, faculty_name: str) -> tuple[str, str]:
    dlow = dept_name.lower()
    for patterns, disc_slug, area_label in DEPT_TO_DISCIPLINE_AND_AREA:
        if any(p in dlow for p in patterns):
            return disc_slug, area_label
    if "engineering" in faculty_name.lower():
        return "engineering", "Engineering & Technology"
    if "science" in faculty_name.lower():
        return "biological-sciences", "Natural & Applied Sciences"
    return "humanities", "Academic Research"


def clean_research_topic(raw: str) -> str:
    txt = " ".join(raw.split()).strip(" -•·,;:")
    txt = redact_sensitive_pii_text(txt) or ""
    return txt.strip()


def parse_du_profile_html(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "lxml")
    research_areas: list[str] = []
    bio_snippets: list[str] = []

    pane = soup.select_one("#researchActivities")
    if pane:
        tbl = pane.select_one("table")
        if tbl:
            for tr in tbl.select("tbody tr"):
                tds = [td.get_text(" ", strip=True) for td in tr.select("td")]
                if not tds:
                    continue
                subj = clean_research_topic(tds[0]) if len(tds) >= 1 else ""
                desc = clean_research_topic(tds[1]) if len(tds) >= 2 else ""
                if subj and "no research" not in subj.lower() and subj.lower() not in {"n/a", "none", "-"}:
                    # Split semicolon or newline separated short topics if concise
                    if len(subj) <= 95:
                        for part in re.split(r"[;\n•]+", subj):
                            p = part.strip(" ,.-")
                            if 3 <= len(p) <= 90 and p not in research_areas:
                                research_areas.append(p)
                    else:
                        bio_snippets.append(subj[:450])
                if desc and "no research" not in desc.lower() and desc.lower() not in {"n/a", "none", "-"}:
                    if len(desc) <= 90 and desc not in research_areas:
                        for part in re.split(r"[;\n•]+", desc):
                            p = part.strip(" ,.-")
                            if 3 <= len(p) <= 90 and p not in research_areas:
                                research_areas.append(p)
                    elif len(desc) > 90:
                        bio_snippets.append(desc[:500])

    # Parse degrees from #educationInfo
    educations: list[dict[str, Any]] = []
    edu_pane = soup.select_one("#educationInfo")
    if edu_pane:
        for tr in edu_pane.select("table tbody tr"):
            tds = [td.get_text(" ", strip=True) for td in tr.select("td")]
            if len(tds) >= 3:
                deg = tds[0].strip()
                if not deg or "no education" in deg.lower():
                    continue
                dlow = deg.lower()
                lvl = (
                    "PhD"
                    if any(k in dlow for k in ["ph.d", "phd", "doctor", "dphil"])
                    else "Masters"
                    if any(k in dlow for k in ["m.s", "msc", "master", "m.a", "mph", "m.pharm", "mba", "m.phil", "llm"])
                    else "Bachelors"
                    if any(k in dlow for k in ["b.s", "bsc", "bachelor", "b.a", "b.pharm", "hon", "llb", "bba"])
                    else "Other"
                )
                yr_str = tds[4].strip() if len(tds) >= 5 else ""
                yr = int(yr_str) if yr_str.isdigit() and 1950 <= int(yr_str) <= 2030 else None
                educations.append(
                    {
                        "degree_level": lvl,
                        "degree_title": deg[:120],
                        "subject": (tds[1].strip()[:180] or None) if len(tds) >= 2 else None,
                        "awarding_institution": (tds[2].strip()[:200] or "University") if len(tds) >= 3 else "University",
                        "awarding_country": (tds[3].strip()[:100] or None) if len(tds) >= 4 else None,
                        "graduation_year": yr,
                    }
                )

    # Parse up to 6 sample publications from #publicationInfo
    sample_pubs: list[dict[str, Any]] = []
    pub_pane = soup.select_one("#publicationInfo")
    if pub_pane:
        current_type = "journal-article"
        for tr in pub_pane.select("tr"):
            th = tr.find("th")
            if th:
                htxt = th.get_text(" ", strip=True).lower()
                if "book" in htxt:
                    current_type = "book"
                elif "conference" in htxt:
                    current_type = "proceedings-article"
                else:
                    current_type = "journal-article"
                continue
            tds = tr.find_all("td")
            if len(tds) == 2:
                cite = " ".join(tds[1].get_text(" ", strip=True).split())
                if len(cite) < 18:
                    continue
                # Extract italic title or quoted title if available, else clean citation snippet
                ital = tds[1].find("i")
                qmatch = re.search(r'"([^"]{12,240})"', cite)
                title = (
                    " ".join(ital.get_text(" ", strip=True).split()).strip(" .,")
                    if ital and len(ital.get_text(strip=True)) >= 12
                    else qmatch.group(1).strip(" .,")
                    if qmatch
                    else cite[:220]
                )
                ym = re.findall(r"\b(19[7-9]\d|20[0-2]\d)\b", cite)
                pub_year = int(ym[-1]) if ym else None
                doi_m = re.search(r"(10\.\d{4,9}/[-._;()/:A-Z0-9]+)", cite, re.I)
                doi = doi_m.group(1).rstrip(".,;)") if doi_m else None
                sample_pubs.append(
                    {
                        "title": title[:280],
                        "publication_year": pub_year,
                        "publication_type": current_type,
                        "doi": doi.lower() if doi else None,
                    }
                )
                if len(sample_pubs) >= 6:
                    break

    return {
        "research_areas": research_areas[:8],
        "biography": " ".join(bio_snippets)[:650] if bio_snippets else None,
        "educations": educations[:5],
        "sample_pubs": sample_pubs,
    }


def load_qualifying_csv_records() -> list[dict[str, Any]]:
    with CSV_PATH.open(newline="", encoding="utf-8-sig") as f:
        raw_rows = list(csv.DictReader(f))

    # Deduplicate by trailing DU employee ID while preferring academic home department
    by_emp: dict[str, dict[str, Any]] = {}
    for r in raw_rows:
        desig_clean, cat_slug = classify_du_rank(r.get("Designation") or "")
        if not desig_clean or not cat_slug:
            continue
        pub_num_raw = (r.get("Publication Number") or "0").strip()
        pub_count = int(pub_num_raw) if pub_num_raw.isdigit() else 0
        if pub_count < 10:
            continue

        du_url = (r.get("DU Profile Link") or "").strip()
        m = re.search(r"/(\d+)$", du_url)
        emp_id = m.group(1) if m else du_url

        full_name = " ".join((r.get("Name") or "").replace('"', "").split()).strip(" ,")
        if not full_name:
            continue

        entry = {
            "emp_id": emp_id,
            "full_name": full_name,
            "faculty": " ".join((r.get("Faculty") or "").split()),
            "department": " ".join((r.get("Department") or "").split()),
            "department_link": (r.get("Department Link") or "").strip() or None,
            "designation": desig_clean,
            "category_slug": cat_slug,
            "publication_count": pub_count,
            "publication_breakdown": " ".join((r.get("Publication Breakdown") or "").split()) or None,
            "google_scholar_url": extract_scholar_url(
                r.get("Google Scholar Link") or "", r.get("Google Scholar / ORCID") or ""
            ),
            "orcid": extract_orcid_id(
                r.get("ORCID Link") or "", r.get("Google Scholar / ORCID") or ""
            ),
            "public_email": validate_public_institutional_email(
                (r.get("Email") or "").strip(), ["du.ac.bd"]
            ),
            "du_profile_url": du_url,
            "secondary_departments": [],
        }

        if emp_id not in by_emp:
            by_emp[emp_id] = entry
        else:
            existing = by_emp[emp_id]
            # Prefer Chemistry over Urdu for PVC Dr. Abdus Salam (emp_id=112)
            if emp_id == "112" and "chemistry" in entry["department"].lower():
                entry["secondary_departments"] = [existing["department"]]
                by_emp[emp_id] = entry
            else:
                existing["secondary_departments"].append(entry["department"])

    return list(by_emp.values())


async def enrich_from_du_pages(records: list[dict[str, Any]], use_cache: bool = True) -> dict[str, dict[str, Any]]:
    cache: dict[str, dict[str, Any]] = {}
    if use_cache and CACHE_PATH.exists():
        try:
            cache = json.loads(CACHE_PATH.read_text())
        except Exception:
            cache = {}

    missing = [r for r in records if r["emp_id"] not in cache and r.get("du_profile_url")]
    if not missing:
        print(f"Loaded all {len(records)} DU profile enrichments from cache ({CACHE_PATH.name}).")
        return cache

    print(f"Fetching Research Areas & profile details from du.ac.bd for {len(missing)} qualifying faculty...")
    sem = asyncio.Semaphore(25)
    headers = {
        "User-Agent": "BangladeshResearchDirectory/1.0 (+https://www.du.ac.bd)",
        "Accept": "text/html,application/xhtml+xml",
    }

    async with httpx.AsyncClient(timeout=18.0, follow_redirects=True, headers=headers) as client:
        async def fetch_one(rec: dict[str, Any]) -> tuple[str, dict[str, Any]]:
            async with sem:
                for attempt in range(2):
                    try:
                        resp = await client.get(rec["du_profile_url"])
                        if resp.status_code == 200 and len(resp.text) > 500:
                            return rec["emp_id"], parse_du_profile_html(resp.text)
                    except Exception:
                        await asyncio.sleep(0.2 * (attempt + 1))
                return rec["emp_id"], {"research_areas": [], "biography": None, "educations": [], "sample_pubs": []}

        for start in range(0, len(missing), 100):
            batch = missing[start : start + 100]
            results = await asyncio.gather(*(fetch_one(r) for r in batch))
            for eid, parsed in results:
                cache[eid] = parsed
            print(f"  Enriched {min(start + 100, len(missing))}/{len(missing)} DU faculty pages...")

    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False))
    return cache


def sync_to_database(records: list[dict[str, Any]], enriched: dict[str, dict[str, Any]]) -> dict[str, Any]:
    db_url = load_database_url()
    now = datetime.now(timezone.utc)

    with psycopg.connect(db_url) as conn:
        with conn.cursor(row_factory=tuple_row) as cur:
            cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")

            cur.execute(
                "SELECT id FROM institutions WHERE slug = 'du-university-of-dhaka' OR LOWER(official_name) = 'university of dhaka' LIMIT 1;"
            )
            du_row = cur.fetchone()
            if not du_row:
                raise RuntimeError("University of Dhaka not found in `institutions` table.")
            du_id = str(du_row[0])

            # Ensure only University of Dhaka is active for initial launch (keeping 295 others extensible in draft)
            cur.execute("UPDATE institutions SET visibility = 'draft' WHERE id <> %s;", (du_id,))
            cur.execute("UPDATE institutions SET visibility = 'published' WHERE id = %s;", (du_id,))

            # Archive previous researchers first; we will publish the exact qualifying DU cohort from du_all_faculties.csv
            cur.execute("UPDATE researchers SET visibility = 'pending_approval' WHERE visibility = 'published';")
            cur.execute("UPDATE organization_units SET is_active = FALSE WHERE institution_id = %s;", (du_id,))

            # Load taxonomy
            cur.execute("SELECT id, slug, name, level, keywords, alternative_names FROM disciplines WHERE is_active = TRUE;")
            dcols = [d[0] for d in cur.description]
            taxonomy = [dict(zip(dcols, r)) for r in cur.fetchall()]
            slug_to_disc_id = {d["slug"]: str(d["id"]) for d in taxonomy}

            used_orcids: set[str] = set()
            published_total = 0
            scholar_count = 0
            orcid_count = 0

            for rec in records:
                ext = enriched.get(rec["emp_id"]) or {}
                dept_name = rec["department"]
                disc_slug, default_area = resolve_dept_mapping(dept_name, rec["faculty"])
                primary_disc_id = slug_to_disc_id.get(disc_slug) or slug_to_disc_id.get("humanities")

                raw_areas: list[str] = list(ext.get("research_areas") or [])
                if not raw_areas:
                    raw_areas = [default_area, dept_name.replace("Department of ", "")]

                # Infer additional multi-disciplinary links from extracted research areas
                inferred = infer_disciplines_from_text(
                    [dept_name, " ".join(raw_areas), ext.get("biography") or ""],
                    taxonomy,
                    max_matches=3,
                )
                disc_links = [(primary_disc_id, 1.0)] + [
                    (did, conf) for did, conf in inferred if did != primary_disc_id
                ]

                # Upsert DU Department in organization_units
                cur.execute(
                    """
                    INSERT INTO organization_units (
                        institution_id, unit_type, name, official_url,
                        primary_discipline_id, verification_status, is_active, last_checked_at
                    )
                    VALUES (%s, 'department'::org_unit_type, %s, %s, %s, 'verified', TRUE, %s)
                    ON CONFLICT (institution_id, unit_type, name) DO UPDATE SET
                        official_url = COALESCE(EXCLUDED.official_url, organization_units.official_url),
                        primary_discipline_id = EXCLUDED.primary_discipline_id,
                        verification_status = 'verified',
                        is_active = TRUE,
                        last_checked_at = EXCLUDED.last_checked_at
                    RETURNING id;
                    """,
                    (du_id, dept_name, rec["department_link"], primary_disc_id, now),
                )
                unit_id = str(cur.fetchone()[0])

                # Guard ORCID uniqueness
                oid = rec["orcid"]
                if oid and oid in used_orcids:
                    oid = None
                if oid:
                    used_orcids.add(oid)

                # Match existing researcher by institutional_profile_url or ORCID
                existing_id = None
                cur.execute(
                    "SELECT id FROM researchers WHERE institutional_profile_url = %s LIMIT 1;",
                    (rec["du_profile_url"],),
                )
                r_match = cur.fetchone()
                if r_match:
                    existing_id = str(r_match[0])
                elif oid:
                    cur.execute("SELECT id FROM researchers WHERE orcid = %s LIMIT 1;", (oid,))
                    o_match = cur.fetchone()
                    if o_match:
                        existing_id = str(o_match[0])

                # Clear conflicting ORCID on archived non-matching record if needed
                if oid and existing_id:
                    cur.execute(
                        "UPDATE researchers SET orcid = NULL WHERE orcid = %s AND id <> %s;",
                        (oid, existing_id),
                    )
                elif oid and not existing_id:
                    cur.execute("UPDATE researchers SET orcid = NULL WHERE orcid = %s;", (oid,))

                honorific, _ = extract_honorific(rec["full_name"])
                norm_name = normalize_person_name(rec["full_name"])
                variants = generate_name_variants(rec["full_name"])
                provenance = {
                    "source": "Official University of Dhaka Faculty Directory (du_all_faculties.csv)",
                    "du_profile_url": rec["du_profile_url"],
                    "faculty": rec["faculty"],
                    "publication_breakdown": rec["publication_breakdown"],
                }

                if existing_id:
                    res_id = existing_id
                    cur.execute(
                        """
                        UPDATE researchers
                        SET full_name = %s,
                            normalized_name = %s,
                            name_variants = %s,
                            honorific_title = %s,
                            biography = COALESCE(%s, biography),
                            current_institution_id = %s,
                            current_unit_id = %s,
                            current_designation = %s,
                            primary_category_slug = %s,
                            primary_discipline_id = %s,
                            research_interests = %s,
                            expertise_areas = %s,
                            keywords = %s,
                            orcid = COALESCE(%s, orcid),
                            google_scholar_url = %s,
                            institutional_profile_url = %s,
                            public_institutional_email = %s,
                            city = 'Dhaka',
                            division = 'Dhaka',
                            is_active_researcher = TRUE,
                            publication_count = %s,
                            verification_status = 'verified',
                            identity_verified = TRUE,
                            affiliation_verified = TRUE,
                            visibility = 'published',
                            merged_into_id = NULL,
                            last_verified_at = %s,
                            last_checked_at = %s,
                            provenance_summary = %s::jsonb
                        WHERE id = %s;
                        """,
                        (
                            rec["full_name"],
                            norm_name,
                            variants,
                            honorific,
                            ext.get("biography"),
                            du_id,
                            unit_id,
                            rec["designation"],
                            rec["category_slug"],
                            primary_disc_id,
                            raw_areas[:6],
                            [rec["faculty"], dept_name],
                            raw_areas[:8],
                            oid,
                            rec["google_scholar_url"],
                            rec["du_profile_url"],
                            rec["public_email"],
                            rec["publication_count"],
                            now,
                            now,
                            json.dumps(provenance),
                            res_id,
                        ),
                    )
                else:
                    new_uuid = uuid.uuid4()
                    slug = make_researcher_slug(rec["full_name"], str(new_uuid))
                    cur.execute(
                        """
                        INSERT INTO researchers (
                            id, slug, full_name, name_variants, normalized_name,
                            honorific_title, biography, current_institution_id, current_unit_id,
                            current_designation, primary_category_slug, primary_discipline_id,
                            research_interests, expertise_areas, keywords,
                            orcid, google_scholar_url, institutional_profile_url,
                            public_institutional_email, city, division,
                            is_active_researcher, publication_count,
                            verification_status, identity_verified, affiliation_verified,
                            visibility, last_verified_at, last_checked_at, provenance_summary
                        )
                        VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s,
                            %s, 'Dhaka', 'Dhaka',
                            TRUE, %s,
                            'verified', TRUE, TRUE,
                            'published', %s, %s, %s::jsonb
                        )
                        RETURNING id;
                        """,
                        (
                            new_uuid,
                            slug,
                            rec["full_name"],
                            variants,
                            norm_name,
                            honorific,
                            ext.get("biography"),
                            du_id,
                            unit_id,
                            rec["designation"],
                            rec["category_slug"],
                            primary_disc_id,
                            raw_areas[:6],
                            [rec["faculty"], dept_name],
                            raw_areas[:8],
                            oid,
                            rec["google_scholar_url"],
                            rec["du_profile_url"],
                            rec["public_email"],
                            rec["publication_count"],
                            now,
                            now,
                            json.dumps(provenance),
                        ),
                    )
                    res_id = str(cur.fetchone()[0])

                # Refresh current DU appointment if none exists
                cur.execute("SELECT COUNT(*) FROM researcher_appointments WHERE researcher_id = %s;", (res_id,))
                if cur.fetchone()[0] == 0:
                    cur.execute(
                        """
                        INSERT INTO researcher_appointments (
                            researcher_id, institution_id, institution_name_raw,
                            unit_id, unit_name_raw, designation, category_slug,
                            is_current, is_primary, verification_status, evidence_url, source_provider
                        )
                        VALUES (%s, %s, 'University of Dhaka', %s, %s, %s, %s, TRUE, TRUE, 'verified', %s, 'University of Dhaka Directory');
                        """,
                        (
                            res_id,
                            du_id,
                            unit_id,
                            dept_name,
                            rec["designation"],
                            rec["category_slug"],
                            rec["du_profile_url"],
                        ),
                    )

                # Refresh qualifications if available
                cur.execute("SELECT COUNT(*) FROM researcher_qualifications WHERE researcher_id = %s;", (res_id,))
                if cur.fetchone()[0] == 0 and ext.get("educations"):
                    for edu in ext["educations"]:
                        cur.execute(
                            """
                            INSERT INTO researcher_qualifications (
                                researcher_id, degree_level, degree_title, subject,
                                awarding_institution, awarding_country, graduation_year,
                                verification_status, source_url
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, 'verified', %s);
                            """,
                            (
                                res_id,
                                edu["degree_level"],
                                edu["degree_title"],
                                edu.get("subject"),
                                edu["awarding_institution"],
                                edu.get("awarding_country"),
                                edu.get("graduation_year"),
                                rec["du_profile_url"],
                            ),
                        )

                # Link Research Fields (disciplines)
                cur.execute("DELETE FROM researcher_disciplines WHERE researcher_id = %s;", (res_id,))
                for idx_d, (did, conf) in enumerate(disc_links[:3]):
                    if did:
                        cur.execute(
                            """
                            INSERT INTO researcher_disciplines (researcher_id, discipline_id, is_primary, confidence, assigned_source)
                            VALUES (%s, %s, %s, %s, 'du_official_directory')
                            ON CONFLICT DO NOTHING;
                            """,
                            (res_id, did, idx_d == 0, conf),
                        )

                # Link sample publications without overwriting the authoritative CSV `publication_count`
                if ext.get("sample_pubs"):
                    res_ctx = {
                        "id": res_id,
                        "full_name": rec["full_name"],
                        "orcid": oid,
                        "openalex_author_id": None,
                        "institution_name": "University of Dhaka",
                        "institution_short_name": "DU",
                    }
                    for sp in ext["sample_pubs"][:5]:
                        pub_payload = {
                            "title": sp["title"],
                            "doi": sp.get("doi"),
                            "publication_year": sp.get("publication_year"),
                            "publication_type": sp.get("publication_type"),
                            "landing_page_url": f"https://doi.org/{sp['doi']}" if sp.get("doi") else rec["du_profile_url"],
                            "authors": [{"name": rec["full_name"], "affiliation": "University of Dhaka"}],
                            "source_provider": "du_official_profile",
                            "primary_discipline_id": primary_disc_id,
                        }
                        pub_id = upsert_publication(cur, pub_payload)
                        link_publication_to_researcher(
                            cur,
                            pub_id,
                            res_ctx,
                            pub_payload["authors"],
                            direct_verified_source="du_faculty_webpage",
                        )
                    # Restore exact authoritative CSV publication count (`>= 10`) after sample linking
                    cur.execute(
                        "UPDATE researchers SET publication_count = GREATEST(publication_count, %s) WHERE id = %s;",
                        (rec["publication_count"], res_id),
                    )

                published_total += 1
                if rec["google_scholar_url"]:
                    scholar_count += 1
                if oid:
                    orcid_count += 1

        conn.commit()

    return {
        "du_qualifying_faculty_published": published_total,
        "with_google_scholar": scholar_count,
        "with_orcid": orcid_count,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="Skip live du.ac.bd HTTP enrichment")
    args = parser.parse_args()

    records = load_qualifying_csv_records()
    print(f"Qualifying DU faculty loaded from CSV (Asst. Prof+ & >= 10 pubs): {len(records)}")
    enriched = {} if args.offline else asyncio.run(enrich_from_du_pages(records, use_cache=True))
    summary = sync_to_database(records, enriched)
    print("DU Faculty Import Summary:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
