-- ==============================================================================
-- Bangladesh Research Directory (BRD)
-- Migration 002: Row Level Security (RLS) Policies & Supabase Compatibility
-- Ensures public roles only read approved/published records while privileged
-- application/service roles manage staged and administrative records.
-- ==============================================================================

BEGIN;

-- Helper functions reading request context (compatible with both FastAPI connection
-- session variables `app.current_user_role` and Supabase `request.jwt.claims`)
CREATE OR REPLACE FUNCTION brd_current_role()
RETURNS TEXT AS $$
DECLARE
    v_role TEXT;
    v_jwt TEXT;
BEGIN
    v_role := NULLIF(current_setting('app.current_user_role', true), '');
    IF v_role IS NOT NULL THEN
        RETURN v_role;
    END IF;

    v_jwt := NULLIF(current_setting('request.jwt.claims', true), '');
    IF v_jwt IS NOT NULL THEN
        RETURN COALESCE((v_jwt::jsonb ->> 'app_role'), (v_jwt::jsonb ->> 'role'), 'public_visitor');
    END IF;

    RETURN 'public_visitor';
END;
$$ LANGUAGE plpgsql STABLE;

CREATE OR REPLACE FUNCTION brd_is_admin_or_editor()
RETURNS BOOLEAN AS $$
BEGIN
    RETURN brd_current_role() IN (
        'super_admin',
        'data_admin',
        'verification_editor',
        'institution_manager',
        'content_editor',
        'service_role'
    );
END;
$$ LANGUAGE plpgsql STABLE;

-- Enable Row Level Security across core and sensitive tables
ALTER TABLE institutions ENABLE ROW LEVEL SECURITY;
ALTER TABLE organization_units ENABLE ROW LEVEL SECURITY;
ALTER TABLE researchers ENABLE ROW LEVEL SECURITY;
ALTER TABLE researcher_appointments ENABLE ROW LEVEL SECURITY;
ALTER TABLE researcher_qualifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE research_groups ENABLE ROW LEVEL SECURITY;
ALTER TABLE publications ENABLE ROW LEVEL SECURITY;
ALTER TABLE researcher_publications ENABLE ROW LEVEL SECURITY;
ALTER TABLE candidate_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE collection_sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE collection_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE duplicate_candidates ENABLE ROW LEVEL SECURITY;
ALTER TABLE merge_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE verification_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE profile_claims ENABLE ROW LEVEL SECURITY;
ALTER TABLE correction_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

