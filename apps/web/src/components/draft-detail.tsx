"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import {
  TONE_LABEL,
  errorMessage,
  formatDateTime,
  riskLevel,
  type AgentRun,
  type AgentRunPage,
  type Approval,
  type ApprovalEditResult,
  type ApprovalSendResult,
  type ReminderStatus,
} from "@/lib/approvals";
import { formatDate, formatMoney } from "@/lib/format";

type Busy = "save" | "send" | "skip" | "retry" | "recheck" | "email" | null;

const FIELD =
  "w-full rounded-control border border-line-strong bg-white px-2.5 disabled:bg-surface disabled:text-muted";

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

function latestReviewerIssues(trace: AgentRun[] | null, reminderId: string): string[] {
  if (!trace) return [];
  const runs = trace.filter(
    (run) => run.agent === "reviewer" && run.reminder_id === reminderId,
  );
  const issues = runs[runs.length - 1]?.output?.issues;
  return Array.isArray(issues)
    ? issues.filter((issue): issue is string => typeof issue === "string")
    : [];
}

export function DraftDetail({
  item,
  onChanged,
  onMoved,
}: {
  item: Approval;
  onChanged: (message: string) => void;
  onMoved: (status: ReminderStatus, id: string, message: string) => void;
}) {
  const [subject, setSubject] = useState(item.subject);
  const [body, setBody] = useState(item.body);
  const [emailInput, setEmailInput] = useState("");
  const [issues, setIssues] = useState<string[]>([]);
  const [busy, setBusy] = useState<Busy>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmingSend, setConfirmingSend] = useState(false);
  const [trace, setTrace] = useState<AgentRun[] | null>(null);

  const editable = item.status === "draft" || item.status === "pending_approval";
  const dirty = subject.trim() !== item.subject || body.trim() !== item.body;
  const risk = riskLevel(item.risk_score);
  const shownIssues =
    issues.length > 0
      ? issues
      : item.status === "draft"
        ? latestReviewerIssues(trace, item.id)
        : [];

  useEffect(() => {
    let cancelled = false;
    apiFetch<AgentRunPage>(`/agents/runs?invoice_id=${item.invoice_id}&limit=30`)
      .then((page) => {
        if (!cancelled) setTrace([...page.items].reverse());
      })
      .catch(() => {
        if (!cancelled) setTrace([]);
      });
    return () => {
      cancelled = true;
    };
  }, [item.invoice_id, item.status]);

  async function run(name: Exclude<Busy, null>, action: () => Promise<void>) {
    setBusy(name);
    setError(null);
    try {
      await action();
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusy(null);
    }
  }

  function fieldsAreValid(): boolean {
    if (subject.trim() === "" || body.trim() === "") {
      setError("The subject and the message cannot be empty");
      return false;
    }
    return true;
  }

  function saveEdits(): Promise<ApprovalEditResult> {
    return apiFetch<ApprovalEditResult>(`/approvals/${item.id}`, {
      method: "PATCH",
      body: JSON.stringify({ subject: subject.trim(), body: body.trim() }),
    });
  }

  function afterReview(result: ApprovalEditResult, prefix: string) {
    setIssues(result.issues);
    const message =
      result.issues.length > 0
        ? `${prefix} The Reviewer flagged it: ${result.issues.join("; ")}`
        : result.status === "pending_approval"
          ? `${prefix} The draft passed review and is ready to approve.`
          : prefix;
    if (result.status !== item.status) onMoved(result.status, item.id, message);
    else onChanged(message);
  }

  async function handleSave() {
    if (!fieldsAreValid()) return;
    await run("save", async () => afterReview(await saveEdits(), "Saved."));
  }

  async function handleSend() {
    if (!fieldsAreValid()) return;
    await run("send", async () => {
      if (dirty) {
        const edit = await saveEdits();
        if (edit.issues.length > 0) {
          setConfirmingSend(false);
          afterReview(edit, "Not sent.");
          return;
        }
      }
      const result = await apiFetch<ApprovalSendResult>(
        `/approvals/${item.id}/approve-and-send`,
        { method: "POST" },
      );
      onChanged(result.message);
    });
  }

  async function handleRetry() {
    await run("retry", async () => {
      const result = await apiFetch<ApprovalSendResult>(
        `/approvals/${item.id}/retry`,
        { method: "POST" },
      );
      onChanged(result.message);
    });
  }

  async function handleSkip() {
    await run("skip", async () => {
      await apiFetch(`/approvals/${item.id}/skip`, { method: "POST" });
      onChanged("The draft was skipped.");
    });
  }

  async function handleRecheck() {
    await run("recheck", async () => {
      const result = await apiFetch<ApprovalEditResult>(
        `/approvals/${item.id}/recheck`,
        { method: "POST" },
      );
      afterReview(result, "Checked.");
    });
  }

  async function handleSaveEmail() {
    await run("email", async () => {
      await apiFetch(`/customers/${item.customer_id}`, {
        method: "PATCH",
        body: JSON.stringify({ email: emailInput.trim() }),
      });
      const result = await apiFetch<ApprovalEditResult>(
        `/approvals/${item.id}/recheck`,
        { method: "POST" },
      );
      afterReview(result, "Email saved.");
    });
  }

  const working = busy !== null;

  return (
    <section className="flex min-w-0 flex-col" aria-label="Draft details">
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-line p-4">
        <div>
          <h2 className="text-base font-semibold">{item.customer_name}</h2>
          <p className="text-muted">
            Invoice {item.invoice_number} for{" "}
            {formatMoney(item.amount_cents, item.currency, 2)}, due{" "}
            {formatDate(item.due_date)}
            {item.days_late > 0 ? `, ${item.days_late} days late` : ""}
          </p>
        </div>
        <div className="flex gap-1.5">
          {risk && <span className={`badge ${risk.className}`}>{risk.label}</span>}
          <span className="badge badge-warning">{TONE_LABEL[item.tone]}</span>
        </div>
      </div>

      <div className="space-y-4 p-4">
        <p>
          <span className="text-muted">To </span>
          {item.customer_email ? (
            <strong>{item.customer_email}</strong>
          ) : (
            <span className="text-warning">No email address</span>
          )}
        </p>

        {item.status === "failed" && (
          <p className="rounded-control bg-danger-soft px-3 py-2 text-danger">
            The last attempt to send this reminder failed. See the activity
            below, then try again.
          </p>
        )}

        {!item.customer_email && editable && (
          <div className="rounded-control bg-warning-soft p-3 text-warning">
            <p className="font-semibold">This customer has no email address</p>
            <div className="mt-2 flex flex-wrap gap-2">
              <label htmlFor="customer-email" className="sr-only">
                Customer email
              </label>
              <input
                id="customer-email"
                type="email"
                value={emailInput}
                onChange={(event) => setEmailInput(event.target.value)}
                placeholder="name@company.com"
                className={`${FIELD} h-8 max-w-64 text-ink`}
              />
              <button
                type="button"
                className="btn disabled:opacity-60"
                disabled={working || emailInput.trim() === ""}
                onClick={handleSaveEmail}
              >
                {busy === "email" ? "Saving..." : "Save email"}
              </button>
            </div>
          </div>
        )}

        {shownIssues.length > 0 && (
          <div
            role="alert"
            className="rounded-control bg-warning-soft px-3 py-2 text-warning"
          >
            <p className="font-semibold">The Reviewer flagged this draft</p>
            <ul className="mt-1 list-disc pl-5">
              {shownIssues.map((issue) => (
                <li key={issue}>{issue}</li>
              ))}
            </ul>
          </div>
        )}

        <div>
          <label htmlFor="draft-subject" className="mb-1 block font-medium">
            Subject
          </label>
          <input
            id="draft-subject"
            value={subject}
            maxLength={300}
            disabled={!editable || working}
            onChange={(event) => setSubject(event.target.value)}
            className={`${FIELD} h-8`}
          />
        </div>

        <div>
          <label htmlFor="draft-body" className="mb-1 block font-medium">
            Message
          </label>
          <textarea
            id="draft-body"
            rows={10}
            value={body}
            maxLength={5000}
            disabled={!editable || working}
            onChange={(event) => setBody(event.target.value)}
            className={`${FIELD} py-2 leading-relaxed`}
          />
        </div>

        <div>
          <h3 className="mb-2 text-sm font-semibold">Agent activity</h3>
          {trace === null ? (
            <div className="h-10 animate-pulse rounded bg-hover" />
          ) : trace.length === 0 ? (
            <p className="text-muted">No activity recorded yet.</p>
          ) : (
            <ol className="space-y-2">
              {trace.map((entry) => (
                <li key={entry.id} className="flex gap-2.5">
                  <span
                    className={`mt-1.5 size-2 shrink-0 rounded-full ${RUN_DOT[entry.status]}`}
                    aria-hidden="true"
                  />
                  <span className="min-w-0 flex-1">
                    <strong>{AGENT_LABEL[entry.agent]}</strong>{" "}
                    <span className="text-muted">{entry.summary}</span>
                  </span>
                  <span className="shrink-0 text-xs text-muted">
                    {formatDateTime(entry.created_at)}
                  </span>
                </li>
              ))}
            </ol>
          )}
        </div>

        {error && (
          <p
            role="alert"
            className="rounded-control bg-danger-soft px-3 py-2 text-danger"
          >
            {error}
          </p>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2 border-t border-line p-3">
        {item.status === "pending_approval" &&
          (confirmingSend ? (
            <>
              <span className="mr-1">
                This will email <strong>{item.customer_email}</strong>.
              </span>
              <button
                type="button"
                className="btn btn-primary disabled:opacity-60"
                disabled={working}
                onClick={handleSend}
              >
                {busy === "send" ? "Sending..." : "Send email"}
              </button>
              <button
                type="button"
                className="btn"
                disabled={working}
                onClick={() => setConfirmingSend(false)}
              >
                Cancel
              </button>
            </>
          ) : (
            <button
              type="button"
              className="btn btn-primary disabled:opacity-60"
              disabled={working || !item.customer_email}
              onClick={() => {
                if (fieldsAreValid()) setConfirmingSend(true);
              }}
            >
              Approve and send
            </button>
          ))}

        {item.status === "failed" && (
          <button
            type="button"
            className="btn btn-primary disabled:opacity-60"
            disabled={working}
            onClick={handleRetry}
          >
            {busy === "retry" ? "Retrying..." : "Retry sending"}
          </button>
        )}

        {editable && dirty && !confirmingSend && (
          <button
            type="button"
            className="btn disabled:opacity-60"
            disabled={working}
            onClick={handleSave}
          >
            {busy === "save" ? "Saving..." : "Save changes"}
          </button>
        )}

        {item.status === "draft" && !dirty && (
          <button
            type="button"
            className="btn disabled:opacity-60"
            disabled={working}
            onClick={handleRecheck}
          >
            {busy === "recheck" ? "Checking..." : "Check again"}
          </button>
        )}

        {editable && !confirmingSend && (
          <button
            type="button"
            className="btn disabled:opacity-60"
            disabled={working}
            onClick={handleSkip}
          >
            {busy === "skip" ? "Skipping..." : "Skip"}
          </button>
        )}

        {item.status === "sent" && (
          <p className="text-muted">
            Sent {item.sent_at ? formatDateTime(item.sent_at) : "earlier"}
            {item.customer_email ? ` to ${item.customer_email}` : ""}.
          </p>
        )}
      </div>
    </section>
  );
}