"""
Scholarly Metadata API Clients (Section 2, 7, 9):
- OpenAlex API (with OPENALEX_API_KEY support + transparent budget rate-limit handling)
- ORCID Public API v3.0 (expanded-search + full record /person, /employments, /educations, /works)
- Crossref REST API (polite pool works & DOI lookup)
- PubMed / NCBI E-utilities (esearch + efetch XML with affiliations, abstracts, ORCIDs, countries)
- Research Organization Registry (ROR v2 API)

Complies strictly with provider terms, rate limits, and polite User-Agent headers.
"""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from typing import Any

import httpx

from processing.normalization import normalize_doi, normalize_orcid


def _user_agent() -> str:
    email = os.environ.get("BRD_CONTACT_EMAIL", "directory-ops@brd.org.bd")
    return os.environ.get(
        "BRD_USER_AGENT",
        f"BangladeshResearchDirectory/1.0 (https://brd.org.bd; mailto:{email})",
    )


def _contact_email() -> str:
    return os.environ.get("BRD_CONTACT_EMAIL", "directory-ops@brd.org.bd")


class OpenAlexClient:
    BASE_URL = "https://api.openalex.org"

    def __init__(self, api_key: str | None = None, timeout: float = 20.0) -> None:
        self.api_key = (api_key if api_key is not None else os.environ.get("OPENALEX_API_KEY", "")).strip()
        self.timeout = timeout

    def _headers_and_params(self, params: dict[str, Any] | None = None) -> tuple[dict[str, str], dict[str, Any]]:
        headers = {"User-Agent": _user_agent(), "Accept": "application/json"}
        q = dict(params or {})
        q.setdefault("mailto", _contact_email())
        if self.api_key:
            q["api_key"] = self.api_key
        return headers, q

    @staticmethod
    def _reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str | None:
        if not inverted_index:
            return None
        positions: list[tuple[int, str]] = []
        for word, pos_list in inverted_index.items():
            for pos in pos_list:
                positions.append((pos, word))
        if not positions:
            return None
        positions.sort(key=lambda x: x[0])
        return " ".join(w for _, w in positions)[:4000]

    def search_authors(self, query: str | None = None, orcid: str | None = None, per_page: int = 10) -> dict[str, Any]:
        params: dict[str, Any] = {"per-page": min(per_page, 50)}
        norm_orcid = normalize_orcid(orcid)
        if norm_orcid:
            params["filter"] = f"orcid:https://orcid.org/{norm_orcid}"
        else:
            params["filter"] = "last_known_institutions.country_code:BD"
            if query:
                params["search"] = query

        headers, q = self._headers_and_params(params)
        try:
            with httpx.Client(timeout=self.timeout, headers=headers) as client:
                resp = client.get(f"{self.BASE_URL}/authors", params=q)
                if resp.status_code == 429:
                    body = resp.json() if "json" in resp.headers.get("content-type", "") else {}
                    return {
                        "ok": False,
                        "rate_limited": True,
                        "provider": "openalex",
                        "message": body.get("message")
                        or "OpenAlex unauthenticated IP daily budget exceeded. Set OPENALEX_API_KEY in .env; falling back to ORCID/Crossref/PubMed.",
                        "results": [],
                    }
                resp.raise_for_status()
                data = resp.json()
                return {"ok": True, "provider": "openalex", "results": data.get("results", [])}
        except Exception as exc:
            return {"ok": False, "provider": "openalex", "message": str(exc), "results": []}

    def fetch_author_works(self, openalex_author_id: str | None = None, orcid: str | None = None, per_page: int = 25) -> dict[str, Any]:
        flt = None
        if openalex_author_id:
            aid = openalex_author_id.split("/")[-1]
            flt = f"author.id:{aid}"
        elif normalize_orcid(orcid):
            flt = f"author.orcid:https://orcid.org/{normalize_orcid(orcid)}"
        if not flt:
            return {"ok": False, "provider": "openalex", "message": "Author ID or ORCID required.", "works": []}

        headers, q = self._headers_and_params({"filter": flt, "per-page": min(per_page, 50), "sort": "publication_year:desc"})
        try:
            with httpx.Client(timeout=self.timeout, headers=headers) as client:
                resp = client.get(f"{self.BASE_URL}/works", params=q)
                if resp.status_code == 429:
                    body = resp.json() if "json" in resp.headers.get("content-type", "") else {}
                    return {
                        "ok": False,
                        "rate_limited": True,
                        "provider": "openalex",
                        "message": body.get("message") or "OpenAlex API rate limit / budget reached.",
                        "works": [],
                    }
                resp.raise_for_status()
                raw_works = resp.json().get("results", [])
                parsed = [self.normalize_work(w) for w in raw_works if w.get("title")]
                return {"ok": True, "provider": "openalex", "works": parsed}
        except Exception as exc:
            return {"ok": False, "provider": "openalex", "message": str(exc), "works": []}

    @classmethod
    def normalize_work(cls, w: dict[str, Any]) -> dict[str, Any]:
        authors = []
        countries: set[str] = set()
        affiliations: list[str] = []
        for auth in w.get("authorships", []):
            author_obj = auth.get("author") or {}
            insts = auth.get("institutions") or []
            raw_affs = auth.get("raw_affiliation_strings") or []
            aff_str = "; ".join(raw_affs) if raw_affs else "; ".join(i.get("display_name", "") for i in insts)
            if aff_str:
                affiliations.append(aff_str)
            for c in auth.get("countries") or []:
                countries.add(c.upper())
            for i in insts:
                if i.get("country_code"):
                    countries.add(i["country_code"].upper())
            authors.append(
                {
                    "name": author_obj.get("display_name"),
                    "orcid": normalize_orcid(author_obj.get("orcid")),
                    "openalex_author_id": author_obj.get("id"),
                    "affiliation": aff_str or None,
                    "is_corresponding": bool(auth.get("is_corresponding")),
                }
            )
        loc = w.get("primary_location") or {}
        src = loc.get("source") or {}
        oa = w.get("open_access") or {}
        return {
            "title": w.get("title"),
            "doi": normalize_doi(w.get("doi")),
            "pmid": (w.get("ids") or {}).get("pmid", "").replace("https://pubmed.ncbi.nlm.nih.gov/", "").strip("/") or None,
            "openalex_work_id": w.get("id"),
            "journal_name": src.get("display_name"),
            "publisher": src.get("host_organization_name"),
            "issn": (src.get("issn") or [None])[0],
            "publication_date": w.get("publication_date"),
            "publication_year": w.get("publication_year"),
            "publication_type": w.get("type"),
            "abstract": cls._reconstruct_abstract(w.get("abstract_inverted_index")),
            "authors": authors,
            "affiliations": affiliations,
            "collaborator_countries": sorted(countries),
            "citation_count": w.get("cited_by_count") or 0,
            "is_open_access": bool(oa.get("is_oa")),
            "landing_page_url": loc.get("landing_page_url") or w.get("doi"),
            "source_provider": "openalex",
        }


