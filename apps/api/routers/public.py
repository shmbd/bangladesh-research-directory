"""
Public Versioned REST API (/api/v1) — Sections 11, 13, 14, 15, 16.

Exposes ONLY approved/published public records (enforced both in SQL WHERE clauses
and PostgreSQL Row Level Security with `app.current_user_role = 'public_visitor'`).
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

router = APIRouter(tags=["Public Research Intelligence API v1"], dependencies=[Depends(enforce_public_rate_limit)])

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
    """
    Transforms natural-language discovery queries (e.g. 'Find microbiologists working
    on probiotics in Bangladesh') into clean boolean search tokens while preserving
    meaningful scientific terms.
    """
    cleaned = re.sub(r"[^a-zA-Z0-9\s\-]", " ", raw_query.lower())
    tokens = [t for t in cleaned.split() if len(t) >= 2 and t not in STOPWORDS_DISCOVERY]
    if not tokens:
        tokens = [t for t in cleaned.split() if len(t) >= 2]
    # Normalize common plurals for stem-friendly matching
    expanded: list[str] = []
    for tok in tokens[:8]:
        if tok.endswith("ists") and len(tok) > 6:
            expanded.append(tok[:-4])
        else:
            expanded.append(tok)
    return " ".join(expanded) if expanded else raw_query


# ------------------------------------------------------------------------------
# 1. Researchers Directory & Permanent Profile Endpoint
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
    publication_year: int | None = None,
    active_only: bool = True,
    sort_by: str = Query("relevance", pattern="^(relevance|name|publications|verified_recent)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    where = ["r.visibility = 'published'", "r.merged_into_id IS NULL"]
    params: list[Any] = []
    rank_expr = "0.0"

    if active_only:
        where.append("r.is_active_researcher = TRUE")

    if q and q.strip():
        raw_q = q.strip()
        ts_q = _build_discovery_tsquery(raw_q)
        where.append(
            "("
            "r.search_vector @@ websearch_to_tsquery('english', %s) "
            "OR r.full_name ILIKE %s "
            "OR r.orcid = %s "
            "OR i.official_name ILIKE %s "
            "OR i.short_name ILIKE %s "
            "OR EXISTS (SELECT 1 FROM researcher_disciplines rd JOIN disciplines d ON d.id = rd.discipline_id WHERE rd.researcher_id = r.id AND (d.name ILIKE %s OR EXISTS (SELECT 1 FROM unnest(d.keywords) kw WHERE %s ILIKE '%%' || kw || '%%')))"
            "OR EXISTS (SELECT 1 FROM researcher_publications rp JOIN publications p ON p.id = rp.publication_id WHERE rp.researcher_id = r.id AND rp.is_approved = TRUE AND p.search_vector @@ websearch_to_tsquery('english', %s))"
            ")"
        )
        like_q = f"%{raw_q}%"
        params.extend([ts_q, like_q, normalize_orcid(raw_q) or raw_q, like_q, like_q, like_q, raw_q, ts_q])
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
    elif sort_by == "publications":
        order_sql = "r.publication_count DESC, r.full_name ASC"
    elif sort_by == "verified_recent":
        order_sql = "r.last_verified_at DESC NULLS LAST, r.publication_count DESC"
    else:
        order_sql = (
            "relevance_score DESC, "
            "CASE r.verification_status WHEN 'verified' THEN 1 WHEN 'partially_verified' THEN 2 ELSE 3 END ASC, "
            "r.publication_count DESC, r.full_name ASC"
        )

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
                    r.orcid, r.openalex_author_id,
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
                WHERE {cond} AND r.visibility = 'published' AND r.merged_into_id IS NULL
                LIMIT 1;
                """,
                (id_or_slug,),
            )
            profile = cur.fetchone()
            if not profile:
                raise HTTPException(status_code=404, detail="Published researcher profile not found.")

            rid = profile["id"]

            # Historical & current appointments (never overwritten!)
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

            # Academic qualifications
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

            # Associated disciplines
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

            # Approved publications (with historical paper affiliation preserved separately!)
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

            # Research groups & projects
            cur.execute(
                """
                SELECT rg.id, rg.slug, rg.name, rg.short_name, rgm.role, i.official_name AS institution_name
                FROM research_group_members rgm
                JOIN research_groups rg ON rg.id = rgm.research_group_id
                JOIN institutions i ON i.id = rg.institution_id
                WHERE rgm.researcher_id = %s AND rg.visibility = 'published';
                """,
                (rid,),
            )
            research_groups = cur.fetchall()

            cur.execute(
                """
                SELECT p.id, p.title, p.funding_agency, p.start_year, p.end_year, p.status, p.project_url
                FROM research_projects p
                WHERE p.principal_investigator_id = %s
                   OR EXISTS (SELECT 1 FROM research_project_members pm WHERE pm.project_id = p.id AND pm.researcher_id = %s)
                ORDER BY p.start_year DESC NULLS LAST;
                """,
                (rid, rid),
            )
            projects = cur.fetchall()

            # Public verification summary log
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
        "research_groups": research_groups,
        "projects": projects,
        "verification_history": verifications,
    }


