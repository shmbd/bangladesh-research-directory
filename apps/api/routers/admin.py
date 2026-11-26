"""
Administrative REST API (/api/v1/admin) — Section 12 (All 18 Modules).

Enforces Role-Based Access Control (7 roles), MFA session enforcement when enabled,
source evidence tracking, historical employment preservation, reversible merges,
and immutable audit logging.
"""
from __future__ import annotations

import csv
import io
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, EmailStr, Field

from apps.api.db import db_session
from apps.api.security import hash_password, require_roles
from collectors.importers import (
    approve_candidate_record,
    parse_bulk_file_bytes,
    stage_candidates_batch,
)
from collectors.institutional_collectors import (
    extract_candidates_from_pdf_bytes,
    fetch_html_directory,
)
from collectors.scholarly_apis import CrossrefClient
from processing.identity_resolution import (
    merge_researcher_profiles,
    revert_researcher_merge,
    scan_database_for_duplicates,
)
from processing.normalization import (
    classify_designation,
    extract_honorific,
    generate_name_variants,
    make_researcher_slug,
    normalize_orcid,
    normalize_person_name,
    redact_sensitive_pii_text,
    validate_public_institutional_email,
)
from processing.publication_matcher import link_publication_to_researcher, upsert_publication
from workflows.pipeline_jobs import (
    enrich_researcher_from_scholarly_apis,
    run_integrity_and_staleness_checks,
    run_orcid_bangladesh_discovery_job,
    run_pubmed_and_crossref_topic_sync,
    run_source_monitoring_job,
)

ALL_ADMIN_ROLES = (
    "super_admin",
    "data_admin",
    "verification_editor",
    "institution_manager",
    "content_editor",
)

router = APIRouter(prefix="/admin", tags=["Administrative Dashboard API"])


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:180] or "item"


def _log_audit(
    cur: Any,
    user: dict[str, Any],
    action: str,
    entity_type: str,
    entity_id: str,
    before_state: Any = None,
    after_state: Any = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    cur.execute(
        """
        INSERT INTO audit_logs (
            actor_user_id, actor_email, actor_role, action,
            entity_type, entity_id, before_state, after_state, metadata
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb);
        """,
        (
            user["id"],
            user["email"],
            user["role"],
            action,
            entity_type,
            str(entity_id),
            json.dumps(before_state, default=str) if before_state is not None else None,
            json.dumps(after_state, default=str) if after_state is not None else None,
            json.dumps(metadata or {}, default=str),
        ),
    )


# ------------------------------------------------------------------------------
# Module 1: Dashboard Overview
# ------------------------------------------------------------------------------
@router.get("/overview")
def admin_overview(user: dict[str, Any] = Depends(require_roles(*ALL_ADMIN_ROLES))) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM institutions) AS total_institutions,
                    (SELECT COUNT(*) FROM institutions WHERE visibility = 'published') AS published_institutions,
                    (SELECT COUNT(*) FROM organization_units WHERE is_active = TRUE) AS total_units,
                    (SELECT COUNT(*) FROM researchers WHERE merged_into_id IS NULL) AS total_researchers,
                    (SELECT COUNT(*) FROM researchers WHERE visibility = 'published' AND merged_into_id IS NULL) AS published_researchers,
                    (SELECT COUNT(*) FROM researchers WHERE verification_status = 'verified' AND merged_into_id IS NULL) AS verified_researchers,
                    (SELECT COUNT(*) FROM researchers WHERE verification_status = 'partially_verified' AND merged_into_id IS NULL) AS partially_verified_researchers,
                    (SELECT COUNT(*) FROM researchers WHERE verification_status IN ('unverified', 'pending_review') AND merged_into_id IS NULL) AS unverified_or_pending_researchers,
                    (SELECT COUNT(*) FROM publications) AS total_publications,
                    (SELECT COUNT(*) FROM candidate_records WHERE review_status = 'pending_review') AS pending_candidates,
                    (SELECT COUNT(*) FROM duplicate_candidates WHERE status = 'pending') AS pending_duplicates,
                    (SELECT COUNT(*) FROM profile_claims WHERE status IN ('pending_email_verification', 'pending_review')) AS pending_claims,
                    (SELECT COUNT(*) FROM correction_requests WHERE status IN ('open', 'under_review')) AS open_corrections,
                    (SELECT COUNT(*) FROM collection_sources WHERE is_active = TRUE) AS active_sources;
                """
            )
            kpis = cur.fetchone()

            cur.execute(
                """
                SELECT id, job_type, trigger_mode, status, records_fetched,
                       candidates_created, started_at, completed_at
                FROM collection_jobs
                ORDER BY started_at DESC
                LIMIT 8;
                """
            )
            recent_jobs = cur.fetchall()

            cur.execute(
                """
                SELECT id, actor_email, actor_role, action, entity_type, entity_id, created_at
                FROM audit_logs
                ORDER BY created_at DESC
                LIMIT 10;
                """
            )
            recent_audits = cur.fetchall()

    return {"kpis": kpis, "recent_jobs": recent_jobs, "recent_audits": recent_audits}


# ------------------------------------------------------------------------------
# Module 2: Institution Management
# ------------------------------------------------------------------------------
class InstitutionUpsert(BaseModel):
    official_name: str = Field(..., min_length=3, max_length=350)
    short_name: str | None = None
    alternative_names: list[str] = Field(default_factory=list)
    bengali_name: str | None = None
    category: str
    ownership_status: str = "Public"
    administrative_status: str | None = None
    official_website: str | None = None
    staff_directory_urls: list[str] = Field(default_factory=list)
    email_domains: list[str] = Field(default_factory=list)
    address: str | None = None
    city: str | None = None
    district: str | None = None
    division: str = "Dhaka"
    established_year: int | None = None
    parent_institution_id: str | None = None
    ror_id: str | None = None
    verification_status: str = "verified"
    visibility: str = "published"


@router.post("/institutions", status_code=201)
def create_institution(
    payload: InstitutionUpsert,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "institution_manager")),
) -> dict[str, Any]:
    slug = f"{_slugify(payload.official_name)}-{uuid.uuid4().hex[:4]}"
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO institutions (
                    slug, official_name, short_name, alternative_names, bengali_name,
                    category, ownership_status, administrative_status, official_website,
                    staff_directory_urls, email_domains, address, city, district, division,
                    established_year, parent_institution_id, ror_id,
                    verification_status, visibility, verified_at, last_checked_at, provenance_source
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s::institution_category, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s,
                    %s::verification_status, %s::record_visibility, NOW(), NOW(), 'Administrative Registry Entry'
                )
                RETURNING id, slug, official_name, category, verification_status, visibility;
                """,
                (
                    slug,
                    payload.official_name.strip(),
                    payload.short_name,
                    payload.alternative_names,
                    payload.bengali_name,
                    payload.category,
                    payload.ownership_status,
                    payload.administrative_status,
                    payload.official_website,
                    payload.staff_directory_urls,
                    payload.email_domains,
                    payload.address,
                    payload.city,
                    payload.district or payload.city,
                    payload.division,
                    payload.established_year,
                    payload.parent_institution_id or None,
                    payload.ror_id or None,
                    payload.verification_status,
                    payload.visibility,
                ),
            )
            inst = cur.fetchone()
            _log_audit(cur, user, "institution.create", "institution", str(inst["id"]), after_state=inst)
        conn.commit()
    return {"institution": inst}


