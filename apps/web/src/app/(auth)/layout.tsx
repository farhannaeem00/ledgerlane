import type { ReactNode } from "react";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main className="flex min-h-screen items-center justify-center bg-surface p-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center justify-center gap-2 text-base font-semibold">
          <span
            className="flex size-6 items-center justify-center rounded-[5px] bg-accent text-xs font-semibold text-white"
            aria-hidden="true"
          >
            L
          </span>
          Ledgerlane
        </div>
        {children}
      </div>
    </main>
  );
}