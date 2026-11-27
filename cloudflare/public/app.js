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

const ELIGIBLE_RANK_SLUGS = new Set([
  "professor-emeritus",
  "associate-professor",
  "assistant-professor",
]);
const MIN_PUBLICATIONS = 10;

// Strictly 4 primary navigation tabs
const NAV_ROUTES = [
  { id: "home", label: "Home" },
  { id: "researchers", label: "Researchers / Academicians" },
  { id: "institutions", label: "Institutions" },
  { id: "fields", label: "Research Fields" },
];

const RANK_COLORS = {
  "professor-emeritus": "var(--accent-primary)",
  "associate-professor": "var(--accent-secondary)",
  "assistant-professor": "var(--accent-amber)",
};

const BRACKET_MIN = {
  "10–19 publications": "10",
  "20–34 publications": "20",
  "35–49 publications": "35",
  "50+ publications": "50",
};

let currentView = "home";
let searchState = {
  q: "",
  category_slug: "",
  discipline: "",
  department: "",
  has_google_scholar: "",
  has_orcid: "",
  min_publications: "10",
  sort_by: "publications",
  page: 1,
};
let chartState = {
  fieldMode: "all",
  fieldSort: "researchers",
  selectedFieldSlug: "",
};

let staticSeedCache = null;

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderBadge(status) {
  if (status === "verified") {
    return `<span class="badge badge-verified">DU Verified</span>`;
  }
  return `<span class="badge badge-partial">ORCID Verified</span>`;
}

function renderResearcherCard(r) {
  const areas = (r.research_interests || []).slice(0, 3);
  const scholarHtml = r.google_scholar_url
    ? `<a href="${esc(r.google_scholar_url)}" target="_blank" rel="noreferrer" onclick="event.stopPropagation()" class="tag" style="color:var(--accent-primary);border-color:var(--border-strong);font-weight:600;text-decoration:none;">Google Scholar ↗</a>`
    : `<span class="tag" style="color:var(--text-muted);">Google Scholar: —</span>`;
  const orcidHtml = r.orcid
    ? `<a href="https://orcid.org/${esc(r.orcid)}" target="_blank" rel="noreferrer" onclick="event.stopPropagation()" class="tag mono" style="color:var(--accent-primary);border-color:var(--border-strong);font-weight:600;text-decoration:none;">ORCID: ${esc(r.orcid)} ↗</a>`
    : `<span class="tag mono" style="color:var(--text-muted);">ORCID: —</span>`;

  return `
    <article class="card card-interactive" style="display:flex;flex-direction:column;justify-content:space-between;gap:0.85rem;" onclick="navigate('profile',{slug:'${esc(r.slug)}'})">
      <div>
        <div class="utility-inner" style="align-items:flex-start;margin-bottom:0.3rem;">
          <div>
            <strong class="serif" style="font-size:1.06rem;display:block;">${esc(r.full_name)}</strong>
            <div style="font-size:0.83rem;font-weight:500;color:var(--text-secondary);margin-top:0.12rem;">${esc(r.current_designation || "Faculty Member")}</div>
          </div>
          ${renderBadge(r.verification_status)}
        </div>

        <div style="font-size:0.77rem;color:var(--text-muted);margin-top:0.25rem;">
          ${esc(r.department_name ? r.department_name + " · " : "")}<strong style="color:var(--text-secondary);">${esc(r.institution_short_name || r.institution_name || "University of Dhaka")}</strong>
        </div>

        <div style="margin-top:0.65rem;">
          <div style="font-size:0.67rem;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;color:var(--text-muted);margin-bottom:0.3rem;">Research Area</div>
          <div style="display:flex;gap:0.32rem;flex-wrap:wrap;">
            ${r.primary_discipline_name ? `<span class="tag" style="background:var(--accent-soft);color:var(--accent-soft-fg);border-color:transparent;font-weight:600;">${esc(r.primary_discipline_name)}</span>` : ""}
            ${areas
              .map(
                (a) =>
                  `<span class="tag">${esc(a.length > 40 ? a.slice(0, 38) + "…" : a)}</span>`
              )
              .join("")}
          </div>
        </div>

        <div style="margin-top:0.7rem;display:flex;gap:0.4rem;flex-wrap:wrap;">
          ${scholarHtml}
          ${orcidHtml}
        </div>
      </div>

      <div style="padding-top:0.6rem;border-top:1px solid var(--border-subtle);font-size:0.76rem;color:var(--text-muted);" class="utility-inner mono">
        <span><strong>${r.publication_count ?? 0}</strong> publications</span>
        <strong style="color:var(--accent-primary);font-family:Inter,sans-serif;">Full Profile →</strong>
      </div>
    </article>`;
}

async function getSeed() {
  if (!staticSeedCache) {
    const r = await fetch("./seed_data.json");
    staticSeedCache = await r.json();
  }
  return staticSeedCache;
}

function isEligibleResearcher(r) {
  return (
    r &&
    ELIGIBLE_RANK_SLUGS.has(String(r.primary_category_slug || "")) &&
    Number(r.publication_count || 0) >= MIN_PUBLICATIONS
  );
}

