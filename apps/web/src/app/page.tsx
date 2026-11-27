import Link from "next/link";
import {
  ArrowRight,
  BookOpen,
  Building2,
  FlaskConical,
  Layers,
  Search,
  Users,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { ResearcherCard, ResearcherListItem } from "@/components/ResearcherCard";
import { InstitutionCard, InstitutionListItem } from "@/components/InstitutionCard";
import { HomeAnalyticsDashboard } from "@/components/HomeAnalyticsDashboard";

export const dynamic = "force-dynamic";

const DISCOVERY_EXAMPLES = [
  { label: "Computer Science & AI", discipline: "computer-science-and-ai" },
  { label: "Engineering", discipline: "engineering" },
  { label: "Biological Sciences", discipline: "biological-sciences" },
  { label: "Pharmaceutical Sciences", discipline: "pharmaceutical-sciences" },
  { label: "Chemistry", discipline: "chemistry" },
  { label: "Fisheries & Aquaculture", discipline: "fisheries-and-aquaculture" },
];

export default async function HomePage() {
  const [statsData, institutionsData] = await Promise.all([
    apiFetch<any>("/statistics").catch(() => null),
    apiFetch<any>("/institutions?page_size=6").catch(() => ({ items: [] })),
  ]);

  const counts = statsData?.database_counts || {};
  const featuredProfiles: ResearcherListItem[] =
    statsData?.recently_verified_profiles || [];
  const activeInstitutions: InstitutionListItem[] =
    institutionsData?.items || [];

  return (
    <div>
      {/* Hero & Discovery Header */}
      <section
        className="border-b py-10 md:py-14"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-subtle)",
        }}
      >
        <div className="brd-container">
          <div className="max-w-3xl">
            <div
              className="text-xs font-semibold uppercase tracking-widest mb-2"
              style={{ color: "var(--accent-primary)" }}
            >
              University of Dhaka Initial Launch · Extensible Academic Platform
            </div>
            <h1 className="text-3xl sm:text-4xl md:text-[2.5rem] font-bold tracking-tight">
              Bangladesh Research Directory &amp; Faculty Analytics
            </h1>
            <p
              className="mt-3.5 text-base sm:text-lg leading-relaxed"
              style={{ color: "var(--text-secondary)" }}
            >
              Explore verified <strong>University of Dhaka (DU)</strong> academicians holding the rank of{" "}
              <strong>Assistant Professor, Associate Professor, or Professor</strong> with at least{" "}
              <strong>10 peer-reviewed scholarly publications</strong>, organized across Research Fields and departments.
            </p>
          </div>

          {/* Search Form */}
          <form
            action="/researchers"
            method="get"
            className="mt-6 max-w-3xl"
            role="search"
          >
            <div className="flex flex-col sm:flex-row gap-2.5">
              <div className="relative flex-1">
                <Search
                  className="h-4 w-4 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                  style={{ color: "var(--text-muted)" }}
                />
                <input
                  id="global-discovery-search"
                  name="q"
                  type="search"
                  placeholder="Search DU faculty by name, research field, department, or ORCID iD..."
                  className="brd-input !pl-10 !py-3 text-base"
                />
              </div>
              <button
                type="submit"
                id="btn-global-search-submit"
                className="brd-btn-primary !py-3 !px-6 text-sm shrink-0"
              >
                Search Academicians
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
              <span style={{ color: "var(--text-muted)" }}>Browse Research Fields:</span>
              {DISCOVERY_EXAMPLES.map((ex) => (
                <Link
                  key={ex.discipline}
                  href={`/researchers?discipline=${encodeURIComponent(ex.discipline)}`}
                  className="brd-tag hover:underline"
                >
                  {ex.label}
                </Link>
              ))}
            </div>
          </form>

          {/* Summary KPI Metrics (Strictly Filtered Cohort) */}
          <div className="mt-9 grid grid-cols-2 lg:grid-cols-4 gap-4">
            <Link href="/researchers" className="brd-card brd-card-interactive p-4 block">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                  Qualifying DU Faculty
                </span>
                <Users className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
              </div>
              <div className="mt-1.5 font-serif text-2xl sm:text-3xl font-bold font-mono tabular-nums">
                {counts.published_researchers ?? 0}
              </div>
              <div className="mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                Asst. Prof+ &amp; &ge;10 publications
              </div>
            </Link>

            <Link href="/research-fields" className="brd-card brd-card-interactive p-4 block">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                  Active Research Fields
                </span>
                <Layers className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
              </div>
              <div className="mt-1.5 font-serif text-2xl sm:text-3xl font-bold font-mono tabular-nums">
                {counts.active_research_fields ?? 0}
              </div>
              <div className="mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                Top-level scientific disciplines
              </div>
            </Link>

            <div className="brd-card p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                  Scholarly Publications
                </span>
                <BookOpen className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
              </div>
              <div className="mt-1.5 font-serif text-2xl sm:text-3xl font-bold font-mono tabular-nums">
                {(counts.publications_indexed ?? 0).toLocaleString()}
              </div>
              <div className="mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                Avg {counts.avg_publications_per_faculty ?? 0} pubs per faculty
              </div>
            </div>

            <Link href="/institutions" className="brd-card brd-card-interactive p-4 block">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                  DU Departments &amp; Units
                </span>
                <FlaskConical className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
              </div>
              <div className="mt-1.5 font-serif text-2xl sm:text-3xl font-bold font-mono tabular-nums">
                {counts.departments_and_units ?? 0}
              </div>
              <div className="mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                {counts.institutions_registered ?? 1} active institution (DU)
              </div>
            </Link>
          </div>
        </div>
      </section>

      {/* Interactive Home Page Analytical Dashboard */}
      <section className="brd-container mt-10" aria-label="Faculty Analytical Dashboard">
        <HomeAnalyticsDashboard
          totalResearchers={counts.published_researchers ?? 0}
          totalPublications={counts.publications_indexed ?? 0}
          byDiscipline={statsData?.by_discipline || []}
          byPrimaryDiscipline={statsData?.by_primary_discipline || []}
          byDesignation={statsData?.by_designation || []}
          byDepartment={statsData?.by_department || []}
          byPublicationBracket={statsData?.by_publication_bracket || []}
        />
      </section>

      {/* High-Output Qualifying University of Dhaka Academicians */}
      <section className="brd-container mt-12">
        <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
          <div>
            <h2 className="text-2xl font-bold">Featured University of Dhaka Academicians</h2>
            <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
              Qualifying senior faculty profiles meeting Assistant Professor+ rank and &ge;10 indexed publications.
            </p>
          </div>
          <Link href="/researchers" className="brd-btn-secondary">
            All {counts.published_researchers ?? ""} Researchers / Academicians
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>

        {featuredProfiles.length === 0 ? (
          <div className="brd-card p-8 text-center text-sm" style={{ color: "var(--text-muted)" }}>
            No qualifying faculty profiles found.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {featuredProfiles.map((item) => (
              <ResearcherCard key={item.id} item={item} />
            ))}
          </div>
        )}
      </section>

      {/* Institutional Scope Summary */}
      <section className="brd-container mt-12">
        <div className="flex flex-wrap items-end justify-between gap-4 mb-5">
          <div>
            <h2 className="text-2xl font-bold">Active Institutional Scope</h2>
            <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
              Initial launch covers the University of Dhaka (DU), with an extensible ROR-backed institutional architecture ready to onboard additional universities.
            </p>
          </div>
          <Link href="/institutions" className="brd-btn-secondary">
            Explore Institutions Tab
            <Building2 className="h-4 w-4" />
          </Link>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {activeInstitutions.map((inst) => (
            <InstitutionCard key={inst.id} item={inst} />
          ))}
        </div>
      </section>
    </div>
  );
}
