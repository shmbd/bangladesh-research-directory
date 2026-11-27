import Link from "next/link";
import type { Metadata } from "next";
import { Building2, Layers, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { InstitutionCard, InstitutionListItem } from "@/components/InstitutionCard";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Institutions",
  description:
    "Participating universities in the Bangladesh Research Directory — launching with the University of Dhaka (DU) on an extensible national institutional schema.",
};

export default async function InstitutionsPage() {
  const [data, deptsData] = await Promise.all([
    apiFetch<{
      page: number;
      total: number;
      total_pages: number;
      items: InstitutionListItem[];
    }>("/institutions?page_size=24").catch(() => ({
      page: 1,
      total: 0,
      total_pages: 1,
      items: [],
    })),
    apiFetch<{ total: number; items: any[] }>("/departments?page_size=60").catch(() => ({
      total: 0,
      items: [],
    })),
  ]);

  return (
    <div className="brd-container py-8 md:py-10">
      <div className="mb-7">
        <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider mb-1" style={{ color: "var(--accent-primary)" }}>
          <Building2 className="h-3.5 w-3.5" />
          Initial Institutional Scope &amp; Extensible Registry
        </div>
        <h1 className="text-3xl font-bold">Institutions</h1>
        <p className="mt-1.5 text-sm max-w-3xl" style={{ color: "var(--text-secondary)" }}>
          For the initial launch, the directory indexes qualifying faculty exclusively from the{" "}
          <strong>University of Dhaka (DU)</strong> (Assistant Professor or higher with &ge;10 publications).
          The underlying ROR-verified database schema remains extensible so additional public and private universities can be enabled in subsequent phases.
        </p>
      </div>

      {/* Active Institutions Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {data.items.map((item) => (
          <InstitutionCard key={item.id} item={item} />
        ))}

        {/* Extensibility Architecture Card */}
        <div
          className="brd-card p-6 flex flex-col justify-between"
          style={{ backgroundColor: "var(--bg-subtle)" }}
        >
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--accent-primary)" }}>
              <ShieldCheck className="h-4 w-4" />
              Multi-University Extensibility
            </div>
            <h2 className="mt-2 font-serif text-xl font-bold">
              Ready for Phase-2 University Onboarding
            </h2>
            <p className="mt-2 text-sm" style={{ color: "var(--text-secondary)" }}>
              295 additional ROR-verified Bangladeshi institutions are staged in the registry schema and can be promoted to active visibility while enforcing the identical Assistant Professor+ and &ge;10 publication inclusion standard.
            </p>
          </div>
          <div className="mt-5 pt-4 border-t text-xs flex items-center justify-between" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
            <span>Active Institutions: {data.total}</span>
            <Link href="/researchers" className="font-semibold hover:underline" style={{ color: "var(--accent-primary)" }}>
              Browse Qualifying DU Faculty →
            </Link>
          </div>
        </div>
      </div>

      {/* University of Dhaka Departments & Institutes Breakdown */}
      {deptsData.items && deptsData.items.length > 0 && (
        <section className="mt-12">
          <div className="flex flex-wrap items-end justify-between gap-3 mb-5">
            <div>
              <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--accent-primary)" }}>
                <Layers className="h-3.5 w-3.5" />
                University of Dhaka Organizational Units
              </div>
              <h2 className="text-2xl font-bold mt-0.5">
                Indexed DU Departments &amp; Institutes ({deptsData.total})
              </h2>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
            {deptsData.items.map((unit: any) => (
              <Link
                key={unit.id}
                href={`/researchers?department=${encodeURIComponent(unit.name)}`}
                className="brd-card brd-card-interactive p-4 flex items-center justify-between gap-3"
              >
                <div className="min-w-0">
                  <div className="font-medium text-sm truncate">{unit.name}</div>
                  {unit.discipline_name && (
                    <div className="text-xs mt-0.5 truncate" style={{ color: "var(--text-muted)" }}>
                      {unit.discipline_name}
                    </div>
                  )}
                </div>
                <span className="brd-tag shrink-0 font-mono tabular-nums">
                  {unit.researcher_count ?? 0} faculty
                </span>
              </Link>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
