import Link from "next/link";
import {
  ArrowRight,
  BookOpen,
  Building2,
  CheckCircle2,
  FlaskConical,
  Search,
  ShieldCheck,
  Users,
} from "lucide-react";
import { apiFetch, INSTITUTION_CATEGORY_LABELS } from "@/lib/api";
import { ResearcherCard, ResearcherListItem } from "@/components/ResearcherCard";
import { InstitutionCard, InstitutionListItem } from "@/components/InstitutionCard";

export const dynamic = "force-dynamic";

const DISCOVERY_EXAMPLES = [
  { label: "Microbiology & Probiotics", q: "microbiology probiotics" },
  { label: "Antimicrobial Resistance", q: "antimicrobial resistance" },
  { label: "Agricultural Genomics", q: "agricultural genomics rice" },
  { label: "Epidemiology & Dengue", q: "epidemiology dengue cholera" },
  { label: "Marine Biotechnology", q: "marine biotechnology bay of bengal" },
  { label: "AI & Machine Learning", q: "artificial intelligence machine learning" },
];

export default async function HomePage() {
  const [statsData, disciplinesData, institutionsData, publicationsData] =
    await Promise.all([
      apiFetch<any>("/statistics").catch(() => null),
      apiFetch<any>("/disciplines").catch(() => ({ tree: [] })),
      apiFetch<any>("/institutions?page_size=6").catch(() => ({ items: [] })),
      apiFetch<any>("/publications?page_size=5").catch(() => ({ items: [] })),
    ]);

  const counts = statsData?.database_counts || {};
  const refContext = statsData?.national_reference_context || {};
  const recentProfiles: ResearcherListItem[] =
    statsData?.recently_verified_profiles || [];
  const topDisciplines = (disciplinesData?.tree || []).slice(0, 12);
  const featuredInstitutions: InstitutionListItem[] =
    institutionsData?.items || [];
  const featuredPubs = publicationsData?.items || [];

  return (
    <div>
      {/* Hero & Global Research Discovery Section */}
      <section
        className="border-b py-12 md:py-16"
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
              National Research Intelligence Platform
            </div>
            <h1 className="text-3xl sm:text-4xl md:text-[2.65rem] font-bold tracking-tight">
              Discover Bangladesh&apos;s Scientists, Researchers, Institutions &amp; Scholarly Output
            </h1>
            <p
              className="mt-4 text-base sm:text-lg leading-relaxed"
              style={{ color: "var(--text-secondary)" }}
            >
              An evidence-verified, open scholarly directory connecting universities,
              national research institutes, medical centres, laboratories, and active
              research personnel across all eight divisions of Bangladesh.
            </p>
          </div>

          {/* Prominent Global Search Form */}
          <form
            action="/researchers"
            method="get"
            className="mt-7 max-w-3xl"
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
                  placeholder="Search researchers, expertise, ORCID, institutions, or topics (e.g., antimicrobial resistance)..."
                  className="brd-input !pl-10 !py-3 text-base"
                />
              </div>
              <button
                type="submit"
                id="btn-global-search-submit"
                className="brd-btn-primary !py-3 !px-6 text-sm shrink-0"
              >
                Search Directory
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
              <span style={{ color: "var(--text-muted)" }}>Discovery queries:</span>
              {DISCOVERY_EXAMPLES.map((ex) => (
                <Link
                  key={ex.q}
                  href={`/researchers?q=${encodeURIComponent(ex.q)}`}
                  className="brd-tag hover:underline"
                >
                  {ex.label}
                </Link>
              ))}
            </div>
          </form>

          {/* National Database Coverage Bar (Actual DB Counts vs Reference Context) */}
          <div className="mt-10 grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="brd-card p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                  Registered Institutions
                </span>
                <Building2 className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
              </div>
              <div className="mt-1.5 font-serif text-2xl sm:text-3xl font-bold tabular-nums">
                {counts.institutions_registered ?? 0}
              </div>
              <div className="mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                ROR &amp; charter-verified across 9 categories
              </div>
            </div>

            <div className="brd-card p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                  Published Researchers
                </span>
                <Users className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
              </div>
              <div className="mt-1.5 font-serif text-2xl sm:text-3xl font-bold tabular-nums">
                {counts.published_researchers ?? 0}
              </div>
              <div className="mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                {counts.verified_researchers ?? 0} fully verified ·{" "}
                {counts.partially_verified_researchers ?? 0} ORCID-verified
              </div>
            </div>

            <div className="brd-card p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                  Indexed Publications
                </span>
                <BookOpen className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
              </div>
              <div className="mt-1.5 font-serif text-2xl sm:text-3xl font-bold tabular-nums">
                {counts.publications_indexed ?? 0}
              </div>
              <div className="mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                Deduplicated via DOI, PMID &amp; ORCID
              </div>
            </div>

            <div className="brd-card p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                  Departments &amp; Units
                </span>
                <FlaskConical className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
              </div>
              <div className="mt-1.5 font-serif text-2xl sm:text-3xl font-bold tabular-nums">
                {counts.departments_and_units ?? 0}
              </div>
              <div className="mt-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                Ref. national scope: ~{(refContext.ugc_listed_public_universities_approx || 55) + (refContext.ugc_listed_private_universities_approx || 115)} UGC universities
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Recently Verified / Published Researcher Profiles */}
      <section className="brd-container mt-12">
        <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
          <div>
            <h2 className="text-2xl font-bold">Recently Verified &amp; Indexed Researchers</h2>
            <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
              Profiles published following persistent identifier and institutional source checks.
            </p>
          </div>
          <Link href="/researchers" className="brd-btn-secondary">
            Explore All Researchers
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>

        {recentProfiles.length === 0 ? (
          <div className="brd-card p-8 text-center text-sm" style={{ color: "var(--text-muted)" }}>
            No published researcher profiles yet. Approve staged candidates in the Admin Console to publish records.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {recentProfiles.map((item) => (
              <ResearcherCard key={item.id} item={item} />
            ))}
          </div>
        )}
      </section>

      {/* Scientific Discipline Taxonomy Explorer */}
      <section className="brd-container mt-14">
        <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
          <div>
            <h2 className="text-2xl font-bold">Scientific Discipline Explorer</h2>
            <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
              Hierarchical research taxonomy spanning life sciences, medicine, agriculture, engineering, and humanities.
            </p>
          </div>
          <Link href="/research-fields" className="brd-btn-secondary">
            Full Taxonomy ({disciplinesData?.total_disciplines ?? 30} Fields) →
          </Link>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
          {topDisciplines.map((disc: any) => (
            <Link
              key={disc.id}
              href={`/researchers?discipline=${disc.slug}`}
              className="brd-card brd-card-interactive p-4 flex flex-col justify-between"
            >
              <div>
                <h3 className="font-serif text-base font-bold">{disc.name}</h3>
                <p
                  className="text-xs mt-1 line-clamp-2"
                  style={{ color: "var(--text-muted)" }}
                >
                  {disc.description}
                </p>
              </div>
              <div
                className="mt-3 pt-2.5 border-t flex items-center justify-between text-xs tabular-nums"
                style={{
                  borderColor: "var(--border-subtle)",
                  color: "var(--text-secondary)",
                }}
              >
                <span>{disc.total_researchers_with_sub ?? disc.researcher_count ?? 0} researchers</span>
                <span>{(disc.subdisciplines || []).length} subfields</span>
              </div>
            </Link>
          ))}
        </div>
      </section>

      {/* Institutional Registry Highlights & 9 Categories */}
      <section className="brd-container mt-14">
        <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
          <div>
            <h2 className="text-2xl font-bold">National Institutional Registry</h2>
            <p className="text-sm mt-1" style={{ color: "var(--text-secondary)" }}>
              Universities, government research institutes, medical centres, and specialized organizations across Bangladesh.
            </p>
          </div>
          <Link href="/institutions" className="brd-btn-secondary">
            Browse All {counts.institutions_registered ?? ""} Institutions →
          </Link>
        </div>

        {/* Category Filter Chips */}
        <div className="mb-6 flex flex-wrap gap-2">
          {Object.entries(INSTITUTION_CATEGORY_LABELS).map(([slug, label]) => (
            <Link
              key={slug}
              href={`/institutions?category=${slug}`}
              className="brd-tag py-1.5 px-3 text-xs font-medium hover:underline"
            >
              {label}
            </Link>
          ))}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {featuredInstitutions.map((inst) => (
            <InstitutionCard key={inst.id} item={inst} />
          ))}
        </div>
      </section>

      {/* Featured Peer-Reviewed Publications & Governance Callout */}
      <section className="brd-container mt-14 grid grid-cols-1 lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-2xl font-bold">Indexed Scholarly Publications</h2>
            <Link
              href="/publications"
              className="text-sm font-semibold hover:underline"
              style={{ color: "var(--accent-primary)" }}
            >
              All Publications →
            </Link>
          </div>

          <div className="space-y-3">
            {featuredPubs.map((pub: any) => (
              <article key={pub.id} className="brd-card p-4">
                <div className="flex flex-wrap items-center gap-2 text-xs mb-1" style={{ color: "var(--text-muted)" }}>
                  {pub.publication_year && (
                    <span className="font-semibold tabular-nums">{pub.publication_year}</span>
                  )}
                  {pub.journal_name && <span>· {pub.journal_name}</span>}
                  {pub.discipline_name && (
                    <span className="brd-tag">{pub.discipline_name}</span>
                  )}
                </div>
                <h3 className="font-serif text-base font-bold">
                  {pub.landing_page_url ? (
                    <a
                      href={pub.landing_page_url}
                      target="_blank"
                      rel="noreferrer"
                      className="hover:underline"
                    >
                      {pub.title}
                    </a>
                  ) : (
                    pub.title
                  )}
                </h3>
                {pub.doi && (
                  <div className="mt-1.5 font-mono text-xs" style={{ color: "var(--text-muted)" }}>
                    DOI: {pub.doi}
                  </div>
                )}
              </article>
            ))}
          </div>
        </div>

        {/* Verification & Self-Registration Callout */}
        <aside className="brd-card p-6 flex flex-col justify-between">
          <div>
            <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--accent-primary)" }}>
              <ShieldCheck className="h-4 w-4" />
              Evidence-Based Governance
            </div>
            <h2 className="mt-2 text-xl font-bold">
              Transparent Verification Standards
            </h2>
            <p className="mt-2.5 text-sm" style={{ color: "var(--text-secondary)" }}>
              Every record in the Bangladesh Research Directory distinguishes between
              direct institutional verification, persistent scholarly registry matching,
              and unverified candidates:
            </p>
            <ul className="mt-4 space-y-2.5 text-xs" style={{ color: "var(--text-secondary)" }}>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" style={{ color: "var(--accent-primary)" }} />
                <span>
                  <strong>No Auto-Publish:</strong> Automated collectors stage candidate records for editorial review rather than overwriting live affiliations.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" style={{ color: "var(--accent-primary)" }} />
                <span>
                  <strong>Historical Preservation:</strong> Career transitions add new appointments without erasing prior affiliations.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" style={{ color: "var(--accent-primary)" }} />
                <span>
                  <strong>Publication Separation:</strong> Historical paper affiliations never automatically override current employment.
                </span>
              </li>
            </ul>
          </div>

          <div className="mt-6 pt-5 border-t space-y-2.5" style={{ borderColor: "var(--border-subtle)" }}>
            <Link href="/claim" className="brd-btn-primary w-full">
              Claim or Submit Researcher Profile
            </Link>
            <Link href="/about" className="brd-btn-secondary w-full">
              Read Verification Methodology
            </Link>
          </div>
        </aside>
      </section>
    </div>
  );
}
