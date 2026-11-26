"""
Bulk File Importers (CSV, XLSX, JSON) & Candidate Staging / Approval Pipeline (Section 7, 10, 22).

- Parses CSV, Excel (.xlsx), and JSON bulk researcher datasets.
- Stages every collected/imported record into `candidate_records` linked to a `collection_jobs` run.
- Evaluates duplicate/identity resolution (`auto_match`, `possible_duplicate`, `new_candidate`).
- Provides administrative approval (`approve_candidate_record`) that publishes verified/approved
  profiles into `researchers` while preserving historical `researcher_appointments` (never overwriting
  prior affiliations when a researcher changes institutions).
"""
from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from openpyxl import load_workbook
from psycopg.rows import tuple_row

from processing.identity_resolution import evaluate_candidate_match
from processing.normalization import (
    classify_designation,
    extract_honorific,
    generate_name_variants,
    infer_disciplines_from_text,
    make_researcher_slug,
    normalize_orcid,
    normalize_person_name,
    redact_sensitive_pii_text,
    validate_public_institutional_email,
)

COLUMN_ALIASES = {
    "full_name": ["full_name", "name", "researcher_name", "faculty_name", "scientist_name"],
    "preferred_name": ["preferred_name", "display_name"],
    "designation": ["designation", "current_designation", "rank", "position", "role", "title"],
    "department": ["department", "unit", "division", "faculty", "school", "laboratory", "centre"],
    "institution": ["institution", "institution_name", "university", "organization"],
    "email": ["email", "institutional_email", "public_email", "official_email"],
    "orcid": ["orcid", "orcid_id"],
    "openalex_author_id": ["openalex_author_id", "openalex_id"],
    "scopus_author_id": ["scopus_author_id", "scopus_id"],
    "wos_researcher_id": ["wos_researcher_id", "researcher_id"],
    "google_scholar_url": ["google_scholar_url", "google_scholar", "scholar_url"],
    "institutional_profile_url": ["institutional_profile_url", "profile_url", "staff_url", "source_url"],
    "personal_website_url": ["personal_website_url", "website"],
    "research_interests": ["research_interests", "interests", "areas_of_interest"],
    "expertise_areas": ["expertise_areas", "expertise", "specialization"],
    "keywords": ["keywords", "tags"],
    "biography": ["biography", "bio", "summary"],
    "highest_degree": ["highest_degree", "phd", "degree", "qualification"],
    "degree_subject": ["degree_subject", "phd_subject", "subject"],
    "awarding_institution": ["awarding_institution", "phd_institution", "alma_mater"],
    "graduation_year": ["graduation_year", "phd_year", "degree_year"],
}


def _split_list_field(val: Any) -> list[str]:
    if not val:
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    s = str(val).strip()
    if not s:
        return []
    sep = ";" if ";" in s else ","
    return [p.strip() for p in s.split(sep) if p.strip()]


def normalize_raw_row(raw: dict[str, Any]) -> dict[str, Any]:
    lower_map = {str(k).strip().lower().replace(" ", "_"): v for k, v in raw.items() if k is not None}
    out: dict[str, Any] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in lower_map and lower_map[alias] not in (None, ""):
                out[canonical] = lower_map[alias]
                break

    out["research_interests"] = _split_list_field(out.get("research_interests"))
    out["expertise_areas"] = _split_list_field(out.get("expertise_areas"))
    out["keywords"] = _split_list_field(out.get("keywords"))
    if out.get("biography"):
        out["biography"] = redact_sensitive_pii_text(str(out["biography"]))
    if out.get("email"):
        out["email"] = validate_public_institutional_email(str(out["email"]))
    if out.get("orcid"):
        out["orcid"] = normalize_orcid(str(out["orcid"]))
    return out


def parse_bulk_file_bytes(filename: str, content: bytes) -> list[dict[str, Any]]:
    low = filename.lower()
    if low.endswith(".json"):
        data = json.loads(content.decode("utf-8"))
        rows = data if isinstance(data, list) else data.get("researchers") or data.get("records") or data.get("items") or []
        return [normalize_raw_row(r) for r in rows if isinstance(r, dict)]

    if low.endswith(".xlsx"):
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        all_rows = list(ws.iter_rows(values_only=True))
        if not all_rows:
            return []
        headers = [str(h or f"col_{i}").strip() for i, h in enumerate(all_rows[0])]
        parsed: list[dict[str, Any]] = []
        for r in all_rows[1:]:
            if not any(r):
                continue
            row_dict = {headers[i]: r[i] for i in range(min(len(headers), len(r)))}
            parsed.append(normalize_raw_row(row_dict))
        return parsed

    # Default CSV / TSV
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    return [normalize_raw_row(r) for r in reader]


