"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ArrowUpRight, BarChart3, Award, Building, Layers } from "lucide-react";

export interface DisciplineStat {
  slug: string;
  name: string;
  researcher_count: number;
  publication_count: number;
}

export interface DesignationStat {
  slug: string;
  name: string;
  researcher_count: number;
  publication_sum: number;
  avg_publications: number | string;
}

export interface DepartmentStat {
  department_name: string;
  researcher_count: number;
  publication_sum: number;
}

export interface PublicationBracketStat {
  bracket: string;
  researcher_count: number;
}

interface HomeAnalyticsDashboardProps {
  totalResearchers: number;
  totalPublications: number;
  byDiscipline: DisciplineStat[];
  byPrimaryDiscipline: DisciplineStat[];
  byDesignation: DesignationStat[];
  byDepartment: DepartmentStat[];
  byPublicationBracket: PublicationBracketStat[];
}

const RANK_COLORS: Record<string, string> = {
  "professor-emeritus": "hsl(162, 72%, 26%)",
  "associate-professor": "hsl(176, 58%, 36%)",
  "assistant-professor": "hsl(40, 82%, 44%)",
};

const BRACKET_MIN_PUBS: Record<string, number> = {
  "10–19 publications": 10,
  "20–34 publications": 20,
  "35–49 publications": 35,
  "50+ publications": 50,
};

