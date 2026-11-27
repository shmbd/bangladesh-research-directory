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
      <div className="brd-container py-10">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
          <div className="md:col-span-2">
            <div className="font-serif text-lg font-bold">
              Bangladesh Research Directory (BRD)
            </div>
            <p
              className="mt-2 text-sm max-w-2xl"
              style={{ color: "var(--text-secondary)" }}
            >
              Evidence-verified academic and research intelligence platform. Initial launch
              indexes qualifying <strong>University of Dhaka (DU)</strong> faculty holding the
              rank of <strong>Assistant Professor or higher</strong> with at least{" "}
              <strong>10 scholarly publications</strong>, built on an extensible multi-university
              schema.
            </p>
            <p className="mt-3 text-xs" style={{ color: "var(--text-muted)" }}>
              Data Governance: Sourced exclusively from public scholarly registries (ORCID Public API v3.0,
              ROR v2, Crossref, PubMed). Personal phone numbers, home addresses, and private emails are excluded.
            </p>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider">
              Platform Navigation
            </h3>
            <ul
              className="mt-3 space-y-2 text-sm"
              style={{ color: "var(--text-secondary)" }}
            >
              <li>
                <Link href="/" className="hover:underline">
                  Home &amp; Analytical Overview
                </Link>
              </li>
              <li>
                <Link href="/researchers" className="hover:underline">
                  Researchers / Academicians
                </Link>
              </li>
              <li>
                <Link href="/institutions" className="hover:underline">
                  Institutions
                </Link>
              </li>
              <li>
                <Link href="/research-fields" className="hover:underline">
                  Research Fields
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
            Bangladesh Research Directory — University of Dhaka Initial Faculty Cohort
          </span>
          <span>
            Inclusion Filter: Rank &ge; Assistant Professor &amp; Publications &ge; 10
          </span>
        </div>
      </div>
    </footer>
  );
}
