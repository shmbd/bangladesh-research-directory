#!/usr/bin/env python3
"""
University of Dhaka (DU) Qualifying Faculty Synchronizer (Initial Launch Scope).

Enforces strict BRD initial-launch inclusion criteria against live ORCID Public API v3.0:
1. Scope: Current employment (`end-date` is null) MUST be at the University of Dhaka
   (excluding alumni who only have degrees from DU or now work elsewhere).
2. Minimum Academic Rank: Strictly `Assistant Professor`, `Associate Professor`, or
   `Professor` (including Selection Grade / Supernumerary / Emeritus Professor).
   Strictly excludes Lecturers, Research Assistants, Fellows, and administrative staff.
3. Minimum Publications: Strictly `publication_count >= 10` deduplicated scholarly works.
4. Maps DU departments/institutes accurately to `organization_units` and `disciplines`
   (Research Fields), archiving non-DU or <10-pub records out of public visibility while
   keeping the PostgreSQL schema 100% extensible for adding future universities.
"""
from __future__ import annotations

import asyncio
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
from psycopg.rows import tuple_row

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from processing.normalization import (  # noqa: E402
    extract_honorific,
    generate_name_variants,
    infer_disciplines_from_text,
    make_researcher_slug,
    normalize_doi,
    normalize_orcid,
    normalize_person_name,
    redact_sensitive_pii_text,
    validate_public_institutional_email,
)
from processing.publication_matcher import (  # noqa: E402
    link_publication_to_researcher,
    upsert_publication,
)

ELIGIBLE_RANK_SLUGS = {"professor-emeritus", "associate-professor", "assistant-professor"}

# Explicit department -> discipline slug hints for University of Dhaka departments & institutes
DU_DEPT_DISCIPLINE_MAP: list[tuple[list[str], str]] = [
    (["microbiology"], "microbiology"),
    (["biochemistry", "molecular biology"], "molecular-biology"),
    (["genetic engineering", "biotechnology"], "biotechnology"),
    (["bioinformatics"], "bioinformatics"),
    (["pharmacy", "pharmaceutical", "pharmacology"], "pharmaceutical-sciences"),
    (["nutrition", "food science", "infs"], "food-science-and-technology"),
    (["fisheries", "aquaculture"], "fisheries-and-aquaculture"),
    (["oceanography", "marine"], "marine-sciences"),
    (["botany", "zoology", "soil, water and environment", "biological"], "biological-sciences"),
    (["environmental", "disaster", "geography and environment", "geology", "meteorology"], "environmental-sciences"),
    (["computer science", "cse", "information technology", "iit", "software", "robotics", "management information systems", "data science"], "computer-science-and-ai"),
    (["electrical", "electronic", "eee", "nuclear engineering", "applied chemistry", "chemical engineering", "materials", "mechatronics", "biomedical physics", "leather"], "engineering"),
    (["chemistry"], "chemistry"),
    (["physics", "theoretical physics"], "physics"),
    (["mathematics", "statistics", "isrt", "statistical"], "mathematics"),
    (["clinical psychology", "psychology", "public health", "health economics", "medical"], "medical-sciences"),
    (["economics", "development studies", "finance", "accounting", "banking", "marketing", "management", "business", "tourism"], "economics"),
    (["education", "ier", "institute of education"], "education"),
    (["english", "bengali", "bangla", "history", "philosophy", "linguistics", "islamic", "arabic", "persian", "religions", "modern languages", "arts"], "humanities"),
    (["sociology", "political science", "international relations", "public administration", "anthropology", "peace", "criminology", "women", "gender", "japanese", "communication", "journalism", "television", "law", "population", "social"], "social-sciences"),
]