export function HomeAnalyticsDashboard({
  totalResearchers,
  totalPublications,
  byDiscipline,
  byPrimaryDiscipline,
  byDesignation,
  byDepartment,
  byPublicationBracket,
}: HomeAnalyticsDashboardProps) {
  const [fieldMode, setFieldMode] = useState<"all" | "primary">("all");
  const [fieldSort, setFieldSort] = useState<"researchers" | "publications">("researchers");
  const [hoveredFieldSlug, setHoveredFieldSlug] = useState<string | null>(null);
  const [hoveredRankSlug, setHoveredRankSlug] = useState<string | null>(null);

  const activeFieldDataset = useMemo(() => {
    const src = fieldMode === "all" ? byDiscipline : byPrimaryDiscipline;
    return [...src].sort((a, b) => {
      if (fieldSort === "publications") {
        return b.publication_count - a.publication_count || b.researcher_count - a.researcher_count;
      }
      return b.researcher_count - a.researcher_count || b.publication_count - a.publication_count;
    });
  }, [byDiscipline, byPrimaryDiscipline, fieldMode, fieldSort]);

  const maxFieldMetric = useMemo(() => {
    if (activeFieldDataset.length === 0) return 1;
    return Math.max(
      1,
      ...activeFieldDataset.map((d) =>
        fieldSort === "publications" ? d.publication_count : d.researcher_count
      )
    );
  }, [activeFieldDataset, fieldSort]);

  const selectedField = useMemo(() => {
    if (!activeFieldDataset.length) return null;
    return (
      activeFieldDataset.find((f) => f.slug === hoveredFieldSlug) ||
      activeFieldDataset[0]
    );
  }, [activeFieldDataset, hoveredFieldSlug]);

  // SVG Donut geometry for Academic Rank Distribution
  const rankSegments = useMemo(() => {
    const radius = 56;
    const circumference = 2 * Math.PI * radius;
    const total = Math.max(
      1,
      byDesignation.reduce((acc, r) => acc + Number(r.researcher_count || 0), 0)
    );
    let cumulative = 0;
    return byDesignation.map((r) => {
      const count = Number(r.researcher_count || 0);
      const frac = count / total;
      const dash = frac * circumference;
      const offset = -cumulative * circumference;
      cumulative += frac;
      return {
        ...r,
        count,
        pct: Math.round(frac * 1000) / 10,
        dash,
        circumference,
        offset,
        color: RANK_COLORS[r.slug] || "var(--accent-primary)",
      };
    });
  }, [byDesignation]);

  const activeRank = useMemo(() => {
    if (!rankSegments.length) return null;
    return rankSegments.find((r) => r.slug === hoveredRankSlug) || null;
  }, [rankSegments, hoveredRankSlug]);

  const maxBracketCount = useMemo(
    () => Math.max(1, ...byPublicationBracket.map((b) => Number(b.researcher_count || 0))),
    [byPublicationBracket]
  );

  const maxDeptCount = useMemo(
    () => Math.max(1, ...byDepartment.map((d) => Number(d.researcher_count || 0))),
    [byDepartment]
  );

  return (
    <div className="space-y-6">
      {/* Primary Interactive Graph: Researchers per Research Field */}
      <div className="brd-card p-5 sm:p-6">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-4 border-b" style={{ borderColor: "var(--border-subtle)" }}>
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--accent-primary)" }}>
              <BarChart3 className="h-3.5 w-3.5" />
              Research Field Distribution
            </div>
            <h2 className="mt-1 text-xl sm:text-2xl font-bold">
              Qualifying DU Researchers by Research Field
            </h2>
            <p className="mt-0.5 text-xs sm:text-sm" style={{ color: "var(--text-secondary)" }}>
              Hover over any Research Field to inspect scholarly volume, or click a bar to view its qualifying faculty members.
            </p>
          </div>

          {/* Interactive Chart Controls */}
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <div
              className="inline-flex rounded-lg p-0.5 border"
              style={{
                backgroundColor: "var(--bg-subtle)",
                borderColor: "var(--border-subtle)",
              }}
              role="group"
              aria-label="Field counting mode"
            >
              <button
                type="button"
                id="btn-field-mode-all"
                onClick={() => setFieldMode("all")}
                className="px-2.5 py-1.5 rounded-md font-medium transition-colors"
                style={{
                  backgroundColor: fieldMode === "all" ? "var(--bg-surface)" : "transparent",
                  color: fieldMode === "all" ? "var(--text-primary)" : "var(--text-muted)",
                }}
              >
                All Field Memberships
              </button>
              <button
                type="button"
                id="btn-field-mode-primary"
                onClick={() => setFieldMode("primary")}
                className="px-2.5 py-1.5 rounded-md font-medium transition-colors"
                style={{
                  backgroundColor: fieldMode === "primary" ? "var(--bg-surface)" : "transparent",
                  color: fieldMode === "primary" ? "var(--text-primary)" : "var(--text-muted)",
                }}
              >
                Primary Field Only
              </button>
            </div>

            <div
              className="inline-flex rounded-lg p-0.5 border"
              style={{
                backgroundColor: "var(--bg-subtle)",
                borderColor: "var(--border-subtle)",
              }}
              role="group"
              aria-label="Sort metric"
            >
              <button
                type="button"
                id="btn-field-sort-researchers"
                onClick={() => setFieldSort("researchers")}
                className="px-2.5 py-1.5 rounded-md font-medium transition-colors"
                style={{
                  backgroundColor: fieldSort === "researchers" ? "var(--bg-surface)" : "transparent",
                  color: fieldSort === "researchers" ? "var(--text-primary)" : "var(--text-muted)",
                }}
              >
                Sort: Researchers
              </button>
              <button
                type="button"
                id="btn-field-sort-publications"
                onClick={() => setFieldSort("publications")}
                className="px-2.5 py-1.5 rounded-md font-medium transition-colors"
                style={{
                  backgroundColor: fieldSort === "publications" ? "var(--bg-surface)" : "transparent",
                  color: fieldSort === "publications" ? "var(--text-primary)" : "var(--text-muted)",
                }}
              >
                Sort: Publications
              </button>
            </div>
          </div>
        </div>

        {/* Highlight Readout Strip */}
        {selectedField && (
          <div
            className="mt-4 px-4 py-3 rounded-lg flex flex-wrap items-center justify-between gap-3 text-xs sm:text-sm"
            style={{
              backgroundColor: "var(--bg-subtle)",
              border: "1px solid var(--border-subtle)",
            }}
          >
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
              <span className="font-serif font-bold text-base" style={{ color: "var(--text-primary)" }}>
                {selectedField.name}
              </span>
              <span className="font-mono tabular-nums font-semibold" style={{ color: "var(--accent-primary)" }}>
                {selectedField.researcher_count} qualifying faculty ({totalResearchers > 0 ? Math.round((selectedField.researcher_count / totalResearchers) * 100) : 0}% of cohort)
              </span>
              <span className="font-mono tabular-nums" style={{ color: "var(--text-secondary)" }}>
                {selectedField.publication_count.toLocaleString()} indexed publications ·{" "}
                {selectedField.researcher_count > 0
                  ? (selectedField.publication_count / selectedField.researcher_count).toFixed(1)
                  : "0"}{" "}
                avg/faculty
              </span>
            </div>
            <Link
              href={`/researchers?discipline=${selectedField.slug}`}
              className="inline-flex items-center gap-1 font-semibold hover:underline"
              style={{ color: "var(--accent-primary)" }}
            >
              View {selectedField.name} Faculty
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        )}

        {/* Interactive Horizontal Bar Chart */}
        <div className="mt-5 grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-2.5">
          {activeFieldDataset.map((field) => {
            const metricVal =
              fieldSort === "publications"
                ? field.publication_count
                : field.researcher_count;
            const widthPct = Math.max(5, Math.round((metricVal / maxFieldMetric) * 100));
            const isSelected = selectedField?.slug === field.slug;

            return (
              <Link
                key={field.slug}
                href={`/researchers?discipline=${field.slug}`}
                onMouseEnter={() => setHoveredFieldSlug(field.slug)}
                onFocus={() => setHoveredFieldSlug(field.slug)}
                className="group block rounded-lg p-2.5 transition-colors"
                style={{
                  backgroundColor: isSelected ? "var(--bg-subtle)" : "transparent",
                }}
              >
                <div className="flex items-baseline justify-between gap-2 text-xs sm:text-sm mb-1.5">
                  <span className="font-medium truncate group-hover:underline">
                    {field.name}
                  </span>
                  <span className="font-mono tabular-nums shrink-0 text-xs">
                    <strong style={{ color: "var(--text-primary)" }}>
                      {field.researcher_count}
                    </strong>{" "}
                    <span style={{ color: "var(--text-muted)" }}>
                      researchers · {field.publication_count} pubs
                    </span>
                  </span>
                </div>
                <div
                  className="h-2.5 w-full rounded-full overflow-hidden"
                  style={{ backgroundColor: "var(--bg-subtle)" }}
                >
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{
                      width: `${widthPct}%`,
                      backgroundColor: isSelected
                        ? "var(--accent-primary)"
                        : "hsl(162, 52%, 38%)",
                    }}
                  />
                </div>
              </Link>
            );
          })}
        </div>
      </div>

      {/* Complementary Analytical Graphs Row: Rank Breakdown + Publication Brackets + Top DU Departments */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Academic Rank Breakdown (Donut + Interactive Legend) */}
        <div className="brd-card p-5 sm:p-6 lg:col-span-5 flex flex-col justify-between">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--accent-primary)" }}>
              <Award className="h-3.5 w-3.5" />
              Academic Rank Structure
            </div>
            <h3 className="mt-1 text-lg font-bold">
              Faculty by Seniority Rank (Asst. Prof+)
            </h3>
            <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
              Strictly includes Assistant Professor, Associate Professor, and Professor ranks; Lecturers are excluded.
            </p>

            <div className="mt-5 flex flex-col sm:flex-row items-center gap-6">
              <div className="relative shrink-0" style={{ width: 148, height: 148 }}>
                <svg viewBox="0 0 148 148" className="w-full h-full -rotate-90">
                  <circle
                    cx="74"
                    cy="74"
                    r="56"
                    fill="none"
                    stroke="var(--bg-subtle)"
                    strokeWidth="18"
                  />
                  {rankSegments.map((seg) => (
                    <circle
                      key={seg.slug}
                      cx="74"
                      cy="74"
                      r="56"
                      fill="none"
                      stroke={seg.color}
                      strokeWidth={hoveredRankSlug === seg.slug ? "21" : "18"}
                      strokeDasharray={`${seg.dash} ${seg.circumference}`}
                      strokeDashoffset={seg.offset}
                      className="transition-all duration-200 cursor-pointer"
                      onMouseEnter={() => setHoveredRankSlug(seg.slug)}
                      onMouseLeave={() => setHoveredRankSlug(null)}
                    />
                  ))}
                </svg>
                <div className="absolute inset-0 flex flex-col items-center justify-center text-center pointer-events-none px-2">
                  <span className="font-serif text-2xl font-bold font-mono tabular-nums leading-none">
                    {activeRank ? activeRank.count : totalResearchers}
                  </span>
                  <span className="text-[11px] mt-1 leading-tight" style={{ color: "var(--text-muted)" }}>
                    {activeRank ? activeRank.name : "DU Faculty"}
                  </span>
                </div>
              </div>

              <div className="flex-1 w-full space-y-2.5">
                {rankSegments.map((seg) => (
                  <Link
                    key={seg.slug}
                    href={`/researchers?category_slug=${seg.slug}`}
                    onMouseEnter={() => setHoveredRankSlug(seg.slug)}
                    onMouseLeave={() => setHoveredRankSlug(null)}
                    className="block rounded-lg p-2.5 border transition-colors"
                    style={{
                      borderColor:
                        hoveredRankSlug === seg.slug
                          ? "var(--border-strong)"
                          : "var(--border-subtle)",
                      backgroundColor:
                        hoveredRankSlug === seg.slug
                          ? "var(--bg-subtle)"
                          : "transparent",
                    }}
                  >
                    <div className="flex items-center justify-between text-xs font-semibold">
                      <span className="inline-flex items-center gap-2">
                        <span
                          className="h-2.5 w-2.5 rounded-sm shrink-0"
                          style={{ backgroundColor: seg.color }}
                        />
                        {seg.name}
                      </span>
                      <span className="font-mono tabular-nums">
                        {seg.count} ({seg.pct}%)
                      </span>
                    </div>
                    <div className="mt-1 flex items-center justify-between text-[11px] font-mono tabular-nums" style={{ color: "var(--text-muted)" }}>
                      <span>{seg.publication_sum} total pubs</span>
                      <span>{seg.avg_publications} avg/faculty</span>
                    </div>
                  </Link>
                ))}
              </div>
            </div>
          </div>

          <div className="mt-4 pt-3 border-t text-[11px] flex items-center justify-between" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
            <span>Lecturers / Junior Staff Indexed: 0</span>
            <span>Total Publications: {totalPublications.toLocaleString()}</span>
          </div>
        </div>

        {/* Publication Volume Histogram (10+ Publications) */}
        <div className="brd-card p-5 sm:p-6 lg:col-span-3 flex flex-col justify-between">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--accent-primary)" }}>
              <Layers className="h-3.5 w-3.5" />
              Publication Volume
            </div>
            <h3 className="mt-1 text-lg font-bold">
              Output Brackets (&ge;10 Pubs)
            </h3>
            <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
              Minimum threshold of 10 deduplicated scholarly works enforced across all profiles.
            </p>

            <div className="mt-6 grid grid-cols-4 gap-2.5 items-end h-44 pt-4">
              {byPublicationBracket.map((b) => {
                const cnt = Number(b.researcher_count || 0);
                const heightPct = Math.max(12, Math.round((cnt / maxBracketCount) * 100));
                const minPubs = BRACKET_MIN_PUBS[b.bracket] || 10;
                const shortLabel = b.bracket.replace(" publications", "");
                return (
                  <Link
                    key={b.bracket}
                    href={`/researchers?min_publications=${minPubs}`}
                    className="group flex flex-col items-center h-full justify-end"
                    title={`${b.bracket}: ${cnt} faculty`}
                  >
                    <span className="font-mono text-xs font-bold tabular-nums mb-1.5">
                      {cnt}
                    </span>
                    <div
                      className="w-full rounded-t-md transition-all duration-300 group-hover:opacity-85"
                      style={{
                        height: `${heightPct}%`,
                        backgroundColor: "var(--accent-primary)",
                      }}
                    />
                    <span
                      className="mt-2 text-[11px] font-mono tabular-nums text-center leading-tight"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      {shortLabel}
                    </span>
                  </Link>
                );
              })}
            </div>
          </div>

          <div className="mt-4 pt-3 border-t text-[11px]" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
            Click any bracket column to filter faculty by minimum publication threshold.
          </div>
        </div>

        {/* Top University of Dhaka Departments & Institutes */}
        <div className="brd-card p-5 sm:p-6 lg:col-span-4 flex flex-col justify-between">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--accent-primary)" }}>
              <Building className="h-3.5 w-3.5" />
              Departmental Concentration
            </div>
            <h3 className="mt-1 text-lg font-bold">
              Leading DU Departments &amp; Institutes
            </h3>
            <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
              Qualifying University of Dhaka units ranked by eligible faculty count.
            </p>

            <div className="mt-4 space-y-2.5">
              {byDepartment.slice(0, 7).map((dept) => {
                const pct = Math.max(
                  10,
                  Math.round((Number(dept.researcher_count || 0) / maxDeptCount) * 100)
                );
                const cleanQuery = dept.department_name.replace(/^Department of\s+/i, "");
                return (
                  <Link
                    key={dept.department_name}
                    href={`/researchers?department=${encodeURIComponent(cleanQuery)}`}
                    className="block group"
                  >
                    <div className="flex items-baseline justify-between gap-2 text-xs mb-1">
                      <span className="font-medium truncate group-hover:underline">
                        {dept.department_name}
                      </span>
                      <span className="font-mono tabular-nums shrink-0 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                        <strong>{dept.researcher_count}</strong> · {dept.publication_sum} pubs
                      </span>
                    </div>
                    <div
                      className="h-1.5 w-full rounded-full overflow-hidden"
                      style={{ backgroundColor: "var(--bg-subtle)" }}
                    >
                      <div
                        className="h-full rounded-full"
                        style={{
                          width: `${pct}%`,
                          backgroundColor: "hsl(176, 58%, 36%)",
                        }}
                      />
                    </div>
                  </Link>
                );
              })}
            </div>
          </div>

          <div className="mt-4 pt-3 border-t text-[11px] flex items-center justify-between" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
            <span>University of Dhaka (ROR: 05wv2vq37)</span>
            <Link href="/institutions" className="font-semibold hover:underline" style={{ color: "var(--accent-primary)" }}>
              View Institution →
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
