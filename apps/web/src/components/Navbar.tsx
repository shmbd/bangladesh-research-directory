"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  BookOpen,
  Building2,
  Menu,
  Moon,
  ShieldCheck,
  Sun,
  UserPlus,
  X,
} from "lucide-react";

const PRIMARY_NAV = [
  { href: "/", label: "Home" },
  { href: "/researchers", label: "Researchers" },
  { href: "/institutions", label: "Institutions" },
  { href: "/departments", label: "Departments" },
  { href: "/research-fields", label: "Research Fields" },
  { href: "/publications", label: "Publications" },
  { href: "/research-groups", label: "Research Groups" },
  { href: "/collaborations", label: "Collaborations" },
  { href: "/analytics", label: "Research Analytics" },
  { href: "/about", label: "About" },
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
      {/* Top Institutional Utility Bar */}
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
            <ShieldCheck className="h-3.5 w-3.5" style={{ color: "var(--accent-primary)" }} />
            <span>
              National Research Intelligence Infrastructure — Evidence-Based Scholarly Registry
            </span>
          </div>
          <div className="flex items-center gap-4">
            <Link
              href="/claim"
              id="nav-claim-profile"
              className="inline-flex items-center gap-1 font-medium hover:underline"
              style={{ color: "var(--accent-primary)" }}
            >
              <UserPlus className="h-3.5 w-3.5" />
              Claim / Submit Profile
            </Link>
            <a
              href="/api/docs"
              target="_blank"
              rel="noreferrer"
              id="nav-api-docs"
              className="hidden sm:inline-flex items-center gap-1 hover:underline"
            >
              <BookOpen className="h-3.5 w-3.5" />
              Public API v1
            </a>
            <Link
              href="/admin"
              id="nav-admin-console"
              className="font-medium hover:underline"
            >
              Admin Console
            </Link>
          </div>
        </div>
      </div>

      {/* Main Brand + Primary Navigation */}
      <div className="brd-container">
        <div className="flex items-center justify-between gap-4 py-3">
          <Link href="/" id="nav-brand-home" className="flex items-center gap-3 group">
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
                Scientists, Researchers &amp; Academicians Database
              </div>
            </div>
          </Link>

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
              className="brd-btn-secondary xl:hidden !px-2.5 !py-2"
            >
              {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
          </div>
        </div>

        {/* Desktop 10-Item Primary Navigation Bar */}
        <nav
          aria-label="Primary navigation"
          className="hidden xl:flex items-center gap-1 border-t py-1.5 overflow-x-auto"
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
                className="px-2.5 py-1.5 rounded-md text-xs font-medium whitespace-nowrap transition-colors"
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

        {/* Mobile / Tablet Navigation Drawer */}
        {mobileOpen && (
          <nav
            aria-label="Mobile navigation"
            className="xl:hidden border-t py-3 grid grid-cols-2 sm:grid-cols-3 gap-1.5"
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
                  className="px-3 py-2 rounded-md text-sm font-medium"
                  style={{
                    backgroundColor: active ? "var(--accent-soft)" : "var(--bg-subtle)",
                    color: active ? "var(--accent-soft-fg)" : "var(--text-primary)",
                  }}
                >
                  {item.label}
                </Link>
              );
            })}
            <Link
              href="/claim"
              onClick={() => setMobileOpen(false)}
              className="px-3 py-2 rounded-md text-sm font-semibold inline-flex items-center gap-1.5"
              style={{
                backgroundColor: "var(--accent-primary)",
                color: "var(--accent-primary-fg)",
              }}
            >
              <Building2 className="h-4 w-4" />
              Claim Profile
            </Link>
          </nav>
        )}
      </div>
    </header>
  );
}
