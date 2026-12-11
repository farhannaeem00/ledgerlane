"use client";

import { useEffect, useState } from "react";
import { ImportPanel } from "@/components/import-panel";
import { ApiError, apiFetch } from "@/lib/api";
import {
  daysBetween,
  formatDate,
  formatMoney,
  localTodayIso,
} from "@/lib/format";
import type { Invoice, InvoicePage, InvoiceStatus } from "@/lib/types";

const PAGE_SIZE = 25;

const FILTERS = [
  { value: "", label: "All statuses" },
  { value: "open", label: "Open" },
  { value: "overdue", label: "Overdue" },
  { value: "paid", label: "Paid" },
];

const STATUS_BADGE: Record<InvoiceStatus, { label: string; className: string }> = {
  draft: { label: "Draft", className: "bg-hover text-ink" },
  open: { label: "Open", className: "badge-accent" },
  overdue: { label: "Overdue", className: "badge-danger" },
  paid: { label: "Paid", className: "badge-success" },
  void: { label: "Void", className: "bg-hover text-muted" },
};

const INPUT_CLASS =
  "h-8 rounded-control border border-line-strong bg-white px-2.5 placeholder:text-muted/70";

type Result = { key: string; page?: InvoicePage; today?: string; error?: string };

function isUnpaid(invoice: Invoice): boolean {
  return invoice.status === "open" || invoice.status === "overdue";
}

function timingOf(invoice: Invoice, today: string): string {
  if (invoice.status === "paid") {
    return invoice.paid_at
      ? `Paid ${formatDate(invoice.paid_at.slice(0, 10))}`
      : "Paid";
  }
  if (invoice.status === "void") return "-";
  const difference = daysBetween(invoice.due_date, today);
  if (difference > 0) {
    return `${difference} ${difference === 1 ? "day" : "days"} late`;
  }
  if (difference === 0) return "Due today";
  return `Due in ${-difference} ${difference === -1 ? "day" : "days"}`;
}

function RiskCell({ invoice }: { invoice: Invoice }) {
  if (!isUnpaid(invoice)) return <span className="text-muted">-</span>;
  const score = invoice.risk_score;
  if (score === null) return <span className="text-muted">Not scored</span>;
  const level =
    score >= 50
      ? { label: "High", dot: "bg-danger" }
      : score >= 25
        ? { label: "Medium", dot: "bg-amber-600" }
        : { label: "Low", dot: "bg-success" };
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={`size-1.5 rounded-full ${level.dot}`} aria-hidden="true" />
      {level.label}
    </span>
  );
}

function TableSkeleton() {
  return (
    <div className="animate-pulse space-y-3 p-4" aria-busy="true">
      {[0, 1, 2, 3, 4, 5].map((row) => (
        <div key={row} className="flex gap-4">
          <div className="h-4 w-1/4 rounded bg-hover" />
          <div className="h-4 w-1/6 rounded bg-hover" />
          <div className="h-4 w-1/6 rounded bg-hover" />
          <div className="h-4 w-1/6 rounded bg-hover" />
          <div className="h-4 w-1/6 rounded bg-hover" />
        </div>
      ))}
    </div>
  );
}

