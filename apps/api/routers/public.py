"""
Public Versioned REST API (/api/v1).

Enforces strict researcher inclusion criteria consistently across all public endpoints,
institutional counts, Research Field counts, and Home page analytical graphs:
1. Initial institutional scope: Active published institutions (`i.visibility = 'published'`,
   currently University of Dhaka for initial launch; schema remains extensible).
2. Minimum Academic Rank: Assistant Professor or higher
   (`primary_category_slug IN ('professor-emeritus', 'associate-professor', 'assistant-professor')`).
   Strictly excludes Lecturers and non-faculty roles.
3. Minimum Publications: At least 10 publications (`r.publication_count >= 10`).
"""
from __future__ import annotations

import json
import re
import secrets
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field

from apps.api.db import db_session
from apps.api.security import enforce_public_rate_limit
from collectors.scholarly_apis import OrcidClient
from processing.normalization import (
    normalize_orcid,
    redact_sensitive_pii_text,
    validate_public_institutional_email,
)

router = APIRouter(
    tags=["Public Research Intelligence API v1"],
    dependencies=[Depends(enforce_public_rate_limit)],
)

ELIGIBLE_RANK_SLUGS = ("professor-emeritus", "associate-professor", "assistant-professor")
MIN_PUBLICATION_COUNT = 10

# Canonical SQL clause applied identically across Researchers, Institutions, Research Fields & Home Analytics
ELIGIBLE_FACULTY_SQL = """
    r.visibility = 'published'
    AND r.merged_into_id IS NULL
    AND r.is_active_researcher = TRUE
    AND r.primary_category_slug IN ('professor-emeritus', 'associate-professor', 'assistant-professor')
    AND r.publication_count >= 10
    AND EXISTS (
        SELECT 1 FROM institutions inst_scope
        WHERE inst_scope.id = r.current_institution_id
          AND inst_scope.visibility = 'published'
    )
"""

STOPWORDS_DISCOVERY = {
    "find", "identify", "working", "on", "in", "at", "with", "of", "and", "for",
    "bangladesh", "bangladeshi", "researchers", "scientists", "institutions",
    "specializing", "publications", "potential", "collaborators", "who", "work",
}


def _is_uuid(val: str) -> bool:
    try:
        UUID(str(val))
        return True
    except ValueError:
        return False


def _build_discovery_tsquery(raw_query: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\s\-]", " ", raw_query.lower())
    tokens = [t for t in cleaned.split() if len(t) >= 2 and t not in STOPWORDS_DISCOVERY]
    if not tokens:
        tokens = [t for t in cleaned.split() if len(t) >= 2]
    expanded: list[str] = []
    for tok in tokens[:8]:
        if tok.endswith("ists") and len(tok) > 6:
            expanded.append(tok[:-4])
        else:
            expanded.append(tok)
    return " ".join(expanded) if expanded else raw_query