-- Public Read Policies (Strictly published & non-merged records)
DROP POLICY IF EXISTS pol_institutions_public_select ON institutions;
CREATE POLICY pol_institutions_public_select ON institutions
    FOR SELECT
    USING (visibility = 'published' OR brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_institutions_admin_all ON institutions;
CREATE POLICY pol_institutions_admin_all ON institutions
    FOR ALL
    USING (brd_is_admin_or_editor())
    WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_org_units_public_select ON organization_units;
CREATE POLICY pol_org_units_public_select ON organization_units
    FOR SELECT
    USING (is_active = TRUE OR brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_org_units_admin_all ON organization_units;
CREATE POLICY pol_org_units_admin_all ON organization_units
    FOR ALL
    USING (brd_is_admin_or_editor())
    WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_researchers_public_select ON researchers;
CREATE POLICY pol_researchers_public_select ON researchers
    FOR SELECT
    USING ((visibility = 'published' AND merged_into_id IS NULL) OR brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_researchers_admin_all ON researchers;
CREATE POLICY pol_researchers_admin_all ON researchers
    FOR ALL
    USING (brd_is_admin_or_editor())
    WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_appointments_public_select ON researcher_appointments;
CREATE POLICY pol_appointments_public_select ON researcher_appointments
    FOR SELECT
    USING (
        EXISTS (
            SELECT 1 FROM researchers r
            WHERE r.id = researcher_appointments.researcher_id
              AND r.visibility = 'published'
              AND r.merged_into_id IS NULL
        )
        OR brd_is_admin_or_editor()
    );

DROP POLICY IF EXISTS pol_appointments_admin_all ON researcher_appointments;
CREATE POLICY pol_appointments_admin_all ON researcher_appointments
    FOR ALL
    USING (brd_is_admin_or_editor())
    WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_qualifications_public_select ON researcher_qualifications;
CREATE POLICY pol_qualifications_public_select ON researcher_qualifications
    FOR SELECT
    USING (
        EXISTS (
            SELECT 1 FROM researchers r
            WHERE r.id = researcher_qualifications.researcher_id
              AND r.visibility = 'published'
              AND r.merged_into_id IS NULL
        )
        OR brd_is_admin_or_editor()
    );

DROP POLICY IF EXISTS pol_qualifications_admin_all ON researcher_qualifications;
CREATE POLICY pol_qualifications_admin_all ON researcher_qualifications
    FOR ALL
    USING (brd_is_admin_or_editor())
    WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_research_groups_public_select ON research_groups;
CREATE POLICY pol_research_groups_public_select ON research_groups
    FOR SELECT
    USING (visibility = 'published' OR brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_research_groups_admin_all ON research_groups;
CREATE POLICY pol_research_groups_admin_all ON research_groups
    FOR ALL
    USING (brd_is_admin_or_editor())
    WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_publications_public_select ON publications;
CREATE POLICY pol_publications_public_select ON publications
    FOR SELECT
    USING (visibility = 'published' OR brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_publications_admin_all ON publications;
CREATE POLICY pol_publications_admin_all ON publications
    FOR ALL
    USING (brd_is_admin_or_editor())
    WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_res_pubs_public_select ON researcher_publications;
CREATE POLICY pol_res_pubs_public_select ON researcher_publications
    FOR SELECT
    USING (is_approved = TRUE OR brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_res_pubs_admin_all ON researcher_publications;
CREATE POLICY pol_res_pubs_admin_all ON researcher_publications
    FOR ALL
    USING (brd_is_admin_or_editor())
    WITH CHECK (brd_is_admin_or_editor());

-- Verification summary records are inspectable on public entities, editable only by admins/editors
DROP POLICY IF EXISTS pol_verifications_public_select ON verification_records;
CREATE POLICY pol_verifications_public_select ON verification_records
    FOR SELECT
    USING (TRUE);

DROP POLICY IF EXISTS pol_verifications_admin_write ON verification_records;
CREATE POLICY pol_verifications_admin_write ON verification_records
    FOR ALL
    USING (brd_is_admin_or_editor())
    WITH CHECK (brd_is_admin_or_editor());

-- Strictly Administrative Tables (Candidate Queue, Sources, Jobs, Duplicates, Merges, Users, Audit Logs)
DROP POLICY IF EXISTS pol_candidates_admin_only ON candidate_records;
CREATE POLICY pol_candidates_admin_only ON candidate_records
    FOR ALL USING (brd_is_admin_or_editor()) WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_sources_admin_only ON collection_sources;
CREATE POLICY pol_sources_admin_only ON collection_sources
    FOR ALL USING (brd_is_admin_or_editor()) WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_jobs_admin_only ON collection_jobs;
CREATE POLICY pol_jobs_admin_only ON collection_jobs
    FOR ALL USING (brd_is_admin_or_editor()) WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_duplicates_admin_only ON duplicate_candidates;
CREATE POLICY pol_duplicates_admin_only ON duplicate_candidates
    FOR ALL USING (brd_is_admin_or_editor()) WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_merges_admin_only ON merge_history;
CREATE POLICY pol_merges_admin_only ON merge_history
    FOR ALL USING (brd_is_admin_or_editor()) WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_users_admin_only ON users;
CREATE POLICY pol_users_admin_only ON users
    FOR ALL USING (brd_is_admin_or_editor()) WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_audit_admin_only ON audit_logs;
CREATE POLICY pol_audit_admin_only ON audit_logs
    FOR ALL USING (brd_is_admin_or_editor()) WITH CHECK (brd_is_admin_or_editor());

-- Public submission allowed for Profile Claims & Correction Requests, reading restricted to Admin
DROP POLICY IF EXISTS pol_claims_public_insert ON profile_claims;
CREATE POLICY pol_claims_public_insert ON profile_claims
    FOR INSERT WITH CHECK (TRUE);

DROP POLICY IF EXISTS pol_claims_admin_all ON profile_claims;
CREATE POLICY pol_claims_admin_all ON profile_claims
    FOR ALL USING (brd_is_admin_or_editor()) WITH CHECK (brd_is_admin_or_editor());

DROP POLICY IF EXISTS pol_corrections_public_insert ON correction_requests;
CREATE POLICY pol_corrections_public_insert ON correction_requests
    FOR INSERT WITH CHECK (TRUE);

DROP POLICY IF EXISTS pol_corrections_admin_all ON correction_requests;
CREATE POLICY pol_corrections_admin_all ON correction_requests
    FOR ALL USING (brd_is_admin_or_editor()) WITH CHECK (brd_is_admin_or_editor());

COMMIT;
