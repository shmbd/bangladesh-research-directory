import Link from "next/link";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "About, Methodology & Governance",
  description:
    "Mission, verification framework, automated data collection rules, privacy protections, and public API governance of the Bangladesh Research Directory.",
};

export default function AboutPage() {
  return (
    <div className="brd-container py-10 max-w-4xl space-y-8">
      <div>
        <h1 className="text-3xl md:text-4xl font-bold">
          About the Bangladesh Research Directory (BRD)
        </h1>
        <p className="mt-3 text-base leading-relaxed" style={{ color: "var(--text-secondary)" }}>
          The Bangladesh Research Directory (BRD) is a national research intelligence
          platform designed to identify, document, connect, and analyze scientists,
          researchers, academicians, and research institutions across Bangladesh.
        </p>
      </div>

      <section className="brd-card p-6 space-y-3">
        <h2 className="text-xl font-bold">1. Institutional &amp; Researcher Scope</h2>
        <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
          BRD covers all nine pillars of Bangladesh&apos;s research ecosystem: public
          universities, private universities, agricultural and veterinary universities,
          medical universities and specialized hospitals, government research institutes
          (NARS, BCSIR, BAEC, IEDCR, BIDS, etc.), independent think tanks and research
          trusts, international research centres operating in Bangladesh (e.g., icddr,b,
          WorldFish, IRRI), specialized technical universities, and university-affiliated
          research centres and laboratories.
        </p>
        <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
          Active research personnel — from Emeritus Professors and Chief Scientific
          Officers to Postdoctoral Fellows, PhD Researchers, and MPhil Investigators —
          are classified across 22 standardized categories. Non-research administrative
          staff are excluded by policy.
        </p>
      </section>

      <section className="brd-card p-6 space-y-3">
        <h2 className="text-xl font-bold">2. Evidence-Based Verification Framework</h2>
        <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
          Every public profile displays an explicit verification badge and timestamp:
        </p>
        <ul className="list-disc pl-5 text-sm space-y-1.5" style={{ color: "var(--text-secondary)" }}>
          <li>
            <strong>Verified:</strong> Current employment, designation, and department
            confirmed against an official institutional staff directory, official
            appointment notice, or direct institutional confirmation.
          </li>
          <li>
            <strong>Partially Verified:</strong> Researcher identity and scholarly output
            verified via persistent open registries (e.g., ORCID Public API v3.0 or ROR),
            pending direct institutional staff directory confirmation.
          </li>
          <li>
            <strong>Unverified / Pending Review:</strong> Candidate metadata awaiting
            verification editor review. Newly collected web records are staged in a
            separate candidate queue and are never automatically published.
          </li>
        </ul>
        <p className="text-xs pt-1" style={{ color: "var(--text-muted)" }}>
          Editorial Rule: A recent scholarly publication affiliation never automatically
          establishes current employment, and career transitions preserve historical
          appointments rather than overwriting prior affiliations.
        </p>
      </section>

      <section id="privacy" className="brd-card p-6 space-y-3">
        <h2 className="text-xl font-bold">
          3. Data Protection, Privacy &amp; Correction Governance
        </h2>
        <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
          BRD complies strictly with open scholarly metadata licenses,{" "}
          <code>robots.txt</code> directives, and applicable Bangladesh data protection
          standards:
        </p>
        <ul className="list-disc pl-5 text-sm space-y-1.5" style={{ color: "var(--text-secondary)" }}>
          <li>
            Only publicly listed official professional information or researcher-authorized
            submissions are stored.
          </li>
          <li>
            Personal mobile numbers, residential addresses, National Identification
            Numbers (NID), and personal webmail addresses (e.g., Gmail/Yahoo/Outlook) are
            automatically redacted by the ingestion pipeline.
          </li>
          <li>
            Any researcher or institution representative may submit a correction,
            affiliation update, or privacy redaction request directly from any profile
            page or via the{" "}
            <Link href="/claim" className="underline font-medium">
              Self-Registration &amp; Claim Portal
            </Link>
            .
          </li>
        </ul>
      </section>

      <section className="brd-card p-6 space-y-3">
        <h2 className="text-xl font-bold">4. Public Versioned REST API (`/api/v1`)</h2>
        <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
          Approved public directory records are accessible programmatically via paginated,
          rate-limited REST endpoints under <code>/api/v1/researchers</code>,{" "}
          <code>/api/v1/institutions</code>, <code>/api/v1/disciplines</code>,{" "}
          <code>/api/v1/publications</code>, and <code>/api/v1/statistics</code>. Interactive
          OpenAPI documentation is available at{" "}
          <a href="/api/docs" target="_blank" rel="noreferrer" className="underline font-medium">
            /api/docs
          </a>
          .
        </p>
      </section>
    </div>
  );
}
