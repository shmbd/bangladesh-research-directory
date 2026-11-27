"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Menu, Moon, ShieldCheck, Sun, X } from "lucide-react";

const PRIMARY_NAV = [
  { href: "/", label: "Home", id: "nav-tab-home" },
  { href: "/researchers", label: "Researchers / Academicians", id: "nav-tab-researchers" },
  { href: "/institutions", label: "Institutions", id: "nav-tab-institutions" },
  { href: "/research-fields", label: "Research Fields", id: "nav-tab-research-fields" },
];

export function Navbar() {
  const pathname = usePathname();
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const stored = window.localStorage.getItem("brd-theme") as "light" | "dark" | null;
    const initial =
      stored ||
      (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    setTheme(initial);
    document.documentElement.setAttribute("data-theme", initial);
  }, []);

  const toggleTheme = () => {
    const next = theme === "light" ? "dark" : "light";
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    window.localStorage.setItem("brd-theme", next);
  };

  return (
    <header
      className="sticky top-0 z-40 border-b"
      style={{
        backgroundColor: "var(--bg-surface)",
        borderColor: "var(--border-subtle)",
      }}
    >
      {/* Institutional Scope Strip */}
      <div
        className="border-b text-xs"
        style={{
          backgroundColor: "var(--bg-subtle)",
          borderColor: "var(--border-subtle)",
          color: "var(--text-secondary)",
        }}
      >
        <div className="brd-container flex flex-wrap items-center justify-between gap-2 py-1.5">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--accent-primary)" }} />
            <span>
              Initial Cohort: <strong>University of Dhaka (DU)</strong> · Inclusion Criteria: <strong>Assistant Professor+</strong> &amp; <strong>10+ Publications</strong>
            </span>
          </div>
          <span className="hidden md:inline font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
            ORCID v3.0 &amp; ROR v2 Verified Registry
          </span>
        </div>
      </div>

      {/* Main Brand + Streamlined 4-Tab Primary Navigation */}
      <div className="brd-container">
        <div className="flex items-center justify-between gap-4 py-3">
          <Link href="/" id="nav-brand-home" className="flex items-center gap-3 group shrink-0">
            <div
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg font-serif text-lg font-bold"
              style={{
                backgroundColor: "var(--accent-primary)",
                color: "var(--accent-primary-fg)",
              }}
              aria-hidden="true"
            >
              BRD
            </div>
            <div>
              <div className="font-serif text-base sm:text-lg font-bold leading-tight">
                Bangladesh Research Directory
              </div>
              <div
                className="text-xs leading-tight"
                style={{ color: "var(--text-muted)" }}
              >
                Academicians, Institutions &amp; Research Fields
              </div>
            </div>
          </Link>

          {/* Desktop 4-Tab Primary Navigation */}
          <nav
            aria-label="Primary navigation"
            className="hidden lg:flex items-center gap-1.5"
          >
            {PRIMARY_NAV.map((item) => {
              const active =
                item.href === "/"
                  ? pathname === "/"
                  : pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  id={item.id}
                  href={item.href}
                  className="px-3.5 py-2 rounded-md text-sm font-medium whitespace-nowrap transition-colors"
                  style={{
                    backgroundColor: active ? "var(--accent-soft)" : "transparent",
                    color: active ? "var(--accent-soft-fg)" : "var(--text-secondary)",
                  }}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-2">
            <button
              type="button"
              id="btn-theme-toggle"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "light" ? "dark" : "light"} mode`}
              className="brd-btn-secondary !px-2.5 !py-2"
            >
              {theme === "light" ? (
                <Moon className="h-4 w-4" />
              ) : (
                <Sun className="h-4 w-4" />
              )}
            </button>
            <button
              type="button"
              id="btn-mobile-menu"
              onClick={() => setMobileOpen((v) => !v)}
              aria-label="Toggle navigation menu"
              className="brd-btn-secondary lg:hidden !px-2.5 !py-2"
            >
              {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
          </div>
        </div>

        {/* Mobile / Tablet 4-Tab Navigation Drawer */}
        {mobileOpen && (
          <nav
            aria-label="Mobile navigation"
            className="lg:hidden border-t py-3 grid grid-cols-1 sm:grid-cols-2 gap-1.5"
            style={{ borderColor: "var(--border-subtle)" }}
          >
            {PRIMARY_NAV.map((item) => {
              const active =
                item.href === "/"
                  ? pathname === "/"
                  : pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileOpen(false)}
                  className="px-3.5 py-2.5 rounded-md text-sm font-medium"
                  style={{
                    backgroundColor: active ? "var(--accent-soft)" : "var(--bg-subtle)",
                    color: active ? "var(--accent-soft-fg)" : "var(--text-primary)",
                  }}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        )}
      </div>
    </header>
  );
}