@router.put("/institutions/{inst_id}")
def update_institution(
    inst_id: UUID,
    payload: InstitutionUpsert,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "institution_manager")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE institutions
                SET official_name = %s,
                    short_name = %s,
                    alternative_names = %s,
                    category = %s::institution_category,
                    ownership_status = %s,
                    administrative_status = %s,
                    official_website = %s,
                    staff_directory_urls = %s,
                    email_domains = %s,
                    address = %s,
                    city = %s,
                    division = %s,
                    established_year = %s,
                    ror_id = %s,
                    verification_status = %s::verification_status,
                    visibility = %s::record_visibility,
                    last_checked_at = NOW()
                WHERE id = %s
                RETURNING id, slug, official_name, category, verification_status, visibility;
                """,
                (
                    payload.official_name.strip(),
                    payload.short_name,
                    payload.alternative_names,
                    payload.category,
                    payload.ownership_status,
                    payload.administrative_status,
                    payload.official_website,
                    payload.staff_directory_urls,
                    payload.email_domains,
                    payload.address,
                    payload.city,
                    payload.division,
                    payload.established_year,
                    payload.ror_id or None,
                    payload.verification_status,
                    payload.visibility,
                    inst_id,
                ),
            )
            inst = cur.fetchone()
            if not inst:
                raise HTTPException(status_code=404, detail="Institution not found.")
            _log_audit(cur, user, "institution.update", "institution", str(inst_id), after_state=inst)
        conn.commit()
    return {"institution": inst}


# ------------------------------------------------------------------------------
# Module 3: Department, Division, Centre & Laboratory Management
# ------------------------------------------------------------------------------
class OrgUnitCreate(BaseModel):
    institution_id: UUID
    parent_unit_id: UUID | None = None
    unit_type: str = "department"
    name: str = Field(..., min_length=2, max_length=300)
    short_name: str | None = None
    primary_discipline_id: UUID | None = None
    official_url: str | None = None
    staff_directory_url: str | None = None
    verification_status: str = "verified"


@router.post("/departments", status_code=201)
def create_org_unit(
    payload: OrgUnitCreate,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "institution_manager")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO organization_units (
                    institution_id, parent_unit_id, unit_type, name, short_name,
                    primary_discipline_id, official_url, staff_directory_url,
                    verification_status, last_checked_at
                )
                VALUES (%s, %s, %s::org_unit_type, %s, %s, %s, %s, %s, %s::verification_status, NOW())
                ON CONFLICT (institution_id, unit_type, name) DO UPDATE SET
                    short_name = COALESCE(EXCLUDED.short_name, organization_units.short_name),
                    official_url = COALESCE(EXCLUDED.official_url, organization_units.official_url)
                RETURNING *;
                """,
                (
                    payload.institution_id,
                    payload.parent_unit_id,
                    payload.unit_type,
                    payload.name.strip(),
                    payload.short_name,
                    payload.primary_discipline_id,
                    payload.official_url,
                    payload.staff_directory_url,
                    payload.verification_status,
                ),
            )
            unit = cur.fetchone()
            _log_audit(cur, user, "org_unit.create", "organization_unit", str(unit["id"]), after_state=unit)
        conn.commit()
    return {"unit": unit}


# ------------------------------------------------------------------------------
# Module 4: Researcher Management, Historical Affiliations & API Enrichment
# ------------------------------------------------------------------------------
class ResearcherCreateUpdate(BaseModel):
    full_name: str = Field(..., min_length=3, max_length=255)
    preferred_name: str | None = None
    biography: str | None = None
    current_institution_id: UUID | None = None
    current_unit_id: UUID | None = None
    current_designation: str = "Researcher"
    primary_category_slug: str | None = None
    primary_discipline_id: UUID | None = None
    research_interests: list[str] = Field(default_factory=list)
    expertise_areas: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    orcid: str | None = None
    openalex_author_id: str | None = None
    scopus_author_id: str | None = None
    wos_researcher_id: str | None = None
    google_scholar_url: str | None = None
    institutional_profile_url: str | None = None
    personal_website_url: str | None = None
    public_institutional_email: str | None = None
    verification_status: str = "unverified"
    visibility: str = "pending_approval"
    evidence_url: str | None = None
    evidence_source_name: str | None = None


class AffiliationChangeRequest(BaseModel):
    new_institution_id: UUID
    new_unit_id: UUID | None = None
    new_designation: str
    category_slug: str | None = None
    start_year: int | None = None
    previous_end_year: int | None = None
    evidence_url: str | None = None
    source_name: str = "Official Institutional Directory"
    verification_status: str = "verified"


@router.get("/researchers")
def admin_list_researchers(
    q: str | None = None,
    visibility: str | None = None,
    verification_status: str | None = None,
    institution_id: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    user: dict[str, Any] = Depends(require_roles(*ALL_ADMIN_ROLES)),
) -> dict[str, Any]:
    where = ["r.merged_into_id IS NULL"]
    params: list[Any] = []
    if q and q.strip():
        like_q = f"%{q.strip()}%"
        where.append("(r.full_name ILIKE %s OR r.orcid ILIKE %s OR i.official_name ILIKE %s)")
        params.extend([like_q, like_q, like_q])
    if visibility:
        where.append("r.visibility = %s::record_visibility")
        params.append(visibility)
    if verification_status:
        where.append("r.verification_status = %s::verification_status")
        params.append(verification_status)
    if institution_id:
        where.append("r.current_institution_id = %s")
        params.append(institution_id)

    where_sql = " AND ".join(where)
    offset = (page - 1) * page_size
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT COUNT(*) AS cnt FROM researchers r LEFT JOIN institutions i ON i.id = r.current_institution_id WHERE {where_sql};",
                params,
            )
            total = cur.fetchone()["cnt"]
            cur.execute(
                f"""
                SELECT r.id, r.slug, r.full_name, r.current_designation, r.primary_category_slug,
                       r.current_institution_id, i.official_name AS institution_name,
                       u.name AS department_name, d.name AS discipline_name,
                       r.orcid, r.public_institutional_email, r.publication_count,
                       r.verification_status, r.visibility, r.last_verified_at, r.created_at
                FROM researchers r
                LEFT JOIN institutions i ON i.id = r.current_institution_id
                LEFT JOIN organization_units u ON u.id = r.current_unit_id
                LEFT JOIN disciplines d ON d.id = r.primary_discipline_id
                WHERE {where_sql}
                ORDER BY r.created_at DESC
                LIMIT %s OFFSET %s;
                """,
                params + [page_size, offset],
            )
            items = cur.fetchall()
    return {"page": page, "page_size": page_size, "total": total, "items": items}


