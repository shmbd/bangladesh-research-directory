"""
Publication Management, Deduplication, and Careful Author Attribution (Section 9).

- Deduplicates publications using DOI, PMID, OpenAlex Work ID, or normalized title + year.
- Matches publications to researchers carefully:
  * Exact ORCID or OpenAlex Author ID -> high-confidence approved attribution.
  * Direct ORCID works feed -> high-confidence approved attribution.
  * Affiliation + name match (unique within institution) -> `pending_review` (`is_approved=False`),
    NEVER blindly attributing publications based on similar names alone.
- Strictly separates historical publication affiliations from current employment.
"""
from __future__ import annotations

import json
import re
from typing import Any
from uuid import UUID

from processing.identity_resolution import name_similarity
from processing.normalization import normalize_doi, normalize_orcid


def normalize_pub_title(title: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", title or "")
    clean = re.sub(r"[^a-z0-9]+", " ", clean.lower()).strip()
    return clean[:500]


def map_publication_type(raw_type: str | None) -> str:
    low = (raw_type or "").lower()
    if "review" in low:
        return "review"
    if "book-chapter" in low or "book_chapter" in low or "chapter" in low:
        return "book_chapter"
    if "book" in low or "monograph" in low:
        return "book"
    if "proceedings" in low or "conference" in low or "paper-conference" in low:
        return "conference_paper"
    if "preprint" in low or "posted-content" in low:
        return "preprint"
    return "journal_article"


def _row_id(row: Any) -> Any:
    return row["id"] if isinstance(row, dict) else row[0]


def upsert_publication(cur: Any, pub_data: dict[str, Any]) -> str:
    """
    Idempotently inserts or enriches a publication record in `publications`,
    preventing duplicates across DOI, PMID, OpenAlex Work ID, or normalized title + year.
    Returns publication UUID as string.
    """
    title = (pub_data.get("title") or "").strip()
    if not title:
        raise ValueError("Publication title is required.")

    norm_title = normalize_pub_title(title)
    doi = normalize_doi(pub_data.get("doi"))
    pmid = (str(pub_data["pmid"]).strip() if pub_data.get("pmid") else None) or None
    openalex_work_id = (pub_data.get("openalex_work_id") or "").strip() or None
    pub_year = pub_data.get("publication_year")
    pub_type = map_publication_type(pub_data.get("publication_type"))

    existing_id = None
    if doi:
        cur.execute("SELECT id FROM publications WHERE doi = %s LIMIT 1;", (doi,))
        r = cur.fetchone()
        if r:
            existing_id = _row_id(r)
    if not existing_id and pmid:
        cur.execute("SELECT id FROM publications WHERE pmid = %s LIMIT 1;", (pmid,))
        r = cur.fetchone()
        if r:
            existing_id = _row_id(r)
    if not existing_id and openalex_work_id:
        cur.execute("SELECT id FROM publications WHERE openalex_work_id = %s LIMIT 1;", (openalex_work_id,))
        r = cur.fetchone()
        if r:
            existing_id = _row_id(r)
    if not existing_id and norm_title and pub_year:
        cur.execute(
            "SELECT id FROM publications WHERE normalized_title = %s AND publication_year = %s LIMIT 1;",
            (norm_title, pub_year),
        )
        r = cur.fetchone()
        if r:
            existing_id = _row_id(r)

    authors = pub_data.get("authors") or []
    affiliations = pub_data.get("affiliations") or []
    countries = sorted({c.upper() for c in (pub_data.get("collaborator_countries") or []) if c})
    has_intl = any(c != "BD" for c in countries)

    if existing_id:
        cur.execute(
            """
            UPDATE publications
            SET doi = COALESCE(doi, %s),
                pmid = COALESCE(pmid, %s),
                openalex_work_id = COALESCE(openalex_work_id, %s),
                journal_name = COALESCE(journal_name, %s),
                publisher = COALESCE(publisher, %s),
                abstract = COALESCE(abstract, %s),
                citation_count = GREATEST(citation_count, %s),
                landing_page_url = COALESCE(landing_page_url, %s),
                collaborator_countries = CASE
                    WHEN array_length(%s::text[], 1) > 0 THEN %s::text[]
                    ELSE collaborator_countries
                END,
                has_international_collaboration = has_international_collaboration OR %s
            WHERE id = %s;
            """,
            (
                doi,
                pmid,
                openalex_work_id,
                pub_data.get("journal_name"),
                pub_data.get("publisher"),
                pub_data.get("abstract"),
                int(pub_data.get("citation_count") or 0),
                pub_data.get("landing_page_url") or (f"https://doi.org/{doi}" if doi else None),
                countries,
                countries,
                has_intl,
                existing_id,
            ),
        )
        return str(existing_id)

    cur.execute(
        """
        INSERT INTO publications (
            title, normalized_title, doi, pmid, pmcid, openalex_work_id, external_id,
            journal_name, publisher, issn, publication_date, publication_year,
            publication_type, abstract, authors_json, affiliations_json,
            collaborator_countries, has_international_collaboration,
            primary_discipline_id, citation_count, is_open_access,
            source_provider, landing_page_url, visibility
        )
        VALUES (
            %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s::jsonb, %s::jsonb,
            %s, %s,
            %s, %s, %s,
            %s, %s, 'published'
        )
        RETURNING id;
        """,
        (
            title,
            norm_title,
            doi,
            pmid,
            pub_data.get("pmcid"),
            openalex_work_id,
            pub_data.get("external_id"),
            pub_data.get("journal_name"),
            pub_data.get("publisher"),
            pub_data.get("issn"),
            pub_data.get("publication_date"),
            pub_year,
            pub_type,
            pub_data.get("abstract"),
            json.dumps(authors),
            json.dumps(affiliations),
            countries,
            has_intl,
            pub_data.get("primary_discipline_id"),
            int(pub_data.get("citation_count") or 0),
            bool(pub_data.get("is_open_access", False)),
            pub_data.get("source_provider", "crossref"),
            pub_data.get("landing_page_url") or (f"https://doi.org/{doi}" if doi else None),
        ),
    )
    return str(_row_id(cur.fetchone()))


def link_publication_to_researcher(
    cur: Any,
    publication_id: str | UUID,
    researcher: dict[str, Any],
    authors: list[dict[str, Any]],
    direct_verified_source: str | None = None,
    institutions_lookup: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """
    Matches a specific researcher to an author position in `authors`, storing the
    HISTORICAL affiliation from the paper separately from current employment.
    """
    res_orcid = normalize_orcid(researcher.get("orcid"))
    res_openalex = (researcher.get("openalex_author_id") or "").strip() or None
    res_name = researcher.get("full_name", "")
    total = len(authors)

    matched_idx: int | None = None
    matched_author: dict[str, Any] | None = None
    match_method = "heuristic_candidate"
    confidence = 0.0
    is_approved = False
    verif_status = "pending_review"

    for idx, auth in enumerate(authors):
        a_orcid = normalize_orcid(auth.get("orcid"))
        a_openalex = (auth.get("openalex_author_id") or "").strip() or None
        a_name = auth.get("name") or ""

        if res_orcid and a_orcid and res_orcid == a_orcid:
            matched_idx = idx
            matched_author = auth
            match_method = "orcid_exact"
            confidence = 1.000
            is_approved = True
            verif_status = "verified"
            break
        if res_openalex and a_openalex and res_openalex == a_openalex:
            matched_idx = idx
            matched_author = auth
            match_method = "openalex_id"
            confidence = 0.980
            is_approved = True
            verif_status = "verified"
            break

    if matched_author is None and direct_verified_source in ("orcid_works_feed", "admin_verified"):
        # Came directly from researcher's own ORCID record or admin verification
        best_sim = 0.0
        for idx, auth in enumerate(authors):
            sim = name_similarity(res_name, auth.get("name", ""))
            if sim > best_sim:
                best_sim = sim
                matched_idx = idx
                matched_author = auth
        match_method = direct_verified_source
        confidence = 0.990 if direct_verified_source == "orcid_works_feed" else 1.000
        is_approved = True
        verif_status = "verified"

    if matched_author is None:
        # Careful affiliation + name check (NEVER approve on similar name alone!)
        inst_name = (researcher.get("institution_name") or "").lower()
        inst_short = (researcher.get("institution_short_name") or "").lower()
        for idx, auth in enumerate(authors):
            sim = name_similarity(res_name, auth.get("name", ""))
            aff_text = (auth.get("affiliation") or "").lower()
            aff_matches = bool(
                (inst_name and inst_name in aff_text)
                or (inst_short and len(inst_short) >= 3 and inst_short in aff_text)
            )
            if sim >= 0.88 and aff_matches:
                matched_idx = idx
                matched_author = auth
                match_method = "affiliation_name_candidate"
                confidence = round(min(0.85, sim * 0.92), 3)
                is_approved = False  # Requires verification review!
                verif_status = "pending_review"
                break

    if matched_author is None and direct_verified_source is None:
        return None

    pos = (matched_idx + 1) if matched_idx is not None else None
    if total == 1 and pos == 1:
        pos_label = "single"
    elif pos == 1:
        pos_label = "first"
    elif pos is not None and pos == total and total > 1:
        pos_label = "last"
    elif pos is not None:
        pos_label = "middle"
    else:
        pos_label = None

    hist_aff_raw = (matched_author or {}).get("affiliation")
    hist_inst_id = None
    if hist_aff_raw and institutions_lookup:
        low_aff = hist_aff_raw.lower()
        for inst in institutions_lookup:
            if inst["official_name"].lower() in low_aff:
                hist_inst_id = inst["id"]
                break

    is_corr = bool((matched_author or {}).get("is_corresponding", False))

    cur.execute(
        """
        INSERT INTO researcher_publications (
            researcher_id, publication_id, author_position, total_authors,
            author_position_label, is_corresponding, historical_affiliation_raw,
            historical_institution_id, match_method, match_confidence,
            verification_status, is_approved
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::verification_status, %s)
        ON CONFLICT (researcher_id, publication_id) DO UPDATE SET
            author_position = COALESCE(EXCLUDED.author_position, researcher_publications.author_position),
            historical_affiliation_raw = COALESCE(EXCLUDED.historical_affiliation_raw, researcher_publications.historical_affiliation_raw),
            match_confidence = GREATEST(EXCLUDED.match_confidence, researcher_publications.match_confidence),
            is_approved = researcher_publications.is_approved OR EXCLUDED.is_approved
        RETURNING id;
        """,
        (
            researcher["id"],
            publication_id,
            pos,
            total or None,
            pos_label,
            is_corr,
            hist_aff_raw,
            hist_inst_id,
            match_method,
            confidence,
            verif_status,
            is_approved,
        ),
    )
    link_id = _row_id(cur.fetchone())

    # Refresh researcher's approved publication count and latest_publication_year
    cur.execute(
        """
        UPDATE researchers r
        SET publication_count = (
                SELECT COUNT(*) FROM researcher_publications rp
                WHERE rp.researcher_id = r.id AND rp.is_approved = TRUE
            ),
            latest_publication_year = (
                SELECT MAX(p.publication_year)
                FROM researcher_publications rp
                JOIN publications p ON p.id = rp.publication_id
                WHERE rp.researcher_id = r.id AND rp.is_approved = TRUE
            )
        WHERE r.id = %s;
        """,
        (researcher["id"],),
    )

    return {
        "link_id": str(link_id),
        "match_method": match_method,
        "confidence": confidence,
        "is_approved": is_approved,
    }