def stage_candidates_batch(
    conn: Any,
    raw_records: list[dict[str, Any]],
    job_type: str = "bulk_import",
    institution_id: str | None = None,
    source_id: str | None = None,
    source_name: str = "Administrative Import",
    source_url: str | None = None,
    triggered_by: str | None = None,
    trigger_mode: str = "manual",
) -> dict[str, Any]:
    """
    Stages incoming records into `candidate_records` inside a tracked `collection_jobs` run.
    Does NOT auto-publish records; separates non-research administrative staff automatically.
    """
    now = datetime.now(timezone.utc)
    with conn.cursor(row_factory=tuple_row) as cur:
        cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")

        # Load active researchers for identity resolution
        cur.execute(
            """
            SELECT r.id, r.full_name, r.normalized_name, r.name_variants,
                   r.current_institution_id, r.current_designation,
                   r.orcid, r.openalex_author_id, r.scopus_author_id,
                   r.public_institutional_email, r.institutional_profile_url,
                   r.research_interests,
                   COALESCE(
                       ARRAY(
                           SELECT p.doi FROM researcher_publications rp
                           JOIN publications p ON p.id = rp.publication_id
                           WHERE rp.researcher_id = r.id AND p.doi IS NOT NULL
                       ),
                       '{}'
                   ) AS known_dois
            FROM researchers r
            WHERE r.merged_into_id IS NULL;
            """
        )
        cols = [d[0] for d in cur.description]
        existing_researchers = [dict(zip(cols, row)) for row in cur.fetchall()]

        # Load institution name map for resolving text institution names when institution_id omitted
        cur.execute("SELECT id, official_name, short_name FROM institutions;")
        inst_rows = cur.fetchall()
        inst_by_name: dict[str, str] = {}
        for iid, oname, sname in inst_rows:
            inst_by_name[oname.lower()] = str(iid)
            if sname:
                inst_by_name[sname.lower()] = str(iid)

        cur.execute(
            """
            INSERT INTO collection_jobs (
                source_id, institution_id, job_type, trigger_mode,
                triggered_by, status, started_at, records_fetched
            )
            VALUES (%s, %s, %s, %s, %s, 'running', %s, %s)
            RETURNING id;
            """,
            (source_id, institution_id, job_type, trigger_mode, triggered_by, now, len(raw_records)),
        )
        job_id = str(cur.fetchone()[0])

        candidates_created = 0
        auto_matched = 0
        possible_duplicates = 0
        skipped_non_researchers = 0
        errors: list[str] = []
        created_candidate_ids: list[str] = []

        for idx, item in enumerate(raw_records):
            try:
                name = str(item.get("full_name") or "").strip()
                if not name:
                    continue

                desig = str(item.get("designation") or "Researcher").strip()
                is_res, cat_slug = classify_designation(desig)

                row_inst_id = institution_id or item.get("institution_id")
                if not row_inst_id and item.get("institution"):
                    row_inst_id = inst_by_name.get(str(item["institution"]).strip().lower())

                norm_name = normalize_person_name(name)
                orcid = normalize_orcid(item.get("orcid"))
                email = validate_public_institutional_email(item.get("email"))

                match_eval = evaluate_candidate_match(
                    {
                        "full_name": name,
                        "orcid": orcid,
                        "openalex_author_id": item.get("openalex_author_id"),
                        "scopus_author_id": item.get("scopus_author_id"),
                        "email": email,
                        "institutional_profile_url": item.get("institutional_profile_url"),
                        "institution_id": row_inst_id,
                        "designation": desig,
                        "research_interests": item.get("research_interests") or [],
                        "publication_dois": item.get("publication_dois") or [],
                    },
                    existing_researchers,
                )

                outcome = match_eval["outcome"]
                matched_id = match_eval["matched_researcher_id"]
                change_type = "new_researcher"
                if matched_id:
                    if match_eval["conflicting_fields"].get("institution_id"):
                        change_type = "affiliation_change"
                    elif match_eval["conflicting_fields"].get("designation"):
                        change_type = "designation_change"
                    else:
                        change_type = "enrichment_update"

                if not is_res:
                    review_status = "non_research_excluded"
                    skipped_non_researchers += 1
                else:
                    review_status = "pending_review"
                    candidates_created += 1
                    if outcome == "auto_match":
                        auto_matched += 1
                    elif outcome == "possible_duplicate":
                        possible_duplicates += 1

                identifiers_json = {
                    k: item.get(k)
                    for k in ("orcid", "openalex_author_id", "scopus_author_id", "wos_researcher_id", "google_scholar_url")
                    if item.get(k)
                }

                cur.execute(
                    """
                    INSERT INTO candidate_records (
                        job_id, source_id, institution_id, extracted_name, normalized_name,
                        extracted_designation, inferred_category_slug, is_classified_researcher,
                        extracted_department, extracted_email, extracted_orcid,
                        extracted_identifiers, extracted_payload, source_url, source_name,
                        change_type, matched_researcher_id, match_outcome, match_score,
                        match_signals, conflicting_fields, review_status
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s::jsonb, %s::jsonb, %s, %s,
                        %s, %s, %s::match_outcome, %s,
                        %s::jsonb, %s::jsonb, %s
                    )
                    RETURNING id;
                    """,
                    (
                        job_id,
                        source_id,
                        row_inst_id,
                        name,
                        norm_name,
                        desig,
                        cat_slug,
                        is_res,
                        item.get("department"),
                        email,
                        orcid,
                        json.dumps(identifiers_json),
                        json.dumps(item, default=str),
                        item.get("institutional_profile_url") or source_url,
                        source_name,
                        change_type,
                        matched_id,
                        outcome,
                        match_eval["score"],
                        json.dumps(match_eval["signals"]),
                        json.dumps(match_eval["conflicting_fields"]),
                        review_status,
                    ),
                )
                cid = str(cur.fetchone()[0])
                if is_res:
                    created_candidate_ids.append(cid)
            except Exception as row_exc:
                errors.append(f"Row {idx + 1}: {row_exc}")

        status = "completed_with_warnings" if errors else "completed"
        summary = {
            "source_name": source_name,
            "candidates_created": candidates_created,
            "auto_matched": auto_matched,
            "possible_duplicates": possible_duplicates,
            "non_research_excluded": skipped_non_researchers,
        }
        cur.execute(
            """
            UPDATE collection_jobs
            SET status = %s,
                completed_at = NOW(),
                candidates_created = %s,
                auto_matched_count = %s,
                possible_duplicates_count = %s,
                skipped_non_researcher_count = %s,
                errors_count = %s,
                summary = %s::jsonb,
                error_logs = %s::jsonb
            WHERE id = %s;
            """,
            (
                status,
                candidates_created,
                auto_matched,
                possible_duplicates,
                skipped_non_researchers,
                len(errors),
                json.dumps(summary),
                json.dumps(errors),
                job_id,
            ),
        )

    conn.commit()
    return {
        "job_id": job_id,
        "status": status,
        "records_fetched": len(raw_records),
        "candidates_created": candidates_created,
        "auto_matched_count": auto_matched,
        "possible_duplicates_count": possible_duplicates,
        "skipped_non_researcher_count": skipped_non_researchers,
        "candidate_ids": created_candidate_ids,
        "errors": errors,
    }


