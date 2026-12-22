from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
from app.security import utc_now


class WorkforceCategory(Base):
    """Separate from company departments (DevOps, Java, HR, etc.). Admin-only."""
    __tablename__ = "workforce_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    default_monthly_payment: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    payment_frequency: Mapped[str] = mapped_column(String(20), default="MONTHLY", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class WorkforceWorker(Base):
    """Non-department support worker record (no login role, separate from regular payroll)."""
    __tablename__ = "workforce_workers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    worker_id: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("workforce_categories.id", ondelete="RESTRICT"), nullable=False, index=True)

    # Personal
    full_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    photo_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    gender: Mapped[str | None] = mapped_column(String(30), nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    marital_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    nationality: Mapped[str | None] = mapped_column(String(80), nullable=True)
    personal_email: Mapped[str | None] = mapped_column(String(191), nullable=True)
    official_email: Mapped[str | None] = mapped_column(String(191), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    alt_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    emergency_contact_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    emergency_contact_relationship: Mapped[str | None] = mapped_column(String(60), nullable=True)
    emergency_contact_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)

    # Work info
    job_title: Mapped[str] = mapped_column(String(120), nullable=False)
    joining_date: Mapped[date] = mapped_column(Date, nullable=False)
    exit_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    employment_type: Mapped[str] = mapped_column(String(40), default="FULL_TIME", nullable=False)
    work_location: Mapped[str] = mapped_column(String(120), default="Bengaluru, Karnataka, India", nullable=False)
    work_schedule: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reporting_contact: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Payment terms (Decimal for exact INR currency)
    monthly_agreed_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    payment_frequency: Mapped[str] = mapped_column(String(20), default="MONTHLY", nullable=False)
    payment_due_day: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    payment_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(30), default="CASH", nullable=False)
    payment_reference_details: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class WorkforcePaymentTermHistory(Base):
    __tablename__ = "workforce_payment_terms_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    worker_id: Mapped[int] = mapped_column(ForeignKey("workforce_workers.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    new_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    payment_frequency: Mapped[str] = mapped_column(String(20), nullable=False)
    payment_due_day: Mapped[int] = mapped_column(Integer, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(30), nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class WorkforceObligation(Base):
    """One monthly payment obligation per worker and (year, month)."""
    __tablename__ = "workforce_obligations"
    __table_args__ = (
        UniqueConstraint("worker_id", "year", "month", name="uq_workforce_worker_period"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    worker_id: Mapped[int] = mapped_column(ForeignKey("workforce_workers.id", ondelete="RESTRICT"), nullable=False, index=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    month: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    period_label: Mapped[str] = mapped_column(String(40), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    agreed_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    adjusted_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    adjustment_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    amount_paid: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class WorkforcePayment(Base):
    """Permanent append-only payment record (supports multiple partial payments per obligation)."""
    __tablename__ = "workforce_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    payment_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    obligation_id: Mapped[int] = mapped_column(ForeignKey("workforce_obligations.id", ondelete="RESTRICT"), nullable=False, index=True)
    worker_id: Mapped[int] = mapped_column(ForeignKey("workforce_workers.id", ondelete="RESTRICT"), nullable=False, index=True)
    worker_code_snapshot: Mapped[str] = mapped_column(String(40), nullable=False)
    worker_name_snapshot: Mapped[str] = mapped_column(String(150), nullable=False)
    category_name_snapshot: Mapped[str] = mapped_column(String(120), nullable=False)
    period_label: Mapped[str] = mapped_column(String(40), nullable=False)
    amount_paid: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    payment_method: Mapped[str] = mapped_column(String(30), nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_reversal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reverses_payment_id: Mapped[int | None] = mapped_column(ForeignKey("workforce_payments.id", ondelete="SET NULL"), nullable=True)
    recorded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
