# Bangladesh Research Directory (BRD)
### National Scientists, Researchers & Academicians Database

The **Bangladesh Research Directory (BRD)** is a production-grade national research intelligence platform designed to identify, document, connect, and analyze scientists, researchers, academicians, institutions, departments, laboratories, and scholarly publications across Bangladesh.

---

## Key Capabilities

- **Comprehensive Institutional Registry (`institution_registry/`)**: Covers all **9 mandatory institutional categories** (Public Universities, Private Universities, Agricultural & Veterinary Universities, Medical Universities & Specialized Medical Institutions, Government Research Institutes, Independent Research Organizations, International Research Organizations, Specialized Scientific & Technical Institutions, and University-Affiliated Research Centres), seeded from **ROR API v2** + official Bangladeshi charters.
- **Persistent Researcher Profiles & Historical Integrity**: Unique UUID researcher profiles across **22 standardized researcher categories**, preserving historical employment records (`researcher_appointments`) whenever affiliations change and separating historical paper affiliations (`researcher_publications`) from current employment.
- **Hierarchical Scientific Discipline Taxonomy**: Editable parent/subdiscipline taxonomy covering Biological, Medical, Pharmaceutical, Agricultural, Veterinary, Environmental, Marine, Fisheries, Physical, Engineering, Computer Science & AI, Social Sciences, Economics, Humanities, and Education.
- **Multi-Source Automated Data Collection (`collectors/`)**:
  - Polite `robots.txt`-compliant HTML (`BeautifulSoup`), JS-rendered (`Playwright`), Scrapy spider, and PDF (`pypdf`) institutional staff extractors.
  - Bulk CSV, Excel (`.xlsx`), and JSON importers.
  - Live scholarly API integrations: **OpenAlex**, **ORCID Public API v3.0**, **Crossref**, **PubMed / NCBI E-utilities**, and **ROR v2**.
- **Staging Isolation, Identity Resolution & Reversible Merges (`processing/`)**:
  - Newly collected or imported records are staged in `candidate_records` and **never auto-published**.
  - Non-research administrative/clerical employees are automatically excluded from researcher classification.
  - 3-outcome identity resolution (`auto_match`, `possible_duplicate`, `new_candidate`) — **never merging on name similarity alone** — with lossless JSON snapshots and one-click **Revert Merge** in `merge_history`.
- **Evidence-Based Verification & Governance**: Tracks source URL, observed metadata, verification method, reviewer, and timestamp across 7 verification statuses (`verified`, `partially_verified`, `unverified`, `pending_review`, `disputed`, `inactive`, `archived`) with PostgreSQL Row Level Security (RLS), 7-role RBAC, privileged TOTP MFA, and PII redaction.

---

## Monorepo Structure

```text
bangladesh-research-directory/
├── apps/
│   ├── web/                  # Next.js (App Router, TypeScript, Tailwind CSS) Public Site & 18-Module Admin Console
│   └── api/                  # Python FastAPI REST Backend (/api/v1 & /api/v1/admin)
├── collectors/               # HTML, Playwright, Scrapy, PDF, CSV/XLSX/JSON & Scholarly API clients
├── processing/               # Name/role normalization, PII redaction, identity resolution & publication matching
├── database/
│   └── migrations/           # PostgreSQL schema, Full-Text Search triggers, RLS policies & taxonomy seeds
├── institution_registry/     # Master Bangladesh institutional registry & source configurations
├── workflows/                # Orchestrated collection, enrichment, duplicate scan & integrity workflows
├── .github/workflows/        # CI/CD & weekly/monthly scheduled synchronization workflows
├── scripts/                  # Migration runner, ROR sync, pipeline CLI & encrypted pg_dump backups
├── tests/                    # Automated unit, API, pipeline, merge/unmerge & governance test suite
└── docs/                     # Architecture, API, Deployment, Data Collection & Privacy Policies
```

---

## Quick Start

1. **Configure Environment**:
   ```bash
   cp .env.example .env
   ```
   *(Optional)* Add a free `OPENALEX_API_KEY` from https://openalex.org/settings/api and `NCBI_API_KEY` to `.env` for dedicated scholarly API quotas. When `OPENALEX_API_KEY` is omitted on a rate-limited shared IP, the pipeline transparently reports the OpenAlex budget limit and falls back automatically to **ORCID v3.0 + Crossref + PubMed**.

2. **Apply PostgreSQL Migrations & Seed Verified ROR Institutional Registry**:
   ```bash
   python scripts/migrate.py
   python scripts/sync_ror_bangladesh.py
   ```

3. **Run Live Scholarly Discovery & Sync (Optional)**:
   ```bash
   python scripts/run_pipeline.py initial_live_sync
   ```

4. **Start Backend & Frontend**:
   ```bash
   # Terminal 1 — FastAPI Backend (http://localhost:8000 | Docs: http://localhost:8000/api/docs)
   uvicorn apps.api.main:app --host 0.0.0.0 --port 8000

   # Terminal 2 — Next.js Web & Admin App (http://localhost:3000)
   npm --prefix apps/web run dev
   ```
   Or launch the entire stack via Docker Compose:
   ```bash
   docker compose up --build -d
   ```

---

## Documentation

- [Installation, Supabase & Deployment Guide](docs/INSTALLATION_AND_DEPLOYMENT.md)
- [Public & Administrative REST API v1 Reference](docs/API_DOCUMENTATION.md)
- [Data Collection & Source Licensing Policy](docs/DATA_COLLECTION_POLICY.md)
- [Privacy, Security & Governance Policy](docs/PRIVACY_AND_GOVERNANCE_POLICY.md)
- [Contribution Guidelines](docs/CONTRIBUTING.md)