async function fallbackStaticApi(path) {
  const u = new URL(path, "https://brd.local");
  const p = u.pathname;
  const seed = await getSeed();
  const allRes = (seed.researchers || []).filter(isEligibleResearcher);

  if (p === "/statistics") {
    return seed.statistics;
  }
  if (p === "/researchers") {
    const q = (u.searchParams.get("q") || "").toLowerCase().trim();
    const disc = (u.searchParams.get("discipline") || "").toLowerCase().trim();
    const catSlug = u.searchParams.get("category_slug") || "";
    const dept = (u.searchParams.get("department") || "").toLowerCase().trim();
    const hasScholar = u.searchParams.get("has_google_scholar");
    const hasOrcid = u.searchParams.get("has_orcid");
    const minPubs = Math.max(
      MIN_PUBLICATIONS,
      Number(u.searchParams.get("min_publications") || "10")
    );
    const sortBy = u.searchParams.get("sort_by") || "publications";
    const page = Math.max(1, Number(u.searchParams.get("page") || "1"));
    const pageSize = Math.min(100, Math.max(1, Number(u.searchParams.get("page_size") || "24")));

    if (catSlug && !ELIGIBLE_RANK_SLUGS.has(catSlug)) {
      return { page: 1, page_size: pageSize, total: 0, total_pages: 1, items: [] };
    }

    const filtered = allRes.filter((r) => {
      if (Number(r.publication_count || 0) < minPubs) return false;
      if (hasScholar === "true" && !r.google_scholar_url) return false;
      if (hasOrcid === "true" && !r.orcid) return false;
      if (catSlug && r.primary_category_slug !== catSlug) return false;
      if (dept && !String(r.department_name || "").toLowerCase().includes(dept)) return false;
      if (disc) {
        const slugs = Array.isArray(r.discipline_slugs)
          ? r.discipline_slugs.map((s) => String(s).toLowerCase())
          : [String(r.primary_discipline_slug || "").toLowerCase()];
        if (!slugs.includes(disc)) return false;
      }
      if (!q) return true;
      const hay = `${r.full_name} ${r.current_designation || ""} ${r.department_name || ""} ${r.primary_discipline_name || ""} ${r.orcid || ""} ${(r.research_interests || []).join(" ")}`.toLowerCase();
      return q.split(/\s+/).every((t) => hay.includes(t));
    });

    filtered.sort((a, b) => {
      if (sortBy === "name") return String(a.full_name).localeCompare(String(b.full_name));
      return (
        Number(b.publication_count || 0) - Number(a.publication_count || 0) ||
        String(a.full_name).localeCompare(String(b.full_name))
      );
    });

    const total = filtered.length;
    const totalPages = Math.max(1, Math.ceil(total / pageSize));
    const safePage = Math.min(page, totalPages);
    const start = (safePage - 1) * pageSize;
    return {
      page: safePage,
      page_size: pageSize,
      total,
      total_pages: totalPages,
      items: filtered.slice(start, start + pageSize),
    };
  }
  if (p.startsWith("/researchers/")) {
    const slug = decodeURIComponent(p.split("/").pop());
    if (seed.profiles && seed.profiles[slug]) return seed.profiles[slug];
    const found = allRes.find((r) => r.slug === slug);
    if (!found) throw new Error("Qualifying faculty profile not found");
    return { profile: found, appointments: [], qualifications: [], publications: [] };
  }
  if (p === "/institutions") {
    return { total: (seed.institutions || []).length, items: seed.institutions || [] };
  }
  if (p.startsWith("/institutions/")) {
    const slug = decodeURIComponent(p.split("/").pop());
    const inst = (seed.institutions || []).find((i) => i.slug === slug);
    if (!inst) throw new Error("Institution not found");
    const units = (seed.departments || []).filter((d) => d.institution_slug === slug || d.institution_id === inst.id);
    const researchers = allRes.filter((r) => r.institution_slug === slug || r.current_institution_id === inst.id);
    return { institution: inst, organization_units: units, researchers };
  }
  if (p === "/departments") return { total: (seed.departments || []).length, items: seed.departments || [] };
  if (p === "/disciplines") return seed.disciplines;
  if (p === "/categories") return { items: seed.categories || [] };
  throw new Error("Route not found");
}

async function api(path, opts = {}) {
  try {
    const res = await fetch(`/api/v1${path}`, opts);
    const ct = res.headers.get("content-type") || "";
    if (res.ok && ct.includes("application/json")) {
      return await res.json();
    }
  } catch (_e) {
    // Fallback to static seed_data.json (e.g., on GitHub Pages)
  }
  return fallbackStaticApi(path, opts);
}

function renderNav() {
  const nav = document.getElementById("primary-nav");
  const activeTab =
    currentView === "profile"
      ? "researchers"
      : currentView === "institution-detail"
      ? "institutions"
      : currentView;
  nav.innerHTML = NAV_ROUTES.map(
    (r) =>
      `<button type="button" id="nav-tab-${r.id}" class="nav-btn ${activeTab === r.id ? "active" : ""}" onclick="navigate('${r.id}')">${esc(r.label)}</button>`
  ).join("");
}

async function navigate(view, params = {}) {
  currentView = view;
  searchState = { ...searchState, ...params };
  renderNav();
  const root = document.getElementById("app");
  root.innerHTML = `<div class="card" style="font-size:0.9rem;color:var(--text-muted);">Loading directory...</div>`;

  try {
    if (view === "home") await renderHome(root);
    else if (view === "researchers") await renderResearchers(root);
    else if (view === "profile") await renderProfile(root, params.slug);
    else if (view === "institutions") await renderInstitutions(root);
    else if (view === "institution-detail") await renderInstitutionDetail(root, params.slug);
    else if (view === "fields") await renderFields(root);
    else await renderHome(root);
  } catch (err) {
    root.innerHTML = `<div class="card">Error loading view: ${esc(err.message)}</div>`;
  }
}

function buildFieldChartHtml(stats) {
  const totalRes = Number(stats.database_counts?.published_researchers || 0);
  const rawList =
    chartState.fieldMode === "all"
      ? stats.by_discipline || []
      : stats.by_primary_discipline || [];

  const list = [...rawList].sort((a, b) => {
    if (chartState.fieldSort === "publications") {
      return (
        Number(b.publication_count || 0) - Number(a.publication_count || 0) ||
        Number(b.researcher_count || 0) - Number(a.researcher_count || 0)
      );
    }
    return (
      Number(b.researcher_count || 0) - Number(a.researcher_count || 0) ||
      Number(b.publication_count || 0) - Number(a.publication_count || 0)
    );
  });

  const maxMetric = Math.max(
    1,
    ...list.map((d) =>
      chartState.fieldSort === "publications"
        ? Number(d.publication_count || 0)
        : Number(d.researcher_count || 0)
    )
  );

  const selected =
    list.find((d) => d.slug === chartState.selectedFieldSlug) || list[0] || null;

  const readoutHtml = selected
    ? `
    <div id="field-readout" style="margin-top:1rem;padding:0.75rem 1rem;border-radius:0.5rem;background:var(--bg-subtle);border:1px solid var(--border-subtle);" class="utility-inner">
      <div style="display:flex;flex-wrap:wrap;gap:0.4rem 1.1rem;align-items:baseline;">
        <strong class="serif" style="font-size:1.05rem;">${esc(selected.name)}</strong>
        <span class="mono" style="font-size:0.82rem;font-weight:600;color:var(--accent-primary);">
          ${selected.researcher_count} qualifying faculty (${totalRes > 0 ? Math.round((selected.researcher_count / totalRes) * 100) : 0}% of cohort)
        </span>
        <span class="mono" style="font-size:0.78rem;color:var(--text-secondary);">
          ${Number(selected.publication_count || 0).toLocaleString()} indexed publications · ${(selected.publication_count / Math.max(1, selected.researcher_count)).toFixed(1)} avg/faculty
        </span>
      </div>
      <button type="button" class="btn-secondary" style="padding:0.3rem 0.7rem;font-size:0.76rem;" onclick="filterByField('${esc(selected.slug)}')">
        View ${esc(selected.name)} Faculty →
      </button>
    </div>`
    : "";

  const barsHtml = list
    .map((f) => {
      const val =
        chartState.fieldSort === "publications"
          ? Number(f.publication_count || 0)
          : Number(f.researcher_count || 0);
      const pct = Math.max(5, Math.round((val / maxMetric) * 100));
      const isSel = selected && selected.slug === f.slug;
      return `
      <button type="button" class="field-bar-row ${isSel ? "is-selected" : ""}"
        onmouseenter="previewField('${esc(f.slug)}')"
        onclick="filterByField('${esc(f.slug)}')">
        <div class="utility-inner" style="margin-bottom:0.32rem;gap:0.4rem;">
          <span style="font-size:0.84rem;font-weight:500;">${esc(f.name)}</span>
          <span class="mono" style="font-size:0.75rem;color:var(--text-muted);">
            <strong style="color:var(--text-primary);">${f.researcher_count}</strong> researchers · ${Number(f.publication_count || 0).toLocaleString()} pubs
          </span>
        </div>
        <div class="bar-track">
          <div class="bar-fill" style="width:${pct}%;background:${isSel ? "var(--accent-primary)" : "var(--accent-secondary)"};"></div>
        </div>
      </button>`;
    })
    .join("");

  return `
    <div class="utility-inner" style="padding-bottom:0.9rem;border-bottom:1px solid var(--border-subtle);">
      <div>
        <div style="font-size:0.72rem;font-weight:700;text-transform:uppercase;letter-spacing:0.07em;color:var(--accent-primary);">
          Research Field Distribution
        </div>
        <h2 style="font-size:1.45rem;margin-top:0.15rem;">Qualifying DU Researchers by Research Field</h2>
        <p style="font-size:0.82rem;color:var(--text-secondary);margin-top:0.15rem;">
          Hover over any Research Field to inspect publication metrics, or click a bar to filter Researchers / Academicians.
        </p>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:0.5rem;">
        <div class="segmented-toggle" role="group" aria-label="Field counting mode">
          <button type="button" class="seg-btn ${chartState.fieldMode === "all" ? "active" : ""}" onclick="setFieldMode('all')">All Field Memberships</button>
          <button type="button" class="seg-btn ${chartState.fieldMode === "primary" ? "active" : ""}" onclick="setFieldMode('primary')">Primary Field Only</button>
        </div>
        <div class="segmented-toggle" role="group" aria-label="Sort metric">
          <button type="button" class="seg-btn ${chartState.fieldSort === "researchers" ? "active" : ""}" onclick="setFieldSort('researchers')">Sort: Researchers</button>
          <button type="button" class="seg-btn ${chartState.fieldSort === "publications" ? "active" : ""}" onclick="setFieldSort('publications')">Sort: Publications</button>
        </div>
      </div>
    </div>
    ${readoutHtml}
    <div class="field-bars-grid" style="margin-top:1rem;">
      ${barsHtml}
    </div>
  `;
}

