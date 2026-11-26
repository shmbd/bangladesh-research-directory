import Link from "next/link";
import type { Metadata } from "next";
import { FlaskConical, Users } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { VerificationBadge } from "@/components/VerificationBadge";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Research Groups & Laboratories",
  description:
    "Discover university-affiliated research groups, specialized laboratories, and collaborative investigative teams in Bangladesh.",
};

export default async function ResearchGroupsPage() {
  const [groupsRes, deptsRes] = await Promise.all([
    apiFetch<{ items: any[] }>("/research-groups").catch(() => ({ items: [] })),
    apiFetch<{ items: any[] }>("/departments?unit_type=laboratory&page_size=30").catch(() => ({
      items: [],
    })),
  ]);

  const groups = groupsRes.items || [];
  const labs = deptsRes.items || [];

  return (
    <div className="brd-container py-8 md:py-10 space-y-10">
      <div>
        <h1 className="text-3xl font-bold">Research Groups &amp; Specialized Laboratories</h1>
        <p className="mt-1 text-sm max-w-3xl" style={{ color: "var(--text-secondary)" }}>
          Active research groups, thematic investigation teams, and institutional laboratories documented in the Bangladesh Research Directory.
        </p>
      </div>

      <section>
        <h2 className="text-xl font-bold mb-4 flex items-center gap-2">
          <Users className="h-5 w-5" style={{ color: "var(--accent-primary)" }} />
          Registered Research Groups ({groups.length})
        </h2>
        {groups.length === 0 ? (
          <div className="brd-card p-6 text-sm" style={{ color: "var(--text-muted)" }}>
            Research groups can be registered via the Admin Console (Module 14: Research Group Management) and linked to lead investigators and institutional laboratories.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {groups.map((g) => (
              <article key={g.id} className="brd-card p-5 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-serif text-lg font-bold">{g.name}</h3>
                  <VerificationBadge status={g.verification_status} />
                </div>
                <p className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                  <Link href={`/institutions/${g.institution_slug}`} className="hover:underline">
                    {g.institution_name}
                  </Link>
                  {g.unit_name ? ` · ${g.unit_name}` : ""}
                </p>
                {g.description && (
                  <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                    {g.description}
                  </p>
                )}
                <div className="pt-2 border-t flex items-center justify-between text-xs" style={{ borderColor: "var(--border-subtle)" }}>
                  <span>
                    {g.lead_researcher_name ? `Lead: ${g.lead_researcher_name}` : "Collaborative Group"}
                  </span>
                  <span className="tabular-nums">{g.member_count ?? 0} members</span>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section>
        <h2 className="text-xl font-bold mb-4 flex items-center gap-2">
          <FlaskConical className="h-5 w-5" style={{ color: "var(--accent-primary)" }} />
          Indexed Institutional Laboratories ({labs.length})
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {labs.map((lab) => (
            <div key={lab.id} className="brd-card p-4">
              <div className="brd-tag text-[10px] uppercase font-semibold mb-2">
                Laboratory
              </div>
              <div className="font-serif font-bold">{lab.name}</div>
              <div className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
                <Link href={`/institutions/${lab.institution_slug}`} className="hover:underline">
                  {lab.institution_name}
                </Link>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