def canonicalize_du_unit_name(raw_dept: str | None) -> str:
    if not raw_dept or not raw_dept.strip():
        return "University of Dhaka Faculty"
    s = " ".join(raw_dept.strip().split())
    s = re.sub(r",?\s*(?:University of Dhaka|Dhaka University).*$", "", s, flags=re.IGNORECASE).strip(" ,")
    low = s.lower()

    if "leather" in low or "ilet" in low:
        return "Institute of Leather Engineering and Technology"
    if "modern languages" in low:
        return "Institute of Modern Languages"
    if "education and research" in low or low == "ier":
        return "Institute of Education and Research"
    if "management information systems" in low or low == "mis":
        return "Department of Management Information Systems"
    if low in {"accounting", "accounting & information systems", "accounting and information systems", "department of accounting & information systems"}:
        return "Department of Accounting & Information Systems"

    if low.startswith(("institute of ", "centre for ", "center for ", "faculty of ")):
        return s

    # Strip Dept. / Department of prefix and re-apply consistently for academic departments
    core = re.sub(r"^(?:department|dept\.?)\s+of\s+", "", s, flags=re.IGNORECASE).strip()
    if not core or core.lower() == "university of dhaka faculty":
        return "University of Dhaka Faculty"
    return f"Department of {core}"


def load_database_url() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    env_file = ROOT_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.strip().startswith("DATABASE_URL="):
                return line.split("=", 1)[1].strip()
    return "postgresql://brd_user:brd_secure_password@localhost:5432/brd_db"


def classify_strict_faculty_rank(role_title: str | None) -> tuple[str | None, str | None]:
    """
    Returns (canonical_rank_label, category_slug) ONLY if role_title is
    Assistant Professor, Associate Professor, or Professor.
    Explicitly rejects Lecturer, Visiting/Adjunct non-faculty, Research Assistant, etc.
    """
    if not role_title:
        return (None, None)
    low = " ".join(role_title.lower().split())

    # Reject Lecturer or non-professorial roles
    if "lecturer" in low and "professor" not in low:
        return (None, None)
    if any(ex in low for ex in ["student", "phd", "mphil", "intern", "teaching assistant", "research assistant", "demonstrator"]):
        return (None, None)

    if "associate professor" in low or "assoc. prof" in low or "assoc prof" in low:
        return ("Associate Professor", "associate-professor")
    if "assistant professor" in low or "asst. prof" in low or "asst prof" in low:
        return ("Assistant Professor", "assistant-professor")
    if "emeritus" in low and "professor" in low:
        return ("Emeritus Professor", "professor-emeritus")
    if "supernumerary professor" in low:
        return ("Supernumerary Professor", "professor-emeritus")
    if "professor" in low or re.search(r"\bprof\.?\b", low):
        return ("Professor", "professor-emeritus")

    return (None, None)


def is_du_org(org_name: str | None, ror_id: str | None = None) -> bool:
    if ror_id and "05wv2vq37" in ror_id:
        return True
    if not org_name:
        return False
    low = " ".join(org_name.lower().split())
    # Exclude DUET and affiliated external colleges while keeping DU Engineering faculties
    if (
        "dhaka university of engineering" in low
        or "duet" in low
        or "medical college" in low
        or "dental college" in low
        or "dhaka college" in low
        or "eden mohila" in low
        or "titumir" in low
        or "affiliated" in low
    ):
        return False
    return low in {
        "university of dhaka",
        "the university of dhaka",
        "dhaka university",
        "university of dhaka, bangladesh",
        "university of dhaka, dhaka",
    } or ("university of dhaka" in low) or ("dhaka university" in low)


def resolve_du_discipline_slug(dept_name: str | None, keywords: list[str], work_titles: list[str], taxonomy: list[dict[str, Any]]) -> tuple[str | None, list[tuple[str, float]]]:
    dept_low = (dept_name or "").lower()
    slug_to_id = {d["slug"]: str(d["id"]) for d in taxonomy}

    inferred = infer_disciplines_from_text(
        [dept_name or "", " ".join(keywords), " ".join(work_titles[:15])],
        taxonomy,
        max_matches=4,
    )

    for patterns, target_slug in DU_DEPT_DISCIPLINE_MAP:
        if any(p in dept_low for p in patterns) and target_slug in slug_to_id:
            primary_id = slug_to_id[target_slug]
            merged = [(primary_id, 1.0)] + [(did, c) for did, c in inferred if did != primary_id]
            return primary_id, merged[:4]

    if inferred:
        return inferred[0][0], inferred
    return slug_to_id.get("other-academic-disciplines"), []