let latestHomeStats = null;

window.setFieldMode = function (mode) {
  chartState.fieldMode = mode;
  chartState.selectedFieldSlug = "";
  const container = document.getElementById("home-field-chart-card");
  if (container && latestHomeStats) {
    container.innerHTML = buildFieldChartHtml(latestHomeStats);
  }
};

window.setFieldSort = function (sortKey) {
  chartState.fieldSort = sortKey;
  const container = document.getElementById("home-field-chart-card");
  if (container && latestHomeStats) {
    container.innerHTML = buildFieldChartHtml(latestHomeStats);
  }
};

window.previewField = function (slug) {
  if (chartState.selectedFieldSlug === slug) return;
  chartState.selectedFieldSlug = slug;
  const container = document.getElementById("home-field-chart-card");
  if (container && latestHomeStats) {
    container.innerHTML = buildFieldChartHtml(latestHomeStats);
  }
};

window.filterByField = function (slug) {
  navigate("researchers", {
    q: "",
    discipline: slug,
    category_slug: "",
    department: "",
    has_google_scholar: "",
    has_orcid: "",
    min_publications: "10",
    page: 1,
  });
};

window.filterByRank = function (catSlug) {
  navigate("researchers", {
    q: "",
    discipline: "",
    category_slug: catSlug,
    department: "",
    has_google_scholar: "",
    has_orcid: "",
    min_publications: "10",
    page: 1,
  });
};

window.filterByMinPubs = function (minP) {
  navigate("researchers", {
    q: "",
    discipline: "",
    category_slug: "",
    department: "",
    has_google_scholar: "",
    has_orcid: "",
    min_publications: String(minP),
    page: 1,
  });
};

window.filterByDept = function (dept) {
  navigate("researchers", {
    q: "",
    discipline: "",
    category_slug: "",
    department: dept,
    has_google_scholar: "",
    has_orcid: "",
    min_publications: "10",
    page: 1,
  });
};

function buildRankDonutHtml(stats) {
  const ranks = stats.by_designation || [];
  const total = Math.max(
    1,
    ranks.reduce((s, r) => s + Number(r.researcher_count || 0), 0)
  );
  const radius = 52;
  const circ = 2 * Math.PI * radius;
  let cum = 0;

  const circles = ranks
    .map((r) => {
      const cnt = Number(r.researcher_count || 0);
      const frac = cnt / total;
      const dash = (frac * circ).toFixed(2);
      const offset = (-cum * circ).toFixed(2);
      cum += frac;
      const color = RANK_COLORS[r.slug] || "var(--accent-primary)";
      return `<circle cx="68" cy="68" r="${radius}" fill="none" stroke="${color}" stroke-width="17" stroke-dasharray="${dash} ${circ.toFixed(2)}" stroke-dashoffset="${offset}" />`;
    })
    .join("");

  const legend = ranks
    .map((r) => {
      const cnt = Number(r.researcher_count || 0);
      const pct = ((cnt / total) * 100).toFixed(1);
      const color = RANK_COLORS[r.slug] || "var(--accent-primary)";
      return `
      <button type="button" class="field-bar-row" style="border:1px solid var(--border-subtle);margin-bottom:0.45rem;" onclick="filterByRank('${esc(r.slug)}')">
        <div class="utility-inner" style="font-size:0.8rem;font-weight:600;">
          <span style="display:inline-flex;align-items:center;gap:0.45rem;">
            <span style="width:0.65rem;height:0.65rem;border-radius:2px;background:${color};display:inline-block;"></span>
            ${esc(r.name)}
          </span>
          <span class="mono">${cnt} (${pct}%)</span>
        </div>
        <div class="utility-inner mono" style="font-size:0.71rem;color:var(--text-muted);margin-top:0.2rem;">
          <span>${Number(r.publication_sum || 0).toLocaleString()} total pubs</span>
          <span>${r.avg_publications} avg/faculty</span>
        </div>
      </button>`;
    })
    .join("");

  return `
    <div>
      <div style="font-size:0.72rem;font-weight:700;text-transform:uppercase;letter-spacing:0.07em;color:var(--accent-primary);">Academic Rank Structure</div>
      <h3 style="font-size:1.15rem;margin-top:0.15rem;">Faculty by Seniority (Asst. Prof+)</h3>
      <p style="font-size:0.76rem;color:var(--text-secondary);margin-top:0.15rem;">Assistant Professor, Associate Professor &amp; Professor only (0 Lecturers).</p>
      <div style="display:flex;flex-wrap:wrap;align-items:center;gap:1.1rem;margin-top:1rem;">
        <div style="position:relative;width:136px;height:136px;flex-shrink:0;margin:0 auto;">
          <svg viewBox="0 0 136 136" style="width:100%;height:100%;transform:rotate(-90deg);">
            <circle cx="68" cy="68" r="${radius}" fill="none" stroke="var(--bg-subtle)" stroke-width="17" />
            ${circles}
          </svg>
          <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;">
            <span class="serif mono" style="font-size:1.45rem;font-weight:700;line-height:1;">${total}</span>
            <span style="font-size:0.68rem;color:var(--text-muted);margin-top:0.2rem;">DU Faculty</span>
          </div>
        </div>
        <div style="flex:1;min-width:190px;">
          ${legend}
        </div>
      </div>
    </div>
    <div style="margin-top:0.75rem;padding-top:0.65rem;border-top:1px solid var(--border-subtle);font-size:0.71rem;color:var(--text-muted);" class="utility-inner">
      <span>Lecturers Indexed: 0</span>
      <span>Click any rank to filter</span>
    </div>
  `;
}