@router.post("/researchers", status_code=201)
def admin_create_researcher(
    payload: ResearcherCreateUpdate,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "verification_editor", "institution_manager")),
) -> dict[str, Any]:
    new_id = uuid.uuid4()
    honorific, _ = extract_honorific(payload.full_name)
    norm_name = normalize_person_name(payload.full_name)
    slug = make_researcher_slug(payload.full_name, str(new_id))
    _, inferred_cat = classify_designation(payload.current_designation)
    cat_slug = payload.primary_category_slug or inferred_cat or "other-research-personnel"
    clean_email = validate_public_institutional_email(payload.public_institutional_email)
    clean_orcid = normalize_orcid(payload.orcid)
    variants = generate_name_variants(payload.full_name)

    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            inst_name = "Independent / Unaffiliated"
            city = None
            division = None
            if payload.current_institution_id:
                cur.execute("SELECT official_name, city, division FROM institutions WHERE id = %s;", (payload.current_institution_id,))
                ir = cur.fetchone()
                if ir:
                    inst_name, city, division = ir["official_name"], ir["city"], ir["division"]

            cur.execute(
                """
                INSERT INTO researchers (
                    id, slug, full_name, preferred_name, name_variants, normalized_name,
                    honorific_title, biography, current_institution_id, current_unit_id,
                    current_designation, primary_category_slug, primary_discipline_id,
                    research_interests, expertise_areas, keywords,
                    orcid, openalex_author_id, scopus_author_id, wos_researcher_id,
                    google_scholar_url, institutional_profile_url, personal_website_url,
                    public_institutional_email, city, division,
                    verification_status, identity_verified, affiliation_verified,
                    visibility, last_verified_at, last_checked_at
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s::verification_status, %s, %s,
                    %s::record_visibility, %s, NOW()
                )
                RETURNING id, slug, full_name, verification_status, visibility;
                """,
                (
                    new_id,
                    slug,
                    payload.full_name.strip(),
                    payload.preferred_name,
                    variants,
                    norm_name,
                    honorific,
                    redact_sensitive_pii_text(payload.biography),
                    payload.current_institution_id,
                    payload.current_unit_id,
                    payload.current_designation,
                    cat_slug,
                    payload.primary_discipline_id,
                    payload.research_interests,
                    payload.expertise_areas,
                    payload.keywords,
                    clean_orcid,
                    payload.openalex_author_id or None,
                    payload.scopus_author_id,
                    payload.wos_researcher_id,
                    payload.google_scholar_url,
                    payload.institutional_profile_url,
                    payload.personal_website_url,
                    clean_email,
                    city,
                    division,
                    payload.verification_status,
                    payload.verification_status == "verified" or bool(clean_orcid),
                    payload.verification_status == "verified",
                    payload.visibility,
                    datetime.now(timezone.utc) if payload.verification_status in ("verified", "partially_verified") else None,
                ),
            )
            created = cur.fetchone()

            cur.execute(
                """
                INSERT INTO researcher_appointments (
                    researcher_id, institution_id, institution_name_raw, unit_id,
                    designation, category_slug, is_current, is_primary,
                    verification_status, evidence_url, source_provider
                )
                VALUES (%s, %s, %s, %s, %s, %s, TRUE, TRUE, %s::verification_status, %s, %s);
                """,
                (
                    new_id,
                    payload.current_institution_id,
                    inst_name,
                    payload.current_unit_id,
                    payload.current_designation,
                    cat_slug,
                    payload.verification_status,
                    payload.evidence_url,
                    payload.evidence_source_name or "Admin Entry",
                ),
            )

            if payload.primary_discipline_id:
                cur.execute(
                    """
                    INSERT INTO researcher_disciplines (researcher_id, discipline_id, is_primary, confidence)
                    VALUES (%s, %s, TRUE, 1.0) ON CONFLICT DO NOTHING;
                    """,
                    (new_id, payload.primary_discipline_id),
                )

            if payload.evidence_url or payload.verification_status in ("verified", "partially_verified"):
                cur.execute(
                    """
                    INSERT INTO verification_records (
                        entity_type, entity_id, verification_dimension,
                        previous_status, verification_outcome, evidence_url,
                        source_name, observed_information, verification_method,
                        reviewer_id, reviewer_name, notes
                    )
                    VALUES (
                        'researcher', %s, 'current_affiliation',
                        'unverified', %s::verification_status, %s,
                        %s, %s::jsonb, 'official_staff_directory',
                        %s, %s, 'Recorded during administrative profile creation.'
                    );
                    """,
                    (
                        new_id,
                        payload.verification_status,
                        payload.evidence_url or payload.institutional_profile_url,
                        payload.evidence_source_name or "Administrative Creation",
                        json.dumps({"designation": payload.current_designation, "institution": inst_name}),
                        user["id"],
                        user["full_name"],
                    ),
                )

            _log_audit(cur, user, "researcher.create", "researcher", str(new_id), after_state=created)
        conn.commit()
    return {"researcher": created}


