import Link from "next/link";
import type { Metadata } from "next";
import { Filter, RotateCcw, Search, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { ResearcherCard, ResearcherListItem } from "@/components/ResearcherCard";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Researchers / Academicians",
  description:
    "Browse and filter University of Dhaka faculty (Assistant Professor, Associate Professor, and Professor) with 10 or more scholarly publications.",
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
    "department",
    "category_slug",
    "discipline",
    "has_google_scholar",
    "has_orcid",
    "min_publications",
    "sort_by",
  ]) {
    if (sp[key]) queryParams.set(key, sp[key]!);
  }
  queryParams.set("page", String(page));
  queryParams.set("page_size", "18");

  const [results, categoriesRes, disciplinesRes, departmentsRes] =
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
      apiFetch<{ items: any[] }>("/departments?page_size=100").catch(() => ({
        items: [],
      })),
    ]);

  const activeDisciplines = (disciplinesRes.flat || []).filter(
    (d: any) => Number(d.total_researchers_with_sub ?? d.researcher_count ?? 0) > 0
  );

  const buildPageHref = (targetPage: number) => {
    const p = new URLSearchParams(queryParams.toString());
    p.set("page", String(targetPage));
    return `/researchers?${p.toString()}`;
  };

  return (
    <div className="brd-container py-8 md:py-10">
      <div className="mb-6">
        <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider mb-1" style={{ color: "var(--accent-primary)" }}>
          <ShieldCheck className="h-3.5 w-3.5" />
          Strict Inclusion Filter Active: University of Dhaka · Rank &ge; Assistant Professor · &ge;10 Publications
        </div>
        <h1 className="text-3xl font-bold">Researchers / Academicians</h1>
        <p className="mt-1 text-sm" style={{ color: "var(--text-secondary)" }}>
          Official University of Dhaka faculty profiles displaying Name, Designation, Google Scholar, ORCID iD, and Research Area (Assistant Professor+ with &ge;10 publications).
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-7">
        {/* Faceted Filter Sidebar */}
        <aside className="lg:col-span-1">
          <form
            action="/researchers"
            method="get"
            className="brd-card p-5 space-y-4 text-sm"
          >
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 font-semibold">
                <Filter className="h-4 w-4" />
                Filter Academicians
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
                Name, Research Area, or ORCID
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
                  placeholder="e.g. catalysis, 0000-0002..."
                  className="brd-input !pl-8"
                />
              </div>
            </div>

            <div>
              <label htmlFor="filter-discipline" className="block text-xs font-semibold mb-1">
                Research Field
              </label>
              <select
                id="filter-discipline"
                name="discipline"
                defaultValue={sp.discipline || ""}
                className="brd-select"
              >
                <option value="">All Active Research Fields</option>
                {activeDisciplines.map((d: any) => (
                  <option key={d.id} value={d.slug}>
                    {d.level > 1 ? `↳ ${d.name}` : d.name} ({d.total_researchers_with_sub ?? d.researcher_count})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="filter-cat" className="block text-xs font-semibold mb-1">
                Academic Rank (Asst. Prof+)
              </label>
              <select
                id="filter-cat"
                name="category_slug"
                defaultValue={sp.category_slug || ""}
                className="brd-select"
              >
                <option value="">All Qualifying Ranks</option>
                {(categoriesRes.items || []).map((c: any) => (
                  <option key={c.slug} value={c.slug}>
                    {c.slug === "professor-emeritus" ? "Professor" : c.name} ({c.researcher_count ?? 0})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="filter-dept" className="block text-xs font-semibold mb-1">
                DU Department
              </label>
              <select
                id="filter-dept"
                name="department"
                defaultValue={sp.department || ""}
                className="brd-select"
              >
                <option value="">All DU Departments ({departmentsRes.items?.length || 0})</option>
                {(departmentsRes.items || []).map((u: any) => (
                  <option key={u.id} value={u.name}>
                    {u.name} ({u.researcher_count ?? 0})
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label htmlFor="filter-scholar" className="block text-xs font-semibold mb-1">
                  Google Scholar
                </label>
                <select
                  id="filter-scholar"
                  name="has_google_scholar"
                  defaultValue={sp.has_google_scholar || ""}
                  className="brd-select"
                >
                  <option value="">Any</option>
                  <option value="true">Has Scholar</option>
                </select>
              </div>
              <div>
                <label htmlFor="filter-orcid" className="block text-xs font-semibold mb-1">
                  ORCID iD
                </label>
                <select
                  id="filter-orcid"
                  name="has_orcid"
                  defaultValue={sp.has_orcid || ""}
                  className="brd-select"
                >
                  <option value="">Any</option>
                  <option value="true">Has ORCID</option>
                </select>
              </div>
            </div>

            <div>
              <label htmlFor="filter-min-pubs" className="block text-xs font-semibold mb-1">
                Minimum Publications
              </label>
              <select
                id="filter-min-pubs"
                name="min_publications"
                defaultValue={sp.min_publications || "10"}
                className="brd-select"
              >
                <option value="10">At least 10 publications (Default)</option>
                <option value="20">At least 20 publications</option>
                <option value="35">At least 35 publications</option>
                <option value="50">50+ publications</option>
              </select>
            </div>

            <div>
              <label htmlFor="filter-sort" className="block text-xs font-semibold mb-1">
                Sort Order
              </label>
              <select
                id="filter-sort"
                name="sort_by"
                defaultValue={sp.sort_by || "publications"}
                className="brd-select"
              >
                <option value="publications">Most Publications First</option>
                <option value="name">Alphabetical (A–Z)</option>
                <option value="relevance">Search Relevance</option>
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
              <strong>{results.total}</strong> qualifying University of Dhaka faculty
            </span>
            <span className="text-xs font-mono" style={{ color: "var(--text-muted)" }}>
              Lecturers &amp; &lt;10-publication profiles excluded
            </span>
          </div>

          {results.items.length === 0 ? (
            <div className="brd-card p-10 text-center">
              <h2 className="font-serif text-xl font-bold">
                No Matching Qualifying Faculty Found
              </h2>
              <p
                className="mt-2 text-sm max-w-md mx-auto"
                style={{ color: "var(--text-secondary)" }}
              >
                Try resetting one of your active filters or selecting a broader Research Field.
              </p>
              <div className="mt-5">
                <Link href="/researchers" className="brd-btn-secondary">
                  Reset All Filters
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
