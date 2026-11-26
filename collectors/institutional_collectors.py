"""
Institutional Directory Collectors (HTML BeautifulSoup, Playwright JS, PDF Extractor)
and robots.txt Compliance Checker (Section 2, 7, 18, 19).

- Respects robots.txt and never bypasses authentication or access controls.
- Computes content hashes to detect structural/directory changes on institutional pages.
- Extracts candidate records for staging review (NEVER auto-publishes).
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

from processing.normalization import (
    classify_designation,
    normalize_orcid,
    redact_sensitive_pii_text,
    validate_public_institutional_email,
)

DESIGNATION_REGEX = re.compile(
    r"\b("
    r"Emeritus\s+Professor|Associate\s+Professor|Assistant\s+Professor|Professor|"
    r"Senior\s+Lecturer|Lecturer|"
    r"Chief\s+Scientific\s+Officer|Principal\s+Scientific\s+Officer|"
    r"Senior\s+Scientific\s+Officer|Scientific\s+Officer|"
    r"Senior\s+Scientist|Associate\s+Scientist|Assistant\s+Scientist|Research\s+Scientist|"
    r"Postdoctoral\s+(?:Researcher|Fellow)|PhD\s+(?:Researcher|Candidate|Fellow)|"
    r"MPhil\s+Researcher|Research\s+Fellow|Research\s+Associate|Research\s+Assistant|"
    r"Clinical\s+Researcher|Research\s+Engineer|Laboratory\s+Scientist"
    r")\b",
    re.IGNORECASE,
)

EMAIL_IN_TEXT_REGEX = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")


def _user_agent() -> str:
    return os.environ.get(
        "BRD_USER_AGENT",
        "BangladeshResearchDirectory/1.0 (+https://brd.org.bd; mailto:directory-ops@brd.org.bd)",
    )


def check_robots_allowed(target_url: str, timeout: float = 8.0) -> tuple[bool, str]:
    parsed = urlparse(target_url)
    if parsed.scheme not in ("http", "https"):
        return (False, "Unsupported URL scheme")
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = RobotFileParser()
    try:
        with httpx.Client(timeout=timeout, headers={"User-Agent": _user_agent()}, follow_redirects=True) as client:
            resp = client.get(robots_url)
            if resp.status_code == 200 and resp.text:
                rp.parse(resp.text.splitlines())
                allowed = rp.can_fetch(_user_agent(), target_url)
                if not allowed:
                    return (False, f"Disallowed by {robots_url}")
    except Exception:
        # Standard RFC 9309 behavior when robots.txt is unreachable/404
        pass
    return (True, "Allowed")


def parse_html_directory(
    html: str,
    base_url: str,
    selector_config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Extracts faculty/researcher records from HTML using:
    1. JSON-LD schema.org/Person metadata if embedded
    2. Custom CSS selector_config if configured for the institution
    3. Semantic card / table / list heuristics matching academic designations
    """
    soup = BeautifulSoup(html, "lxml")
    extracted: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    cfg = selector_config or {}

    # 1. Structured JSON-LD Person extraction
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(script.string or "{}")
            nodes = data if isinstance(data, list) else data.get("@graph", [data])
            for node in nodes:
                if isinstance(node, dict) and node.get("@type") == "Person" and node.get("name"):
                    nm = str(node["name"]).strip()
                    desig = str(node.get("jobTitle") or "Researcher").strip()
                    key = f"{nm.lower()}|{desig.lower()}"
                    if key not in seen_keys:
                        seen_keys.add(key)
                        extracted.append(
                            {
                                "full_name": nm,
                                "designation": desig,
                                "department": (node.get("worksFor") or {}).get("name") if isinstance(node.get("worksFor"), dict) else None,
                                "email": validate_public_institutional_email(node.get("email")),
                                "institutional_profile_url": urljoin(base_url, node["url"]) if node.get("url") else base_url,
                                "orcid": normalize_orcid(str(node.get("sameAs") or "")),
                            }
                        )
        except Exception:
            continue

    # 2. Custom CSS selector configuration
    if cfg.get("item_selector"):
        for card in soup.select(cfg["item_selector"]):
            name_el = card.select_one(cfg.get("name_selector", "h2, h3, h4, .name, strong"))
            desig_el = card.select_one(cfg.get("designation_selector", ".designation, .title, .rank, p"))
            dept_el = card.select_one(cfg.get("department_selector", ".department, .dept")) if cfg.get("department_selector") else None
            link_el = card.select_one("a[href]")
            if not name_el:
                continue
            nm = " ".join(name_el.get_text(" ", strip=True).split())
            desig = " ".join(desig_el.get_text(" ", strip=True).split()) if desig_el else None
            card_text = card.get_text(" ", strip=True)
            email_m = EMAIL_IN_TEXT_REGEX.search(card_text)
            key = f"{nm.lower()}|{(desig or '').lower()}"
            if len(nm) >= 4 and key not in seen_keys:
                seen_keys.add(key)
                extracted.append(
                    {
                        "full_name": nm[:200],
                        "designation": desig[:180] if desig else None,
                        "department": dept_el.get_text(" ", strip=True)[:200] if dept_el else None,
                        "email": validate_public_institutional_email(email_m.group(0) if email_m else None),
                        "institutional_profile_url": urljoin(base_url, link_el["href"]) if link_el else base_url,
                        "orcid": normalize_orcid(card_text),
                    }
                )
        return extracted

    # 3. Heuristic extraction for tables and faculty profile cards
    # 3a. HTML Tables with Name + Designation columns
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        for tr in rows[1:]:
            cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
            row_text = " | ".join(cells)
            m = DESIGNATION_REGEX.search(row_text)
            if not m or len(cells) < 2:
                continue
            # Find candidate name cell (usually first or second cell not purely numeric)
            cand_name = None
            for cell in cells[:3]:
                cleaned = re.sub(r"^\d+[.)]?\s*", "", cell).strip()
                if 4 <= len(cleaned) <= 100 and not DESIGNATION_REGEX.fullmatch(cleaned):
                    cand_name = cleaned
                    break
            if not cand_name:
                continue
            link_el = tr.find("a", href=True)
            email_m = EMAIL_IN_TEXT_REGEX.search(row_text)
            key = f"{cand_name.lower()}|{m.group(1).lower()}"
            if key not in seen_keys:
                seen_keys.add(key)
                extracted.append(
                    {
                        "full_name": cand_name,
                        "designation": m.group(1),
                        "department": None,
                        "email": validate_public_institutional_email(email_m.group(0) if email_m else None),
                        "institutional_profile_url": urljoin(base_url, link_el["href"]) if link_el else base_url,
                        "orcid": normalize_orcid(row_text),
                    }
                )

    # 3b. Card blocks (div/article/li containing heading + designation)
    for container in soup.select("article, .faculty-card, .member-card, .profile-card, .staff-item, .card, li"):
        heading = container.find(["h2", "h3", "h4", "h5", "strong"])
        if not heading:
            continue
        nm = " ".join(heading.get_text(" ", strip=True).split())
        if not (4 <= len(nm) <= 90) or any(ch.isdigit() for ch in nm):
            continue
        block_text = " ".join(container.get_text(" ", strip=True).split())
        if len(block_text) > 900:
            continue
        m = DESIGNATION_REGEX.search(block_text)
        if not m:
            continue
        link_el = heading.find("a", href=True) or container.find("a", href=True)
        email_m = EMAIL_IN_TEXT_REGEX.search(block_text)
        key = f"{nm.lower()}|{m.group(1).lower()}"
        if key not in seen_keys:
            seen_keys.add(key)
            extracted.append(
                {
                    "full_name": nm,
                    "designation": m.group(1),
                    "department": None,
                    "email": validate_public_institutional_email(email_m.group(0) if email_m else None),
                    "institutional_profile_url": urljoin(base_url, link_el["href"]) if link_el else base_url,
                    "orcid": normalize_orcid(block_text),
                }
            )

    return extracted


