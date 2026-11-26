import Link from "next/link";
import { BookOpen, Building2, MapPin } from "lucide-react";
import { VerificationBadge } from "./VerificationBadge";

export interface ResearcherListItem {
  id: string;
  slug: string;
  full_name: string;
  current_designation?: string | null;
  category_name?: string | null;
  institution_name?: string | null;
  institution_short_name?: string | null;
  institution_slug?: string | null;
  department_name?: string | null;
  primary_discipline_name?: string | null;
  research_interests?: string[];
  orcid?: string | null;
  city?: string | null;
  division?: string | null;
  publication_count?: number;
  verification_status?: string;
  last_verified_at?: string | null;
}

export function ResearcherCard({ item }: { item: ResearcherListItem }) {
  const interests = (item.research_interests || []).slice(0, 3);

  return (
    <article className="brd-card brd-card-interactive p-5 flex flex-col justify-between gap-4">
      <div>
        <div className="flex items-start justify-between gap-3">
          <div>
            <Link
              href={`/researchers/${item.slug}`}
              className="font-serif text-lg font-bold hover:underline"
            >
              {item.full_name}
            </Link>
            <p
              className="text-sm font-medium mt-0.5"
              style={{ color: "var(--text-secondary)" }}
            >
              {item.current_designation || item.category_name || "Researcher"}
            </p>
          </div>
          <VerificationBadge status={item.verification_status} />
        </div>

        <div
          className="mt-3 space-y-1.5 text-sm"
          style={{ color: "var(--text-secondary)" }}
        >
          {item.institution_name && (
            <div className="flex items-start gap-2">
              <Building2 className="h-4 w-4 mt-0.5 shrink-0" style={{ color: "var(--text-muted)" }} />
              {item.institution_slug ? (
                <Link
                  href={`/institutions/${item.institution_slug}`}
                  className="hover:underline font-medium"
                >
                  {item.institution_name}
                  {item.institution_short_name ? ` (${item.institution_short_name})` : ""}
                </Link>
              ) : (
                <span>{item.institution_name}</span>
              )}
            </div>
          )}

          {item.department_name && (
            <div className="text-xs pl-6" style={{ color: "var(--text-muted)" }}>
              {item.department_name}
            </div>
          )}

          {(item.city || item.division) && (
            <div className="flex items-center gap-2 text-xs" style={{ color: "var(--text-muted)" }}>
              <MapPin className="h-3.5 w-3.5 shrink-0" />
              <span>
                {[item.city, item.division ? `${item.division} Division` : null]
                  .filter(Boolean)
                  .join(", ")}
              </span>
            </div>
          )}
        </div>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {item.primary_discipline_name && (
            <span
              className="brd-tag font-medium"
              style={{
                backgroundColor: "var(--accent-soft)",
                color: "var(--accent-soft-fg)",
                borderColor: "transparent",
              }}
            >
              {item.primary_discipline_name}
            </span>
          )}
          {interests.map((tag) => (
            <span key={tag} className="brd-tag">
              {tag.length > 38 ? `${tag.slice(0, 36)}…` : tag}
            </span>
          ))}
        </div>
      </div>

      <div
        className="pt-3 border-t flex items-center justify-between gap-2 text-xs"
        style={{
          borderColor: "var(--border-subtle)",
          color: "var(--text-muted)",
        }}
      >
        <div className="flex items-center gap-3 tabular-nums">
          <span className="inline-flex items-center gap-1">
            <BookOpen className="h-3.5 w-3.5" />
            {item.publication_count ?? 0} publications
          </span>
          {item.orcid && (
            <span className="font-mono text-[11px] px-1.5 py-0.5 rounded border" style={{ borderColor: "var(--border-subtle)" }}>
              ORCID {item.orcid}
            </span>
          )}
        </div>
        <Link
          href={`/researchers/${item.slug}`}
          className="font-semibold hover:underline"
          style={{ color: "var(--accent-primary)" }}
        >
          View Profile →
        </Link>
      </div>
    </article>
  );
}
