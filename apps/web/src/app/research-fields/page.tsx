import Link from "next/link";
import type { Metadata } from "next";
import { apiFetch } from "@/lib/api";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Scientific Discipline Taxonomy",
  description:
    "Hierarchical scientific discipline taxonomy covering biological, medical, agricultural, environmental, marine, engineering, computing, and social sciences in Bangladesh.",
};

export default async function ResearchFieldsPage() {
  const data = await apiFetch<{ total_disciplines: number; tree: any[] }>(
    "/disciplines"
  ).catch(() => ({ total_disciplines: 0, tree: [] }));

  return (
    <div className="brd-container py-8 md:py-10">
      <div className="mb-8">
        <h1 className="text-3xl font-bold">Scientific Discipline Taxonomy</h1>
        <p className="mt-1 text-sm max-w-3xl" style={{ color: "var(--text-secondary)" }}>
          Hierarchical, multi-disciplinary classification of research fields ({data.total_disciplines} active parent and specialist disciplines) with indexed keywords and alternative scholarly nomenclature.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {data.tree.map((parent) => (
          <section key={parent.id} className="brd-card p-6 flex flex-col justify-between">
            <div>
              <div className="flex items-start justify-between gap-3">
                <Link
                  href={`/researchers?discipline=${parent.slug}`}
                  className="font-serif text-xl font-bold hover:underline"
                >
                  {parent.name}
                </Link>
                <span className="brd-tag tabular-nums">
                  {parent.total_researchers_with_sub ?? parent.researcher_count ?? 0} researchers
                </span>
              </div>

              <p className="mt-2 text-sm" style={{ color: "var(--text-secondary)" }}>
                {parent.description}
              </p>

              {/* Subdisciplines */}
              {parent.subdisciplines && parent.subdisciplines.length > 0 && (
                <div className="mt-4 pt-3 border-t" style={{ borderColor: "var(--border-subtle)" }}>
                  <div className="text-xs font-semibold uppercase tracking-wider mb-2" style={{ color: "var(--text-muted)" }}>
                    Specialized Subdisciplines
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {parent.subdisciplines.map((sub: any) => (
                      <Link
                        key={sub.id}
                        href={`/researchers?discipline=${sub.slug}`}
                        className="brd-tag font-medium hover:underline"
                        style={{
                          backgroundColor: "var(--accent-soft)",
                          color: "var(--accent-soft-fg)",
                        }}
                      >
                        {sub.name} ({sub.researcher_count ?? 0})
                      </Link>
                    ))}
                  </div>
                </div>
              )}

              {/* Indexed Keywords */}
              {parent.keywords && parent.keywords.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {parent.keywords.slice(0, 6).map((kw: string) => (
                    <Link
                      key={kw}
                      href={`/researchers?q=${encodeURIComponent(kw)}`}
                      className="text-[11px] px-2 py-0.5 rounded border hover:underline"
                      style={{
                        borderColor: "var(--border-subtle)",
                        color: "var(--text-muted)",
                      }}
                    >
                      #{kw}
                    </Link>
                  ))}
                </div>
              )}
            </div>

            <div className="mt-4 pt-3 border-t flex items-center justify-between text-xs" style={{ borderColor: "var(--border-subtle)" }}>
              <Link
                href={`/publications?discipline=${parent.slug}`}
                className="hover:underline"
                style={{ color: "var(--text-muted)" }}
              >
                {parent.publication_count ?? 0} indexed publications
              </Link>
              <Link
                href={`/researchers?discipline=${parent.slug}`}
                className="font-semibold hover:underline"
                style={{ color: "var(--accent-primary)" }}
              >
                Discover Specialists →
              </Link>
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
