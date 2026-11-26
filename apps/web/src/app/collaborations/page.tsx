import Link from "next/link";
import type { Metadata } from "next";
import { Globe2, Network } from "lucide-react";
import { apiFetch } from "@/lib/api";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Research Collaborations & Co-Authorship Networks",
  description:
    "Explore verified domestic co-authorship links and international scientific collaboration countries across indexed Bangladeshi publications.",
};

export default async function CollaborationsPage() {
  const data = await apiFetch<{
    coauthor_edges: any[];
    international_partner_countries: any[];
  }>("/collaborations").catch(() => ({
    coauthor_edges: [],
    international_partner_countries: [],
  }));

  const edges = data.coauthor_edges || [];
  const countries = data.international_partner_countries || [];
  const maxCountryPubs = Math.max(1, ...countries.map((c) => Number(c.publication_count || 0)));

  return (
    <div className="brd-container py-8 md:py-10 space-y-10">
      <div>
        <h1 className="text-3xl font-bold">
          Scientific Collaborations &amp; Co-Authorship Intelligence
        </h1>
        <p className="mt-1 text-sm max-w-3xl" style={{ color: "var(--text-secondary)" }}>
          Derived strictly from verified co-authored publications and institutional affiliation metadata in the BRD publication database.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-7">
        {/* Domestic Co-Authorship Links */}
        <section className="brd-card p-6">
          <h2 className="text-xl font-bold mb-2 flex items-center gap-2">
            <Network className="h-5 w-5" style={{ color: "var(--accent-primary)" }} />
            Indexed Co-Authorship Bridges
          </h2>
          <p className="text-xs mb-4" style={{ color: "var(--text-muted)" }}>
            Pairs of published BRD researchers sharing verified peer-reviewed works.
          </p>

          {edges.length === 0 ? (
            <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
              As additional researchers from shared multi-author papers are verified and published, domestic co-authorship edges populate automatically here.
            </p>
          ) : (
            <div className="space-y-3">
              {edges.map((edge, idx) => (
                <div
                  key={idx}
                  className="p-3 rounded border flex items-center justify-between gap-3 text-sm"
                  style={{ borderColor: "var(--border-subtle)" }}
                >
                  <div>
                    <Link
                      href={`/researchers/${edge.researcher_a_slug}`}
                      className="font-semibold hover:underline"
                    >
                      {edge.researcher_a_name}
                    </Link>{" "}
                    <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                      ({edge.inst_a_short || edge.inst_a_name})
                    </span>
                    {" ↔ "}
                    <Link
                      href={`/researchers/${edge.researcher_b_slug}`}
                      className="font-semibold hover:underline"
                    >
                      {edge.researcher_b_name}
                    </Link>{" "}
                    <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                      ({edge.inst_b_short || edge.inst_b_name})
                    </span>
                  </div>
                  <span className="brd-tag tabular-nums shrink-0">
                    {edge.shared_publications} joint works
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* International Collaboration Partner Countries */}
        <section className="brd-card p-6">
          <h2 className="text-xl font-bold mb-2 flex items-center gap-2">
            <Globe2 className="h-5 w-5" style={{ color: "var(--accent-primary)" }} />
            International Research Partner Countries
          </h2>
          <p className="text-xs mb-4" style={{ color: "var(--text-muted)" }}>
            Co-author affiliation countries observed on Bangladesh-affiliated publications.
          </p>

          {countries.length === 0 ? (
            <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
              No international co-affiliation metadata indexed yet.
            </p>
          ) : (
            <div className="space-y-3">
              {countries.map((c) => {
                const pct = Math.max(
                  6,
                  Math.round((Number(c.publication_count) / maxCountryPubs) * 100)
                );
                return (
                  <div key={c.country_code} className="space-y-1">
                    <div className="flex items-center justify-between text-xs font-medium">
                      <span className="font-mono">{c.country_code}</span>
                      <span className="tabular-nums">
                        {c.publication_count} collaborative works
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
          )}
        </section>
      </div>
    </div>
  );
}
