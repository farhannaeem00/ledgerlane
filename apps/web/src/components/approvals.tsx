"use client";

import { useEffect, useState } from "react";
import { DraftDetail } from "@/components/draft-detail";
import { apiFetch } from "@/lib/api";
import {
  TONE_LABEL,
  errorMessage,
  type ApprovalPage,
  type PipelineResult,
  type ReminderStatus,
} from "@/lib/approvals";
import { formatMoney } from "@/lib/format";

const LIST_LIMIT = 50;

const TABS: { status: ReminderStatus; label: string; empty: string }[] = [
  {
    status: "pending_approval",
    label: "Ready to approve",
    empty:
      "Nothing is waiting for approval. Run the agents to look for overdue invoices.",
  },
  {
    status: "draft",
    label: "Needs attention",
    empty: "No drafts need attention.",
  },
  { status: "failed", label: "Failed", empty: "No failed sends." },
  { status: "sent", label: "Sent", empty: "Nothing has been sent yet." },
];

type Counts = Partial<Record<ReminderStatus, number>>;

type ListResult = {
  key: string;
  tab: ReminderStatus;
  page?: ApprovalPage;
  error?: string;
};

function ListSkeleton() {
  return (
    <div className="animate-pulse space-y-3 p-4" aria-busy="true">
      {[0, 1, 2, 3].map((row) => (
        <div key={row} className="space-y-2">
          <div className="h-4 w-2/3 rounded bg-hover" />
          <div className="h-3 w-full rounded bg-hover" />
        </div>
      ))}
    </div>
  );
}

export function ApprovalsPage() {
  const [tab, setTab] = useState<ReminderStatus>("pending_approval");
  const [version, setVersion] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [listResult, setListResult] = useState<ListResult | null>(null);
  const [counts, setCounts] = useState<Counts>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const key = `${tab}:${version}`;

  useEffect(() => {
    let cancelled = false;
    apiFetch<ApprovalPage>(`/approvals?status=${tab}&limit=${LIST_LIMIT}`)
      .then((page) => {
        if (!cancelled) setListResult({ key, tab, page });
      })
      .catch((caught: unknown) => {
        if (!cancelled) setListResult({ key, tab, error: errorMessage(caught) });
      });
    return () => {
      cancelled = true;
    };
  }, [tab, key]);

  useEffect(() => {
    let cancelled = false;
    Promise.all(
      TABS.map((item) =>
        apiFetch<ApprovalPage>(`/approvals?status=${item.status}&limit=1`).then(
          (page) => [item.status, page.total] as const,
        ),
      ),
    )
      .then((entries) => {
        if (!cancelled) setCounts(Object.fromEntries(entries) as Counts);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [version]);

  const current = listResult?.tab === tab ? listResult : null;
  const items = current?.page?.items ?? [];
  const refreshing = current !== null && current.key !== key;
  const selected = items.find((item) => item.id === selectedId) ?? items[0] ?? null;
  const activeTab = TABS.find((item) => item.status === tab) ?? TABS[0];

  function refresh() {
    setVersion((count) => count + 1);
  }

  function handleChanged(message: string) {
    setNotice(message);
    refresh();
  }

  function handleMoved(status: ReminderStatus, id: string, message: string) {
    setTab(status);
    setSelectedId(id);
    setNotice(message);
    refresh();
  }

  async function runAgents() {
    setRunning(true);
    setRunError(null);
    setNotice(null);
    try {
      const result = await apiFetch<PipelineResult>("/agents/run", {
        method: "POST",
      });
      setNotice(
        result.drafted === 0
          ? "The agents found nothing new to draft."
          : `${result.drafted} new ${result.drafted === 1 ? "draft" : "drafts"}: ${result.ready_for_approval} ready to approve, ${result.flagged} need attention.`,
      );
      refresh();
    } catch (caught) {
      setRunError(errorMessage(caught));
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Approvals</h1>
          <p className="text-muted">
            Review what your agents drafted. Nothing is sent until you approve
            it.
          </p>
        </div>
        <button
          type="button"
          className="btn disabled:opacity-60"
          disabled={running}
          onClick={runAgents}
        >
          {running ? "Running agents..." : "Run agents now"}
        </button>
      </header>

      {runError && (
        <p
          role="alert"
          className="rounded-panel bg-danger-soft px-3 py-2 text-danger"
        >
          {runError}
        </p>
      )}
      {notice && (
        <p
          role="status"
          className="rounded-panel bg-accent-soft px-3 py-2 text-accent"
        >
          {notice}
        </p>
      )}

      <div
        role="group"
        aria-label="Approval queues"
        className="flex gap-5 overflow-x-auto border-b border-line"
      >
        {TABS.map((item) => {
          const active = item.status === tab;
          const count = counts[item.status];
          return (
            <button
              key={item.status}
              type="button"
              aria-pressed={active}
              onClick={() => {
                setTab(item.status);
                setSelectedId(null);
                setNotice(null);
              }}
              className={`-mb-px border-b-2 py-2 font-medium whitespace-nowrap ${
                active
                  ? "border-accent font-semibold text-ink"
                  : "border-transparent text-muted hover:text-ink"
              }`}
            >
              {item.label}
              {count !== undefined && (
                <span className="ml-1.5 text-muted">{count}</span>
              )}
            </button>
          );
        })}
      </div>

      <div className="panel flex flex-col overflow-hidden lg:min-h-[28rem] lg:flex-row">
        <div className="border-b border-line lg:w-80 lg:shrink-0 lg:border-r lg:border-b-0">
          {current === null ? (
            <ListSkeleton />
          ) : current.error ? (
            <div
              role="alert"
              className="m-3 space-y-2 rounded-panel bg-danger-soft p-3 text-danger"
            >
              <p>
                <strong>Could not load this queue.</strong> {current.error}
              </p>
              <button type="button" className="btn" onClick={refresh}>
                Try again
              </button>
            </div>
          ) : items.length === 0 ? (
            <div className="space-y-3 p-6 text-center text-muted">
              <p>{activeTab.empty}</p>
              {tab === "pending_approval" && (
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={running}
                  onClick={runAgents}
                >
                  Run agents now
                </button>
              )}
            </div>
          ) : (
            <ul
              className={`max-h-80 overflow-y-auto lg:max-h-[40rem] ${refreshing ? "opacity-60" : ""}`}
              aria-label={activeTab.label}
            >
              {items.map((item) => {
                const active = item.id === selected?.id;
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedId(item.id)}
                      aria-current={active ? "true" : undefined}
                      className={`block w-full border-b border-line px-4 py-3 text-left ${
                        active ? "bg-accent-soft" : "hover:bg-surface"
                      }`}
                    >
                      <span className="flex justify-between gap-2 font-semibold">
                        <span className="truncate">{item.customer_name}</span>
                        <span>
                          {formatMoney(item.amount_cents, item.currency)}
                        </span>
                      </span>
                      <span className="block truncate text-muted">
                        {item.subject}
                      </span>
                      <span className="mt-1.5 flex items-center gap-2">
                        <span className="badge bg-hover text-ink">
                          {TONE_LABEL[item.tone]}
                        </span>
                        {item.days_late > 0 && (
                          <span className="text-xs text-muted">
                            {item.days_late} days late
                          </span>
                        )}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className="min-w-0 flex-1">
          {selected ? (
            <DraftDetail
              key={`${selected.id}:${selected.status}:${selected.subject}`}
              item={selected}
              onChanged={handleChanged}
              onMoved={handleMoved}
            />
          ) : (
            <p className="p-8 text-center text-muted">
              Select a draft to review it.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}