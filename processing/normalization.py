"""
Normalization, Researcher Category Classification, and PII Governance Sanitizer.

Handles Bangladeshi academic naming conventions (Md./Mohammad/Muhammad, Mst.,
honorific prefixes/suffixes), classifies research vs non-research roles into the
22 standardized BRD categories, validates persistent identifiers (ORCID, DOI),
and enforces data protection rules (blocking personal emails, phone numbers, NIDs).
"""
from __future__ import annotations

import re
from typing import Any

HONORIFIC_PREFIXES = [
    r"^emeritus\s+prof(?:essor)?\.?\s+",
    r"^selection\s+grade\s+prof(?:essor)?\.?\s+",
    r"^prof(?:essor)?\.?\s+dr\.?\s+",
    r"^dr\.?\s+prof(?:essor)?\.?\s+",
    r"^assoc(?:iate)?\.?\s+prof(?:essor)?\.?\s+",
    r"^asst\.?\s+prof(?:essor)?\.?\s+",
    r"^assistant\s+prof(?:essor)?\.?\s+",
    r"^prof(?:essor)?\.?\s+",
    r"^dr\.?\s+",
    r"^engr\.?\s+",
    r"^adv(?:ocate)?\.?\s+",
    r"^alhajj?\s+",
    r"^hafez\s+",
    r"^maulana\s+",
    r"^mr\.?\s+",
    r"^mrs\.?\s+",
    r"^ms\.?\s+",
]

DEGREE_SUFFIXES = [
    r",?\s*ph\.?d\.?$",
    r",?\s*m\.?phil\.?$",
    r",?\s*mbbs.*$",
    r",?\s*fcps.*$",
    r",?\s*frcp.*$",
    r",?\s*md$",
    r",?\s*m\.?sc\.?$",
]

# Roles that MUST NOT be automatically classified as researchers (Section 5)
NON_RESEARCH_ROLE_KEYWORDS = [
    "office assistant",
    "administrative officer",
    "section officer",
    "accountant",
    "accounts officer",
    "cashier",
    "comptroller",
    "deputy registrar",
    "assistant registrar",
    "registrar",
    "public relations officer",
    "security officer",
    "security guard",
    "driver",
    "peon",
    "mlss",
    "store keeper",
    "store officer",
    "stenographer",
    "computer operator",
    "data entry operator",
    "library assistant",
    "receptionist",
    "estate officer",
    "procurement officer",
    "audit officer",
    "personal secretary",
    "protocol officer",
    "cleaner",
    "gardener",
]

# Ordered rules mapping designations to the 22 standardized BRD Researcher Categories
CATEGORY_RULES: list[tuple[list[str], str]] = [
    (["emeritus professor", "professor emeritus", "supernumerary professor", "distinguished professor"], "professor-emeritus"),
    (["associate professor", "assoc. prof", "assoc prof"], "associate-professor"),
    (["assistant professor", "asst. prof", "asst prof"], "assistant-professor"),
    (["professor of medicine", "professor of surgery", "professor of pediatrics", "professor of cardiology", "medical academician"], "medical-academician"),
    (["professor"], "professor-emeritus"),
    (["senior lecturer", "lecturer", "adjunct lecturer"], "lecturer"),
    (["chief scientific officer", "cso"], "chief-scientific-officer"),
    (["principal scientific officer", "pso"], "principal-scientific-officer"),
    (["senior scientific officer", "sso"], "senior-scientific-officer"),
    (["scientific officer", "medical research officer"], "scientific-officer"),
    (["postdoctoral", "post-doctoral", "postdoc"], "postdoctoral-researcher"),
    (["phd researcher", "phd candidate", "phd fellow", "phd student", "doctoral researcher", "doctoral fellow"], "phd-researcher"),
    (["mphil researcher", "m.phil", "mphil fellow", "mphil student"], "mphil-researcher"),
    (["ms thesis", "msc research student", "master's research", "masters thesis"], "masters-research-student"),
    (["clinical researcher", "clinical scientist", "clinical investigator", "clinical trial", "epidemiologist"], "clinical-researcher"),
    (["research engineer", "r&d engineer", "principal engineer (research)"], "research-engineer"),
    (["laboratory scientist", "lab scientist", "reference laboratory"], "laboratory-scientist"),
    (["senior scientist", "associate scientist", "assistant scientist", "research scientist", "staff scientist", "scientist"], "research-scientist"),
    (["research fellow", "senior research fellow", "visiting fellow"], "research-fellow"),
    (["research associate", "senior research associate"], "research-associate"),
    (["research assistant", "graduate research assistant", "research investigator"], "research-assistant"),
    (["independent researcher", "independent scholar"], "independent-researcher"),
    (["research coordinator", "biostatistician", "research specialist", "visiting scholar", "academician"], "other-research-personnel"),
]