function buildPubHistogramHtml(stats) {
  const brackets = stats.by_publication_bracket || [];
  const maxCnt = Math.max(1, ...brackets.map((b) => Number(b.researcher_count || 0)));

  const cols = brackets
    .map((b) => {
      const cnt = Number(b.researcher_count || 0);
      const hPct = Math.max(12, Math.round((cnt / maxCnt) * 100));
      const minP = BRACKET_MIN[b.bracket] || "10";
      const label = String(b.bracket).replace(" publications", "");
      return `
      <button type="button" class="hist-col" onclick="filterByMinPubs('${minP}')" title="${esc(b.bracket)}: ${cnt} faculty">
        <span class="mono" style="font-size:0.78rem;font-weight:700;margin-bottom:0.3rem;">${cnt}</span>
        <div class="hist-bar" style="height:${hPct}%;"></div>
        <span class="mono" style="font-size:0.68rem;color:var(--text-secondary);margin-top:0.45rem;text-align:center;">${esc(label)}</span>
      </button>`;
    })
    .join("");

  return `
    <div>
      <div style="font-size:0.72rem;font-weight:700;text-transform:uppercase;letter-spacing:0.07em;color:var(--accent-primary);">Publication Volume</div>
      <h3 style="font-size:1.15rem;margin-top:0.15rem;">Output Brackets (&ge;10 Pubs)</h3>
      <p style="font-size:0.76rem;color:var(--text-secondary);margin-top:0.15rem;">Minimum 10 scholarly publications enforced across all faculty.</p>
      <div class="histogram-wrap">
        ${cols}
      </div>
    </div>
    <div style="margin-top:0.75rem;padding-top:0.65rem;border-top:1px solid var(--border-subtle);font-size:0.71rem;color:var(--text-muted);">
      Click a bracket column to filter by minimum publications.
    </div>
  `;
}

function buildDeptChartHtml(stats) {
  const depts = (stats.by_department || []).slice(0, 7);
  const maxCnt = Math.max(1, ...depts.map((d) => Number(d.researcher_count || 0)));

  const rows = depts
    .map((d) => {
      const pct = Math.max(12, Math.round((Number(d.researcher_count || 0) / maxCnt) * 100));
      return `
      <button type="button" class="field-bar-row" style="padding:0.32rem 0.45rem;" onclick="filterByDept('${esc(d.department_name)}')">
        <div class="utility-inner" style="font-size:0.77rem;margin-bottom:0.2rem;gap:0.4rem;">
          <span style="font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:215px;">${esc(d.department_name)}</span>
          <span class="mono" style="font-size:0.71rem;color:var(--text-secondary);"><strong>${d.researcher_count}</strong> · ${d.publication_sum} pubs</span>
        </div>
        <div class="bar-track" style="height:0.38rem;">
          <div class="bar-fill" style="width:${pct}%;background:var(--accent-secondary);"></div>
        </div>
      </button>`;
    })
    .join("");

  return `
    <div>
      <div style="font-size:0.72rem;font-weight:700;text-transform:uppercase;letter-spacing:0.07em;color:var(--accent-primary);">Departmental Concentration</div>
      <h3 style="font-size:1.15rem;margin-top:0.15rem;">Leading DU Departments</h3>
      <p style="font-size:0.76rem;color:var(--text-secondary);margin-top:0.15rem;">Ranked by qualifying faculty count at University of Dhaka.</p>
      <div style="margin-top:0.7rem;">
        ${rows}
      </div>
    </div>
    <div style="margin-top:0.75rem;padding-top:0.65rem;border-top:1px solid var(--border-subtle);font-size:0.71rem;color:var(--text-muted);" class="utility-inner">
      <span>University of Dhaka (ROR: 05wv2vq37)</span>
      <button type="button" style="background:none;border:none;color:var(--accent-primary);font-weight:600;cursor:pointer;font-size:0.72rem;" onclick="navigate('institutions')">View Institution →</button>
    </div>
  `;
}