# ------------------------------------------------------------------------------
# 1. Researchers / Academicians Directory & Permanent Profile Endpoint
# ------------------------------------------------------------------------------
@router.get("/researchers")
def list_researchers(
    q: str | None = Query(None, description="Full-text or natural-language discovery query"),
    institution_id: str | None = None,
    institution_category: str | None = None,
    department: str | None = None,
    unit_id: str | None = None,
    category_slug: str | None = None,
    discipline: str | None = Query(None, description="Discipline slug or UUID (includes subdisciplines)"),
    division: str | None = None,
    city: str | None = None,
    verification_status: str | None = None,
    has_orcid: bool | None = None,
    has_google_scholar: bool | None = None,
    min_publications: int = Query(MIN_PUBLICATION_COUNT, ge=MIN_PUBLICATION_COUNT),
    publication_year: int | None = None,
    sort_by: str = Query("publications", pattern="^(relevance|name|publications|verified_recent)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
) -> dict[str, Any]:
    where = [ELIGIBLE_FACULTY_SQL, "r.publication_count >= %s"]
    params: list[Any] = [max(MIN_PUBLICATION_COUNT, min_publications)]
    rank_expr = "0.0"

    if q and q.strip():
        raw_q = q.strip()
        ts_q = _build_discovery_tsquery(raw_q)
        where.append(
            "("
            "r.search_vector @@ websearch_to_tsquery('english', %s) "
            "OR r.full_name ILIKE %s "
            "OR r.orcid = %s "
            "OR u.name ILIKE %s "
            "OR i.official_name ILIKE %s "
            "OR array_to_string(r.research_interests, ' ') ILIKE %s "
            "OR EXISTS (SELECT 1 FROM researcher_disciplines rd JOIN disciplines d ON d.id = rd.discipline_id WHERE rd.researcher_id = r.id AND (d.name ILIKE %s OR EXISTS (SELECT 1 FROM unnest(d.keywords) kw WHERE %s ILIKE '%%' || kw || '%%')))"
            "OR EXISTS (SELECT 1 FROM researcher_publications rp JOIN publications p ON p.id = rp.publication_id WHERE rp.researcher_id = r.id AND rp.is_approved = TRUE AND p.search_vector @@ websearch_to_tsquery('english', %s))"
            ")"
        )
        like_q = f"%{raw_q}%"
        params.extend([ts_q, like_q, normalize_orcid(raw_q) or raw_q, like_q, like_q, like_q, like_q, raw_q, ts_q])
        rank_expr = "ts_rank_cd(r.search_vector, websearch_to_tsquery('english', %s))"

    if institution_id:
        if _is_uuid(institution_id):
            where.append("r.current_institution_id = %s")
            params.append(institution_id)
        else:
            where.append("i.slug = %s")
            params.append(institution_id)

    if institution_category:
        where.append("i.category = %s::institution_category")
        params.append(institution_category)

    if unit_id and _is_uuid(unit_id):
        where.append("r.current_unit_id = %s")
        params.append(unit_id)

    if department:
        where.append("u.name ILIKE %s")
        params.append(f"%{department.strip()}%")

    if category_slug:
        if category_slug not in ELIGIBLE_RANK_SLUGS:
            return {"page": page, "page_size": page_size, "total": 0, "total_pages": 1, "items": []}
        where.append("r.primary_category_slug = %s")
        params.append(category_slug)

    if discipline:
        if _is_uuid(discipline):
            where.append(
                """
                (r.primary_discipline_id = %s OR EXISTS (
                    SELECT 1 FROM researcher_disciplines rd
                    JOIN disciplines d ON d.id = rd.discipline_id
                    WHERE rd.researcher_id = r.id AND (d.id = %s OR d.parent_id = %s)
                ))
                """
            )
            params.extend([discipline, discipline, discipline])
        else:
            where.append(
                """
                EXISTS (
                    SELECT 1 FROM disciplines target
                    WHERE target.slug = %s AND (
                        r.primary_discipline_id = target.id
                        OR EXISTS (
                            SELECT 1 FROM disciplines child
                            WHERE child.parent_id = target.id AND r.primary_discipline_id = child.id
                        )
                        OR EXISTS (
                            SELECT 1 FROM researcher_disciplines rd
                            JOIN disciplines d ON d.id = rd.discipline_id
                            WHERE rd.researcher_id = r.id AND (d.id = target.id OR d.parent_id = target.id)
                        )
                    )
                )
                """
            )
            params.append(discipline)

    if division:
        where.append("COALESCE(r.division, i.division) ILIKE %s")
        params.append(division.strip())

    if city:
        where.append("COALESCE(r.city, i.city) ILIKE %s")
        params.append(f"%{city.strip()}%")

    if verification_status:
        where.append("r.verification_status = %s::verification_status")
        params.append(verification_status)

    if has_orcid is True:
        where.append("r.orcid IS NOT NULL")
    elif has_orcid is False:
        where.append("r.orcid IS NULL")

    if has_google_scholar is True:
        where.append("r.google_scholar_url IS NOT NULL")
    elif has_google_scholar is False:
        where.append("r.google_scholar_url IS NULL")

    if publication_year:
        where.append(
            """
            EXISTS (
                SELECT 1 FROM researcher_publications rp
                JOIN publications p ON p.id = rp.publication_id
                WHERE rp.researcher_id = r.id AND rp.is_approved = TRUE AND p.publication_year = %s
            )
            """
        )
        params.append(publication_year)

    where_sql = " AND ".join(where)

    if sort_by == "name":
        order_sql = "r.full_name ASC"
    elif sort_by == "verified_recent":
        order_sql = "r.last_verified_at DESC NULLS LAST, r.publication_count DESC"
    elif sort_by == "relevance" and q and q.strip():
        order_sql = "relevance_score DESC, r.publication_count DESC, r.full_name ASC"
    else:
        order_sql = "r.publication_count DESC, r.full_name ASC"

    offset = (page - 1) * page_size

    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT COUNT(*) AS cnt
                FROM researchers r
                LEFT JOIN institutions i ON i.id = r.current_institution_id
                LEFT JOIN organization_units u ON u.id = r.current_unit_id
                WHERE {where_sql};
                """,
                params,
            )
            total = cur.fetchone()["cnt"]

            select_params = ([_build_discovery_tsquery(q.strip())] if (q and q.strip()) else []) + params + [page_size, offset]
            cur.execute(
                f"""
                SELECT
                    r.id, r.slug, r.full_name, r.preferred_name, r.honorific_title,
                    r.current_designation, r.primary_category_slug,
                    rc.name AS category_name,
                    r.current_institution_id,
                    i.official_name AS institution_name,
                    i.short_name AS institution_short_name,
                    i.slug AS institution_slug,
                    i.category AS institution_category,
                    u.name AS department_name,
                    d.name AS primary_discipline_name,
                    d.slug AS primary_discipline_slug,
                    r.research_interests, r.expertise_areas, r.keywords,
                    r.orcid, r.google_scholar_url, r.institutional_profile_url, r.openalex_author_id,
                    COALESCE(r.city, i.city) AS city,
                    COALESCE(r.division, i.division) AS division,
                    r.publication_count, r.citation_count, r.h_index, r.latest_publication_year,
                    r.verification_status, r.identity_verified, r.affiliation_verified,
                    r.last_verified_at, r.last_checked_at,
                    {rank_expr} AS relevance_score
                FROM researchers r
                LEFT JOIN institutions i ON i.id = r.current_institution_id
                LEFT JOIN organization_units u ON u.id = r.current_unit_id
                LEFT JOIN researcher_categories rc ON rc.slug = r.primary_category_slug
                LEFT JOIN disciplines d ON d.id = r.primary_discipline_id
                WHERE {where_sql}
                ORDER BY {order_sql}
                LIMIT %s OFFSET %s;
                """,
                select_params,
            )
            items = cur.fetchall()

    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "items": items,
    }


@router.get("/researchers/{id_or_slug}")
def get_researcher_profile(id_or_slug: str) -> dict[str, Any]:
    cond = "r.id = %s" if _is_uuid(id_or_slug) else "r.slug = %s"
    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT
                    r.id, r.slug, r.full_name, r.preferred_name, r.name_variants,
                    r.honorific_title, r.biography, r.profile_image_url,
                    r.current_designation, r.primary_category_slug,
                    rc.name AS category_name, rc.group_name AS category_group,
                    r.current_institution_id,
                    i.official_name AS institution_name, i.short_name AS institution_short_name,
                    i.slug AS institution_slug, i.category AS institution_category,
                    i.official_website AS institution_website,
                    r.current_unit_id, u.name AS department_name, u.unit_type AS department_type,
                    r.primary_discipline_id, d.name AS primary_discipline_name, d.slug AS primary_discipline_slug,
                    r.research_interests, r.expertise_areas, r.keywords,
                    r.orcid, r.openalex_author_id, r.scopus_author_id, r.wos_researcher_id,
                    r.google_scholar_url, r.institutional_profile_url, r.personal_website_url,
                    r.public_institutional_email, r.other_professional_links,
                    COALESCE(r.city, i.city) AS city,
                    COALESCE(r.division, i.division) AS division,
                    r.is_active_researcher, r.publication_count, r.citation_count, r.h_index,
                    r.verification_status, r.identity_verified, r.affiliation_verified,
                    r.last_verified_at, r.last_checked_at, r.created_at, r.updated_at
                FROM researchers r
                LEFT JOIN institutions i ON i.id = r.current_institution_id
                LEFT JOIN organization_units u ON u.id = r.current_unit_id
                LEFT JOIN researcher_categories rc ON rc.slug = r.primary_category_slug
                LEFT JOIN disciplines d ON d.id = r.primary_discipline_id
                WHERE {cond} AND {ELIGIBLE_FACULTY_SQL}
                LIMIT 1;
                """,
                (id_or_slug,),
            )
            profile = cur.fetchone()
            if not profile:
                raise HTTPException(status_code=404, detail="Eligible published faculty profile not found.")

            rid = profile["id"]

            cur.execute(
                """
                SELECT a.id, a.institution_id, i.slug AS institution_slug,
                       COALESCE(i.official_name, a.institution_name_raw) AS institution_name,
                       COALESCE(u.name, a.unit_name_raw) AS unit_name,
                       a.designation, a.category_slug, a.employment_category,
                       a.is_current, a.is_primary, a.start_year, a.end_year,
                       a.verification_status, a.evidence_url, a.source_provider
                FROM researcher_appointments a
                LEFT JOIN institutions i ON i.id = a.institution_id
                LEFT JOIN organization_units u ON u.id = a.unit_id
                WHERE a.researcher_id = %s
                ORDER BY a.is_current DESC, a.start_year DESC NULLS LAST;
                """,
                (rid,),
            )
            appointments = cur.fetchall()

            cur.execute(
                """
                SELECT id, degree_level, degree_title, subject, awarding_institution,
                       awarding_country, start_year, graduation_year, verification_status
                FROM researcher_qualifications
                WHERE researcher_id = %s
                ORDER BY graduation_year DESC NULLS LAST;
                """,
                (rid,),
            )
            qualifications = cur.fetchall()

            cur.execute(
                """
                SELECT d.id, d.slug, d.name, d.level, rd.is_primary, rd.confidence
                FROM researcher_disciplines rd
                JOIN disciplines d ON d.id = rd.discipline_id
                WHERE rd.researcher_id = %s
                ORDER BY rd.is_primary DESC, rd.confidence DESC;
                """,
                (rid,),
            )
            disciplines = cur.fetchall()

            cur.execute(
                """
                SELECT p.id, p.title, p.doi, p.pmid, p.journal_name, p.publisher,
                       p.publication_year, p.publication_type, p.citation_count,
                       p.is_open_access, p.landing_page_url, p.source_provider,
                       rp.author_position, rp.total_authors, rp.author_position_label,
                       rp.is_corresponding, rp.historical_affiliation_raw,
                       rp.match_method, rp.verification_status
                FROM researcher_publications rp
                JOIN publications p ON p.id = rp.publication_id
                WHERE rp.researcher_id = %s AND rp.is_approved = TRUE AND p.visibility = 'published'
                ORDER BY p.publication_year DESC NULLS LAST, p.title ASC;
                """,
                (rid,),
            )
            publications = cur.fetchall()

            cur.execute(
                """
                SELECT verification_dimension, verification_outcome, source_name,
                       evidence_url, verification_method, verification_date, notes
                FROM verification_records
                WHERE entity_type = 'researcher' AND entity_id = %s
                ORDER BY verification_date DESC
                LIMIT 10;
                """,
                (rid,),
            )
            verifications = cur.fetchall()

    return {
        "profile": profile,
        "appointments": appointments,
        "qualifications": qualifications,
        "disciplines": disciplines,
        "publications": publications,
        "research_groups": [],
        "projects": [],
        "verification_history": verifications,
    }


