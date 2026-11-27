import Link from "next/link";
import { notFound } from "next/navigation";
import type { Metadata } from "next";
import {
  Award,
  BookOpen,
  Briefcase,
  Building2,
  ExternalLink,
  Globe,
  Mail,
  MapPin,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import { apiFetch, formatDateShort } from "@/lib/api";
import { VerificationBadge } from "@/components/VerificationBadge";
import { CorrectionModal } from "@/components/CorrectionModal";

export const dynamic = "force-dynamic";

interface ProfilePageProps {
  params: Promise<{ slug: string }>;
}

export async function generateMetadata({
  params,
}: ProfilePageProps): Promise<Metadata> {
  const { slug } = await params;
  try {
    const data = await apiFetch<any>(`/researchers/${slug}`);
    const p = data.profile;
    return {
      title: `${p.full_name} — ${p.current_designation || "Researcher"}`,
      description: `${p.full_name}, ${p.current_designation || "Researcher"} at ${
        p.institution_name || "Bangladesh"
      }. Verified scholarly profile, academic qualifications, career appointments, and peer-reviewed publications.`,
    };
  } catch {
    return { title: "Researcher Profile" };
  }
}

export default async function ResearcherProfilePage({
  params,
}: ProfilePageProps) {
  const { slug } = await params;
  const data = await apiFetch<any>(`/researchers/${slug}`).catch(() => null);
  if (!data || !data.profile) {
    notFound();
  }

  const p = data.profile;
  const appointments: any[] = data.appointments || [];
  const qualifications: any[] = data.qualifications || [];
  const disciplines: any[] = data.disciplines || [];
  const publications: any[] = data.publications || [];
  const researchGroups: any[] = data.research_groups || [];
  const projects: any[] = data.projects || [];
  const verifications: any[] = data.verification_history || [];

  // Structured schema.org/Person JSON-LD for search engine indexing (Section 11)
  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "Person",
    identifier: p.id,
    name: p.full_name,
    alternateName: p.name_variants || [],
    jobTitle: p.current_designation,
    worksFor: p.institution_name
      ? {
          "@type": "Organization",
          name: p.institution_name,
        }
      : undefined,
    sameAs: [
      p.orcid ? `https://orcid.org/${p.orcid}` : null,
      p.openalex_author_id,
      p.google_scholar_url,
      p.institutional_profile_url,
      p.personal_website_url,
    ].filter(Boolean),
  };

  return (
    <div className="brd-container py-8 md:py-10">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />

      {/* Profile Header Card */}
      <section className="brd-card p-6 md:p-8">
        <div className="flex flex-col md:flex-row md:items-start justify-between gap-6">
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <VerificationBadge
                status={p.verification_status}
                verifiedAt={p.last_verified_at || p.last_checked_at}
                showDate
              />
              {p.category_name && (
                <span className="brd-tag">{p.category_name}</span>
              )}
            </div>

            <h1 className="text-3xl md:text-4xl font-bold">{p.full_name}</h1>

            {p.name_variants && p.name_variants.length > 0 && (
              <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                Published / variant names: {p.name_variants.join(" · ")}
              </p>
            )}

            <p className="text-base font-medium" style={{ color: "var(--text-secondary)" }}>
              {p.current_designation || "Researcher"}
              {p.department_name ? ` — ${p.department_name}` : ""}
            </p>

            {p.institution_name && (
              <div className="flex flex-wrap items-center gap-4 text-sm">
                <span className="inline-flex items-center gap-1.5 font-semibold">
                  <Building2 className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
                  {p.institution_slug ? (
                    <Link
                      href={`/institutions/${p.institution_slug}`}
                      className="hover:underline"
                    >
                      {p.institution_name}
                    </Link>
                  ) : (
                    p.institution_name
                  )}
                </span>
                {(p.city || p.division) && (
                  <span className="inline-flex items-center gap-1 text-xs" style={{ color: "var(--text-muted)" }}>
                    <MapPin className="h-3.5 w-3.5" />
                    {[p.city, p.division ? `${p.division} Division` : null]
                      .filter(Boolean)
                      .join(", ")}
                  </span>
                )}
              </div>
            )}
          </div>

          <div className="flex flex-col sm:flex-row md:flex-col items-stretch sm:items-end gap-2.5 shrink-0">
            <Link
              href={`/claim?researcher_id=${p.id}&name=${encodeURIComponent(p.full_name)}`}
              className="brd-btn-primary text-xs"
            >
              <UserCheck className="h-3.5 w-3.5" />
              Claim / Update This Profile
            </Link>
            <CorrectionModal
              entityType="researcher"
              entityId={p.id}
              entityName={p.full_name}
            />
            <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
              BRD UUID: {String(p.id).slice(0, 8)}…
            </span>
          </div>
        </div>

        {/* Core Profile Summary: Google Scholar, ORCID iD & Research Area */}
        <div
          className="mt-6 pt-5 border-t grid grid-cols-1 md:grid-cols-3 gap-4 text-xs"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          <div>
            <div className="font-semibold uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
              Google Scholar
            </div>
            {p.google_scholar_url ? (
              <a
                href={p.google_scholar_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 font-semibold text-sm hover:underline"
                style={{ color: "var(--accent-primary)" }}
              >
                <BookOpen className="h-4 w-4" />
                Open Google Scholar Profile
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            ) : (
              <span className="text-sm" style={{ color: "var(--text-muted)" }}>
                Not listed on DU directory
              </span>
            )}
          </div>

          <div>
            <div className="font-semibold uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
              ORCID iD
            </div>
            {p.orcid ? (
              <a
                href={`https://orcid.org/${p.orcid}`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 font-mono font-semibold text-sm hover:underline"
                style={{ color: "var(--accent-primary)" }}
              >
                {p.orcid}
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            ) : (
              <span className="text-sm" style={{ color: "var(--text-muted)" }}>
                Not listed on DU directory
              </span>
            )}
          </div>

          <div>
            <div className="font-semibold uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
              Research Area
            </div>
            <div className="flex flex-wrap gap-1.5">
              {p.primary_discipline_name && (
                <span
                  className="brd-tag font-semibold"
                  style={{
                    backgroundColor: "var(--accent-soft)",
                    color: "var(--accent-soft-fg)",
                  }}
                >
                  {p.primary_discipline_name}
                </span>
              )}
              {(p.research_interests || []).slice(0, 4).map((area: string) => (
                <span key={area} className="brd-tag">
                  {area}
                </span>
              ))}
            </div>
          </div>
        </div>

        {/*Biography*/}
        {p.biography && (
          <div className="mt-5 pt-5 border-t" style={{ borderColor: "var(--border-subtle)" }}>
            <h2 className="text-sm font-semibold uppercase tracking-wider mb-2" style={{ color: "var(--text-muted)" }}>
              Research Profile &amp; Summary
            </h2>
            <p className="text-sm leading-relaxed max-w-4xl" style={{ color: "var(--text-secondary)" }}>
              {p.biography}
            </p>
          </div>
        )}
      </section>

      {/* Main Two-Column Academic Dossier */}
      <div className="mt-7 grid grid-cols-1 lg:grid-cols-3 gap-7">
        {/* Left Column: Identifiers, Contact, Disciplines & Interests */}
        <aside className="space-y-6">
          {/* Persistent Identifiers & Official Links */}
          <section className="brd-card p-5 space-y-3">
            <h2 className="text-base font-bold">Researcher Identifiers &amp; Official Links</h2>
            <div className="space-y-2 text-xs">
              {p.orcid ? (
                <div className="flex items-center justify-between gap-2 py-1 border-b" style={{ borderColor: "var(--border-subtle)" }}>
                  <span style={{ color: "var(--text-muted)" }}>ORCID iD</span>
                  <a
                    href={`https://orcid.org/${p.orcid}`}
                    target="_blank"
                    rel="noreferrer"
                    className="font-mono font-medium inline-flex items-center gap-1 hover:underline"
                    style={{ color: "var(--accent-primary)" }}
                  >
                    {p.orcid}
                    <ExternalLink className="h-3 w-3" />
                  </a>
                </div>
              ) : (
                <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                  ORCID iD: Not yet linked
                </div>
              )}

              {p.openalex_author_id && (
                <div className="flex items-center justify-between gap-2 py-1 border-b" style={{ borderColor: "var(--border-subtle)" }}>
                  <span style={{ color: "var(--text-muted)" }}>OpenAlex ID</span>
                  <a
                    href={p.openalex_author_id}
                    target="_blank"
                    rel="noreferrer"
                    className="font-mono inline-flex items-center gap-1 hover:underline"
                  >
                    {String(p.openalex_author_id).split("/").pop()}
                    <ExternalLink className="h-3 w-3" />
                  </a>
                </div>
              )}

              {p.scopus_author_id && (
                <div className="flex items-center justify-between gap-2 py-1 border-b" style={{ borderColor: "var(--border-subtle)" }}>
                  <span style={{ color: "var(--text-muted)" }}>Scopus Author ID</span>
                  <span className="font-mono">{p.scopus_author_id}</span>
                </div>
              )}

              {p.wos_researcher_id && (
                <div className="flex items-center justify-between gap-2 py-1 border-b" style={{ borderColor: "var(--border-subtle)" }}>
                  <span style={{ color: "var(--text-muted)" }}>WoS ResearcherID</span>
                  <span className="font-mono">{p.wos_researcher_id}</span>
                </div>
              )}

              {p.institutional_profile_url && (
                <div className="pt-1">
                  <a
                    href={p.institutional_profile_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 font-medium hover:underline"
                    style={{ color: "var(--accent-primary)" }}
                  >
                    <Globe className="h-3.5 w-3.5" />
                    Official Institutional Profile
                    <ExternalLink className="h-3 w-3" />
                  </a>
                </div>
              )}

              {p.google_scholar_url && (
                <div>
                  <a
                    href={p.google_scholar_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 font-medium hover:underline"
                  >
                    <BookOpen className="h-3.5 w-3.5" />
                    Google Scholar Profile
                    <ExternalLink className="h-3 w-3" />
                  </a>
                </div>
              )}

              {p.public_institutional_email && (
                <div className="pt-2 border-t" style={{ borderColor: "var(--border-subtle)" }}>
                  <div className="text-[11px] mb-0.5" style={{ color: "var(--text-muted)" }}>
                    Public Official Institutional Email
                  </div>
                  <a
                    href={`mailto:${p.public_institutional_email}`}
                    className="inline-flex items-center gap-1.5 font-mono hover:underline"
                  >
                    <Mail className="h-3.5 w-3.5" />
                    {p.public_institutional_email}
                  </a>
                </div>
              )}
            </div>
          </section>

          {/* Scientific Disciplines & Research Expertise */}
          <section className="brd-card p-5 space-y-4">
            <div>
              <h2 className="text-base font-bold mb-2">Scientific Disciplines</h2>
              {disciplines.length === 0 ? (
                <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                  Pending disciplinary classification.
                </p>
              ) : (
                <div className="flex flex-wrap gap-1.5">
                  {disciplines.map((d) => (
                    <Link
                      key={d.id}
                      href={`/researchers?discipline=${d.slug}`}
                      className="brd-tag font-medium hover:underline"
                      style={
                        d.is_primary
                          ? {
                              backgroundColor: "var(--accent-soft)",
                              color: "var(--accent-soft-fg)",
                            }
                          : undefined
                      }
                    >
                      {d.name}
                    </Link>
                  ))}
                </div>
              )}
            </div>

            {p.research_interests && p.research_interests.length > 0 && (
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider mb-2" style={{ color: "var(--text-muted)" }}>
                  Research Interests &amp; Focus
                </h3>
                <div className="flex flex-wrap gap-1.5">
                  {p.research_interests.map((item: string) => (
                    <span key={item} className="brd-tag">
                      {item}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {p.keywords && p.keywords.length > 0 && (
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider mb-2" style={{ color: "var(--text-muted)" }}>
                  Keywords
                </h3>
                <div className="flex flex-wrap gap-1.5">
                  {p.keywords.map((kw: string) => (
                    <span key={kw} className="brd-tag">
                      {kw}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </section>

          {/* Verification Provenance Log */}
          <section className="brd-card p-5 space-y-3">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
              <h2 className="text-base font-bold">Verification Provenance</h2>
            </div>
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              Last checked: {formatDateShort(p.last_checked_at || p.last_verified_at)}
            </p>
            <div className="space-y-2.5 text-xs">
              {verifications.map((v, idx) => (
                <div
                  key={idx}
                  className="p-2.5 rounded border"
                  style={{
                    backgroundColor: "var(--bg-subtle)",
                    borderColor: "var(--border-subtle)",
                  }}
                >
                  <div className="flex items-center justify-between gap-2 font-semibold">
                    <span>{v.verification_dimension.replace(/_/g, " ")}</span>
                    <VerificationBadge status={v.verification_outcome} />
                  </div>
                  <div className="mt-1" style={{ color: "var(--text-secondary)" }}>
                    Source: {v.source_name} ({v.verification_method.replace(/_/g, " ")})
                  </div>
                  {v.evidence_url && (
                    <a
                      href={v.evidence_url}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-1 inline-flex items-center gap-1 hover:underline"
                      style={{ color: "var(--accent-primary)" }}
                    >
                      Inspect Source Evidence <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              ))}
            </div>
          </section>
        </aside>

        {/* Right Column: Employment History, Qualifications, Publications & Projects */}
        <div className="lg:col-span-2 space-y-6">
          {/* Employment & Appointment History */}
          <section className="brd-card p-6">
            <div className="flex items-center gap-2 mb-4">
              <Briefcase className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
              <h2 className="text-xl font-bold">Academic &amp; Research Appointments</h2>
            </div>
            {appointments.length === 0 ? (
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                No appointment records available.
              </p>
            ) : (
              <div className="space-y-3.5">
                {appointments.map((appt) => (
                  <div
                    key={appt.id}
                    className="p-3.5 rounded-md border flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <div>
                      <div className="font-semibold text-sm flex items-center gap-2">
                        <span>{appt.designation}</span>
                        {appt.is_current ? (
                          <span className="brd-badge brd-badge-verified !text-[11px]">
                            Current
                          </span>
                        ) : (
                          <span className="brd-tag !text-[11px]">Historical</span>
                        )}
                      </div>
                      <div className="text-sm mt-0.5" style={{ color: "var(--text-secondary)" }}>
                        {appt.institution_slug ? (
                          <Link
                            href={`/institutions/${appt.institution_slug}`}
                            className="hover:underline"
                          >
                            {appt.institution_name}
                          </Link>
                        ) : (
                          appt.institution_name
                        )}
                        {appt.unit_name ? ` · ${appt.unit_name}` : ""}
                      </div>
                    </div>
                    <div className="text-xs tabular-nums shrink-0" style={{ color: "var(--text-muted)" }}>
                      {appt.start_year || "—"} – {appt.is_current ? "Present" : appt.end_year || "Past"}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Academic Qualifications */}
          <section className="brd-card p-6">
            <div className="flex items-center gap-2 mb-4">
              <Award className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
              <h2 className="text-xl font-bold">Academic Qualifications</h2>
            </div>
            {qualifications.length === 0 ? (
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                Academic degree records have not yet been added or publicly disclosed.
              </p>
            ) : (
              <div className="space-y-3">
                {qualifications.map((q) => (
                  <div
                    key={q.id}
                    className="p-3.5 rounded-md border flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <div>
                      <div className="font-semibold text-sm">
                        {q.degree_title}
                        {q.subject ? ` in ${q.subject}` : ""}
                      </div>
                      <div className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
                        {q.awarding_institution}
                        {q.awarding_country ? `, ${q.awarding_country}` : ""}
                      </div>
                    </div>
                    {q.graduation_year && (
                      <span className="text-xs font-mono tabular-nums" style={{ color: "var(--text-muted)" }}>
                        {q.graduation_year}
                      </span>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Research Groups & Projects */}
          {(researchGroups.length > 0 || projects.length > 0) && (
            <section className="brd-card p-6 space-y-4">
              <h2 className="text-xl font-bold">Research Groups &amp; Projects</h2>
              {researchGroups.map((rg) => (
                <div key={rg.id} className="text-sm">
                  <span className="font-semibold">{rg.name}</span> ({rg.role}) —{" "}
                  <span style={{ color: "var(--text-secondary)" }}>{rg.institution_name}</span>
                </div>
              ))}
              {projects.map((proj) => (
                <div key={proj.id} className="text-sm">
                  <span className="font-semibold">{proj.title}</span>
                  {proj.funding_agency ? ` · Funded by ${proj.funding_agency}` : ""}
                </div>
              ))}
            </section>
          )}

          {/* Scholarly Publications (with Historical Paper Affiliation Separation!) */}
          <section className="brd-card p-6">
            <div className="flex items-center justify-between gap-2 mb-4">
              <div className="flex items-center gap-2">
                <BookOpen className="h-4 w-4" style={{ color: "var(--accent-primary)" }} />
                <h2 className="text-xl font-bold">
                  Scholarly Publications ({publications.length})
                </h2>
              </div>
              <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                Matched via ORCID / verified IDs
              </span>
            </div>

            {publications.length === 0 ? (
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                No verified publications linked yet. Administrators can enrich this profile via OpenAlex, ORCID, Crossref, and PubMed.
              </p>
            ) : (
              <div className="space-y-4">
                {publications.map((pub) => (
                  <article
                    key={pub.id}
                    className="pb-4 border-b last:border-b-0 last:pb-0"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <div className="flex flex-wrap items-center gap-2 text-xs mb-1" style={{ color: "var(--text-muted)" }}>
                      {pub.publication_year && (
                        <span className="font-semibold tabular-nums">{pub.publication_year}</span>
                      )}
                      <span className="brd-tag">{pub.publication_type.replace(/_/g, " ")}</span>
                      {pub.journal_name && <span>{pub.journal_name}</span>}
                      {pub.author_position_label && (
                        <span>· {pub.author_position_label} author</span>
                      )}
                      {pub.is_corresponding && <span>· Corresponding</span>}
                    </div>

                    <h3 className="font-serif text-base font-bold">
                      {pub.landing_page_url ? (
                        <a
                          href={pub.landing_page_url}
                          target="_blank"
                          rel="noreferrer"
                          className="hover:underline"
                        >
                          {pub.title}
                        </a>
                      ) : (
                        pub.title
                      )}
                    </h3>

                    <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs" style={{ color: "var(--text-muted)" }}>
                      {pub.doi && <span className="font-mono">DOI: {pub.doi}</span>}
                      {pub.pmid && <span className="font-mono">PMID: {pub.pmid}</span>}
                      {pub.historical_affiliation_raw && (
                        <span>
                          Paper affiliation (historical): {pub.historical_affiliation_raw.slice(0, 90)}
                        </span>
                      )}
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