async function renderHome(root) {
  const [stats, insts] = await Promise.all([
    api("/statistics"),
    api("/institutions?page_size=6"),
  ]);
  latestHomeStats = stats;
  const c = stats.database_counts || {};

  root.innerHTML = `
    <section class="card" style="padding:1.85rem;margin-bottom:1.5rem;">
      <div style="font-size:0.74rem;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:var(--accent-primary);margin-bottom:0.35rem;">
        University of Dhaka Initial Launch · Extensible Academic Platform
      </div>
      <h1 style="font-size:2.05rem;max-width:48rem;">Bangladesh Research Directory &amp; Faculty Analytics</h1>
      <p style="margin-top:0.65rem;color:var(--text-secondary);max-width:46rem;font-size:0.94rem;">
        Official <strong>University of Dhaka (DU)</strong> faculty profiles with <strong>Name, Designation, Google Scholar, ORCID iD, and Research Area</strong>
        for all academicians holding the rank of <strong>Assistant Professor+</strong> with <strong>&ge;10 publications</strong>.
      </p>

      <form id="home-search-form" style="margin-top:1.15rem;display:flex;gap:0.6rem;max-width:42rem;flex-wrap:wrap;">
        <input id="home-q" class="input" style="flex:1;min-width:240px;" placeholder="Search DU faculty by name, research area, department, or ORCID iD..." />
        <button type="submit" class="btn-primary">Search Academicians →</button>
      </form>

      <div class="grid-4" style="margin-top:1.4rem;">
        <div class="card card-interactive" onclick="navigate('researchers',{q:'',discipline:'',category_slug:'',department:'',has_google_scholar:'',has_orcid:'',min_publications:'10',page:1})">
          <div style="font-size:0.74rem;color:var(--text-muted);">Qualifying DU Faculty</div>
          <div class="serif mono" style="font-size:1.85rem;font-weight:700;">${c.published_researchers ?? 0}</div>
          <div style="font-size:0.72rem;color:var(--text-muted);">${c.with_google_scholar ?? 0} Scholar · ${c.with_orcid ?? 0} ORCID</div>
        </div>
        <div class="card card-interactive" onclick="navigate('fields')">
          <div style="font-size:0.74rem;color:var(--text-muted);">Active Research Fields</div>
          <div class="serif mono" style="font-size:1.85rem;font-weight:700;">${c.active_research_fields ?? 0}</div>
          <div style="font-size:0.72rem;color:var(--text-muted);">Top-level scientific disciplines</div>
        </div>
        <div class="card">
          <div style="font-size:0.74rem;color:var(--text-muted);">Scholarly Publications</div>
          <div class="serif mono" style="font-size:1.85rem;font-weight:700;">${Number(c.publications_indexed ?? 0).toLocaleString()}</div>
          <div style="font-size:0.72rem;color:var(--text-muted);">Avg ${c.avg_publications_per_faculty ?? 0} pubs per faculty</div>
        </div>
        <div class="card card-interactive" onclick="navigate('institutions')">
          <div style="font-size:0.74rem;color:var(--text-muted);">DU Departments</div>
          <div class="serif mono" style="font-size:1.85rem;font-weight:700;">${c.departments_and_units ?? 0}</div>
          <div style="font-size:0.72rem;color:var(--text-muted);">${c.institutions_registered ?? 1} active institution (DU)</div>
        </div>
      </div>
    </section>

    <section id="home-field-chart-card" class="card" style="padding:1.5rem;margin-bottom:1.25rem;">
      ${buildFieldChartHtml(stats)}
    </section>

    <section class="analytics-triad" style="margin-bottom:2rem;">
      <div class="card" style="display:flex;flex-direction:column;justify-content:space-between;">
        ${buildRankDonutHtml(stats)}
      </div>
      <div class="card" style="display:flex;flex-direction:column;justify-content:space-between;">
        ${buildPubHistogramHtml(stats)}
      </div>
      <div class="card" style="display:flex;flex-direction:column;justify-content:space-between;">
        ${buildDeptChartHtml(stats)}
      </div>
    </section>

    <section style="margin-bottom:2rem;">
      <div class="utility-inner" style="margin-bottom:0.9rem;">
        <div>
          <h2 style="font-size:1.4rem;">Featured University of Dhaka Academicians</h2>
          <p style="font-size:0.82rem;color:var(--text-secondary);">Profiles displaying Name, Designation, Google Scholar, ORCID iD, and Research Area.</p>
        </div>
        <button type="button" class="btn-secondary" onclick="navigate('researchers',{q:'',discipline:'',category_slug:'',department:'',has_google_scholar:'',has_orcid:'',min_publications:'10',page:1})">
          All ${c.published_researchers ?? ""} Researchers / Academicians →
        </button>
      </div>
      <div class="grid-3">
        ${(stats.recently_verified_profiles || []).map(renderResearcherCard).join("")}
      </div>
    </section>

    <section>
      <div class="utility-inner" style="margin-bottom:0.9rem;">
        <div>
          <h2 style="font-size:1.4rem;">Active Institutional Scope</h2>
          <p style="font-size:0.82rem;color:var(--text-secondary);">Initial launch covers the University of Dhaka (DU), with an extensible schema ready for future university onboarding.</p>
        </div>
        <button type="button" class="btn-secondary" onclick="navigate('institutions')">Explore Institutions Tab →</button>
      </div>
      <div class="grid-2">
        ${(insts.items || [])
          .map(
            (i) => `
          <article class="card card-interactive" onclick="navigate('institution-detail',{slug:'${esc(i.slug)}'})">
            <span class="tag">${esc(CATEGORY_LABELS[i.category] || i.category)}</span>
            <h3 style="margin-top:0.5rem;font-size:1.15rem;">${esc(i.short_name ? i.short_name + " — " + i.official_name : i.official_name)}</h3>
            <div style="font-size:0.82rem;color:var(--text-muted);margin-top:0.25rem;">${esc(i.city || "Dhaka")} · ROR: ${esc(i.ror_id || "")}</div>
            <div style="margin-top:0.75rem;padding-top:0.6rem;border-top:1px solid var(--border-subtle);font-size:0.78rem;color:var(--text-secondary);" class="utility-inner mono">
              <span><strong>${i.researcher_count ?? 0}</strong> qualifying faculty</span>
              <span><strong>${i.unit_count ?? 0}</strong> departments →</span>
            </div>
          </article>`
          )
          .join("")}
      </div>
    </section>
  `;

  document.getElementById("home-search-form").onsubmit = (e) => {
    e.preventDefault();
    navigate("researchers", {
      q: document.getElementById("home-q").value,
      discipline: "",
      category_slug: "",
      department: "",
      has_google_scholar: "",
      has_orcid: "",
      min_publications: "10",
      page: 1,
    });
  };
}

