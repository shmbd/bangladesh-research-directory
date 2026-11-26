const CATEGORY_LABELS = {
  public_university: "Public University",
  private_university: "Private University",
  agricultural_veterinary_university: "Agricultural & Veterinary University",
  medical_university_institution: "Medical University & Specialized Institution",
  government_research_institute: "Government Research Institute",
  independent_research_organization: "Independent Research Organization",
  international_research_organization: "International Research Organization",
  specialized_scientific_technical: "Specialized Scientific & Technical Institution",
  university_research_centre: "University-Affiliated Research Centre",
};

const NAV_ROUTES = [
  { id: "home", label: "Home" },
  { id: "researchers", label: "Researchers" },
  { id: "institutions", label: "Institutions" },
  { id: "departments", label: "Departments" },
  { id: "fields", label: "Research Fields" },
  { id: "publications", label: "Publications" },
  { id: "collaborations", label: "Collaborations" },
  { id: "analytics", label: "Research Analytics" },
  { id: "about", label: "About" },
];

let currentView = "home";
let searchState = { q: "", category: "", division: "", discipline: "" };

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderBadge(status) {
  if (status === "verified") {
    return `<span class="badge badge-verified">Verified (Official Directory)</span>`;
  }
  return `<span class="badge badge-partial">Partially Verified (ORCID)</span>`;
}

let staticSeedCache = null;
const localApproved = [];
const localCandidates = [
  {
    id: "bdc91f9d-b2bf-4a48-9c2d-d4818ac60ccb",
    extracted_name: "Dr. Md. Mosaddek Khan",
    extracted_designation: "Associate Professor",
    institution_name: "University of Dhaka",
    extracted_orcid: "0000-0002-7871-7111",
    source_name: "ORCID Public API v3.0 (University of Dhaka)",
    review_status: "pending_review",
  },
  {
    id: "7fd251c1-6333-4fce-9da1-30de3b6d2d4a",
    extracted_name: "Dr. Sreebash Chandra Bhattacharjee",
    extracted_designation: "Principal Scientific Officer",
    institution_name: "Bangladesh Council of Scientific and Industrial Research",
    extracted_orcid: "0000-0002-2617-5816",
    source_name: "ORCID Public API v3.0 (BCSIR)",
    review_status: "pending_review",
  },
  {
    id: "c6d99ccd-7ed1-4734-b9ff-a4865d37eaad",
    extracted_name: "Mohammad Golam",
    extracted_designation: "Senior Scientific Officer",
    institution_name: "Bangladesh Agricultural Research Institute",
    extracted_orcid: "0000-0001-5054-9489",
    source_name: "ORCID Public API v3.0 (BARI)",
    review_status: "pending_review",
  },
];

async function getSeed() {
  if (!staticSeedCache) {
    const r = await fetch("./seed_data.json");
    staticSeedCache = await r.json();
  }
  return staticSeedCache;
}

