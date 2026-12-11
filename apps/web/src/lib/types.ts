export type AgingBucket = {
  key: string;
  label: string;
  amount_cents: number;
  count: number;
};

export type DailyRecovery = {
  day: string;
  amount_cents: number;
};

export type DashboardSummary = {
  currency: string;
  days: number;
  outstanding_cents: number;
  overdue_cents: number;
  overdue_count: number;
  recovered_cents: number;
  recovered_count: number;
  average_days_to_pay: number | null;
  pending_approvals: number;
  aging: AgingBucket[];
  recovered_daily: DailyRecovery[];
};