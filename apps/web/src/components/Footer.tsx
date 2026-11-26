import Link from "next/link";

export function Footer() {
  return (
    <footer
      className="mt-16 border-t"
      style={{
        backgroundColor: "var(--bg-surface)",
        borderColor: "var(--border-subtle)",
      }}
    >
      <div className="brd-container py-12">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-8">
          <div className="md:col-span-2">
            <div className="font-serif text-lg font-bold">
              Bangladesh Research Directory (BRD)
            </div>
            <p
              className="mt-2 text-sm max-w-xl"
              style={{ color: "var(--text-secondary)" }}
            >
              A national research intelligence platform documenting scientists,
              researchers, academicians, institutions, laboratories, and scholarly
              publications across Bangladesh using transparent, evidence-backed
              verification.
            </p>
            <p className="mt-3 text-xs" style={{ color: "var(--text-muted)" }}>
              Data Governance Principle: BRD indexes only publicly available official
              institutional and open scholarly metadata (ROR, ORCID, Crossref, PubMed,
              OpenAlex). Personal phone numbers, home addresses, NIDs, and private
              emails are strictly excluded.
            </p>
          </div>

          <div>
            <h3 className="text-sm font-semibold uppercase tracking-wider">
              Directory &amp; Discovery
            </h3>
            <ul
              className="mt-3 space-y-2 text-sm"
              style={{ color: "var(--text-secondary)" }}
            >
              <li>
                <Link href="/researchers" className="hover:underline">
                  Researcher Directory
                </Link>
              </li>
              <li>
                <Link href="/institutions" className="hover:underline">
                  Institutional Registry
                </Link>
              </li>
              <li>
                <Link href="/research-fields" className="hover:underline">
                  Scientific Discipline Taxonomy
                </Link>
              </li>
              <li>
                <Link href="/publications" className="hover:underline">
                  Publication Index
                </Link>
              </li>
              <li>
                <Link href="/analytics" className="hover:underline">
                  National Research Intelligence
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h3 className="text-sm font-semibold uppercase tracking-wider">
              Participation &amp; Governance
            </h3>
            <ul
              className="mt-3 space-y-2 text-sm"
              style={{ color: "var(--text-secondary)" }}
            >
              <li>
                <Link href="/claim" className="hover:underline">
                  Researcher Self-Registration &amp; Claims
                </Link>
              </li>
              <li>
                <Link href="/about" className="hover:underline">
                  Verification &amp; Data Collection Policy
                </Link>
              </li>
              <li>
                <Link href="/about#privacy" className="hover:underline">
                  Privacy &amp; Correction Procedures
                </Link>
              </li>
              <li>
                <a
                  href="/api/docs"
                  target="_blank"
                  rel="noreferrer"
                  className="hover:underline"
                >
                  REST API v1 Documentation (OpenAPI)
                </a>
              </li>
              <li>
                <Link href="/admin" className="hover:underline">
                  Editorial &amp; Verification Dashboard
                </Link>
              </li>
            </ul>
          </div>
        </div>

        <div
          className="mt-8 pt-6 border-t flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 text-xs"
          style={{
            borderColor: "var(--border-subtle)",
            color: "var(--text-muted)",
          }}
        >
          <span>
            Bangladesh Research Directory — National Scholarly &amp; Institutional Registry
          </span>
          <span>
            Verified, Partially Verified, and Unverified records are explicitly labeled on all profiles.
          </span>
        </div>
      </div>
    </footer>
  );
}
