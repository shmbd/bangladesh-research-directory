import Link from "next/link";
import type { Metadata } from "next";
import { ExternalLink, Search } from "lucide-react";
import { apiFetch } from "@/lib/api";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Scholarly Publications",
  description:
    "Search deduplicated peer-reviewed journal articles, reviews, books, and conference proceedings affiliated with Bangladeshi researchers and institutions.",
};

interface PublicationsPageProps {
  searchParams: Promise<Record<string, string | undefined>>;
}

export default async function PublicationsPage({
  searchParams,
}: PublicationsPageProps) {
  const sp = await searchParams;
  const page = Math.max(1, Number(sp.page || "1"));
  const params = new URLSearchParams();
  for (const k of ["q", "year", "publication_type", "discipline", "international_only"]) {
    if (sp[k]) params.set(k, sp[k]!);
  }
  params.set("page", String(page));
  params.set("page_size", "20");

  const [data, discData] = await Promise.all([
    apiFetch<{ page: number; total: number; total_pages: number; items: any[] }>(
      `/publications?${params.toString()}`
    ).catch(() => ({ page: 1, total: 0, total_pages: 1, items: [] })),
    apiFetch<{ flat: any[] }>("/disciplines").catch(() => ({ flat: [] })),
  ]);

  return (
    <div className="brd-container py-8 md:py-10">
      <div className="mb-6">
        <h1 className="text-3xl font-bold">Scholarly Publication Database</h1>
        <p className="mt-1 text-sm" style={{ color: "var(--text-secondary)" }}>
          Deduplicated peer-reviewed works retrieved via Crossref, PubMed, ORCID, and OpenAlex ({data.total} indexed works). Historical publication affiliations are preserved separately from current employment.
        </p>
      </div>

      <form
        action="/publications"
        method="get"
        className="brd-card p-4 mb-7 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3"
      >
        <div className="lg:col-span-2 relative">
          <Search
            className="h-4 w-4 absolute left-3 top-1/2 -translate-y-1/2"
            style={{ color: "var(--text-muted)" }}
          />
          <input
            name="q"
            defaultValue={sp.q || ""}
            placeholder="Search title, abstract, journal, or DOI (10.xxxx/...)..."
            className="brd-input !pl-9"
          />
        </div>

        <select
          name="discipline"
          defaultValue={sp.discipline || ""}
          className="brd-select"
        >
          <option value="">All Research Fields</option>
          {(discData.flat || []).map((d: any) => (
            <option key={d.id} value={d.slug}>
              {d.name}
            </option>
          ))}
        </select>

        <select
          name="publication_type"
          defaultValue={sp.publication_type || ""}
          className="brd-select"
        >
          <option value="">All Publication Types</option>
          <option value="journal_article">Journal Article</option>
          <option value="review">Review</option>
          <option value="conference_paper">Conference Paper</option>
          <option value="book_chapter">Book Chapter</option>
          <option value="book">Book</option>
        </select>

        <div className="flex gap-2">
          <button type="submit" className="brd-btn-primary flex-1">
            Search
          </button>
          <Link href="/publications" className="brd-btn-secondary">
            Reset
          </Link>
        </div>
      </form>

      <div className="space-y-4">
        {data.items.map((pub) => (
          <article key={pub.id} className="brd-card p-5">
            <div className="flex flex-wrap items-center gap-2 text-xs mb-1.5" style={{ color: "var(--text-muted)" }}>
              {pub.publication_year && (
                <span className="font-bold tabular-nums">{pub.publication_year}</span>
              )}
              <span className="brd-tag">{pub.publication_type.replace(/_/g, " ")}</span>
              {pub.discipline_name && (
                <span
                  className="brd-tag"
                  style={{
                    backgroundColor: "var(--accent-soft)",
                    color: "var(--accent-soft-fg)",
                  }}
                >
                  {pub.discipline_name}
                </span>
              )}
              {pub.journal_name && <span>· {pub.journal_name}</span>}
              <span className="uppercase text-[10px]">Source: {pub.source_provider}</span>
            </div>

            <h2 className="font-serif text-lg font-bold">
              {pub.landing_page_url ? (
                <a
                  href={pub.landing_page_url}
                  target="_blank"
                  rel="noreferrer"
                  className="hover:underline inline-flex items-center gap-1.5"
                >
                  {pub.title}
                  <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                </a>
              ) : (
                pub.title
              )}
            </h2>

            {pub.abstract && (
              <p
                className="mt-2 text-xs line-clamp-3 leading-relaxed"
                style={{ color: "var(--text-secondary)" }}
              >
                {pub.abstract}
              </p>
            )}

            <div className="mt-3 pt-2.5 border-t flex flex-wrap items-center justify-between gap-2 text-xs" style={{ borderColor: "var(--border-subtle)" }}>
              <div className="flex flex-wrap items-center gap-3 font-mono" style={{ color: "var(--text-muted)" }}>
                {pub.doi && <span>DOI: {pub.doi}</span>}
                {pub.pmid && <span>PMID: {pub.pmid}</span>}
                {pub.citation_count > 0 && <span>Citations: {pub.citation_count}</span>}
              </div>

              {pub.linked_researchers && pub.linked_researchers.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span style={{ color: "var(--text-muted)" }}>BRD Profile(s):</span>
                  {pub.linked_researchers.map((lr: any) => (
                    <Link
                      key={lr.id}
                      href={`/researchers/${lr.slug}`}
                      className="font-semibold hover:underline"
                      style={{ color: "var(--accent-primary)" }}
                    >
                      {lr.full_name}
                    </Link>
                  ))}
                </div>
              )}
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
