"""Import every model here so the mapper registry and Alembic can find all tables."""

from app.models.activity import (
    AgentName,
    AgentRun,
    AgentRunStatus,
    Reminder,
    ReminderStatus,
    ReminderTone,
)
from app.models.receivables import Customer, Invoice, InvoiceStatus
from app.models.tenancy import Organization, User, UserRole

__all__ = [
    "AgentName",
    "AgentRun",
    "AgentRunStatus",
    "Customer",
    "Invoice",
    "InvoiceStatus",
    "Organization",
    "Reminder",
    "ReminderStatus",
    "ReminderTone",
    "User",
    "UserRole",
]