async function fallbackStaticApi(path, opts = {}) {
  const u = new URL(path, "https://brd.local");
  const p = u.pathname;

  if (p.startsWith("/orcid-preview/")) {
    const oid = decodeURIComponent(p.split("/").pop()).match(/(\d{4}-\d{4}-\d{4}-\d{3}[\dX])/i);
    if (!oid) throw new Error("Invalid ORCID iD format.");
    const res = await fetch(`https://pub.orcid.org/v3.0/${oid[1].toUpperCase()}/record`, {
      headers: { Accept: "application/json" },
    });
    if (!res.ok) throw new Error("ORCID lookup failed.");
    const rec = await res.json();
    const person = rec.person || {};
    const given = person.name?.["given-names"]?.value || "";
    const family = person.name?.["family-names"]?.value || "";
    return {
      ok: true,
      record: {
        orcid: oid[1].toUpperCase(),
        full_name: person.name?.["credit-name"]?.value || `${given} ${family}`.trim(),
        biography: person.biography?.content || "",
        works_count: (rec["activities-summary"]?.works?.group || []).length,
      },
    };
  }

  const seed = await getSeed();
  const allRes = [...localApproved, ...(seed.researchers || [])];

  if (p === "/statistics") {
    const st = structuredClone(seed.statistics);
    st.database_counts.published_researchers = allRes.length;
    st.recently_verified_profiles = allRes.slice(0, 6);
    return st;
  }
  if (p === "/researchers") {
    const q = (u.searchParams.get("q") || "").toLowerCase().trim();
    const div = (u.searchParams.get("division") || "").toLowerCase();
    const disc = (u.searchParams.get("discipline") || "").toLowerCase();
    const items = allRes.filter((r) => {
      if (div && String(r.division || "").toLowerCase() !== div) return false;
      if (disc && String(r.primary_discipline_slug || "").toLowerCase() !== disc) return false;
      if (!q) return true;
      const hay = `${r.full_name} ${r.current_designation || ""} ${r.institution_name || ""} ${r.primary_discipline_name || ""} ${r.orcid || ""}`.toLowerCase();
      return q.split(/\s+/).every((t) => hay.includes(t));
    });
    return { total: items.length, items };
  }
  if (p.startsWith("/researchers/")) {
    const slug = decodeURIComponent(p.split("/").pop());
    if (seed.profiles[slug]) return seed.profiles[slug];
    const found = allRes.find((r) => r.slug === slug);
    if (!found) throw new Error("Profile not found");
    return { profile: found, appointments: [{ designation: found.current_designation, institution_name: found.institution_name, is_current: true, start_year: 2026 }], qualifications: [], publications: [] };
  }
  if (p === "/institutions") {
    const q = (u.searchParams.get("q") || "").toLowerCase().trim();
    const cat = u.searchParams.get("category") || "";
    const pageSize = Number(u.searchParams.get("page_size") || "60");
    const items = (seed.institutions || []).filter((i) => {
      if (cat && i.category !== cat) return false;
      if (!q) return true;
      const hay = `${i.official_name} ${i.short_name || ""} ${i.city || ""} ${i.division || ""}`.toLowerCase();
      return q.split(/\s+/).every((t) => hay.includes(t));
    });
    return { total: items.length, items: items.slice(0, pageSize) };
  }
  if (p.startsWith("/institutions/")) {
    const slug = decodeURIComponent(p.split("/").pop());
    const inst = (seed.institutions || []).find((i) => i.slug === slug);
    if (!inst) throw new Error("Institution not found");
    const units = (seed.departments || []).filter((d) => d.institution_slug === slug || d.institution_id === inst.id);
    const researchers = allRes.filter((r) => r.institution_slug === slug || r.current_institution_id === inst.id);
    return { institution: inst, organization_units: units, researchers };
  }
  if (p === "/departments") return { total: seed.departments.length, items: seed.departments };
  if (p === "/disciplines") return seed.disciplines;
  if (p === "/publications") return { total: seed.publications.length, items: seed.publications.slice(0, 40) };
  if (p === "/collaborations") return seed.collaborations;
  if (p === "/profile-claims" && opts.method === "POST") {
    const body = JSON.parse(opts.body || "{}");
    const em = String(body.institutional_email || "").toLowerCase();
    if (!em.includes("@") || em.endsWith("@gmail.com") || em.endsWith("@yahoo.com") || em.endsWith("@hotmail.com") || em.endsWith("@outlook.com")) {
      throw new Error("Please provide an official institutional email (.ac.bd, .gov.bd, .org.bd, .edu, .org).");
    }
    localCandidates.unshift({
      id: "claim-" + Date.now(),
      extracted_name: body.claimant_name,
      extracted_designation: body.designation || "Researcher",
      institution_name: body.institution_name_proposed || em.split("@")[1],
      extracted_orcid: body.orcid_id,
      source_name: "Self-Registration Portal",
      review_status: "pending_review",
    });
    return { message: "Claim queued in Editorial Verification Queue!" };
  }
  if (p === "/edge-admin/queue") {
    return { candidates: localCandidates.filter((c) => c.review_status === "pending_review") };
  }
  if (p.startsWith("/edge-admin/candidates/") && p.endsWith("/approve")) {
    const cid = decodeURIComponent(p.split("/")[3]);
    const c = localCandidates.find((x) => x.id === cid);
    if (c) {
      c.review_status = "approved";
      const slug = c.extracted_name.toLowerCase().replace(/[^a-z0-9]+/g, "-") + "-" + String(cid).slice(0, 5);
      localApproved.unshift({
        id: cid,
        slug,
        full_name: c.extracted_name,
        current_designation: c.extracted_designation,
        institution_name: c.institution_name,
        orcid: c.extracted_orcid,
        division: "Dhaka",
        publication_count: 0,
        verification_status: "verified",
      });
    }
    return { approved: true };
  }
  throw new Error("Route not found");
}

async function api(path, opts = {}) {
  try {
    const res = await fetch(`/api/v1${path}`, opts);
    const ct = res.headers.get("content-type") || "";
    if (res.ok && ct.includes("application/json")) {
      return await res.json();
    }
    if (!res.ok && ct.includes("application/json")) {
      const err = await res.json();
      throw new Error(err.detail || "API error");
    }
  } catch (e) {
    if (e.message && e.message.includes("institutional email")) throw e;
  }
  return fallbackStaticApi(path, opts);
}

function renderNav() {
  const nav = document.getElementById("primary-nav");
  nav.innerHTML = NAV_ROUTES.map(
    (r) =>
      `<button class="nav-btn ${currentView === r.id ? "active" : ""}" onclick="navigate('${r.id}')">${r.label}</button>`
  ).join("");
}

async function navigate(view, params = {}) {
  currentView = view;
  searchState = { ...searchState, ...params };
  renderNav();
  const root = document.getElementById("app");
  root.innerHTML = `<div class="card" style="font-size:0.9rem;color:var(--text-muted);">Loading directory records...</div>`;

  try {
    if (view === "home") await renderHome(root);
    else if (view === "researchers") await renderResearchers(root);
    else if (view === "profile") await renderProfile(root, params.slug);
    else if (view === "institutions") await renderInstitutions(root);
    else if (view === "institution-detail") await renderInstitutionDetail(root, params.slug);
    else if (view === "departments") await renderDepartments(root);
    else if (view === "fields") await renderFields(root);
    else if (view === "publications") await renderPublications(root);
    else if (view === "collaborations") await renderCollaborations(root);
    else if (view === "analytics") await renderAnalytics(root);
    else if (view === "claim") await renderClaim(root);
    else if (view === "admin") await renderAdmin(root);
    else renderAbout(root);
  } catch (err) {
    root.innerHTML = `<div class="card">Error loading view: ${esc(err.message)}</div>`;
  }
}

