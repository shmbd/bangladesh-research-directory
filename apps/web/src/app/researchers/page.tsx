import Link from "next/link";
import type { Metadata } from "next";
import { Filter, RotateCcw, Search } from "lucide-react";
import {
  apiFetch,
  BANGLADESH_DIVISIONS,
  INSTITUTION_CATEGORY_LABELS,
} from "@/lib/api";
import { ResearcherCard, ResearcherListItem } from "@/components/ResearcherCard";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Researchers Directory",
  description:
    "Search and filter verified scientists, university faculty, scientific officers, and researchers across Bangladesh by institution, discipline, designation, and ORCID.",
};

interface SearchParamsProps {
  searchParams: Promise<Record<string, string | undefined>>;
}

export default async function ResearchersDirectoryPage({
  searchParams,
}: SearchParamsProps) {
  const sp = await searchParams;
  const page = Math.max(1, Number(sp.page || "1"));

  const queryParams = new URLSearchParams();
  for (const key of [
    "q",
    "institution_id",
    "institution_category",
    "department",
    "category_slug",
    "discipline",
    "division",
    "verification_status",
    "has_orcid",
    "publication_year",
    "sort_by",
  ]) {
    if (sp[key]) queryParams.set(key, sp[key]!);
  }
  queryParams.set("page", String(page));
  queryParams.set("page_size", "18");

  const [results, categoriesRes, disciplinesRes, institutionsRes] =
    await Promise.all([
      apiFetch<{
        page: number;
        total: number;
        total_pages: number;
        items: ResearcherListItem[];
      }>(`/researchers?${queryParams.toString()}`).catch(() => ({
        page: 1,
        total: 0,
        total_pages: 1,
        items: [],
      })),
      apiFetch<{ items: any[] }>("/categories").catch(() => ({ items: [] })),
      apiFetch<{ flat: any[] }>("/disciplines").catch(() => ({ flat: [] })),
      apiFetch<{ items: any[] }>("/institutions?page_size=100").catch(() => ({
        items: [],
      })),
    ]);

  const buildPageHref = (targetPage: number) => {
    const p = new URLSearchParams(queryParams.toString());
    p.set("page", String(targetPage));
    return `/researchers?${p.toString()}`;
  };

  return (
    <div className="brd-container py-8 md:py-10">
      <div className="mb-6">
        <h1 className="text-3xl font-bold">Researcher Directory</h1>
        <p className="mt-1 text-sm" style={{ color: "var(--text-secondary)" }}>
          Search across published researchers, professors, scientific officers, postdoctoral fellows, and doctoral investigators in Bangladesh.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-7">
        {/* Multi-Faceted Filter Sidebar */}
        <aside className="lg:col-span-1">
          <form
            action="/researchers"
            method="get"
            className="brd-card p-5 space-y-4 text-sm"
          >
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 font-semibold">
                <Filter className="h-4 w-4" />
                Advanced Filters
              </span>
              <Link
                href="/researchers"
                className="inline-flex items-center gap-1 text-xs hover:underline"
                style={{ color: "var(--text-muted)" }}
              >
                <RotateCcw className="h-3 w-3" />
                Reset
              </Link>
            </div>

            <div>
              <label htmlFor="filter-q" className="block text-xs font-semibold mb-1">
                Keyword, Name, or ORCID
              </label>
              <div className="relative">
                <Search
                  className="h-3.5 w-3.5 absolute left-3 top-1/2 -translate-y-1/2"
                  style={{ color: "var(--text-muted)" }}
                />
                <input
                  id="filter-q"
                  name="q"
                  defaultValue={sp.q || ""}
                  placeholder="e.g. probiotics, 0000-0002..."
                  className="brd-input !pl-8"
                />
              </div>
            </div>

            <div>
              <label htmlFor="filter-discipline" className="block text-xs font-semibold mb-1">
                Research Discipline
              </label>
              <select
                id="filter-discipline"
                name="discipline"
                defaultValue={sp.discipline || ""}
                className="brd-select"
              >
                <option value="">All Scientific Disciplines</option>
                {(disciplinesRes.flat || []).map((d: any) => (
                  <option key={d.id} value={d.slug}>
                    {d.level > 1 ? `↳ ${d.name}` : d.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="filter-inst" className="block text-xs font-semibold mb-1">
                Institution
              </label>
              <select
                id="filter-inst"
                name="institution_id"
                defaultValue={sp.institution_id || ""}
                className="brd-select"
              >
                <option value="">All Registered Institutions</option>
                {(institutionsRes.items || []).map((inst: any) => (
                  <option key={inst.id} value={inst.id}>
                    {inst.short_name ? `${inst.short_name} — ${inst.official_name}` : inst.official_name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="filter-inst-cat" className="block text-xs font-semibold mb-1">
                Institution Category
              </label>
              <select
                id="filter-inst-cat"
                name="institution_category"
                defaultValue={sp.institution_category || ""}
                className="brd-select"
              >
                <option value="">All 9 Categories</option>
                {Object.entries(INSTITUTION_CATEGORY_LABELS).map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="filter-dept" className="block text-xs font-semibold mb-1">
                Department / Division
              </label>
              <input
                id="filter-dept"
                name="department"
                defaultValue={sp.department || ""}
                placeholder="e.g. Microbiology, CSE"
                className="brd-input"
              />
            </div>

            <div>
              <label htmlFor="filter-cat" className="block text-xs font-semibold mb-1">
                Designation Category
              </label>
              <select
                id="filter-cat"
                name="category_slug"
                defaultValue={sp.category_slug || ""}
                className="brd-select"
              >
                <option value="">All 22 Researcher Ranks</option>
                {(categoriesRes.items || []).map((c: any) => (
                  <option key={c.slug} value={c.slug}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label htmlFor="filter-div" className="block text-xs font-semibold mb-1">
                  Division
                </label>
                <select
                  id="filter-div"
                  name="division"
                  defaultValue={sp.division || ""}
                  className="brd-select"
                >
                  <option value="">All</option>
                  {BANGLADESH_DIVISIONS.map((div) => (
                    <option key={div} value={div}>
                      {div}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="filter-year" className="block text-xs font-semibold mb-1">
                  Pub. Year
                </label>
                <input
                  id="filter-year"
                  name="publication_year"
                  type="number"
                  min={1971}
                  max={2030}
                  defaultValue={sp.publication_year || ""}
                  placeholder="2025"
                  className="brd-input"
                />
              </div>
            </div>

            <div>
              <label htmlFor="filter-verif" className="block text-xs font-semibold mb-1">
                Verification Status
              </label>
              <select
                id="filter-verif"
                name="verification_status"
                defaultValue={sp.verification_status || ""}
                className="brd-select"
              >
                <option value="">All Published Statuses</option>
                <option value="verified">Verified (Official Directory)</option>
                <option value="partially_verified">Partially Verified (ORCID/Registry)</option>
                <option value="unverified">Unverified</option>
              </select>
            </div>

            <div>
              <label htmlFor="filter-orcid" className="block text-xs font-semibold mb-1">
                Persistent Identifier
              </label>
              <select
                id="filter-orcid"
                name="has_orcid"
                defaultValue={sp.has_orcid || ""}
                className="brd-select"
              >
                <option value="">Any Identifier</option>
                <option value="true">Has Verified ORCID iD</option>
              </select>
            </div>

            <div>
              <label htmlFor="filter-sort" className="block text-xs font-semibold mb-1">
                Sort Order
              </label>
              <select
                id="filter-sort"
                name="sort_by"
                defaultValue={sp.sort_by || "relevance"}
                className="brd-select"
              >
                <option value="relevance">Verification &amp; Relevance</option>
                <option value="publications">Indexed Publications</option>
                <option value="verified_recent">Recently Verified</option>
                <option value="name">Alphabetical (A–Z)</option>
              </select>
            </div>

            <button
              type="submit"
              id="btn-apply-researcher-filters"
              className="brd-btn-primary w-full"
            >
              Apply Filters
            </button>
          </form>
        </aside>

        {/* Results Grid */}
        <section className="lg:col-span-3">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="tabular-nums font-medium">
              Showing <strong>{results.items.length}</strong> of{" "}
              <strong>{results.total}</strong> published researcher profiles
            </span>
            <Link
              href="/claim"
              className="text-xs font-semibold hover:underline"
              style={{ color: "var(--accent-primary)" }}
            >
              Missing your profile? Submit or claim here →
            </Link>
          </div>

          {results.items.length === 0 ? (
            <div className="brd-card p-10 text-center">
              <h2 className="font-serif text-xl font-bold">
                No Matching Published Profiles Found
              </h2>
              <p
                className="mt-2 text-sm max-w-md mx-auto"
                style={{ color: "var(--text-secondary)" }}
              >
                Try broadening your filter criteria, removing publication year constraints,
                or searching by parent discipline.
              </p>
              <div className="mt-5">
                <Link href="/researchers" className="brd-btn-secondary">
                  Clear All Filters
                </Link>
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              {results.items.map((item) => (
                <ResearcherCard key={item.id} item={item} />
              ))}
            </div>
          )}

          {/* Pagination */}
          {results.total_pages > 1 && (
            <div className="mt-8 flex items-center justify-between border-t pt-4" style={{ borderColor: "var(--border-subtle)" }}>
              {page > 1 ? (
                <Link href={buildPageHref(page - 1)} className="brd-btn-secondary">
                  ← Previous
                </Link>
              ) : (
                <span />
              )}
              <span className="text-xs tabular-nums" style={{ color: "var(--text-muted)" }}>
                Page {results.page} of {results.total_pages}
              </span>
              {page < results.total_pages ? (
                <Link href={buildPageHref(page + 1)} className="brd-btn-secondary">
                  Next →
                </Link>
              ) : (
                <span />
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
