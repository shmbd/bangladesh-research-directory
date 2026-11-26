"""
Researcher Identity Resolution & Reversible Merge Engine (Section 8).

Implements three strict matching outcomes:
1. `auto_match`: High-confidence automatic match (verified persistent ID such as
   exact ORCID, OpenAlex Author ID, Scopus ID, or institutional email/URL + name).
2. `possible_duplicate`: Requires manual administrative review (shared institution/DOI
   with name similarity, or exact normalized name without identifier).
   NEVER merges records automatically based only on similar names.
3. `new_candidate`: Distinct researcher candidate.

Provides reversible merges with full JSON snapshots and identifier preservation.
"""
from __future__ import annotations

import json
from difflib import SequenceMatcher
from typing import Any
from uuid import UUID

from psycopg.rows import tuple_row

from processing.normalization import (
    normalize_doi,
    normalize_orcid,
    normalize_person_name,
    validate_public_institutional_email,
)


def name_similarity(name_a: str, name_b: str) -> float:
    norm_a = normalize_person_name(name_a)
    norm_b = normalize_person_name(name_b)
    if not norm_a or not norm_b:
        return 0.0
    if norm_a == norm_b:
        return 1.0
    # Token set overlap + sequence ratio
    toks_a = set(norm_a.split())
    toks_b = set(norm_b.split())
    jaccard = len(toks_a & toks_b) / max(len(toks_a | toks_b), 1)
    seq = SequenceMatcher(None, norm_a, norm_b).ratio()
    return round(0.45 * jaccard + 0.55 * seq, 3)


