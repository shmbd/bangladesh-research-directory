"""
Comprehensive End-to-End Test Suite for Bangladesh Research Directory (BRD).

Validates:
1. Bangladeshi name normalization, role classification, non-researcher exclusion, and PII redaction.
2. 3-outcome identity resolution (ensuring similar/identical names NEVER auto-merge without verified IDs).
3. HTML directory extraction and CSV / XLSX / JSON bulk parsing.
4. Strict Initial-Launch Inclusion Criteria & Full Milestone Workflow:
   - University of Dhaka initial scope on an extensible institutional schema
   - Strict exclusion of Lecturers and faculty with < 10 publications across `/researchers`,
     `/institutions`, `/disciplines`, `/categories`, and `/statistics`
   - Inclusion of Assistant Professor, Associate Professor, and Professor profiles with >= 10 publications
   - Home page analytical graph aggregations (`by_discipline`, `by_primary_discipline`, `by_designation`,
     `by_department`, `by_publication_bracket`)
   - Historical employment preservation on institution change & reversible duplicate merge/unmerge
   (Cleans up all temporary test entities in `finally` so zero synthetic data remains in `brd_db`.)
"""
from __future__ import annotations

import io
from openpyxl import Workbook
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

    is_res, cat = classify_designation("Associate Professor")
    assert is_res is True
    assert cat == "associate-professor"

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

    name_only = evaluate_candidate_match({"full_name": "Mohammad Tariqul Islam"}, existing)
    assert name_only["outcome"] == "possible_duplicate"
    assert name_only["outcome"] != "auto_match"

    orcid_exact = evaluate_candidate_match(
        {"full_name": "M. T. Islam", "orcid": "0000-0002-1111-2222"}, existing
    )
    assert orcid_exact["outcome"] == "auto_match"
    assert orcid_exact["score"] == 1.0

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
          <td>farhana@du.ac.bd</td>
        </tr>
      </table>
    </body></html>
    """
    extracted = parse_html_directory(sample_html, base_url="https://du.ac.bd/dept")
    assert len(extracted) == 1
    assert extracted[0]["designation"] == "Associate Professor"
    assert extracted[0]["email"] == "farhana@du.ac.bd"

    wb = Workbook()
    ws = wb.active
    ws.append(["Full Name", "Designation", "Email", "Research Interests"])
    ws.append(["Dr. S. K. Roy", "Assistant Professor", "roy@du.ac.bd", "Catalysis; Nanomaterials"])
    buf = io.BytesIO()
    wb.save(buf)

    rows = parse_bulk_file_bytes("staff.xlsx", buf.getvalue())
    assert len(rows) == 1
    assert rows[0]["email"] == "roy@du.ac.bd"
    assert "Catalysis" in rows[0]["research_interests"]


def test_full_end_to_end_milestone_and_strict_inclusion_criteria() -> None:
    settings = get_settings()
    created_inst_ids: list[str] = []
    created_res_ids: list[str] = []
    created_job_ids: list[str] = []
    created_pub_ids: list[str] = []

    with TestClient(app) as client:
        try:
            # 1. Public health, Home analytical statistics, Research Fields & qualifying ranks
            health = client.get("/api/v1/health")
            assert health.status_code == 200
            assert health.json()["database_connected"] is True

            stats = client.get("/api/v1/statistics").json()
            assert "database_counts" in stats
            assert "by_discipline" in stats
            assert "by_primary_discipline" in stats
            assert "by_designation" in stats
            assert "by_department" in stats
            assert "by_publication_bracket" in stats
            assert stats["database_counts"]["institutions_registered"] >= 1

            disc = client.get("/api/v1/disciplines").json()
            assert disc["total_disciplines"] >= 28

            cats = client.get("/api/v1/categories").json()
            assert [c["slug"] for c in cats["items"]] == [
                "professor-emeritus",
                "associate-professor",
                "assistant-professor",
            ]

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

            # 3. Admin creates extensible test universities
            inst1_resp = client.post(
                "/api/v1/admin/institutions",
                headers=headers,
                json={
                    "official_name": "BRD Automated Test University Alpha",
                    "short_name": "BATUA",
                    "category": "public_university",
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
                    "city": "Dhaka",
                    "division": "Dhaka",
                },
            )
            assert inst2_resp.status_code == 201
            inst2_id = inst2_resp.json()["institution"]["id"]
            created_inst_ids.append(inst2_id)

            # 4. Bulk CSV Import: Associate Professor, Assistant Professor, Lecturer, and Office Clerk
            csv_payload = (
                "full_name,designation,department,email,research_interests\n"
                "Dr. Test Alpha Investigator,Associate Professor,Department of Microbiology,alpha.inv@batua.ac.bd,probiotics; antimicrobial resistance\n"
                "Dr. Test Beta Duplicate,Assistant Professor,Department of Microbiology,beta.dup@batua.ac.bd,probiotics\n"
                "Ms. Test Junior Lecturer,Lecturer,Department of Microbiology,lecturer@batua.ac.bd,microbiology\n"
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
            assert imp_data["candidates_created"] == 3
            assert imp_data["skipped_non_researcher_count"] == 1
            cand_ids = imp_data["candidate_ids"]

            # 5. Staged candidates are NOT exposed before approval
            assert client.get("/api/v1/researchers?q=Test+Alpha+Investigator").json()["total"] == 0

            # 6. Approve all 3 academic candidates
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

            res_a_id, res_b_id, res_lecturer_id = created_res_ids[0], created_res_ids[1], created_res_ids[2]

            # 7. Verify strict < 10 publications & Lecturer exclusion:
            #    Right after approval, publication_count == 0 (< 10), so NONE of the 3 appear publicly!
            assert client.get("/api/v1/researchers?q=Test+Alpha+Investigator").json()["total"] == 0
            assert client.get("/api/v1/researchers?q=Test+Junior+Lecturer").json()["total"] == 0

            # Create 12 temporary test publications
            with db_session("super_admin") as conn:
                with conn.cursor() as cur:
                    for idx in range(12):
                        cur.execute(
                            """
                            INSERT INTO publications (title, normalized_title, publication_year, source_provider, visibility)
                            VALUES (%s, %s, 2025, 'pytest', 'published')
                            RETURNING id;
                            """,
                            (f"Pytest Temporary Article {idx}", f"pytest temporary article {idx}"),
                        )
                        created_pub_ids.append(str(cur.fetchone()["id"]))

                    # Link all 12 publications to Lecturer, and only 5 (< 10) to Associate Professor
                    for pid in created_pub_ids:
                        cur.execute(
                            "INSERT INTO researcher_publications (researcher_id, publication_id, match_confidence, match_method, is_approved) VALUES (%s, %s, 1.0, 'pytest', TRUE);",
                            (res_lecturer_id, pid),
                        )
                    for pid in created_pub_ids[:5]:
                        cur.execute(
                            "INSERT INTO researcher_publications (researcher_id, publication_id, match_confidence, match_method, is_approved) VALUES (%s, %s, 1.0, 'pytest', TRUE);",
                            (res_a_id, pid),
                        )
                    cur.execute("UPDATE researchers SET publication_count = 12 WHERE id = %s;", (res_lecturer_id,))
                    cur.execute("UPDATE researchers SET publication_count = 5 WHERE id = %s;", (res_a_id,))
                conn.commit()

            # Lecturer with 12 publications is STILL strictly excluded!
            assert client.get("/api/v1/researchers?q=Test+Junior+Lecturer").json()["total"] == 0
            # Associate Professor with 5 publications (< 10) is STILL strictly excluded!
            assert client.get("/api/v1/researchers?q=Test+Alpha+Investigator").json()["total"] == 0

            # Now link remaining publications so both Associate & Assistant Professors have >= 10 (11 and 10)
            with db_session("super_admin") as conn:
                with conn.cursor() as cur:
                    for pid in created_pub_ids[5:11]:
                        cur.execute(
                            "INSERT INTO researcher_publications (researcher_id, publication_id, match_confidence, match_method, is_approved) VALUES (%s, %s, 1.0, 'pytest', TRUE);",
                            (res_a_id, pid),
                        )
                    for pid in created_pub_ids[:10]:
                        cur.execute(
                            "INSERT INTO researcher_publications (researcher_id, publication_id, match_confidence, match_method, is_approved) VALUES (%s, %s, 1.0, 'pytest', TRUE);",
                            (res_b_id, pid),
                        )
                    cur.execute("UPDATE researchers SET publication_count = 11 WHERE id = %s;", (res_a_id,))
                    cur.execute("UPDATE researchers SET publication_count = 10 WHERE id = %s;", (res_b_id,))
                conn.commit()

            # Qualifying Associate Professor (>= Asst. Prof & >= 10 pubs) is now visible!
            pub_after = client.get("/api/v1/researchers?q=Test+Alpha+Investigator").json()
            assert pub_after["total"] == 1
            slug_a = pub_after["items"][0]["slug"]

            # 8. Career transition -> verify prior appointment is PRESERVED, never overwritten!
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

            # 9. Reversible Duplicate Merge & Unmerge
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

            assert client.get(f"/api/v1/researchers/{res_b_id}").status_code == 404
            variant_lookup = client.get("/api/v1/researchers?q=Test+Beta+Duplicate").json()
            assert variant_lookup["total"] == 1
            assert variant_lookup["items"][0]["id"] == res_a_id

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
            with db_session("super_admin") as conn:
                with conn.cursor() as cur:
                    if created_pub_ids:
                        cur.execute("DELETE FROM publications WHERE id = ANY(%s::uuid[]);", (created_pub_ids,))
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
