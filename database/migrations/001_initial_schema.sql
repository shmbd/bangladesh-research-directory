-- ==============================================================================
-- Bangladesh Research Directory (BRD)
-- Migration 001: Core Relational Schema, Full-Text Search & Governance Tables
-- Compatible with PostgreSQL 15+ and Supabase Managed PostgreSQL
-- ==============================================================================

BEGIN;

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
CREATE EXTENSION IF NOT EXISTS "unaccent";

-- ------------------------------------------------------------------------------
-- 1. Enumerated Domain Types
-- ------------------------------------------------------------------------------
DO $$ BEGIN
    CREATE TYPE institution_category AS ENUM (
        'public_university',
        'private_university',
        'agricultural_veterinary_university',
        'medical_university_institution',
        'government_research_institute',
        'independent_research_organization',
        'international_research_organization',
        'specialized_scientific_technical',
        'university_research_centre'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE verification_status AS ENUM (
        'verified',
        'partially_verified',
        'unverified',
        'pending_review',
        'disputed',
        'inactive',
        'archived'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE record_visibility AS ENUM (
        'draft',
        'pending_approval',
        'published',
        'rejected',
        'archived'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE user_role AS ENUM (
        'super_admin',
        'data_admin',
        'verification_editor',
        'institution_manager',
        'content_editor',
        'researcher',
        'public_visitor'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE org_unit_type AS ENUM (
        'faculty',
        'school',
        'institute',
        'division',
        'department',
        'research_centre',
        'laboratory',
        'unit'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE match_outcome AS ENUM (
        'auto_match',
        'possible_duplicate',
        'new_candidate'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- ------------------------------------------------------------------------------
-- 2. Schema Migrations Tracking & Utility Triggers
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS schema_migrations (
    version VARCHAR(128) PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    checksum VARCHAR(128)
);

CREATE OR REPLACE FUNCTION trigger_set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- ------------------------------------------------------------------------------
-- 3. Reference Tables: Standardized Researcher Categories & Scientific Taxonomy
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS researcher_categories (
    slug VARCHAR(80) PRIMARY KEY,
    name VARCHAR(160) NOT NULL UNIQUE,
    group_name VARCHAR(80) NOT NULL,
    rank_order INT NOT NULL DEFAULT 100,
    is_faculty BOOLEAN NOT NULL DEFAULT FALSE,
    is_scientific_cadre BOOLEAN NOT NULL DEFAULT FALSE,
    is_early_career_or_trainee BOOLEAN NOT NULL DEFAULT FALSE,
    aliases TEXT[] NOT NULL DEFAULT '{}',
    description TEXT
);

CREATE TABLE IF NOT EXISTS disciplines (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug VARCHAR(120) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    parent_id UUID REFERENCES disciplines(id) ON DELETE SET NULL,
    level INT NOT NULL DEFAULT 1,
    description TEXT,
    keywords TEXT[] NOT NULL DEFAULT '{}',
    alternative_names TEXT[] NOT NULL DEFAULT '{}',
    openalex_concept_id VARCHAR(120),
    sort_order INT NOT NULL DEFAULT 100,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_disciplines_parent ON disciplines(parent_id);
CREATE INDEX IF NOT EXISTS idx_disciplines_keywords ON disciplines USING GIN (keywords);

-- ------------------------------------------------------------------------------
-- 4. Institutional Registry & Flexible Organizational Hierarchy
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS institutions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug VARCHAR(200) NOT NULL UNIQUE,
    official_name VARCHAR(350) NOT NULL,
    short_name VARCHAR(80),
    alternative_names TEXT[] NOT NULL DEFAULT '{}',
    bengali_name VARCHAR(350),
    category institution_category NOT NULL,
    ownership_status VARCHAR(120) NOT NULL DEFAULT 'Public',
    administrative_status VARCHAR(160),
    governing_body VARCHAR(200),
    official_website TEXT,
    staff_directory_urls TEXT[] NOT NULL DEFAULT '{}',
    email_domains TEXT[] NOT NULL DEFAULT '{}',
    address TEXT,
    city VARCHAR(120),
    district VARCHAR(120),
    division VARCHAR(80),
    postal_code VARCHAR(32),
    country_code CHAR(2) NOT NULL DEFAULT 'BD',
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    established_year INT,
    parent_institution_id UUID REFERENCES institutions(id) ON DELETE SET NULL,
    ror_id VARCHAR(120) UNIQUE,
    openalex_id VARCHAR(120),
    grid_id VARCHAR(80),
    isni VARCHAR(80),
    wikidata_id VARCHAR(64),
    collection_config JSONB NOT NULL DEFAULT '{}'::jsonb,
    verification_status verification_status NOT NULL DEFAULT 'unverified',
    visibility record_visibility NOT NULL DEFAULT 'published',
    verified_at TIMESTAMPTZ,
    last_checked_at TIMESTAMPTZ,
    provenance_source VARCHAR(120),
    notes TEXT,
    search_vector TSVECTOR,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_institutions_category ON institutions(category);
CREATE INDEX IF NOT EXISTS idx_institutions_division ON institutions(division);
CREATE INDEX IF NOT EXISTS idx_institutions_city ON institutions(city);
CREATE INDEX IF NOT EXISTS idx_institutions_parent ON institutions(parent_institution_id);
CREATE INDEX IF NOT EXISTS idx_institutions_visibility ON institutions(visibility);
CREATE INDEX IF NOT EXISTS idx_institutions_verification ON institutions(verification_status);
CREATE INDEX IF NOT EXISTS idx_institutions_search ON institutions USING GIN (search_vector);
CREATE INDEX IF NOT EXISTS idx_institutions_name_trgm ON institutions USING GIN (official_name gin_trgm_ops);

CREATE OR REPLACE FUNCTION institutions_search_vector_update()
RETURNS TRIGGER AS $$
BEGIN
    NEW.search_vector :=
        setweight(to_tsvector('english', coalesce(NEW.official_name, '')), 'A') ||
        setweight(to_tsvector('english', coalesce(NEW.short_name, '')), 'A') ||
        setweight(to_tsvector('english', array_to_string(NEW.alternative_names, ' ')), 'B') ||
        setweight(to_tsvector('english', coalesce(NEW.city, '') || ' ' || coalesce(NEW.division, '')), 'C') ||
        setweight(to_tsvector('english', coalesce(NEW.administrative_status, '')), 'D');
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_institutions_search_vector ON institutions;
CREATE TRIGGER trg_institutions_search_vector
BEFORE INSERT OR UPDATE ON institutions
FOR EACH ROW EXECUTE FUNCTION institutions_search_vector_update();

DROP TRIGGER IF EXISTS trg_institutions_updated_at ON institutions;
CREATE TRIGGER trg_institutions_updated_at
BEFORE UPDATE ON institutions
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- Flexible Hierarchy: Faculties -> Schools -> Divisions -> Departments -> Centres -> Labs
CREATE TABLE IF NOT EXISTS organization_units (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    parent_unit_id UUID REFERENCES organization_units(id) ON DELETE SET NULL,
    unit_type org_unit_type NOT NULL DEFAULT 'department',
    name VARCHAR(300) NOT NULL,
    short_name VARCHAR(80),
    code VARCHAR(64),
    primary_discipline_id UUID REFERENCES disciplines(id) ON DELETE SET NULL,
    official_url TEXT,
    staff_directory_url TEXT,
    head_name VARCHAR(200),
    public_contact_email VARCHAR(255),
    location_detail TEXT,
    verification_status verification_status NOT NULL DEFAULT 'unverified',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_checked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (institution_id, unit_type, name)
);

CREATE INDEX IF NOT EXISTS idx_org_units_institution ON organization_units(institution_id);
CREATE INDEX IF NOT EXISTS idx_org_units_parent ON organization_units(parent_unit_id);
CREATE INDEX IF NOT EXISTS idx_org_units_type ON organization_units(unit_type);

-- ------------------------------------------------------------------------------
-- 5. Researchers, Historical Appointments, Qualifications & Research Groups
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS researchers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug VARCHAR(220) NOT NULL UNIQUE,
    full_name VARCHAR(255) NOT NULL,
    preferred_name VARCHAR(255),
    name_variants TEXT[] NOT NULL DEFAULT '{}',
    normalized_name VARCHAR(255) NOT NULL,
    honorific_title VARCHAR(80),
    biography TEXT,
    profile_image_url TEXT,
    profile_image_source_url TEXT,
    current_institution_id UUID REFERENCES institutions(id) ON DELETE SET NULL,
    current_unit_id UUID REFERENCES organization_units(id) ON DELETE SET NULL,
    current_designation VARCHAR(200),
    primary_category_slug VARCHAR(80) REFERENCES researcher_categories(slug) ON DELETE SET NULL,
    primary_discipline_id UUID REFERENCES disciplines(id) ON DELETE SET NULL,
    research_interests TEXT[] NOT NULL DEFAULT '{}',
    expertise_areas TEXT[] NOT NULL DEFAULT '{}',
    keywords TEXT[] NOT NULL DEFAULT '{}',
    -- External Persistent Identifiers
    orcid VARCHAR(32) UNIQUE,
    openalex_author_id VARCHAR(120) UNIQUE,
    scopus_author_id VARCHAR(80),
    wos_researcher_id VARCHAR(80),
    google_scholar_url TEXT,
    institutional_profile_url TEXT,
    personal_website_url TEXT,
    -- Publicly listed official institutional email ONLY (governed by PII sanitizer)
    public_institutional_email VARCHAR(255),
    other_professional_links JSONB NOT NULL DEFAULT '[]'::jsonb,
    city VARCHAR(120),
    division VARCHAR(80),
    is_active_researcher BOOLEAN NOT NULL DEFAULT TRUE,
    publication_count INT NOT NULL DEFAULT 0,
    citation_count INT NOT NULL DEFAULT 0,
    h_index INT,
    latest_publication_year INT,
    -- Verification & Governance
    verification_status verification_status NOT NULL DEFAULT 'unverified',
    identity_verified BOOLEAN NOT NULL DEFAULT FALSE,
    affiliation_verified BOOLEAN NOT NULL DEFAULT FALSE,
    visibility record_visibility NOT NULL DEFAULT 'pending_approval',
    merged_into_id UUID REFERENCES researchers(id) ON DELETE SET NULL,
    last_verified_at TIMESTAMPTZ,
    last_checked_at TIMESTAMPTZ,
    last_synced_at TIMESTAMPTZ,
    next_reverification_due DATE,
    provenance_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    search_vector TSVECTOR,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_researchers_institution ON researchers(current_institution_id);
CREATE INDEX IF NOT EXISTS idx_researchers_unit ON researchers(current_unit_id);
CREATE INDEX IF NOT EXISTS idx_researchers_category ON researchers(primary_category_slug);
CREATE INDEX IF NOT EXISTS idx_researchers_discipline ON researchers(primary_discipline_id);
CREATE INDEX IF NOT EXISTS idx_researchers_verification ON researchers(verification_status);
CREATE INDEX IF NOT EXISTS idx_researchers_visibility ON researchers(visibility);
CREATE INDEX IF NOT EXISTS idx_researchers_merged_into ON researchers(merged_into_id);
CREATE INDEX IF NOT EXISTS idx_researchers_search ON researchers USING GIN (search_vector);
CREATE INDEX IF NOT EXISTS idx_researchers_name_trgm ON researchers USING GIN (normalized_name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_researchers_keywords ON researchers USING GIN (keywords);
CREATE INDEX IF NOT EXISTS idx_researchers_interests ON researchers USING GIN (research_interests);

CREATE OR REPLACE FUNCTION researchers_search_vector_update()
RETURNS TRIGGER AS $$
BEGIN
    NEW.search_vector :=
        setweight(to_tsvector('english', coalesce(NEW.full_name, '')), 'A') ||
        setweight(to_tsvector('english', coalesce(NEW.preferred_name, '') || ' ' || array_to_string(NEW.name_variants, ' ')), 'A') ||
        setweight(to_tsvector('english', array_to_string(NEW.research_interests, ' ') || ' ' || array_to_string(NEW.expertise_areas, ' ')), 'B') ||
        setweight(to_tsvector('english', array_to_string(NEW.keywords, ' ') || ' ' || coalesce(NEW.current_designation, '')), 'B') ||
        setweight(to_tsvector('english', coalesce(NEW.biography, '')), 'C');
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_researchers_search_vector ON researchers;
CREATE TRIGGER trg_researchers_search_vector
BEFORE INSERT OR UPDATE ON researchers
FOR EACH ROW EXECUTE FUNCTION researchers_search_vector_update();

DROP TRIGGER IF EXISTS trg_researchers_updated_at ON researchers;
CREATE TRIGGER trg_researchers_updated_at
BEFORE UPDATE ON researchers
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- Future-ready Semantic Embedding Store (compatible with pgvector upgrade or cosine float array)
CREATE TABLE IF NOT EXISTS researcher_semantic_embeddings (
    researcher_id UUID PRIMARY KEY REFERENCES researchers(id) ON DELETE CASCADE,
    model_name VARCHAR(120) NOT NULL,
    dimensions INT NOT NULL,
    embedding DOUBLE PRECISION[] NOT NULL,
    source_text_hash VARCHAR(64),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Historical & Current Employment Records (NEVER overwrite previous affiliations)
CREATE TABLE IF NOT EXISTS researcher_appointments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    researcher_id UUID NOT NULL REFERENCES researchers(id) ON DELETE CASCADE,
    institution_id UUID REFERENCES institutions(id) ON DELETE SET NULL,
    institution_name_raw VARCHAR(350) NOT NULL,
    unit_id UUID REFERENCES organization_units(id) ON DELETE SET NULL,
    unit_name_raw VARCHAR(300),
    designation VARCHAR(200) NOT NULL,
    category_slug VARCHAR(80) REFERENCES researcher_categories(slug) ON DELETE SET NULL,
    employment_category VARCHAR(100) NOT NULL DEFAULT 'Academic / Research',
    is_current BOOLEAN NOT NULL DEFAULT TRUE,
    is_primary BOOLEAN NOT NULL DEFAULT TRUE,
    start_date DATE,
    start_year INT,
    end_date DATE,
    end_year INT,
    verification_status verification_status NOT NULL DEFAULT 'unverified',
    evidence_url TEXT,
    source_provider VARCHAR(80),
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_appointments_researcher ON researcher_appointments(researcher_id);
CREATE INDEX IF NOT EXISTS idx_appointments_institution ON researcher_appointments(institution_id);
CREATE INDEX IF NOT EXISTS idx_appointments_current ON researcher_appointments(is_current);

-- Academic Qualifications (PhD, Master's, Bachelor's, Medical/Professional)
CREATE TABLE IF NOT EXISTS researcher_qualifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    researcher_id UUID NOT NULL REFERENCES researchers(id) ON DELETE CASCADE,
    degree_level VARCHAR(64) NOT NULL, -- PhD, MPhil, Masters, Bachelors, MBBS/MD, Postdoc, Diploma, Other
    degree_title VARCHAR(200) NOT NULL,
    subject VARCHAR(250),
    awarding_institution VARCHAR(350) NOT NULL,
    awarding_country VARCHAR(100),
    start_year INT,
    graduation_year INT,
    thesis_title TEXT,
    verification_status verification_status NOT NULL DEFAULT 'unverified',
    source_url TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_qualifications_researcher ON researcher_qualifications(researcher_id);

-- Multi-discipline associations
CREATE TABLE IF NOT EXISTS researcher_disciplines (
    researcher_id UUID NOT NULL REFERENCES researchers(id) ON DELETE CASCADE,
    discipline_id UUID NOT NULL REFERENCES disciplines(id) ON DELETE CASCADE,
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    confidence NUMERIC(4,3) NOT NULL DEFAULT 1.000,
    assigned_source VARCHAR(80) DEFAULT 'manual',
    PRIMARY KEY (researcher_id, discipline_id)
);

CREATE INDEX IF NOT EXISTS idx_researcher_disciplines_disc ON researcher_disciplines(discipline_id);

-- Research Groups & Laboratories
CREATE TABLE IF NOT EXISTS research_groups (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug VARCHAR(200) NOT NULL UNIQUE,
    name VARCHAR(300) NOT NULL,
    short_name VARCHAR(80),
    institution_id UUID NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    unit_id UUID REFERENCES organization_units(id) ON DELETE SET NULL,
    lead_researcher_id UUID REFERENCES researchers(id) ON DELETE SET NULL,
    primary_discipline_id UUID REFERENCES disciplines(id) ON DELETE SET NULL,
    description TEXT,
    website_url TEXT,
    focus_areas TEXT[] NOT NULL DEFAULT '{}',
    keywords TEXT[] NOT NULL DEFAULT '{}',
    established_year INT,
    verification_status verification_status NOT NULL DEFAULT 'unverified',
    visibility record_visibility NOT NULL DEFAULT 'published',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS research_group_members (
    research_group_id UUID NOT NULL REFERENCES research_groups(id) ON DELETE CASCADE,
    researcher_id UUID NOT NULL REFERENCES researchers(id) ON DELETE CASCADE,
    role VARCHAR(100) NOT NULL DEFAULT 'Member',
    joined_year INT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (research_group_id, researcher_id)
);

-- Research Projects
CREATE TABLE IF NOT EXISTS research_projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    summary TEXT,
    funding_agency VARCHAR(255),
    grant_reference VARCHAR(120),
    institution_id UUID REFERENCES institutions(id) ON DELETE SET NULL,
    principal_investigator_id UUID REFERENCES researchers(id) ON DELETE SET NULL,
    primary_discipline_id UUID REFERENCES disciplines(id) ON DELETE SET NULL,
    start_year INT,
    end_year INT,
    status VARCHAR(50) NOT NULL DEFAULT 'Active',
    project_url TEXT,
    keywords TEXT[] NOT NULL DEFAULT '{}',
    verification_status verification_status NOT NULL DEFAULT 'unverified',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS research_project_members (
    project_id UUID NOT NULL REFERENCES research_projects(id) ON DELETE CASCADE,
    researcher_id UUID NOT NULL REFERENCES researchers(id) ON DELETE CASCADE,
    role VARCHAR(100) NOT NULL DEFAULT 'Co-Investigator',
    PRIMARY KEY (project_id, researcher_id)
);

-- ------------------------------------------------------------------------------
-- 6. Separate Publication Database & Historical Affiliation Separation
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS publications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title TEXT NOT NULL,
    normalized_title TEXT NOT NULL,
    doi VARCHAR(255) UNIQUE,
    pmid VARCHAR(64) UNIQUE,
    pmcid VARCHAR(64),
    openalex_work_id VARCHAR(128) UNIQUE,
    external_id VARCHAR(255),
    journal_name VARCHAR(350),
    publisher VARCHAR(250),
    issn VARCHAR(32),
    publication_date DATE,
    publication_year INT,
    publication_type VARCHAR(64) NOT NULL DEFAULT 'journal_article',
    abstract TEXT,
    abstract_permitted BOOLEAN NOT NULL DEFAULT TRUE,
    authors_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    affiliations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    collaborator_countries TEXT[] NOT NULL DEFAULT '{}',
    has_international_collaboration BOOLEAN NOT NULL DEFAULT FALSE,
    primary_discipline_id UUID REFERENCES disciplines(id) ON DELETE SET NULL,
    citation_count INT NOT NULL DEFAULT 0,
    is_open_access BOOLEAN NOT NULL DEFAULT FALSE,
    source_provider VARCHAR(64) NOT NULL, -- openalex, crossref, pubmed, orcid, manual
    landing_page_url TEXT,
    visibility record_visibility NOT NULL DEFAULT 'published',
    search_vector TSVECTOR,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_publications_year ON publications(publication_year DESC);
CREATE INDEX IF NOT EXISTS idx_publications_type ON publications(publication_type);
CREATE INDEX IF NOT EXISTS idx_publications_discipline ON publications(primary_discipline_id);
CREATE INDEX IF NOT EXISTS idx_publications_search ON publications USING GIN (search_vector);
CREATE INDEX IF NOT EXISTS idx_publications_title_trgm ON publications USING GIN (normalized_title gin_trgm_ops);

CREATE OR REPLACE FUNCTION publications_search_vector_update()
RETURNS TRIGGER AS $$
BEGIN
    NEW.search_vector :=
        setweight(to_tsvector('english', coalesce(NEW.title, '')), 'A') ||
        setweight(to_tsvector('english', coalesce(NEW.journal_name, '') || ' ' || coalesce(NEW.doi, '')), 'B') ||
        setweight(to_tsvector('english', coalesce(NEW.abstract, '')), 'C');
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_publications_search_vector ON publications;
CREATE TRIGGER trg_publications_search_vector
BEFORE INSERT OR UPDATE ON publications
FOR EACH ROW EXECUTE FUNCTION publications_search_vector_update();

-- Links publications to researchers while explicitly preserving HISTORICAL publication affiliation
CREATE TABLE IF NOT EXISTS researcher_publications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    researcher_id UUID NOT NULL REFERENCES researchers(id) ON DELETE CASCADE,
    publication_id UUID NOT NULL REFERENCES publications(id) ON DELETE CASCADE,
    author_position INT,
    total_authors INT,
    author_position_label VARCHAR(40), -- first, middle, last, single
    is_corresponding BOOLEAN NOT NULL DEFAULT FALSE,
    historical_affiliation_raw TEXT,
    historical_institution_id UUID REFERENCES institutions(id) ON DELETE SET NULL,
    match_method VARCHAR(64) NOT NULL DEFAULT 'orcid_exact',
    match_confidence NUMERIC(4,3) NOT NULL DEFAULT 1.000,
    verification_status verification_status NOT NULL DEFAULT 'verified',
    is_approved BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (researcher_id, publication_id)
);

CREATE INDEX IF NOT EXISTS idx_res_pubs_researcher ON researcher_publications(researcher_id);
CREATE INDEX IF NOT EXISTS idx_res_pubs_publication ON researcher_publications(publication_id);
CREATE INDEX IF NOT EXISTS idx_res_pubs_hist_inst ON researcher_publications(historical_institution_id);

-- ------------------------------------------------------------------------------
-- 7. Users, RBAC, MFA & System Configuration
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    role user_role NOT NULL DEFAULT 'researcher',
    managed_institution_id UUID REFERENCES institutions(id) ON DELETE SET NULL,
    claimed_researcher_id UUID REFERENCES researchers(id) ON DELETE SET NULL,
    mfa_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    mfa_secret VARCHAR(128),
    mfa_verified_at TIMESTAMPTZ,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS system_configs (
    key VARCHAR(120) PRIMARY KEY,
    value JSONB NOT NULL,
    category VARCHAR(64) NOT NULL DEFAULT 'general',
    description TEXT,
    updated_by UUID REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ------------------------------------------------------------------------------
-- 8. Automated Data Collection Source Registry, Jobs & Candidate Queue
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS collection_sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID REFERENCES institutions(id) ON DELETE CASCADE,
    unit_id UUID REFERENCES organization_units(id) ON DELETE SET NULL,
    source_name VARCHAR(255) NOT NULL,
    source_url TEXT NOT NULL,
    source_type VARCHAR(64) NOT NULL, -- faculty_directory, staff_directory, annual_report_pdf, scholarly_api, institutional_repo
    extraction_method VARCHAR(64) NOT NULL, -- html_bs4, js_playwright, pdf_extract, api_openalex, api_orcid, api_crossref, api_pubmed, api_ror
    selector_config JSONB NOT NULL DEFAULT '{}'::jsonb,
    collection_frequency VARCHAR(32) NOT NULL DEFAULT 'monthly', -- daily, weekly, monthly, manual
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_checked_at TIMESTAMPTZ,
    last_successful_collection TIMESTAMPTZ,
    last_content_hash VARCHAR(128),
    last_http_status INT,
    collection_status VARCHAR(40) NOT NULL DEFAULT 'idle', -- idle, running, healthy, structure_changed, error
    consecutive_failures INT NOT NULL DEFAULT 0,
    error_logs JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sources_institution ON collection_sources(institution_id);
CREATE INDEX IF NOT EXISTS idx_sources_status ON collection_sources(collection_status);

CREATE TABLE IF NOT EXISTS collection_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id UUID REFERENCES collection_sources(id) ON DELETE SET NULL,
    institution_id UUID REFERENCES institutions(id) ON DELETE SET NULL,
    job_type VARCHAR(64) NOT NULL, -- html_collection, pdf_extraction, bulk_import, openalex_sync, orcid_sync, crossref_sync, pubmed_sync, ror_sync, source_monitor
    trigger_mode VARCHAR(32) NOT NULL DEFAULT 'manual',
    triggered_by UUID REFERENCES users(id) ON DELETE SET NULL,
    status VARCHAR(40) NOT NULL DEFAULT 'running', -- queued, running, completed, completed_with_warnings, failed
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    records_fetched INT NOT NULL DEFAULT 0,
    candidates_created INT NOT NULL DEFAULT 0,
    auto_matched_count INT NOT NULL DEFAULT 0,
    possible_duplicates_count INT NOT NULL DEFAULT 0,
    skipped_non_researcher_count INT NOT NULL DEFAULT 0,
    errors_count INT NOT NULL DEFAULT 0,
    summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    error_logs JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Candidate Records: Staging queue separated from approved public records!
CREATE TABLE IF NOT EXISTS candidate_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id UUID REFERENCES collection_jobs(id) ON DELETE SET NULL,
    source_id UUID REFERENCES collection_sources(id) ON DELETE SET NULL,
    institution_id UUID REFERENCES institutions(id) ON DELETE SET NULL,
    unit_id UUID REFERENCES organization_units(id) ON DELETE SET NULL,
    extracted_name VARCHAR(255) NOT NULL,
    normalized_name VARCHAR(255) NOT NULL,
    extracted_designation VARCHAR(200),
    inferred_category_slug VARCHAR(80) REFERENCES researcher_categories(slug) ON DELETE SET NULL,
    is_classified_researcher BOOLEAN NOT NULL DEFAULT TRUE,
    extracted_department VARCHAR(255),
    extracted_email VARCHAR(255),
    extracted_orcid VARCHAR(32),
    extracted_identifiers JSONB NOT NULL DEFAULT '{}'::jsonb,
    extracted_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    source_url TEXT,
    source_name VARCHAR(255),
    change_type VARCHAR(48) NOT NULL DEFAULT 'new_researcher', -- new_researcher, affiliation_change, designation_change, enrichment_update
    matched_researcher_id UUID REFERENCES researchers(id) ON DELETE SET NULL,
    match_outcome match_outcome NOT NULL DEFAULT 'new_candidate',
    match_score NUMERIC(4,3) NOT NULL DEFAULT 0.000,
    match_signals JSONB NOT NULL DEFAULT '{}'::jsonb,
    conflicting_fields JSONB NOT NULL DEFAULT '{}'::jsonb,
    review_status VARCHAR(40) NOT NULL DEFAULT 'pending_review', -- pending_review, approved_published, merged_into_existing, rejected, non_research_excluded
    reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ,
    review_notes TEXT,
    published_researcher_id UUID REFERENCES researchers(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_candidates_review_status ON candidate_records(review_status);
CREATE INDEX IF NOT EXISTS idx_candidates_institution ON candidate_records(institution_id);
CREATE INDEX IF NOT EXISTS idx_candidates_match_outcome ON candidate_records(match_outcome);

-- ------------------------------------------------------------------------------
-- 9. Duplicate Detection & Reversible Merge History
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS duplicate_candidates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    researcher_a_id UUID NOT NULL REFERENCES researchers(id) ON DELETE CASCADE,
    researcher_b_id UUID NOT NULL REFERENCES researchers(id) ON DELETE CASCADE,
    confidence_score NUMERIC(4,3) NOT NULL,
    outcome match_outcome NOT NULL DEFAULT 'possible_duplicate',
    matching_signals JSONB NOT NULL DEFAULT '{}'::jsonb,
    conflicting_fields JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(32) NOT NULL DEFAULT 'pending', -- pending, merged, dismissed, reverted
    resolved_by UUID REFERENCES users(id) ON DELETE SET NULL,
    resolved_at TIMESTAMPTZ,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (researcher_a_id <> researcher_b_id),
    UNIQUE (researcher_a_id, researcher_b_id)
);

CREATE TABLE IF NOT EXISTS merge_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    surviving_researcher_id UUID NOT NULL REFERENCES researchers(id) ON DELETE CASCADE,
    merged_researcher_id UUID NOT NULL REFERENCES researchers(id) ON DELETE CASCADE,
    surviving_pre_snapshot JSONB NOT NULL,
    merged_pre_snapshot JSONB NOT NULL,
    preserved_identifiers JSONB NOT NULL DEFAULT '{}'::jsonb,
    moved_appointment_ids UUID[] NOT NULL DEFAULT '{}',
    moved_publication_link_ids UUID[] NOT NULL DEFAULT '{}',
    moved_qualification_ids UUID[] NOT NULL DEFAULT '{}',
    merge_reason TEXT,
    merged_by UUID REFERENCES users(id) ON DELETE SET NULL,
    merged_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    is_reverted BOOLEAN NOT NULL DEFAULT FALSE,
    reverted_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reverted_at TIMESTAMPTZ,
    revert_notes TEXT
);

-- ------------------------------------------------------------------------------
-- 10. Evidence-Based Verification System, Claims, Corrections & Audit Trail
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS verification_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_type VARCHAR(40) NOT NULL, -- researcher, institution, appointment, publication, research_group
    entity_id UUID NOT NULL,
    verification_dimension VARCHAR(64) NOT NULL, -- researcher_identity, current_affiliation, designation, department, scholarly_identifiers, publication_records, institutional_status
    previous_status verification_status,
    verification_outcome verification_status NOT NULL,
    evidence_url TEXT,
    source_name VARCHAR(255) NOT NULL,
    observed_information JSONB NOT NULL DEFAULT '{}'::jsonb,
    date_collected TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    verification_date TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reviewer_id UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewer_name VARCHAR(200),
    verification_method VARCHAR(80) NOT NULL, -- official_staff_directory, appointment_document, institutional_confirmation, orcid_verified, ror_verified, editorial_review
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_verifications_entity ON verification_records(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_verifications_date ON verification_records(verification_date DESC);

CREATE TABLE IF NOT EXISTS profile_claims (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    researcher_id UUID REFERENCES researchers(id) ON DELETE SET NULL,
    is_new_registration BOOLEAN NOT NULL DEFAULT FALSE,
    claimant_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    claimant_name VARCHAR(255) NOT NULL,
    institutional_email VARCHAR(255) NOT NULL,
    email_verification_token VARCHAR(128),
    email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    email_verified_at TIMESTAMPTZ,
    orcid_id VARCHAR(32),
    orcid_verified BOOLEAN NOT NULL DEFAULT FALSE,
    institution_id UUID REFERENCES institutions(id) ON DELETE SET NULL,
    institution_name_proposed VARCHAR(350),
    department_name VARCHAR(255),
    designation VARCHAR(200),
    category_slug VARCHAR(80) REFERENCES researcher_categories(slug) ON DELETE SET NULL,
    proposed_profile_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    supporting_evidence_url TEXT,
    notes TEXT,
    status VARCHAR(40) NOT NULL DEFAULT 'pending_review', -- pending_email_verification, pending_review, approved, rejected
    reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ,
    admin_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS correction_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_type VARCHAR(40) NOT NULL, -- researcher, institution, publication
    entity_id UUID NOT NULL,
    requester_name VARCHAR(200) NOT NULL,
    requester_email VARCHAR(255) NOT NULL,
    requester_relationship VARCHAR(80) NOT NULL DEFAULT 'public', -- researcher_self, institution_representative, coauthor, public
    request_type VARCHAR(48) NOT NULL DEFAULT 'factual_correction', -- factual_correction, affiliation_change, duplicate_report, privacy_redaction, status_update
    proposed_changes JSONB NOT NULL DEFAULT '{}'::jsonb,
    description TEXT NOT NULL,
    evidence_url TEXT,
    status VARCHAR(32) NOT NULL DEFAULT 'open', -- open, under_review, approved_applied, rejected
    reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ,
    resolution_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    actor_email VARCHAR(255),
    actor_role VARCHAR(64),
    action VARCHAR(120) NOT NULL,
    entity_type VARCHAR(64) NOT NULL,
    entity_id VARCHAR(128),
    before_state JSONB,
    after_state JSONB,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_entity ON audit_logs(entity_type, entity_id);

COMMIT;