# ------------------------------------------------------------------------------
# 2. Extensible Institutional Registry & Institution Detail Endpoints
# ------------------------------------------------------------------------------
@router.get("/institutions")
def list_institutions(
    q: str | None = None,
    category: str | None = None,
    division: str | None = None,
    city: str | None = None,
    verification_status: str | None = None,
    has_researchers: bool | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
) -> dict[str, Any]:
    where = ["i.visibility = 'published'"]
    params: list[Any] = []

    if q and q.strip():
        raw_q = q.strip()
        ts_q = _build_discovery_tsquery(raw_q)
        like_q = f"%{raw_q}%"
        where.append(
            "("
            "i.search_vector @@ websearch_to_tsquery('english', %s) "
            "OR i.official_name ILIKE %s "
            "OR i.short_name ILIKE %s "
            "OR EXISTS (SELECT 1 FROM organization_units ou WHERE ou.institution_id = i.id AND ou.name ILIKE %s)"
            ")"
        )
        params.extend([ts_q, like_q, like_q, like_q])

    if category:
        where.append("i.category = %s::institution_category")
        params.append(category)

    if division:
        where.append("i.division ILIKE %s")
        params.append(division.strip())

    if city:
        where.append("i.city ILIKE %s")
        params.append(f"%{city.strip()}%")

    if verification_status:
        where.append("i.verification_status = %s::verification_status")
        params.append(verification_status)

    if has_researchers is True:
        where.append(f"EXISTS (SELECT 1 FROM researchers r WHERE r.current_institution_id = i.id AND {ELIGIBLE_FACULTY_SQL})")

    where_sql = " AND ".join(where)
    offset = (page - 1) * page_size

    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) AS cnt FROM institutions i WHERE {where_sql};", params)
            total = cur.fetchone()["cnt"]

            cur.execute(
                f"""
                SELECT
                    i.id, i.slug, i.official_name, i.short_name, i.alternative_names,
                    i.bengali_name, i.category, i.ownership_status, i.administrative_status,
                    i.official_website, i.city, i.district, i.division,
                    i.established_year, i.ror_id,
                    i.verification_status, i.verified_at, i.last_checked_at,
                    (
                        SELECT COUNT(*) FROM researchers r
                        WHERE r.current_institution_id = i.id
                          AND {ELIGIBLE_FACULTY_SQL}
                    ) AS researcher_count,
                    (
                        SELECT COUNT(*) FROM organization_units u
                        WHERE u.institution_id = i.id AND u.is_active = TRUE
                    ) AS unit_count
                FROM institutions i
                WHERE {where_sql}
                ORDER BY researcher_count DESC, unit_count DESC, i.official_name ASC
                LIMIT %s OFFSET %s;
                """,
                params + [page_size, offset],
            )
            items = cur.fetchall()

    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "items": items,
    }


