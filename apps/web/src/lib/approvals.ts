import { ApiError } from "@/lib/api";

export type ReminderStatus =
  | "draft"
  | "pending_approval"
  | "approved"
  | "sent"
  | "skipped"
  | "failed";

export type ReminderTone = "friendly" | "firm" | "final";

export type Approval = {
  id: string;
  invoice_id: string;
  invoice_number: string;
  customer_id: string;
  customer_name: string;
  customer_email: string | null;
  amount_cents: number;
  currency: string;
  due_date: string;
  days_late: number;
  risk_score: number | null;
  tone: ReminderTone;
  status: ReminderStatus;
  subject: string;
  body: string;
  approved_at: string | null;
  sent_at: string | null;
  created_at: string;
};

export type ApprovalPage = {
  items: Approval[];
  total: number;
  limit: number;
  offset: number;
};

export type ApprovalEditResult = Approval & { issues: string[] };

export type ApprovalSendResult = Approval & {
  outcome: "sent" | "failed" | "skipped";
  message: string;
};

export type AgentRun = {
  id: string;
  agent: "monitor" | "risk" | "writer" | "reviewer" | "delivery";
  status: "success" | "failed" | "needs_review";
  summary: string;
  invoice_id: string | null;
  reminder_id: string | null;
  output: Record<string, unknown> | null;
  duration_ms: number | null;
  created_at: string;
};

export type AgentRunPage = {
  items: AgentRun[];
  total: number;
  limit: number;
  offset: number;
};

export type PipelineResult = {
  newly_overdue: number;
  total_overdue: number;
  scored: number;
  drafted: number;
  ready_for_approval: number;
  flagged: number;
  duration_ms: number;
};

export const TONE_LABEL: Record<ReminderTone, string> = {
  friendly: "Friendly",
  firm: "Firm",
  final: "Final notice",
};

export function errorMessage(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : "Something went wrong";
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function riskLevel(
  score: number | null,
): { label: string; className: string } | null {
  if (score === null) return null;
  if (score >= 50) return { label: "High risk", className: "badge-danger" };
  if (score >= 25) return { label: "Medium risk", className: "badge-warning" };
  return { label: "Low risk", className: "badge-success" };
}