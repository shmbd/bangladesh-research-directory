import Link from "next/link";
import { ExternalLink, Globe, Layers, MapPin, Users } from "lucide-react";
import { INSTITUTION_CATEGORY_LABELS } from "@/lib/api";
import { VerificationBadge } from "./VerificationBadge";

export interface InstitutionListItem {
  id: string;
  slug: string;
  official_name: string;
  short_name?: string | null;
  category: string;
  ownership_status?: string;
  official_website?: string | null;
  city?: string | null;
  division?: string | null;
  established_year?: number | null;
  ror_id?: string | null;
  verification_status?: string;
  researcher_count?: number;
  unit_count?: number;
}

export function InstitutionCard({ item }: { item: InstitutionListItem }) {
  return (
    <article className="brd-card brd-card-interactive p-5 flex flex-col justify-between gap-4">
      <div>
        <div className="flex items-start justify-between gap-3">
          <span className="brd-tag text-xs font-semibold">
            {INSTITUTION_CATEGORY_LABELS[item.category] || item.category}
          </span>
          <VerificationBadge status={item.verification_status} />
        </div>

        <h3 className="mt-3 font-serif text-lg font-bold">
          <Link href={`/institutions/${item.slug}`} className="hover:underline">
            {item.official_name}
            {item.short_name ? ` (${item.short_name})` : ""}
          </Link>
        </h3>

        <div
          className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs"
          style={{ color: "var(--text-muted)" }}
        >
          {(item.city || item.division) && (
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3.5 w-3.5" />
              {[item.city, item.division].filter(Boolean).join(", ")}
            </span>
          )}
          {item.established_year && <span>Est. {item.established_year}</span>}
          {item.ror_id && (
            <span className="font-mono text-[11px]">
              ROR: {item.ror_id.replace("https://ror.org/", "")}
            </span>
          )}
        </div>
      </div>

      <div
        className="pt-3 border-t flex items-center justify-between gap-2 text-xs"
        style={{
          borderColor: "var(--border-subtle)",
          color: "var(--text-secondary)",
        }}
      >
        <div className="flex items-center gap-3 tabular-nums">
          <span className="inline-flex items-center gap-1">
            <Users className="h-3.5 w-3.5" />
            {item.researcher_count ?? 0} researchers
          </span>
          <span className="inline-flex items-center gap-1">
            <Layers className="h-3.5 w-3.5" />
            {item.unit_count ?? 0} units
          </span>
        </div>

        <div className="flex items-center gap-3">
          {item.official_website && (
            <a
              href={item.official_website}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 hover:underline"
              title="Official Website"
            >
              <Globe className="h-3.5 w-3.5" />
              <ExternalLink className="h-3 w-3" />
            </a>
          )}
          <Link
            href={`/institutions/${item.slug}`}
            className="font-semibold hover:underline"
            style={{ color: "var(--accent-primary)" }}
          >
            Details →
          </Link>
        </div>
      </div>
    </article>
  );
}
