import Link from "next/link";
import type { Metadata } from "next";
import { Search } from "lucide-react";
import {
  apiFetch,
  BANGLADESH_DIVISIONS,
  INSTITUTION_CATEGORY_LABELS,
} from "@/lib/api";
import { InstitutionCard, InstitutionListItem } from "@/components/InstitutionCard";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Institutional Registry",
  description:
    "National registry of public and private universities, agricultural and medical institutions, government research institutes, and specialized research centres in Bangladesh.",
};

interface InstitutionsPageProps {
  searchParams: Promise<Record<string, string | undefined>>;
}

export default async function InstitutionsPage({
  searchParams,
}: InstitutionsPageProps) {
  const sp = await searchParams;
  const page = Math.max(1, Number(sp.page || "1"));

  const params = new URLSearchParams();
  for (const k of ["q", "category", "division", "verification_status", "has_researchers"]) {
    if (sp[k]) params.set(k, sp[k]!);
  }
  params.set("page", String(page));
  params.set("page_size", "24");

  const data = await apiFetch<{
    page: number;
    total: number;
    total_pages: number;
    items: InstitutionListItem[];
  }>(`/institutions?${params.toString()}`).catch(() => ({
    page: 1,
    total: 0,
    total_pages: 1,
    items: [],
  }));

  const buildPageHref = (p: number) => {
    const next = new URLSearchParams(params.toString());
    next.set("page", String(p));
    return `/institutions?${next.toString()}`;
  };

  return (
    <div className="brd-container py-8 md:py-10">
      <div className="mb-6">
        <h1 className="text-3xl font-bold">National Institutional Registry</h1>
        <p className="mt-1 text-sm" style={{ color: "var(--text-secondary)" }}>
          Comprehensive registry of {data.total} verified universities, research institutes, medical institutions, and affiliated centres in Bangladesh.
        </p>
      </div>

      {/* Filter Bar */}
      <form
        action="/institutions"
        method="get"
        className="brd-card p-4 mb-7 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3"
      >
        <div className="lg:col-span-2 relative">
          <Search
            className="h-4 w-4 absolute left-3 top-1/2 -translate-y-1/2"
            style={{ color: "var(--text-muted)" }}
          />
          <input
            id="inst-search-q"
            name="q"
            defaultValue={sp.q || ""}
            placeholder="Search official name, acronym (BUET, DU, icddr,b, BARI)..."
            className="brd-input !pl-9"
          />
        </div>

        <select
          id="inst-filter-category"
          name="category"
          defaultValue={sp.category || ""}
          className="brd-select"
        >
          <option value="">All 9 Institutional Categories</option>
          {Object.entries(INSTITUTION_CATEGORY_LABELS).map(([k, label]) => (
            <option key={k} value={k}>
              {label}
            </option>
          ))}
        </select>

        <select
          id="inst-filter-division"
          name="division"
          defaultValue={sp.division || ""}
          className="brd-select"
        >
          <option value="">All 8 Divisions</option>
          {BANGLADESH_DIVISIONS.map((d) => (
            <option key={d} value={d}>
              {d} Division
            </option>
          ))}
        </select>

        <div className="flex gap-2">
          <button type="submit" className="brd-btn-primary flex-1">
            Filter
          </button>
          <Link href="/institutions" className="brd-btn-secondary">
            Reset
          </Link>
        </div>
      </form>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
        {data.items.map((item) => (
          <InstitutionCard key={item.id} item={item} />
        ))}
      </div>

      {data.total_pages > 1 && (
        <div className="mt-8 pt-4 border-t flex items-center justify-between" style={{ borderColor: "var(--border-subtle)" }}>
          {page > 1 ? (
            <Link href={buildPageHref(page - 1)} className="brd-btn-secondary">
              ← Previous
            </Link>
          ) : (
            <span />
          )}
          <span className="text-xs tabular-nums" style={{ color: "var(--text-muted)" }}>
            Page {data.page} of {data.total_pages} ({data.total} institutions)
          </span>
          {page < data.total_pages ? (
            <Link href={buildPageHref(page + 1)} className="brd-btn-secondary">
              Next →
            </Link>
          ) : (
            <span />
          )}
        </div>
      )}
    </div>
  );
}
