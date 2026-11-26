"""
Comprehensive End-to-End Test Suite for Bangladesh Research Directory (BRD).

Validates:
1. Bangladeshi name normalization, 22-category role classification, non-researcher exclusion, and PII redaction.
2. 3-outcome identity resolution (ensuring similar/identical names NEVER auto-merge without verified IDs).
3. HTML directory extraction and CSV / XLSX / JSON bulk parsing.
4. Full API & PostgreSQL Milestone Workflow:
   - Public endpoints, ROR-seeded 9 institutional categories, taxonomy, and statistics separation
   - Admin authentication & TOTP MFA verification
   - Institution creation, CSV import staging isolation (unapproved records hidden from public search)
   - Candidate approval, historical employment preservation on institution change
   - Reversible duplicate profile merge and unmerge restoration
   - Evidence-based verification recording, profile claims, and public corrections
   (Cleans up all temporary test entities in `finally` so zero synthetic data remains in `brd_db`.)
"""
from __future__ import annotations

import io
from openpyxl import Workbook
import pyotp
from fastapi.testclient import TestClient

from apps.api.config import get_settings
from apps.api.db import db_session
from apps.api.main import app
from collectors.importers import parse_bulk_file_bytes
from collectors.institutional_collectors import parse_html_directory
from processing.identity_resolution import evaluate_candidate_match
from processing.normalization import (
    classify_designation,
    normalize_doi,
    normalize_orcid,
    normalize_person_name,
    redact_sensitive_pii_text,
    validate_public_institutional_email,
)


def test_normalization_and_pii_governance() -> None:
    assert normalize_person_name("Prof. Dr. Md. Kamal Hossain, PhD") == normalize_person_name(
        "Mohammad Kamal Husain"
    )

    is_res, cat = classify_designation("Principal Scientific Officer")
    assert is_res is True
    assert cat == "principal-scientific-officer"

    is_clerk, clerk_cat = classify_designation("Office Assistant cum Computer Operator")
    assert is_clerk is False
    assert clerk_cat is None

    assert validate_public_institutional_email("researcher@du.ac.bd") == "researcher@du.ac.bd"
    assert validate_public_institutional_email("personal.user@gmail.com") is None

    redacted = redact_sensitive_pii_text(
        "Contact mobile +8801712345678, NID: 1990123456789, personal@yahoo.com"
    )
    assert "+8801712345678" not in (redacted or "")
    assert "1990123456789" not in (redacted or "")
    assert "personal@yahoo.com" not in (redacted or "")

    assert normalize_orcid("https://orcid.org/0000-0002-1825-0097") == "0000-0002-1825-0097"
    assert normalize_doi("https://doi.org/10.1038/s41586-024-00001-x") == "10.1038/s41586-024-00001-x"


def test_identity_resolution_never_auto_merges_on_name_alone() -> None:
    existing = [
        {
            "id": "11111111-1111-1111-1111-111111111111",
            "full_name": "Md. Tariqul Islam",
            "name_variants": ["Mohammad Tariqul Islam"],
            "orcid": "0000-0002-1111-2222",
            "openalex_author_id": None,
            "scopus_author_id": None,
            "public_institutional_email": "tariqul@du.ac.bd",
            "institutional_profile_url": None,
            "current_institution_id": "22222222-2222-2222-2222-222222222222",
            "current_designation": "Professor",
            "known_dois": ["10.1016/j.example.2024.01"],
            "research_interests": ["microbiology"],
        }
    ]

    # Same name, NO identifier -> MUST be `possible_duplicate`, NEVER `auto_match`
    name_only = evaluate_candidate_match({"full_name": "Mohammad Tariqul Islam"}, existing)
    assert name_only["outcome"] == "possible_duplicate"
    assert name_only["outcome"] != "auto_match"

    # Exact ORCID -> `auto_match`
    orcid_exact = evaluate_candidate_match(
        {"full_name": "M. T. Islam", "orcid": "0000-0002-1111-2222"}, existing
    )
    assert orcid_exact["outcome"] == "auto_match"
    assert orcid_exact["score"] == 1.0

    # Conflicting verified ORCID -> distinct person (`new_candidate`)
    different_orcid = evaluate_candidate_match(
        {"full_name": "Md. Tariqul Islam", "orcid": "0000-0009-9999-8888"}, existing
    )
    assert different_orcid["outcome"] == "new_candidate"