@router.put("/researchers/{researcher_id}")
def admin_update_researcher(
    researcher_id: UUID,
    payload: ResearcherCreateUpdate,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "verification_editor", "content_editor")),
) -> dict[str, Any]:
    clean_email = validate_public_institutional_email(payload.public_institutional_email)
    clean_orcid = normalize_orcid(payload.orcid)
    _, inferred_cat = classify_designation(payload.current_designation)
    cat_slug = payload.primary_category_slug or inferred_cat or "other-research-personnel"

    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM researchers WHERE id = %s;", (researcher_id,))
            before = cur.fetchone()
            if not before:
                raise HTTPException(status_code=404, detail="Researcher not found.")

            # Preserve historical affiliation if current_institution_id changed!
            if payload.current_institution_id and before["current_institution_id"] and str(payload.current_institution_id) != str(before["current_institution_id"]):
                cur.execute(
                    """
                    UPDATE researcher_appointments
                    SET is_current = FALSE, end_year = COALESCE(end_year, EXTRACT(YEAR FROM NOW())::INT)
                    WHERE researcher_id = %s AND is_current = TRUE;
                    """,
                    (researcher_id,),
                )
                cur.execute("SELECT official_name FROM institutions WHERE id = %s;", (payload.current_institution_id,))
                iname = (cur.fetchone() or {}).get("official_name", "Affiliated Institution")
                cur.execute(
                    """
                    INSERT INTO researcher_appointments (
                        researcher_id, institution_id, institution_name_raw, unit_id,
                        designation, category_slug, is_current, is_primary, start_year,
                        verification_status, evidence_url, source_provider
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, TRUE, TRUE, EXTRACT(YEAR FROM NOW())::INT, %s::verification_status, %s, 'Admin Update');
                    """,
                    (
                        researcher_id,
                        payload.current_institution_id,
                        iname,
                        payload.current_unit_id,
                        payload.current_designation,
                        cat_slug,
                        payload.verification_status,
                        payload.evidence_url,
                    ),
                )

            cur.execute(
                """
                UPDATE researchers
                SET full_name = %s,
                    preferred_name = %s,
                    normalized_name = %s,
                    biography = %s,
                    current_institution_id = %s,
                    current_unit_id = %s,
                    current_designation = %s,
                    primary_category_slug = %s,
                    primary_discipline_id = %s,
                    research_interests = %s,
                    expertise_areas = %s,
                    keywords = %s,
                    orcid = %s,
                    scopus_author_id = %s,
                    wos_researcher_id = %s,
                    google_scholar_url = %s,
                    institutional_profile_url = %s,
                    personal_website_url = %s,
                    public_institutional_email = %s,
                    verification_status = %s::verification_status,
                    visibility = %s::record_visibility,
                    last_checked_at = NOW()
                WHERE id = %s
                RETURNING id, slug, full_name, verification_status, visibility;
                """,
                (
                    payload.full_name.strip(),
                    payload.preferred_name,
                    normalize_person_name(payload.full_name),
                    redact_sensitive_pii_text(payload.biography),
                    payload.current_institution_id,
                    payload.current_unit_id,
                    payload.current_designation,
                    cat_slug,
                    payload.primary_discipline_id,
                    payload.research_interests,
                    payload.expertise_areas,
                    payload.keywords,
                    clean_orcid,
                    payload.scopus_author_id,
                    payload.wos_researcher_id,
                    payload.google_scholar_url,
                    payload.institutional_profile_url,
                    payload.personal_website_url,
                    clean_email,
                    payload.verification_status,
                    payload.visibility,
                    researcher_id,
                ),
            )
            updated = cur.fetchone()
            _log_audit(cur, user, "researcher.update", "researcher", str(researcher_id), after_state=updated)
        conn.commit()
    return {"researcher": updated}


@router.post("/researchers/{researcher_id}/change-affiliation")
def change_researcher_affiliation(
    researcher_id: UUID,
    payload: AffiliationChangeRequest,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "verification_editor")),
) -> dict[str, Any]:
    """
    Transitions a researcher to a new institution/designation while strictly archiving
    all prior appointments (`is_current = FALSE`) — NEVER overwriting career history.
    """
    _, inferred_cat = classify_designation(payload.new_designation)
    cat = payload.category_slug or inferred_cat or "other-research-personnel"
    now_year = datetime.now(timezone.utc).year

    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT official_name, city, division FROM institutions WHERE id = %s;", (payload.new_institution_id,))
            inst = cur.fetchone()
            if not inst:
                raise HTTPException(status_code=404, detail="New institution not found.")

            cur.execute(
                """
                UPDATE researcher_appointments
                SET is_current = FALSE,
                    end_year = COALESCE(end_year, %s)
                WHERE researcher_id = %s AND is_current = TRUE;
                """,
                (payload.previous_end_year or now_year, researcher_id),
            )

            cur.execute(
                """
                INSERT INTO researcher_appointments (
                    researcher_id, institution_id, institution_name_raw, unit_id,
                    designation, category_slug, is_current, is_primary,
                    start_year, verification_status, evidence_url, source_provider
                )
                VALUES (%s, %s, %s, %s, %s, %s, TRUE, TRUE, %s, %s::verification_status, %s, %s)
                RETURNING id;
                """,
                (
                    researcher_id,
                    payload.new_institution_id,
                    inst["official_name"],
                    payload.new_unit_id,
                    payload.new_designation,
                    cat,
                    payload.start_year or now_year,
                    payload.verification_status,
                    payload.evidence_url,
                    payload.source_name,
                ),
            )
            appt_id = cur.fetchone()["id"]

            cur.execute(
                """
                UPDATE researchers
                SET current_institution_id = %s,
                    current_unit_id = %s,
                    current_designation = %s,
                    primary_category_slug = %s,
                    city = %s,
                    division = %s,
                    verification_status = %s::verification_status,
                    affiliation_verified = (%s = 'verified'),
                    last_verified_at = CASE WHEN %s = 'verified' THEN NOW() ELSE last_verified_at END,
                    last_checked_at = NOW()
                WHERE id = %s;
                """,
                (
                    payload.new_institution_id,
                    payload.new_unit_id,
                    payload.new_designation,
                    cat,
                    inst["city"],
                    inst["division"],
                    payload.verification_status,
                    payload.verification_status,
                    payload.verification_status,
                    researcher_id,
                ),
            )
            _log_audit(
                cur,
                user,
                "researcher.affiliation_transition",
                "researcher",
                str(researcher_id),
                after_state={"new_appointment_id": str(appt_id), "institution": inst["official_name"]},
            )
        conn.commit()
    return {"updated": True, "new_appointment_id": str(appt_id)}


@router.post("/researchers/{researcher_id}/enrich")
def trigger_researcher_scholarly_enrichment(
    researcher_id: UUID,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "verification_editor")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        result = enrich_researcher_from_scholarly_apis(conn, str(researcher_id), actor_user_id=user["id"])
    return result


# ------------------------------------------------------------------------------
# Module 5: Bulk Data Import (CSV, XLSX, JSON, PDF) -> Candidate Staging Queue
# ------------------------------------------------------------------------------
@router.post("/imports/upload")
async def upload_bulk_import(
    file: UploadFile = File(...),
    institution_id: str | None = Form(None),
    source_name: str = Form("Bulk File Upload"),
    source_url: str | None = Form(None),
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "institution_manager")),
) -> dict[str, Any]:
    fname = file.filename or "upload.csv"
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    if fname.lower().endswith(".pdf"):
        rows = extract_candidates_from_pdf_bytes(content, source_url=source_url)
        jtype = "pdf_extraction"
    else:
        rows = parse_bulk_file_bytes(fname, content)
        jtype = "bulk_import"

    with db_session(user["role"]) as conn:
        result = stage_candidates_batch(
            conn,
            rows,
            job_type=jtype,
            institution_id=institution_id if institution_id else None,
            source_name=f"{source_name} ({fname})",
            source_url=source_url,
            triggered_by=user["id"],
            trigger_mode="import",
        )
    return result