async function renderHome(root) {
  const [stats, discs, insts, pubs] = await Promise.all([
    api("/statistics"),
    api("/disciplines"),
    api("/institutions?page_size=6"),
    api("/publications?page_size=5"),
  ]);
  const c = stats.database_counts || {};
  root.innerHTML = `
    <section class="card" style="padding:2rem;margin-bottom:2rem;">
      <div style="font-size:0.75rem;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:var(--accent-primary);margin-bottom:0.4rem;">
        National Research Intelligence Platform
      </div>
      <h1 style="font-size:2.1rem;max-width:46rem;">Discover Bangladesh's Scientists, Researchers, Institutions &amp; Scholarly Output</h1>
      <p style="margin-top:0.75rem;color:var(--text-secondary);max-width:44rem;font-size:0.95rem;">
        Evidence-verified national directory spanning universities, government research institutes, medical centres, specialized laboratories, and active research personnel across all eight divisions of Bangladesh.
      </p>
      <form id="home-search-form" style="margin-top:1.25rem;display:flex;gap:0.6rem;max-width:42rem;flex-wrap:wrap;">
        <input id="home-q" class="input" style="flex:1;min-width:240px;" placeholder="Search researchers, ORCID, institutions, or fields (e.g. biomedical, chemistry, seaweeds)..." />
        <button type="submit" class="btn-primary">Search Directory →</button>
      </form>
      <div class="grid-4" style="margin-top:1.5rem;">
        <div class="card"><div style="font-size:0.75rem;color:var(--text-muted);">Registered Institutions</div><div class="serif mono" style="font-size:1.85rem;font-weight:700;">${c.institutions_registered ?? 0}</div><div style="font-size:0.72rem;color:var(--text-muted);">ROR v2 &amp; charter verified</div></div>
        <div class="card"><div style="font-size:0.75rem;color:var(--text-muted);">Published Researchers</div><div class="serif mono" style="font-size:1.85rem;font-weight:700;">${c.published_researchers ?? 0}</div><div style="font-size:0.72rem;color:var(--text-muted);">${c.verified_researchers ?? 0} directory · ${c.partially_verified_researchers ?? 0} ORCID</div></div>
        <div class="card"><div style="font-size:0.75rem;color:var(--text-muted);">Indexed Publications</div><div class="serif mono" style="font-size:1.85rem;font-weight:700;">${c.publications_indexed ?? 0}</div><div style="font-size:0.72rem;color:var(--text-muted);">Crossref, PubMed &amp; ORCID</div></div>
        <div class="card"><div style="font-size:0.75rem;color:var(--text-muted);">Departments &amp; Units</div><div class="serif mono" style="font-size:1.85rem;font-weight:700;">${c.departments_and_units ?? 0}</div><div style="font-size:0.72rem;color:var(--text-muted);">Flexible institutional hierarchies</div></div>
      </div>
    </section>

    <section style="margin-bottom:2.25rem;">
      <div class="utility-inner" style="margin-bottom:1rem;">
        <h2 style="font-size:1.4rem;">Recently Verified &amp; Indexed Researchers</h2>
        <button class="btn-secondary" onclick="navigate('researchers',{q:''})">Explore All Researchers →</button>
      </div>
      <div class="grid-3">
        ${(stats.recently_verified_profiles || [])
          .map(
            (r) => `
          <article class="card card-interactive" onclick="navigate('profile',{slug:'${esc(r.slug)}'})">
            <div class="utility-inner" style="margin-bottom:0.5rem;">
              <strong class="serif" style="font-size:1.05rem;">${esc(r.full_name)}</strong>
              ${renderBadge(r.verification_status)}
            </div>
            <div style="font-size:0.84rem;color:var(--text-secondary);">${esc(r.current_designation || "Researcher")} · ${esc(r.institution_name || "Bangladesh")}</div>
            <div style="margin-top:0.8rem;padding-top:0.65rem;border-top:1px solid var(--border-subtle);font-size:0.75rem;color:var(--text-muted);" class="utility-inner mono">
              <span>${r.orcid ? "ORCID " + esc(r.orcid) : ""}</span>
              <span>${r.publication_count ?? 0} pubs →</span>
            </div>
          </article>`
          )
          .join("")}
      </div>
    </section>

    <section style="margin-bottom:2.25rem;">
      <div class="utility-inner" style="margin-bottom:1rem;">
        <h2 style="font-size:1.4rem;">National Institutional Registry</h2>
        <button class="btn-secondary" onclick="navigate('institutions',{q:'',category:''})">Browse All ${c.institutions_registered} Institutions →</button>
      </div>
      <div class="grid-3">
        ${(insts.items || [])
          .map(
            (i) => `
          <article class="card card-interactive" onclick="navigate('institution-detail',{slug:'${esc(i.slug)}'})">
            <span class="tag">${esc(CATEGORY_LABELS[i.category] || i.category)}</span>
            <h3 style="font-size:1.05rem;margin-top:0.6rem;">${esc(i.official_name)} ${i.short_name ? "(" + esc(i.short_name) + ")" : ""}</h3>
            <div style="font-size:0.78rem;color:var(--text-muted);margin-top:0.35rem;">${esc(i.city || "")}, ${esc(i.division || "")} Division</div>
          </article>`
          )
          .join("")}
      </div>
    </section>

    <section>
      <div class="utility-inner" style="margin-bottom:1rem;">
        <h2 style="font-size:1.4rem;">Featured Scholarly Publications</h2>
        <button class="btn-secondary" onclick="navigate('publications')">All Publications →</button>
      </div>
      <div style="display:grid;gap:0.75rem;">
        ${(pubs.items || [])
          .map(
            (p) => `
          <article class="card">
            <div style="font-size:0.75rem;color:var(--text-muted);">${esc(p.publication_year)} · ${esc(p.journal_name || p.source_provider)}</div>
            <div class="serif" style="font-weight:700;margin-top:0.2rem;">${esc(p.title)}</div>
            ${p.doi ? `<div class="mono" style="font-size:0.74rem;color:var(--accent-primary);margin-top:0.25rem;">DOI: ${esc(p.doi)}</div>` : ""}
          </article>`
          )
          .join("")}
      </div>
    </section>
  `;
  document.getElementById("home-search-form").onsubmit = (e) => {
    e.preventDefault();
    navigate("researchers", { q: document.getElementById("home-q").value });
  };
}