@router.get("/institutions/{id_or_slug}")
def get_institution_detail(id_or_slug: str) -> dict[str, Any]:
    cond = "i.id = %s" if _is_uuid(id_or_slug) else "i.slug = %s"
    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT i.*,
                       p.official_name AS parent_institution_name,
                       p.slug AS parent_institution_slug
                FROM institutions i
                LEFT JOIN institutions p ON p.id = i.parent_institution_id
                WHERE {cond} AND i.visibility = 'published'
                LIMIT 1;
                """,
                (id_or_slug,),
            )
            inst = cur.fetchone()
            if not inst:
                raise HTTPException(status_code=404, detail="Institution not found.")

            inst_id = inst["id"]

            cur.execute(
                f"""
                SELECT u.id, u.parent_unit_id, u.unit_type, u.name, u.short_name,
                       u.official_url, u.staff_directory_url, u.verification_status,
                       d.name AS discipline_name, d.slug AS discipline_slug,
                       (
                           SELECT COUNT(*) FROM researchers r
                           WHERE r.current_unit_id = u.id AND {ELIGIBLE_FACULTY_SQL}
                       ) AS researcher_count
                FROM organization_units u
                LEFT JOIN disciplines d ON d.id = u.primary_discipline_id
                WHERE u.institution_id = %s AND u.is_active = TRUE
                ORDER BY researcher_count DESC, u.unit_type ASC, u.name ASC;
                """,
                (inst_id,),
            )
            units = cur.fetchall()

            cur.execute(
                f"""
                SELECT r.id, r.slug, r.full_name, r.current_designation,
                       rc.name AS category_name, u.name AS department_name,
                       d.name AS primary_discipline_name,
                       r.orcid, r.publication_count, r.verification_status, r.last_verified_at
                FROM researchers r
                LEFT JOIN researcher_categories rc ON rc.slug = r.primary_category_slug
                LEFT JOIN organization_units u ON u.id = r.current_unit_id
                LEFT JOIN disciplines d ON d.id = r.primary_discipline_id
                WHERE r.current_institution_id = %s AND {ELIGIBLE_FACULTY_SQL}
                ORDER BY r.publication_count DESC, r.full_name ASC
                LIMIT 100;
                """,
                (inst_id,),
            )
            researchers = cur.fetchall()

            cur.execute(
                f"""
                SELECT DISTINCT p.id, p.title, p.doi, p.journal_name,
                       p.publication_year, p.publication_type, p.citation_count
                FROM publications p
                JOIN researcher_publications rp ON rp.publication_id = p.id
                JOIN researchers r ON r.id = rp.researcher_id
                WHERE r.current_institution_id = %s
                  AND {ELIGIBLE_FACULTY_SQL}
                  AND rp.is_approved = TRUE AND p.visibility = 'published'
                ORDER BY p.publication_year DESC NULLS LAST
                LIMIT 40;
                """,
                (inst_id,),
            )
            publications = cur.fetchall()

            cur.execute(
                """
                SELECT verification_dimension, verification_outcome, source_name,
                       evidence_url, verification_method, verification_date, notes
                FROM verification_records
                WHERE entity_type = 'institution' AND entity_id = %s
                ORDER BY verification_date DESC
                LIMIT 5;
                """,
                (inst_id,),
            )
            verifications = cur.fetchall()

    inst_clean = {k: v for k, v in inst.items() if k != "search_vector"}
    return {
        "institution": inst_clean,
        "affiliated_centres": [],
        "organization_units": units,
        "research_groups": [],
        "researchers": researchers,
        "publications": publications,
        "verification_history": verifications,
    }


@router.get("/institutions/{id_or_slug}/researchers")
def get_institution_researchers(
    id_or_slug: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
) -> dict[str, Any]:
    return list_researchers(institution_id=id_or_slug, page=page, page_size=page_size)


# ------------------------------------------------------------------------------
# 3. Research Fields (Scientific Disciplines), Departments & Categories
# ------------------------------------------------------------------------------
@router.get("/disciplines")
def list_disciplines() -> dict[str, Any]:
    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT
                    d.id, d.slug, d.name, d.parent_id, d.level, d.description,
                    d.keywords, d.alternative_names, d.sort_order,
                    (
                        SELECT COUNT(DISTINCT r.id)
                        FROM researchers r
                        LEFT JOIN researcher_disciplines rd ON rd.researcher_id = r.id
                        WHERE {ELIGIBLE_FACULTY_SQL}
                          AND (r.primary_discipline_id = d.id OR rd.discipline_id = d.id)
                    ) AS researcher_count,
                    (
                        SELECT COUNT(DISTINCT r.id)
                        FROM researchers r
                        LEFT JOIN researcher_disciplines rd ON rd.researcher_id = r.id
                        WHERE {ELIGIBLE_FACULTY_SQL}
                          AND (
                              r.primary_discipline_id = d.id
                              OR rd.discipline_id = d.id
                              OR EXISTS (
                                  SELECT 1 FROM disciplines ch
                                  WHERE ch.parent_id = d.id
                                    AND (r.primary_discipline_id = ch.id OR rd.discipline_id = ch.id)
                              )
                          )
                    ) AS total_researchers_with_sub,
                    (
                        SELECT COUNT(DISTINCT rp.publication_id)
                        FROM researcher_publications rp
                        JOIN researchers r ON r.id = rp.researcher_id
                        LEFT JOIN researcher_disciplines rd ON rd.researcher_id = r.id
                        WHERE {ELIGIBLE_FACULTY_SQL}
                          AND rp.is_approved = TRUE
                          AND (
                              r.primary_discipline_id = d.id
                              OR rd.discipline_id = d.id
                              OR EXISTS (
                                  SELECT 1 FROM disciplines ch
                                  WHERE ch.parent_id = d.id
                                    AND (r.primary_discipline_id = ch.id OR rd.discipline_id = ch.id)
                              )
                          )
                    ) AS publication_count
                FROM disciplines d
                WHERE d.is_active = TRUE
                ORDER BY d.level ASC, total_researchers_with_sub DESC, d.sort_order ASC, d.name ASC;
                """
            )
            rows = cur.fetchall()

    by_parent: dict[str | None, list[dict[str, Any]]] = {}
    for row in rows:
        pid = str(row["parent_id"]) if row["parent_id"] else None
        by_parent.setdefault(pid, []).append(dict(row))

    tree: list[dict[str, Any]] = []
    for root in by_parent.get(None, []):
        children = by_parent.get(str(root["id"]), [])
        root["subdisciplines"] = children
        tree.append(root)

    tree.sort(key=lambda x: (-int(x.get("total_researchers_with_sub") or 0), x.get("name") or ""))
    return {"total_disciplines": len(rows), "tree": tree, "flat": rows}