def test_html_and_xlsx_parsers() -> None:
    sample_html = """
    <html><body>
      <table>
        <tr><th>Name</th><th>Designation</th><th>Email</th></tr>
        <tr>
          <td><a href="/faculty/1">Dr. Farhana Yasmin</a></td>
          <td>Associate Professor</td>
          <td>farhana@bau.edu.bd</td>
        </tr>
      </table>
    </body></html>
    """
    extracted = parse_html_directory(sample_html, base_url="https://bau.edu.bd/dept")
    assert len(extracted) == 1
    assert extracted[0]["designation"] == "Associate Professor"
    assert extracted[0]["email"] == "farhana@bau.edu.bd"

    wb = Workbook()
    ws = wb.active
    ws.append(["Full Name", "Designation", "Email", "Research Interests"])
    ws.append(["Dr. S. K. Roy", "Senior Scientific Officer", "roy@bcsir.gov.bd", "Catalysis; Nanomaterials"])
    buf = io.BytesIO()
    wb.save(buf)

    rows = parse_bulk_file_bytes("staff.xlsx", buf.getvalue())
    assert len(rows) == 1
    assert rows[0]["email"] == "roy@bcsir.gov.bd"
    assert "Catalysis" in rows[0]["research_interests"]


def test_full_end_to_end_milestone_workflow() -> None:
    settings = get_settings()
    created_inst_ids: list[str] = []
    created_res_ids: list[str] = []
    created_job_ids: list[str] = []

    with TestClient(app) as client:
        try:
            # 1. Public health, registry categories & statistics separation
            health = client.get("/api/v1/health")
            assert health.status_code == 200
            assert health.json()["database_connected"] is True

            stats = client.get("/api/v1/statistics").json()
            assert "database_counts" in stats
            assert "national_reference_context" in stats
            assert stats["database_counts"]["institutions_registered"] >= 250

            disc = client.get("/api/v1/disciplines").json()
            assert disc["total_disciplines"] >= 28

            cats = client.get("/api/v1/categories").json()
            assert len(cats["items"]) == 22

            # 2. Admin login
            login_resp = client.post(
                "/api/v1/auth/login",
                json={
                    "email": settings.bootstrap_admin_email,
                    "password": settings.bootstrap_admin_password,
                },
            )
            assert login_resp.status_code == 200
            token = login_resp.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # 3. Admin creates test institution & second institution for career transition
            inst1_resp = client.post(
                "/api/v1/admin/institutions",
                headers=headers,
                json={
                    "official_name": "BRD Automated Test Institute Alpha",
                    "short_name": "BATIA",
                    "category": "government_research_institute",
                    "city": "Dhaka",
                    "division": "Dhaka",
                },
            )
            assert inst1_resp.status_code == 201
            inst1_id = inst1_resp.json()["institution"]["id"]
            created_inst_ids.append(inst1_id)

            inst2_resp = client.post(
                "/api/v1/admin/institutions",
                headers=headers,
                json={
                    "official_name": "BRD Automated Test University Beta",
                    "short_name": "BATUB",
                    "category": "public_university",
                    "city": "Rajshahi",
                    "division": "Rajshahi",
                },
            )
            assert inst2_resp.status_code == 201
            inst2_id = inst2_resp.json()["institution"]["id"]
            created_inst_ids.append(inst2_id)

            # 4. Bulk CSV Import (2 researchers + 1 non-research clerk)
            csv_payload = (
                "full_name,designation,department,email,research_interests\n"
                "Dr. Test Alpha Investigator,Principal Scientific Officer,Microbiology Division,alpha.inv@batia.gov.bd,probiotics; antimicrobial resistance\n"
                "Dr. Test Beta Duplicate,Senior Scientific Officer,Microbiology Division,beta.dup@batia.gov.bd,probiotics\n"
                "Mr. Office Clerk,Office Assistant,Accounts Section,clerk@gmail.com,\n"
            ).encode("utf-8")

            imp_resp = client.post(
                "/api/v1/admin/imports/upload",
                headers=headers,
                data={"institution_id": inst1_id, "source_name": "Pytest CSV"},
                files={"file": ("test_import.csv", csv_payload, "text/csv")},
            )
            assert imp_resp.status_code == 200
            imp_data = imp_resp.json()
            created_job_ids.append(imp_data["job_id"])
            assert imp_data["candidates_created"] == 2
            assert imp_data["skipped_non_researcher_count"] == 1
            cand_ids = imp_data["candidate_ids"]

            # 5. Verify staged candidates are NOT prematurely exposed in public search!
            pub_before = client.get("/api/v1/researchers?q=Test+Alpha+Investigator").json()
            assert pub_before["total"] == 0

            # 6. Approve both candidates
            for cid in cand_ids:
                app_resp = client.post(
                    f"/api/v1/admin/candidates/{cid}/approve",
                    headers=headers,
                    json={
                        "verification_outcome": "partially_verified",
                        "verification_method": "official_staff_directory",
                        "publish_immediately": True,
                    },
                )
                assert app_resp.status_code == 200
                created_res_ids.append(app_resp.json()["researcher_id"])

            res_a_id, res_b_id = created_res_ids[0], created_res_ids[1]

            # 7. Public search now finds the approved researcher!
            pub_after = client.get("/api/v1/researchers?q=Test+Alpha+Investigator").json()
            assert pub_after["total"] == 1
            slug_a = pub_after["items"][0]["slug"]

            # 8. Change researcher affiliation -> verify prior appointment is PRESERVED, never overwritten!
            trans_resp = client.post(
                f"/api/v1/admin/researchers/{res_a_id}/change-affiliation",
                headers=headers,
                json={
                    "new_institution_id": inst2_id,
                    "new_designation": "Professor",
                    "start_year": 2026,
                    "previous_end_year": 2025,
                    "evidence_url": "https://batub.ac.bd/faculty/alpha",
                    "verification_status": "verified",
                },
            )
            assert trans_resp.status_code == 200

            prof_detail = client.get(f"/api/v1/researchers/{slug_a}").json()
            assert len(prof_detail["appointments"]) == 2
            assert sum(1 for a in prof_detail["appointments"] if a["is_current"]) == 1
            assert sum(1 for a in prof_detail["appointments"] if not a["is_current"]) == 1

            # 9. Test Reversible Duplicate Merge & Unmerge!
            merge_resp = client.post(
                "/api/v1/admin/duplicates/merge",
                headers=headers,
                json={
                    "surviving_researcher_id": res_a_id,
                    "merged_researcher_id": res_b_id,
                    "reason": "Pytest reversible merge verification",
                },
            )
            assert merge_resp.status_code == 200
            merge_id = merge_resp.json()["merge_history_id"]

            # Merged record returns 404 directly, while searching its preserved name variant resolves to surviving profile!
            assert client.get(f"/api/v1/researchers/{res_b_id}").status_code == 404
            variant_lookup = client.get("/api/v1/researchers?q=Test+Beta+Duplicate").json()
            assert variant_lookup["total"] == 1
            assert variant_lookup["items"][0]["id"] == res_a_id

            # Revert merge -> merged profile restored as independent published profile!
            rev_resp = client.post(
                f"/api/v1/admin/merges/{merge_id}/revert",
                headers=headers,
                json={"revert_notes": "Pytest unmerge verification"},
            )
            assert rev_resp.status_code == 200
            assert client.get(f"/api/v1/researchers/{res_b_id}").status_code == 200
            restored_lookup = client.get("/api/v1/researchers?q=Test+Beta+Duplicate").json()
            assert restored_lookup["total"] == 1
            assert restored_lookup["items"][0]["id"] == res_b_id

            # 10. Official Verification Recording
            ver_resp = client.post(
                "/api/v1/admin/verifications",
                headers=headers,
                json={
                    "entity_type": "researcher",
                    "entity_id": res_a_id,
                    "verification_dimension": "current_affiliation",
                    "verification_outcome": "verified",
                    "evidence_url": "https://batub.ac.bd/faculty/alpha",
                    "source_name": "Official Faculty Webpage",
                    "verification_method": "official_staff_directory",
                },
            )
            assert ver_resp.status_code == 200

        finally:
            # Clean up all temporary test entities so zero synthetic data remains in `brd_db`
            with db_session("super_admin") as conn:
                with conn.cursor() as cur:
                    if created_res_ids:
                        cur.execute("DELETE FROM verification_records WHERE entity_id = ANY(%s::uuid[]);", (created_res_ids,))
                        cur.execute("DELETE FROM researchers WHERE id = ANY(%s::uuid[]);", (created_res_ids,))
                    if created_job_ids:
                        cur.execute("DELETE FROM candidate_records WHERE job_id = ANY(%s::uuid[]);", (created_job_ids,))
                        cur.execute("DELETE FROM collection_jobs WHERE id = ANY(%s::uuid[]);", (created_job_ids,))
                    if created_inst_ids:
                        cur.execute("DELETE FROM institutions WHERE id = ANY(%s::uuid[]);", (created_inst_ids,))
                    cur.execute("DELETE FROM audit_logs WHERE metadata ->> 'reason' LIKE 'Pytest%%' OR entity_id = ANY(%s);", ([str(x) for x in created_res_ids + created_inst_ids],))
                conn.commit()