class OrcidClient:
    def __init__(self, base_url: str | None = None, timeout: float = 20.0) -> None:
        self.base_url = (base_url or os.environ.get("ORCID_API_BASE_URL", "https://pub.orcid.org/v3.0")).rstrip("/")
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {"Accept": "application/json", "User-Agent": _user_agent()}

    def search_researchers(self, affiliation_query: str = "Bangladesh", text_query: str | None = None, rows: int = 20) -> list[dict[str, Any]]:
        parts = [f'affiliation-org-name:"{affiliation_query}"']
        if text_query:
            parts.append(f"({text_query})")
        q = " AND ".join(parts)
        with httpx.Client(timeout=self.timeout, headers=self._headers()) as client:
            resp = client.get(f"{self.base_url}/expanded-search/", params={"q": q, "rows": min(rows, 50)})
            resp.raise_for_status()
            items = resp.json().get("expanded-result") or []
            results = []
            for it in items:
                given = (it.get("given-names") or "").strip()
                family = (it.get("family-names") or "").strip()
                credit = (it.get("credit-name") or "").strip()
                full_name = credit or f"{given} {family}".strip()
                if not full_name:
                    continue
                results.append(
                    {
                        "orcid": normalize_orcid(it.get("orcid-id")),
                        "full_name": full_name,
                        "name_variants": it.get("other-name") or [],
                        "emails": it.get("email") or [],
                        "institutions": it.get("institution-name") or [],
                    }
                )
            return results

    def fetch_full_record(self, orcid: str) -> dict[str, Any]:
        norm = normalize_orcid(orcid)
        if not norm:
            raise ValueError(f"Invalid ORCID identifier: {orcid}")
        with httpx.Client(timeout=self.timeout, headers=self._headers()) as client:
            resp = client.get(f"{self.base_url}/{norm}/record")
            resp.raise_for_status()
            rec = resp.json()

        person = rec.get("person") or {}
        name_obj = person.get("name") or {}
        given = ((name_obj.get("given-names") or {}).get("value") or "").strip()
        family = ((name_obj.get("family-names") or {}).get("value") or "").strip()
        credit = ((name_obj.get("credit-name") or {}).get("value") or "").strip()
        full_name = credit or f"{given} {family}".strip()

        bio = ((person.get("biography") or {}).get("content") or "").strip() or None
        other_names = [
            (n.get("content") or "").strip()
            for n in ((person.get("other-names") or {}).get("other-name") or [])
            if (n.get("content") or "").strip()
        ]
        keywords = [
            (k.get("content") or "").strip()
            for k in ((person.get("keywords") or {}).get("keyword") or [])
            if (k.get("content") or "").strip()
        ]
        urls = [
            {"name": u.get("url-name"), "url": (u.get("url") or {}).get("value")}
            for u in ((person.get("researcher-urls") or {}).get("researcher-url") or [])
            if (u.get("url") or {}).get("value")
        ]
        emails = [
            (e.get("email") or "").strip()
            for e in ((person.get("emails") or {}).get("email") or [])
            if e.get("email")
        ]

        activities = rec.get("activities-summary") or {}

        # Extract Employment History
        employments: list[dict[str, Any]] = []
        for grp in ((activities.get("employments") or {}).get("affiliation-group") or []):
            for s_wrap in grp.get("summaries") or []:
                s = s_wrap.get("employment-summary") or {}
                org = s.get("organization") or {}
                disamb = org.get("disambiguated-organization") or {}
                start_y = (((s.get("start-date") or {}).get("year") or {}).get("value"))
                end_y = (((s.get("end-date") or {}).get("year") or {}).get("value"))
                employments.append(
                    {
                        "institution_name": org.get("name"),
                        "city": (org.get("address") or {}).get("city"),
                        "country": (org.get("address") or {}).get("country"),
                        "department": s.get("department-name"),
                        "designation": s.get("role-title") or "Researcher",
                        "start_year": int(start_y) if start_y and str(start_y).isdigit() else None,
                        "end_year": int(end_y) if end_y and str(end_y).isdigit() else None,
                        "is_current": end_y is None,
                        "ror_id": disamb.get("disambiguated-organization-identifier")
                        if disamb.get("disambiguation-source") == "ROR"
                        else None,
                    }
                )

        # Extract Academic Qualifications
        educations: list[dict[str, Any]] = []
        for grp in ((activities.get("educations") or {}).get("affiliation-group") or []):
            for s_wrap in grp.get("summaries") or []:
                s = s_wrap.get("education-summary") or {}
                org = s.get("organization") or {}
                role = (s.get("role-title") or "Degree").strip()
                role_low = role.lower()
                if "ph.d" in role_low or "phd" in role_low or "doctor" in role_low or "dphil" in role_low:
                    level = "PhD"
                elif "mphil" in role_low or "m.phil" in role_low:
                    level = "MPhil"
                elif any(k in role_low for k in ["m.s", "msc", "master", "m.a", "mph", "m.engg", "mba"]):
                    level = "Masters"
                elif any(k in role_low for k in ["b.s", "bsc", "bachelor", "b.a", "mbbs", "b.pharm", "dvm"]):
                    level = "Bachelors"
                else:
                    level = "Other"
                start_y = (((s.get("start-date") or {}).get("year") or {}).get("value"))
                end_y = (((s.get("end-date") or {}).get("year") or {}).get("value"))
                educations.append(
                    {
                        "degree_level": level,
                        "degree_title": role,
                        "subject": s.get("department-name"),
                        "awarding_institution": org.get("name") or "Unknown Institution",
                        "awarding_country": (org.get("address") or {}).get("country"),
                        "start_year": int(start_y) if start_y and str(start_y).isdigit() else None,
                        "graduation_year": int(end_y) if end_y and str(end_y).isdigit() else None,
                    }
                )

        # Extract Works Summary
        works: list[dict[str, Any]] = []
        for grp in ((activities.get("works") or {}).get("group") or [])[:40]:
            ws_list = grp.get("work-summary") or []
            if not ws_list:
                continue
            ws = ws_list[0]
            title = (((ws.get("title") or {}).get("title") or {}).get("value") or "").strip()
            if not title:
                continue
            doi = None
            pmid = None
            for ext in ((ws.get("external-ids") or {}).get("external-id") or []):
                etype = (ext.get("external-id-type") or "").lower()
                eval_str = ext.get("external-id-value")
                if etype == "doi" and not doi:
                    doi = normalize_doi(eval_str)
                elif etype == "pmid" and not pmid:
                    pmid = str(eval_str).strip()
            pub_y = (((ws.get("publication-date") or {}).get("year") or {}).get("value"))
            works.append(
                {
                    "title": title,
                    "doi": doi,
                    "pmid": pmid,
                    "journal_name": ((ws.get("journal-title") or {}).get("value")),
                    "publication_year": int(pub_y) if pub_y and str(pub_y).isdigit() else None,
                    "publication_type": ws.get("type"),
                    "landing_page_url": ((ws.get("url") or {}).get("value")) or (f"https://doi.org/{doi}" if doi else None),
                    "authors": [{"name": full_name, "orcid": norm}],
                    "source_provider": "orcid",
                }
            )

        return {
            "orcid": norm,
            "full_name": full_name,
            "biography": bio,
            "name_variants": other_names,
            "keywords": keywords,
            "urls": urls,
            "emails": emails,
            "employments": employments,
            "educations": educations,
            "works": works,
            "source_url": f"https://orcid.org/{norm}",
        }