# ------------------------------------------------------------------------------
# Module 6: Publication Management & DOI Import
# ------------------------------------------------------------------------------
class DoiImportRequest(BaseModel):
    doi: str
    researcher_id: UUID | None = None


@router.post("/publications/import-doi")
def import_publication_by_doi(
    payload: DoiImportRequest,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "verification_editor", "content_editor")),
) -> dict[str, Any]:
    cr = CrossrefClient()
    work = cr.fetch_by_doi(payload.doi)
    if not work:
        raise HTTPException(status_code=404, detail="DOI not found in Crossref registry.")

    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            pub_id = upsert_publication(cur, work)
            linked = None
            if payload.researcher_id:
                cur.execute(
                    """
                    SELECT r.id, r.full_name, r.orcid, r.openalex_author_id,
                           i.official_name AS institution_name, i.short_name AS institution_short_name
                    FROM researchers r
                    LEFT JOIN institutions i ON i.id = r.current_institution_id
                    WHERE r.id = %s;
                    """,
                    (payload.researcher_id,),
                )
                res_row = cur.fetchone()
                if res_row:
                    linked = link_publication_to_researcher(
                        cur,
                        pub_id,
                        dict(res_row),
                        work.get("authors") or [],
                        direct_verified_source="admin_verified",
                    )
            _log_audit(cur, user, "publication.import_doi", "publication", pub_id, after_state={"doi": work.get("doi")})
        conn.commit()
    return {"publication_id": pub_id, "work": work, "researcher_link": linked}


# ------------------------------------------------------------------------------
# Module 7: Scientific Discipline Taxonomy Management
# ------------------------------------------------------------------------------
class DisciplineUpsert(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    parent_id: UUID | None = None
    description: str | None = None
    keywords: list[str] = Field(default_factory=list)
    alternative_names: list[str] = Field(default_factory=list)
    sort_order: int = 100


@router.post("/disciplines", status_code=201)
def create_discipline(
    payload: DisciplineUpsert,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "content_editor")),
) -> dict[str, Any]:
    slug = _slugify(payload.name)
    level = 2 if payload.parent_id else 1
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO disciplines (slug, name, parent_id, level, description, keywords, alternative_names, sort_order)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (slug) DO UPDATE SET
                    description = COALESCE(EXCLUDED.description, disciplines.description),
                    keywords = EXCLUDED.keywords,
                    alternative_names = EXCLUDED.alternative_names
                RETURNING *;
                """,
                (
                    slug,
                    payload.name.strip(),
                    payload.parent_id,
                    level,
                    payload.description,
                    payload.keywords,
                    payload.alternative_names,
                    payload.sort_order,
                ),
            )
            disc = cur.fetchone()
            _log_audit(cur, user, "discipline.upsert", "discipline", str(disc["id"]), after_state=disc)
        conn.commit()
    return {"discipline": disc}


# ------------------------------------------------------------------------------
# Module 8 & 9: Source Management & Automated Collection Monitoring
# ------------------------------------------------------------------------------
class SourceCreate(BaseModel):
    institution_id: UUID | None = None
    source_name: str
    source_url: str
    source_type: str = "faculty_directory"
    extraction_method: str = "html_bs4"
    collection_frequency: str = "monthly"
    selector_config: dict[str, Any] = Field(default_factory=dict)


@router.get("/sources")
def list_sources(user: dict[str, Any] = Depends(require_roles(*ALL_ADMIN_ROLES))) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT s.*, i.official_name AS institution_name, i.short_name AS institution_short_name
                FROM collection_sources s
                LEFT JOIN institutions i ON i.id = s.institution_id
                ORDER BY s.last_checked_at DESC NULLS LAST, s.created_at DESC;
                """
            )
            return {"items": cur.fetchall()}


@router.post("/sources", status_code=201)
def create_source(
    payload: SourceCreate,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO collection_sources (
                    institution_id, source_name, source_url, source_type,
                    extraction_method, selector_config, collection_frequency
                )
                VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s)
                RETURNING *;
                """,
                (
                    payload.institution_id,
                    payload.source_name,
                    payload.source_url,
                    payload.source_type,
                    payload.extraction_method,
                    json.dumps(payload.selector_config),
                    payload.collection_frequency,
                ),
            )
            src = cur.fetchone()
            _log_audit(cur, user, "source.create", "collection_source", str(src["id"]), after_state=src)
        conn.commit()
    return {"source": src}


@router.post("/sources/{source_id}/collect")
def trigger_source_collection(
    source_id: UUID,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        res = run_source_monitoring_job(conn, source_id=str(source_id), limit=1)
    return res


@router.get("/jobs")
def list_collection_jobs(user: dict[str, Any] = Depends(require_roles(*ALL_ADMIN_ROLES))) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT j.*, s.source_name, i.official_name AS institution_name
                FROM collection_jobs j
                LEFT JOIN collection_sources s ON s.id = j.source_id
                LEFT JOIN institutions i ON i.id = j.institution_id
                ORDER BY j.started_at DESC
                LIMIT 50;
                """
            )
            return {"items": cur.fetchall()}


class WorkflowTriggerRequest(BaseModel):
    workflow: str = Field(..., pattern="^(orcid_discovery|pubmed_crossref_sync|source_monitor|duplicate_scan|integrity_check)$")
    institution_query: str | None = None