def evaluate_candidate_match(
    candidate: dict[str, Any],
    existing_researchers: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Compares a candidate payload against existing active researchers.
    Returns:
      {
        "outcome": "auto_match" | "possible_duplicate" | "new_candidate",
        "matched_researcher_id": str | None,
        "score": float,
        "signals": dict,
        "conflicting_fields": dict,
      }
    """
    cand_orcid = normalize_orcid(candidate.get("orcid"))
    cand_openalex = (candidate.get("openalex_author_id") or "").strip() or None
    cand_scopus = (candidate.get("scopus_author_id") or "").strip() or None
    cand_email = validate_public_institutional_email(candidate.get("email"))
    cand_profile_url = (candidate.get("institutional_profile_url") or "").strip().rstrip("/").lower() or None
    cand_inst_id = str(candidate["institution_id"]) if candidate.get("institution_id") else None
    cand_name = candidate.get("full_name") or candidate.get("extracted_name") or ""
    cand_dois = {normalize_doi(d) for d in (candidate.get("publication_dois") or []) if normalize_doi(d)}
    cand_interests = {i.lower().strip() for i in (candidate.get("research_interests") or []) if i}

    best_score = 0.0
    best_outcome = "new_candidate"
    best_match: dict[str, Any] | None = None
    best_signals: dict[str, Any] = {}
    best_conflicts: dict[str, Any] = {}

    for existing in existing_researchers:
        signals: dict[str, Any] = {}
        conflicts: dict[str, Any] = {}
        score = 0.0
        outcome = "new_candidate"

        ex_orcid = normalize_orcid(existing.get("orcid"))
        ex_openalex = (existing.get("openalex_author_id") or "").strip() or None
        ex_scopus = (existing.get("scopus_author_id") or "").strip() or None
        ex_email = (existing.get("public_institutional_email") or "").strip().lower() or None
        ex_profile_url = (existing.get("institutional_profile_url") or "").strip().rstrip("/").lower() or None
        ex_inst_id = str(existing["current_institution_id"]) if existing.get("current_institution_id") else None
        ex_dois = {normalize_doi(d) for d in (existing.get("known_dois") or []) if normalize_doi(d)}
        ex_interests = {i.lower().strip() for i in (existing.get("research_interests") or []) if i}

        nsim = name_similarity(cand_name, existing.get("full_name", ""))
        for variant in existing.get("name_variants") or []:
            nsim = max(nsim, name_similarity(cand_name, variant))
        signals["name_similarity"] = nsim

        # Check conflicting ORCID (strong negative signal: two different verified ORCIDs = distinct people!)
        if cand_orcid and ex_orcid and cand_orcid != ex_orcid:
            continue

        # 1. Exact ORCID Match -> High-confidence auto_match
        if cand_orcid and ex_orcid and cand_orcid == ex_orcid:
            signals["exact_orcid"] = cand_orcid
            score = 1.000
            outcome = "auto_match"

        # 2. Exact OpenAlex or Scopus Author ID -> High-confidence auto_match
        elif (cand_openalex and ex_openalex and cand_openalex == ex_openalex) or (
            cand_scopus and ex_scopus and cand_scopus == ex_scopus
        ):
            if cand_openalex and cand_openalex == ex_openalex:
                signals["exact_openalex_author_id"] = cand_openalex
            if cand_scopus and cand_scopus == ex_scopus:
                signals["exact_scopus_author_id"] = cand_scopus
            score = 0.980
            outcome = "auto_match"

        # 3. Exact Institutional Email or Official Profile URL + Name similarity
        elif (
            (cand_email and ex_email and cand_email == ex_email)
            or (cand_profile_url and ex_profile_url and cand_profile_url == ex_profile_url)
        ) and nsim >= 0.75:
            if cand_email and cand_email == ex_email:
                signals["exact_public_email"] = cand_email
            if cand_profile_url and cand_profile_url == ex_profile_url:
                signals["exact_institutional_profile_url"] = cand_profile_url
            score = 0.950
            outcome = "auto_match"

        else:
            # Multi-factor evidence scoring for possible_duplicate vs new_candidate
            shared_dois = sorted(cand_dois & ex_dois)
            same_inst = bool(cand_inst_id and ex_inst_id and cand_inst_id == ex_inst_id)
            shared_interests = sorted(cand_interests & ex_interests)

            if shared_dois:
                signals["shared_publication_dois"] = shared_dois[:5]
            if same_inst:
                signals["same_institution"] = True
            if shared_interests:
                signals["shared_research_interests"] = shared_interests[:5]

            if shared_dois and nsim >= 0.78:
                score = min(0.84 + (0.06 if same_inst else 0.0), 0.92)
                outcome = "possible_duplicate"
            elif same_inst and nsim >= 0.88:
                score = min(0.76 + (0.06 if shared_interests else 0.0), 0.88)
                outcome = "possible_duplicate"
            elif nsim >= 0.96 and shared_interests:
                score = 0.72
                outcome = "possible_duplicate"
            elif nsim == 1.0:
                # Exact normalized name ONLY -> possible_duplicate for human review, NEVER auto_match!
                signals["name_only_warning"] = "Identical normalized name without shared identifier; manual verification mandatory."
                score = 0.62
                outcome = "possible_duplicate"

        if outcome != "new_candidate" and score > best_score:
            if cand_inst_id and ex_inst_id and cand_inst_id != ex_inst_id:
                conflicts["institution_id"] = {"existing": ex_inst_id, "candidate": cand_inst_id}
            cand_desig = (candidate.get("designation") or "").strip()
            ex_desig = (existing.get("current_designation") or "").strip()
            if cand_desig and ex_desig and cand_desig.lower() != ex_desig.lower():
                conflicts["designation"] = {"existing": ex_desig, "candidate": cand_desig}

            best_score = round(score, 3)
            best_outcome = outcome
            best_match = existing
            best_signals = signals
            best_conflicts = conflicts

    return {
        "outcome": best_outcome,
        "matched_researcher_id": str(best_match["id"]) if best_match else None,
        "score": best_score,
        "signals": best_signals,
        "conflicting_fields": best_conflicts,
    }


def scan_database_for_duplicates(conn: Any) -> dict[str, int]:
    """
    Scans active researchers for potential duplicates and records pairs in
    `duplicate_candidates` without ever auto-merging on name similarity alone.
    """
    with conn.cursor(row_factory=tuple_row) as cur:
        cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")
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
            WHERE r.merged_into_id IS NULL AND r.visibility <> 'archived';
            """
        )
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]

        flagged = 0
        n = len(rows)
        for i in range(n):
            a = rows[i]
            cand_payload = {
                "full_name": a["full_name"],
                "orcid": a["orcid"],
                "openalex_author_id": a["openalex_author_id"],
                "scopus_author_id": a["scopus_author_id"],
                "email": a["public_institutional_email"],
                "institutional_profile_url": a["institutional_profile_url"],
                "institution_id": a["current_institution_id"],
                "designation": a["current_designation"],
                "publication_dois": a["known_dois"],
                "research_interests": a["research_interests"],
            }
            others = rows[i + 1:]
            res = evaluate_candidate_match(cand_payload, others)
            if res["outcome"] in ("auto_match", "possible_duplicate") and res["matched_researcher_id"]:
                id_a = str(a["id"])
                id_b = res["matched_researcher_id"]
                pair = tuple(sorted([id_a, id_b]))
                cur.execute(
                    """
                    INSERT INTO duplicate_candidates (
                        researcher_a_id, researcher_b_id, confidence_score,
                        outcome, matching_signals, conflicting_fields, status
                    )
                    VALUES (%s, %s, %s, %s::match_outcome, %s::jsonb, %s::jsonb, 'pending')
                    ON CONFLICT (researcher_a_id, researcher_b_id) DO UPDATE SET
                        confidence_score = EXCLUDED.confidence_score,
                        matching_signals = EXCLUDED.matching_signals,
                        conflicting_fields = EXCLUDED.conflicting_fields
                    WHERE duplicate_candidates.status = 'pending';
                    """,
                    (
                        pair[0],
                        pair[1],
                        res["score"],
                        res["outcome"],
                        json.dumps(res["signals"]),
                        json.dumps(res["conflicting_fields"]),
                    ),
                )
                flagged += 1
    conn.commit()
    return {"researchers_scanned": len(rows), "duplicate_pairs_flagged": flagged}


