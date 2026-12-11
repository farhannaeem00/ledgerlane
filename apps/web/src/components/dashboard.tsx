"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { RecoveryChart } from "@/components/recovery-chart";
import { ApiError, apiFetch } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import type { DashboardSummary } from "@/lib/types";

const RANGES = [7, 30, 90] as const;

const AGING_COLORS: Record<string, string> = {
  not_due: "bg-zinc-400",
  late_1_30: "bg-amber-600",
  late_31_60: "bg-orange-700",
  late_60_plus: "bg-danger",
};

type Result = { key: string; summary?: DashboardSummary; error?: string };

function Stat({
  label,
  value,
  note,
}: {
  label: string;
  value: string;
  note: ReactNode;
}) {
  return (
    <div className="border-b border-line p-4 last:border-b-0 lg:border-r lg:border-b-0 lg:last:border-r-0">
      <p className="text-muted">{label}</p>
      <p className="mt-1 text-2xl leading-tight font-semibold tracking-tight">
        {value}
      </p>
      <div className="mt-2">{note}</div>
    </div>
  );
}

function EmptyState() {
  return (
    <section className="panel flex flex-col items-center gap-2 p-10 text-center">
      <svg
        className="size-7 text-muted"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M6 3h9l4 4v14H6z" />
        <path d="M9 12h7M9 16h7" />
      </svg>
      <h2 className="text-sm font-semibold">No invoices yet</h2>
      <p className="max-w-sm text-muted">
        Import a CSV file to see what you are owed. Your agents start working as
        soon as an invoice goes overdue.
      </p>
      <Link href="/invoices" className="btn btn-primary mt-2">
        Import invoices
      </Link>
    </section>
  );
}

function DashboardSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading overview">
      <div className="panel grid animate-pulse gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4">
        {[0, 1, 2, 3].map((item) => (
          <div key={item} className="space-y-2">
            <div className="h-3 w-24 rounded bg-hover" />
            <div className="h-7 w-28 rounded bg-hover" />
            <div className="h-5 w-20 rounded bg-hover" />
          </div>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="panel h-64 animate-pulse bg-surface lg:col-span-2" />
        <div className="panel h-64 animate-pulse bg-surface" />
      </div>
    </div>
  );
}

function SummaryView({
  summary,
  loading,
}: {
  summary: DashboardSummary;
  loading: boolean;
}) {
  const { currency } = summary;
  const agingTotal = summary.aging.reduce(
    (sum, bucket) => sum + bucket.amount_cents,
    0,
  );
  const hasData =
    summary.aging.some((bucket) => bucket.count > 0) ||
    summary.recovered_count > 0 ||
    summary.average_days_to_pay !== null;

  if (!hasData) return <EmptyState />;

  const pending = summary.pending_approvals;
  const average = summary.average_days_to_pay;

  return (
    <div
      className={`space-y-4 transition-opacity ${loading ? "opacity-60" : ""}`}
      aria-busy={loading}
    >
      {pending > 0 && (
        <div className="flex flex-wrap items-center gap-3 rounded-panel bg-accent-soft py-2 pr-2 pl-3.5 text-accent">
          <span>
            <strong>
              {pending} {pending === 1 ? "draft is" : "drafts are"}
            </strong>{" "}
            waiting for your approval. Nothing is sent until you approve it.
          </span>
          <Link href="/approvals" className="btn btn-primary ml-auto h-7">
            Review drafts
          </Link>
        </div>
      )}

      <section
        aria-label="Key numbers"
        className="panel grid overflow-hidden sm:grid-cols-2 lg:grid-cols-4"
      >
        <Stat
          label="Outstanding"
          value={formatMoney(summary.outstanding_cents, currency)}
          note={
            <span className="badge bg-hover text-ink">
              {summary.overdue_count} overdue
            </span>
          }
        />
        <Stat
          label={`Recovered, last ${summary.days} days`}
          value={formatMoney(summary.recovered_cents, currency)}
          note={
            <span className="badge badge-success">
              {summary.recovered_count}{" "}
              {summary.recovered_count === 1 ? "invoice" : "invoices"} paid
              after being late
            </span>
          }
        />
        <Stat
          label="Average days to pay"
          value={average === null ? "No data yet" : `${average} days`}
          note={
            <span className="text-xs text-muted">
              From issue date to payment
            </span>
          }
        />
        <Stat
          label="Awaiting approval"
          value={String(pending)}
          note={
            <Link
              href="/approvals"
              className="text-xs font-medium text-accent hover:underline"
            >
              Review drafts
            </Link>
          }
        />
      </section>

      <div className="grid gap-4 lg:grid-cols-3">
        <section className="panel lg:col-span-2">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <h2 className="text-sm font-semibold">Recovered cash</h2>
            <span className="flex items-center gap-1.5 text-muted">
              <span className="size-1.5 rounded-full bg-accent" />
              Per day
            </span>
          </div>
          <div className="px-4 pt-3 pb-2">
            <RecoveryChart data={summary.recovered_daily} currency={currency} />
          </div>
        </section>

        <section className="panel">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <h2 className="text-sm font-semibold">Aging</h2>
            <span className="text-muted">
              {formatMoney(agingTotal, currency)} total
            </span>
          </div>
          <ul className="space-y-4 p-4">
            {summary.aging.map((bucket) => {
              const share =
                agingTotal > 0 ? (bucket.amount_cents / agingTotal) * 100 : 0;
              return (
                <li key={bucket.key}>
                  <div className="flex justify-between gap-2">
                    <span>{bucket.label}</span>
                    <span>
                      <strong>{formatMoney(bucket.amount_cents, currency)}</strong>{" "}
                      <span className="text-muted">{Math.round(share)}%</span>
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 rounded-full bg-hover">
                    <div
                      className={`h-1.5 rounded-full ${AGING_COLORS[bucket.key] ?? "bg-zinc-400"}`}
                      style={{ width: `${share}%` }}
                    />
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      </div>
    </div>
  );
}

export function Dashboard() {
  const [days, setDays] = useState<number>(30);
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const key = `${days}:${attempt}`;

  useEffect(() => {
    let cancelled = false;
    apiFetch<DashboardSummary>(`/dashboard/summary?days=${days}`)
      .then((summary) => {
        if (!cancelled) setResult({ key, summary });
      })
      .catch((caught: unknown) => {
        if (cancelled) return;
        setResult({
          key,
          error:
            caught instanceof ApiError ? caught.message : "Something went wrong",
        });
      });
    return () => {
      cancelled = true;
    };
  }, [days, key]);

  const settled = result?.key === key;
  const error = settled ? result?.error : undefined;
  const summary = result?.summary;

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Overview</h1>
          <p className="text-muted">
            What you are owed, and what your agents have recovered.
          </p>
        </div>
        <div
          role="group"
          aria-label="Date range"
          className="inline-flex rounded-control border border-line-strong bg-surface p-0.5"
        >
          {RANGES.map((range) => (
            <button
              key={range}
              type="button"
              aria-pressed={days === range}
              onClick={() => setDays(range)}
              className={`rounded-[4px] px-2.5 py-0.5 font-medium ${
                days === range ? "bg-white text-ink shadow-sm" : "text-muted"
              }`}
            >
              {range}d
            </button>
          ))}
        </div>
      </header>

      {error ? (
        <div
          role="alert"
          className="flex flex-wrap items-center gap-3 rounded-panel bg-danger-soft p-4 text-danger"
        >
          <span>
            <strong>Could not load the overview.</strong> {error}
          </span>
          <button
            type="button"
            className="btn ml-auto"
            onClick={() => setAttempt((count) => count + 1)}
          >
            Try again
          </button>
        </div>
      ) : summary ? (
        <SummaryView summary={summary} loading={!settled} />
      ) : (
        <DashboardSkeleton />
      )}
    </div>
  );
}