PERSONAL_EMAIL_DOMAINS = {
    "gmail.com",
    "googlemail.com",
    "yahoo.com",
    "ymail.com",
    "hotmail.com",
    "outlook.com",
    "live.com",
    "msn.com",
    "icloud.com",
    "me.com",
    "aol.com",
    "protonmail.com",
    "proton.me",
    "mail.com",
    "zoho.com",
}

BD_PHONE_REGEX = re.compile(r"(?:\+?880[-\s]?|0)1[3-9]\d{2}[-\s]?\d{6}\b")
GENERIC_PHONE_REGEX = re.compile(r"\b(?:\+\d{1,3}[-\s]?)?\(?\d{3,4}\)?[-\s]\d{3,4}[-\s]\d{3,4}\b")
NID_REGEX = re.compile(r"\b(?:nid|national\s*id)\s*[:#-]?\s*\d{10,17}\b", re.IGNORECASE)
ORCID_REGEX = re.compile(r"(\d{4}-\d{4}-\d{4}-\d{3}[\dX])", re.IGNORECASE)
DOI_REGEX = re.compile(r"(10\.\d{4,9}/[-._;()/:A-Z0-9]+)", re.IGNORECASE)


def extract_honorific(raw_name: str) -> tuple[str | None, str]:
    clean = " ".join(raw_name.strip().split())
    extracted: list[str] = []
    working = clean
    changed = True
    while changed:
        changed = False
        for pat in HONORIFIC_PREFIXES:
            m = re.match(pat, working, flags=re.IGNORECASE)
            if m:
                extracted.append(m.group(0).strip())
                working = working[m.end():].strip()
                changed = True
    for suf in DEGREE_SUFFIXES:
        working = re.sub(suf, "", working, flags=re.IGNORECASE).strip()
    title = " ".join(extracted) if extracted else None
    return title, working or clean


def normalize_person_name(raw_name: str) -> str:
    """
    Canonical lowercase name for matching, harmonizing common Bangladeshi transliteration
    variants (Md. / Mohammad / Muhammad / Mohd., Mst. / Most.).
    """
    _, core = extract_honorific(raw_name)
    s = core.lower()
    s = re.sub(r"[.,'\"()\-]+", " ", s)
    tokens = s.split()
    canonical_tokens: list[str] = []
    for tok in tokens:
        if tok in {"md", "mohammad", "muhammad", "mohammed", "mohd", "mahbub"} and tok != "mahbub":
            canonical_tokens.append("mohammad")
        elif tok in {"mst", "most", "mosammat", "musammat"}:
            canonical_tokens.append("mosammat")
        elif tok in {"sk", "sheikh", "shaikh"}:
            canonical_tokens.append("sheikh")
        elif tok in {"khandaker", "khandakar", "khondoker", "khondkar"}:
            canonical_tokens.append("khandaker")
        elif tok in {"chowdhury", "choudhury", "chaudhury"}:
            canonical_tokens.append("chowdhury")
        elif tok in {"rahman", "rehman"}:
            canonical_tokens.append("rahman")
        elif tok in {"ahmed", "ahmad"}:
            canonical_tokens.append("ahmed")
        elif tok in {"hossain", "husain", "hussain"}:
            canonical_tokens.append("hossain")
        elif tok in {"uddin", "uddeen"}:
            canonical_tokens.append("uddin")
        elif tok in {"islam"}:
            canonical_tokens.append("islam")
        else:
            canonical_tokens.append(tok)
    return " ".join(canonical_tokens).strip()


def generate_name_variants(full_name: str) -> list[str]:
    _, core = extract_honorific(full_name)
    variants: set[str] = {core}
    if re.match(r"^(md\.?|mohammad|muhammad)\s+", core, flags=re.IGNORECASE):
        rest = re.sub(r"^(md\.?|mohammad|muhammad)\s+", "", core, flags=re.IGNORECASE).strip()
        variants.add(f"Md. {rest}")
        variants.add(f"Mohammad {rest}")
        variants.add(f"Muhammad {rest}")
    variants.discard(full_name.strip())
    return sorted(v for v in variants if v)


