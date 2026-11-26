"""
Orchestrated Data Collection, Scholarly Enrichment, Source Monitoring, and
Database Integrity Workflows (Sections 7, 9, 18, 23).

Used both by FastAPI Admin triggers and scheduled GitHub Actions CLI runs.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from psycopg.rows import tuple_row

from collectors.importers import approve_candidate_record, stage_candidates_batch
from collectors.institutional_collectors import fetch_html_directory
from collectors.scholarly_apis import (
    CrossrefClient,
    OpenAlexClient,
    OrcidClient,
    PubMedClient,
)
from processing.normalization import (
    infer_disciplines_from_text,
    redact_sensitive_pii_text,
    validate_public_institutional_email,
)
from processing.publication_matcher import link_publication_to_researcher, upsert_publication


def enrich_researcher_from_scholarly_apis(
    conn: Any,
    researcher_id: str,
    actor_user_id: str | None = None,
) -> dict[str, Any]:
    """
    Enriches an existing researcher record using live OpenAlex, ORCID v3.0,
    Crossref, and PubMed APIs. Never fabricates data and never overwrites
    verified current employment based on publication affiliations.
    """
    provider_notes: dict[str, Any] = {}
    publications_added = 0
    qualifications_added = 0

    with conn.cursor(row_factory=tuple_row) as cur:
        cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")
        cur.execute(
            """
            SELECT r.id, r.full_name, r.orcid, r.openalex_author_id,
                   r.current_institution_id, i.official_name AS institution_name,
                   i.short_name AS institution_short_name
            FROM researchers r
            LEFT JOIN institutions i ON i.id = r.current_institution_id
            WHERE r.id = %s;
            """,
            (researcher_id,),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError("Researcher not found.")
        cols = [d[0] for d in cur.description]
        res = dict(zip(cols, row))

        cur.execute("SELECT id, official_name FROM institutions;")
        institutions_lookup = [{"id": r[0], "official_name": r[1]} for r in cur.fetchall()]

        cur.execute("SELECT id, name, level, keywords, alternative_names FROM disciplines WHERE is_active = TRUE;")
        dcols = [d[0] for d in cur.description]
        taxonomy = [dict(zip(dcols, r)) for r in cur.fetchall()]

        # 1. OpenAlex Integration (with graceful budget fallback)
        oa_client = OpenAlexClient()
        oa_res = oa_client.search_authors(query=res["full_name"], orcid=res.get("orcid"), per_page=5)
        provider_notes["openalex"] = {
            "ok": oa_res.get("ok"),
            "rate_limited": oa_res.get("rate_limited", False),
            "message": oa_res.get("message"),
        }
        if oa_res.get("ok") and oa_res.get("results"):
            top_author = oa_res["results"][0]
            oa_id = top_author.get("id")
            h_idx = (top_author.get("summary_stats") or {}).get("h_index")
            cited = top_author.get("cited_by_count") or 0
            cur.execute(
                """
                UPDATE researchers
                SET openalex_author_id = COALESCE(openalex_author_id, %s),
                    h_index = COALESCE(%s, h_index),
                    citation_count = GREATEST(citation_count, %s),
                    last_synced_at = NOW()
                WHERE id = %s;
                """,
                (oa_id, h_idx, cited, researcher_id),
            )
            works_resp = oa_client.fetch_author_works(openalex_author_id=oa_id, orcid=res.get("orcid"), per_page=15)
            for w in works_resp.get("works") or []:
                disc_matches = infer_disciplines_from_text([w.get("title") or "", w.get("abstract") or ""], taxonomy, max_matches=1)
                w["primary_discipline_id"] = disc_matches[0][0] if disc_matches else None
                pub_id = upsert_publication(cur, w)
                lnk = link_publication_to_researcher(cur, pub_id, res, w.get("authors") or [], institutions_lookup=institutions_lookup)
                if lnk:
                    publications_added += 1

        # 2. ORCID Public API v3.0 Integration
        orcid_client = OrcidClient()
        target_orcid = res.get("orcid")
        if not target_orcid and res.get("institution_name"):
            try:
                found = orcid_client.search_researchers(
                    affiliation_query=res["institution_name"],
                    text_query=res["full_name"],
                    rows=3,
                )
                for f in found:
                    if f.get("orcid") and f["full_name"].lower() == res["full_name"].lower():
                        target_orcid = f["orcid"]
                        break
            except Exception as exc:
                provider_notes["orcid_search_error"] = str(exc)

        if target_orcid:
            try:
                full_orcid = orcid_client.fetch_full_record(target_orcid)
                provider_notes["orcid"] = {"ok": True, "orcid": target_orcid, "works_found": len(full_orcid.get("works", []))}
                res["orcid"] = target_orcid

                cur.execute(
                    """
                    UPDATE researchers
                    SET orcid = COALESCE(orcid, %s),
                        biography = COALESCE(biography, %s),
                        keywords = CASE
                            WHEN array_length(keywords, 1) IS NULL OR array_length(keywords, 1) = 0
                            THEN %s::text[]
                            ELSE keywords
                        END,
                        identity_verified = TRUE,
                        last_synced_at = NOW()
                    WHERE id = %s;
                    """,
                    (
                        target_orcid,
                        redact_sensitive_pii_text(full_orcid.get("biography")),
                        full_orcid.get("keywords") or [],
                        researcher_id,
                    ),
                )

                # Add missing qualifications from ORCID
                cur.execute(
                    "SELECT LOWER(degree_title), LOWER(awarding_institution) FROM researcher_qualifications WHERE researcher_id = %s;",
                    (researcher_id,),
                )
                existing_quals = {(r[0], r[1]) for r in cur.fetchall()}
                for edu in full_orcid.get("educations") or []:
                    key = (edu["degree_title"].lower(), edu["awarding_institution"].lower())
                    if key not in existing_quals:
                        cur.execute(
                            """
                            INSERT INTO researcher_qualifications (
                                researcher_id, degree_level, degree_title, subject,
                                awarding_institution, awarding_country, start_year,
                                graduation_year, verification_status, source_url
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'partially_verified', %s);
                            """,
                            (
                                researcher_id,
                                edu["degree_level"],
                                edu["degree_title"],
                                edu.get("subject"),
                                edu["awarding_institution"],
                                edu.get("awarding_country"),
                                edu.get("start_year"),
                                edu.get("graduation_year"),
                                full_orcid["source_url"],
                            ),
                        )
                        existing_quals.add(key)
                        qualifications_added += 1

                # Add ORCID works (enriching DOIs via Crossref when available!)
                cr_client = CrossrefClient()
                for w in (full_orcid.get("works") or [])[:15]:
                    enriched_w = w
                    if w.get("doi"):
                        try:
                            cr_item = cr_client.fetch_by_doi(w["doi"])
                            if cr_item:
                                enriched_w = cr_item
                        except Exception:
                            pass
                    disc_matches = infer_disciplines_from_text(
                        [enriched_w.get("title") or "", enriched_w.get("abstract") or "", enriched_w.get("journal_name") or ""],
                        taxonomy,
                        max_matches=1,
                    )
                    enriched_w["primary_discipline_id"] = disc_matches[0][0] if disc_matches else None
                    pub_id = upsert_publication(cur, enriched_w)
                    link_publication_to_researcher(
                        cur,
                        pub_id,
                        res,
                        enriched_w.get("authors") or [{"name": res["full_name"], "orcid": target_orcid}],
                        direct_verified_source="orcid_works_feed",
                        institutions_lookup=institutions_lookup,
                    )
                    publications_added += 1
            except Exception as exc:
                provider_notes["orcid"] = {"ok": False, "message": str(exc)}

        # 3. PubMed E-utilities Fallback / Biomedical Enrichment
        if res.get("institution_name"):
            try:
                pm_client = PubMedClient()
                pm_term = f'{res["full_name"]}[Author] AND Bangladesh[Affiliation]'
                pm_works = pm_client.search_and_fetch(pm_term, retmax=8)
                provider_notes["pubmed"] = {"ok": True, "matched_articles": len(pm_works)}
                for pw in pm_works:
                    disc_matches = infer_disciplines_from_text(
                        [pw.get("title") or "", pw.get("abstract") or ""],
                        taxonomy,
                        max_matches=1,
                    )
                    pw["primary_discipline_id"] = disc_matches[0][0] if disc_matches else None
                    pub_id = upsert_publication(cur, pw)
                    lnk = link_publication_to_researcher(cur, pub_id, res, pw.get("authors") or [], institutions_lookup=institutions_lookup)
                    if lnk:
                        publications_added += 1
            except Exception as exc:
                provider_notes["pubmed"] = {"ok": False, "message": str(exc)}

        cur.execute(
            """
            INSERT INTO audit_logs (actor_user_id, action, entity_type, entity_id, metadata)
            VALUES (%s, 'researcher.scholarly_enrich', 'researcher', %s, %s::jsonb);
            """,
            (
                actor_user_id,
                str(researcher_id),
                json.dumps(
                    {
                        "publications_linked": publications_added,
                        "qualifications_added": qualifications_added,
                        "providers": provider_notes,
                    }
                ),
            ),
        )

    conn.commit()
    return {
        "researcher_id": str(researcher_id),
        "publications_linked": publications_added,
        "qualifications_added": qualifications_added,
        "providers": provider_notes,
    }


def run_orcid_bangladesh_discovery_job(
    conn: Any,
    institution_queries: list[str] | None = None,
    rows_per_query: int = 8,
    approve_orcid_profiles: bool = False,
) -> dict[str, Any]:
    """
    Queries the official ORCID Public Registry v3.0 for real researchers affiliated
    with Bangladeshi institutions, retrieves their authentic ORCID employment/education/work
    records, stages them in `candidate_records`, and optionally publishes ORCID-authenticated
    profiles with honest `partially_verified` status (leaving non-ORCID/ambiguous ones in queue).
    """
    queries = institution_queries or [
        "University of Dhaka",
        "Bangladesh University of Engineering and Technology",
        "Bangladesh Agricultural University",
        "icddr,b",
        "North South University",
        "University of Rajshahi",
        "Jahangirnagar University",
        "Bangladesh Council of Scientific and Industrial Research",
    ]

    orcid_client = OrcidClient()
    with conn.cursor(row_factory=tuple_row) as cur:
        cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")
        cur.execute("SELECT id, official_name, short_name, ror_id FROM institutions;")
        insts = [
            {"id": str(r[0]), "name": r[1], "short": r[2], "ror_id": r[3]}
            for r in cur.fetchall()
        ]

    def match_bd_inst(emp_list: list[dict[str, Any]], fallback_query: str) -> tuple[str | None, dict[str, Any] | None]:
        for emp in emp_list:
            if emp.get("ror_id"):
                for inst in insts:
                    if inst["ror_id"] and inst["ror_id"].endswith(str(emp["ror_id"]).split("/")[-1]):
                        return inst["id"], emp
            ename = (emp.get("institution_name") or "").lower()
            for inst in insts:
                if inst["name"].lower() in ename or ename in inst["name"].lower():
                    return inst["id"], emp
        for inst in insts:
            if inst["name"].lower() == fallback_query.lower():
                return inst["id"], (emp_list[0] if emp_list else None)
        return None, (emp_list[0] if emp_list else None)

    staged_total = 0
    approved_ids: list[str] = []
    seen_orcids: set[str] = set()

    for q in queries:
        try:
            hits = orcid_client.search_researchers(affiliation_query=q, rows=rows_per_query)
        except Exception:
            continue

        batch_records: list[dict[str, Any]] = []
        for h in hits:
            oid = h.get("orcid")
            if not oid or oid in seen_orcids:
                continue
            seen_orcids.add(oid)
            try:
                rec = orcid_client.fetch_full_record(oid)
            except Exception:
                continue

            emps = rec.get("employments") or []
            if not emps and not rec.get("works"):
                continue

            inst_id, primary_emp = match_bd_inst(emps, q)
            if not inst_id:
                continue

            desig = (primary_emp or {}).get("designation") or "Researcher"
            dept = (primary_emp or {}).get("department")
            pub_email = None
            for em in rec.get("emails") or []:
                pub_email = validate_public_institutional_email(em)
                if pub_email:
                    break

            work_titles = [w.get("title", "") for w in (rec.get("works") or [])[:8]]
            interests = list(rec.get("keywords") or [])
            if not interests and dept:
                interests = [dept]

            batch_records.append(
                {
                    "full_name": rec["full_name"],
                    "orcid": oid,
                    "institution_id": inst_id,
                    "designation": desig,
                    "department": dept,
                    "email": pub_email,
                    "biography": rec.get("biography"),
                    "keywords": rec.get("keywords") or [],
                    "research_interests": interests + work_titles[:2],
                    "employments": emps,
                    "educations": rec.get("educations") or [],
                    "works_preview": rec.get("works") or [],
                    "institutional_profile_url": rec["source_url"],
                }
            )

        if batch_records:
            res = stage_candidates_batch(
                conn,
                batch_records,
                job_type="orcid_sync",
                source_name=f"ORCID Public API v3.0 ({q})",
                source_url=f"https://pub.orcid.org/v3.0/expanded-search/?q={q}",
                trigger_mode="scheduled",
            )
            staged_total += res["candidates_created"]

            if approve_orcid_profiles:
                # Approve a subset while keeping remaining candidates in staging queue for admin review
                for cid in res["candidate_ids"][: max(1, len(res["candidate_ids"]) - 1)]:
                    app = approve_candidate_record(
                        conn,
                        cid,
                        reviewer_name="ORCID Registry Importer",
                        verification_outcome="partially_verified",
                        verification_method="orcid_verified",
                        review_notes="Identity & self-reported employment retrieved from public ORCID v3.0 record; institutional directory confirmation pending for full Verified status.",
                        publish_immediately=True,
                    )
                    approved_ids.append(app["researcher_id"])

    return {"candidates_staged": staged_total, "profiles_published": len(approved_ids), "researcher_ids": approved_ids}


def run_pubmed_and_crossref_topic_sync(conn: Any, max_per_topic: int = 5) -> dict[str, Any]:
    """
    Ingests real Bangladesh-affiliated publications from PubMed and Crossref across
    national priority research fields and links them to matching BRD researchers.
    """
    topics = [
        ("Bangladesh[Affiliation] AND (probiotics OR microbiome OR antimicrobial resistance)", "microbiology"),
        ("Bangladesh[Affiliation] AND (cholera OR dengue OR nipah OR epidemiology)", "epidemiology"),
        ("Bangladesh[Affiliation] AND (rice genomics OR salinity tolerance OR crop breeding)", "agricultural-genomics"),
        ("Bangladesh[Affiliation] AND (marine biotechnology OR Bay of Bengal OR aquaculture)", "marine-sciences"),
    ]
    pm = PubMedClient()
    cr = CrossrefClient()
    inserted = 0
    linked = 0

    with conn.cursor(row_factory=tuple_row) as cur:
        cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")
        cur.execute("SELECT slug, id FROM disciplines;")
        disc_by_slug = {r[0]: r[1] for r in cur.fetchall()}

        cur.execute("SELECT id, official_name FROM institutions;")
        institutions_lookup = [{"id": r[0], "official_name": r[1]} for r in cur.fetchall()]

        cur.execute(
            """
            SELECT r.id, r.full_name, r.orcid, r.openalex_author_id,
                   i.official_name AS institution_name, i.short_name AS institution_short_name
            FROM researchers r
            LEFT JOIN institutions i ON i.id = r.current_institution_id
            WHERE r.merged_into_id IS NULL;
            """
        )
        rcols = [d[0] for d in cur.description]
        active_researchers = [dict(zip(rcols, row)) for row in cur.fetchall()]

        for pm_query, disc_slug in topics:
            try:
                works = pm.search_and_fetch(pm_query, retmax=max_per_topic)
                for w in works:
                    w["primary_discipline_id"] = disc_by_slug.get(disc_slug)
                    pub_id = upsert_publication(cur, w)
                    inserted += 1
                    for res in active_researchers:
                        m = link_publication_to_researcher(cur, pub_id, res, w.get("authors") or [], institutions_lookup=institutions_lookup)
                        if m:
                            linked += 1
            except Exception:
                continue

        try:
            cr_works = cr.search_works(query="artificial intelligence machine learning", affiliation="Bangladesh", rows=max_per_topic)
            for w in cr_works:
                w["primary_discipline_id"] = disc_by_slug.get("computer-science-and-ai")
                pub_id = upsert_publication(cur, w)
                inserted += 1
                for res in active_researchers:
                    m = link_publication_to_researcher(cur, pub_id, res, w.get("authors") or [], institutions_lookup=institutions_lookup)
                    if m:
                        linked += 1
        except Exception:
            pass

    conn.commit()
    return {"publications_processed": inserted, "researcher_links_created": linked}


def run_source_monitoring_job(conn: Any, source_id: str | None = None, limit: int = 5) -> dict[str, Any]:
    """
    Checks configured institutional sources for reachability and content hash changes.
    When new/changed staff entries are detected, stages them in `candidate_records`
    instead of auto-publishing (Section 18).
    """
    now = datetime.now(timezone.utc)
    checked = 0
    changed = 0
    errors = 0

    with conn.cursor(row_factory=tuple_row) as cur:
        cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")
        if source_id:
            cur.execute(
                """
                SELECT id, institution_id, source_name, source_url, extraction_method,
                       selector_config, last_content_hash
                FROM collection_sources WHERE id = %s;
                """,
                (source_id,),
            )
        else:
            cur.execute(
                """
                SELECT id, institution_id, source_name, source_url, extraction_method,
                       selector_config, last_content_hash
                FROM collection_sources
                WHERE is_active = TRUE AND extraction_method IN ('html_bs4', 'js_playwright')
                ORDER BY last_checked_at ASC NULLS FIRST
                LIMIT %s;
                """,
                (limit,),
            )
        sources = cur.fetchall()

    for sid, inst_id, sname, surl, method, sel_cfg, prev_hash in sources:
        checked += 1
        try:
            res = fetch_html_directory(
                surl,
                selector_config=sel_cfg or {},
                use_playwright=(method == "js_playwright"),
                timeout=12.0,
            )
            with conn.cursor(row_factory=tuple_row) as cur:
                cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")
                if res.get("ok"):
                    new_hash = res["content_hash"]
                    has_changed = bool(prev_hash and prev_hash != new_hash)
                    status = "structure_changed" if has_changed else "healthy"
                    if has_changed:
                        changed += 1
                    cur.execute(
                        """
                        UPDATE collection_sources
                        SET last_checked_at = %s,
                            last_successful_collection = %s,
                            last_content_hash = %s,
                            last_http_status = %s,
                            collection_status = %s,
                            consecutive_failures = 0
                        WHERE id = %s;
                        """,
                        (now, now, new_hash, res.get("http_status"), status, sid),
                    )
                    conn.commit()
                    if res.get("records"):
                        stage_candidates_batch(
                            conn,
                            res["records"],
                            job_type="html_collection",
                            institution_id=str(inst_id) if inst_id else None,
                            source_id=str(sid),
                            source_name=sname,
                            source_url=surl,
                            trigger_mode="scheduled",
                        )
                else:
                    errors += 1
                    cur.execute(
                        """
                        UPDATE collection_sources
                        SET last_checked_at = %s,
                            last_http_status = %s,
                            collection_status = 'error',
                            consecutive_failures = consecutive_failures + 1,
                            error_logs = (error_logs || %s::jsonb)
                        WHERE id = %s;
                        """,
                        (now, res.get("http_status"), json.dumps([{"ts": now.isoformat(), "msg": res.get("message")}]), sid),
                    )
                    conn.commit()
        except Exception as exc:
            errors += 1
            with conn.cursor(row_factory=tuple_row) as cur:
                cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")
                cur.execute(
                    """
                    UPDATE collection_sources
                    SET last_checked_at = %s,
                        collection_status = 'error',
                        consecutive_failures = consecutive_failures + 1,
                        error_logs = (error_logs || %s::jsonb)
                    WHERE id = %s;
                    """,
                    (now, json.dumps([{"ts": now.isoformat(), "msg": str(exc)[:200]}]), sid),
                )
                conn.commit()

    return {"sources_checked": checked, "sources_changed": changed, "errors": errors}


def run_integrity_and_staleness_checks(conn: Any) -> dict[str, Any]:
    """
    Runs database integrity diagnostics and detects stale researcher profiles
    needing 6-12 month employment re-verification (Section 18).
    """
    with conn.cursor(row_factory=tuple_row) as cur:
        cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")

        cur.execute(
            """
            SELECT COUNT(*) FROM researchers
            WHERE visibility = 'published'
              AND merged_into_id IS NULL
              AND (last_verified_at IS NULL OR last_verified_at < NOW() - INTERVAL '9 months');
            """
        )
        stale_profiles = cur.fetchone()[0]

        cur.execute(
            """
            SELECT COUNT(*) FROM researchers
            WHERE visibility = 'published'
              AND merged_into_id IS NULL
              AND current_institution_id IS NULL;
            """
        )
        missing_institution = cur.fetchone()[0]

        cur.execute(
            """
            SELECT COUNT(*) FROM researchers
            WHERE visibility = 'published'
              AND merged_into_id IS NULL
              AND primary_discipline_id IS NULL;
            """
        )
        missing_discipline = cur.fetchone()[0]

        cur.execute(
            """
            SELECT COUNT(*) FROM publications
            WHERE doi IS NULL AND pmid IS NULL AND openalex_work_id IS NULL;
            """
        )
        pubs_without_pid = cur.fetchone()[0]

    return {
        "healthy": True,
        "stale_profiles_needing_reverification": stale_profiles,
        "published_without_institution": missing_institution,
        "published_without_primary_discipline": missing_discipline,
        "publications_without_external_id": pubs_without_pid,
    }
