import Link from "next/link";
import type { Metadata } from "next";
import { Info } from "lucide-react";
import { apiFetch, INSTITUTION_CATEGORY_LABELS } from "@/lib/api";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "National Research Analytics",
  description:
    "Transparent research intelligence metrics on Bangladesh's institutional distribution, disciplinary capacity, geographic coverage, and scholarly publications.",
};

export default async function AnalyticsPage() {
  const stats = await apiFetch<any>("/statistics").catch(() => null);
  const counts = stats?.database_counts || {};
  const ref = stats?.national_reference_context || {};
  const byCategory: any[] = stats?.by_institution_category || [];
  const byDivision: any[] = stats?.by_division || [];
  const byDiscipline: any[] = stats?.by_discipline || [];
  const byDesignation: any[] = stats?.by_designation || [];
  const byInstitution: any[] = stats?.by_institution || [];
  const pubsByYear: any[] = stats?.publications_by_year || [];

  const maxInstCat = Math.max(1, ...byCategory.map((c) => Number(c.institution_count || 0)));
  const maxDivInst = Math.max(1, ...byDivision.map((d) => Number(d.institution_count || 0)));

  return (
    <div className="brd-container py-8 md:py-10 space-y-8">
      <div>
        <h1 className="text-3xl font-bold">National Research Intelligence &amp; Analytics</h1>
        <p className="mt-1 text-sm max-w-3xl" style={{ color: "var(--text-secondary)" }}>
          Empirical distribution of registered institutions, published researchers, designations, and indexed publications across Bangladesh.
        </p>
      </div>

      {/* Mandatory Methodological Separation Banner (Section 14) */}
      <div
        className="brd-card p-4 flex items-start gap-3 text-xs"
        style={{ backgroundColor: "var(--bg-subtle)" }}
      >
        <Info className="h-4 w-4 shrink-0 mt-0.5" style={{ color: "var(--accent-primary)" }} />
        <div style={{ color: "var(--text-secondary)" }}>
          <strong>Methodological Transparency:</strong> All charts and tables below report{" "}
          <strong>actual verified/published database counts</strong> currently indexed in BRD (
          {counts.institutions_registered ?? 0} institutions, {counts.published_researchers ?? 0}{" "}
          published researchers, {counts.publications_indexed ?? 0} publications). External
          national reference denominators (approx. {ref.ugc_listed_public_universities_approx ?? 55}{" "}
          UGC public universities, {ref.ugc_listed_private_universities_approx ?? 115} private
          universities, {ref.ror_indexed_bd_organizations ?? 364} ROR records) are shown solely to
          contextualize ongoing national indexing coverage. BRD does not publish arbitrary
          institutional rankings.
        </div>
      </div>

      {/* Summary KPI Grid */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        {[
          { label: "Published Researchers", val: counts.published_researchers ?? 0 },
          { label: "Fully Verified Profiles", val: counts.verified_researchers ?? 0 },
          { label: "Partially Verified (ORCID)", val: counts.partially_verified_researchers ?? 0 },
          { label: "Registered Institutions", val: counts.institutions_registered ?? 0 },
          { label: "Indexed Publications", val: counts.publications_indexed ?? 0 },
        ].map((kpi) => (
          <div key={kpi.label} className="brd-card p-4">
            <div className="text-xs" style={{ color: "var(--text-muted)" }}>
              {kpi.label}
            </div>
            <div className="mt-1 font-serif text-2xl font-bold tabular-nums">
              {kpi.val}
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-7">
        {/* Institutional Coverage by Category */}
        <section className="brd-card p-6">
          <h2 className="text-xl font-bold mb-4">
            Institutional Coverage by Category
          </h2>
          <div className="space-y-3">
            {byCategory.map((row) => {
              const pct = Math.max(
                4,
                Math.round((Number(row.institution_count) / maxInstCat) * 100)
              );
              return (
                <div key={row.category} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium">
                      {INSTITUTION_CATEGORY_LABELS[row.category] || row.category}
                    </span>
                    <span className="tabular-nums" style={{ color: "var(--text-muted)" }}>
                      {row.institution_count} inst. · {row.researcher_count} researchers
                    </span>
                  </div>
                  <div
                    className="h-2 rounded-full overflow-hidden"
                    style={{ backgroundColor: "var(--bg-subtle)" }}
                  >
                    <div
                      className="h-full rounded-full"
                      style={{
                        width: `${pct}%`,
                        backgroundColor: "var(--accent-primary)",
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Geographic Distribution across 8 Administrative Divisions */}
        <section className="brd-card p-6">
          <h2 className="text-xl font-bold mb-4">
            Geographic Distribution by Division
          </h2>
          <div className="space-y-3">
            {byDivision.map((row) => {
              const pct = Math.max(
                4,
                Math.round((Number(row.institution_count) / maxDivInst) * 100)
              );
              return (
                <div key={row.division} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <Link
                      href={`/institutions?division=${encodeURIComponent(row.division)}`}
                      className="font-medium hover:underline"
                    >
                      {row.division} Division
                    </Link>
                    <span className="tabular-nums" style={{ color: "var(--text-muted)" }}>
                      {row.institution_count} institutions · {row.researcher_count} researchers
                    </span>
                  </div>
                  <div
                    className="h-2 rounded-full overflow-hidden"
                    style={{ backgroundColor: "var(--bg-subtle)" }}
                  >
                    <div
                      className="h-full rounded-full"
                      style={{
                        width: `${pct}%`,
                        backgroundColor: "var(--accent-primary)",
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Researchers & Publications by Scientific Discipline */}
        <section className="brd-card p-6">
          <h2 className="text-xl font-bold mb-4">
            Coverage by Scientific Discipline
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b" style={{ borderColor: "var(--border-subtle)" }}>
                  <th className="py-2 font-semibold">Discipline</th>
                  <th className="py-2 font-semibold text-right">Researchers</th>
                  <th className="py-2 font-semibold text-right">Publications</th>
                </tr>
              </thead>
              <tbody>
                {byDiscipline.map((d) => (
                  <tr
                    key={d.slug}
                    className="border-b last:border-b-0"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <td className="py-2">
                      <Link
                        href={`/researchers?discipline=${d.slug}`}
                        className="hover:underline font-medium"
                      >
                        {d.name}
                      </Link>
                    </td>
                    <td className="py-2 text-right tabular-nums">{d.researcher_count}</td>
                    <td className="py-2 text-right tabular-nums">{d.publication_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Researchers by Designation & Publications by Year */}
        <section className="brd-card p-6 space-y-6">
          <div>
            <h2 className="text-xl font-bold mb-3">
              Researchers by Academic / Scientific Rank
            </h2>
            {byDesignation.length === 0 ? (
              <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                No published designation records yet.
              </p>
            ) : (
              <div className="space-y-2">
                {byDesignation.map((r) => (
                  <div
                    key={r.slug}
                    className="flex items-center justify-between text-xs py-1 border-b"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <span>{r.name}</span>
                    <span className="font-semibold tabular-nums">{r.researcher_count}</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {pubsByYear.length > 0 && (
            <div>
              <h3 className="text-base font-bold mb-2">
                Indexed Publications by Year
              </h3>
              <div className="grid grid-cols-3 sm:grid-cols-4 gap-2 text-xs">
                {pubsByYear.map((py) => (
                  <div
                    key={py.year}
                    className="p-2 rounded border text-center tabular-nums"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <div className="font-bold">{py.year}</div>
                    <div style={{ color: "var(--text-muted)" }}>{py.count} works</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>

      {/* Indexed Institutional Research Capacity Table */}
      <section className="brd-card p-6">
        <h2 className="text-xl font-bold mb-1">
          Institutional Coverage Summary (Indexed Records)
        </h2>
        <p className="text-xs mb-4" style={{ color: "var(--text-muted)" }}>
          Ordered strictly by currently indexed profiles and mapped organizational units in BRD — not an evaluative ranking of research quality.
        </p>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b" style={{ borderColor: "var(--border-subtle)" }}>
                <th className="py-2.5 font-semibold">Institution</th>
                <th className="py-2.5 font-semibold">Category</th>
                <th className="py-2.5 font-semibold">Division</th>
                <th className="py-2.5 font-semibold text-right">Mapped Units</th>
                <th className="py-2.5 font-semibold text-right">Published Researchers</th>
              </tr>
            </thead>
            <tbody>
              {byInstitution.map((inst) => (
                <tr
                  key={inst.id}
                  className="border-b last:border-b-0"
                  style={{ borderColor: "var(--border-subtle)" }}
                >
                  <td className="py-2.5 font-medium">
                    <Link href={`/institutions/${inst.slug}`} className="hover:underline">
                      {inst.official_name}
                      {inst.short_name ? ` (${inst.short_name})` : ""}
                    </Link>
                  </td>
                  <td className="py-2.5" style={{ color: "var(--text-secondary)" }}>
                    {INSTITUTION_CATEGORY_LABELS[inst.category] || inst.category}
                  </td>
                  <td className="py-2.5">{inst.division}</td>
                  <td className="py-2.5 text-right tabular-nums">{inst.unit_count}</td>
                  <td className="py-2.5 text-right font-semibold tabular-nums">
                    {inst.researcher_count}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