@router.get("/categories")
def list_researcher_categories() -> dict[str, Any]:
    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT rc.*,
                       (
                           SELECT COUNT(*) FROM researchers r
                           WHERE r.primary_category_slug = rc.slug
                             AND {ELIGIBLE_FACULTY_SQL}
                       ) AS researcher_count
                FROM researcher_categories rc
                WHERE rc.slug IN ('professor-emeritus', 'associate-professor', 'assistant-professor')
                ORDER BY rc.rank_order ASC;
                """
            )
            return {"items": cur.fetchall()}


@router.get("/departments")
def list_departments(
    q: str | None = None,
    institution_id: str | None = None,
    unit_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
) -> dict[str, Any]:
    where = ["u.is_active = TRUE", "i.visibility = 'published'"]
    params: list[Any] = []
    if q and q.strip():
        where.append("(u.name ILIKE %s OR i.official_name ILIKE %s)")
        like_q = f"%{q.strip()}%"
        params.extend([like_q, like_q])
    if institution_id and _is_uuid(institution_id):
        where.append("u.institution_id = %s")
        params.append(institution_id)
    if unit_type:
        where.append("u.unit_type = %s::org_unit_type")
        params.append(unit_type)

    where_sql = " AND ".join(where)
    offset = (page - 1) * page_size
    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT COUNT(*) AS cnt FROM organization_units u JOIN institutions i ON i.id = u.institution_id WHERE {where_sql};",
                params,
            )
            total = cur.fetchone()["cnt"]
            cur.execute(
                f"""
                SELECT u.id, u.unit_type, u.name, u.short_name, u.official_url,
                       u.verification_status,
                       i.id AS institution_id, i.slug AS institution_slug,
                       i.official_name AS institution_name, i.short_name AS institution_short_name,
                       d.name AS discipline_name, d.slug AS discipline_slug,
                       (
                           SELECT COUNT(*) FROM researchers r
                           WHERE r.current_unit_id = u.id AND {ELIGIBLE_FACULTY_SQL}
                       ) AS researcher_count
                FROM organization_units u
                JOIN institutions i ON i.id = u.institution_id
                LEFT JOIN disciplines d ON d.id = u.primary_discipline_id
                WHERE {where_sql}
                ORDER BY researcher_count DESC, u.name ASC
                LIMIT %s OFFSET %s;
                """,
                params + [page_size, offset],
            )
            items = cur.fetchall()
    return {"page": page, "page_size": page_size, "total": total, "items": items}


@router.get("/publications")
def list_publications(
    q: str | None = None,
    year: int | None = None,
    publication_type: str | None = None,
    discipline: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    where = [
        "p.visibility = 'published'",
        f"""EXISTS (
            SELECT 1 FROM researcher_publications rp
            JOIN researchers r ON r.id = rp.researcher_id
            WHERE rp.publication_id = p.id AND rp.is_approved = TRUE AND {ELIGIBLE_FACULTY_SQL}
        )""",
    ]
    params: list[Any] = []
    if q and q.strip():
        raw_q = q.strip()
        ts_q = _build_discovery_tsquery(raw_q)
        like_q = f"%{raw_q}%"
        where.append("(p.search_vector @@ websearch_to_tsquery('english', %s) OR p.title ILIKE %s OR p.doi = %s)")
        params.extend([ts_q, like_q, raw_q.lower()])
    if year:
        where.append("p.publication_year = %s")
        params.append(year)
    if publication_type:
        where.append("p.publication_type = %s")
        params.append(publication_type)
    if discipline:
        where.append("d.slug = %s")
        params.append(discipline)

    where_sql = " AND ".join(where)
    offset = (page - 1) * page_size
    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT COUNT(*) AS cnt FROM publications p LEFT JOIN disciplines d ON d.id = p.primary_discipline_id WHERE {where_sql};",
                params,
            )
            total = cur.fetchone()["cnt"]
            cur.execute(
                f"""
                SELECT p.id, p.title, p.doi, p.pmid, p.journal_name, p.publication_year,
                       p.publication_type, p.source_provider, p.landing_page_url,
                       d.name AS discipline_name, d.slug AS discipline_slug
                FROM publications p
                LEFT JOIN disciplines d ON d.id = p.primary_discipline_id
                WHERE {where_sql}
                ORDER BY p.publication_year DESC NULLS LAST, p.title ASC
                LIMIT %s OFFSET %s;
                """,
                params + [page_size, offset],
            )
            items = cur.fetchall()
    return {"page": page, "page_size": page_size, "total": total, "total_pages": max(1, (total + page_size - 1) // page_size), "items": items}


# ------------------------------------------------------------------------------
# 4. Home Page Analytical Graphs & Summary Statistics
# ------------------------------------------------------------------------------
@router.get("/statistics")
def get_national_statistics() -> dict[str, Any]:
    """
    Aggregates analytical chart datasets strictly over eligible faculty:
    - University of Dhaka (initial active institution scope; extensible schema)
    - Academic Rank >= Assistant Professor (Assistant Professor, Associate Professor, Professor)
    - Minimum Publications >= 10 (`publication_count >= 10`)
    """
    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT
                    COUNT(*) AS published_researchers,
                    COUNT(*) FILTER (WHERE r.verification_status = 'verified') AS verified_researchers,
                    COUNT(*) FILTER (WHERE r.verification_status = 'partially_verified') AS partially_verified_researchers,
                    COUNT(*) FILTER (WHERE r.google_scholar_url IS NOT NULL) AS with_google_scholar,
                    COUNT(*) FILTER (WHERE r.orcid IS NOT NULL) AS with_orcid,
                    COALESCE(SUM(r.publication_count), 0) AS total_faculty_publications,
                    COALESCE(ROUND(AVG(r.publication_count)::numeric, 1), 0) AS avg_publications_per_faculty,
                    COALESCE(MAX(r.publication_count), 0) AS max_publications_per_faculty,
                    COUNT(DISTINCT r.current_unit_id) AS active_departments
                FROM researchers r
                WHERE {ELIGIBLE_FACULTY_SQL};
                """
            )
            res_counts = cur.fetchone()

            cur.execute("SELECT COUNT(*) AS cnt FROM institutions WHERE visibility = 'published';")
            inst_total = cur.fetchone()["cnt"]

            # Primary Chart: How many qualifying researchers belong to each Research Field (Top-Level)
            cur.execute(
                f"""
                SELECT
                    sub.slug,
                    sub.name,
                    COUNT(sub.researcher_id) AS researcher_count,
                    COALESCE(SUM(sub.publication_count), 0) AS publication_count
                FROM (
                    SELECT DISTINCT
                        parent_d.id AS parent_id,
                        parent_d.slug AS slug,
                        parent_d.name AS name,
                        r.id AS researcher_id,
                        r.publication_count AS publication_count
                    FROM disciplines parent_d
                    JOIN disciplines d ON (d.id = parent_d.id OR d.parent_id = parent_d.id)
                    JOIN researchers r ON (
                        r.primary_discipline_id = d.id
                        OR EXISTS (
                            SELECT 1 FROM researcher_disciplines rd
                            WHERE rd.researcher_id = r.id AND rd.discipline_id = d.id
                        )
                    )
                    WHERE parent_d.level = 1
                      AND parent_d.is_active = TRUE
                      AND {ELIGIBLE_FACULTY_SQL}
                ) sub
                GROUP BY sub.parent_id, sub.slug, sub.name
                HAVING COUNT(sub.researcher_id) > 0
                ORDER BY researcher_count DESC, publication_count DESC, sub.name ASC;
                """
            )
            by_research_field = cur.fetchall()

            # Exclusive Primary Top-Level Research Field Breakdown (sums 1:1 to published_researchers)
            cur.execute(
                f"""
                SELECT
                    COALESCE(parent_d.slug, d.slug) AS slug,
                    COALESCE(parent_d.name, d.name) AS name,
                    COUNT(r.id) AS researcher_count,
                    COALESCE(SUM(r.publication_count), 0) AS publication_count
                FROM researchers r
                JOIN disciplines d ON d.id = r.primary_discipline_id
                LEFT JOIN disciplines parent_d ON parent_d.id = d.parent_id
                WHERE d.is_active = TRUE AND {ELIGIBLE_FACULTY_SQL}
                GROUP BY COALESCE(parent_d.slug, d.slug), COALESCE(parent_d.name, d.name)
                HAVING COUNT(r.id) > 0
                ORDER BY researcher_count DESC, publication_count DESC, name ASC;
                """
            )
            by_primary_discipline = cur.fetchall()

            # Complementary Chart 1: Academic Rank Distribution (Professor, Associate Professor, Assistant Professor)
            cur.execute(
                f"""
                SELECT
                    rc.slug,
                    CASE rc.slug
                        WHEN 'professor-emeritus' THEN 'Professor'
                        ELSE rc.name
                    END AS name,
                    COUNT(r.id) AS researcher_count,
                    COALESCE(SUM(r.publication_count), 0) AS publication_sum,
                    COALESCE(ROUND(AVG(r.publication_count)::numeric, 1), 0) AS avg_publications
                FROM researcher_categories rc
                LEFT JOIN researchers r ON r.primary_category_slug = rc.slug AND {ELIGIBLE_FACULTY_SQL}
                WHERE rc.slug IN ('professor-emeritus', 'associate-professor', 'assistant-professor')
                GROUP BY rc.slug, rc.name, rc.rank_order
                ORDER BY rc.rank_order ASC;
                """
            )
            by_designation = cur.fetchall()

            # Complementary Chart 2: Top University of Dhaka Departments & Institutes
            cur.execute(
                f"""
                SELECT
                    COALESCE(u.name, 'University of Dhaka Faculty') AS department_name,
                    COUNT(r.id) AS researcher_count,
                    COALESCE(SUM(r.publication_count), 0) AS publication_sum
                FROM researchers r
                LEFT JOIN organization_units u ON u.id = r.current_unit_id
                WHERE {ELIGIBLE_FACULTY_SQL}
                GROUP BY COALESCE(u.name, 'University of Dhaka Faculty')
                ORDER BY researcher_count DESC, publication_sum DESC
                LIMIT 12;
                """
            )
            by_department = cur.fetchall()

            # Complementary Chart 3: Publication Volume Brackets (Strictly >= 10)
            cur.execute(
                f"""
                SELECT bracket, researcher_count FROM (
                    SELECT
                        CASE
                            WHEN r.publication_count BETWEEN 10 AND 19 THEN '10–19 publications'
                            WHEN r.publication_count BETWEEN 20 AND 34 THEN '20–34 publications'
                            WHEN r.publication_count BETWEEN 35 AND 49 THEN '35–49 publications'
                            ELSE '50+ publications'
                        END AS bracket,
                        CASE
                            WHEN r.publication_count BETWEEN 10 AND 19 THEN 1
                            WHEN r.publication_count BETWEEN 20 AND 34 THEN 2
                            WHEN r.publication_count BETWEEN 35 AND 49 THEN 3
                            ELSE 4
                        END AS sort_idx,
                        COUNT(*) AS researcher_count
                    FROM researchers r
                    WHERE {ELIGIBLE_FACULTY_SQL}
                    GROUP BY 1, 2
                ) sub
                ORDER BY sort_idx ASC;
                """
            )
            by_publication_bracket = cur.fetchall()

            # Active Institutions Count & Breakdown
            cur.execute(
                f"""
                SELECT i.id, i.slug, i.official_name, i.short_name, i.category, i.division,
                       COUNT(DISTINCT r.id) AS researcher_count,
                       (SELECT COUNT(*) FROM organization_units u WHERE u.institution_id = i.id AND u.is_active = TRUE) AS unit_count
                FROM institutions i
                LEFT JOIN researchers r ON r.current_institution_id = i.id AND {ELIGIBLE_FACULTY_SQL}
                WHERE i.visibility = 'published'
                GROUP BY i.id
                ORDER BY researcher_count DESC;
                """
            )
            by_institution = cur.fetchall()

            # Featured High-Impact Qualifying Faculty (prioritizing profiles with Google Scholar + ORCID)
            cur.execute(
                f"""
                SELECT r.id, r.slug, r.full_name, r.current_designation,
                       i.official_name AS institution_name, i.short_name AS institution_short_name,
                       i.slug AS institution_slug,
                       u.name AS department_name,
                       d.name AS primary_discipline_name,
                       r.research_interests, r.orcid, r.google_scholar_url, r.institutional_profile_url,
                       r.verification_status, r.last_verified_at, r.publication_count
                FROM researchers r
                LEFT JOIN institutions i ON i.id = r.current_institution_id
                LEFT JOIN organization_units u ON u.id = r.current_unit_id
                LEFT JOIN disciplines d ON d.id = r.primary_discipline_id
                WHERE {ELIGIBLE_FACULTY_SQL}
                ORDER BY (r.google_scholar_url IS NOT NULL AND r.orcid IS NOT NULL) DESC, r.publication_count DESC, r.full_name ASC
                LIMIT 6;
                """
            )
            featured_profiles = cur.fetchall()

    return {
        "inclusion_criteria": {
            "institution_scope": "University of Dhaka (DU) — Initial Launch",
            "minimum_rank": "Assistant Professor (Assistant Professor, Associate Professor, Professor)",
            "minimum_publications": MIN_PUBLICATION_COUNT,
        },
        "database_counts": {
            "published_researchers": res_counts["published_researchers"],
            "verified_researchers": res_counts["verified_researchers"],
            "partially_verified_researchers": res_counts["partially_verified_researchers"],
            "with_google_scholar": int(res_counts["with_google_scholar"]),
            "with_orcid": int(res_counts["with_orcid"]),
            "institutions_registered": inst_total,
            "publications_indexed": int(res_counts["total_faculty_publications"]),
            "avg_publications_per_faculty": float(res_counts["avg_publications_per_faculty"]),
            "max_publications_per_faculty": int(res_counts["max_publications_per_faculty"]),
            "departments_and_units": int(res_counts["active_departments"]),
            "active_research_fields": len(by_research_field),
        },
        "national_reference_context": {
            "extensible_schema_note": "Initial launch indexes qualifying University of Dhaka faculty (>= Assistant Professor, >= 10 publications). Institutional schema supports onboarding additional universities in subsequent phases."
        },
        "by_discipline": by_research_field,
        "by_primary_discipline": by_primary_discipline,
        "by_designation": by_designation,
        "by_department": by_department,
        "by_publication_bracket": by_publication_bracket,
        "by_institution": by_institution,
        "recently_verified_profiles": featured_profiles,
    }