def _snapshot_researcher(cur: Any, researcher_id: str | UUID) -> dict[str, Any]:
    cur.execute("SELECT row_to_json(r) FROM researchers r WHERE r.id = %s;", (researcher_id,))
    row = cur.fetchone()
    if not row:
        raise ValueError(f"Researcher {researcher_id} not found")
    base = row[0]
    cur.execute(
        "SELECT COALESCE(json_agg(row_to_json(d)), '[]'::json) FROM researcher_disciplines d WHERE d.researcher_id = %s;",
        (researcher_id,),
    )
    disciplines = cur.fetchone()[0]
    return {"researcher": base, "disciplines": disciplines}


def merge_researcher_profiles(
    conn: Any,
    surviving_id: str | UUID,
    merged_id: str | UUID,
    actor_user_id: str | UUID | None = None,
    reason: str = "Administrative duplicate resolution",
) -> dict[str, Any]:
    """
    Merges `merged_id` into `surviving_id` while preserving ALL external identifiers,
    historical employment appointments, qualifications, and publications, and storing
    complete pre-merge snapshots in `merge_history` so the merge can be reversed.
    """
    if str(surviving_id) == str(merged_id):
        raise ValueError("Cannot merge a researcher profile into itself.")

    with conn.cursor(row_factory=tuple_row) as cur:
        cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")
        surviving_snap = _snapshot_researcher(cur, surviving_id)
        merged_snap = _snapshot_researcher(cur, merged_id)

        s_rec = surviving_snap["researcher"]
        m_rec = merged_snap["researcher"]

        if m_rec.get("merged_into_id"):
            raise ValueError("Source profile has already been merged.")

        preserved_ids = {
            "surviving": {
                "orcid": s_rec.get("orcid"),
                "openalex_author_id": s_rec.get("openalex_author_id"),
                "scopus_author_id": s_rec.get("scopus_author_id"),
                "wos_researcher_id": s_rec.get("wos_researcher_id"),
            },
            "merged": {
                "orcid": m_rec.get("orcid"),
                "openalex_author_id": m_rec.get("openalex_author_id"),
                "scopus_author_id": m_rec.get("scopus_author_id"),
                "wos_researcher_id": m_rec.get("wos_researcher_id"),
                "slug": m_rec.get("slug"),
            },
        }

        # Clear unique identifiers on merged record before transferring any missing ones to surviving
        cur.execute(
            """
            UPDATE researchers
            SET orcid = NULL,
                openalex_author_id = NULL,
                merged_into_id = %s,
                visibility = 'archived'
            WHERE id = %s;
            """,
            (surviving_id, merged_id),
        )

        # Combine name variants, research interests, keywords, and fill missing external IDs
        combined_variants = sorted(
            {
                *(s_rec.get("name_variants") or []),
                *(m_rec.get("name_variants") or []),
                m_rec.get("full_name", ""),
            }
            - {s_rec.get("full_name", ""), ""}
        )
        combined_interests = sorted({*(s_rec.get("research_interests") or []), *(m_rec.get("research_interests") or [])})
        combined_keywords = sorted({*(s_rec.get("keywords") or []), *(m_rec.get("keywords") or [])})

        cur.execute(
            """
            UPDATE researchers
            SET name_variants = %s,
                research_interests = %s,
                keywords = %s,
                orcid = COALESCE(orcid, %s),
                openalex_author_id = COALESCE(openalex_author_id, %s),
                scopus_author_id = COALESCE(scopus_author_id, %s),
                wos_researcher_id = COALESCE(wos_researcher_id, %s),
                google_scholar_url = COALESCE(google_scholar_url, %s),
                biography = COALESCE(biography, %s)
            WHERE id = %s;
            """,
            (
                combined_variants,
                combined_interests,
                combined_keywords,
                m_rec.get("orcid"),
                m_rec.get("openalex_author_id"),
                m_rec.get("scopus_author_id"),
                m_rec.get("wos_researcher_id"),
                m_rec.get("google_scholar_url"),
                m_rec.get("biography"),
                surviving_id,
            ),
        )

        # Move appointments (historical employment records are NEVER overwritten)
        cur.execute("SELECT id FROM researcher_appointments WHERE researcher_id = %s;", (merged_id,))
        moved_appt_ids = [r[0] for r in cur.fetchall()]
        if moved_appt_ids:
            cur.execute(
                "UPDATE researcher_appointments SET researcher_id = %s WHERE id = ANY(%s);",
                (surviving_id, moved_appt_ids),
            )

        # Move qualifications
        cur.execute("SELECT id FROM researcher_qualifications WHERE researcher_id = %s;", (merged_id,))
        moved_qual_ids = [r[0] for r in cur.fetchall()]
        if moved_qual_ids:
            cur.execute(
                "UPDATE researcher_qualifications SET researcher_id = %s WHERE id = ANY(%s);",
                (surviving_id, moved_qual_ids),
            )

        # Move non-conflicting publication links
        cur.execute(
            """
            SELECT rp.id FROM researcher_publications rp
            WHERE rp.researcher_id = %s
              AND NOT EXISTS (
                  SELECT 1 FROM researcher_publications ex
                  WHERE ex.researcher_id = %s AND ex.publication_id = rp.publication_id
              );
            """,
            (merged_id, surviving_id),
        )
        moved_pub_ids = [r[0] for r in cur.fetchall()]
        if moved_pub_ids:
            cur.execute(
                "UPDATE researcher_publications SET researcher_id = %s WHERE id = ANY(%s);",
                (surviving_id, moved_pub_ids),
            )

        # Refresh publication count on surviving researcher
        cur.execute(
            """
            UPDATE researchers
            SET publication_count = (
                SELECT COUNT(*) FROM researcher_publications
                WHERE researcher_id = %s AND is_approved = TRUE
            )
            WHERE id = %s;
            """,
            (surviving_id, surviving_id),
        )

        # Record reversible merge history
        cur.execute(
            """
            INSERT INTO merge_history (
                surviving_researcher_id, merged_researcher_id,
                surviving_pre_snapshot, merged_pre_snapshot,
                preserved_identifiers, moved_appointment_ids,
                moved_publication_link_ids, moved_qualification_ids,
                merge_reason, merged_by
            )
            VALUES (%s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, %s, %s, %s)
            RETURNING id;
            """,
            (
                surviving_id,
                merged_id,
                json.dumps(surviving_snap),
                json.dumps(merged_snap),
                json.dumps(preserved_ids),
                moved_appt_ids,
                moved_pub_ids,
                moved_qual_ids,
                reason,
                actor_user_id,
            ),
        )
        merge_id = cur.fetchone()[0]

        # Mark any open duplicate_candidates pair as merged
        pair = tuple(sorted([str(surviving_id), str(merged_id)]))
        cur.execute(
            """
            UPDATE duplicate_candidates
            SET status = 'merged', resolved_by = %s, resolved_at = NOW(), notes = %s
            WHERE researcher_a_id = %s AND researcher_b_id = %s;
            """,
            (actor_user_id, reason, pair[0], pair[1]),
        )

        cur.execute(
            """
            INSERT INTO audit_logs (actor_user_id, action, entity_type, entity_id, before_state, after_state, metadata)
            VALUES (%s, 'researcher.merge', 'researcher', %s, %s::jsonb, %s::jsonb, %s::jsonb);
            """,
            (
                actor_user_id,
                str(surviving_id),
                json.dumps(merged_snap["researcher"]),
                json.dumps({"merged_into": str(surviving_id), "merge_history_id": str(merge_id)}),
                json.dumps({"reason": reason}),
            ),
        )

    conn.commit()
    return {"merge_history_id": str(merge_id), "surviving_id": str(surviving_id), "merged_id": str(merged_id)}