async def fetch_qualifying_du_faculty(target_count: int = 65) -> list[dict[str, Any]]:
    headers = {
        "Accept": "application/json",
        "User-Agent": "BangladeshResearchDirectory/1.0 (mailto:directory-ops@brd.org.bd)",
    }
    sem = asyncio.Semaphore(12)
    orcid_ids: list[str] = []

    search_plans = [
        ('email:*@du.ac.bd', 0, 180),
        ('current-institution-affiliation-name:"University of Dhaka" AND ("Professor" OR "Associate Professor" OR "Assistant Professor")', 0, 400),
    ]

    async with httpx.AsyncClient(timeout=20.0, headers=headers) as client:
        for query_str, start_from, max_rows in search_plans:
            for start in range(start_from, max_rows, 100):
                resp = await client.get(
                    "https://pub.orcid.org/v3.0/expanded-search/",
                    params={
                        "q": query_str,
                        "rows": 100,
                        "start": start,
                    },
                )
                if resp.status_code != 200:
                    break
                items = resp.json().get("expanded-result") or []
                if not items:
                    break
                for it in items:
                    oid = normalize_orcid(it.get("orcid-id"))
                    if oid and oid not in orcid_ids:
                        orcid_ids.append(oid)

        print(f"Candidate DU Faculty ORCID IDs discovered: {len(orcid_ids)}. Inspecting full records...")

        qualifying: list[dict[str, Any]] = []

        async def inspect_orcid(oid: str) -> dict[str, Any] | None:
            async with sem:
                try:
                    r = await client.get(f"https://pub.orcid.org/v3.0/{oid}/record")
                    if r.status_code != 200:
                        return None
                    rec = r.json()
                except Exception:
                    return None

            activities = rec.get("activities-summary") or {}
            emp_groups = (activities.get("employments") or {}).get("affiliation-group") or []

            current_du_emp = None
            all_employments: list[dict[str, Any]] = []

            for grp in emp_groups:
                for sw in grp.get("summaries") or []:
                    s = sw.get("employment-summary") or {}
                    org = s.get("organization") or {}
                    org_name = (org.get("name") or "").strip()
                    disamb = org.get("disambiguated-organization") or {}
                    ror_id = (
                        disamb.get("disambiguated-organization-identifier")
                        if disamb.get("disambiguation-source") == "ROR"
                        else None
                    )
                    start_y = ((s.get("start-date") or {}).get("year") or {}).get("value")
                    end_y = ((s.get("end-date") or {}).get("year") or {}).get("value")
                    is_cur = end_y is None
                    role_raw = (s.get("role-title") or "").strip()
                    dept_raw = (s.get("department-name") or "").strip()

                    emp_obj = {
                        "institution_name": org_name,
                        "department": dept_raw or None,
                        "designation": role_raw or "Faculty Member",
                        "start_year": int(start_y) if start_y and str(start_y).isdigit() else None,
                        "end_year": int(end_y) if end_y and str(end_y).isdigit() else None,
                        "is_current": is_cur,
                    }
                    all_employments.append(emp_obj)

                    if is_cur and is_du_org(org_name, ror_id):
                        rank_label, cat_slug = classify_strict_faculty_rank(role_raw)
                        if rank_label and cat_slug in ELIGIBLE_RANK_SLUGS:
                            # Prefer higher rank if multiple current DU appointments listed
                            rank_priority = {"professor-emeritus": 3, "associate-professor": 2, "assistant-professor": 1}
                            if (
                                current_du_emp is None
                                or rank_priority[cat_slug] > rank_priority[current_du_emp["category_slug"]]
                            ):
                                current_du_emp = {
                                    **emp_obj,
                                    "canonical_designation": rank_label,
                                    "category_slug": cat_slug,
                                }

            if not current_du_emp:
                return None

            # Extract deduplicated works from ORCID
            work_groups = (activities.get("works") or {}).get("group") or []
            if len(work_groups) < 10:
                return None

            person = rec.get("person") or {}
            name_obj = person.get("name") or {}
            given = ((name_obj.get("given-names") or {}).get("value") or "").strip()
            family = ((name_obj.get("family-names") or {}).get("value") or "").strip()
            credit = ((name_obj.get("credit-name") or {}).get("value") or "").strip()
            full_name = credit or " ".join(p for p in (given, family) if p and p.lower() != "none").strip()
            if not full_name or len(full_name) < 3:
                return None

            works: list[dict[str, Any]] = []
            seen_work_keys: set[str] = set()
            for grp in work_groups:
                ws_list = grp.get("work-summary") or []
                if not ws_list:
                    continue
                ws = ws_list[0]
                title = (((ws.get("title") or {}).get("title") or {}).get("value") or "").strip()
                if not title:
                    continue
                doi = None
                pmid = None
                for ext in ((ws.get("external-ids") or {}).get("external-id") or []):
                    et = (ext.get("external-id-type") or "").lower()
                    ev = ext.get("external-id-value")
                    if et == "doi" and not doi:
                        doi = normalize_doi(ev)
                    elif et == "pmid" and not pmid:
                        pmid = str(ev).strip()
                pub_y = (((ws.get("publication-date") or {}).get("year") or {}).get("value"))
                yr_int = int(pub_y) if pub_y and str(pub_y).isdigit() else None
                dedup_key = doi or pmid or f"{re.sub(r'[^a-z0-9]+', '', title.lower())[:80]}|{yr_int}"
                if dedup_key in seen_work_keys:
                    continue
                seen_work_keys.add(dedup_key)
                works.append(
                    {
                        "title": title,
                        "doi": doi,
                        "pmid": pmid,
                        "journal_name": ((ws.get("journal-title") or {}).get("value")),
                        "publication_year": yr_int,
                        "publication_type": ws.get("type"),
                        "landing_page_url": ((ws.get("url") or {}).get("value"))
                        or (f"https://doi.org/{doi}" if doi else None),
                        "authors": [{"name": full_name, "orcid": oid, "affiliation": "University of Dhaka"}],
                        "source_provider": "orcid",
                    }
                )

            if len(works) < 10:
                return None

            # Extract qualifications
            educations: list[dict[str, Any]] = []
            for grp in ((activities.get("educations") or {}).get("affiliation-group") or []):
                for sw in grp.get("summaries") or []:
                    s = sw.get("education-summary") or {}
                    org = s.get("organization") or {}
                    deg_title = (s.get("role-title") or "Degree").strip()
                    dlow = deg_title.lower()
                    lvl = (
                        "PhD"
                        if any(k in dlow for k in ["ph.d", "phd", "doctor", "dphil"])
                        else "Masters"
                        if any(k in dlow for k in ["m.s", "msc", "master", "m.a", "mph", "m.pharm", "mba"])
                        else "Bachelors"
                        if any(k in dlow for k in ["b.s", "bsc", "bachelor", "b.a", "b.pharm", "hon"])
                        else "Other"
                    )
                    end_y = (((s.get("end-date") or {}).get("year") or {}).get("value"))
                    educations.append(
                        {
                            "degree_level": lvl,
                            "degree_title": deg_title,
                            "subject": s.get("department-name"),
                            "awarding_institution": org.get("name") or "University",
                            "awarding_country": (org.get("address") or {}).get("country"),
                            "graduation_year": int(end_y) if end_y and str(end_y).isdigit() else None,
                        }
                    )

            bio = ((person.get("biography") or {}).get("content") or "").strip() or None
            keywords = [
                (k.get("content") or "").strip()
                for k in ((person.get("keywords") or {}).get("keyword") or [])
                if (k.get("content") or "").strip()
            ]
            pub_email = None
            for em in ((person.get("emails") or {}).get("email") or []):
                pub_email = validate_public_institutional_email(em.get("email"), ["du.ac.bd"])
                if pub_email:
                    break

            return {
                "orcid": oid,
                "full_name": full_name,
                "biography": redact_sensitive_pii_text(bio),
                "keywords": keywords,
                "public_email": pub_email,
                "du_employment": current_du_emp,
                "all_employments": all_employments,
                "educations": educations,
                "works": works[:60],
                "total_orcid_works": len(works),
                "source_url": f"https://orcid.org/{oid}",
            }

        # Process in chunks of 50 until we have a rich cohort
        for i in range(0, len(orcid_ids), 50):
            batch = orcid_ids[i : i + 50]
            results = await asyncio.gather(*(inspect_orcid(oid) for oid in batch))
            for item in results:
                if item is not None:
                    qualifying.append(item)
            print(f"Scanned {min(i + 50, len(orcid_ids))}/{len(orcid_ids)} -> {len(qualifying)} qualifying DU faculty (>= Asst. Prof & >= 10 pubs)")
            if len(qualifying) >= target_count:
                break

    return qualifying