@router.post("/jobs/run")
def trigger_workflow_job(
    payload: WorkflowTriggerRequest,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        if payload.workflow == "orcid_discovery":
            queries = [payload.institution_query] if payload.institution_query else ["University of Dhaka", "BUET"]
            return run_orcid_bangladesh_discovery_job(conn, institution_queries=queries, rows_per_query=5, approve_orcid_profiles=False)
        if payload.workflow == "pubmed_crossref_sync":
            return run_pubmed_and_crossref_topic_sync(conn, max_per_topic=4)
        if payload.workflow == "source_monitor":
            return run_source_monitoring_job(conn, limit=3)
        if payload.workflow == "duplicate_scan":
            return scan_database_for_duplicates(conn)
        return run_integrity_and_staleness_checks(conn)


# ------------------------------------------------------------------------------
# Module 10: Candidate Review Queue, Duplicate Detection & Reversible Merges
# ------------------------------------------------------------------------------
@router.get("/candidates")
def list_candidates(
    review_status: str = "pending_review",
    user: dict[str, Any] = Depends(require_roles(*ALL_ADMIN_ROLES)),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c.*, i.official_name AS institution_name,
                       mr.full_name AS matched_researcher_name, mr.slug AS matched_researcher_slug
                FROM candidate_records c
                LEFT JOIN institutions i ON i.id = c.institution_id
                LEFT JOIN researchers mr ON mr.id = c.matched_researcher_id
                WHERE (%s = 'all' OR c.review_status = %s)
                ORDER BY c.created_at DESC
                LIMIT 100;
                """,
                (review_status, review_status),
            )
            return {"items": cur.fetchall()}


class CandidateApproveBody(BaseModel):
    verification_outcome: str = "verified"
    verification_method: str = "official_staff_directory"
    review_notes: str | None = None
    publish_immediately: bool = True


@router.post("/candidates/{candidate_id}/approve")
def admin_approve_candidate(
    candidate_id: UUID,
    payload: CandidateApproveBody,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "verification_editor")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        return approve_candidate_record(
            conn,
            str(candidate_id),
            reviewer_user_id=user["id"],
            reviewer_name=user["full_name"],
            verification_outcome=payload.verification_outcome,
            verification_method=payload.verification_method,
            review_notes=payload.review_notes,
            publish_immediately=payload.publish_immediately,
        )


class CandidateRejectBody(BaseModel):
    review_notes: str = "Rejected during editorial review"


@router.post("/candidates/{candidate_id}/reject")
def admin_reject_candidate(
    candidate_id: UUID,
    payload: CandidateRejectBody,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "verification_editor")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE candidate_records
                SET review_status = 'rejected', reviewed_by = %s, reviewed_at = NOW(), review_notes = %s
                WHERE id = %s
                RETURNING id, review_status;
                """,
                (user["id"], payload.review_notes, candidate_id),
            )
            rec = cur.fetchone()
            if not rec:
                raise HTTPException(status_code=404, detail="Candidate not found.")
            _log_audit(cur, user, "candidate.reject", "candidate_record", str(candidate_id), metadata={"notes": payload.review_notes})
        conn.commit()
    return {"rejected": True, "candidate": rec}


@router.get("/duplicates")
def list_duplicates(user: dict[str, Any] = Depends(require_roles(*ALL_ADMIN_ROLES))) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT dc.*,
                       ra.full_name AS researcher_a_name, ra.orcid AS researcher_a_orcid,
                       ra.current_designation AS researcher_a_designation,
                       ia.official_name AS researcher_a_institution,
                       rb.full_name AS researcher_b_name, rb.orcid AS researcher_b_orcid,
                       rb.current_designation AS researcher_b_designation,
                       ib.official_name AS researcher_b_institution
                FROM duplicate_candidates dc
                JOIN researchers ra ON ra.id = dc.researcher_a_id
                JOIN researchers rb ON rb.id = dc.researcher_b_id
                LEFT JOIN institutions ia ON ia.id = ra.current_institution_id
                LEFT JOIN institutions ib ON ib.id = rb.current_institution_id
                ORDER BY CASE dc.status WHEN 'pending' THEN 0 ELSE 1 END, dc.confidence_score DESC;
                """
            )
            duplicates = cur.fetchall()

            cur.execute(
                """
                SELECT mh.id, mh.surviving_researcher_id, mh.merged_researcher_id,
                       mh.preserved_identifiers, mh.merge_reason, mh.merged_at,
                       mh.is_reverted, mh.reverted_at,
                       rs.full_name AS surviving_name, rm.full_name AS merged_name
                FROM merge_history mh
                JOIN researchers rs ON rs.id = mh.surviving_researcher_id
                JOIN researchers rm ON rm.id = mh.merged_researcher_id
                ORDER BY mh.merged_at DESC
                LIMIT 30;
                """
            )
            merges = cur.fetchall()
    return {"duplicate_pairs": duplicates, "merge_history": merges}


class MergeProfilesBody(BaseModel):
    surviving_researcher_id: UUID
    merged_researcher_id: UUID
    reason: str = "Confirmed same researcher via external identifiers and institutional career history."


@router.post("/duplicates/merge")
def admin_merge_duplicates(
    payload: MergeProfilesBody,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        return merge_researcher_profiles(
            conn,
            surviving_id=payload.surviving_researcher_id,
            merged_id=payload.merged_researcher_id,
            actor_user_id=user["id"],
            reason=payload.reason,
        )


class RevertMergeBody(BaseModel):
    revert_notes: str = "Reverting profile merge after editorial review."


@router.post("/merges/{merge_id}/revert")
def admin_revert_merge(
    merge_id: UUID,
    payload: RevertMergeBody,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        return revert_researcher_merge(
            conn,
            merge_history_id=merge_id,
            actor_user_id=user["id"],
            revert_notes=payload.revert_notes,
        )


# ------------------------------------------------------------------------------
# Module 11: Evidence-Based Verification Queue & Recording
# ------------------------------------------------------------------------------
@router.get("/verification-queue")
def list_verification_queue(user: dict[str, Any] = Depends(require_roles(*ALL_ADMIN_ROLES))) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.id, r.slug, r.full_name, r.current_designation,
                       i.official_name AS institution_name,
                       u.name AS department_name,
                       r.orcid, r.institutional_profile_url,
                       r.verification_status, r.visibility, r.last_verified_at
                FROM researchers r
                LEFT JOIN institutions i ON i.id = r.current_institution_id
                LEFT JOIN organization_units u ON u.id = r.current_unit_id
                WHERE r.merged_into_id IS NULL
                  AND (r.verification_status <> 'verified' OR r.visibility = 'pending_approval')
                ORDER BY
                    CASE r.visibility WHEN 'pending_approval' THEN 0 ELSE 1 END,
                    r.created_at DESC
                LIMIT 80;
                """
            )
            queue = cur.fetchall()

            cur.execute(
                """
                SELECT * FROM verification_records
                ORDER BY verification_date DESC
                LIMIT 25;
                """
            )
            recent_verifications = cur.fetchall()
    return {"queue": queue, "recent_verifications": recent_verifications}


class VerificationDecision(BaseModel):
    entity_type: str = Field("researcher", pattern="^(researcher|institution|appointment|publication|research_group)$")
    entity_id: UUID
    verification_dimension: str = "current_affiliation"
    verification_outcome: str = Field(..., pattern="^(verified|partially_verified|unverified|pending_review|disputed|inactive|archived)$")
    evidence_url: str = Field(..., min_length=5)
    source_name: str = Field(..., min_length=2)
    observed_information: dict[str, Any] = Field(default_factory=dict)
    verification_method: str = "official_staff_directory"
    notes: str | None = None
    publish_profile: bool = True