async function renderResearchers(root) {
  const qs = new URLSearchParams();
  if (searchState.q) qs.set("q", searchState.q);
  if (searchState.division) qs.set("division", searchState.division);
  if (searchState.discipline) qs.set("discipline", searchState.discipline);
  qs.set("page_size", "50");
  const data = await api(`/researchers?${qs.toString()}`);

  root.innerHTML = `
    <h1 style="font-size:1.85rem;margin-bottom:0.35rem;">Researcher Directory (${data.total})</h1>
    <p style="font-size:0.88rem;color:var(--text-secondary);margin-bottom:1.25rem;">Search across published Bangladeshi scientists, professors, scientific officers, and doctoral researchers.</p>
    <form id="res-filter" class="card" style="margin-bottom:1.5rem;display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:0.75rem;">
      <input id="rq" class="input" value="${esc(searchState.q)}" placeholder="Name, topic, institution, or ORCID..." />
      <select id="rdiv" class="select">
        <option value="">All 8 Divisions</option>
        ${["Dhaka", "Chattogram", "Rajshahi", "Khulna", "Sylhet", "Barishal", "Rangpur", "Mymensingh"]
          .map((d) => `<option value="${d}" ${searchState.division === d ? "selected" : ""}>${d} Division</option>`)
          .join("")}
      </select>
      <button type="submit" class="btn-primary">Apply Search</button>
    </form>
    <div class="grid-3">
      ${(data.items || [])
        .map(
          (r) => `
        <article class="card card-interactive" onclick="navigate('profile',{slug:'${esc(r.slug)}'})">
          <div class="utility-inner" style="margin-bottom:0.45rem;">
            <strong class="serif" style="font-size:1.05rem;">${esc(r.full_name)}</strong>
            ${renderBadge(r.verification_status)}
          </div>
          <div style="font-size:0.84rem;color:var(--text-secondary);">${esc(r.current_designation || "Researcher")}</div>
          <div style="font-size:0.82rem;font-weight:500;margin-top:0.25rem;">${esc(r.institution_name || "")}</div>
          ${r.primary_discipline_name ? `<span class="tag" style="margin-top:0.5rem;">${esc(r.primary_discipline_name)}</span>` : ""}
          <div class="utility-inner mono" style="margin-top:0.85rem;padding-top:0.65rem;border-top:1px solid var(--border-subtle);font-size:0.74rem;color:var(--text-muted);">
            <span>${r.orcid ? "ORCID " + esc(r.orcid) : ""}</span>
            <span>${r.publication_count ?? 0} pubs →</span>
          </div>
        </article>`
        )
        .join("")}
    </div>
  `;
  document.getElementById("res-filter").onsubmit = (e) => {
    e.preventDefault();
    navigate("researchers", {
      q: document.getElementById("rq").value,
      division: document.getElementById("rdiv").value,
      discipline: "",
    });
  };
}