def fetch_html_directory(
    url: str,
    selector_config: dict[str, Any] | None = None,
    use_playwright: bool = False,
    timeout: float = 20.0,
) -> dict[str, Any]:
    """
    Fetches an official public directory URL (respecting robots.txt and never
    bypassing authentication/CAPTCHAs) and returns extracted candidate dicts + content hash.
    """
    allowed, reason = check_robots_allowed(url)
    if not allowed:
        return {"ok": False, "status": "blocked_by_robots", "message": reason, "records": []}

    html = ""
    http_status = 0
    method_used = "html_bs4"

    if use_playwright:
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page(user_agent=_user_agent())
                resp = page.goto(url, wait_until="networkidle", timeout=int(timeout * 1000))
                http_status = resp.status if resp else 200
                html = page.content()
                browser.close()
                method_used = "js_playwright"
        except Exception as pw_exc:
            # Documented working fallback to standard HTTP fetch if browser binary unavailable
            method_used = f"html_bs4_fallback ({str(pw_exc)[:80]})"

    if not html:
        with httpx.Client(timeout=timeout, headers={"User-Agent": _user_agent()}, follow_redirects=True) as client:
            resp = client.get(url)
            http_status = resp.status_code
            if http_status in (401, 403):
                return {
                    "ok": False,
                    "http_status": http_status,
                    "status": "restricted_access",
                    "message": f"HTTP {http_status}: Access restricted or gated; BRD policy prohibits bypassing access controls.",
                    "records": [],
                }
            resp.raise_for_status()
            html = resp.text

    # Detect anti-bot / CAPTCHA pages and stop immediately per strict governance rules
    low_sample = html[:4000].lower()
    if any(gate in low_sample for gate in ["cf-turnstile", "g-recaptcha", "hcaptcha", "verify you are human"]):
        return {
            "ok": False,
            "http_status": http_status,
            "status": "captcha_gated",
            "message": "Target URL presented an anti-bot/CAPTCHA gate; collection halted per governance policy.",
            "records": [],
        }

    content_hash = hashlib.sha256(html.encode("utf-8", errors="ignore")).hexdigest()
    records = parse_html_directory(html, base_url=url, selector_config=selector_config)
    return {
        "ok": True,
        "http_status": http_status,
        "method_used": method_used,
        "content_hash": content_hash,
        "records": records,
    }


