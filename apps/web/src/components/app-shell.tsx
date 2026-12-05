"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";

type IconName = "overview" | "invoices" | "approvals" | "activity" | "menu";

const ICONS: Record<IconName, ReactNode> = {
  overview: (
    <>
      <rect x="3" y="3" width="7" height="9" rx="1.5" />
      <rect x="14" y="3" width="7" height="5" rx="1.5" />
      <rect x="14" y="12" width="7" height="9" rx="1.5" />
      <rect x="3" y="16" width="7" height="5" rx="1.5" />
    </>
  ),
  invoices: (
    <>
      <path d="M6 3h9l4 4v14H6z" />
      <path d="M9 12h7M9 16h7" />
    </>
  ),
  approvals: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M8 12l3 3 5-6" />
    </>
  ),
  activity: <path d="M3 12h4l3-8 4 16 3-8h4" />,
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
};

function Icon({ name }: { name: IconName }) {
  return (
    <svg
      className="size-4 shrink-0"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {ICONS[name]}
    </svg>
  );
}

const NAV: { href: string; label: string; icon: IconName }[] = [
  { href: "/", label: "Overview", icon: "overview" },
  { href: "/invoices", label: "Invoices", icon: "invoices" },
  { href: "/approvals", label: "Approvals", icon: "approvals" },
  { href: "/activity", label: "Activity", icon: "activity" },
];

function isActive(pathname: string, href: string): boolean {
  return href === "/" ? pathname === "/" : pathname.startsWith(href);
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const current = NAV.find((item) => isActive(pathname, item.href));

  return (
    <div className="flex min-h-screen bg-white">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:rounded-control focus:bg-white focus:px-3 focus:py-2"
      >
        Skip to content
      </a>

      {menuOpen && (
        <button
          type="button"
          aria-label="Close menu"
          className="fixed inset-0 z-20 bg-ink/30 md:hidden"
          onClick={() => setMenuOpen(false)}
        />
      )}

      <aside
        id="sidebar"
        className={`fixed inset-y-0 left-0 z-30 flex w-58 flex-col border-r border-line bg-surface p-2 transition-transform duration-200 md:visible md:static md:translate-x-0 ${
          menuOpen ? "translate-x-0" : "invisible -translate-x-full"
        }`}
      >
        <div className="flex items-center gap-2 px-2 py-1.5 font-semibold">
          <span
            className="flex size-5 items-center justify-center rounded-[5px] bg-accent text-[11px] font-semibold text-white"
            aria-hidden="true"
          >
            L
          </span>
          Ledgerlane
        </div>

        <nav aria-label="Main" className="mt-3 flex flex-col gap-0.5">
          {NAV.map((item) => {
            const active = isActive(pathname, item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                onClick={() => setMenuOpen(false)}
                className={`flex items-center gap-2 rounded-control px-2 py-1.5 font-medium ${
                  active
                    ? "bg-active font-semibold text-ink"
                    : "text-zinc-700 hover:bg-hover"
                }`}
              >
                <Icon name={item.icon} />
                {item.label}
              </Link>
            );
          })}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 items-center gap-2 border-b border-line px-4 md:px-6">
          <button
            type="button"
            className="btn md:hidden"
            aria-label="Open menu"
            aria-expanded={menuOpen}
            aria-controls="sidebar"
            onClick={() => setMenuOpen((open) => !open)}
          >
            <Icon name="menu" />
          </button>
          <span className="text-muted">Ledgerlane</span>
          <span className="text-muted" aria-hidden="true">
            /
          </span>
          <span className="font-semibold">{current?.label ?? "Page"}</span>
          <span className="flex-1" />
          <Link href="/invoices" className="btn btn-primary">
            Import invoices
          </Link>
        </header>

        <main id="main" className="mx-auto w-full max-w-6xl flex-1 p-4 md:p-6">
          {children}
        </main>
      </div>
    </div>
  );
}