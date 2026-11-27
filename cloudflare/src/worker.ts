/**
 * Bangladesh Research Directory (BRD) — Cloudflare Edge Worker & Public REST API v1
 *
 * Enforces strict initial-launch inclusion criteria consistently across all routes:
 * 1. Institutional Scope: University of Dhaka (DU) active on initial launch (extensible schema)
 * 2. Minimum Academic Rank: Assistant Professor or higher (`professor-emeritus`, `associate-professor`, `assistant-professor`)
 * 3. Minimum Publications: `publication_count >= 10`
 */
import seedData from "./seed_data.json";

export interface Env {
  ASSETS: { fetch: (req: Request) => Promise<Response> };
  DB?: any;
  BRD_CONTACT_EMAIL?: string;
  ORCID_API_BASE_URL?: string;
  OPENALEX_API_KEY?: string;
}

const ELIGIBLE_RANK_SLUGS = new Set([
  "professor-emeritus",
  "associate-professor",
  "assistant-professor",
]);
const MIN_PUBLICATION_COUNT = 10;

const PERSONAL_DOMAINS = new Set([
  "gmail.com",
  "googlemail.com",
  "yahoo.com",
  "hotmail.com",
  "outlook.com",
  "live.com",
  "icloud.com",
  "aol.com",
  "protonmail.com",
]);

const memClaims: any[] = [];
const memCorrections: any[] = [];
const memApprovedResearchers: any[] = [];

function isEligibleFaculty(r: any, activeInstIds: Set<string>, activeInstSlugs: Set<string>): boolean {
  if (!r) return false;
  if (!ELIGIBLE_RANK_SLUGS.has(String(r.primary_category_slug || ""))) return false;
  if (Number(r.publication_count || 0) < MIN_PUBLICATION_COUNT) return false;
  const instId = String(r.current_institution_id || "");
  const instSlug = String(r.institution_slug || "");
  return activeInstIds.has(instId) || activeInstSlugs.has(instSlug);
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type, Authorization",
      "Cache-Control": "no-store",
    },
  });
}

function validateInstitutionalEmail(raw?: string | null): string | null {
  if (!raw) return null;
  const email = raw.trim().toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) return null;
  const domain = email.split("@")[1];
  if (PERSONAL_DOMAINS.has(domain)) return null;
  if (
    [".ac.bd", ".edu.bd", ".gov.bd", ".org.bd", ".edu", ".org", ".ac.uk", ".int"].some((tld) =>
      domain.endsWith(tld)
    )
  ) {
    return email;
  }
  return null;
}