export function InvoicesPage() {
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const key = `${search}|${status}|${offset}|${attempt}`;

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(searchInput.trim());
      setOffset(0);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    let cancelled = false;
    const params = new URLSearchParams({
      limit: String(PAGE_SIZE),
      offset: String(offset),
    });
    if (search) params.set("search", search);
    if (status) params.set("status", status);

    apiFetch<InvoicePage>(`/invoices?${params.toString()}`)
      .then((page) => {
        if (!cancelled) setResult({ key, page, today: localTodayIso() });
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
  }, [search, status, offset, key]);

  async function markPaid(invoice: Invoice) {
    setBusyId(invoice.id);
    setActionError(null);
    try {
      await apiFetch(`/invoices/${invoice.id}/mark-paid`, { method: "POST" });
      setConfirmingId(null);
      setAttempt((count) => count + 1);
    } catch (caught) {
      setActionError(
        caught instanceof ApiError ? caught.message : "Something went wrong",
      );
    } finally {
      setBusyId(null);
    }
  }

  function refreshAfterImport() {
    setOffset(0);
    setAttempt((count) => count + 1);
  }

  function clearFilters() {
    setSearchInput("");
    setSearch("");
    setStatus("");
    setOffset(0);
  }

  const settled = result?.key === key;
  const error = settled ? result?.error : undefined;
  const page = result?.page;
  const today = result?.today ?? "";
  const total = page?.total ?? 0;
  const from = total === 0 ? 0 : offset + 1;
  const to = Math.min(offset + PAGE_SIZE, total);
  const filtered = search !== "" || status !== "";

  return (
    <div className="space-y-4">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">Invoices</h1>
        <p className="text-muted">
          Every invoice your agents are watching. Import more at any time.
        </p>
      </header>

      <ImportPanel onImported={refreshAfterImport} />

      <section className="panel overflow-hidden" aria-label="Invoice list">
        <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
          <input
            type="search"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder="Search customer or invoice number"
            aria-label="Search invoices"
            className={`${INPUT_CLASS} w-72 max-w-full`}
          />
          <select
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setOffset(0);
            }}
            aria-label="Filter by status"
            className={INPUT_CLASS}
          >
            {FILTERS.map((filter) => (
              <option key={filter.value} value={filter.value}>
                {filter.label}
              </option>
            ))}
          </select>
        </div>

        {actionError && (
          <p
            role="alert"
            className="m-3 rounded-control bg-danger-soft px-3 py-2 text-danger"
          >
            {actionError}
          </p>
        )}

        {error ? (
          <div
            role="alert"
            className="m-3 flex flex-wrap items-center gap-3 rounded-panel bg-danger-soft p-4 text-danger"
          >
            <span>
              <strong>Could not load invoices.</strong> {error}
            </span>
            <button
              type="button"
              className="btn ml-auto"
              onClick={() => setAttempt((count) => count + 1)}
            >
              Try again
            </button>
          </div>
        ) : !page ? (
          <TableSkeleton />
        ) : total === 0 ? (
          <div className="flex flex-col items-center gap-2 p-10 text-center">
            <h2 className="text-sm font-semibold">
              {filtered ? "No invoices match" : "No invoices yet"}
            </h2>
            <p className="max-w-sm text-muted">
              {filtered
                ? "Try a different search or status."
                : "Import a CSV file above to see your invoices here."}
            </p>
            {filtered && (
              <button type="button" className="btn mt-1" onClick={clearFilters}>
                Clear filters
              </button>
            )}
          </div>
        ) : (
          <div
            className={`overflow-x-auto transition-opacity ${settled ? "" : "opacity-60"}`}
            aria-busy={!settled}
          >
            <table className="w-full border-collapse text-left">
              <caption className="sr-only">Invoices</caption>
              <thead>
                <tr className="border-b border-line bg-surface text-xs font-medium text-muted">
                  <th scope="col" className="px-4 py-2 font-medium">Customer</th>
                  <th scope="col" className="px-4 py-2 font-medium">Amount</th>
                  <th scope="col" className="px-4 py-2 font-medium">Due date</th>
                  <th scope="col" className="px-4 py-2 font-medium">Timing</th>
                  <th scope="col" className="px-4 py-2 font-medium">Risk</th>
                  <th scope="col" className="px-4 py-2 font-medium">Status</th>
                  <th scope="col" className="px-4 py-2">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {page.items.map((invoice) => {
                  const badge = STATUS_BADGE[invoice.status];
                  const busy = busyId === invoice.id;
                  return (
                    <tr
                      key={invoice.id}
                      className="border-b border-line last:border-b-0 hover:bg-surface"
                    >
                      <td className="px-4 py-2.5">
                        <p className="font-semibold">{invoice.customer.name}</p>
                        <p className="text-xs text-muted">
                          {invoice.invoice_number}
                        </p>
                      </td>
                      <td className="px-4 py-2.5 font-semibold">
                        {formatMoney(invoice.amount_cents, invoice.currency, 2)}
                      </td>
                      <td className="px-4 py-2.5 text-muted">
                        {formatDate(invoice.due_date)}
                      </td>
                      <td className="px-4 py-2.5">{timingOf(invoice, today)}</td>
                      <td className="px-4 py-2.5">
                        <RiskCell invoice={invoice} />
                      </td>
                      <td className="px-4 py-2.5">
                        <span className={`badge ${badge.className}`}>
                          {badge.label}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        {isUnpaid(invoice) &&
                          (confirmingId === invoice.id ? (
                            <span className="inline-flex gap-1.5">
                              <button
                                type="button"
                                className="btn btn-primary h-7 disabled:opacity-60"
                                disabled={busy}
                                onClick={() => markPaid(invoice)}
                              >
                                {busy ? "Saving..." : "Confirm paid"}
                              </button>
                              <button
                                type="button"
                                className="btn h-7"
                                disabled={busy}
                                onClick={() => setConfirmingId(null)}
                              >
                                Cancel
                              </button>
                            </span>
                          ) : (
                            <button
                              type="button"
                              className="btn h-7"
                              aria-label={`Mark invoice ${invoice.invoice_number} as paid`}
                              onClick={() => {
                                setActionError(null);
                                setConfirmingId(invoice.id);
                              }}
                            >
                              Mark paid
                            </button>
                          ))}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {page && total > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-4 py-2.5 text-muted">
            <span>
              Showing {from} to {to} of {total}
            </span>
            <span className="flex gap-2">
              <button
                type="button"
                className="btn disabled:opacity-50"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              >
                Previous
              </button>
              <button
                type="button"
                className="btn disabled:opacity-50"
                disabled={offset + PAGE_SIZE >= total}
                onClick={() => setOffset(offset + PAGE_SIZE)}
              >
                Next
              </button>
            </span>
          </div>
        )}
      </section>
    </div>
  );
}