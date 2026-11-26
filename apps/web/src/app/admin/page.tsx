"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  Download,
  Lock,
  LogOut,
  Play,
  Plus,
  RefreshCw,
  Shield,
  Sparkles,
  Undo2,
  Upload,
} from "lucide-react";
import {
  apiFetch,
  BANGLADESH_DIVISIONS,
  formatDateShort,
  getApiBase,
  INSTITUTION_CATEGORY_LABELS,
} from "@/lib/api";
import { VerificationBadge } from "@/components/VerificationBadge";

type AdminModuleId =
  | "overview"
  | "institutions"
  | "departments"
  | "researchers"
  | "import"
  | "publications"
  | "disciplines"
  | "sources"
  | "jobs"
  | "duplicates"
  | "verification"
  | "claims"
  | "corrections"
  | "groups"
  | "quality"
  | "audit"
  | "users"
  | "config";

const ADMIN_MODULES: { id: AdminModuleId; num: number; label: string }[] = [
  { id: "overview", num: 1, label: "Dashboard Overview" },
  { id: "institutions", num: 2, label: "Institution Management" },
  { id: "departments", num: 3, label: "Department & Unit Mgmt" },
  { id: "researchers", num: 4, label: "Researcher Management" },
  { id: "import", num: 5, label: "Bulk Data Import" },
  { id: "publications", num: 6, label: "Publication Management" },
  { id: "disciplines", num: 7, label: "Discipline Taxonomy" },
  { id: "sources", num: 8, label: "Source Registry" },
  { id: "jobs", num: 9, label: "Collection Monitoring" },
  { id: "duplicates", num: 10, label: "Candidates & Duplicates" },
  { id: "verification", num: 11, label: "Verification Queue" },
  { id: "claims", num: 12, label: "Profile Claims" },
  { id: "corrections", num: 13, label: "Correction Requests" },
  { id: "groups", num: 14, label: "Research Groups" },
  { id: "quality", num: 15, label: "Data Quality & Export" },
  { id: "audit", num: 16, label: "Audit Logs" },
  { id: "users", num: 17, label: "Users, Roles & MFA" },
  { id: "config", num: 18, label: "System Configuration" },
];

