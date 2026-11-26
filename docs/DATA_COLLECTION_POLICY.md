# Data Collection & Scholarly Metadata Policy

## 1. Authorized Primary & Scholarly Sources

The Bangladesh Research Directory collects professional academic metadata exclusively from:
1. **Official Public Institutional Websites**: University faculty listings, national research institute staff directories, and publicly published annual reports.
2. **Permitted Open Scholarly Registries**:
   - Research Organization Registry (**ROR v2** — CC0)
   - **ORCID Public API v3.0** (CC0 public data file / public API terms)
   - **Crossref REST API** (Polite Pool with `mailto` identification)
   - **PubMed / NCBI E-utilities** (compliant with NCBI usage guidelines)
   - **OpenAlex API** (CC0 / polite API key configuration)

## 2. Technical & Ethical Collection Rules

- **Strict `robots.txt` & Access Compliance**: `collectors/institutional_collectors.py` and `collectors/scrapy_spider.py` inspect `robots.txt` prior to fetching any institutional page, use polite request intervals, and identify the crawler via `BRD_USER_AGENT`.
- **Zero Circumvention**: Collectors immediately halt upon encountering HTTP `401`/`403` responses, login walls, or anti-bot/CAPTCHA gates. Restricted services are never scraped.
- **Mandatory Staging Queue**: Automated collection jobs write exclusively to `candidate_records` (`review_status = 'pending_review'`). Changes on institutional websites (`structure_changed`) trigger human review rather than automatic publication.
- **Role Filtering**: Administrative, clerical, accounting, and support staff are excluded automatically by `classify_designation()` so non-research personnel are not misclassified as researchers.