async function renderResearchers(root) {
  const qp = new URLSearchParams();
  if (searchState.q) qp.set("q", searchState.q);
  if (searchState.discipline) qp.set("discipline", searchState.discipline);
  if (searchState.category_slug) qp.set("category_slug", searchState.category_slug);
  if (searchState.department) qp.set("department", searchState.department);
  if (searchState.has_google_scholar) qp.set("has_google_scholar", searchState.has_google_scholar);
  if (searchState.has_orcid) qp.set("has_orcid", searchState.has_orcid);
  if (searchState.min_publications) qp.set("min_publications", searchState.min_publications);
  if (searchState.sort_by) qp.set("sort_by", searchState.sort_by);
  qp.set("page", String(searchState.page || 1));
  qp.set("page_size", "24");

  const [data, discs, cats, depts] = await Promise.all([
    api(`/researchers?${qp.toString()}`),
    api("/disciplines"),
    api("/categories"),
    api("/departments"),
  ]);

  const activeDiscs = (discs.flat || []).filter(
    (d) => Number(d.total_researchers_with_sub ?? d.researcher_count ?? 0) > 0
  );

  root.innerHTML = `
    <div style="margin-bottom:1.1rem;">
      <div style="font-size:0.72rem;font-weight:700;text-transform:uppercase;letter-spacing:0.07em;color:var(--accent-primary);">
        Strict Inclusion Filter Active: University of Dhaka · Rank &ge; Assistant Professor · &ge;10 Publications
      </div>
      <h1 style="font-size:1.95rem;margin-top:0.15rem;">Researchers / Academicians (${data.total})</h1>
      <p style="color:var(--text-secondary);font-size:0.88rem;margin-top:0.2rem;">
        Official University of Dhaka researcher profiles with Name, Designation, Google Scholar, ORCID iD, and Research Area.
      </p>
    </div>

    <form id="res-filter-form" class="card" style="margin-bottom:1.4rem;display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:0.7rem;">
      <input id="res-q" class="input" value="${esc(searchState.q)}" placeholder="Name, research area, ORCID..." />
      <select id="res-disc" class="select">
        <option value="">All Research Fields</option>
        ${activeDiscs
          .map(
            (d) =>
              `<option value="${esc(d.slug)}" ${searchState.discipline === d.slug ? "selected" : ""}>${d.level > 1 ? "↳ " : ""}${esc(d.name)} (${d.total_researchers_with_sub ?? d.researcher_count})</option>`
          )
          .join("")}
      </select>
      <select id="res-rank" class="select">
        <option value="">All Ranks (Asst. Prof+)</option>
        ${(cats.items || [])
          .map(
            (c) =>
              `<option value="${esc(c.slug)}" ${searchState.category_slug === c.slug ? "selected" : ""}>${esc(c.slug === "professor-emeritus" ? "Professor" : c.name)} (${c.researcher_count ?? 0})</option>`
          )
          .join("")}
      </select>
      <select id="res-dept" class="select">
        <option value="">All DU Departments (${(depts.items || []).length})</option>
        ${(depts.items || [])
          .map(
            (u) =>
              `<option value="${esc(u.name)}" ${searchState.department === u.name ? "selected" : ""}>${esc(u.name)} (${u.researcher_count ?? 0})</option>`
          )
          .join("")}
      </select>
      <select id="res-scholar" class="select">
        <option value="" ${!searchState.has_google_scholar ? "selected" : ""}>Google Scholar: Any</option>
        <option value="true" ${searchState.has_google_scholar === "true" ? "selected" : ""}>Has Google Scholar</option>
      </select>
      <select id="res-orcid" class="select">
        <option value="" ${!searchState.has_orcid ? "selected" : ""}>ORCID iD: Any</option>
        <option value="true" ${searchState.has_orcid === "true" ? "selected" : ""}>Has ORCID iD</option>
      </select>
      <select id="res-minpubs" class="select">
        <option value="10" ${searchState.min_publications === "10" ? "selected" : ""}>Min 10 Publications</option>
        <option value="20" ${searchState.min_publications === "20" ? "selected" : ""}>Min 20 Publications</option>
        <option value="35" ${searchState.min_publications === "35" ? "selected" : ""}>Min 35 Publications</option>
        <option value="50" ${searchState.min_publications === "50" ? "selected" : ""}>50+ Publications</option>
      </select>
      <div style="display:flex;gap:0.5rem;">
        <button type="submit" class="btn-primary" style="flex:1;">Filter</button>
        <button type="button" id="res-reset" class="btn-secondary">Reset</button>
      </div>
    </form>

    <div class="grid-3">
      ${
        (data.items || []).length === 0
          ? `<div class="card">No qualifying University of Dhaka faculty matched this filter combination.</div>`
          : data.items.map(renderResearcherCard).join("")
      }
    </div>

    ${
      data.total_pages > 1
        ? `
      <div style="margin-top:1.75rem;padding-top:1rem;border-top:1px solid var(--border-subtle);" class="utility-inner">
        <button type="button" class="btn-secondary" ${data.page <= 1 ? "disabled style='opacity:0.45;cursor:default;'" : `onclick="navigate('researchers',{page:${data.page - 1}})"`}>← Previous</button>
        <span class="mono" style="font-size:0.78rem;color:var(--text-muted);">Page ${data.page} of ${data.total_pages} (${data.total} qualifying faculty)</span>
        <button type="button" class="btn-secondary" ${data.page >= data.total_pages ? "disabled style='opacity:0.45;cursor:default;'" : `onclick="navigate('researchers',{page:${data.page + 1}})"`}>Next →</button>
      </div>`
        : ""
    }
  `;

  document.getElementById("res-filter-form").onsubmit = (e) => {
    e.preventDefault();
    navigate("researchers", {
      q: document.getElementById("res-q").value,
      discipline: document.getElementById("res-disc").value,
      category_slug: document.getElementById("res-rank").value,
      department: document.getElementById("res-dept").value,
      has_google_scholar: document.getElementById("res-scholar").value,
      has_orcid: document.getElementById("res-orcid").value,
      min_publications: document.getElementById("res-minpubs").value,
      page: 1,
    });
  };
  document.getElementById("res-reset").onclick = () =>
    navigate("researchers", {
      q: "",
      discipline: "",
      category_slug: "",
      department: "",
      has_google_scholar: "",
      has_orcid: "",
      min_publications: "10",
      page: 1,
    });
}