def apply_du_launch_dataset(qualifying: list[dict[str, Any]]) -> dict[str, Any]:
    db_url = load_database_url()
    now = datetime.now(timezone.utc)

    with psycopg.connect(db_url) as conn:
        with conn.cursor(row_factory=tuple_row) as cur:
            cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")

            # Find University of Dhaka UUID
            cur.execute(
                "SELECT id FROM institutions WHERE slug = 'du-university-of-dhaka' OR LOWER(official_name) = 'university of dhaka' LIMIT 1;"
            )
            du_row = cur.fetchone()
            if not du_row:
                raise RuntimeError("University of Dhaka not found in `institutions` table.")
            du_id = str(du_row[0])

            # 1. Set initial-launch institutional scope:
            #    University of Dhaka is `published`; other institutions remain stored as `draft`
            #    so the schema & Institutions registry stay 100% extensible for future phases!
            cur.execute("UPDATE institutions SET visibility = 'draft' WHERE id <> %s;", (du_id,))
            cur.execute("UPDATE institutions SET visibility = 'published' WHERE id = %s;", (du_id,))

            # 2. Archive previously published non-DU or <10-pub / Lecturer profiles from public view
            cur.execute(
                """
                UPDATE researchers
                SET visibility = 'pending_approval'
                WHERE current_institution_id <> %s
                   OR primary_category_slug NOT IN ('professor-emeritus', 'associate-professor', 'assistant-professor')
                   OR publication_count < 10;
                """,
                (du_id,),
            )

            # Load taxonomy
            cur.execute("SELECT id, slug, name, level, keywords, alternative_names FROM disciplines WHERE is_active = TRUE;")
            dcols = [d[0] for d in cur.description]
            taxonomy = [dict(zip(dcols, r)) for r in cur.fetchall()]

            published_count = 0
            pubs_linked_total = 0

            for fac in qualifying:
                oid = fac["orcid"]
                emp = fac["du_employment"]
                dept_name = canonicalize_du_unit_name(emp.get("department"))

                # Ensure DU department exists in organization_units
                unit_type = "institute" if "institute" in dept_name.lower() else ("research_centre" if "centre" in dept_name.lower() or "center" in dept_name.lower() else "department")
                work_titles = [w["title"] for w in fac["works"]]
                primary_disc_id, disc_links = resolve_du_discipline_slug(
                    dept_name, fac["keywords"], work_titles, taxonomy
                )

                cur.execute(
                    """
                    INSERT INTO organization_units (
                        institution_id, unit_type, name, primary_discipline_id,
                        verification_status, is_active, last_checked_at
                    )
                    VALUES (%s, %s::org_unit_type, %s, %s, 'verified', TRUE, %s)
                    ON CONFLICT (institution_id, unit_type, name) DO UPDATE SET
                        primary_discipline_id = COALESCE(organization_units.primary_discipline_id, EXCLUDED.primary_discipline_id),
                        is_active = TRUE
                    RETURNING id;
                    """,
                    (du_id, unit_type, dept_name, primary_disc_id, now),
                )
                unit_id = str(cur.fetchone()[0])

                # Upsert researcher by ORCID
                cur.execute("SELECT id, slug FROM researchers WHERE orcid = %s LIMIT 1;", (oid,))
                existing = cur.fetchone()

                honorific, _ = extract_honorific(fac["full_name"])
                norm_name = normalize_person_name(fac["full_name"])
                variants = generate_name_variants(fac["full_name"])
                interests = fac["keywords"][:8] if fac["keywords"] else [dept_name]

                if existing:
                    res_id = str(existing[0])
                    cur.execute(
                        """
                        UPDATE researchers
                        SET full_name = %s,
                            normalized_name = %s,
                            honorific_title = COALESCE(%s, honorific_title),
                            biography = COALESCE(%s, biography),
                            current_institution_id = %s,
                            current_unit_id = %s,
                            current_designation = %s,
                            primary_category_slug = %s,
                            primary_discipline_id = %s,
                            research_interests = %s,
                            keywords = %s,
                            public_institutional_email = COALESCE(%s, public_institutional_email),
                            city = 'Dhaka',
                            division = 'Dhaka',
                            verification_status = 'partially_verified',
                            identity_verified = TRUE,
                            visibility = 'published',
                            last_verified_at = %s,
                            last_checked_at = %s
                        WHERE id = %s;
                        """,
                        (
                            fac["full_name"],
                            norm_name,
                            honorific,
                            fac["biography"],
                            du_id,
                            unit_id,
                            emp["canonical_designation"],
                            emp["category_slug"],
                            primary_disc_id,
                            interests,
                            fac["keywords"],
                            fac["public_email"],
                            now,
                            now,
                            res_id,
                        ),
                    )
                else:
                    new_uuid = uuid.uuid4()
                    slug = make_researcher_slug(fac["full_name"], str(new_uuid))
                    cur.execute(
                        """
                        INSERT INTO researchers (
                            id, slug, full_name, name_variants, normalized_name,
                            honorific_title, biography, current_institution_id, current_unit_id,
                            current_designation, primary_category_slug, primary_discipline_id,
                            research_interests, keywords, orcid, public_institutional_email,
                            city, division, verification_status, identity_verified,
                            visibility, last_verified_at, last_checked_at, provenance_summary
                        )
                        VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s,
                            %s, %s, %s, %s,
                            'Dhaka', 'Dhaka', 'partially_verified', TRUE,
                            'published', %s, %s, %s::jsonb
                        )
                        RETURNING id;
                        """,
                        (
                            new_uuid,
                            slug,
                            fac["full_name"],
                            variants,
                            norm_name,
                            honorific,
                            fac["biography"],
                            du_id,
                            unit_id,
                            emp["canonical_designation"],
                            emp["category_slug"],
                            primary_disc_id,
                            interests,
                            fac["keywords"],
                            oid,
                            fac["public_email"],
                            now,
                            now,
                            json.dumps({"source": "ORCID Public API v3.0", "url": fac["source_url"]}),
                        ),
                    )
                    res_id = str(cur.fetchone()[0])

                # Refresh appointments cleanly (preserving historical records)
                cur.execute("SELECT COUNT(*) FROM researcher_appointments WHERE researcher_id = %s;", (res_id,))
                if cur.fetchone()[0] == 0:
                    for idx_a, ap in enumerate(fac["all_employments"][:6]):
                        is_du_ap = is_du_org(ap.get("institution_name"))
                        cur.execute(
                            """
                            INSERT INTO researcher_appointments (
                                researcher_id, institution_id, institution_name_raw,
                                unit_id, unit_name_raw, designation, category_slug,
                                is_current, is_primary, start_year, end_year,
                                verification_status, evidence_url, source_provider
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'partially_verified', %s, 'ORCID v3.0');
                            """,
                            (
                                res_id,
                                du_id if is_du_ap else None,
                                ap.get("institution_name") or "University of Dhaka",
                                unit_id if (is_du_ap and ap.get("is_current")) else None,
                                ap.get("department"),
                                ap.get("designation") or emp["canonical_designation"],
                                emp["category_slug"] if (is_du_ap and ap.get("is_current")) else None,
                                bool(ap.get("is_current")),
                                idx_a == 0,
                                ap.get("start_year"),
                                ap.get("end_year"),
                                fac["source_url"],
                            ),
                        )

                # Refresh qualifications
                cur.execute("SELECT COUNT(*) FROM researcher_qualifications WHERE researcher_id = %s;", (res_id,))
                if cur.fetchone()[0] == 0:
                    for edu in fac["educations"][:5]:
                        cur.execute(
                            """
                            INSERT INTO researcher_qualifications (
                                researcher_id, degree_level, degree_title, subject,
                                awarding_institution, awarding_country, graduation_year,
                                verification_status, source_url
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, 'partially_verified', %s);
                            """,
                            (
                                res_id,
                                edu["degree_level"],
                                edu["degree_title"],
                                edu.get("subject"),
                                edu["awarding_institution"],
                                edu.get("awarding_country"),
                                edu.get("graduation_year"),
                                fac["source_url"],
                            ),
                        )

                # Link disciplines
                cur.execute("DELETE FROM researcher_disciplines WHERE researcher_id = %s;", (res_id,))
                for idx_d, (did, conf) in enumerate(disc_links):
                    cur.execute(
                        """
                        INSERT INTO researcher_disciplines (researcher_id, discipline_id, is_primary, confidence, assigned_source)
                        VALUES (%s, %s, %s, %s, 'du_department_mapper')
                        ON CONFLICT DO NOTHING;
                        """,
                        (res_id, did, idx_d == 0, conf),
                    )

                # Upsert & link publications
                res_ctx = {
                    "id": res_id,
                    "full_name": fac["full_name"],
                    "orcid": oid,
                    "openalex_author_id": None,
                    "institution_name": "University of Dhaka",
                    "institution_short_name": "DU",
                }
                for w in fac["works"]:
                    w["primary_discipline_id"] = primary_disc_id
                    pub_id = upsert_publication(cur, w)
                    link_publication_to_researcher(
                        cur,
                        pub_id,
                        res_ctx,
                        w["authors"],
                        direct_verified_source="orcid_works_feed",
                    )
                    pubs_linked_total += 1

                # Verification record
                cur.execute(
                    "SELECT 1 FROM verification_records WHERE entity_type = 'researcher' AND entity_id = %s LIMIT 1;",
                    (res_id,),
                )
                if not cur.fetchone():
                    cur.execute(
                        """
                        INSERT INTO verification_records (
                            entity_type, entity_id, verification_dimension,
                            previous_status, verification_outcome, evidence_url,
                            source_name, observed_information, verification_method,
                            reviewer_name, notes
                        )
                        VALUES (
                            'researcher', %s, 'current_affiliation',
                            'unverified', 'partially_verified', %s,
                            'ORCID Public Registry v3.0', %s::jsonb, 'orcid_verified',
                            'BRD DU Faculty Synchronizer',
                            'Confirmed active University of Dhaka faculty rank (>= Assistant Professor) and >= 10 scholarly works.'
                        );
                        """,
                        (
                            res_id,
                            fac["source_url"],
                            json.dumps(
                                {
                                    "rank": emp["canonical_designation"],
                                    "department": dept_name,
                                    "works_count": len(fac["works"]),
                                }
                            ),
                        ),
                    )

                # Final safety check: ensure publication_count >= 10 after DB deduplication
                cur.execute("SELECT publication_count FROM researchers WHERE id = %s;", (res_id,))
                final_pub_cnt = cur.fetchone()[0]
                if final_pub_cnt < 10:
                    cur.execute("UPDATE researchers SET visibility = 'pending_approval' WHERE id = %s;", (res_id,))
                else:
                    published_count += 1

        conn.commit()

    return {"du_qualifying_faculty_published": published_count, "publications_linked": pubs_linked_total}


def main() -> None:
    qualifying = asyncio.run(fetch_qualifying_du_faculty(target_count=65))
    summary = apply_du_launch_dataset(qualifying)
    print("DU Initial Launch Sync Summary:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