class CrossrefClient:
    def __init__(self, base_url: str | None = None, timeout: float = 20.0) -> None:
        self.base_url = (base_url or os.environ.get("CROSSREF_API_BASE_URL", "https://api.crossref.org")).rstrip("/")
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {"User-Agent": _user_agent(), "Accept": "application/json"}

    def fetch_by_doi(self, doi: str) -> dict[str, Any] | None:
        norm = normalize_doi(doi)
        if not norm:
            return None
        with httpx.Client(timeout=self.timeout, headers=self._headers()) as client:
            resp = client.get(f"{self.base_url}/works/{norm}", params={"mailto": _contact_email()})
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return self.normalize_item(resp.json().get("message") or {})

    def search_works(
        self,
        query: str | None = None,
        author: str | None = None,
        affiliation: str = "Bangladesh",
        rows: int = 20,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"rows": min(rows, 50), "mailto": _contact_email()}
        if query:
            params["query.bibliographic"] = query
        if author:
            params["query.author"] = author
        if affiliation:
            params["query.affiliation"] = affiliation
        with httpx.Client(timeout=self.timeout, headers=self._headers()) as client:
            resp = client.get(f"{self.base_url}/works", params=params)
            resp.raise_for_status()
            items = (resp.json().get("message") or {}).get("items") or []
            return [self.normalize_item(it) for it in items if it.get("title")]

    @staticmethod
    def normalize_item(it: dict[str, Any]) -> dict[str, Any]:
        titles = it.get("title") or []
        title = titles[0] if titles else ""
        containers = it.get("container-title") or []
        journal = containers[0] if containers else None

        date_parts = (
            ((it.get("published-print") or {}).get("date-parts") or [None])[0]
            or ((it.get("published-online") or {}).get("date-parts") or [None])[0]
            or ((it.get("issued") or {}).get("date-parts") or [None])[0]
            or []
        )
        pub_year = int(date_parts[0]) if date_parts and date_parts[0] else None
        pub_date = None
        if len(date_parts) >= 3:
            pub_date = f"{date_parts[0]:04d}-{date_parts[1]:02d}-{date_parts[2]:02d}"

        authors = []
        affiliations: list[str] = []
        countries: set[str] = set()
        for a in it.get("author") or []:
            nm = f"{a.get('given', '')} {a.get('family', '')}".strip() or a.get("name") or "Unknown"
            aff_names = [af.get("name", "") for af in (a.get("affiliation") or []) if af.get("name")]
            aff_str = "; ".join(aff_names) if aff_names else None
            if aff_str:
                affiliations.append(aff_str)
                low_aff = aff_str.lower()
                if "bangladesh" in low_aff:
                    countries.add("BD")
                for country_kw, code in [
                    ("united states", "US"), ("usa", "US"), ("united kingdom", "GB"), ("uk", "GB"),
                    ("japan", "JP"), ("australia", "AU"), ("canada", "CA"), ("germany", "DE"),
                    ("india", "IN"), ("china", "CN"), ("sweden", "SE"), ("malaysia", "MY"), ("south korea", "KR"),
                ]:
                    if country_kw in low_aff:
                        countries.add(code)
            authors.append(
                {
                    "name": nm,
                    "orcid": normalize_orcid(a.get("ORCID")),
                    "affiliation": aff_str,
                    "is_corresponding": a.get("sequence") == "first",
                }
            )

        raw_abs = it.get("abstract")
        clean_abs = re.sub(r"<[^>]+>", " ", raw_abs).strip() if raw_abs else None

        return {
            "title": title,
            "doi": normalize_doi(it.get("DOI")),
            "journal_name": journal,
            "publisher": it.get("publisher"),
            "issn": (it.get("ISSN") or [None])[0],
            "publication_date": pub_date,
            "publication_year": pub_year,
            "publication_type": it.get("type"),
            "abstract": clean_abs,
            "authors": authors,
            "affiliations": affiliations,
            "collaborator_countries": sorted(countries),
            "citation_count": it.get("is-referenced-by-count") or 0,
            "landing_page_url": it.get("URL") or (f"https://doi.org/{normalize_doi(it.get('DOI'))}" if it.get("DOI") else None),
            "source_provider": "crossref",
        }