def approve_candidate_record(
    conn: Any,
    candidate_id: str,
    reviewer_user_id: str | None = None,
    reviewer_name: str = "Administrator",
    verification_outcome: str = "partially_verified",
    verification_method: str = "official_staff_directory",
    review_notes: str | None = None,
    publish_immediately: bool = True,
) -> dict[str, Any]:
    """
    Approves a staged `candidate_records` entry:
    - If `matched_researcher_id` exists (and admin approves updating/merging), updates
      current affiliation while preserving ALL prior `researcher_appointments` (`is_current=FALSE`).
    - Otherwise creates a new persistent UUID `researchers` profile, appointment, qualifications,
      inferred disciplines, verification evidence record, and audit log!
    """
    now = datetime.now(timezone.utc)
    with conn.cursor(row_factory=tuple_row) as cur:
        cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")
        cur.execute(
            """
            SELECT id, institution_id, unit_id, extracted_name, normalized_name,
                   extracted_designation, inferred_category_slug, extracted_department,
                   extracted_email, extracted_orcid, extracted_identifiers,
                   extracted_payload, source_url, source_name, matched_researcher_id,
                   match_outcome, review_status
            FROM candidate_records
            WHERE id = %s;
            """,
            (candidate_id,),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError("Candidate record not found.")

        cols = [d[0] for d in cur.description]
        cand = dict(zip(cols, row))
        payload = cand["extracted_payload"] or {}
        inst_id = cand["institution_id"]
        unit_id = cand["unit_id"]

        # Resolve or create department unit if extracted_department provided under inst_id
        dept_name = (cand["extracted_department"] or payload.get("department") or "").strip()
        if inst_id and dept_name and not unit_id:
            cur.execute(
                """
                SELECT id FROM organization_units
                WHERE institution_id = %s AND LOWER(name) = LOWER(%s) LIMIT 1;
                """,
                (inst_id, dept_name),
            )
            u_row = cur.fetchone()
            if u_row:
                unit_id = u_row[0]
            else:
                cur.execute(
                    """
                    INSERT INTO organization_units (institution_id, unit_type, name, verification_status)
                    VALUES (%s, 'department', %s, %s::verification_status)
                    ON CONFLICT (institution_id, unit_type, name) DO UPDATE SET is_active = TRUE
                    RETURNING id;
                    """,
                    (inst_id, dept_name, verification_outcome),
                )
                unit_id = cur.fetchone()[0]

        inst_name_raw = payload.get("institution") or "Affiliated Institution"
        inst_city = None
        inst_division = None
        if inst_id:
            cur.execute("SELECT official_name, city, division FROM institutions WHERE id = %s;", (inst_id,))
            ir = cur.fetchone()
            if ir:
                inst_name_raw, inst_city, inst_division = ir

        # Load taxonomy for automatic discipline inference
        cur.execute("SELECT id, name, level, keywords, alternative_names FROM disciplines WHERE is_active = TRUE;")
        dcols = [d[0] for d in cur.description]
        taxonomy = [dict(zip(dcols, r)) for r in cur.fetchall()]
        inferred_discs = infer_disciplines_from_text(
            [
                dept_name,
                cand["extracted_designation"] or "",
                " ".join(payload.get("research_interests") or []),
                " ".join(payload.get("expertise_areas") or []),
                " ".join(payload.get("keywords") or []),
                payload.get("biography") or "",
            ],
            taxonomy,
        )
        primary_disc_id = inferred_discs[0][0] if inferred_discs else None

        visibility = "published" if publish_immediately else "pending_approval"
        researcher_id = cand["matched_researcher_id"]

        if researcher_id:
            # Check if institution changed -> archive old current appointment (NEVER overwrite!)
            cur.execute(
                "SELECT current_institution_id, current_designation FROM researchers WHERE id = %s;",
                (researcher_id,),
            )
            prev_inst_id, prev_desig = cur.fetchone()
            if inst_id and prev_inst_id and str(inst_id) != str(prev_inst_id):
                cur.execute(
                    """
                    UPDATE researcher_appointments
                    SET is_current = FALSE,
                        end_year = COALESCE(end_year, EXTRACT(YEAR FROM NOW())::INT)
                    WHERE researcher_id = %s AND is_current = TRUE;
                    """,
                    (researcher_id,),
                )
                cur.execute(
                    """
                    INSERT INTO researcher_appointments (
                        researcher_id, institution_id, institution_name_raw, unit_id,
                        unit_name_raw, designation, category_slug, is_current, is_primary,
                        start_year, verification_status, evidence_url, source_provider
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE, TRUE, EXTRACT(YEAR FROM NOW())::INT, %s::verification_status, %s, %s);
                    """,
                    (
                        researcher_id,
                        inst_id,
                        inst_name_raw,
                        unit_id,
                        dept_name or None,
                        cand["extracted_designation"] or prev_desig or "Researcher",
                        cand["inferred_category_slug"],
                        verification_outcome,
                        cand["source_url"],
                        cand["source_name"],
                    ),
                )

            cur.execute(
                """
                UPDATE researchers
                SET current_institution_id = COALESCE(%s, current_institution_id),
                    current_unit_id = COALESCE(%s, current_unit_id),
                    current_designation = COALESCE(%s, current_designation),
                    primary_category_slug = COALESCE(%s, primary_category_slug),
                    primary_discipline_id = COALESCE(primary_discipline_id, %s),
                    orcid = COALESCE(orcid, %s),
                    public_institutional_email = COALESCE(public_institutional_email, %s),
                    verification_status = %s::verification_status,
                    affiliation_verified = (%s = 'verified'),
                    visibility = %s::record_visibility,
                    last_verified_at = CASE WHEN %s IN ('verified', 'partially_verified') THEN %s ELSE last_verified_at END,
                    last_checked_at = %s
                WHERE id = %s;
                """,
                (
                    inst_id,
                    unit_id,
                    cand["extracted_designation"],
                    cand["inferred_category_slug"],
                    primary_disc_id,
                    cand["extracted_orcid"],
                    cand["extracted_email"],
                    verification_outcome,
                    verification_outcome,
                    visibility,
                    verification_outcome,
                    now,
                    now,
                    researcher_id,
                ),
            )
            rev_status = "merged_into_existing"
        else:
            new_uuid = uuid.uuid4()
            honorific, _ = extract_honorific(cand["extracted_name"])
            slug = make_researcher_slug(cand["extracted_name"], str(new_uuid))
            variants = sorted({*generate_name_variants(cand["extracted_name"]), *(payload.get("name_variants") or [])})
            ident = cand["extracted_identifiers"] or {}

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
                    visibility, last_verified_at, last_checked_at, provenance_summary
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
                    %s::record_visibility, %s, %s, %s::jsonb
                )
                RETURNING id;
                """,
                (
                    new_uuid,
                    slug,
                    cand["extracted_name"],
                    payload.get("preferred_name"),
                    variants,
                    cand["normalized_name"],
                    honorific,
                    redact_sensitive_pii_text(payload.get("biography")),
                    inst_id,
                    unit_id,
                    cand["extracted_designation"] or "Researcher",
                    cand["inferred_category_slug"] or "other-research-personnel",
                    primary_disc_id,
                    payload.get("research_interests") or [],
                    payload.get("expertise_areas") or [],
                    payload.get("keywords") or [],
                    cand["extracted_orcid"],
                    ident.get("openalex_author_id"),
                    ident.get("scopus_author_id"),
                    ident.get("wos_researcher_id"),
                    ident.get("google_scholar_url"),
                    cand["source_url"] if cand["source_url"] and "orcid.org" not in cand["source_url"] else payload.get("institutional_profile_url"),
                    payload.get("personal_website_url"),
                    cand["extracted_email"],
                    inst_city,
                    inst_division,
                    verification_outcome,
                    bool(cand["extracted_orcid"] or verification_outcome == "verified"),
                    verification_outcome == "verified",
                    visibility,
                    now if verification_outcome in ("verified", "partially_verified") else None,
                    now,
                    json.dumps({"initial_source": cand["source_name"], "source_url": cand["source_url"]}),
                ),
            )
            researcher_id = cur.fetchone()[0]
            rev_status = "approved_published"

            # Insert current appointment + any historical employments from payload (e.g. ORCID)
            employments = payload.get("employments") or []
            if employments:
                for idx_e, emp in enumerate(employments):
                    emp_inst_id = inst_id if idx_e == 0 and emp.get("is_current") else None
                    _, emp_cat = classify_designation(emp.get("designation"))
                    cur.execute(
                        """
                        INSERT INTO researcher_appointments (
                            researcher_id, institution_id, institution_name_raw, unit_id,
                            unit_name_raw, designation, category_slug, is_current, is_primary,
                            start_year, end_year, verification_status, evidence_url, source_provider
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::verification_status, %s, %s);
                        """,
                        (
                            researcher_id,
                            emp_inst_id,
                            emp.get("institution_name") or inst_name_raw,
                            unit_id if emp_inst_id else None,
                            emp.get("department") or (dept_name if emp_inst_id else None),
                            emp.get("designation") or cand["extracted_designation"] or "Researcher",
                            emp_cat or cand["inferred_category_slug"],
                            bool(emp.get("is_current", False)),
                            idx_e == 0,
                            emp.get("start_year"),
                            emp.get("end_year"),
                            verification_outcome if idx_e == 0 else "partially_verified",
                            cand["source_url"],
                            cand["source_name"],
                        ),
                    )
            else:
                cur.execute(
                    """
                    INSERT INTO researcher_appointments (
                        researcher_id, institution_id, institution_name_raw, unit_id,
                        unit_name_raw, designation, category_slug, is_current, is_primary,
                        verification_status, evidence_url, source_provider
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE, TRUE, %s::verification_status, %s, %s);
                    """,
                    (
                        researcher_id,
                        inst_id,
                        inst_name_raw,
                        unit_id,
                        dept_name or None,
                        cand["extracted_designation"] or "Researcher",
                        cand["inferred_category_slug"],
                        verification_outcome,
                        cand["source_url"],
                        cand["source_name"],
                    ),
                )

            # Insert academic qualifications if present
            educations = payload.get("educations") or []
            if educations:
                for edu in educations:
                    cur.execute(
                        """
                        INSERT INTO researcher_qualifications (
                            researcher_id, degree_level, degree_title, subject,
                            awarding_institution, awarding_country, start_year,
                            graduation_year, verification_status, source_url
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::verification_status, %s);
                        """,
                        (
                            researcher_id,
                            edu.get("degree_level") or "Other",
                            edu.get("degree_title") or "Degree",
                            edu.get("subject"),
                            edu.get("awarding_institution") or "Not specified",
                            edu.get("awarding_country"),
                            edu.get("start_year"),
                            edu.get("graduation_year"),
                            "partially_verified" if cand["extracted_orcid"] else "unverified",
                            cand["source_url"],
                        ),
                    )
            elif payload.get("highest_degree") and payload.get("awarding_institution"):
                grad_y = payload.get("graduation_year")
                cur.execute(
                    """
                    INSERT INTO researcher_qualifications (
                        researcher_id, degree_level, degree_title, subject,
                        awarding_institution, graduation_year, verification_status, source_url
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s::verification_status, %s);
                    """,
                    (
                        researcher_id,
                        "PhD" if "phd" in str(payload["highest_degree"]).lower() else "Other",
                        str(payload["highest_degree"]),
                        payload.get("degree_subject"),
                        str(payload["awarding_institution"]),
                        int(grad_y) if grad_y and str(grad_y).isdigit() else None,
                        verification_outcome,
                        cand["source_url"],
                    ),
                )

        # Link inferred disciplines
        for idx_d, (disc_id, conf) in enumerate(inferred_discs):
            cur.execute(
                """
                INSERT INTO researcher_disciplines (researcher_id, discipline_id, is_primary, confidence, assigned_source)
                VALUES (%s, %s, %s, %s, 'taxonomy_classifier')
                ON CONFLICT (researcher_id, discipline_id) DO NOTHING;
                """,
                (researcher_id, disc_id, idx_d == 0, conf),
            )

        # Record transparent verification evidence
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
                'pending_review', %s::verification_status, %s,
                %s, %s::jsonb, %s,
                %s, %s, %s
            );
            """,
            (
                researcher_id,
                verification_outcome,
                cand["source_url"],
                cand["source_name"] or "Candidate Review",
                json.dumps(
                    {
                        "observed_name": cand["extracted_name"],
                        "observed_designation": cand["extracted_designation"],
                        "observed_department": dept_name,
                        "orcid": cand["extracted_orcid"],
                    }
                ),
                verification_method,
                reviewer_user_id,
                reviewer_name,
                review_notes or "Approved from candidate staging queue.",
            ),
        )

        # Mark candidate reviewed
        cur.execute(
            """
            UPDATE candidate_records
            SET review_status = %s,
                reviewed_by = %s,
                reviewed_at = %s,
                review_notes = %s,
                published_researcher_id = %s
            WHERE id = %s;
            """,
            (rev_status, reviewer_user_id, now, review_notes, researcher_id, candidate_id),
        )

        cur.execute(
            """
            INSERT INTO audit_logs (actor_user_id, action, entity_type, entity_id, after_state, metadata)
            VALUES (%s, 'candidate.approve', 'researcher', %s, %s::jsonb, %s::jsonb);
            """,
            (
                reviewer_user_id,
                str(researcher_id),
                json.dumps({"verification_status": verification_outcome, "visibility": visibility}),
                json.dumps({"candidate_id": candidate_id}),
            ),
        )

    conn.commit()
    return {"researcher_id": str(researcher_id), "review_status": rev_status, "verification_status": verification_outcome}