@router.post("/verifications")
def record_verification_decision(
    payload: VerificationDecision,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "verification_editor")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            prev_status = "unverified"
            if payload.entity_type == "researcher":
                cur.execute("SELECT verification_status FROM researchers WHERE id = %s;", (payload.entity_id,))
                r = cur.fetchone()
                if not r:
                    raise HTTPException(status_code=404, detail="Researcher not found.")
                prev_status = r["verification_status"]

                new_vis = "published" if payload.publish_profile and payload.verification_outcome in ("verified", "partially_verified") else ("archived" if payload.verification_outcome == "archived" else "pending_approval")
                cur.execute(
                    """
                    UPDATE researchers
                    SET verification_status = %s::verification_status,
                        affiliation_verified = (%s = 'verified'),
                        identity_verified = identity_verified OR (%s = 'verified'),
                        visibility = CASE WHEN %s THEN 'published'::record_visibility ELSE visibility END,
                        last_verified_at = NOW(),
                        last_checked_at = NOW()
                    WHERE id = %s;
                    """,
                    (
                        payload.verification_outcome,
                        payload.verification_outcome,
                        payload.verification_outcome,
                        new_vis == "published",
                        payload.entity_id,
                    ),
                )
                cur.execute(
                    """
                    UPDATE researcher_appointments
                    SET verification_status = %s::verification_status,
                        evidence_url = COALESCE(%s, evidence_url)
                    WHERE researcher_id = %s AND is_current = TRUE;
                    """,
                    (payload.verification_outcome, payload.evidence_url, payload.entity_id),
                )
            elif payload.entity_type == "institution":
                cur.execute(
                    """
                    UPDATE institutions
                    SET verification_status = %s::verification_status,
                        verified_at = NOW(),
                        last_checked_at = NOW()
                    WHERE id = %s;
                    """,
                    (payload.verification_outcome, payload.entity_id),
                )

            cur.execute(
                """
                INSERT INTO verification_records (
                    entity_type, entity_id, verification_dimension,
                    previous_status, verification_outcome, evidence_url,
                    source_name, observed_information, verification_method,
                    reviewer_id, reviewer_name, notes
                )
                VALUES (
                    %s, %s, %s,
                    %s::verification_status, %s::verification_status, %s,
                    %s, %s::jsonb, %s,
                    %s, %s, %s
                )
                RETURNING *;
                """,
                (
                    payload.entity_type,
                    payload.entity_id,
                    payload.verification_dimension,
                    prev_status,
                    payload.verification_outcome,
                    payload.evidence_url,
                    payload.source_name,
                    json.dumps(payload.observed_information),
                    payload.verification_method,
                    user["id"],
                    user["full_name"],
                    payload.notes,
                ),
            )
            vrec = cur.fetchone()
            _log_audit(cur, user, "verification.record", payload.entity_type, str(payload.entity_id), after_state=vrec)
        conn.commit()
    return {"verification": vrec}


# ------------------------------------------------------------------------------
# Module 12 & 13: Profile Claims & Public Correction Requests
# ------------------------------------------------------------------------------
@router.get("/profile-claims")
def list_profile_claims(user: dict[str, Any] = Depends(require_roles(*ALL_ADMIN_ROLES))) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT pc.*, r.full_name AS target_researcher_name, i.official_name AS institution_name
                FROM profile_claims pc
                LEFT JOIN researchers r ON r.id = pc.researcher_id
                LEFT JOIN institutions i ON i.id = pc.institution_id
                ORDER BY pc.created_at DESC;
                """
            )
            return {"items": cur.fetchall()}


class ClaimReviewBody(BaseModel):
    decision: str = Field(..., pattern="^(approved|rejected)$")
    verification_status: str = "partially_verified"
    admin_notes: str | None = None


@router.post("/profile-claims/{claim_id}/review")
def review_profile_claim(
    claim_id: UUID,
    payload: ClaimReviewBody,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "verification_editor")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM profile_claims WHERE id = %s;", (claim_id,))
            claim = cur.fetchone()
            if not claim:
                raise HTTPException(status_code=404, detail="Claim not found.")

            researcher_id = claim["researcher_id"]
            if payload.decision == "approved" and claim["is_new_registration"] and not researcher_id:
                new_id = uuid.uuid4()
                slug = make_researcher_slug(claim["claimant_name"], str(new_id))
                _, cat = classify_designation(claim["designation"])
                proposed = claim["proposed_profile_data"] or {}
                cur.execute(
                    """
                    INSERT INTO researchers (
                        id, slug, full_name, normalized_name, biography,
                        current_institution_id, current_designation, primary_category_slug,
                        research_interests, orcid, public_institutional_email,
                        verification_status, identity_verified, visibility, last_verified_at, last_checked_at
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s::verification_status, TRUE, 'published', NOW(), NOW()
                    )
                    RETURNING id;
                    """,
                    (
                        new_id,
                        slug,
                        claim["claimant_name"],
                        normalize_person_name(claim["claimant_name"]),
                        proposed.get("biography"),
                        claim["institution_id"],
                        claim["designation"] or "Researcher",
                        claim["category_slug"] or cat or "other-research-personnel",
                        proposed.get("research_interests") or [],
                        claim["orcid_id"],
                        claim["institutional_email"],
                        payload.verification_status,
                    ),
                )
                researcher_id = cur.fetchone()["id"]

            cur.execute(
                """
                UPDATE profile_claims
                SET status = %s, researcher_id = COALESCE(researcher_id, %s),
                    reviewed_by = %s, reviewed_at = NOW(), admin_notes = %s
                WHERE id = %s;
                """,
                (payload.decision, researcher_id, user["id"], payload.admin_notes, claim_id),
            )
            _log_audit(cur, user, f"profile_claim.{payload.decision}", "profile_claim", str(claim_id), metadata={"researcher_id": str(researcher_id) if researcher_id else None})
        conn.commit()
    return {"status": payload.decision, "researcher_id": str(researcher_id) if researcher_id else None}


@router.get("/corrections")
def list_corrections(user: dict[str, Any] = Depends(require_roles(*ALL_ADMIN_ROLES))) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM correction_requests ORDER BY created_at DESC;")
            return {"items": cur.fetchall()}


class CorrectionReviewBody(BaseModel):
    status: str = Field(..., pattern="^(under_review|approved_applied|rejected)$")
    resolution_notes: str


@router.post("/corrections/{correction_id}/review")
def review_correction(
    correction_id: UUID,
    payload: CorrectionReviewBody,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "verification_editor")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE correction_requests
                SET status = %s, reviewed_by = %s, reviewed_at = NOW(), resolution_notes = %s
                WHERE id = %s
                RETURNING *;
                """,
                (payload.status, user["id"], payload.resolution_notes, correction_id),
            )
            rec = cur.fetchone()
            if not rec:
                raise HTTPException(status_code=404, detail="Correction request not found.")
            _log_audit(cur, user, "correction.review", "correction_request", str(correction_id), after_state=rec)
        conn.commit()
    return {"correction": rec}