@router.get("/collaborations")
def get_collaboration_intelligence() -> dict[str, Any]:
    return {"coauthor_edges": [], "international_partner_countries": []}


@router.get("/research-groups")
def list_research_groups() -> dict[str, Any]:
    return {"items": []}


# ------------------------------------------------------------------------------
# 5. Profile Claims & Corrections (Preserved for Admin & Self-Service)
# ------------------------------------------------------------------------------
class ProfileClaimSubmission(BaseModel):
    researcher_id: str | None = None
    is_new_registration: bool = False
    claimant_name: str = Field(..., min_length=3, max_length=255)
    institutional_email: EmailStr
    orcid_id: str | None = None
    institution_id: str | None = None
    institution_name_proposed: str | None = None
    department_name: str | None = None
    designation: str | None = None
    category_slug: str | None = None
    research_interests: list[str] = Field(default_factory=list)
    biography: str | None = None
    supporting_evidence_url: str | None = None
    notes: str | None = None


class EmailTokenVerification(BaseModel):
    verification_token: str = Field(..., min_length=6)


class CorrectionSubmission(BaseModel):
    entity_type: str = Field(..., pattern="^(researcher|institution|publication)$")
    entity_id: UUID
    requester_name: str = Field(..., min_length=2, max_length=200)
    requester_email: EmailStr
    requester_relationship: str = "public"
    request_type: str = "factual_correction"
    proposed_changes: dict[str, Any] = Field(default_factory=dict)
    description: str = Field(..., min_length=10, max_length=3000)
    evidence_url: str | None = None


