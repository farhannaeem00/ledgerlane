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

export type InvoiceStatus = "draft" | "open" | "overdue" | "paid" | "void";

export type Customer = {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  created_at: string;
};

export type Invoice = {
  id: string;
  customer_id: string;
  customer: Customer;
  invoice_number: string;
  amount_cents: number;
  currency: string;
  issue_date: string;
  due_date: string;
  status: InvoiceStatus;
  paid_at: string | null;
  risk_score: number | null;
  created_at: string;
};

export type InvoicePage = {
  items: Invoice[];
  total: number;
  limit: number;
  offset: number;
};

export type ImportRowError = {
  row: number;
  message: string;
};

export type ImportResult = {
  total_rows: number;
  created: number;
  skipped_duplicates: number;
  customers_created: number;
  error_count: number;
  errors: ImportRowError[];
};