async function renderProfile(root, slug) {
  const data = await api(`/researchers/${encodeURIComponent(slug)}`);
  const p = data.profile;
  root.innerHTML = `
    <button type="button" class="btn-secondary" style="margin-bottom:1rem;" onclick="navigate('researchers')">← Back to Researchers / Academicians</button>
    <section class="card" style="padding:1.75rem;margin-bottom:1.5rem;">
      <div style="display:flex;gap:0.5rem;flex-wrap:wrap;margin-bottom:0.6rem;">
        ${renderBadge(p.verification_status)}
        <span class="tag">${esc(p.current_designation || "Faculty Member")}</span>
        <span class="tag mono">${p.publication_count ?? 0} Publications</span>
      </div>
      <h1 style="font-size:2rem;">${esc(p.full_name)}</h1>
      <div style="margin-top:0.35rem;color:var(--text-secondary);font-size:0.95rem;">
        ${esc(p.department_name ? p.department_name + " · " : "")}<strong>${esc(p.institution_name || "University of Dhaka")}</strong>
      </div>

      <!-- Core Requested Fields: Google Scholar, ORCID iD, Research Area -->
      <div class="grid-3" style="margin-top:1.25rem;padding-top:1rem;border-top:1px solid var(--border-subtle);">
        <div>
          <div style="font-size:0.7rem;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;color:var(--text-muted);margin-bottom:0.3rem;">Google Scholar</div>
          ${
            p.google_scholar_url
              ? `<a href="${esc(p.google_scholar_url)}" target="_blank" rel="noreferrer" style="color:var(--accent-primary);font-weight:600;font-size:0.88rem;">Open Google Scholar Profile ↗</a>`
              : `<span style="color:var(--text-muted);font-size:0.85rem;">Not listed on DU directory</span>`
          }
        </div>
        <div>
          <div style="font-size:0.7rem;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;color:var(--text-muted);margin-bottom:0.3rem;">ORCID iD</div>
          ${
            p.orcid
              ? `<a href="https://orcid.org/${esc(p.orcid)}" target="_blank" rel="noreferrer" class="mono" style="color:var(--accent-primary);font-weight:600;font-size:0.88rem;">${esc(p.orcid)} ↗</a>`
              : `<span style="color:var(--text-muted);font-size:0.85rem;">Not listed on DU directory</span>`
          }
        </div>
        <div>
          <div style="font-size:0.7rem;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;color:var(--text-muted);margin-bottom:0.3rem;">Research Area</div>
          <div style="display:flex;gap:0.35rem;flex-wrap:wrap;">
            ${p.primary_discipline_name ? `<span class="tag" style="background:var(--accent-soft);color:var(--accent-soft-fg);font-weight:600;">${esc(p.primary_discipline_name)}</span>` : ""}
            ${(p.research_interests || []).map((a) => `<span class="tag">${esc(a)}</span>`).join("")}
          </div>
        </div>
      </div>

      ${p.biography ? `<p style="margin-top:1rem;padding-top:0.85rem;border-top:1px solid var(--border-subtle);font-size:0.88rem;color:var(--text-secondary);">${esc(p.biography)}</p>` : ""}

      <div style="margin-top:1rem;padding-top:0.85rem;border-top:1px solid var(--border-subtle);display:flex;gap:1.25rem;flex-wrap:wrap;font-size:0.8rem;" class="mono">
        ${p.institutional_profile_url ? `<a href="${esc(p.institutional_profile_url)}" target="_blank" rel="noreferrer" style="color:var(--accent-primary);">Official DU Webpage ↗</a>` : ""}
        ${p.public_institutional_email ? `<span>Official Email: ${esc(p.public_institutional_email)}</span>` : ""}
      </div>
    </section>

    <div class="grid-2">
      <section class="card">
        <h2 style="font-size:1.2rem;margin-bottom:0.75rem;">Academic Appointments</h2>
        ${(data.appointments || [])
          .map(
            (a) => `
          <div style="padding:0.6rem 0;border-bottom:1px solid var(--border-subtle);font-size:0.85rem;">
            <strong>${esc(a.designation)}</strong> ${a.is_current ? `<span class="badge badge-verified">Current</span>` : ""}
            <div style="color:var(--text-secondary);">${esc(a.unit_name ? a.unit_name + " · " : "")}${esc(a.institution_name)}</div>
          </div>`
          )
          .join("")}
      </section>

      <section class="card">
        <h2 style="font-size:1.2rem;margin-bottom:0.75rem;">Academic Qualifications</h2>
        ${
          (data.qualifications || []).length === 0
            ? `<div style="font-size:0.85rem;color:var(--text-muted);">See official University of Dhaka faculty webpage for degree details.</div>`
            : data.qualifications
                .map(
                  (q) => `
          <div style="padding:0.6rem 0;border-bottom:1px solid var(--border-subtle);font-size:0.85rem;">
            <strong>${esc(q.degree_title)}</strong> ${q.subject ? `— ${esc(q.subject)}` : ""}
            <div style="color:var(--text-secondary);">${esc(q.awarding_institution)} ${q.graduation_year ? `(${q.graduation_year})` : ""}</div>
          </div>`
                )
                .join("")
        }
      </section>
    </div>

    ${
      (data.publications || []).length > 0
        ? `
      <section class="card" style="margin-top:1.5rem;">
        <h2 style="font-size:1.25rem;margin-bottom:0.85rem;">Selected Listed Publications (${(data.publications || []).length} shown of ${p.publication_count ?? 0})</h2>
        ${data.publications
          .map(
            (pub) => `
          <article style="padding:0.7rem 0;border-bottom:1px solid var(--border-subtle);">
            <div class="mono" style="font-size:0.75rem;color:var(--text-muted);">${pub.publication_year || ""} ${pub.publication_type ? "· " + esc(pub.publication_type) : ""}</div>
            <div class="serif" style="font-weight:700;font-size:0.96rem;margin-top:0.12rem;">
              ${pub.landing_page_url ? `<a href="${esc(pub.landing_page_url)}" target="_blank" rel="noreferrer" style="color:inherit;">${esc(pub.title)} ↗</a>` : esc(pub.title)}
            </div>
          </article>`
          )
          .join("")}
      </section>`
        : ""
    }
  `;
}

async function renderInstitutions(root) {
  const [data, depts] = await Promise.all([
    api("/institutions?page_size=24"),
    api("/departments"),
  ]);

  root.innerHTML = `
    <div style="margin-bottom:1.25rem;">
      <div style="font-size:0.72rem;font-weight:700;text-transform:uppercase;letter-spacing:0.07em;color:var(--accent-primary);">
        Initial Institutional Scope &amp; Extensible Registry
      </div>
      <h1 style="font-size:1.95rem;margin-top:0.15rem;">Institutions</h1>
      <p style="color:var(--text-secondary);font-size:0.88rem;max-width:52rem;margin-top:0.2rem;">
        For the initial launch, the directory indexes qualifying faculty exclusively from the <strong>University of Dhaka (DU)</strong>
        (Assistant Professor or higher with &ge;10 publications). The underlying ROR-verified database schema remains extensible so additional universities can be enabled seamlessly.
      </p>
    </div>

    <div class="grid-2" style="margin-bottom:2rem;">
      ${(data.items || [])
        .map(
          (i) => `
        <article class="card card-interactive" onclick="navigate('institution-detail',{slug:'${esc(i.slug)}'})">
          <div class="utility-inner" style="margin-bottom:0.4rem;">
            <span class="tag">${esc(CATEGORY_LABELS[i.category] || i.category)}</span>
            ${renderBadge("verified")}
          </div>
          <h2 style="font-size:1.35rem;">${esc(i.short_name ? i.short_name + " — " + i.official_name : i.official_name)}</h2>
          <div style="font-size:0.83rem;color:var(--text-muted);margin-top:0.25rem;">${esc(i.city || "Dhaka")}, ${esc(i.division || "Dhaka")} Division · ROR: ${esc(i.ror_id || "")}</div>
          <div style="margin-top:0.9rem;padding-top:0.7rem;border-top:1px solid var(--border-subtle);font-size:0.82rem;color:var(--text-secondary);" class="utility-inner mono">
            <span><strong>${i.researcher_count ?? 0}</strong> qualifying faculty</span>
            <span><strong>${i.unit_count ?? 0}</strong> active departments →</span>
          </div>
        </article>`
        )
        .join("")}

      <div class="card" style="background:var(--bg-subtle);display:flex;flex-direction:column;justify-content:space-between;">
        <div>
          <div style="font-size:0.72rem;font-weight:700;text-transform:uppercase;letter-spacing:0.07em;color:var(--accent-primary);">
            Multi-University Extensibility
          </div>
          <h2 style="font-size:1.25rem;margin-top:0.35rem;">Ready for Phase-2 University Onboarding</h2>
          <p style="font-size:0.85rem;color:var(--text-secondary);margin-top:0.45rem;">
            295 additional ROR-verified Bangladeshi institutions are staged in the registry schema and can be promoted to active visibility while enforcing the identical Assistant Professor+ and &ge;10 publication inclusion criteria.
          </p>
        </div>
        <div style="margin-top:1rem;padding-top:0.7rem;border-top:1px solid var(--border-subtle);font-size:0.76rem;color:var(--text-muted);" class="utility-inner">
          <span>Active Institutions: ${data.total}</span>
          <button type="button" style="background:none;border:none;color:var(--accent-primary);font-weight:600;cursor:pointer;" onclick="navigate('researchers',{q:'',discipline:'',category_slug:'',department:'',has_google_scholar:'',has_orcid:'',min_publications:'10',page:1})">Browse Qualifying DU Faculty →</button>
        </div>
      </div>
    </div>

    <section>
      <h2 style="font-size:1.35rem;margin-bottom:0.85rem;">Indexed University of Dhaka Departments (${(depts.items || []).length})</h2>
      <div class="grid-3">
        ${(depts.items || [])
          .map(
            (u) => `
          <div class="card card-interactive utility-inner" style="padding:0.9rem 1.05rem;" onclick="filterByDept('${esc(u.name)}')">
            <div style="min-width:0;flex:1;">
              <div style="font-weight:600;font-size:0.86rem;">${esc(u.name)}</div>
              ${u.discipline_name ? `<div style="font-size:0.74rem;color:var(--text-muted);">${esc(u.discipline_name)}</div>` : ""}
            </div>
            <span class="tag mono">${u.researcher_count ?? 0} faculty</span>
          </div>`
          )
          .join("")}
      </div>
    </section>
  `;
}

