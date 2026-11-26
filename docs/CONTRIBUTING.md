# Contribution Guidelines

Thank you for contributing to the **Bangladesh Research Directory (BRD)**.

## Core Engineering & Editorial Rules

1. **Never Fabricate Scholarly Data**: Never commit placeholder researcher names, synthetic publications, or unverified statistics presented as national data.
2. **Never Commit Secrets or Private Exports**: `.env` files, API keys, and database dumps must never be committed to Git.
3. **Preserve Historical Affiliations**: Any code modifying `researcher_appointments` must archive prior appointments (`is_current = FALSE`) rather than overwriting historical employment rows.
4. **Preserve Reversible Merges**: Changes to `processing/identity_resolution.py` must maintain full pre-merge JSON snapshots and pass the merge/revert test suite.
5. **Run Checks Before Submitting a Pull Request**:
   ```bash
   python scripts/migrate.py
   pytest -v
   npm --prefix apps/web run build
   ```
