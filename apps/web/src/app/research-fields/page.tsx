import Link from "next/link";
import type { Metadata } from "next";
import { apiFetch } from "@/lib/api";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Research Fields",
  description:
    "Scientific Research Fields in the Bangladesh Research Directory showing qualifying University of Dhaka faculty counts (Assistant Professor+ with >= 10 publications).",
};

export default async function ResearchFieldsPage() {
  const data = await apiFetch<{ total_disciplines: number; tree: any[] }>(
    "/disciplines"
  ).catch(() => ({ total_disciplines: 0, tree: [] }));

  const activeFields = (data.tree || []).filter(
    (p) => Number(p.total_researchers_with_sub ?? p.researcher_count ?? 0) > 0
  );
  const upcomingFields = (data.tree || []).filter(
    (p) => Number(p.total_researchers_with_sub ?? p.researcher_count ?? 0) === 0
  );

  return (
    <div className="brd-container py-8 md:py-10">
      <div className="mb-8">
        <h1 className="text-3xl font-bold">Research Fields</h1>
        <p className="mt-1.5 text-sm max-w-3xl" style={{ color: "var(--text-secondary)" }}>
          Distribution of qualifying <strong>University of Dhaka (DU)</strong> faculty (Assistant Professor or higher with &ge;10 publications) across{" "}
          <strong>{activeFields.length}</strong> active Research Fields. Click any field or specialist subdiscipline to view its researchers.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {activeFields.map((parent) => (
          <section key={parent.id} className="brd-card p-6 flex flex-col justify-between">
            <div>
              <div className="flex items-start justify-between gap-3">
                <Link
                  href={`/researchers?discipline=${parent.slug}`}
                  className="font-serif text-xl font-bold hover:underline"
                >
                  {parent.name}
                </Link>
                <span
                  className="brd-tag font-mono tabular-nums font-semibold shrink-0"
                  style={{
                    backgroundColor: "var(--accent-soft)",
                    color: "var(--accent-soft-fg)",
                  }}
                >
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
                    Specialist Subdisciplines
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {parent.subdisciplines.map((sub: any) => (
                      <Link
                        key={sub.id}
                        href={`/researchers?discipline=${sub.slug}`}
                        className="brd-tag font-medium hover:underline"
                      >
                        {sub.name} ({sub.researcher_count ?? 0})
                      </Link>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="mt-4 pt-3 border-t flex items-center justify-between text-xs" style={{ borderColor: "var(--border-subtle)" }}>
              <span className="font-mono tabular-nums" style={{ color: "var(--text-muted)" }}>
                {parent.publication_count ?? 0} indexed publications
              </span>
              <Link
                href={`/researchers?discipline=${parent.slug}`}
                className="font-semibold hover:underline"
                style={{ color: "var(--accent-primary)" }}
              >
                View Faculty in {parent.name} →
              </Link>
            </div>
          </section>
        ))}
      </div>

      {upcomingFields.length > 0 && (
        <section className="mt-10 pt-8 border-t" style={{ borderColor: "var(--border-subtle)" }}>
          <h2 className="text-base font-bold" style={{ color: "var(--text-secondary)" }}>
            Additional Taxonomy Fields Ready for Expansion ({upcomingFields.length})
          </h2>
          <div className="mt-3 flex flex-wrap gap-2">
            {upcomingFields.map((f) => (
              <span key={f.id} className="brd-tag text-xs" style={{ color: "var(--text-muted)" }}>
                {f.name} (0)
              </span>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