async function renderInstitutionDetail(root, slug) {
  const data = await api(`/institutions/${encodeURIComponent(slug)}`);
  const i = data.institution;
  root.innerHTML = `
    <button type="button" class="btn-secondary" style="margin-bottom:1rem;" onclick="navigate('institutions')">← Back to Institutions</button>
    <section class="card" style="padding:1.75rem;margin-bottom:1.5rem;">
      <span class="tag">${esc(CATEGORY_LABELS[i.category] || i.category)}</span>
      <h1 style="font-size:2rem;margin-top:0.5rem;">${esc(i.official_name)} ${i.short_name ? `(${esc(i.short_name)})` : ""}</h1>
      <div style="margin-top:0.4rem;color:var(--text-secondary);font-size:0.9rem;">
        ${esc(i.city || "Dhaka")}, ${esc(i.division || "Dhaka")} Division
        ${i.official_website ? ` · <a href="${esc(i.official_website)}" target="_blank" rel="noreferrer" style="color:var(--accent-primary);">${esc(i.official_website)} ↗</a>` : ""}
      </div>
      ${i.ror_id ? `<div class="mono" style="font-size:0.78rem;color:var(--text-muted);margin-top:0.4rem;">ROR Persistent ID: ${esc(i.ror_id)}</div>` : ""}
    </section>

    <h2 style="font-size:1.35rem;margin-bottom:0.85rem;">Qualifying Faculty at ${esc(i.short_name || i.official_name)} (${(data.researchers || []).length})</h2>
    <div class="grid-3">
      ${(data.researchers || []).slice(0, 36).map(renderResearcherCard).join("")}
    </div>
  `;
}

async function renderFields(root) {
  const data = await api("/disciplines");
  const active = (data.tree || []).filter(
    (p) => Number(p.total_researchers_with_sub ?? p.researcher_count ?? 0) > 0
  );
  const upcoming = (data.tree || []).filter(
    (p) => Number(p.total_researchers_with_sub ?? p.researcher_count ?? 0) === 0
  );

  root.innerHTML = `
    <div style="margin-bottom:1.25rem;">
      <h1 style="font-size:1.95rem;">Research Fields (${active.length} Active)</h1>
      <p style="color:var(--text-secondary);font-size:0.88rem;max-width:50rem;margin-top:0.2rem;">
        Distribution of qualifying <strong>University of Dhaka (DU)</strong> faculty (Assistant Professor+ with &ge;10 publications) across scientific Research Fields.
      </p>
    </div>

    <div class="grid-2">
      ${active
        .map(
          (p) => `
        <section class="card" style="display:flex;flex-direction:column;justify-content:space-between;">
          <div>
            <div class="utility-inner">
              <strong class="serif" style="font-size:1.18rem;cursor:pointer;" onclick="filterByField('${esc(p.slug)}')">${esc(p.name)}</strong>
              <span class="tag mono" style="background:var(--accent-soft);color:var(--accent-soft-fg);font-weight:600;">
                ${p.total_researchers_with_sub ?? p.researcher_count ?? 0} researchers
              </span>
            </div>
            <p style="font-size:0.84rem;color:var(--text-secondary);margin-top:0.4rem;">${esc(p.description || "")}</p>
            ${
              (p.subdisciplines || []).length > 0
                ? `<div style="margin-top:0.75rem;padding-top:0.6rem;border-top:1px solid var(--border-subtle);display:flex;gap:0.4rem;flex-wrap:wrap;">
                ${p.subdisciplines
                  .map(
                    (s) =>
                      `<button type="button" class="tag" style="cursor:pointer;" onclick="filterByField('${esc(s.slug)}')">${esc(s.name)} (${s.researcher_count ?? 0})</button>`
                  )
                  .join("")}
              </div>`
                : ""
            }
          </div>
          <div style="margin-top:0.85rem;padding-top:0.65rem;border-top:1px solid var(--border-subtle);font-size:0.76rem;" class="utility-inner">
            <span class="mono" style="color:var(--text-muted);">${Number(p.publication_count || 0).toLocaleString()} indexed publications</span>
            <button type="button" style="background:none;border:none;color:var(--accent-primary);font-weight:600;cursor:pointer;font-size:0.78rem;" onclick="filterByField('${esc(p.slug)}')">
              View Faculty in ${esc(p.name)} →
            </button>
          </div>
        </section>`
        )
        .join("")}
    </div>

    ${
      upcoming.length > 0
        ? `
      <div style="margin-top:2rem;padding-top:1.25rem;border-top:1px solid var(--border-subtle);">
        <h2 style="font-size:1rem;color:var(--text-secondary);margin-bottom:0.6rem;">Additional Taxonomy Fields Ready for Expansion (${upcoming.length})</h2>
        <div style="display:flex;flex-wrap:wrap;gap:0.4rem;">
          ${upcoming.map((u) => `<span class="tag" style="color:var(--text-muted);">${esc(u.name)} (0)</span>`).join("")}
        </div>
      </div>`
        : ""
    }
  `;
}

document.getElementById("btn-brand-home").onclick = () => navigate("home");
document.getElementById("btn-theme-toggle").onclick = () => {
  const html = document.documentElement;
  html.setAttribute(
    "data-theme",
    html.getAttribute("data-theme") === "dark" ? "light" : "dark"
  );
};

navigate("home");