# ------------------------------------------------------------------------------
# Module 14: Research Group Management
# ------------------------------------------------------------------------------
class ResearchGroupCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=300)
    short_name: str | None = None
    institution_id: UUID
    unit_id: UUID | None = None
    lead_researcher_id: UUID | None = None
    primary_discipline_id: UUID | None = None
    description: str | None = None
    website_url: str | None = None
    focus_areas: list[str] = Field(default_factory=list)
    established_year: int | None = None


@router.post("/research-groups", status_code=201)
def create_research_group(
    payload: ResearchGroupCreate,
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin", "institution_manager", "content_editor")),
) -> dict[str, Any]:
    slug = f"{_slugify(payload.name)}-{uuid.uuid4().hex[:4]}"
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO research_groups (
                    slug, name, short_name, institution_id, unit_id,
                    lead_researcher_id, primary_discipline_id, description,
                    website_url, focus_areas, established_year, verification_status, visibility
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'verified', 'published')
                RETURNING *;
                """,
                (
                    slug,
                    payload.name.strip(),
                    payload.short_name,
                    payload.institution_id,
                    payload.unit_id,
                    payload.lead_researcher_id,
                    payload.primary_discipline_id,
                    payload.description,
                    payload.website_url,
                    payload.focus_areas,
                    payload.established_year,
                ),
            )
            rg = cur.fetchone()
            if payload.lead_researcher_id:
                cur.execute(
                    """
                    INSERT INTO research_group_members (research_group_id, researcher_id, role, is_active)
                    VALUES (%s, %s, 'Principal Investigator', TRUE) ON CONFLICT DO NOTHING;
                    """,
                    (rg["id"], payload.lead_researcher_id),
                )
            _log_audit(cur, user, "research_group.create", "research_group", str(rg["id"]), after_state=rg)
        conn.commit()
    return {"research_group": rg}


# ------------------------------------------------------------------------------
# Module 15: Data Quality Monitoring & Permitted Public Dataset Export
# ------------------------------------------------------------------------------
@router.get("/data-quality")
def get_data_quality_report(user: dict[str, Any] = Depends(require_roles(*ALL_ADMIN_ROLES))) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        integrity = run_integrity_and_staleness_checks(conn)
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    COUNT(*) FILTER (WHERE orcid IS NULL) AS missing_orcid,
                    COUNT(*) FILTER (WHERE biography IS NULL OR biography = '') AS missing_biography,
                    COUNT(*) FILTER (WHERE current_unit_id IS NULL) AS missing_department,
                    COUNT(*) FILTER (WHERE publication_count = 0) AS zero_publications
                FROM researchers
                WHERE merged_into_id IS NULL AND visibility = 'published';
                """
            )
            completeness = cur.fetchone()
    return {"integrity": integrity, "completeness": completeness}


@router.get("/export/researchers")
def export_permitted_researchers_csv(
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin")),
) -> Response:
    """
    Exports ONLY approved public researcher fields (strictly excluding private/internal fields).
    """
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.id, r.full_name, r.current_designation, i.official_name AS institution,
                       u.name AS department, d.name AS primary_discipline,
                       r.orcid, r.verification_status, r.publication_count, r.last_verified_at
                FROM researchers r
                LEFT JOIN institutions i ON i.id = r.current_institution_id
                LEFT JOIN organization_units u ON u.id = r.current_unit_id
                LEFT JOIN disciplines d ON d.id = r.primary_discipline_id
                WHERE r.visibility = 'published' AND r.merged_into_id IS NULL
                ORDER BY r.full_name ASC;
                """
            )
            rows = cur.fetchall()
            _log_audit(cur, user, "dataset.export_csv", "researcher", "published_set", metadata={"rows": len(rows)})
        conn.commit()

    buf = io.StringIO()
    fieldnames = [
        "id", "full_name", "current_designation", "institution", "department",
        "primary_discipline", "orcid", "verification_status", "publication_count", "last_verified_at",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for r in rows:
        writer.writerow({k: r.get(k) for k in fieldnames})

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="brd_published_researchers.csv"'},
    )


# ------------------------------------------------------------------------------
# Module 16, 17, 18: Audit Logs, User/RBAC Management & System Configuration
# ------------------------------------------------------------------------------
@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(60, ge=1, le=200),
    user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT %s;", (limit,))
            return {"items": cur.fetchall()}


@router.get("/users")
def list_users(user: dict[str, Any] = Depends(require_roles("super_admin"))) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, email, full_name, role, managed_institution_id,
                       mfa_enabled, is_active, last_login_at, created_at
                FROM users
                ORDER BY created_at ASC;
                """
            )
            return {"items": cur.fetchall()}


class AdminUserCreate(BaseModel):
    email: EmailStr
    full_name: str
    password: str = Field(..., min_length=8)
    role: str = Field(..., pattern="^(super_admin|data_admin|verification_editor|institution_manager|content_editor|researcher)$")
    managed_institution_id: UUID | None = None


@router.post("/users", status_code=201)
def create_user_account(
    payload: AdminUserCreate,
    user: dict[str, Any] = Depends(require_roles("super_admin")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (email, password_hash, full_name, role, managed_institution_id, is_active)
                VALUES (%s, %s, %s, %s::user_role, %s, TRUE)
                RETURNING id, email, full_name, role, mfa_enabled, is_active;
                """,
                (
                    payload.email.strip().lower(),
                    hash_password(payload.password),
                    payload.full_name.strip(),
                    payload.role,
                    payload.managed_institution_id,
                ),
            )
            created = cur.fetchone()
            _log_audit(cur, user, "user.create", "user", str(created["id"]), after_state=created)
        conn.commit()
    return {"user": created}


@router.get("/system-configs")
def list_system_configs(user: dict[str, Any] = Depends(require_roles("super_admin", "data_admin"))) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM system_configs ORDER BY category ASC, key ASC;")
            return {"items": cur.fetchall()}


class SystemConfigUpdate(BaseModel):
    value: dict[str, Any]
    description: str | None = None


@router.put("/system-configs/{config_key}")
def update_system_config(
    config_key: str,
    payload: SystemConfigUpdate,
    user: dict[str, Any] = Depends(require_roles("super_admin")),
) -> dict[str, Any]:
    with db_session(user["role"]) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO system_configs (key, value, description, updated_by, updated_at)
                VALUES (%s, %s::jsonb, %s, %s, NOW())
                ON CONFLICT (key) DO UPDATE SET
                    value = EXCLUDED.value,
                    description = COALESCE(EXCLUDED.description, system_configs.description),
                    updated_by = EXCLUDED.updated_by,
                    updated_at = NOW()
                RETURNING *;
                """,
                (config_key, json.dumps(payload.value), payload.description, user["id"]),
            )
            cfg = cur.fetchone()
            _log_audit(cur, user, "system_config.update", "system_config", config_key, after_state=cfg)
        conn.commit()
    return {"config": cfg}