def revert_researcher_merge(
    conn: Any,
    merge_history_id: str | UUID,
    actor_user_id: str | UUID | None = None,
    revert_notes: str = "Administrative merge reversal",
) -> dict[str, Any]:
    """
    Reverses a prior merge using the stored snapshots and moved entity ID arrays.
    """
    with conn.cursor(row_factory=tuple_row) as cur:
        cur.execute("SELECT set_config('app.current_user_role', 'super_admin', false);")
        cur.execute(
            """
            SELECT surviving_researcher_id, merged_researcher_id,
                   surviving_pre_snapshot, merged_pre_snapshot,
                   moved_appointment_ids, moved_publication_link_ids,
                   moved_qualification_ids, is_reverted
            FROM merge_history
            WHERE id = %s;
            """,
            (merge_history_id,),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError("Merge history record not found.")
        (
            surviving_id,
            merged_id,
            surviving_snap,
            merged_snap,
            moved_appts,
            moved_pubs,
            moved_quals,
            is_reverted,
        ) = row
        if is_reverted:
            raise ValueError("This merge has already been reverted.")

        s_before = surviving_snap["researcher"]
        m_before = merged_snap["researcher"]

        # Restore surviving researcher's pre-merge fields first (freeing transferred unique IDs)
        cur.execute(
            """
            UPDATE researchers
            SET name_variants = %s,
                research_interests = %s,
                keywords = %s,
                orcid = %s,
                openalex_author_id = %s,
                scopus_author_id = %s,
                wos_researcher_id = %s,
                google_scholar_url = %s,
                biography = %s
            WHERE id = %s;
            """,
            (
                s_before.get("name_variants") or [],
                s_before.get("research_interests") or [],
                s_before.get("keywords") or [],
                s_before.get("orcid"),
                s_before.get("openalex_author_id"),
                s_before.get("scopus_author_id"),
                s_before.get("wos_researcher_id"),
                s_before.get("google_scholar_url"),
                s_before.get("biography"),
                surviving_id,
            ),
        )

        # Restore merged researcher's active status and external IDs
        cur.execute(
            """
            UPDATE researchers
            SET orcid = %s,
                openalex_author_id = %s,
                merged_into_id = NULL,
                visibility = %s::record_visibility
            WHERE id = %s;
            """,
            (
                m_before.get("orcid"),
                m_before.get("openalex_author_id"),
                m_before.get("visibility") or "published",
                merged_id,
            ),
        )

        if moved_appts:
            cur.execute(
                "UPDATE researcher_appointments SET researcher_id = %s WHERE id = ANY(%s);",
                (merged_id, moved_appts),
            )
        if moved_quals:
            cur.execute(
                "UPDATE researcher_qualifications SET researcher_id = %s WHERE id = ANY(%s);",
                (merged_id, moved_quals),
            )
        if moved_pubs:
            cur.execute(
                "UPDATE researcher_publications SET researcher_id = %s WHERE id = ANY(%s);",
                (merged_id, moved_pubs),
            )

        for rid in (surviving_id, merged_id):
            cur.execute(
                """
                UPDATE researchers
                SET publication_count = (
                    SELECT COUNT(*) FROM researcher_publications
                    WHERE researcher_id = %s AND is_approved = TRUE
                )
                WHERE id = %s;
                """,
                (rid, rid),
            )

        cur.execute(
            """
            UPDATE merge_history
            SET is_reverted = TRUE, reverted_by = %s, reverted_at = NOW(), revert_notes = %s
            WHERE id = %s;
            """,
            (actor_user_id, revert_notes, merge_history_id),
        )

        cur.execute(
            """
            INSERT INTO audit_logs (actor_user_id, action, entity_type, entity_id, metadata)
            VALUES (%s, 'researcher.unmerge', 'merge_history', %s, %s::jsonb);
            """,
            (
                actor_user_id,
                str(merge_history_id),
                json.dumps({"surviving_id": str(surviving_id), "restored_id": str(merged_id), "notes": revert_notes}),
            ),
        )

    conn.commit()
    return {"reverted": True, "surviving_id": str(surviving_id), "restored_id": str(merged_id)}