class PubMedClient:
    BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

    def __init__(self, api_key: str | None = None, timeout: float = 20.0) -> None:
        self.api_key = (api_key if api_key is not None else os.environ.get("NCBI_API_KEY", "")).strip()
        self.tool = os.environ.get("NCBI_TOOL_NAME", "bangladesh_research_directory")
        self.timeout = timeout

    def _base_params(self) -> dict[str, Any]:
        p: dict[str, Any] = {"tool": self.tool, "email": _contact_email()}
        if self.api_key:
            p["api_key"] = self.api_key
        return p

    def search_and_fetch(self, term: str, retmax: int = 15) -> list[dict[str, Any]]:
        headers = {"User-Agent": _user_agent()}
        with httpx.Client(timeout=self.timeout, headers=headers) as client:
            search_params = {**self._base_params(), "db": "pubmed", "term": term, "retmode": "json", "retmax": min(retmax, 40)}
            s_resp = client.get(f"{self.BASE_URL}/esearch.fcgi", params=search_params)
            s_resp.raise_for_status()
            id_list = (s_resp.json().get("esearchresult") or {}).get("idlist") or []
            if not id_list:
                return []

            fetch_params = {**self._base_params(), "db": "pubmed", "id": ",".join(id_list), "retmode": "xml"}
            f_resp = client.get(f"{self.BASE_URL}/efetch.fcgi", params=fetch_params)
            f_resp.raise_for_status()
            return self._parse_pubmed_xml(f_resp.text)

    @staticmethod
    def _parse_pubmed_xml(xml_text: str) -> list[dict[str, Any]]:
        root = ET.fromstring(xml_text)
        works: list[dict[str, Any]] = []

        for article in root.findall(".//PubmedArticle"):
            pmid = (article.findtext(".//MedlineCitation/PMID") or "").strip() or None
            title = "".join(article.find(".//ArticleTitle").itertext()).strip() if article.find(".//ArticleTitle") is not None else ""
            if not title:
                continue

            journal = article.findtext(".//Article/Journal/Title")
            pub_year_str = (
                article.findtext(".//Article/Journal/JournalIssue/PubDate/Year")
                or article.findtext(".//Article/ArticleDate/Year")
            )
            pub_year = int(pub_year_str) if pub_year_str and pub_year_str.isdigit() else None

            abs_parts = ["".join(ab.itertext()).strip() for ab in article.findall(".//Article/Abstract/AbstractText")]
            abstract = " ".join(p for p in abs_parts if p) or None

            doi = None
            pmcid = None
            for aid in article.findall(".//PubmedData/ArticleIdList/ArticleId"):
                id_type = aid.attrib.get("IdType")
                if id_type == "doi" and aid.text:
                    doi = normalize_doi(aid.text)
                elif id_type == "pmc" and aid.text:
                    pmcid = aid.text.strip()

            authors = []
            affiliations: list[str] = []
            countries: set[str] = set()
            for au in article.findall(".//Article/AuthorList/Author"):
                fore = (au.findtext("ForeName") or "").strip()
                last = (au.findtext("LastName") or "").strip()
                nm = f"{fore} {last}".strip() or (au.findtext("CollectiveName") or "").strip()
                if not nm:
                    continue
                orcid = None
                for ident in au.findall("Identifier"):
                    if ident.attrib.get("Source", "").upper() == "ORCID" and ident.text:
                        orcid = normalize_orcid(ident.text)
                aff_texts = [af.text.strip() for af in au.findall(".//AffiliationInfo/Affiliation") if af.text]
                aff_str = "; ".join(aff_texts) if aff_texts else None
                if aff_str:
                    affiliations.append(aff_str)
                    low_a = aff_str.lower()
                    if "bangladesh" in low_a:
                        countries.add("BD")
                    for ckw, cc in [
                        ("usa", "US"), ("united states", "US"), ("uk", "GB"), ("united kingdom", "GB"),
                        ("australia", "AU"), ("japan", "JP"), ("canada", "CA"), ("sweden", "SE"), ("india", "IN"),
                    ]:
                        if ckw in low_a:
                            countries.add(cc)
                authors.append({"name": nm, "orcid": orcid, "affiliation": aff_str, "is_corresponding": False})

            pub_types = [pt.text.lower() for pt in article.findall(".//PublicationTypeList/PublicationType") if pt.text]
            ptype = "review" if any("review" in p for p in pub_types) else "journal_article"

            works.append(
                {
                    "title": title,
                    "doi": doi,
                    "pmid": pmid,
                    "pmcid": pmcid,
                    "journal_name": journal,
                    "publication_year": pub_year,
                    "publication_type": ptype,
                    "abstract": abstract,
                    "authors": authors,
                    "affiliations": affiliations,
                    "collaborator_countries": sorted(countries),
                    "landing_page_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else None,
                    "source_provider": "pubmed",
                }
            )
        return works


class RorClient:
    def __init__(self, base_url: str | None = None, timeout: float = 20.0) -> None:
        self.base_url = (base_url or os.environ.get("ROR_API_BASE_URL", "https://api.ror.org/v2")).rstrip("/")
        self.timeout = timeout

    def search_organizations(self, query: str, country_code: str = "BD") -> list[dict[str, Any]]:
        params: dict[str, Any] = {"query": query}
        if country_code:
            params["filter"] = f"locations.geonames_details.country_code:{country_code}"
        with httpx.Client(timeout=self.timeout, headers={"User-Agent": _user_agent()}) as client:
            resp = client.get(f"{self.base_url}/organizations", params=params)
            resp.raise_for_status()
            return resp.json().get("items") or []