async function renderProfile(root, slug) {
  const data = await api(`/researchers/${encodeURIComponent(slug)}`);
  const p = data.profile;
  root.innerHTML = `
    <button class="btn-secondary" style="margin-bottom:1rem;" onclick="navigate('researchers')">← Back to Researchers</button>
    <section class="card" style="padding:1.75rem;margin-bottom:1.5rem;">
      <div class="utility-inner">
        <div>
          ${renderBadge(p.verification_status)}
          <h1 style="font-size:2rem;margin-top:0.5rem;">${esc(p.full_name)}</h1>
          <p style="color:var(--text-secondary);font-size:0.95rem;">${esc(p.current_designation || "Researcher")} ${p.department_name ? "— " + esc(p.department_name) : ""}</p>
          <p style="font-weight:600;margin-top:0.25rem;">${esc(p.institution_name || "")}</p>
        </div>
        <div class="mono" style="font-size:0.78rem;color:var(--text-muted);">
          ${p.orcid ? `<div>ORCID: <a href="https://orcid.org/${esc(p.orcid)}" target="_blank" rel="noreferrer" style="color:var(--accent-primary);">${esc(p.orcid)}</a></div>` : ""}
          <div>UUID: ${esc(String(p.id).slice(0, 8))}…</div>
        </div>
      </div>
      ${p.biography ? `<p style="margin-top:1rem;padding-top:1rem;border-top:1px solid var(--border-subtle);font-size:0.88rem;color:var(--text-secondary);">${esc(p.biography)}</p>` : ""}
    </section>

    <div class="grid-2">
      <section class="card">
        <h2 style="font-size:1.2rem;margin-bottom:0.75rem;">Academic &amp; Research Appointments</h2>
        <div style="display:grid;gap:0.6rem;font-size:0.85rem;">
          ${(data.appointments || [])
            .map(
              (a) => `
            <div style="padding:0.65rem;border:1px solid var(--border-subtle);border-radius:0.45rem;" class="utility-inner">
              <div><strong>${esc(a.designation)}</strong> · ${esc(a.institution_name)}</div>
              <span class="mono" style="font-size:0.75rem;color:var(--text-muted);">${a.start_year || "—"} – ${a.is_current ? "Present" : a.end_year || "Past"}</span>
            </div>`
            )
            .join("")}
        </div>
        <h2 style="font-size:1.2rem;margin:1.25rem 0 0.75rem;">Academic Qualifications</h2>
        <div style="display:grid;gap:0.6rem;font-size:0.85rem;">
          ${
            (data.qualifications || []).length === 0
              ? `<span style="color:var(--text-muted);">No degree records listed yet.</span>`
              : data.qualifications
                  .map(
                    (q) => `<div style="padding:0.65rem;border:1px solid var(--border-subtle);border-radius:0.45rem;"><strong>${esc(q.degree_title)}</strong> ${q.subject ? "in " + esc(q.subject) : ""} · ${esc(q.awarding_institution)} (${q.graduation_year || "—"})</div>`
                  )
                  .join("")
          }
        </div>
      </section>

      <section class="card">
        <h2 style="font-size:1.2rem;margin-bottom:0.75rem;">Verified Publications (${(data.publications || []).length})</h2>
        <div style="display:grid;gap:0.75rem;font-size:0.84rem;">
          ${
            (data.publications || []).length === 0
              ? `<span style="color:var(--text-muted);">No verified publications linked yet.</span>`
              : data.publications
                  .map(
                    (pub) => `
              <div style="padding-bottom:0.65rem;border-bottom:1px solid var(--border-subtle);">
                <div style="font-size:0.74rem;color:var(--text-muted);">${esc(pub.publication_year)} · ${esc(pub.journal_name || "")}</div>
                <div class="serif" style="font-weight:700;">${esc(pub.title)}</div>
                ${pub.doi ? `<div class="mono" style="font-size:0.74rem;color:var(--accent-primary);">DOI: ${esc(pub.doi)}</div>` : ""}
              </div>`
                  )
                  .join("")
          }
        </div>
      </section>
    </div>
  `;
}

async function renderInstitutions(root) {
  const qs = new URLSearchParams();
  if (searchState.q) qs.set("q", searchState.q);
  if (searchState.category) qs.set("category", searchState.category);
  if (searchState.division) qs.set("division", searchState.division);
  qs.set("page_size", "60");
  const data = await api(`/institutions?${qs.toString()}`);

  root.innerHTML = `
    <h1 style="font-size:1.85rem;margin-bottom:0.35rem;">National Institutional Registry (${data.total})</h1>
    <p style="font-size:0.88rem;color:var(--text-secondary);margin-bottom:1.25rem;">Universities, research institutes, medical centres, and specialized organizations verified across Bangladesh.</p>
    <form id="inst-filter" class="card" style="margin-bottom:1.5rem;display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:0.75rem;">
      <input id="iq" class="input" value="${esc(searchState.q)}" placeholder="Official name or acronym (DU, BUET, BCSIR, icddr,b)..." />
      <select id="icat" class="select">
        <option value="">All 9 Institutional Categories</option>
        ${Object.entries(CATEGORY_LABELS)
          .map(([k, v]) => `<option value="${k}" ${searchState.category === k ? "selected" : ""}>${esc(v)}</option>`)
          .join("")}
      </select>
      <button type="submit" class="btn-primary">Filter Registry</button>
    </form>
    <div class="grid-3">
      ${(data.items || [])
        .map(
          (i) => `
        <article class="card card-interactive" onclick="navigate('institution-detail',{slug:'${esc(i.slug)}'})">
          <span class="tag">${esc(CATEGORY_LABELS[i.category] || i.category)}</span>
          <h3 style="font-size:1.05rem;margin-top:0.55rem;">${esc(i.official_name)} ${i.short_name ? "(" + esc(i.short_name) + ")" : ""}</h3>
          <div style="font-size:0.78rem;color:var(--text-muted);margin-top:0.35rem;">${esc(i.city || "")}, ${esc(i.division || "")} Division ${i.established_year ? "· Est. " + i.established_year : ""}</div>
          <div class="utility-inner mono" style="margin-top:0.75rem;padding-top:0.6rem;border-top:1px solid var(--border-subtle);font-size:0.73rem;color:var(--text-muted);">
            <span>${i.ror_id ? "ROR:" + esc(i.ror_id.split("/").pop()) : "Charter Verified"}</span>
            <span>${i.unit_count ?? 0} units →</span>
          </div>
        </article>`
        )
        .join("")}
    </div>
  `;
  document.getElementById("inst-filter").onsubmit = (e) => {
    e.preventDefault();
    navigate("institutions", {
      q: document.getElementById("iq").value,
      category: document.getElementById("icat").value,
    });
  };
}

