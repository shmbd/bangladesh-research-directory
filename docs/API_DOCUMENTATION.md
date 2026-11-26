# Public & Administrative REST API Documentation (`v1`)

Interactive Swagger / OpenAPI 3.1 documentation is automatically served at `/api/docs` and `/api/openapi.json`.

## Public Endpoints (`/api/v1`)

All public endpoints enforce sliding-window rate limiting and expose **only** approved records (`visibility = 'published'` and `merged_into_id IS NULL`).

| Method & Path | Description |
| --- | --- |
| `GET /api/v1/health` | Service & PostgreSQL connectivity health check |
| `GET /api/v1/researchers` | Paginated full-text & faceted search (`q`, `institution_id`, `institution_category`, `department`, `category_slug`, `discipline`, `division`, `verification_status`, `has_orcid`, `publication_year`, `sort_by`) |
| `GET /api/v1/researchers/{id_or_slug}` | Complete researcher profile, historical appointments, qualifications, disciplines, publications, groups, projects, and verification provenance |
| `GET /api/v1/institutions` | Paginated institutional registry search (`q`, `category`, `division`, `city`, `verification_status`) |
| `GET /api/v1/institutions/{id_or_slug}` | Institution details, affiliated research centres, organizational units, research groups, researchers, and publications |
| `GET /api/v1/institutions/{id_or_slug}/researchers` | Paginated researchers affiliated with the specified institution |
| `GET /api/v1/departments` | Searchable faculties, schools, divisions, departments, centres, and laboratories |
| `GET /api/v1/disciplines` | Hierarchical scientific discipline taxonomy tree and counts |
| `GET /api/v1/categories` | All 22 standardized researcher categories |
| `GET /api/v1/publications` | Deduplicated publication search (`q`, `year`, `publication_type`, `discipline`, `institution_id`, `international_only`) |
| `GET /api/v1/research-groups` | Registered research groups and laboratories |
| `GET /api/v1/collaborations` | Co-authorship edges and international partner country counts |
| `GET /api/v1/statistics` | National Research Intelligence metrics (explicitly separating `database_counts` from `national_reference_context`) |
| `GET /api/v1/orcid-preview/{orcid}` | Live preview of public ORCID v3.0 record for self-registration |
| `POST /api/v1/profile-claims` | Submit researcher profile ownership claim or new self-registration |
| `POST /api/v1/profile-claims/{id}/verify-email` | Confirm institutional email verification token |
| `POST /api/v1/corrections` | Submit factual correction, duplicate report, or privacy redaction request |

## Authentication & Administrative Endpoints (`/api/v1/auth` & `/api/v1/admin`)

Protected by Bearer JWT + 7-role RBAC (`super_admin`, `data_admin`, `verification_editor`, `institution_manager`, `content_editor`, `researcher`, `public_visitor`) and TOTP MFA:

- `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `POST /api/v1/auth/mfa/setup`, `POST /api/v1/auth/mfa/enable`
- `/api/v1/admin/overview`, `/institutions`, `/departments`, `/researchers`, `/researchers/{id}/change-affiliation`, `/researchers/{id}/enrich`, `/imports/upload`, `/publications/import-doi`, `/disciplines`, `/sources`, `/jobs`, `/candidates`, `/duplicates`, `/merges/{id}/revert`, `/verification-queue`, `/verifications`, `/profile-claims`, `/corrections`, `/research-groups`, `/data-quality`, `/export/researchers`, `/audit-logs`, `/users`, `/system-configs`.
