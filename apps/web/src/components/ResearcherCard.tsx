import Link from "next/link";
import { BookOpen, Building2, ExternalLink } from "lucide-react";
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
  google_scholar_url?: string | null;
  institutional_profile_url?: string | null;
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
        {/* Name & Designation */}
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
              {item.current_designation || item.category_name || "Faculty Member"}
            </p>
          </div>
          <VerificationBadge status={item.verification_status} />
        </div>

        {/* Department & Institution */}
        <div
          className="mt-2.5 space-y-1 text-xs"
          style={{ color: "var(--text-secondary)" }}
        >
          <div className="flex items-start gap-1.5">
            <Building2 className="h-3.5 w-3.5 mt-0.5 shrink-0" style={{ color: "var(--text-muted)" }} />
            <span>
              {item.department_name ? `${item.department_name} · ` : ""}
              <strong style={{ color: "var(--text-primary)" }}>
                {item.institution_short_name || item.institution_name || "University of Dhaka"}
              </strong>
            </span>
          </div>
        </div>

        {/* Research Area */}
        <div className="mt-3">
          <div className="text-[11px] font-semibold uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
            Research Area
          </div>
          <div className="flex flex-wrap gap-1.5">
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
                {tag.length > 42 ? `${tag.slice(0, 40)}…` : tag}
              </span>
            ))}
          </div>
        </div>

        {/* Google Scholar & ORCID iD Direct Links */}
        <div className="mt-3.5 flex flex-wrap items-center gap-2 text-xs">
          {item.google_scholar_url ? (
            <a
              href={item.google_scholar_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border font-medium hover:underline"
              style={{
                borderColor: "var(--border-strong)",
                color: "var(--accent-primary)",
                backgroundColor: "var(--bg-subtle)",
              }}
            >
              Google Scholar
              <ExternalLink className="h-3 w-3" />
            </a>
          ) : (
            <span
              className="inline-flex items-center px-2 py-0.5 rounded border text-[11px]"
              style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}
            >
              Google Scholar: —
            </span>
          )}

          {item.orcid ? (
            <a
              href={`https://orcid.org/${item.orcid}`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border font-mono text-[11px] font-medium hover:underline"
              style={{
                borderColor: "var(--border-strong)",
                color: "var(--accent-primary)",
                backgroundColor: "var(--bg-subtle)",
              }}
            >
              ORCID: {item.orcid}
              <ExternalLink className="h-3 w-3" />
            </a>
          ) : (
            <span
              className="inline-flex items-center px-2 py-0.5 rounded border font-mono text-[11px]"
              style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}
            >
              ORCID: —
            </span>
          )}
        </div>
      </div>

      <div
        className="pt-3 border-t flex items-center justify-between gap-2 text-xs"
        style={{
          borderColor: "var(--border-subtle)",
          color: "var(--text-muted)",
        }}
      >
        <span className="inline-flex items-center gap-1 font-mono tabular-nums font-medium" style={{ color: "var(--text-secondary)" }}>
          <BookOpen className="h-3.5 w-3.5" />
          {item.publication_count ?? 0} publications
        </span>
        <Link
          href={`/researchers/${item.slug}`}
          className="font-semibold hover:underline"
          style={{ color: "var(--accent-primary)" }}
        >
          Full Profile →
        </Link>
      </div>
    </article>
  );
}