async function renderInstitutionDetail(root, slug) {
  const data = await api(`/institutions/${encodeURIComponent(slug)}`);
  const i = data.institution;
  root.innerHTML = `
    <button class="btn-secondary" style="margin-bottom:1rem;" onclick="navigate('institutions')">← Back to Registry</button>
    <section class="card" style="padding:1.75rem;margin-bottom:1.5rem;">
      <span class="tag">${esc(CATEGORY_LABELS[i.category] || i.category)}</span>
      <h1 style="font-size:2rem;margin-top:0.5rem;">${esc(i.official_name)} ${i.short_name ? "(" + esc(i.short_name) + ")" : ""}</h1>
      <p style="font-size:0.88rem;color:var(--text-secondary);margin-top:0.35rem;">${esc(i.city || "")}, ${esc(i.division || "")} Division · Ownership: ${esc(i.ownership_status || "Public")}</p>
      <div style="margin-top:0.75rem;display:flex;gap:1rem;font-size:0.82rem;">
        ${i.official_website ? `<a href="${esc(i.official_website)}" target="_blank" rel="noreferrer" style="color:var(--accent-primary);font-weight:600;">Official Website ↗</a>` : ""}
        ${i.ror_id ? `<a href="${esc(i.ror_id)}" target="_blank" rel="noreferrer" class="mono" style="color:var(--text-muted);">${esc(i.ror_id)}</a>` : ""}
      </div>
    </section>
    <h2 style="font-size:1.3rem;margin-bottom:0.75rem;">Organizational Units (${(data.organization_units || []).length})</h2>
    <div class="grid-3" style="margin-bottom:1.75rem;">
      ${(data.organization_units || [])
        .map((u) => `<div class="card"><span class="tag">${esc(u.unit_type)}</span><div style="font-weight:600;margin-top:0.4rem;">${esc(u.name)}</div></div>`)
        .join("") || `<div class="card" style="color:var(--text-muted);">Units progressively mapped from institutional directories.</div>`}
    </div>
    <h2 style="font-size:1.3rem;margin-bottom:0.75rem;">Associated Researchers (${(data.researchers || []).length})</h2>
    <div class="grid-3">
      ${(data.researchers || [])
        .map(
          (r) => `<div class="card card-interactive" onclick="navigate('profile',{slug:'${esc(r.slug)}'})"><strong>${esc(r.full_name)}</strong><div style="font-size:0.82rem;color:var(--text-secondary);">${esc(r.current_designation || "")}</div></div>`
        )
        .join("") || `<div class="card" style="color:var(--text-muted);">No published profiles linked yet.</div>`}
    </div>
  `;
}

async function renderDepartments(root) {
  const data = await api("/departments");
  root.innerHTML = `
    <h1 style="font-size:1.85rem;margin-bottom:1rem;">Faculties, Divisions, Departments &amp; Laboratories (${data.total})</h1>
    <div class="grid-3">
      ${(data.items || [])
        .map(
          (u) => `<div class="card"><span class="tag">${esc(u.unit_type)}</span><h3 style="font-size:1rem;margin-top:0.45rem;">${esc(u.name)}</h3><div style="font-size:0.8rem;color:var(--text-secondary);margin-top:0.25rem;">${esc(u.institution_name)}</div></div>`
        )
        .join("")}
    </div>
  `;
}

async function renderFields(root) {
  const data = await api("/disciplines");
  root.innerHTML = `
    <h1 style="font-size:1.85rem;margin-bottom:1rem;">Scientific Discipline Taxonomy (${data.total_disciplines} Fields)</h1>
    <div class="grid-2">
      ${(data.tree || [])
        .map(
          (d) => `
        <div class="card">
          <div class="utility-inner">
            <h2 style="font-size:1.15rem;">${esc(d.name)}</h2>
            <button class="btn-secondary" onclick="navigate('researchers',{discipline:'${esc(d.slug)}',q:''})">Researchers →</button>
          </div>
          <p style="font-size:0.84rem;color:var(--text-secondary);margin-top:0.4rem;">${esc(d.description)}</p>
          ${
            (d.subdisciplines || []).length
              ? `<div style="margin-top:0.65rem;display:flex;flex-wrap:wrap;gap:0.4rem;">${d.subdisciplines
                  .map((s) => `<span class="tag" style="font-weight:600;">${esc(s.name)}</span>`)
                  .join("")}</div>`
              : ""
          }
        </div>`
        )
        .join("")}
    </div>
  `;
}