def extract_candidates_from_pdf_bytes(pdf_bytes: bytes, source_url: str | None = None) -> list[dict[str, Any]]:
    """
    Extracts researcher names and designations from official PDF staff directories
    or annual reports using pypdf.
    """
    reader = PdfReader(io.BytesIO(pdf_bytes))
    records: list[dict[str, Any]] = []
    seen: set[str] = set()

    for page in reader.pages:
        text = page.extract_text() or ""
        for raw_line in text.splitlines():
            line = " ".join(raw_line.strip().split())
            if len(line) < 10 or len(line) > 260:
                continue
            m = DESIGNATION_REGEX.search(line)
            if not m:
                continue
            designation = m.group(1)
            # Name typically precedes designation separated by comma, dash, or tab/spaces
            prefix = line[: m.start()].strip(" ,-–|:\t0123456789.()")
            if not (4 <= len(prefix) <= 90):
                continue
            email_m = EMAIL_IN_TEXT_REGEX.search(line)
            is_res, cat = classify_designation(designation)
            key = f"{prefix.lower()}|{designation.lower()}"
            if key not in seen:
                seen.add(key)
                records.append(
                    {
                        "full_name": prefix,
                        "designation": designation,
                        "category_slug": cat,
                        "is_researcher": is_res,
                        "email": validate_public_institutional_email(email_m.group(0) if email_m else None),
                        "orcid": normalize_orcid(line),
                        "source_url": source_url,
                        "notes": redact_sensitive_pii_text(line),
                    }
                )
    return records
