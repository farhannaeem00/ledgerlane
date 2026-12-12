"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import {
  errorMessage,
  formatDateTime,
  type AgentRun,
  type AgentRunPage,
} from "@/lib/approvals";

const PAGE_SIZE = 25;

const AGENTS = [
  { value: "", label: "All agents" },
  { value: "monitor", label: "Monitor" },
  { value: "risk", label: "Risk" },
  { value: "writer", label: "Writer" },
  { value: "reviewer", label: "Reviewer" },
  { value: "delivery", label: "Delivery" },
];

const AGENT_LABEL: Record<AgentRun["agent"], string> = {
  monitor: "Monitor",
  risk: "Risk",
  writer: "Writer",
  reviewer: "Reviewer",
  delivery: "Delivery",
};

const RUN_DOT: Record<AgentRun["status"], string> = {
  success: "bg-success",
  failed: "bg-danger",
  needs_review: "bg-amber-600",
};

const STATUS_NOTE: Partial<
  Record<AgentRun["status"], { label: string; className: string }>
> = {
  failed: { label: "Failed", className: "badge-danger" },
  needs_review: { label: "Needs review", className: "badge-warning" },
};

type Result = { key: string; page?: AgentRunPage; error?: string };

function FeedSkeleton() {
  return (
    <div className="animate-pulse divide-y divide-line" aria-busy="true">
      {[0, 1, 2, 3, 4, 5].map((row) => (
        <div key={row} className="flex gap-3 px-4 py-3">
          <div className="mt-1.5 size-2 rounded-full bg-hover" />
          <div className="flex-1 space-y-2">
            <div className="h-4 w-3/4 rounded bg-hover" />
            <div className="h-3 w-1/4 rounded bg-hover" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function ActivityFeed() {
  const [agent, setAgent] = useState("");
  const [offset, setOffset] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const key = `${agent}|${offset}|${attempt}`;

  useEffect(() => {
    let cancelled = false;
    const params = new URLSearchParams({
      limit: String(PAGE_SIZE),
      offset: String(offset),
    });
    if (agent) params.set("agent", agent);

    apiFetch<AgentRunPage>(`/agents/runs?${params.toString()}`)
      .then((page) => {
        if (!cancelled) setResult({ key, page });
      })
      .catch((caught: unknown) => {
        if (!cancelled) setResult({ key, error: errorMessage(caught) });
      });
    return () => {
      cancelled = true;
    };
  }, [agent, offset, key]);

  const settled = result?.key === key;
  const error = settled ? result?.error : undefined;
  const page = result?.page;
  const total = page?.total ?? 0;
  const from = total === 0 ? 0 : offset + 1;
  const to = Math.min(offset + PAGE_SIZE, total);

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Activity</h1>
          <p className="text-muted">
            Everything your agents have done, newest first.
          </p>
        </div>
        <div>
          <label htmlFor="agent-filter" className="sr-only">
            Filter by agent
          </label>
          <select
            id="agent-filter"
            value={agent}
            onChange={(event) => {
              setAgent(event.target.value);
              setOffset(0);
            }}
            className="h-8 rounded-control border border-line-strong bg-white px-2.5"
          >
            {AGENTS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </div>
      </header>

      <section className="panel overflow-hidden" aria-label="Agent activity">
        {error ? (
          <div
            role="alert"
            className="m-3 flex flex-wrap items-center gap-3 rounded-panel bg-danger-soft p-4 text-danger"
          >
            <span>
              <strong>Could not load the activity.</strong> {error}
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
          <FeedSkeleton />
        ) : total === 0 ? (
          <div className="flex flex-col items-center gap-1 p-10 text-center">
            <h2 className="text-sm font-semibold">No activity yet</h2>
            <p className="max-w-sm text-muted">
              {agent
                ? "This agent has not done anything yet."
                : "Import invoices and run the agents. Every step they take will appear here."}
            </p>
          </div>
        ) : (
          <ol
            className={`divide-y divide-line transition-opacity ${settled ? "" : "opacity-60"}`}
            aria-busy={!settled}
          >
            {page.items.map((entry) => {
              const note = STATUS_NOTE[entry.status];
              return (
                <li key={entry.id} className="flex gap-3 px-4 py-3">
                  <span
                    className={`mt-1.5 size-2 shrink-0 rounded-full ${RUN_DOT[entry.status]}`}
                    aria-hidden="true"
                  />
                  <div className="min-w-0 flex-1">
                    <p>
                      <strong>{AGENT_LABEL[entry.agent]}</strong>{" "}
                      <span className="text-muted">{entry.summary}</span>
                    </p>
                    {note && (
                      <span className={`badge mt-1 ${note.className}`}>
                        {note.label}
                      </span>
                    )}
                  </div>
                  <time
                    dateTime={entry.created_at}
                    className="shrink-0 text-xs text-muted"
                  >
                    {formatDateTime(entry.created_at)}
                  </time>
                </li>
              );
            })}
          </ol>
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