async function renderPublications(root) {
  const data = await api("/publications?page_size=40");
  root.innerHTML = `
    <h1 style="font-size:1.85rem;margin-bottom:0.4rem;">Scholarly Publication Database (${data.total})</h1>
    <p style="font-size:0.86rem;color:var(--text-secondary);margin-bottom:1.25rem;">Deduplicated works retrieved via Crossref, PubMed, and ORCID. Historical paper affiliations are preserved separately from current employment.</p>
    <div style="display:grid;gap:0.75rem;">
      ${(data.items || [])
        .map(
          (p) => `
        <article class="card">
          <div style="font-size:0.75rem;color:var(--text-muted);">${esc(p.publication_year)} · ${esc(p.journal_name || p.source_provider)} ${p.discipline_name ? "· " + esc(p.discipline_name) : ""}</div>
          <h3 style="font-size:1.02rem;margin-top:0.2rem;">${p.landing_page_url ? `<a href="${esc(p.landing_page_url)}" target="_blank" rel="noreferrer" style="color:inherit;">${esc(p.title)}</a>` : esc(p.title)}</h3>
          <div class="mono" style="font-size:0.74rem;color:var(--accent-primary);margin-top:0.3rem;">${p.doi ? "DOI: " + esc(p.doi) : ""} ${p.pmid ? " PMID: " + esc(p.pmid) : ""}</div>
        </article>`
        )
        .join("")}
    </div>
  `;
}

async function renderCollaborations(root) {
  const data = await api("/collaborations");
  const countries = data.international_partner_countries || [];
  const maxC = Math.max(1, ...countries.map((c) => Number(c.publication_count || 0)));
  root.innerHTML = `
    <h1 style="font-size:1.85rem;margin-bottom:1rem;">Scientific Collaborations &amp; Partner Countries</h1>
    <div class="card">
      <h2 style="font-size:1.2rem;margin-bottom:0.85rem;">International Co-Authorship Countries on Indexed Works</h2>
      <div style="display:grid;gap:0.7rem;">
        ${countries
          .map(
            (c) => `
          <div>
            <div class="utility-inner" style="font-size:0.8rem;margin-bottom:0.2rem;"><strong class="mono">${esc(c.country_code)}</strong><span>${c.publication_count} works</span></div>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.max(5, Math.round((c.publication_count / maxC) * 100))}%"></div></div>
          </div>`
          )
          .join("")}
      </div>
    </div>
  `;
}

async function renderAnalytics(root) {
  const stats = await api("/statistics");
  const cats = stats.by_institution_category || [];
  const divs = stats.by_division || [];
  const maxCat = Math.max(1, ...cats.map((c) => Number(c.institution_count || 0)));
  const maxDiv = Math.max(1, ...divs.map((d) => Number(d.institution_count || 0)));

  root.innerHTML = `
    <h1 style="font-size:1.85rem;margin-bottom:0.4rem;">National Research Intelligence &amp; Coverage Analytics</h1>
    <p style="font-size:0.84rem;color:var(--text-secondary);margin-bottom:1.5rem;">Actual BRD database counts are reported separately from external UGC/ROR national reference denominators.</p>
    <div class="grid-2">
      <section class="card">
        <h2 style="font-size:1.2rem;margin-bottom:0.85rem;">Institutions by Category</h2>
        <div style="display:grid;gap:0.7rem;">
          ${cats
            .map(
              (c) => `
            <div>
              <div class="utility-inner" style="font-size:0.8rem;margin-bottom:0.2rem;"><span>${esc(CATEGORY_LABELS[c.category] || c.category)}</span><strong class="mono">${c.institution_count}</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:${Math.max(4, Math.round((c.institution_count / maxCat) * 100))}%"></div></div>
            </div>`
            )
            .join("")}
        </div>
      </section>
      <section class="card">
        <h2 style="font-size:1.2rem;margin-bottom:0.85rem;">Geographic Distribution Across 8 Divisions</h2>
        <div style="display:grid;gap:0.7rem;">
          ${divs
            .map(
              (d) => `
            <div>
              <div class="utility-inner" style="font-size:0.8rem;margin-bottom:0.2rem;"><span>${esc(d.division)} Division</span><strong class="mono">${d.institution_count} inst.</strong></div>
              <div class="bar-track"><div class="bar-fill" style="width:${Math.max(4, Math.round((d.institution_count / maxDiv) * 100))}%"></div></div>
            </div>`
            )
            .join("")}
        </div>
      </section>
    </div>
  `;
}