def classify_designation(designation: str | None) -> tuple[bool, str | None]:
    """
    Returns (is_researcher, researcher_category_slug).
    Never classifies administrative/clerical employees automatically as researchers.
    """
    if not designation or not designation.strip():
        return (True, "other-research-personnel")

    low = " ".join(designation.lower().split())

    for non_res in NON_RESEARCH_ROLE_KEYWORDS:
        if non_res in low and "professor" not in low and "scientist" not in low and "research" not in low:
            return (False, None)

    for keywords, slug in CATEGORY_RULES:
        for kw in keywords:
            if kw in low:
                return (True, slug)

    # Check if explicitly academic/research sounding
    if any(w in low for w in ["faculty", "dean", "chair", "head of department", "professor"]):
        return (True, "professor-emeritus")
    if any(w in low for w in ["investigator", "scholar", "fellow", "chemist", "physicist", "biologist", "agronomist", "geneticist", "microbiologist", "virologist", "breeder"]):
        return (True, "research-scientist")

    return (False, None)


def normalize_orcid(raw: str | None) -> str | None:
    if not raw:
        return None
    m = ORCID_REGEX.search(raw.strip())
    if not m:
        return None
    return m.group(1).upper()


def normalize_doi(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip()
    cleaned = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^doi\s*:\s*", "", cleaned, flags=re.IGNORECASE)
    m = DOI_REGEX.search(cleaned)
    if not m:
        return None
    return m.group(1).rstrip(".,;)").lower()


def validate_public_institutional_email(
    email: str | None, allowed_domains: list[str] | None = None
) -> str | None:
    """
    Permits ONLY official institutional/organizational email addresses.
    Rejects personal webmail addresses to protect researcher privacy (Section 19).
    """
    if not email:
        return None
    cleaned = email.strip().lower()
    cleaned = cleaned.replace("[at]", "@").replace("(at)", "@").replace("[dot]", ".").replace(" at ", "@")
    if not re.match(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$", cleaned):
        return None
    domain = cleaned.split("@", 1)[1]
    if domain in PERSONAL_EMAIL_DOMAINS:
        return None
    if allowed_domains:
        if any(domain == d.lower() or domain.endswith("." + d.lower()) for d in allowed_domains):
            return cleaned
    # Accept recognized academic, governmental, and research organizational TLDs
    if any(
        domain.endswith(tld)
        for tld in [".ac.bd", ".edu.bd", ".gov.bd", ".org.bd", ".edu", ".ac.uk", ".ac.jp", ".org", ".int"]
    ):
        return cleaned
    return None


def redact_sensitive_pii_text(text: str | None) -> str | None:
    """
    Redacts personal mobile numbers, NID numbers, and personal webmail addresses
    from free-text biographies or notes before storage/publication.
    """
    if not text:
        return text
    out = BD_PHONE_REGEX.sub("[phone-redacted]", text)
    out = GENERIC_PHONE_REGEX.sub("[phone-redacted]", out)
    out = NID_REGEX.sub("[id-redacted]", out)
    for dom in PERSONAL_EMAIL_DOMAINS:
        out = re.sub(rf"[a-zA-Z0-9._%+\-]+@{re.escape(dom)}\b", "[private-email-redacted]", out, flags=re.IGNORECASE)
    return out


def infer_disciplines_from_text(
    texts: list[str], taxonomy_rows: list[dict[str, Any]], max_matches: int = 4
) -> list[tuple[str, float]]:
    """
    Scores discipline taxonomy entries against researcher department, interests,
    keywords, and publication titles. Returns [(discipline_id, confidence), ...].
    """
    corpus = " ".join(t.lower() for t in texts if t)
    if not corpus.strip():
        return []

    scored: list[tuple[str, float, int]] = []
    for disc in taxonomy_rows:
        score = 0.0
        name_low = disc["name"].lower()
        if name_low in corpus:
            score += 0.65
        for alt in disc.get("alternative_names") or []:
            if alt.lower() in corpus:
                score += 0.45
        for kw in disc.get("keywords") or []:
            if kw.lower() in corpus:
                score += 0.30
        if score > 0:
            # Prefer more specific subdisciplines (level 2) slightly when tied
            if disc.get("level", 1) >= 2:
                score += 0.10
            scored.append((str(disc["id"]), min(round(score, 3), 1.0), disc.get("level", 1)))

    scored.sort(key=lambda x: (x[1], x[2]), reverse=True)
    return [(did, conf) for did, conf, _ in scored[:max_matches]]


def make_researcher_slug(full_name: str, short_uid: str) -> str:
    _, core = extract_honorific(full_name)
    base = re.sub(r"[^a-z0-9]+", "-", core.lower()).strip("-")
    base = base[:80] or "researcher"
    return f"{base}-{short_uid[:8].lower()}"
