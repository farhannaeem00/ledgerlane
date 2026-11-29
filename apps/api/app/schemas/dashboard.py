from datetime import date

from pydantic import BaseModel


class AgingBucket(BaseModel):
    key: str
    label: str
    amount_cents: int
    count: int


class DailyRecovery(BaseModel):
    day: date
    amount_cents: int


class DashboardSummary(BaseModel):
    currency: str
    days: int
    outstanding_cents: int
    overdue_cents: int
    overdue_count: int
    recovered_cents: int
    recovered_count: int
    average_days_to_pay: float | None
    pending_approvals: int
    aging: list[AgingBucket]
    recovered_daily: list[DailyRecovery]