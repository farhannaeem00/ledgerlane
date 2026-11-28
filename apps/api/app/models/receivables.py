import enum
import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, string_enum

if TYPE_CHECKING:
    from app.models.activity import Reminder


class InvoiceStatus(enum.StrEnum):
    DRAFT = "draft"
    OPEN = "open"
    OVERDUE = "overdue"
    PAID = "paid"
    VOID = "void"


class Customer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A person or company that owes money to the organization."""

    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("organization_id", "email", name="uq_customers_org_email"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(320), default=None)
    phone: Mapped[str | None] = mapped_column(String(50), default=None)

    invoices: Mapped[list["Invoice"]] = relationship(back_populates="customer")


class Invoice(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("organization_id", "invoice_number", name="uq_invoices_org_number"),
        Index("ix_invoices_org_status", "organization_id", "status"),
        Index("ix_invoices_org_due_date", "organization_id", "due_date"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("customers.id", ondelete="RESTRICT"), index=True
    )
    invoice_number: Mapped[str] = mapped_column(String(64))
    amount_cents: Mapped[int] = mapped_column(BigInteger)  # money is stored in cents
    currency: Mapped[str] = mapped_column(String(3), default="USD", server_default="USD")
    issue_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date)
    status: Mapped[InvoiceStatus] = mapped_column(
        string_enum(InvoiceStatus), default=InvoiceStatus.OPEN
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    risk_score: Mapped[int | None] = mapped_column(SmallInteger, default=None)  # 0 to 100

    customer: Mapped[Customer] = relationship(back_populates="invoices")
    reminders: Mapped[list["Reminder"]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan"
    )