function redactPii(text?: string | null): string | null {
  if (!text) return null;
  return text
    .replace(/(?:\+?880[-\s]?|0)1[3-9]\d{2}[-\s]?\d{6}\b/g, "[phone-redacted]")
    .replace(/\b(?:nid|national\s*id)\s*[:#-]?\s*\d{10,17}\b/gi, "[id-redacted]");
}

function paginate<T>(items: T[], page: number, pageSize: number) {
  const total = items.length;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const safePage = Math.min(Math.max(1, page), totalPages);
  const start = (safePage - 1) * pageSize;
  return {
    page: safePage,
    page_size: pageSize,
    total,
    total_pages: totalPages,
    items: items.slice(start, start + pageSize),
  };
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    const path = url.pathname;

    if (request.method === "OPTIONS") {
      return jsonResponse({ ok: true });
    }

    if (!path.startsWith("/api/")) {
      return env.ASSETS.fetch(request);
    }

    const activeInsts = seedData.institutions as any[];
    const activeInstIds = new Set(activeInsts.map((i) => String(i.id)));
    const activeInstSlugs = new Set(activeInsts.map((i) => String(i.slug)));

    const allResearchers = [...memApprovedResearchers, ...(seedData.researchers as any[])].filter(
      (r) => isEligibleFaculty(r, activeInstIds, activeInstSlugs)
    );

    if (path === "/api/v1/health") {
      return jsonResponse({
        status: "healthy",
        runtime: "cloudflare-workers-edge",
        d1_bound: Boolean(env.DB),
        institutions_indexed: activeInsts.length,
        qualifying_faculty: allResearchers.length,
      });
    }

    if (path === "/api/v1/statistics" && request.method === "GET") {
      const baseStats: any = structuredClone(seedData.statistics);
      baseStats.database_counts.published_researchers = allResearchers.length;
      baseStats.recently_verified_profiles = allResearchers.slice(0, 6);
      return jsonResponse(baseStats);
    }

    if (path === "/api/v1/researchers" && request.method === "GET") {
      const q = (url.searchParams.get("q") || "").toLowerCase().trim();
      const instId = (url.searchParams.get("institution_id") || "").toLowerCase();
      const dept = (url.searchParams.get("department") || "").toLowerCase().trim();
      const catSlug = url.searchParams.get("category_slug") || "";
      const disc = (url.searchParams.get("discipline") || "").toLowerCase().trim();
      const hasOrcid = url.searchParams.get("has_orcid");
      const hasScholar = url.searchParams.get("has_google_scholar");
      const minPubs = Math.max(
        MIN_PUBLICATION_COUNT,
        Number(url.searchParams.get("min_publications") || String(MIN_PUBLICATION_COUNT))
      );
      const sortBy = url.searchParams.get("sort_by") || "publications";
      const page = Number(url.searchParams.get("page") || "1");
      const pageSize = Math.min(100, Math.max(1, Number(url.searchParams.get("page_size") || "24")));

      if (catSlug && !ELIGIBLE_RANK_SLUGS.has(catSlug)) {
        return jsonResponse(paginate([], page, pageSize));
      }

      const filtered = allResearchers.filter((r: any) => {
        if (Number(r.publication_count || 0) < minPubs) return false;
        if (hasOrcid === "true" && !r.orcid) return false;
        if (hasScholar === "true" && !r.google_scholar_url) return false;
        if (
          instId &&
          String(r.current_institution_id).toLowerCase() !== instId &&
          String(r.institution_slug || "").toLowerCase() !== instId
        ) {
          return false;
        }
        if (dept && !String(r.department_name || "").toLowerCase().includes(dept)) return false;
        if (catSlug && r.primary_category_slug !== catSlug) return false;
        if (disc) {
          const slugs: string[] = Array.isArray(r.discipline_slugs)
            ? r.discipline_slugs.map((s: string) => s.toLowerCase())
            : [String(r.primary_discipline_slug || "").toLowerCase()];
          if (!slugs.includes(disc) && !String(r.primary_discipline_name || "").toLowerCase().includes(disc)) {
            return false;
          }
        }
        if (!q) return true;
        const hay = [
          r.full_name,
          r.current_designation,
          r.institution_name,
          r.institution_short_name,
          r.department_name,
          r.primary_discipline_name,
          r.orcid,
          ...(r.research_interests || []),
        ]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        return q.split(/\s+/).every((tok) => hay.includes(tok));
      });

      filtered.sort((a: any, b: any) => {
        if (sortBy === "name") return String(a.full_name).localeCompare(String(b.full_name));
        return (
          Number(b.publication_count || 0) - Number(a.publication_count || 0) ||
          String(a.full_name).localeCompare(String(b.full_name))
        );
      });

      return jsonResponse(paginate(filtered, page, pageSize));
    }

    const resMatch = path.match(/^\/api\/v1\/researchers\/([^/]+)$/);
    if (resMatch && request.method === "GET") {
      const key = decodeURIComponent(resMatch[1]);
      const found = allResearchers.find((r) => r.slug === key || String(r.id) === key);
      if (!found) {
        return jsonResponse({ detail: "Qualifying researcher profile not found." }, 404);
      }
      const profilesMap = seedData.profiles as Record<string, any>;
      if (profilesMap[found.slug]) {
        return jsonResponse(profilesMap[found.slug]);
      }
      return jsonResponse({
        profile: found,
        appointments: [],
        qualifications: [],
        disciplines: [],
        publications: [],
        research_groups: [],
        projects: [],
        verification_history: [],
      });
    }

    if (path === "/api/v1/institutions" && request.method === "GET") {
      const q = (url.searchParams.get("q") || "").toLowerCase().trim();
      const cat = url.searchParams.get("category") || "";
      const page = Number(url.searchParams.get("page") || "1");
      const pageSize = Math.min(100, Math.max(1, Number(url.searchParams.get("page_size") || "24")));

      const filtered = activeInsts.filter((i) => {
        if (cat && i.category !== cat) return false;
        if (!q) return true;
        const hay = [i.official_name, i.short_name, i.city, i.division, i.ror_id]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        return q.split(/\s+/).every((tok) => hay.includes(tok));
      });
      return jsonResponse(paginate(filtered, page, pageSize));
    }

    const instMatch = path.match(/^\/api\/v1\/institutions\/([^/]+)$/);
    if (instMatch && request.method === "GET") {
      const key = decodeURIComponent(instMatch[1]);
      const inst = activeInsts.find((i) => i.slug === key || String(i.id) === key);
      if (!inst) return jsonResponse({ detail: "Institution not found." }, 404);
      const units = (seedData.departments as any[]).filter(
        (u) => u.institution_id === inst.id || u.institution_slug === inst.slug
      );
      const researchers = allResearchers.filter(
        (r) => r.current_institution_id === inst.id || r.institution_slug === inst.slug
      );
      return jsonResponse({
        institution: inst,
        affiliated_centres: [],
        organization_units: units,
        research_groups: [],
        researchers,
        publications: [],
        verification_history: [
          {
            verification_dimension: "institutional_status",
            verification_outcome: inst.verification_status,
            source_name: "Research Organization Registry (ROR v2)",
            evidence_url: inst.ror_id || inst.official_website,
            verification_method: "ror_verified",
          },
        ],
      });
    }

    if (path === "/api/v1/departments" && request.method === "GET") {
      const q = (url.searchParams.get("q") || "").toLowerCase().trim();
      const items = (seedData.departments as any[]).filter((u) =>
        !q ? true : `${u.name} ${u.institution_name}`.toLowerCase().includes(q)
      );
      return jsonResponse({ page: 1, page_size: items.length, total: items.length, items });
    }

    if (path === "/api/v1/disciplines" && request.method === "GET") {
      return jsonResponse(seedData.disciplines);
    }

    if (path === "/api/v1/categories" && request.method === "GET") {
      return jsonResponse({ items: seedData.categories });
    }

    if (path === "/api/v1/publications" && request.method === "GET") {
      const page = Number(url.searchParams.get("page") || "1");
      const pageSize = Math.min(100, Math.max(1, Number(url.searchParams.get("page_size") || "20")));
      return jsonResponse(paginate(seedData.publications as any[], page, pageSize));
    }

    if (path === "/api/v1/profile-claims" && request.method === "POST") {
      const body: any = await request.json();
      const validEmail = validateInstitutionalEmail(body.institutional_email);
      if (!validEmail) {
        return jsonResponse(
          {
            detail:
              "Please use an official institutional email (.ac.bd, .edu.bd, .gov.bd, .org.bd, .edu, .org).",
          },
          400
        );
      }
      const claimId = crypto.randomUUID();
      memClaims.unshift({
        id: claimId,
        claimant_name: String(body.claimant_name || "").trim(),
        institutional_email: validEmail,
        orcid_id: body.orcid_id || null,
        designation: body.designation || "Assistant Professor",
        biography: redactPii(body.biography),
        status: "pending_review",
        created_at: new Date().toISOString(),
      });
      return jsonResponse({ claim_id: claimId, status: "pending_review" }, 201);
    }

    if (path === "/api/v1/corrections" && request.method === "POST") {
      const body: any = await request.json();
      const corrId = crypto.randomUUID();
      memCorrections.unshift({
        id: corrId,
        description: redactPii(body.description) || "",
        status: "open",
      });
      return jsonResponse({ correction_id: corrId, status: "open" }, 201);
    }

    return jsonResponse({ detail: `Endpoint ${path} not found.` }, 404);
  },
};
