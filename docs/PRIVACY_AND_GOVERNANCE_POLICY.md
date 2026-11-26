# Privacy, Security & Data Governance Policy

## 1. Scope of Collected Information

BRD processes only **publicly listed professional and scholarly metadata** (name, academic designation, institutional affiliation, academic degrees, research disciplines, scholarly identifiers, and peer-reviewed publications) or information voluntarily submitted by researchers with institutional email verification.

## 2. Prohibited Personal & Sensitive Data

In accordance with Bangladesh data protection principles and international scholarly registry standards, BRD **never collects or exposes**:
- Personal mobile or residential telephone numbers
- Home or private residential addresses
- National Identification Numbers (NID), passport numbers, or financial identifiers
- Personal webmail addresses (`gmail.com`, `yahoo.com`, `outlook.com`, `hotmail.com`, `icloud.com`, etc.)

`processing/normalization.py` enforces automated regex redaction (`redact_sensitive_pii_text`) and domain filtering (`validate_public_institutional_email`) before any record enters PostgreSQL.

## 3. Security Controls

- **Row Level Security (RLS)**: Enforced in PostgreSQL (`002_rls_and_policies.sql`) so public database sessions can read only approved `published` records.
- **Role-Based Access Control & Admin MFA**: 7 distinct roles with TOTP 2FA support for privileged accounts.
- **Immutable Audit Trail**: Every administrative creation, edit, candidate approval, profile merge, merge reversal, verification decision, and dataset export is logged in `audit_logs`.
- **Right to Correction & Redaction**: Researchers and institutional representatives can submit correction or redaction requests via `POST /api/v1/corrections` or the button on every profile page.