@router.get("/orcid-preview/{orcid}")
def preview_orcid_record(orcid: str) -> dict[str, Any]:
    norm = normalize_orcid(orcid)
    if not norm:
        raise HTTPException(status_code=400, detail="Invalid ORCID iD format.")
    try:
        rec = OrcidClient().fetch_full_record(norm)
        return {"ok": True, "record": rec}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Unable to retrieve ORCID record: {exc}") from exc


@router.post("/profile-claims", status_code=201)
def submit_profile_claim(payload: ProfileClaimSubmission) -> dict[str, Any]:
    valid_inst_email = validate_public_institutional_email(payload.institutional_email)
    if not valid_inst_email:
        raise HTTPException(
            status_code=400,
            detail="Please provide an official institutional email address (.ac.bd, .edu.bd, .gov.bd, .org.bd, .edu, .org).",
        )
    token = secrets.token_hex(16)
    norm_oid = normalize_orcid(payload.orcid_id)
    proposed = {
        "research_interests": payload.research_interests,
        "biography": redact_sensitive_pii_text(payload.biography),
    }
    with db_session("super_admin") as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO profile_claims (
                    researcher_id, is_new_registration, claimant_name,
                    institutional_email, email_verification_token, email_verified,
                    orcid_id, institution_id, institution_name_proposed,
                    department_name, designation, category_slug,
                    proposed_profile_data, supporting_evidence_url, notes, status
                )
                VALUES (%s, %s, %s, %s, %s, FALSE, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, 'pending_email_verification')
                RETURNING id, status;
                """,
                (
                    payload.researcher_id if payload.researcher_id and _is_uuid(payload.researcher_id) else None,
                    payload.is_new_registration,
                    payload.claimant_name.strip(),
                    valid_inst_email,
                    token,
                    norm_oid,
                    payload.institution_id if payload.institution_id and _is_uuid(payload.institution_id) else None,
                    payload.institution_name_proposed,
                    payload.department_name,
                    payload.designation,
                    payload.category_slug,
                    json.dumps(proposed),
                    payload.supporting_evidence_url,
                    redact_sensitive_pii_text(payload.notes),
                ),
            )
            claim = cur.fetchone()
        conn.commit()
    return {"claim_id": str(claim["id"]), "status": claim["status"], "verification_token_preview": token, "message": "Claim submitted for verification."}


@router.post("/profile-claims/{claim_id}/verify-email")
def verify_claim_institutional_email(claim_id: UUID, payload: EmailTokenVerification) -> dict[str, Any]:
    with db_session("super_admin") as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT email_verification_token, email_verified FROM profile_claims WHERE id = %s;", (claim_id,))
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Profile claim not found.")
            if not row["email_verified"] and row["email_verification_token"] != payload.verification_token.strip():
                raise HTTPException(status_code=400, detail="Invalid email verification token.")
            cur.execute("UPDATE profile_claims SET email_verified = TRUE, email_verified_at = NOW(), status = 'pending_review' WHERE id = %s;", (claim_id,))
        conn.commit()
    return {"verified": True, "status": "pending_review", "message": "Institutional email verified."}


@router.post("/corrections", status_code=201)
def submit_correction_request(payload: CorrectionSubmission) -> dict[str, Any]:
    with db_session("super_admin") as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO correction_requests (
                    entity_type, entity_id, requester_name, requester_email,
                    requester_relationship, request_type, proposed_changes,
                    description, evidence_url, status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, 'open')
                RETURNING id, status;
                """,
                (
                    payload.entity_type,
                    payload.entity_id,
                    payload.requester_name.strip(),
                    payload.requester_email.strip().lower(),
                    payload.requester_relationship,
                    payload.request_type,
                    json.dumps(payload.proposed_changes),
                    redact_sensitive_pii_text(payload.description) or payload.description,
                    payload.evidence_url,
                ),
            )
            rec = cur.fetchone()
        conn.commit()
    return {"correction_id": str(rec["id"]), "status": rec["status"], "message": "Correction request submitted."}
