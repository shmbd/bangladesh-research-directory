# Installation, Supabase & Deployment Guide

## 1. Prerequisites

- **PostgreSQL 15+** (local server, Docker container, or **Supabase** managed PostgreSQL)
- **Python 3.11+**
- **Node.js 20+** and `npm`

## 2. Environment Variables (`.env`)

Copy `.env.example` to `.env`:

| Variable | Required | Description |
| --- | --- | --- |
| `DATABASE_URL` | Yes | PostgreSQL connection string (`postgresql://user:pass@host:5432/db`) |
| `JWT_SECRET_KEY` | Yes | Cryptographic secret (64+ hex characters in production) |
| `BOOTSTRAP_ADMIN_EMAIL` | Yes | Initial `super_admin` email created on first startup |
| `BOOTSTRAP_ADMIN_PASSWORD` | Yes | Initial `super_admin` password (change immediately & enable TOTP MFA) |
| `REQUIRE_ADMIN_MFA` | Recommended | Enforces TOTP verification on MFA-enrolled admin accounts |
| `BRD_CONTACT_EMAIL` | Recommended | Polite-pool contact email sent in Crossref/OpenAlex/PubMed User-Agent |
| `OPENALEX_API_KEY` | Optional | Free OpenAlex API key (`https://openalex.org/settings/api`) to avoid shared IP unauthenticated budget limits |
| `NCBI_API_KEY` | Optional | Increases PubMed E-utilities rate limit from 3 req/s to 10 req/s |
| `ORCID_CLIENT_ID` / `ORCID_CLIENT_SECRET` | Optional | Only required if upgrading from ORCID Public API v3.0 to OAuth redirect sign-in |
| `BACKUP_ENCRYPTION_KEY` | Optional | Passphrase used by `scripts/backup_db.py` to encrypt `pg_dump` backups with AES-256-CBC |

## 3. Supabase Deployment

BRD migrations (`database/migrations/001_initial_schema.sql`, `002_rls_and_policies.sql`, `003_seed_taxonomy_and_categories.sql`) are fully compatible with **Supabase**:

1. Create a new Supabase project and copy the **Transaction / Session Pooler or Direct PostgreSQL URI** into `DATABASE_URL`.
2. Run:
   ```bash
   python scripts/migrate.py
   python scripts/sync_ror_bangladesh.py
   ```
3. `002_rls_and_policies.sql` enables Row Level Security (RLS) across all tables and inspects both FastAPI's `app.current_user_role` session variable and Supabase's `request.jwt.claims` JSON so public queries can only ever read `visibility = 'published'` records.

## 4. Docker Compose Production Deployment

```bash
cp .env.example .env
docker compose up --build -d
```

- PostgreSQL 16 runs with persistent volume `brd_pgdata`.
- FastAPI (`brd-api`) runs migrations automatically on startup and serves `/api/v1` + `/api/docs`.
- Next.js (`brd-web`) serves the public website and `/admin` console on port `3000` behind your TLS reverse proxy (Caddy / Nginx / Cloudflare).

## 5. Automated Backups

Schedule `python scripts/backup_db.py` via cron or systemd timer:
```bash
BACKUP_ENCRYPTION_KEY="your-strong-passphrase" python scripts/backup_db.py
```
Backups are stored in `backups/` (gitignored) as `.sql.gz` or `.sql.gz.enc`.
