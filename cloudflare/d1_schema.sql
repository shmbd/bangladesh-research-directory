-- ==============================================================================
-- Bangladesh Research Directory — Cloudflare D1 Edge Persistence Schema
-- Apply with: npx wrangler d1 execute brd-edge-db --remote --file=cloudflare/d1_schema.sql
-- ==============================================================================

CREATE TABLE IF NOT EXISTS profile_claims (
    id TEXT PRIMARY KEY,
    researcher_id TEXT,
    is_new_registration INTEGER NOT NULL DEFAULT 0,
    claimant_name TEXT NOT NULL,
    institutional_email TEXT NOT NULL,
    orcid_id TEXT,
    institution_name TEXT,
    department_name TEXT,
    designation TEXT,
    research_interests TEXT,
    biography TEXT,
    supporting_evidence_url TEXT,
    status TEXT NOT NULL DEFAULT 'pending_review',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS correction_requests (
    id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    requester_name TEXT NOT NULL,
    requester_email TEXT NOT NULL,
    request_type TEXT NOT NULL,
    description TEXT NOT NULL,
    evidence_url TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS candidate_records (
    id TEXT PRIMARY KEY,
    extracted_name TEXT NOT NULL,
    extracted_designation TEXT,
    institution_name TEXT,
    extracted_orcid TEXT,
    source_name TEXT NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'pending_review',
    created_at TEXT NOT NULL
);
