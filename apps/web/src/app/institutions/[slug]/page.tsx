import Link from "next/link";
import { notFound } from "next/navigation";
import type { Metadata } from "next";
import {
  BookOpen,
  Building2,
  ExternalLink,
  Globe,
  Layers,
  MapPin,
  Users,
} from "lucide-react";
import {
  apiFetch,
  formatDateShort,
  INSTITUTION_CATEGORY_LABELS,
} from "@/lib/api";
import { VerificationBadge } from "@/components/VerificationBadge";
import { ResearcherCard } from "@/components/ResearcherCard";
import { CorrectionModal } from "@/components/CorrectionModal";

export const dynamic = "force-dynamic";

interface InstitutionDetailProps {
  params: Promise<{ slug: string }>;
}

export async function generateMetadata({
  params,
}: InstitutionDetailProps): Promise<Metadata> {
  const { slug } = await params;
  try {
    const data = await apiFetch<any>(`/institutions/${slug}`);
    return {
      title: data.institution.official_name,
      description: `Institutional research profile, faculties, departments, laboratories, researchers, and publications for ${data.institution.official_name} in Bangladesh.`,
    };
  } catch {
    return { title: "Institution Profile" };
  }
}

export default async function InstitutionDetailPage({
  params,
}: InstitutionDetailProps) {
  const { slug } = await params;
  const data = await apiFetch<any>(`/institutions/${slug}`).catch(() => null);
  if (!data || !data.institution) {
    notFound();
  }

  const inst = data.institution;
  const units: any[] = data.organization_units || [];
  const affiliatedCentres: any[] = data.affiliated_centres || [];
  const groups: any[] = data.research_groups || [];
  const researchers: any[] = data.researchers || [];
  const publications: any[] = data.publications || [];

  return (
    <div className="brd-container py-8 md:py-10 space-y-8">
      {/* Header */}
      <section className="brd-card p-6 md:p-8">
        <div className="flex flex-col md:flex-row md:items-start justify-between gap-6">
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="brd-tag font-semibold">
                {INSTITUTION_CATEGORY_LABELS[inst.category] || inst.category}
              </span>
              <VerificationBadge
                status={inst.verification_status}
                verifiedAt={inst.verified_at || inst.last_checked_at}
                showDate
              />
            </div>

            <h1 className="text-3xl md:text-4xl font-bold">
              {inst.official_name}
              {inst.short_name ? ` (${inst.short_name})` : ""}
            </h1>

            {inst.bengali_name && (
              <p className="text-base" style={{ color: "var(--text-secondary)" }}>
                {inst.bengali_name}
              </p>
            )}

            {inst.parent_institution_name && (
              <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                Parent Organization:{" "}
                <Link
                  href={`/institutions/${inst.parent_institution_slug}`}
                  className="font-semibold hover:underline"
                  style={{ color: "var(--accent-primary)" }}
                >
                  {inst.parent_institution_name}
                </Link>
              </p>
            )}

            <div
              className="pt-1 flex flex-wrap items-center gap-x-5 gap-y-1.5 text-xs"
              style={{ color: "var(--text-muted)" }}
            >
              <span className="inline-flex items-center gap-1">
                <MapPin className="h-3.5 w-3.5" />
                {[inst.city, inst.division ? `${inst.division} Division` : null, "Bangladesh"]
                  .filter(Boolean)
                  .join(", ")}
              </span>
              {inst.established_year && <span>Established {inst.established_year}</span>}
              {inst.ownership_status && <span>Ownership: {inst.ownership_status}</span>}
              {inst.ror_id && (
                <a
                  href={inst.ror_id}
                  target="_blank"
                  rel="noreferrer"
                  className="font-mono hover:underline inline-flex items-center gap-1"
                  style={{ color: "var(--accent-primary)" }}
                >
                  ROR: {inst.ror_id.replace("https://ror.org/", "")}
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          </div>

          <div className="flex flex-col sm:flex-row md:flex-col items-stretch sm:items-end gap-2.5 shrink-0">
            {inst.official_website && (
              <a
                href={inst.official_website}
                target="_blank"
                rel="noreferrer"
                className="brd-btn-primary text-xs"
              >
                <Globe className="h-3.5 w-3.5" />
                Official Website
                <ExternalLink className="h-3 w-3" />
              </a>
            )}
            <CorrectionModal
              entityType="institution"
              entityId={inst.id}
              entityName={inst.official_name}
            />
            <span className="text-xs" style={{ color: "var(--text-muted)" }}>
              Last checked: {formatDateShort(inst.last_checked_at)}
            </span>
          </div>
        </div>
      </section>

      {/* Affiliated Research Centres */}
      {affiliatedCentres.length > 0 && (
        <section>
          <h2 className="text-xl font-bold mb-3 flex items-center gap-2">
            <Building2 className="h-5 w-5" style={{ color: "var(--accent-primary)" }} />
            Affiliated Research Centres &amp; Constituent Institutes
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {affiliatedCentres.map((c) => (
              <Link
                key={c.id}
                href={`/institutions/${c.slug}`}
                className="brd-card brd-card-interactive p-4 flex items-center justify-between gap-3"
              >
                <div>
                  <div className="font-serif font-bold">{c.official_name}</div>
                  {c.short_name && (
                    <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                      {c.short_name}
                    </div>
                  )}
                </div>
                <VerificationBadge status={c.verification_status} />
              </Link>
            ))}
          </div>
        </section>
      )}

      {/* Faculties, Schools, Divisions, Departments & Laboratories */}
      <section>
        <h2 className="text-xl font-bold mb-3 flex items-center gap-2">
          <Layers className="h-5 w-5" style={{ color: "var(--accent-primary)" }} />
          Faculties, Divisions, Departments &amp; Laboratories ({units.length})
        </h2>
        {units.length === 0 ? (
          <div className="brd-card p-6 text-sm" style={{ color: "var(--text-muted)" }}>
            Departmental hierarchy is being progressively mapped from official institutional directories.
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
            {units.map((u) => (
              <div key={u.id} className="brd-card p-4">
                <div className="flex items-center justify-between gap-2 text-xs mb-1">
                  <span className="brd-tag uppercase text-[10px] font-semibold">
                    {u.unit_type}
                  </span>
                  {u.researcher_count > 0 && (
                    <span className="tabular-nums" style={{ color: "var(--text-muted)" }}>
                      {u.researcher_count} researchers
                    </span>
                  )}
                </div>
                <div className="font-semibold text-sm">{u.name}</div>
                {u.discipline_name && (
                  <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                    Field: {u.discipline_name}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Research Groups */}
      {groups.length > 0 && (
        <section>
          <h2 className="text-xl font-bold mb-3">Research Groups &amp; Laboratories</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {groups.map((g) => (
              <div key={g.id} className="brd-card p-4">
                <div className="font-serif font-bold">{g.name}</div>
                {g.description && (
                  <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
                    {g.description}
                  </p>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Associated Researchers */}
      <section>
        <div className="flex items-center justify-between gap-2 mb-4">
          <h2 className="text-xl font-bold flex items-center gap-2">
            <Users className="h-5 w-5" style={{ color: "var(--accent-primary)" }} />
            Associated Published Researchers ({researchers.length})
          </h2>
          <Link
            href={`/researchers?institution_id=${inst.id}`}
            className="text-xs font-semibold hover:underline"
            style={{ color: "var(--accent-primary)" }}
          >
            Filter in Directory →
          </Link>
        </div>

        {researchers.length === 0 ? (
          <div className="brd-card p-6 text-sm" style={{ color: "var(--text-muted)" }}>
            No published researcher profiles currently linked to this institution. Administrators can import staff lists or run ORCID/HTML directory collection in the Admin Console.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {researchers.map((r) => (
              <ResearcherCard
                key={r.id}
                item={{
                  ...r,
                  institution_name: inst.official_name,
                  institution_short_name: inst.short_name,
                  institution_slug: inst.slug,
                }}
              />
            ))}
          </div>
        )}
      </section>

      {/* Institutional Publications */}
      {publications.length > 0 && (
        <section>
          <h2 className="text-xl font-bold mb-4 flex items-center gap-2">
            <BookOpen className="h-5 w-5" style={{ color: "var(--accent-primary)" }} />
            Recent Indexed Publications ({publications.length})
          </h2>
          <div className="space-y-3">
            {publications.map((p) => (
              <article key={p.id} className="brd-card p-4">
                <div className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>
                  {p.publication_year || "—"} {p.journal_name ? `· ${p.journal_name}` : ""}
                </div>
                <div className="font-serif font-bold text-sm">
                  {p.doi ? (
                    <a
                      href={`https://doi.org/${p.doi}`}
                      target="_blank"
                      rel="noreferrer"
                      className="hover:underline"
                    >
                      {p.title}
                    </a>
                  ) : (
                    p.title
                  )}
                </div>
              </article>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