async function renderClaim(root) {
  root.innerHTML = `
    <div class="card" style="max-width:44rem;margin:0 auto;padding:1.75rem;">
      <h1 style="font-size:1.65rem;margin-bottom:0.4rem;">Researcher Self-Registration &amp; Profile Claim Portal</h1>
      <p style="font-size:0.85rem;color:var(--text-secondary);margin-bottom:1.25rem;">Connect your ORCID iD (live lookup from ORCID Public API v3.0) and verify your official institutional email (.ac.bd / .gov.bd / .org.bd).</p>
      <div style="display:flex;gap:0.5rem;margin-bottom:1rem;">
        <input id="orcid-in" class="input mono" placeholder="0000-0002-XXXX-XXXX" />
        <button id="btn-orcid-fetch" type="button" class="btn-secondary" style="white-space:nowrap;">Import ORCID</button>
      </div>
      <div id="orcid-msg" style="font-size:0.8rem;color:var(--accent-primary);margin-bottom:0.75rem;"></div>
      <form id="claim-form" style="display:grid;gap:0.85rem;">
        <input id="cl-name" required class="input" placeholder="Full Name *" />
        <input id="cl-email" required type="email" class="input" placeholder="Official Institutional Email * (e.g. researcher@du.ac.bd)" />
        <input id="cl-inst" class="input" placeholder="Institution Name" />
        <input id="cl-desig" class="input" placeholder="Current Designation (e.g. Associate Professor)" />
        <textarea id="cl-bio" rows="3" class="textarea" placeholder="Brief professional biography..."></textarea>
        <div id="claim-feedback" style="font-size:0.82rem;"></div>
        <button type="submit" class="btn-primary">Submit for Editorial Verification</button>
      </form>
    </div>
  `;
  document.getElementById("btn-orcid-fetch").onclick = async () => {
    const oid = document.getElementById("orcid-in").value.trim();
    if (!oid) return;
    try {
      const r = await api(`/orcid-preview/${encodeURIComponent(oid)}`);
      document.getElementById("cl-name").value = r.record.full_name || "";
      document.getElementById("cl-bio").value = r.record.biography || "";
      document.getElementById("orcid-msg").textContent = `Connected ORCID record: ${r.record.full_name} (${r.record.works_count} works found).`;
    } catch (e) {
      document.getElementById("orcid-msg").textContent = e.message;
    }
  };
  document.getElementById("claim-form").onsubmit = async (e) => {
    e.preventDefault();
    const fb = document.getElementById("claim-feedback");
    try {
      const res = await api("/profile-claims", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          claimant_name: document.getElementById("cl-name").value,
          institutional_email: document.getElementById("cl-email").value,
          orcid_id: document.getElementById("orcid-in").value || null,
          institution_name_proposed: document.getElementById("cl-inst").value,
          designation: document.getElementById("cl-desig").value,
          biography: document.getElementById("cl-bio").value,
        }),
      });
      fb.style.color = "var(--verified-fg)";
      fb.textContent = res.message;
    } catch (err) {
      fb.style.color = "#b91c1c";
      fb.textContent = err.message;
    }
  };
}

async function renderAdmin(root) {
  const q = await api("/edge-admin/queue");
  root.innerHTML = `
    <h1 style="font-size:1.85rem;margin-bottom:0.4rem;">Editorial &amp; Verification Queue</h1>
    <p style="font-size:0.85rem;color:var(--text-secondary);margin-bottom:1.25rem;">Collected and claimed candidate records remain isolated from public search until approved here.</p>
    <div style="display:grid;gap:0.75rem;">
      ${
        (q.candidates || []).length === 0
          ? `<div class="card">All staged candidate records have been reviewed.</div>`
          : q.candidates
              .map(
                (c) => `
          <div class="card utility-inner">
            <div>
              <strong style="font-size:1rem;">${esc(c.extracted_name)}</strong>
              <div style="font-size:0.82rem;color:var(--text-secondary);">${esc(c.extracted_designation || "")} · ${esc(c.institution_name || "")}</div>
              <div class="mono" style="font-size:0.75rem;color:var(--text-muted);">Source: ${esc(c.source_name)} ${c.extracted_orcid ? "· ORCID " + esc(c.extracted_orcid) : ""}</div>
            </div>
            <button class="btn-primary" onclick="approveEdgeCandidate('${esc(c.id)}')">Approve &amp; Publish</button>
          </div>`
              )
              .join("")
      }
    </div>
  `;
}

window.approveEdgeCandidate = async (id) => {
  await api(`/edge-admin/candidates/${encodeURIComponent(id)}/approve`, { method: "POST" });
  navigate("admin");
};

function renderAbout(root) {
  root.innerHTML = `
    <div class="card" style="max-width:48rem;padding:2rem;display:grid;gap:1rem;">
      <h1 style="font-size:1.9rem;">About &amp; Verification Governance</h1>
      <p style="color:var(--text-secondary);font-size:0.92rem;">The Bangladesh Research Directory (BRD) is a national research intelligence platform documenting scientists, researchers, academicians, institutions, and peer-reviewed publications across Bangladesh.</p>
      <p style="color:var(--text-secondary);font-size:0.92rem;">BRD enforces strict separation between staged candidate records and published profiles, preserves historical employment records on career transitions, separates historical publication affiliations from current employment, and automatically redacts private emails, personal phone numbers, and NIDs.</p>
    </div>
  `;
}

document.getElementById("btn-brand-home").onclick = () => navigate("home");
document.getElementById("btn-util-claim").onclick = () => navigate("claim");
document.getElementById("btn-util-admin").onclick = () => navigate("admin");
document.getElementById("btn-theme-toggle").onclick = () => {
  const cur = document.documentElement.getAttribute("data-theme") || "light";
  const next = cur === "light" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next);
};

navigate("home");
