from datetime import date, datetime
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
from app.security import utc_now


class SalaryStructure(Base):
    __tablename__ = "salary_structures"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    annual_ctc: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    basic_monthly: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    hra_monthly: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    special_allowance: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    other_allowance: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    professional_tax: Mapped[float] = mapped_column(Numeric(14, 2), default=200, nullable=False)
    pf_deduction: Mapped[float] = mapped_column(Numeric(14, 2), default=1800, nullable=False)
    other_deduction: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    bonus_eligible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    bonus_type: Mapped[str | None] = mapped_column(String(20), nullable=True)  # AMOUNT / PERCENTAGE
    bonus_value: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class SalaryRevision(Base):
    __tablename__ = "salary_revisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_ctc: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    new_ctc: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="APPROVED", nullable=False)
    requested_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class PayrollPeriod(Base):
    __tablename__ = "payroll_periods"
    __table_args__ = (
        UniqueConstraint("year", "month", name="uq_payroll_year_month"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(60), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", nullable=False, index=True)
    # DRAFT, CALCULATED, APPROVED, PAID
    total_gross: Mapped[float] = mapped_column(Numeric(16, 2), default=0, nullable=False)
    total_deductions: Mapped[float] = mapped_column(Numeric(16, 2), default=0, nullable=False)
    total_net: Mapped[float] = mapped_column(Numeric(16, 2), default=0, nullable=False)
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class PayrollRecord(Base):
    __tablename__ = "payroll_records"
    __table_args__ = (
        UniqueConstraint("period_id", "employee_id", name="uq_period_employee"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    period_id: Mapped[int] = mapped_column(ForeignKey("payroll_periods.id", ondelete="CASCADE"), nullable=False, index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True)
    basic: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    hra: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    allowances: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    incentives: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    overtime_pay: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    gross_salary: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    professional_tax: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    pf_deduction: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    other_deductions: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    total_deductions: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    net_salary: Mapped[float] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    payment_status: Mapped[str] = mapped_column(String(30), default="PENDING", nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class PaymentRecord(Base):
    __tablename__ = "payment_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    payroll_record_id: Mapped[int] = mapped_column(
        ForeignKey("payroll_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    amount_inr: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    payment_mode: Mapped[str] = mapped_column(String(40), default="BANK_TRANSFER_RECORD", nullable=False)
    reference_number: Mapped[str] = mapped_column(String(100), nullable=False)
    paid_on: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Payslip(Base):
    __tablename__ = "payslips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    payroll_record_id: Mapped[int] = mapped_column(
        ForeignKey("payroll_records.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    payslip_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
