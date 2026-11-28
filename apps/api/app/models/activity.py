import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, string_enum
from app.models.receivables import Invoice


class ReminderTone(enum.StrEnum):
    FRIENDLY = "friendly"
    FIRM = "firm"
    FINAL = "final"


class ReminderStatus(enum.StrEnum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    SENT = "sent"
    SKIPPED = "skipped"
    FAILED = "failed"


class AgentName(enum.StrEnum):
    MONITOR = "monitor"
    RISK = "risk"
    WRITER = "writer"
    REVIEWER = "reviewer"
    DELIVERY = "delivery"


class AgentRunStatus(enum.StrEnum):
    SUCCESS = "success"
    FAILED = "failed"
    NEEDS_REVIEW = "needs_review"


class Reminder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An email drafted by the agents. It is only sent after a person approves it."""

    __tablename__ = "reminders"
    __table_args__ = (Index("ix_reminders_org_status", "organization_id", "status"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("invoices.id", ondelete="CASCADE"), index=True
    )
    tone: Mapped[ReminderTone] = mapped_column(string_enum(ReminderTone))
    status: Mapped[ReminderStatus] = mapped_column(
        string_enum(ReminderStatus), default=ReminderStatus.DRAFT
    )
    subject: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    invoice: Mapped[Invoice] = relationship(back_populates="reminders")


class AgentRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One step taken by one agent. These rows power the agent trace in the UI."""

    __tablename__ = "agent_runs"
    __table_args__ = (Index("ix_agent_runs_org_created", "organization_id", "created_at"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("invoices.id", ondelete="SET NULL"), index=True, default=None
    )
    reminder_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("reminders.id", ondelete="SET NULL"), default=None
    )
    agent: Mapped[AgentName] = mapped_column(string_enum(AgentName))
    status: Mapped[AgentRunStatus] = mapped_column(string_enum(AgentRunStatus))
    summary: Mapped[str] = mapped_column(String(500))
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    duration_ms: Mapped[int | None] = mapped_column(Integer, default=None)