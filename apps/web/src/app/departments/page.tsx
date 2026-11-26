import Link from "next/link";
import type { Metadata } from "next";
import { Layers, Search } from "lucide-react";
import { apiFetch } from "@/lib/api";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Departments, Divisions & Laboratories",
  description:
    "Explore academic faculties, schools, research institute divisions, departments, and specialized laboratories across Bangladesh.",
};

interface DepartmentsPageProps {
  searchParams: Promise<Record<string, string | undefined>>;
}

export default async function DepartmentsPage({
  searchParams,
}: DepartmentsPageProps) {
  const sp = await searchParams;
  const params = new URLSearchParams();
  if (sp.q) params.set("q", sp.q);
  if (sp.unit_type) params.set("unit_type", sp.unit_type);
  params.set("page_size", "60");

  const data = await apiFetch<{ total: number; items: any[] }>(
    `/departments?${params.toString()}`
  ).catch(() => ({ total: 0, items: [] }));

  return (
    <div className="brd-container py-8 md:py-10">
      <div className="mb-6">
        <h1 className="text-3xl font-bold">
          Faculties, Divisions, Departments &amp; Laboratories
        </h1>
        <p className="mt-1 text-sm" style={{ color: "var(--text-secondary)" }}>
          Flexible organizational units across universities, government research institutes, and specialized centres ({data.total} indexed units).
        </p>
      </div>

      <form
        action="/departments"
        method="get"
        className="brd-card p-4 mb-7 grid grid-cols-1 sm:grid-cols-4 gap-3"
      >
        <div className="sm:col-span-2 relative">
          <Search
            className="h-4 w-4 absolute left-3 top-1/2 -translate-y-1/2"
            style={{ color: "var(--text-muted)" }}
          />
          <input
            name="q"
            defaultValue={sp.q || ""}
            placeholder="Search department, faculty, lab, or institution..."
            className="brd-input !pl-9"
          />
        </div>
        <select
          name="unit_type"
          defaultValue={sp.unit_type || ""}
          className="brd-select"
        >
          <option value="">All Organizational Unit Types</option>
          <option value="faculty">Faculty</option>
          <option value="school">School</option>
          <option value="institute">Institute</option>
          <option value="division">Division</option>
          <option value="department">Department</option>
          <option value="research_centre">Research Centre</option>
          <option value="laboratory">Laboratory</option>
        </select>
        <button type="submit" className="brd-btn-primary">
          Filter Units
        </button>
      </form>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {data.items.map((u) => (
          <article key={u.id} className="brd-card p-4 flex flex-col justify-between gap-3">
            <div>
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="brd-tag uppercase text-[10px] font-semibold">
                  {u.unit_type}
                </span>
                <span className="tabular-nums" style={{ color: "var(--text-muted)" }}>
                  {u.researcher_count ?? 0} researchers
                </span>
              </div>
              <h2 className="mt-2 font-serif text-base font-bold">{u.name}</h2>
              <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
                <Link
                  href={`/institutions/${u.institution_slug}`}
                  className="hover:underline font-medium"
                >
                  {u.institution_name}
                </Link>
                {u.parent_unit_name ? ` · ${u.parent_unit_name}` : ""}
              </p>
            </div>
            <div className="pt-2 border-t flex items-center justify-between text-xs" style={{ borderColor: "var(--border-subtle)" }}>
              {u.discipline_name ? (
                <Link
                  href={`/researchers?discipline=${u.discipline_slug}`}
                  className="brd-tag hover:underline"
                >
                  {u.discipline_name}
                </Link>
              ) : (
                <span className="inline-flex items-center gap-1" style={{ color: "var(--text-muted)" }}>
                  <Layers className="h-3 w-3" /> Organizational Unit
                </span>
              )}
              <Link
                href={`/researchers?department=${encodeURIComponent(u.name)}`}
                className="font-semibold hover:underline"
                style={{ color: "var(--accent-primary)" }}
              >
                Researchers →
              </Link>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