# ------------------------------------------------------------------------------
# 2. Institutional Registry & Institution Detail Endpoints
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
        where.append(
            "EXISTS (SELECT 1 FROM researchers r WHERE r.current_institution_id = i.id AND r.visibility = 'published' AND r.merged_into_id IS NULL)"
        )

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
                          AND r.visibility = 'published'
                          AND r.merged_into_id IS NULL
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
                """
                SELECT id, slug, official_name, short_name, category, official_website, verification_status
                FROM institutions
                WHERE parent_institution_id = %s AND visibility = 'published'
                ORDER BY official_name ASC;
                """,
                (inst_id,),
            )
            affiliated_centres = cur.fetchall()

            cur.execute(
                """
                SELECT u.id, u.parent_unit_id, u.unit_type, u.name, u.short_name,
                       u.official_url, u.staff_directory_url, u.verification_status,
                       d.name AS discipline_name, d.slug AS discipline_slug,
                       (
                           SELECT COUNT(*) FROM researchers r
                           WHERE r.current_unit_id = u.id AND r.visibility = 'published' AND r.merged_into_id IS NULL
                       ) AS researcher_count
                FROM organization_units u
                LEFT JOIN disciplines d ON d.id = u.primary_discipline_id
                WHERE u.institution_id = %s AND u.is_active = TRUE
                ORDER BY u.unit_type ASC, u.name ASC;
                """,
                (inst_id,),
            )
            units = cur.fetchall()

            cur.execute(
                """
                SELECT rg.id, rg.slug, rg.name, rg.short_name, rg.description,
                       rg.website_url, rg.focus_areas, rg.verification_status,
                       r.full_name AS lead_researcher_name, r.slug AS lead_researcher_slug
                FROM research_groups rg
                LEFT JOIN researchers r ON r.id = rg.lead_researcher_id
                WHERE rg.institution_id = %s AND rg.visibility = 'published'
                ORDER BY rg.name ASC;
                """,
                (inst_id,),
            )
            research_groups = cur.fetchall()

            cur.execute(
                """
                SELECT r.id, r.slug, r.full_name, r.current_designation,
                       rc.name AS category_name, u.name AS department_name,
                       d.name AS primary_discipline_name,
                       r.orcid, r.publication_count, r.verification_status, r.last_verified_at
                FROM researchers r
                LEFT JOIN researcher_categories rc ON rc.slug = r.primary_category_slug
                LEFT JOIN organization_units u ON u.id = r.current_unit_id
                LEFT JOIN disciplines d ON d.id = r.primary_discipline_id
                WHERE r.current_institution_id = %s AND r.visibility = 'published' AND r.merged_into_id IS NULL
                ORDER BY r.publication_count DESC, r.full_name ASC
                LIMIT 50;
                """,
                (inst_id,),
            )
            researchers = cur.fetchall()

            cur.execute(
                """
                SELECT DISTINCT p.id, p.title, p.doi, p.journal_name,
                       p.publication_year, p.publication_type, p.citation_count
                FROM publications p
                JOIN researcher_publications rp ON rp.publication_id = p.id
                JOIN researchers r ON r.id = rp.researcher_id
                WHERE (r.current_institution_id = %s OR rp.historical_institution_id = %s)
                  AND rp.is_approved = TRUE AND p.visibility = 'published'
                ORDER BY p.publication_year DESC NULLS LAST
                LIMIT 30;
                """,
                (inst_id, inst_id),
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
        "affiliated_centres": affiliated_centres,
        "organization_units": units,
        "research_groups": research_groups,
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
# 3. Departments, Scientific Disciplines, Publications & Research Groups
# ------------------------------------------------------------------------------
@router.get("/departments")
def list_departments(
    q: str | None = None,
    institution_id: str | None = None,
    unit_type: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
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
                       p.name AS parent_unit_name,
                       d.name AS discipline_name, d.slug AS discipline_slug,
                       (
                           SELECT COUNT(*) FROM researchers r
                           WHERE r.current_unit_id = u.id AND r.visibility = 'published' AND r.merged_into_id IS NULL
                       ) AS researcher_count
                FROM organization_units u
                JOIN institutions i ON i.id = u.institution_id
                LEFT JOIN organization_units p ON p.id = u.parent_unit_id
                LEFT JOIN disciplines d ON d.id = u.primary_discipline_id
                WHERE {where_sql}
                ORDER BY researcher_count DESC, i.official_name ASC, u.name ASC
                LIMIT %s OFFSET %s;
                """,
                params + [page_size, offset],
            )
            items = cur.fetchall()
    return {"page": page, "page_size": page_size, "total": total, "items": items}


@router.get("/disciplines")
def list_disciplines() -> dict[str, Any]:
    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    d.id, d.slug, d.name, d.parent_id, d.level, d.description,
                    d.keywords, d.alternative_names, d.sort_order,
                    (
                        SELECT COUNT(DISTINCT r.id)
                        FROM researchers r
                        LEFT JOIN researcher_disciplines rd ON rd.researcher_id = r.id
                        WHERE r.visibility = 'published' AND r.merged_into_id IS NULL
                          AND (r.primary_discipline_id = d.id OR rd.discipline_id = d.id)
                    ) AS researcher_count,
                    (
                        SELECT COUNT(*) FROM publications p
                        WHERE p.visibility = 'published' AND p.primary_discipline_id = d.id
                    ) AS publication_count
                FROM disciplines d
                WHERE d.is_active = TRUE
                ORDER BY d.level ASC, d.sort_order ASC, d.name ASC;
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
        root["total_researchers_with_sub"] = root["researcher_count"] + sum(c["researcher_count"] for c in children)
        tree.append(root)

    return {"total_disciplines": len(rows), "tree": tree, "flat": rows}


@router.get("/categories")
def list_researcher_categories() -> dict[str, Any]:
    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT rc.*,
                       (
                           SELECT COUNT(*) FROM researchers r
                           WHERE r.primary_category_slug = rc.slug
                             AND r.visibility = 'published'
                             AND r.merged_into_id IS NULL
                       ) AS researcher_count
                FROM researcher_categories rc
                ORDER BY rc.rank_order ASC;
                """
            )
            return {"items": cur.fetchall()}


@router.get("/publications")
def list_publications(
    q: str | None = None,
    year: int | None = None,
    publication_type: str | None = None,
    discipline: str | None = None,
    institution_id: str | None = None,
    international_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    where = ["p.visibility = 'published'"]
    params: list[Any] = []

    if q and q.strip():
        raw_q = q.strip()
        ts_q = _build_discovery_tsquery(raw_q)
        like_q = f"%{raw_q}%"
        where.append(
            "(p.search_vector @@ websearch_to_tsquery('english', %s) OR p.title ILIKE %s OR p.doi = %s OR p.journal_name ILIKE %s)"
        )
        params.extend([ts_q, like_q, raw_q.lower(), like_q])

    if year:
        where.append("p.publication_year = %s")
        params.append(year)

    if publication_type:
        where.append("p.publication_type = %s")
        params.append(publication_type)

    if discipline:
        if _is_uuid(discipline):
            where.append("p.primary_discipline_id = %s")
            params.append(discipline)
        else:
            where.append("d.slug = %s")
            params.append(discipline)

    if institution_id and _is_uuid(institution_id):
        where.append(
            """
            EXISTS (
                SELECT 1 FROM researcher_publications rp
                JOIN researchers r ON r.id = rp.researcher_id
                WHERE rp.publication_id = p.id
                  AND rp.is_approved = TRUE
                  AND (r.current_institution_id = %s OR rp.historical_institution_id = %s)
            )
            """
        )
        params.extend([institution_id, institution_id])

    if international_only:
        where.append("p.has_international_collaboration = TRUE")

    where_sql = " AND ".join(where)
    offset = (page - 1) * page_size

    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT COUNT(*) AS cnt
                FROM publications p
                LEFT JOIN disciplines d ON d.id = p.primary_discipline_id
                WHERE {where_sql};
                """,
                params,
            )
            total = cur.fetchone()["cnt"]

            cur.execute(
                f"""
                SELECT
                    p.id, p.title, p.doi, p.pmid, p.journal_name, p.publisher,
                    p.publication_year, p.publication_type, p.abstract,
                    p.authors_json, p.collaborator_countries,
                    p.has_international_collaboration, p.citation_count,
                    p.is_open_access, p.source_provider, p.landing_page_url,
                    d.name AS discipline_name, d.slug AS discipline_slug,
                    COALESCE(
                        (
                            SELECT json_agg(json_build_object(
                                'id', r.id,
                                'slug', r.slug,
                                'full_name', r.full_name,
                                'author_position_label', rp.author_position_label
                            ))
                            FROM researcher_publications rp
                            JOIN researchers r ON r.id = rp.researcher_id
                            WHERE rp.publication_id = p.id
                              AND rp.is_approved = TRUE
                              AND r.visibility = 'published'
                              AND r.merged_into_id IS NULL
                        ),
                        '[]'::json
                    ) AS linked_researchers
                FROM publications p
                LEFT JOIN disciplines d ON d.id = p.primary_discipline_id
                WHERE {where_sql}
                ORDER BY p.publication_year DESC NULLS LAST, p.citation_count DESC, p.title ASC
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


@router.get("/research-groups")
def list_research_groups(
    q: str | None = None,
    institution_id: str | None = None,
    discipline: str | None = None,
) -> dict[str, Any]:
    where = ["rg.visibility = 'published'"]
    params: list[Any] = []
    if q and q.strip():
        like_q = f"%{q.strip()}%"
        where.append("(rg.name ILIKE %s OR rg.description ILIKE %s)")
        params.extend([like_q, like_q])
    if institution_id and _is_uuid(institution_id):
        where.append("rg.institution_id = %s")
        params.append(institution_id)
    if discipline:
        where.append("d.slug = %s")
        params.append(discipline)

    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT rg.id, rg.slug, rg.name, rg.short_name, rg.description,
                       rg.website_url, rg.focus_areas, rg.keywords, rg.established_year,
                       rg.verification_status,
                       i.id AS institution_id, i.slug AS institution_slug,
                       i.official_name AS institution_name, i.short_name AS institution_short_name,
                       u.name AS unit_name,
                       d.name AS discipline_name, d.slug AS discipline_slug,
                       lr.full_name AS lead_researcher_name, lr.slug AS lead_researcher_slug,
                       (SELECT COUNT(*) FROM research_group_members m WHERE m.research_group_id = rg.id AND m.is_active = TRUE) AS member_count
                FROM research_groups rg
                JOIN institutions i ON i.id = rg.institution_id
                LEFT JOIN organization_units u ON u.id = rg.unit_id
                LEFT JOIN disciplines d ON d.id = rg.primary_discipline_id
                LEFT JOIN researchers lr ON lr.id = rg.lead_researcher_id
                WHERE {' AND '.join(where)}
                ORDER BY member_count DESC, rg.name ASC;
                """,
                params,
            )
            return {"items": cur.fetchall()}


# ------------------------------------------------------------------------------
# 4. National Research Intelligence, Statistics & Collaboration Network
# ------------------------------------------------------------------------------
@router.get("/statistics")
def get_national_statistics() -> dict[str, Any]:
    """
    Returns strictly factual database counts alongside clearly labeled external
    national reference denominators (Section 14 & Section 22.13-15).
    """
    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    COUNT(*) FILTER (WHERE visibility = 'published' AND merged_into_id IS NULL) AS published_researchers,
                    COUNT(*) FILTER (WHERE visibility = 'published' AND merged_into_id IS NULL AND verification_status = 'verified') AS verified_researchers,
                    COUNT(*) FILTER (WHERE visibility = 'published' AND merged_into_id IS NULL AND verification_status = 'partially_verified') AS partially_verified_researchers,
                    COUNT(*) FILTER (WHERE visibility = 'published' AND merged_into_id IS NULL AND verification_status = 'unverified') AS unverified_researchers,
                    COUNT(*) FILTER (WHERE visibility = 'published' AND merged_into_id IS NULL AND orcid IS NOT NULL) AS orcid_linked_researchers
                FROM researchers;
                """
            )
            res_counts = cur.fetchone()

            cur.execute("SELECT COUNT(*) AS cnt FROM institutions WHERE visibility = 'published';")
            inst_total = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM organization_units WHERE is_active = TRUE;")
            unit_total = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM publications WHERE visibility = 'published';")
            pub_total = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM publications WHERE visibility = 'published' AND has_international_collaboration = TRUE;")
            intl_pub_total = cur.fetchone()["cnt"]

            cur.execute("SELECT COUNT(*) AS cnt FROM research_groups WHERE visibility = 'published';")
            group_total = cur.fetchone()["cnt"]

            # Breakdown by institutional category
            cur.execute(
                """
                SELECT i.category,
                       COUNT(DISTINCT i.id) AS institution_count,
                       COUNT(DISTINCT r.id) AS researcher_count
                FROM institutions i
                LEFT JOIN researchers r ON r.current_institution_id = i.id
                     AND r.visibility = 'published' AND r.merged_into_id IS NULL
                WHERE i.visibility = 'published'
                GROUP BY i.category
                ORDER BY institution_count DESC;
                """
            )
            by_inst_category = cur.fetchall()

            # Breakdown by geographic division
            cur.execute(
                """
                SELECT COALESCE(i.division, 'Unspecified') AS division,
                       COUNT(DISTINCT i.id) AS institution_count,
                       COUNT(DISTINCT r.id) AS researcher_count
                FROM institutions i
                LEFT JOIN researchers r ON r.current_institution_id = i.id
                     AND r.visibility = 'published' AND r.merged_into_id IS NULL
                WHERE i.visibility = 'published'
                GROUP BY COALESCE(i.division, 'Unspecified')
                ORDER BY institution_count DESC;
                """
            )
            by_division = cur.fetchall()

            # Top institutions by indexed researchers (factual count, NOT an evaluative ranking!)
            cur.execute(
                """
                SELECT i.id, i.slug, i.official_name, i.short_name, i.category, i.division,
                       COUNT(DISTINCT r.id) AS researcher_count,
                       COUNT(DISTINCT u.id) AS unit_count
                FROM institutions i
                LEFT JOIN researchers r ON r.current_institution_id = i.id
                     AND r.visibility = 'published' AND r.merged_into_id IS NULL
                LEFT JOIN organization_units u ON u.institution_id = i.id AND u.is_active = TRUE
                WHERE i.visibility = 'published'
                GROUP BY i.id
                HAVING COUNT(DISTINCT r.id) > 0 OR COUNT(DISTINCT u.id) > 0
                ORDER BY researcher_count DESC, unit_count DESC
                LIMIT 15;
                """
            )
            by_institution = cur.fetchall()

            # Researchers by scientific discipline
            cur.execute(
                """
                SELECT d.slug, d.name, d.level,
                       COUNT(DISTINCT r.id) AS researcher_count,
                       (SELECT COUNT(*) FROM publications p WHERE p.primary_discipline_id = d.id AND p.visibility = 'published') AS publication_count
                FROM disciplines d
                LEFT JOIN researcher_disciplines rd ON rd.discipline_id = d.id
                LEFT JOIN researchers r ON (r.id = rd.researcher_id OR r.primary_discipline_id = d.id)
                     AND r.visibility = 'published' AND r.merged_into_id IS NULL
                WHERE d.is_active = TRUE
                GROUP BY d.id
                HAVING COUNT(DISTINCT r.id) > 0
                    OR (SELECT COUNT(*) FROM publications p WHERE p.primary_discipline_id = d.id AND p.visibility = 'published') > 0
                ORDER BY researcher_count DESC, publication_count DESC;
                """
            )
            by_discipline = cur.fetchall()

            # Researchers by standardized designation category
            cur.execute(
                """
                SELECT rc.slug, rc.name, rc.group_name,
                       COUNT(r.id) AS researcher_count
                FROM researcher_categories rc
                LEFT JOIN researchers r ON r.primary_category_slug = rc.slug
                     AND r.visibility = 'published' AND r.merged_into_id IS NULL
                GROUP BY rc.slug, rc.name, rc.group_name, rc.rank_order
                HAVING COUNT(r.id) > 0
                ORDER BY rc.rank_order ASC;
                """
            )
            by_designation = cur.fetchall()

            # Publications by year
            cur.execute(
                """
                SELECT publication_year AS year, COUNT(*) AS count
                FROM publications
                WHERE visibility = 'published' AND publication_year IS NOT NULL
                GROUP BY publication_year
                ORDER BY publication_year DESC
                LIMIT 12;
                """
            )
            pubs_by_year = cur.fetchall()

            # Recently verified researcher profiles (for homepage)
            cur.execute(
                """
                SELECT r.id, r.slug, r.full_name, r.current_designation,
                       i.official_name AS institution_name, i.short_name AS institution_short_name,
                       d.name AS discipline_name,
                       r.verification_status, r.last_verified_at, r.orcid, r.publication_count
                FROM researchers r
                LEFT JOIN institutions i ON i.id = r.current_institution_id
                LEFT JOIN disciplines d ON d.id = r.primary_discipline_id
                WHERE r.visibility = 'published' AND r.merged_into_id IS NULL
                ORDER BY
                    CASE r.verification_status WHEN 'verified' THEN 1 WHEN 'partially_verified' THEN 2 ELSE 3 END ASC,
                    r.last_verified_at DESC NULLS LAST,
                    r.created_at DESC
                LIMIT 6;
                """
            )
            recent_profiles = cur.fetchall()

            cur.execute("SELECT value FROM system_configs WHERE key = 'national_reference_context';")
            ref_cfg = (cur.fetchone() or {}).get("value") or {}

    return {
        "database_counts": {
            **res_counts,
            "institutions_registered": inst_total,
            "departments_and_units": unit_total,
            "publications_indexed": pub_total,
            "international_collaborative_publications": intl_pub_total,
            "research_groups": group_total,
        },
        "national_reference_context": ref_cfg,
        "by_institution_category": by_inst_category,
        "by_division": by_division,
        "by_institution": by_institution,
        "by_discipline": by_discipline,
        "by_designation": by_designation,
        "publications_by_year": pubs_by_year,
        "recently_verified_profiles": recent_profiles,
        "methodology_note": "Counts under `database_counts` reflect strictly verified and published records currently indexed in BRD. Reference figures under `national_reference_context` represent external public denominators (UGC / ROR) for transparency and do not imply institutional ranking.",
    }


@router.get("/collaborations")
def get_collaboration_intelligence() -> dict[str, Any]:
    """
    Computes actual co-authorship links between BRD researchers, inter-institutional
    publication bridges, and international partner country frequencies.
    """
    with db_session("public_visitor") as conn:
        with conn.cursor() as cur:
            # Co-author pairs within BRD
            cur.execute(
                """
                SELECT
                    r1.id AS researcher_a_id, r1.slug AS researcher_a_slug, r1.full_name AS researcher_a_name,
                    i1.short_name AS inst_a_short, i1.official_name AS inst_a_name,
                    r2.id AS researcher_b_id, r2.slug AS researcher_b_slug, r2.full_name AS researcher_b_name,
                    i2.short_name AS inst_b_short, i2.official_name AS inst_b_name,
                    COUNT(DISTINCT rp1.publication_id) AS shared_publications
                FROM researcher_publications rp1
                JOIN researcher_publications rp2
                  ON rp1.publication_id = rp2.publication_id AND rp1.researcher_id < rp2.researcher_id
                JOIN researchers r1 ON r1.id = rp1.researcher_id
                JOIN researchers r2 ON r2.id = rp2.researcher_id
                LEFT JOIN institutions i1 ON i1.id = r1.current_institution_id
                LEFT JOIN institutions i2 ON i2.id = r2.current_institution_id
                WHERE rp1.is_approved = TRUE AND rp2.is_approved = TRUE
                  AND r1.visibility = 'published' AND r2.visibility = 'published'
                GROUP BY r1.id, r1.slug, r1.full_name, i1.short_name, i1.official_name,
                         r2.id, r2.slug, r2.full_name, i2.short_name, i2.official_name
                ORDER BY shared_publications DESC
                LIMIT 30;
                """
            )
            coauthor_edges = cur.fetchall()

            # International collaboration country counts
            cur.execute(
                """
                SELECT country_code, COUNT(*) AS publication_count
                FROM (
                    SELECT unnest(collaborator_countries) AS country_code
                    FROM publications
                    WHERE visibility = 'published'
                ) sub
                WHERE country_code <> 'BD'
                GROUP BY country_code
                ORDER BY publication_count DESC
                LIMIT 20;
                """
            )
            international_partners = cur.fetchall()

    return {
        "coauthor_edges": coauthor_edges,
        "international_partner_countries": international_partners,
    }


# ------------------------------------------------------------------------------
# 5. Researcher Self-Registration, Profile Claims & Public Corrections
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
        raise HTTPException(status_code=400, detail="Invalid ORCID iD format (expected XXXX-XXXX-XXXX-XXXX).")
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
            detail="Please provide an official institutional or organizational email address (.ac.bd, .edu.bd, .gov.bd, .org.bd, .edu, .org). Personal webmail addresses cannot verify institutional affiliation.",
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
                VALUES (
                    %s, %s, %s,
                    %s, %s, FALSE,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s::jsonb, %s, %s, 'pending_email_verification'
                )
                RETURNING id, status, created_at;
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

    return {
        "claim_id": str(claim["id"]),
        "status": claim["status"],
        "verification_token_preview": token,
        "message": "Claim submitted. Confirm institutional email ownership using the verification endpoint before editorial approval. Researchers cannot self-grant institutional verification.",
    }


@router.post("/profile-claims/{claim_id}/verify-email")
def verify_claim_institutional_email(claim_id: UUID, payload: EmailTokenVerification) -> dict[str, Any]:
    with db_session("super_admin") as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT email_verification_token, email_verified FROM profile_claims WHERE id = %s;",
                (claim_id,),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Profile claim not found.")
            if row["email_verified"]:
                return {"verified": True, "status": "pending_review"}
            if row["email_verification_token"] != payload.verification_token.strip():
                raise HTTPException(status_code=400, detail="Invalid email verification token.")
            cur.execute(
                """
                UPDATE profile_claims
                SET email_verified = TRUE, email_verified_at = NOW(), status = 'pending_review'
                WHERE id = %s;
                """,
                (claim_id,),
            )
        conn.commit()
    return {"verified": True, "status": "pending_review", "message": "Institutional email verified; routed to Admin Verification Queue."}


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
                RETURNING id, status, created_at;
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
    return {
        "correction_id": str(rec["id"]),
        "status": rec["status"],
        "message": "Correction request logged for editorial review. All evidence and updates are tracked in the BRD audit trail.",
    }