export default function AdminDashboardPage() {
  const [token, setToken] = useState<string | null>(null);
  const [currentUser, setCurrentUser] = useState<any | null>(null);
  const [activeModule, setActiveModule] = useState<AdminModuleId>("overview");
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  // Auth login state
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [mfaStepRequired, setMfaStepRequired] = useState(false);
  const [authLoading, setAuthLoading] = useState(false);

  // MFA enrollment state
  const [mfaSetupInfo, setMfaSetupInfo] = useState<{ secret: string; provisioning_uri: string } | null>(null);
  const [mfaEnableCode, setMfaEnableCode] = useState("");

  // Loaded data caches
  const [overview, setOverview] = useState<any | null>(null);
  const [institutions, setInstitutions] = useState<any[]>([]);
  const [disciplines, setDisciplines] = useState<any[]>([]);
  const [categories, setCategories] = useState<any[]>([]);
  const [adminResearchers, setAdminResearchers] = useState<any[]>([]);
  const [candidates, setCandidates] = useState<any[]>([]);
  const [duplicatesData, setDuplicatesData] = useState<{ duplicate_pairs: any[]; merge_history: any[] }>({
    duplicate_pairs: [],
    merge_history: [],
  });
  const [verifQueue, setVerifQueue] = useState<{ queue: any[]; recent_verifications: any[] }>({
    queue: [],
    recent_verifications: [],
  });
  const [sources, setSources] = useState<any[]>([]);
  const [jobs, setJobs] = useState<any[]>([]);
  const [claims, setClaims] = useState<any[]>([]);
  const [corrections, setCorrections] = useState<any[]>([]);
  const [quality, setQuality] = useState<any | null>(null);
  const [audits, setAudits] = useState<any[]>([]);
  const [usersList, setUsersList] = useState<any[]>([]);
  const [configs, setConfigs] = useState<any[]>([]);

  // Form states for key CRUD & workflows
  const [newInst, setNewInst] = useState({
    official_name: "",
    short_name: "",
    category: "public_university",
    ownership_status: "Public",
    official_website: "",
    city: "Dhaka",
    division: "Dhaka",
    established_year: "",
  });

  const [newDept, setNewDept] = useState({
    institution_id: "",
    unit_type: "department",
    name: "",
    short_name: "",
    official_url: "",
  });

  const [newRes, setNewRes] = useState({
    full_name: "",
    current_institution_id: "",
    current_designation: "Associate Professor",
    primary_category_slug: "associate-professor",
    primary_discipline_id: "",
    orcid: "",
    public_institutional_email: "",
    institutional_profile_url: "",
    research_interests: "",
    verification_status: "verified",
    visibility: "published",
    evidence_url: "",
  });

  const [importFile, setImportFile] = useState<File | null>(null);
  const [importInstId, setImportInstId] = useState("");
  const [importSourceUrl, setImportSourceUrl] = useState("");

  const [doiInput, setDoiInput] = useState("");
  const [doiResearcherId, setDoiResearcherId] = useState("");

  const [newDisc, setNewDisc] = useState({
    name: "",
    parent_id: "",
    description: "",
    keywords: "",
  });

  const [newSource, setNewSource] = useState({
    institution_id: "",
    source_name: "",
    source_url: "",
    source_type: "faculty_directory",
    extraction_method: "html_bs4",
    collection_frequency: "monthly",
  });

  const [verifForm, setVerifForm] = useState({
    entity_id: "",
    verification_outcome: "verified",
    evidence_url: "",
    source_name: "Official Institutional Staff Directory",
    verification_method: "official_staff_directory",
    notes: "",
  });

  const [newGroup, setNewGroup] = useState({
    name: "",
    institution_id: "",
    lead_researcher_id: "",
    description: "",
  });

  const [newUser, setNewUser] = useState({
    email: "",
    full_name: "",
    password: "",
    role: "verification_editor",
  });

  // Restore saved token
  useEffect(() => {
    const saved = window.localStorage.getItem("brd-admin-token");
    if (saved) {
      apiFetch<{ user: any }>("/auth/me", {}, saved)
        .then((res) => {
          setToken(saved);
          setCurrentUser(res.user);
        })
        .catch(() => {
          window.localStorage.removeItem("brd-admin-token");
        });
    }
  }, []);

  const refreshReferenceData = useCallback(async (jwt: string) => {
    const [ov, instRes, discRes, catRes] = await Promise.all([
      apiFetch<any>("/admin/overview", {}, jwt).catch(() => null),
      apiFetch<any>("/institutions?page_size=100").catch(() => ({ items: [] })),
      apiFetch<any>("/disciplines").catch(() => ({ flat: [] })),
      apiFetch<any>("/categories").catch(() => ({ items: [] })),
    ]);
    setOverview(ov);
    setInstitutions(instRes.items || []);
    setDisciplines(discRes.flat || []);
    setCategories(catRes.items || []);
  }, []);

  const loadModuleData = useCallback(
    async (mod: AdminModuleId, jwt: string) => {
      try {
        if (mod === "overview") {
          const ov = await apiFetch<any>("/admin/overview", {}, jwt);
          setOverview(ov);
        } else if (mod === "researchers" || mod === "publications" || mod === "groups") {
          const r = await apiFetch<any>("/admin/researchers?page_size=50", {}, jwt);
          setAdminResearchers(r.items || []);
        } else if (mod === "duplicates") {
          const [cands, dups] = await Promise.all([
            apiFetch<any>("/admin/candidates?review_status=pending_review", {}, jwt),
            apiFetch<any>("/admin/duplicates", {}, jwt),
          ]);
          setCandidates(cands.items || []);
          setDuplicatesData(dups);
        } else if (mod === "verification") {
          const vq = await apiFetch<any>("/admin/verification-queue", {}, jwt);
          setVerifQueue(vq);
        } else if (mod === "sources") {
          const s = await apiFetch<any>("/admin/sources", {}, jwt);
          setSources(s.items || []);
        } else if (mod === "jobs") {
          const j = await apiFetch<any>("/admin/jobs", {}, jwt);
          setJobs(j.items || []);
        } else if (mod === "claims") {
          const c = await apiFetch<any>("/admin/profile-claims", {}, jwt);
          setClaims(c.items || []);
        } else if (mod === "corrections") {
          const cr = await apiFetch<any>("/admin/corrections", {}, jwt);
          setCorrections(cr.items || []);
        } else if (mod === "quality") {
          const dq = await apiFetch<any>("/admin/data-quality", {}, jwt);
          setQuality(dq);
        } else if (mod === "audit") {
          const al = await apiFetch<any>("/admin/audit-logs?limit=60", {}, jwt);
          setAudits(al.items || []);
        } else if (mod === "users") {
          const ul = await apiFetch<any>("/admin/users", {}, jwt).catch(() => ({ items: [] }));
          setUsersList(ul.items || []);
        } else if (mod === "config") {
          const cf = await apiFetch<any>("/admin/system-configs", {}, jwt).catch(() => ({ items: [] }));
          setConfigs(cf.items || []);
        }
      } catch (err) {
        setNotice({
          ok: false,
          text: err instanceof Error ? err.message : "Failed to load module data",
        });
      }
    },
    []
  );

  useEffect(() => {
    if (token) {
      refreshReferenceData(token);
      loadModuleData(activeModule, token);
    }
  }, [token, activeModule, refreshReferenceData, loadModuleData]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthLoading(true);
    setNotice(null);
    try {
      const res = await apiFetch<any>("/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email,
          password,
          otp_code: otpCode || null,
        }),
      });
      if (res.mfa_required) {
        setMfaStepRequired(true);
        setNotice({ ok: true, text: res.message });
      } else if (res.access_token) {
        window.localStorage.setItem("brd-admin-token", res.access_token);
        setToken(res.access_token);
        setCurrentUser(res.user);
        setMfaStepRequired(false);
        setOtpCode("");
      }
    } catch (err) {
      setNotice({
        ok: false,
        text: err instanceof Error ? err.message : "Authentication failed",
      });
    } finally {
      setAuthLoading(false);
    }
  };

  const handleLogout = () => {
    window.localStorage.removeItem("brd-admin-token");
    setToken(null);
    setCurrentUser(null);
  };

  // --- Unauthenticated Login Screen ---
  if (!token || !currentUser) {
    return (
      <div className="brd-container py-14 max-w-md">
        <div className="brd-card p-7 space-y-5">
          <div className="flex items-center gap-3">
            <div
              className="h-10 w-10 rounded-lg flex items-center justify-center"
              style={{
                backgroundColor: "var(--accent-primary)",
                color: "var(--accent-primary-fg)",
              }}
            >
              <Lock className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-bold">Administrative Console</h1>
              <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                Role-Based Editorial, Collection &amp; Verification System
              </p>
            </div>
          </div>

          <form onSubmit={handleLogin} className="space-y-3.5 text-sm">
            <div>
              <label className="block text-xs font-semibold mb-1">Admin Email</label>
              <input
                id="admin-login-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="admin@brd.org.bd"
                className="brd-input"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1">Password</label>
              <input
                id="admin-login-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                className="brd-input"
              />
            </div>

            {mfaStepRequired && (
              <div>
                <label className="block text-xs font-semibold mb-1">
                  6-Digit Authenticator (TOTP) Code
                </label>
                <input
                  id="admin-login-otp"
                  required
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value)}
                  placeholder="123456"
                  className="brd-input font-mono"
                />
              </div>
            )}

            {notice && (
              <div
                className={`p-3 rounded text-xs ${
                  notice.ok ? "brd-badge-verified" : "brd-badge-disputed"
                }`}
              >
                {notice.text}
              </div>
            )}

            <button
              type="submit"
              id="btn-admin-login"
              disabled={authLoading}
              className="brd-btn-primary w-full"
            >
              {authLoading ? "Signing in..." : mfaStepRequired ? "Verify MFA & Sign In" : "Sign In"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  const kpis = overview?.kpis || {};

  // --- Authenticated 18-Module Admin Console ---
  return (
    <div className="brd-container py-6 md:py-8">
      {/* Top Admin Status Bar */}
      <div className="brd-card p-4 mb-6 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Shield className="h-5 w-5" style={{ color: "var(--accent-primary)" }} />
          <div>
            <h1 className="text-lg font-bold leading-tight">
              BRD National Editorial &amp; Verification Console
            </h1>
            <div className="text-xs" style={{ color: "var(--text-muted)" }}>
              Signed in as <strong>{currentUser.email}</strong> · Role:{" "}
              <span className="font-mono">{currentUser.role}</span> · MFA:{" "}
              {currentUser.mfa_enabled ? "Enabled" : "Not yet enrolled (recommended in Module 17)"}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              refreshReferenceData(token);
              loadModuleData(activeModule, token);
            }}
            className="brd-btn-secondary text-xs"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
          <button
            type="button"
            onClick={handleLogout}
            className="brd-btn-secondary text-xs"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </div>

      {notice && (
        <div
          className={`mb-5 p-3.5 rounded-md flex items-center justify-between text-xs ${
            notice.ok ? "brd-badge-verified" : "brd-badge-disputed"
          }`}
        >
          <span>{notice.text}</span>
          <button type="button" onClick={() => setNotice(null)} className="font-bold px-2">
            ×
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* 18-Module Navigation Sidebar */}
        <aside className="lg:col-span-3">
          <nav
            aria-label="Admin modules"
            className="brd-card p-2.5 space-y-0.5 max-h-[80vh] overflow-y-auto"
          >
            {ADMIN_MODULES.map((m) => {
              const active = activeModule === m.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  id={`admin-tab-${m.id}`}
                  onClick={() => {
                    setActiveModule(m.id);
                    setNotice(null);
                  }}
                  className="w-full text-left px-3 py-2 rounded-md text-xs font-medium flex items-center justify-between transition-colors"
                  style={{
                    backgroundColor: active ? "var(--accent-soft)" : "transparent",
                    color: active ? "var(--accent-soft-fg)" : "var(--text-secondary)",
                  }}
                >
                  <span>
                    <span className="font-mono opacity-70 mr-1.5">{m.num}.</span>
                    {m.label}
                  </span>
                  {m.id === "duplicates" && (kpis.pending_candidates || 0) > 0 && (
                    <span className="brd-badge brd-badge-partial !px-1.5 !py-0">
                      {kpis.pending_candidates}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        </aside>

        {/* Active Module Workspace */}
        <section className="lg:col-span-9 space-y-6">
          {/* 1. OVERVIEW */}
          {activeModule === "overview" && (
            <div className="space-y-6">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                {[
                  { label: "Institutions", val: kpis.total_institutions ?? 0 },
                  { label: "Published Researchers", val: kpis.published_researchers ?? 0 },
                  { label: "Pending Candidates", val: kpis.pending_candidates ?? 0 },
                  { label: "Indexed Publications", val: kpis.total_publications ?? 0 },
                  { label: "Verified Profiles", val: kpis.verified_researchers ?? 0 },
                  { label: "Partially Verified", val: kpis.partially_verified_researchers ?? 0 },
                  { label: "Open Profile Claims", val: kpis.pending_claims ?? 0 },
                  { label: "Open Corrections", val: kpis.open_corrections ?? 0 },
                ].map((card) => (
                  <div key={card.label} className="brd-card p-4">
                    <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                      {card.label}
                    </div>
                    <div className="mt-1 font-serif text-2xl font-bold tabular-nums">
                      {card.val}
                    </div>
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div className="brd-card p-5">
                  <h2 className="text-base font-bold mb-3">Recent Collection &amp; Sync Jobs</h2>
                  <div className="space-y-2 text-xs">
                    {(overview?.recent_jobs || []).map((j: any) => (
                      <div
                        key={j.id}
                        className="p-2.5 rounded border flex items-center justify-between"
                        style={{ borderColor: "var(--border-subtle)" }}
                      >
                        <div>
                          <div className="font-semibold">{j.job_type}</div>
                          <div style={{ color: "var(--text-muted)" }}>
                            Fetched {j.records_fetched} · Staged {j.candidates_created} candidates
                          </div>
                        </div>
                        <span className="brd-tag">{j.status}</span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="brd-card p-5">
                  <h2 className="text-base font-bold mb-3">Recent Audit Activity</h2>
                  <div className="space-y-2 text-xs">
                    {(overview?.recent_audits || []).map((a: any) => (
                      <div
                        key={a.id}
                        className="p-2.5 rounded border flex items-center justify-between gap-2"
                        style={{ borderColor: "var(--border-subtle)" }}
                      >
                        <div>
                          <span className="font-mono font-semibold">{a.action}</span>
                          <div style={{ color: "var(--text-muted)" }}>
                            {a.actor_email || "system"} · {a.entity_type}
                          </div>
                        </div>
                        <span style={{ color: "var(--text-muted)" }}>
                          {formatDateShort(a.created_at)}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* 2. INSTITUTION MANAGEMENT */}
          {activeModule === "institutions" && (
            <div className="brd-card p-6 space-y-5">
              <h2 className="text-xl font-bold">Add Institution to National Registry</h2>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    const res = await apiFetch<any>(
                      "/admin/institutions",
                      {
                        method: "POST",
                        body: JSON.stringify({
                          ...newInst,
                          established_year: newInst.established_year
                            ? Number(newInst.established_year)
                            : null,
                        }),
                      },
                      token
                    );
                    setNotice({
                      ok: true,
                      text: `Created institution: ${res.institution.official_name}`,
                    });
                    setNewInst({
                      ...newInst,
                      official_name: "",
                      short_name: "",
                      official_website: "",
                      established_year: "",
                    });
                    refreshReferenceData(token);
                  } catch (err) {
                    setNotice({
                      ok: false,
                      text: err instanceof Error ? err.message : "Failed",
                    });
                  }
                }}
                className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm"
              >
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold mb-1">Official Name *</label>
                  <input
                    required
                    value={newInst.official_name}
                    onChange={(e) => setNewInst({ ...newInst, official_name: e.target.value })}
                    className="brd-input"
                    placeholder="e.g. National Institute of Biotechnology"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Short Name / Acronym</label>
                  <input
                    value={newInst.short_name}
                    onChange={(e) => setNewInst({ ...newInst, short_name: e.target.value })}
                    className="brd-input"
                    placeholder="NIB"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Category *</label>
                  <select
                    value={newInst.category}
                    onChange={(e) => setNewInst({ ...newInst, category: e.target.value })}
                    className="brd-select"
                  >
                    {Object.entries(INSTITUTION_CATEGORY_LABELS).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">City</label>
                  <input
                    value={newInst.city}
                    onChange={(e) => setNewInst({ ...newInst, city: e.target.value })}
                    className="brd-input"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Division</label>
                  <select
                    value={newInst.division}
                    onChange={(e) => setNewInst({ ...newInst, division: e.target.value })}
                    className="brd-select"
                  >
                    {BANGLADESH_DIVISIONS.map((d) => (
                      <option key={d} value={d}>
                        {d}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Official Website</label>
                  <input
                    type="url"
                    value={newInst.official_website}
                    onChange={(e) => setNewInst({ ...newInst, official_website: e.target.value })}
                    className="brd-input"
                    placeholder="https://..."
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Established Year</label>
                  <input
                    type="number"
                    value={newInst.established_year}
                    onChange={(e) => setNewInst({ ...newInst, established_year: e.target.value })}
                    className="brd-input"
                    placeholder="1999"
                  />
                </div>
                <div className="sm:col-span-2">
                  <button type="submit" className="brd-btn-primary">
                    <Plus className="h-4 w-4" />
                    Register Institution
                  </button>
                </div>
              </form>
            </div>
          )}

          {/* 3. DEPARTMENT & DIVISION MANAGEMENT */}
          {activeModule === "departments" && (
            <div className="brd-card p-6 space-y-5">
              <h2 className="text-xl font-bold">
                Add Faculty, Division, Department, Centre or Laboratory
              </h2>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    const res = await apiFetch<any>(
                      "/admin/departments",
                      { method: "POST", body: JSON.stringify(newDept) },
                      token
                    );
                    setNotice({ ok: true, text: `Created unit: ${res.unit.name}` });
                    setNewDept({ ...newDept, name: "", short_name: "", official_url: "" });
                  } catch (err) {
                    setNotice({ ok: false, text: err instanceof Error ? err.message : "Failed" });
                  }
                }}
                className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm"
              >
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold mb-1">Institution *</label>
                  <select
                    required
                    value={newDept.institution_id}
                    onChange={(e) => setNewDept({ ...newDept, institution_id: e.target.value })}
                    className="brd-select"
                  >
                    <option value="">Select Institution...</option>
                    {institutions.map((i) => (
                      <option key={i.id} value={i.id}>
                        {i.official_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Unit Type</label>
                  <select
                    value={newDept.unit_type}
                    onChange={(e) => setNewDept({ ...newDept, unit_type: e.target.value })}
                    className="brd-select"
                  >
                    <option value="faculty">Faculty</option>
                    <option value="school">School</option>
                    <option value="institute">Institute</option>
                    <option value="division">Division</option>
                    <option value="department">Department</option>
                    <option value="research_centre">Research Centre</option>
                    <option value="laboratory">Laboratory</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Unit Name *</label>
                  <input
                    required
                    value={newDept.name}
                    onChange={(e) => setNewDept({ ...newDept, name: e.target.value })}
                    className="brd-input"
                    placeholder="Department of Marine Biotechnology"
                  />
                </div>
                <div className="sm:col-span-2">
                  <button type="submit" className="brd-btn-primary">
                    <Plus className="h-4 w-4" />
                    Save Organizational Unit
                  </button>
                </div>
              </form>
            </div>
          )}

          {/* 4. RESEARCHER MANAGEMENT & SCHOLARLY API ENRICHMENT */}
          {activeModule === "researchers" && (
            <div className="space-y-6">
              <div className="brd-card p-6 space-y-4">
                <h2 className="text-xl font-bold">Add Researcher Profile</h2>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    try {
                      const res = await apiFetch<any>(
                        "/admin/researchers",
                        {
                          method: "POST",
                          body: JSON.stringify({
                            ...newRes,
                            current_institution_id: newRes.current_institution_id || null,
                            primary_discipline_id: newRes.primary_discipline_id || null,
                            research_interests: newRes.research_interests
                              .split(",")
                              .map((s) => s.trim())
                              .filter(Boolean),
                          }),
                        },
                        token
                      );
                      setNotice({
                        ok: true,
                        text: `Created researcher profile: ${res.researcher.full_name}`,
                      });
                      setNewRes({ ...newRes, full_name: "", orcid: "", public_institutional_email: "" });
                      loadModuleData("researchers", token);
                    } catch (err) {
                      setNotice({ ok: false, text: err instanceof Error ? err.message : "Failed" });
                    }
                  }}
                  className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 text-sm"
                >
                  <div>
                    <label className="block text-xs font-semibold mb-1">Full Name *</label>
                    <input
                      required
                      value={newRes.full_name}
                      onChange={(e) => setNewRes({ ...newRes, full_name: e.target.value })}
                      className="brd-input"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">ORCID iD</label>
                    <input
                      value={newRes.orcid}
                      onChange={(e) => setNewRes({ ...newRes, orcid: e.target.value })}
                      className="brd-input font-mono"
                      placeholder="0000-0002-XXXX-XXXX"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">Institution</label>
                    <select
                      value={newRes.current_institution_id}
                      onChange={(e) => setNewRes({ ...newRes, current_institution_id: e.target.value })}
                      className="brd-select"
                    >
                      <option value="">Select Institution...</option>
                      {institutions.map((i) => (
                        <option key={i.id} value={i.id}>
                          {i.official_name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">Primary Discipline</label>
                    <select
                      value={newRes.primary_discipline_id}
                      onChange={(e) => setNewRes({ ...newRes, primary_discipline_id: e.target.value })}
                      className="brd-select"
                    >
                      <option value="">Select Discipline...</option>
                      {disciplines.map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">Designation</label>
                    <input
                      value={newRes.current_designation}
                      onChange={(e) => setNewRes({ ...newRes, current_designation: e.target.value })}
                      className="brd-input"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">Category</label>
                    <select
                      value={newRes.primary_category_slug}
                      onChange={(e) => setNewRes({ ...newRes, primary_category_slug: e.target.value })}
                      className="brd-select"
                    >
                      {categories.map((c) => (
                        <option key={c.slug} value={c.slug}>
                          {c.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-semibold mb-1">
                      Research Interests (comma-separated)
                    </label>
                    <input
                      value={newRes.research_interests}
                      onChange={(e) => setNewRes({ ...newRes, research_interests: e.target.value })}
                      className="brd-input"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">
                      Evidence URL (Official Directory)
                    </label>
                    <input
                      type="url"
                      value={newRes.evidence_url}
                      onChange={(e) => setNewRes({ ...newRes, evidence_url: e.target.value })}
                      className="brd-input"
                      placeholder="https://..."
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">Verification Status</label>
                    <select
                      value={newRes.verification_status}
                      onChange={(e) => setNewRes({ ...newRes, verification_status: e.target.value })}
                      className="brd-select"
                    >
                      <option value="verified">Verified</option>
                      <option value="partially_verified">Partially Verified</option>
                      <option value="unverified">Unverified</option>
                    </select>
                  </div>
                  <div className="sm:col-span-2">
                    <button type="submit" className="brd-btn-primary">
                      <Plus className="h-4 w-4" />
                      Create Researcher Record
                    </button>
                  </div>
                </form>
              </div>

              <div className="brd-card p-6">
                <h3 className="text-lg font-bold mb-3">
                  Existing Researchers &amp; Live Scholarly API Enrichment ({adminResearchers.length})
                </h3>
                <div className="space-y-2.5 text-xs">
                  {adminResearchers.map((r) => (
                    <div
                      key={r.id}
                      className="p-3 rounded border flex flex-wrap items-center justify-between gap-2"
                      style={{ borderColor: "var(--border-subtle)" }}
                    >
                      <div>
                        <Link
                          href={`/researchers/${r.slug}`}
                          className="font-semibold text-sm hover:underline"
                        >
                          {r.full_name}
                        </Link>
                        <div style={{ color: "var(--text-secondary)" }}>
                          {r.current_designation} · {r.institution_name || "Unaffiliated"} ·{" "}
                          {r.publication_count} pubs
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <VerificationBadge status={r.verification_status} />
                        <button
                          type="button"
                          onClick={async () => {
                            setNotice({ ok: true, text: `Enriching ${r.full_name} via OpenAlex / ORCID / Crossref / PubMed...` });
                            try {
                              const res = await apiFetch<any>(
                                `/admin/researchers/${r.id}/enrich`,
                                { method: "POST" },
                                token
                              );
                              setNotice({
                                ok: true,
                                text: `Enriched ${r.full_name}: +${res.publications_linked} publications, +${res.qualifications_added} qualifications.`,
                              });
                              loadModuleData("researchers", token);
                            } catch (err) {
                              setNotice({
                                ok: false,
                                text: err instanceof Error ? err.message : "Enrichment failed",
                              });
                            }
                          }}
                          className="brd-btn-secondary !py-1 !px-2.5 text-xs"
                        >
                          <Sparkles className="h-3.5 w-3.5" />
                          Enrich APIs
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* 5. BULK DATA IMPORT (CSV, XLSX, JSON, PDF) */}
          {activeModule === "import" && (
            <div className="brd-card p-6 space-y-5">
              <div>
                <h2 className="text-xl font-bold">
                  Bulk Researcher Dataset Import (CSV, Excel .xlsx, JSON, PDF)
                </h2>
                <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
                  All imported rows are normalized, screened against non-research administrative roles, evaluated for duplicates, and placed in the Candidate Review Queue (Module 10) — never blindly auto-published.
                </p>
              </div>

              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!importFile) return;
                  const fd = new FormData();
                  fd.append("file", importFile);
                  if (importInstId) fd.append("institution_id", importInstId);
                  if (importSourceUrl) fd.append("source_url", importSourceUrl);

                  try {
                    const res = await fetch(`${getApiBase()}/admin/imports/upload`, {
                      method: "POST",
                      headers: { Authorization: `Bearer ${token}` },
                      body: fd,
                    });
                    const data = await res.json();
                    if (!res.ok) throw new Error(data.detail || "Upload failed");
                    setNotice({
                      ok: true,
                      text: `Import complete: ${data.candidates_created} researcher candidates staged (${data.auto_matched_count} auto-matched, ${data.possible_duplicates_count} possible duplicates, ${data.skipped_non_researcher_count} non-research staff excluded). Review in Module 10.`,
                    });
                    refreshReferenceData(token);
                  } catch (err) {
                    setNotice({ ok: false, text: err instanceof Error ? err.message : "Import failed" });
                  }
                }}
                className="space-y-4 text-sm"
              >
                <div>
                  <label className="block text-xs font-semibold mb-1">
                    Select CSV, XLSX, JSON, or Official Staff PDF *
                  </label>
                  <input
                    required
                    type="file"
                    accept=".csv,.xlsx,.json,.pdf"
                    onChange={(e) => setImportFile(e.target.files?.[0] || null)}
                    className="brd-input"
                  />
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-semibold mb-1">
                      Target Institution (optional if in file)
                    </label>
                    <select
                      value={importInstId}
                      onChange={(e) => setImportInstId(e.target.value)}
                      className="brd-select"
                    >
                      <option value="">Infer from file or select...</option>
                      {institutions.map((i) => (
                        <option key={i.id} value={i.id}>
                          {i.official_name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">
                      Source / Provenance URL
                    </label>
                    <input
                      type="url"
                      value={importSourceUrl}
                      onChange={(e) => setImportSourceUrl(e.target.value)}
                      className="brd-input"
                      placeholder="https://institution.ac.bd/faculty-list"
                    />
                  </div>
                </div>
                <button type="submit" className="brd-btn-primary">
                  <Upload className="h-4 w-4" />
                  Stage Import into Candidate Queue
                </button>
              </form>
            </div>
          )}

          {/* 6. PUBLICATION MANAGEMENT */}
          {activeModule === "publications" && (
            <div className="brd-card p-6 space-y-4">
              <h2 className="text-xl font-bold">Import &amp; Link Publication by DOI (Crossref)</h2>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    const res = await apiFetch<any>(
                      "/admin/publications/import-doi",
                      {
                        method: "POST",
                        body: JSON.stringify({
                          doi: doiInput,
                          researcher_id: doiResearcherId || null,
                        }),
                      },
                      token
                    );
                    setNotice({
                      ok: true,
                      text: `Imported DOI ${res.work.doi}: "${res.work.title}"`,
                    });
                    setDoiInput("");
                  } catch (err) {
                    setNotice({ ok: false, text: err instanceof Error ? err.message : "DOI import failed" });
                  }
                }}
                className="space-y-3.5 text-sm"
              >
                <div>
                  <label className="block text-xs font-semibold mb-1">Publication DOI *</label>
                  <input
                    required
                    value={doiInput}
                    onChange={(e) => setDoiInput(e.target.value)}
                    placeholder="10.1038/..."
                    className="brd-input font-mono"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">
                    Attribute to Researcher (Optional)
                  </label>
                  <select
                    value={doiResearcherId}
                    onChange={(e) => setDoiResearcherId(e.target.value)}
                    className="brd-select"
                  >
                    <option value="">Store in Publication Index only</option>
                    {adminResearchers.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.full_name}
                      </option>
                    ))}
                  </select>
                </div>
                <button type="submit" className="brd-btn-primary">
                  Fetch &amp; Deduplicate Publication
                </button>
              </form>
            </div>
          )}

          {/* 7. DISCIPLINE TAXONOMY MANAGEMENT */}
          {activeModule === "disciplines" && (
            <div className="brd-card p-6 space-y-4">
              <h2 className="text-xl font-bold">Add / Edit Scientific Discipline</h2>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    const res = await apiFetch<any>(
                      "/admin/disciplines",
                      {
                        method: "POST",
                        body: JSON.stringify({
                          name: newDisc.name,
                          parent_id: newDisc.parent_id || null,
                          description: newDisc.description || null,
                          keywords: newDisc.keywords
                            .split(",")
                            .map((s) => s.trim())
                            .filter(Boolean),
                        }),
                      },
                      token
                    );
                    setNotice({ ok: true, text: `Saved discipline: ${res.discipline.name}` });
                    setNewDisc({ name: "", parent_id: "", description: "", keywords: "" });
                    refreshReferenceData(token);
                  } catch (err) {
                    setNotice({ ok: false, text: err instanceof Error ? err.message : "Failed" });
                  }
                }}
                className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm"
              >
                <div>
                  <label className="block text-xs font-semibold mb-1">Discipline Name *</label>
                  <input
                    required
                    value={newDisc.name}
                    onChange={(e) => setNewDisc({ ...newDisc, name: e.target.value })}
                    className="brd-input"
                    placeholder="Pathogen Genomics"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Parent Category</label>
                  <select
                    value={newDisc.parent_id}
                    onChange={(e) => setNewDisc({ ...newDisc, parent_id: e.target.value })}
                    className="brd-select"
                  >
                    <option value="">Top-Level Discipline</option>
                    {disciplines
                      .filter((d) => d.level === 1)
                      .map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.name}
                        </option>
                      ))}
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold mb-1">
                    Keywords (comma-separated)
                  </label>
                  <input
                    value={newDisc.keywords}
                    onChange={(e) => setNewDisc({ ...newDisc, keywords: e.target.value })}
                    className="brd-input"
                    placeholder="whole genome sequencing, metagenomics, phylogenetics"
                  />
                </div>
                <div className="sm:col-span-2">
                  <button type="submit" className="brd-btn-primary">
                    Save Discipline
                  </button>
                </div>
              </form>
            </div>
          )}

          {/* 8. SOURCE REGISTRY */}
          {activeModule === "sources" && (
            <div className="space-y-6">
              <div className="brd-card p-6 space-y-4">
                <h2 className="text-xl font-bold">Register Institutional Collection Source</h2>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    try {
                      await apiFetch<any>(
                        "/admin/sources",
                        {
                          method: "POST",
                          body: JSON.stringify({
                            ...newSource,
                            institution_id: newSource.institution_id || null,
                          }),
                        },
                        token
                      );
                      setNotice({ ok: true, text: "Registered collection source." });
                      loadModuleData("sources", token);
                    } catch (err) {
                      setNotice({ ok: false, text: err instanceof Error ? err.message : "Failed" });
                    }
                  }}
                  className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 text-sm"
                >
                  <div>
                    <label className="block text-xs font-semibold mb-1">Source Name *</label>
                    <input
                      required
                      value={newSource.source_name}
                      onChange={(e) => setNewSource({ ...newSource, source_name: e.target.value })}
                      className="brd-input"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">Directory URL *</label>
                    <input
                      required
                      type="url"
                      value={newSource.source_url}
                      onChange={(e) => setNewSource({ ...newSource, source_url: e.target.value })}
                      className="brd-input"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">Extraction Method</label>
                    <select
                      value={newSource.extraction_method}
                      onChange={(e) => setNewSource({ ...newSource, extraction_method: e.target.value })}
                      className="brd-select"
                    >
                      <option value="html_bs4">HTML (BeautifulSoup)</option>
                      <option value="js_playwright">JS Rendered (Playwright)</option>
                      <option value="pdf_extract">PDF Staff Directory</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">Frequency</label>
                    <select
                      value={newSource.collection_frequency}
                      onChange={(e) => setNewSource({ ...newSource, collection_frequency: e.target.value })}
                      className="brd-select"
                    >
                      <option value="weekly">Weekly</option>
                      <option value="monthly">Monthly</option>
                      <option value="manual">Manual</option>
                    </select>
                  </div>
                  <div className="sm:col-span-2">
                    <button type="submit" className="brd-btn-primary">
                      Add Source
                    </button>
                  </div>
                </form>
              </div>

              <div className="brd-card p-6">
                <h3 className="text-lg font-bold mb-3">Configured Sources ({sources.length})</h3>
                <div className="space-y-2.5 text-xs">
                  {sources.map((s) => (
                    <div
                      key={s.id}
                      className="p-3 rounded border flex flex-wrap items-center justify-between gap-2"
                      style={{ borderColor: "var(--border-subtle)" }}
                    >
                      <div>
                        <div className="font-semibold">{s.source_name}</div>
                        <div className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                          {s.extraction_method} · {s.collection_frequency} · Status: {s.collection_status}
                        </div>
                      </div>
                      {s.extraction_method.startsWith("html") && (
                        <button
                          type="button"
                          onClick={async () => {
                            const res = await apiFetch<any>(
                              `/admin/sources/${s.id}/collect`,
                              { method: "POST" },
                              token
                            );
                            setNotice({
                              ok: true,
                              text: `Checked source: ${res.sources_checked} checked, ${res.errors} errors.`,
                            });
                            loadModuleData("sources", token);
                          }}
                          className="brd-btn-secondary !py-1 !px-2.5 text-xs"
                        >
                          <Play className="h-3 w-3" /> Check Source
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* 9. AUTOMATED COLLECTION MONITORING */}
          {activeModule === "jobs" && (
            <div className="space-y-6">
              <div className="brd-card p-6">
                <h2 className="text-xl font-bold mb-3">Trigger Scheduled Pipeline Workflows</h2>
                <div className="flex flex-wrap gap-2.5">
                  {[
                    { id: "orcid_discovery", label: "Run ORCID v3.0 BD Discovery" },
                    { id: "pubmed_crossref_sync", label: "Run PubMed & Crossref Sync" },
                    { id: "duplicate_scan", label: "Run Duplicate Identity Scan" },
                    { id: "integrity_check", label: "Run DB Integrity Check" },
                  ].map((wf) => (
                    <button
                      key={wf.id}
                      type="button"
                      onClick={async () => {
                        setNotice({ ok: true, text: `Running ${wf.label}...` });
                        try {
                          const res = await apiFetch<any>(
                            "/admin/jobs/run",
                            { method: "POST", body: JSON.stringify({ workflow: wf.id }) },
                            token
                          );
                          setNotice({ ok: true, text: `${wf.label} completed: ${JSON.stringify(res)}` });
                          loadModuleData("jobs", token);
                        } catch (err) {
                          setNotice({ ok: false, text: err instanceof Error ? err.message : "Job failed" });
                        }
                      }}
                      className="brd-btn-secondary text-xs"
                    >
                      <Play className="h-3.5 w-3.5" />
                      {wf.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="brd-card p-6">
                <h3 className="text-lg font-bold mb-3">Collection Job Execution History</h3>
                <div className="space-y-2.5 text-xs">
                  {jobs.map((j) => (
                    <div
                      key={j.id}
                      className="p-3 rounded border flex flex-wrap items-center justify-between gap-2"
                      style={{ borderColor: "var(--border-subtle)" }}
                    >
                      <div>
                        <span className="font-bold">{j.job_type}</span> ({j.trigger_mode})
                        <div style={{ color: "var(--text-muted)" }}>
                          Fetched: {j.records_fetched} · Staged: {j.candidates_created} · Auto-matched:{" "}
                          {j.auto_matched_count} · Non-research excluded: {j.skipped_non_researcher_count}
                        </div>
                      </div>
                      <span className="brd-tag">{j.status}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* 10. CANDIDATE REVIEW, DUPLICATE DETECTION & REVERSIBLE MERGE */}
          {activeModule === "duplicates" && (
            <div className="space-y-6">
              <div className="brd-card p-6">
                <h2 className="text-xl font-bold mb-1">
                  Staged Candidate Records Awaiting Editorial Review ({candidates.length})
                </h2>
                <p className="text-xs mb-4" style={{ color: "var(--text-muted)" }}>
                  Collected or imported candidates remain isolated from public search until approved here.
                </p>
                {candidates.length === 0 ? (
                  <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                    No pending candidate records in staging queue.
                  </p>
                ) : (
                  <div className="space-y-3 text-xs">
                    {candidates.map((c) => (
                      <div
                        key={c.id}
                        className="p-3.5 rounded border flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                        style={{ borderColor: "var(--border-subtle)" }}
                      >
                        <div>
                          <div className="font-bold text-sm">{c.extracted_name}</div>
                          <div style={{ color: "var(--text-secondary)" }}>
                            {c.extracted_designation} · {c.institution_name || c.extracted_department || "BD"}
                          </div>
                          <div className="mt-1 flex flex-wrap gap-2">
                            <span className="brd-tag">Outcome: {c.match_outcome}</span>
                            {c.extracted_orcid && (
                              <span className="font-mono brd-tag">ORCID: {c.extracted_orcid}</span>
                            )}
                            <span style={{ color: "var(--text-muted)" }}>
                              Source: {c.source_name}
                            </span>
                          </div>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <button
                            type="button"
                            onClick={async () => {
                              await apiFetch<any>(
                                `/admin/candidates/${c.id}/approve`,
                                {
                                  method: "POST",
                                  body: JSON.stringify({
                                    verification_outcome: c.extracted_orcid
                                      ? "partially_verified"
                                      : "verified",
                                    verification_method: c.extracted_orcid
                                      ? "orcid_verified"
                                      : "official_staff_directory",
                                    publish_immediately: true,
                                  }),
                                },
                                token
                              );
                              setNotice({ ok: true, text: `Approved & published ${c.extracted_name}` });
                              loadModuleData("duplicates", token);
                              refreshReferenceData(token);
                            }}
                            className="brd-btn-primary !py-1.5 !px-3 text-xs"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Approve &amp; Publish
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              await apiFetch<any>(
                                `/admin/candidates/${c.id}/reject`,
                                {
                                  method: "POST",
                                  body: JSON.stringify({ review_notes: "Rejected by admin" }),
                                },
                                token
                              );
                              loadModuleData("duplicates", token);
                            }}
                            className="brd-btn-secondary !py-1.5 !px-3 text-xs"
                          >
                            Reject
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="brd-card p-6">
                <h3 className="text-lg font-bold mb-3">
                  Possible Duplicate Pairs ({duplicatesData.duplicate_pairs.length})
                </h3>
                {duplicatesData.duplicate_pairs.length === 0 ? (
                  <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                    No unresolved duplicate pairs flagged. Run Duplicate Identity Scan in Module 9 at any time.
                  </p>
                ) : (
                  <div className="space-y-3 text-xs">
                    {duplicatesData.duplicate_pairs.map((d) => (
                      <div
                        key={d.id}
                        className="p-3.5 rounded border flex flex-wrap items-center justify-between gap-3"
                        style={{ borderColor: "var(--border-subtle)" }}
                      >
                        <div>
                          <div className="font-semibold">
                            {d.researcher_a_name} ({d.researcher_a_institution}) ↔{" "}
                            {d.researcher_b_name} ({d.researcher_b_institution})
                          </div>
                          <div style={{ color: "var(--text-muted)" }}>
                            Confidence: {d.confidence_score} · Status: {d.status}
                          </div>
                        </div>
                        {d.status === "pending" && (
                          <button
                            type="button"
                            onClick={async () => {
                              await apiFetch<any>(
                                "/admin/duplicates/merge",
                                {
                                  method: "POST",
                                  body: JSON.stringify({
                                    surviving_researcher_id: d.researcher_a_id,
                                    merged_researcher_id: d.researcher_b_id,
                                    reason: "Confirmed duplicate in Admin Console",
                                  }),
                                },
                                token
                              );
                              setNotice({ ok: true, text: "Merged duplicate profiles (reversible)." });
                              loadModuleData("duplicates", token);
                            }}
                            className="brd-btn-primary !py-1 !px-3 text-xs"
                          >
                            Merge Profiles
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="brd-card p-6">
                <h3 className="text-lg font-bold mb-3">
                  Reversible Merge History ({duplicatesData.merge_history.length})
                </h3>
                <div className="space-y-2.5 text-xs">
                  {duplicatesData.merge_history.map((mh) => (
                    <div
                      key={mh.id}
                      className="p-3 rounded border flex items-center justify-between gap-2"
                      style={{ borderColor: "var(--border-subtle)" }}
                    >
                      <div>
                        <strong>{mh.merged_name}</strong> → <strong>{mh.surviving_name}</strong>
                        <div style={{ color: "var(--text-muted)" }}>{mh.merge_reason}</div>
                      </div>
                      {!mh.is_reverted ? (
                        <button
                          type="button"
                          onClick={async () => {
                            await apiFetch<any>(
                              `/admin/merges/${mh.id}/revert`,
                              {
                                method: "POST",
                                body: JSON.stringify({ revert_notes: "Reverted via Admin Console" }),
                              },
                              token
                            );
                            setNotice({ ok: true, text: "Merge reversed and prior snapshots restored." });
                            loadModuleData("duplicates", token);
                          }}
                          className="brd-btn-secondary !py-1 !px-2.5 text-xs"
                        >
                          <Undo2 className="h-3.5 w-3.5" /> Revert Merge
                        </button>
                      ) : (
                        <span className="brd-tag">Reverted</span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* 11. EVIDENCE-BASED VERIFICATION QUEUE */}
          {activeModule === "verification" && (
            <div className="space-y-6">
              <div className="brd-card p-6 space-y-4">
                <h2 className="text-xl font-bold">Record Official Verification Evidence</h2>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    try {
                      await apiFetch<any>(
                        "/admin/verifications",
                        {
                          method: "POST",
                          body: JSON.stringify({
                            entity_type: "researcher",
                            ...verifForm,
                            publish_profile: true,
                          }),
                        },
                        token
                      );
                      setNotice({
                        ok: true,
                        text: "Verification evidence recorded and profile status updated.",
                      });
                      loadModuleData("verification", token);
                      refreshReferenceData(token);
                    } catch (err) {
                      setNotice({ ok: false, text: err instanceof Error ? err.message : "Failed" });
                    }
                  }}
                  className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 text-sm"
                >
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-semibold mb-1">
                      Select Profile in Verification Queue *
                    </label>
                    <select
                      required
                      value={verifForm.entity_id}
                      onChange={(e) => setVerifForm({ ...verifForm, entity_id: e.target.value })}
                      className="brd-select"
                    >
                      <option value="">Select Researcher...</option>
                      {verifQueue.queue.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.full_name} ({r.verification_status} — {r.institution_name || "BD"})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">Outcome Status</label>
                    <select
                      value={verifForm.verification_outcome}
                      onChange={(e) =>
                        setVerifForm({ ...verifForm, verification_outcome: e.target.value })
                      }
                      className="brd-select"
                    >
                      <option value="verified">Verified (Official Directory / Appointment)</option>
                      <option value="partially_verified">Partially Verified</option>
                      <option value="disputed">Disputed</option>
                      <option value="inactive">Inactive</option>
                      <option value="archived">Archived</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">Verification Method</label>
                    <select
                      value={verifForm.verification_method}
                      onChange={(e) =>
                        setVerifForm({ ...verifForm, verification_method: e.target.value })
                      }
                      className="brd-select"
                    >
                      <option value="official_staff_directory">Official Institutional Staff Directory</option>
                      <option value="appointment_document">Official Appointment Document</option>
                      <option value="institutional_confirmation">Direct Institutional Confirmation</option>
                      <option value="orcid_verified">ORCID Registry Match</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">Evidence URL *</label>
                    <input
                      required
                      type="url"
                      value={verifForm.evidence_url}
                      onChange={(e) => setVerifForm({ ...verifForm, evidence_url: e.target.value })}
                      className="brd-input"
                      placeholder="https://www.du.ac.bd/body/MB..."
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold mb-1">Source Name *</label>
                    <input
                      required
                      value={verifForm.source_name}
                      onChange={(e) => setVerifForm({ ...verifForm, source_name: e.target.value })}
                      className="brd-input"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-semibold mb-1">Editorial Notes</label>
                    <input
                      value={verifForm.notes}
                      onChange={(e) => setVerifForm({ ...verifForm, notes: e.target.value })}
                      className="brd-input"
                      placeholder="Confirmed faculty rank and department on official webpage."
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <button type="submit" className="brd-btn-primary">
                      Confirm Verification &amp; Publish
                    </button>
                  </div>
                </form>
              </div>
            </div>
          )}

          {/* 12. PROFILE CLAIMS */}
          {activeModule === "claims" && (
            <div className="brd-card p-6">
              <h2 className="text-xl font-bold mb-4">
                Researcher Self-Registration &amp; Ownership Claims ({claims.length})
              </h2>
              {claims.length === 0 ? (
                <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                  No profile claims submitted yet.
                </p>
              ) : (
                <div className="space-y-3 text-xs">
                  {claims.map((c) => (
                    <div
                      key={c.id}
                      className="p-3.5 rounded border flex flex-wrap items-center justify-between gap-3"
                      style={{ borderColor: "var(--border-subtle)" }}
                    >
                      <div>
                        <div className="font-bold text-sm">{c.claimant_name}</div>
                        <div style={{ color: "var(--text-secondary)" }}>
                          Email: {c.institutional_email} (Email verified:{" "}
                          {c.email_verified ? "Yes" : "Pending"}) · Status: {c.status}
                        </div>
                      </div>
                      {c.status.startsWith("pending") && (
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={async () => {
                              await apiFetch<any>(
                                `/admin/profile-claims/${c.id}/review`,
                                {
                                  method: "POST",
                                  body: JSON.stringify({
                                    decision: "approved",
                                    verification_status: "verified",
                                    admin_notes: "Approved after institutional email check",
                                  }),
                                },
                                token
                              );
                              loadModuleData("claims", token);
                            }}
                            className="brd-btn-primary !py-1 !px-3 text-xs"
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              await apiFetch<any>(
                                `/admin/profile-claims/${c.id}/review`,
                                {
                                  method: "POST",
                                  body: JSON.stringify({ decision: "rejected" }),
                                },
                                token
                              );
                              loadModuleData("claims", token);
                            }}
                            className="brd-btn-secondary !py-1 !px-3 text-xs"
                          >
                            Reject
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* 13. CORRECTION REQUESTS */}
          {activeModule === "corrections" && (
            <div className="brd-card p-6">
              <h2 className="text-xl font-bold mb-4">
                Public Correction &amp; Privacy Removal Requests ({corrections.length})
              </h2>
              {corrections.length === 0 ? (
                <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                  No open correction requests.
                </p>
              ) : (
                <div className="space-y-3 text-xs">
                  {corrections.map((cr) => (
                    <div
                      key={cr.id}
                      className="p-3.5 rounded border flex flex-wrap items-center justify-between gap-3"
                      style={{ borderColor: "var(--border-subtle)" }}
                    >
                      <div>
                        <div className="font-semibold">
                          [{cr.request_type}] by {cr.requester_name} ({cr.requester_email})
                        </div>
                        <p className="mt-1" style={{ color: "var(--text-secondary)" }}>
                          {cr.description}
                        </p>
                      </div>
                      {cr.status === "open" && (
                        <button
                          type="button"
                          onClick={async () => {
                            await apiFetch<any>(
                              `/admin/corrections/${cr.id}/review`,
                              {
                                method: "POST",
                                body: JSON.stringify({
                                  status: "approved_applied",
                                  resolution_notes: "Reviewed and resolved by editor.",
                                }),
                              },
                              token
                            );
                            loadModuleData("corrections", token);
                          }}
                          className="brd-btn-primary !py-1 !px-3 text-xs"
                        >
                          Mark Applied
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* 14. RESEARCH GROUP MANAGEMENT */}
          {activeModule === "groups" && (
            <div className="brd-card p-6 space-y-4">
              <h2 className="text-xl font-bold">Register Research Group / Laboratory Team</h2>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    const res = await apiFetch<any>(
                      "/admin/research-groups",
                      {
                        method: "POST",
                        body: JSON.stringify({
                          name: newGroup.name,
                          institution_id: newGroup.institution_id,
                          lead_researcher_id: newGroup.lead_researcher_id || null,
                          description: newGroup.description || null,
                        }),
                      },
                      token
                    );
                    setNotice({ ok: true, text: `Created research group: ${res.research_group.name}` });
                    setNewGroup({ name: "", institution_id: "", lead_researcher_id: "", description: "" });
                  } catch (err) {
                    setNotice({ ok: false, text: err instanceof Error ? err.message : "Failed" });
                  }
                }}
                className="space-y-3.5 text-sm"
              >
                <div>
                  <label className="block text-xs font-semibold mb-1">Research Group Name *</label>
                  <input
                    required
                    value={newGroup.name}
                    onChange={(e) => setNewGroup({ ...newGroup, name: e.target.value })}
                    className="brd-input"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Institution *</label>
                  <select
                    required
                    value={newGroup.institution_id}
                    onChange={(e) => setNewGroup({ ...newGroup, institution_id: e.target.value })}
                    className="brd-select"
                  >
                    <option value="">Select Institution...</option>
                    {institutions.map((i) => (
                      <option key={i.id} value={i.id}>
                        {i.official_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Description</label>
                  <textarea
                    rows={3}
                    value={newGroup.description}
                    onChange={(e) => setNewGroup({ ...newGroup, description: e.target.value })}
                    className="brd-textarea"
                  />
                </div>
                <button type="submit" className="brd-btn-primary">
                  Create Research Group
                </button>
              </form>
            </div>
          )}

          {/* 15. DATA QUALITY & EXPORT */}
          {activeModule === "quality" && (
            <div className="brd-card p-6 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-xl font-bold">Data Quality &amp; Permitted Dataset Export</h2>
                  <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                    Monitors profile completeness and 6–12 month employment re-verification windows.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    const res = await fetch(`${getApiBase()}/admin/export/researchers`, {
                      headers: { Authorization: `Bearer ${token}` },
                    });
                    const blob = await res.blob();
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement("a");
                    a.href = url;
                    a.download = "brd_published_researchers.csv";
                    a.click();
                  }}
                  className="brd-btn-primary text-xs"
                >
                  <Download className="h-4 w-4" />
                  Export Permitted Public CSV
                </button>
              </div>

              {quality && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                  <div className="p-3 rounded border" style={{ borderColor: "var(--border-subtle)" }}>
                    <div style={{ color: "var(--text-muted)" }}>Stale (&gt;9 mo)</div>
                    <div className="text-xl font-bold mt-1">
                      {quality.integrity?.stale_profiles_needing_reverification ?? 0}
                    </div>
                  </div>
                  <div className="p-3 rounded border" style={{ borderColor: "var(--border-subtle)" }}>
                    <div style={{ color: "var(--text-muted)" }}>Missing ORCID</div>
                    <div className="text-xl font-bold mt-1">
                      {quality.completeness?.missing_orcid ?? 0}
                    </div>
                  </div>
                  <div className="p-3 rounded border" style={{ borderColor: "var(--border-subtle)" }}>
                    <div style={{ color: "var(--text-muted)" }}>Missing Biography</div>
                    <div className="text-xl font-bold mt-1">
                      {quality.completeness?.missing_biography ?? 0}
                    </div>
                  </div>
                  <div className="p-3 rounded border" style={{ borderColor: "var(--border-subtle)" }}>
                    <div style={{ color: "var(--text-muted)" }}>Zero Publications</div>
                    <div className="text-xl font-bold mt-1">
                      {quality.completeness?.zero_publications ?? 0}
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* 16. AUDIT LOGS */}
          {activeModule === "audit" && (
            <div className="brd-card p-6">
              <h2 className="text-xl font-bold mb-4">Immutable Governance Audit Trail</h2>
              <div className="space-y-2 text-xs">
                {audits.map((a) => (
                  <div
                    key={a.id}
                    className="p-2.5 rounded border flex flex-wrap items-center justify-between gap-2"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <div>
                      <span className="font-mono font-bold">{a.action}</span> ·{" "}
                      <span>{a.entity_type}</span> ({String(a.entity_id).slice(0, 12)})
                      <div style={{ color: "var(--text-muted)" }}>
                        Actor: {a.actor_email || "pipeline"} ({a.actor_role || "system"})
                      </div>
                    </div>
                    <span className="font-mono" style={{ color: "var(--text-muted)" }}>
                      {formatDateShort(a.created_at)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* 17. USERS, ROLES & MFA */}
          {activeModule === "users" && (
            <div className="space-y-6">
              {/* Privileged TOTP MFA Enrollment */}
              <div className="brd-card p-6 space-y-4">
                <h2 className="text-xl font-bold">
                  Privileged Account Two-Factor Authentication (TOTP MFA)
                </h2>
                {currentUser.mfa_enabled ? (
                  <div className="brd-badge brd-badge-verified">
                    TOTP Multi-Factor Authentication is active on your account.
                  </div>
                ) : (
                  <div className="space-y-3 text-sm">
                    <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                      Privileged administrative roles should enroll a TOTP authenticator app.
                    </p>
                    {!mfaSetupInfo ? (
                      <button
                        type="button"
                        onClick={async () => {
                          const res = await apiFetch<any>("/auth/mfa/setup", { method: "POST" }, token);
                          setMfaSetupInfo(res);
                        }}
                        className="brd-btn-secondary text-xs"
                      >
                        Generate TOTP Secret
                      </button>
                    ) : (
                      <div className="p-4 rounded border space-y-3" style={{ borderColor: "var(--border-subtle)" }}>
                        <div className="text-xs">
                          Secret Key: <code className="font-mono font-bold">{mfaSetupInfo.secret}</code>
                        </div>
                        <div className="flex gap-2">
                          <input
                            value={mfaEnableCode}
                            onChange={(e) => setMfaEnableCode(e.target.value)}
                            placeholder="Enter 6-digit code from app"
                            className="brd-input font-mono text-xs"
                          />
                          <button
                            type="button"
                            onClick={async () => {
                              const res = await apiFetch<any>(
                                "/auth/mfa/enable",
                                {
                                  method: "POST",
                                  body: JSON.stringify({ otp_code: mfaEnableCode }),
                                },
                                token
                              );
                              window.localStorage.setItem("brd-admin-token", res.access_token);
                              setToken(res.access_token);
                              setCurrentUser({ ...currentUser, mfa_enabled: true });
                              setNotice({ ok: true, text: "MFA enabled successfully!" });
                            }}
                            className="brd-btn-primary text-xs shrink-0"
                          >
                            Verify &amp; Enable MFA
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Create Role-Scoped User */}
              <div className="brd-card p-6 space-y-4">
                <h3 className="text-lg font-bold">Create Role-Based User Account</h3>
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    try {
                      await apiFetch<any>(
                        "/admin/users",
                        { method: "POST", body: JSON.stringify(newUser) },
                        token
                      );
                      setNotice({ ok: true, text: `Created user ${newUser.email}` });
                      setNewUser({ email: "", full_name: "", password: "", role: "verification_editor" });
                      loadModuleData("users", token);
                    } catch (err) {
                      setNotice({ ok: false, text: err instanceof Error ? err.message : "Failed" });
                    }
                  }}
                  className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 text-sm"
                >
                  <input
                    required
                    type="email"
                    placeholder="User Email"
                    value={newUser.email}
                    onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
                    className="brd-input"
                  />
                  <input
                    required
                    placeholder="Full Name"
                    value={newUser.full_name}
                    onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })}
                    className="brd-input"
                  />
                  <input
                    required
                    type="password"
                    minLength={8}
                    placeholder="Initial Password (min 8 chars)"
                    value={newUser.password}
                    onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
                    className="brd-input"
                  />
                  <select
                    value={newUser.role}
                    onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}
                    className="brd-select"
                  >
                    <option value="super_admin">Super Administrator</option>
                    <option value="data_admin">Data Administrator</option>
                    <option value="verification_editor">Verification Editor</option>
                    <option value="institution_manager">Institution Manager</option>
                    <option value="content_editor">Content Editor</option>
                    <option value="researcher">Researcher</option>
                  </select>
                  <div className="sm:col-span-2">
                    <button type="submit" className="brd-btn-primary">
                      Create User
                    </button>
                  </div>
                </form>

                <div className="pt-4 space-y-2 text-xs">
                  {usersList.map((u) => (
                    <div
                      key={u.id}
                      className="p-2.5 rounded border flex items-center justify-between"
                      style={{ borderColor: "var(--border-subtle)" }}
                    >
                      <span>
                        <strong>{u.full_name}</strong> ({u.email})
                      </span>
                      <span className="font-mono brd-tag">{u.role}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* 18. SYSTEM CONFIGURATION */}
          {activeModule === "config" && (
            <div className="brd-card p-6 space-y-4">
              <h2 className="text-xl font-bold">System &amp; Governance Configuration</h2>
              <div className="space-y-4 text-xs">
                {configs.map((cfg) => (
                  <div
                    key={cfg.key}
                    className="p-4 rounded border space-y-2"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <div className="font-mono font-bold text-sm">{cfg.key}</div>
                    <p style={{ color: "var(--text-muted)" }}>{cfg.description}</p>
                    <pre
                      className="p-3 rounded overflow-x-auto font-mono text-[11px]"
                      style={{ backgroundColor: "var(--bg-subtle)" }}
                    >
                      {JSON.stringify(cfg.value, null, 2)}
                    </pre>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
