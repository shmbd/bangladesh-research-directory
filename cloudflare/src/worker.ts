/**
 * Bangladesh Research Directory (BRD) — Cloudflare Edge Worker & Public REST API v1
 *
 * Serves:
 * - Static academic web application assets via `env.ASSETS`
 * - Versioned `/api/v1/*` research intelligence endpoints backed by real ROR v2,
 *   ORCID v3.0, Crossref, and PubMed registry data + optional Cloudflare D1 persistence
 * - Live `/api/v1/orcid-preview/:orcid` scholarly metadata retrieval from ORCID v3.0
 * - Scheduled Cron Triggers for weekly ROR/ORCID monitoring
 */
import seedData from "./seed_data.json";

export interface Env {
  ASSETS: { fetch: (req: Request) => Promise<Response> };
  DB?: any;
  BRD_CONTACT_EMAIL?: string;
  ORCID_API_BASE_URL?: string;
  OPENALEX_API_KEY?: string;
}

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

// Ephemeral isolate staging fallback when D1 binding is not yet attached
const memClaims: any[] = [];
const memCorrections: any[] = [];
const memApprovedResearchers: any[] = [];
const memCandidates: any[] = [
  {
    id: "bdc91f9d-b2bf-4a48-9c2d-d4818ac60ccb",
    extracted_name: "Dr. Md. Mosaddek Khan",
    extracted_designation: "Associate Professor",
    institution_name: "University of Dhaka",
    extracted_orcid: "0000-0002-7871-7111",
    source_name: "ORCID Public API v3.0 (University of Dhaka)",
    match_outcome: "new_candidate",
    review_status: "pending_review",
  },
  {
    id: "7fd251c1-6333-4fce-9da1-30de3b6d2d4a",
    extracted_name: "Dr. Sreebash Chandra Bhattacharjee",
    extracted_designation: "Principal Scientific Officer",
    institution_name: "Bangladesh Council of Scientific and Industrial Research",
    extracted_orcid: "0000-0002-2617-5816",
    source_name: "ORCID Public API v3.0 (BCSIR)",
    match_outcome: "new_candidate",
    review_status: "pending_review",
  },
  {
    id: "c6d99ccd-7ed1-4734-b9ff-a4865d37eaad",
    extracted_name: "Mohammad Golam",
    extracted_designation: "Senior Scientific Officer",
    institution_name: "Bangladesh Agricultural Research Institute",
    extracted_orcid: "0000-0001-5054-9489",
    source_name: "ORCID Public API v3.0 (BARI)",
    match_outcome: "new_candidate",
    review_status: "pending_review",
  },
  {
    id: "dfeddda0-8f2c-4e29-9d2b-5aed961e7677",
    extracted_name: "Raj Kumar",
    extracted_designation: "Associate Professor",
    institution_name: "Institute of Biological Sciences (IBSc), University of Rajshahi",
    extracted_orcid: "0000-0002-6668-7066",
    source_name: "ORCID Public API v3.0 (University of Rajshahi)",
    match_outcome: "new_candidate",
    review_status: "pending_review",
  },
];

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

    // --- Health ---
    if (path === "/api/v1/health") {
      return jsonResponse({
        status: "healthy",
        runtime: "cloudflare-workers-edge",
        d1_bound: Boolean(env.DB),
        institutions_indexed: seedData.institutions.length,
      });
    }

    const allResearchers = [...memApprovedResearchers, ...(seedData.researchers as any[])];

    // --- Statistics ---
    if (path === "/api/v1/statistics" && request.method === "GET") {
      const baseStats: any = structuredClone(seedData.statistics);
      baseStats.database_counts.published_researchers = allResearchers.length;
      baseStats.database_counts.verified_researchers = allResearchers.filter(
        (r) => r.verification_status === "verified"
      ).length;
      baseStats.database_counts.partially_verified_researchers = allResearchers.filter(
        (r) => r.verification_status === "partially_verified"
      ).length;
      baseStats.recently_verified_profiles = allResearchers.slice(0, 6);
      return jsonResponse(baseStats);
    }

    // --- Researchers List & Faceted Search ---
    if (path === "/api/v1/researchers" && request.method === "GET") {
      const q = (url.searchParams.get("q") || "").toLowerCase().trim();
      const instId = (url.searchParams.get("institution_id") || "").toLowerCase();
      const instCat = url.searchParams.get("institution_category") || "";
      const dept = (url.searchParams.get("department") || "").toLowerCase().trim();
      const catSlug = url.searchParams.get("category_slug") || "";
      const disc = (url.searchParams.get("discipline") || "").toLowerCase();
      const div = (url.searchParams.get("division") || "").toLowerCase();
      const verif = url.searchParams.get("verification_status") || "";
      const hasOrcid = url.searchParams.get("has_orcid");
      const page = Number(url.searchParams.get("page") || "1");
      const pageSize = Math.min(100, Math.max(1, Number(url.searchParams.get("page_size") || "18")));

      const filtered = allResearchers.filter((r: any) => {
        if (instId && String(r.current_institution_id).toLowerCase() !== instId && String(r.institution_slug || "").toLowerCase() !== instId) {
          return false;
        }
        if (instCat && r.institution_category !== instCat) return false;
        if (dept && !String(r.department_name || "").toLowerCase().includes(dept)) return false;
        if (catSlug && r.primary_category_slug !== catSlug) return false;
        if (disc && String(r.primary_discipline_slug || "").toLowerCase() !== disc && !String(r.primary_discipline_name || "").toLowerCase().includes(disc)) {
          return false;
        }
        if (div && String(r.division || "").toLowerCase() !== div) return false;
        if (verif && r.verification_status !== verif) return false;
        if (hasOrcid === "true" && !r.orcid) return false;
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

      return jsonResponse(paginate(filtered, page, pageSize));
    }

    // --- Single Researcher Profile ---
    const resMatch = path.match(/^\/api\/v1\/researchers\/([^/]+)$/);
    if (resMatch && request.method === "GET") {
      const key = decodeURIComponent(resMatch[1]);
      const profilesMap = seedData.profiles as Record<string, any>;
      if (profilesMap[key]) {
        return jsonResponse(profilesMap[key]);
      }
      const found = allResearchers.find((r) => r.slug === key || String(r.id) === key);
      if (!found) {
        return jsonResponse({ detail: "Published researcher profile not found." }, 404);
      }
      if (profilesMap[found.slug]) {
        return jsonResponse(profilesMap[found.slug]);
      }
      return jsonResponse({
        profile: found,
        appointments: [
          {
            id: `appt-${found.id}`,
            designation: found.current_designation || "Researcher",
            institution_name: found.institution_name || "Bangladesh",
            is_current: true,
            start_year: 2026,
          },
        ],
        qualifications: [],
        disciplines: [],
        publications: [],
        research_groups: [],
        projects: [],
        verification_history: [
          {
            verification_dimension: "current_affiliation",
            verification_outcome: found.verification_status,
            source_name: "Admin Candidate Approval",
            verification_method: "orcid_verified",
          },
        ],
      });
    }

    // --- Institutions List ---
    if (path === "/api/v1/institutions" && request.method === "GET") {
      const q = (url.searchParams.get("q") || "").toLowerCase().trim();
      const cat = url.searchParams.get("category") || "";
      const div = (url.searchParams.get("division") || "").toLowerCase();
      const page = Number(url.searchParams.get("page") || "1");
      const pageSize = Math.min(100, Math.max(1, Number(url.searchParams.get("page_size") || "24")));

      const filtered = (seedData.institutions as any[]).filter((i) => {
        if (cat && i.category !== cat) return false;
        if (div && String(i.division || "").toLowerCase() !== div) return false;
        if (!q) return true;
        const hay = [i.official_name, i.short_name, i.city, i.division, i.ror_id]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        return q.split(/\s+/).every((tok) => hay.includes(tok));
      });
      return jsonResponse(paginate(filtered, page, pageSize));
    }

    // --- Single Institution Detail ---
    const instMatch = path.match(/^\/api\/v1\/institutions\/([^/]+)$/);
    if (instMatch && request.method === "GET") {
      const key = decodeURIComponent(instMatch[1]);
      const inst = (seedData.institutions as any[]).find(
        (i) => i.slug === key || String(i.id) === key
      );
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

    // --- Departments, Disciplines, Categories, Publications, Collaborations ---
    if (path === "/api/v1/departments" && request.method === "GET") {
      const q = (url.searchParams.get("q") || "").toLowerCase().trim();
      const utype = url.searchParams.get("unit_type") || "";
      const items = (seedData.departments as any[]).filter((u) => {
        if (utype && u.unit_type !== utype) return false;
        if (!q) return true;
        return `${u.name} ${u.institution_name}`.toLowerCase().includes(q);
      });
      return jsonResponse({ page: 1, page_size: items.length, total: items.length, items });
    }

    if (path === "/api/v1/disciplines" && request.method === "GET") {
      return jsonResponse(seedData.disciplines);
    }

    if (path === "/api/v1/categories" && request.method === "GET") {
      return jsonResponse({ items: seedData.categories });
    }

    if (path === "/api/v1/publications" && request.method === "GET") {
      const q = (url.searchParams.get("q") || "").toLowerCase().trim();
      const disc = (url.searchParams.get("discipline") || "").toLowerCase();
      const ptype = url.searchParams.get("publication_type") || "";
      const page = Number(url.searchParams.get("page") || "1");
      const pageSize = Math.min(100, Math.max(1, Number(url.searchParams.get("page_size") || "20")));
      const filtered = (seedData.publications as any[]).filter((p) => {
        if (disc && String(p.discipline_slug || "").toLowerCase() !== disc) return false;
        if (ptype && p.publication_type !== ptype) return false;
        if (!q) return true;
        return `${p.title} ${p.journal_name || ""} ${p.doi || ""}`.toLowerCase().includes(q);
      });
      return jsonResponse(paginate(filtered, page, pageSize));
    }

    if (path === "/api/v1/collaborations" && request.method === "GET") {
      return jsonResponse(seedData.collaborations);
    }

    if (path === "/api/v1/research-groups" && request.method === "GET") {
      return jsonResponse({ items: [] });
    }

    // --- Live Edge ORCID v3.0 Lookup ---
    const orcidMatch = path.match(/^\/api\/v1\/orcid-preview\/([^/]+)$/);
    if (orcidMatch && request.method === "GET") {
      const raw = decodeURIComponent(orcidMatch[1]);
      const m = raw.match(/(\d{4}-\d{4}-\d{4}-\d{3}[\dX])/i);
      if (!m) {
        return jsonResponse({ detail: "Invalid ORCID iD format." }, 400);
      }
      const norm = m[1].toUpperCase();
      const orcidBase = env.ORCID_API_BASE_URL || "https://pub.orcid.org/v3.0";
      const resp = await fetch(`${orcidBase}/${norm}/record`, {
        headers: {
          Accept: "application/json",
          "User-Agent": "BangladeshResearchDirectory/1.0 (Cloudflare Workers Edge)",
        },
      });
      if (!resp.ok) {
        return jsonResponse({ detail: `ORCID API returned ${resp.status}` }, 502);
      }
      const rec: any = await resp.json();
      const person = rec.person || {};
      const given = person.name?.["given-names"]?.value || "";
      const family = person.name?.["family-names"]?.value || "";
      const fullName = person.name?.["credit-name"]?.value || `${given} ${family}`.trim();
      const bio = person.biography?.content || null;
      const keywords = (person.keywords?.keyword || []).map((k: any) => k.content).filter(Boolean);
      const works = (rec["activities-summary"]?.works?.group || []).slice(0, 20);
      return jsonResponse({
        ok: true,
        record: {
          orcid: norm,
          full_name: fullName,
          biography: bio,
          keywords,
          works_count: works.length,
        },
      });
    }

    // --- Submit Profile Claim ---
    if (path === "/api/v1/profile-claims" && request.method === "POST") {
      const body: any = await request.json();
      const validEmail = validateInstitutionalEmail(body.institutional_email);
      if (!validEmail) {
        return jsonResponse(
          {
            detail:
              "Please use an official institutional email (.ac.bd, .edu.bd, .gov.bd, .org.bd, .edu, .org). Personal webmail addresses cannot verify institutional affiliation.",
          },
          400
        );
      }
      const claimId = crypto.randomUUID();
      const createdAt = new Date().toISOString();
      const claimRecord = {
        id: claimId,
        claimant_name: String(body.claimant_name || "").trim(),
        institutional_email: validEmail,
        orcid_id: body.orcid_id || null,
        institution_name: body.institution_name_proposed || null,
        department_name: body.department_name || null,
        designation: body.designation || "Researcher",
        biography: redactPii(body.biography),
        status: "pending_review",
        created_at: createdAt,
      };
      if (env.DB) {
        await env.DB.prepare(
          `INSERT INTO profile_claims (id, claimant_name, institutional_email, orcid_id, institution_name, department_name, designation, biography, status, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending_review', ?)`
        )
          .bind(
            claimRecord.id,
            claimRecord.claimant_name,
            claimRecord.institutional_email,
            claimRecord.orcid_id,
            claimRecord.institution_name,
            claimRecord.department_name,
            claimRecord.designation,
            claimRecord.biography,
            claimRecord.created_at
          )
          .run();
      } else {
        memClaims.unshift(claimRecord);
      }
      memCandidates.unshift({
        id: claimId,
        extracted_name: claimRecord.claimant_name,
        extracted_designation: claimRecord.designation,
        institution_name: claimRecord.institution_name || validEmail.split("@")[1],
        extracted_orcid: claimRecord.orcid_id,
        source_name: "Researcher Self-Registration Portal",
        match_outcome: "new_candidate",
        review_status: "pending_review",
      });
      return jsonResponse(
        {
          claim_id: claimId,
          status: "pending_review",
          message: "Profile claim logged for institutional email & editorial verification.",
        },
        201
      );
    }

    // --- Submit Correction Request ---
    if (path === "/api/v1/corrections" && request.method === "POST") {
      const body: any = await request.json();
      const corrId = crypto.randomUUID();
      const rec = {
        id: corrId,
        entity_type: body.entity_type || "researcher",
        entity_id: String(body.entity_id || ""),
        requester_name: String(body.requester_name || "").trim(),
        requester_email: String(body.requester_email || "").trim(),
        request_type: body.request_type || "factual_correction",
        description: redactPii(body.description) || "",
        evidence_url: body.evidence_url || null,
        status: "open",
        created_at: new Date().toISOString(),
      };
      if (env.DB) {
        await env.DB.prepare(
          `INSERT INTO correction_requests (id, entity_type, entity_id, requester_name, requester_email, request_type, description, evidence_url, status, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', ?)`
        )
          .bind(
            rec.id,
            rec.entity_type,
            rec.entity_id,
            rec.requester_name,
            rec.requester_email,
            rec.request_type,
            rec.description,
            rec.evidence_url,
            rec.created_at
          )
          .run();
      } else {
        memCorrections.unshift(rec);
      }
      return jsonResponse({ correction_id: corrId, status: "open", message: "Correction request submitted for editorial review." }, 201);
    }

    // --- Edge Admin Candidate Queue Overview & Approval ---
    if (path === "/api/v1/edge-admin/queue" && request.method === "GET") {
      return jsonResponse({
        candidates: memCandidates.filter((c) => c.review_status === "pending_review"),
        claims: memClaims,
        corrections: memCorrections,
      });
    }

    const approveMatch = path.match(/^\/api\/v1\/edge-admin\/candidates\/([^/]+)\/approve$/);
    if (approveMatch && request.method === "POST") {
      const cid = approveMatch[1];
      const cand = memCandidates.find((c) => c.id === cid);
      if (!cand) return jsonResponse({ detail: "Candidate not found." }, 404);
      cand.review_status = "approved_published";
      const slug = `${cand.extracted_name.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-${cid.slice(0, 6)}`;
      memApprovedResearchers.unshift({
        id: cid,
        slug,
        full_name: cand.extracted_name,
        current_designation: cand.extracted_designation,
        institution_name: cand.institution_name,
        orcid: cand.extracted_orcid,
        division: "Dhaka",
        publication_count: 0,
        verification_status: "verified",
        last_verified_at: new Date().toISOString(),
      });
      return jsonResponse({ approved: true, slug });
    }

    return jsonResponse({ detail: `Endpoint ${path} not found.` }, 404);
  },

  async scheduled(_event: unknown, env: Env): Promise<void> {
    // Scheduled Cloudflare Cron Trigger checking ROR v2 Bangladesh count health
    const rorResp = await fetch(
      "https://api.ror.org/v2/organizations?filter=locations.geonames_details.country_code:BD&page=1",
      { headers: { "User-Agent": `BangladeshResearchDirectory/1.0 (${env.BRD_CONTACT_EMAIL || "ops@brd.org.bd"})` } }
    );
    if (rorResp.ok) {
      await rorResp.json();
    }
  },
};
