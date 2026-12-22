"""Additive migration creating Non-Department Workforce tables and seeding default support categories.

Revision ID: 0011_non_dept_workforce
Revises: 0010_profile_fields_and_perms
Create Date: 2026-12-23
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0011_non_dept_workforce"
down_revision: Union[str, None] = "0010_profile_fields_and_perms"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())

    if "workforce_categories" not in tables:
        op.create_table(
            "workforce_categories",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code", sa.String(30), unique=True, nullable=False, index=True),
            sa.Column("name", sa.String(120), unique=True, nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("default_monthly_payment", sa.Numeric(12, 2), nullable=True),
            sa.Column("payment_frequency", sa.String(20), nullable=False, server_default="MONTHLY"),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    if "workforce_workers" not in tables:
        op.create_table(
            "workforce_workers",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("worker_id", sa.String(40), unique=True, nullable=False, index=True),
            sa.Column("category_id", sa.Integer(), sa.ForeignKey("workforce_categories.id", ondelete="RESTRICT"), nullable=False, index=True),
            sa.Column("full_name", sa.String(150), nullable=False, index=True),
            sa.Column("photo_url", sa.String(255), nullable=True),
            sa.Column("gender", sa.String(30), nullable=True),
            sa.Column("date_of_birth", sa.Date(), nullable=True),
            sa.Column("marital_status", sa.String(40), nullable=True),
            sa.Column("nationality", sa.String(80), nullable=True),
            sa.Column("personal_email", sa.String(191), nullable=True),
            sa.Column("official_email", sa.String(191), nullable=True),
            sa.Column("phone", sa.String(30), nullable=True),
            sa.Column("alt_phone", sa.String(30), nullable=True),
            sa.Column("emergency_contact_name", sa.String(120), nullable=True),
            sa.Column("emergency_contact_relationship", sa.String(60), nullable=True),
            sa.Column("emergency_contact_phone", sa.String(30), nullable=True),
            sa.Column("job_title", sa.String(120), nullable=False),
            sa.Column("joining_date", sa.Date(), nullable=False),
            sa.Column("exit_date", sa.Date(), nullable=True),
            sa.Column("employment_type", sa.String(40), nullable=False, server_default="FULL_TIME"),
            sa.Column("work_location", sa.String(120), nullable=False, server_default="Bengaluru, Karnataka, India"),
            sa.Column("work_schedule", sa.String(120), nullable=True),
            sa.Column("reporting_contact", sa.String(120), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1"), index=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("monthly_agreed_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
            sa.Column("payment_frequency", sa.String(20), nullable=False, server_default="MONTHLY"),
            sa.Column("payment_due_day", sa.Integer(), nullable=False, server_default="5"),
            sa.Column("payment_start_date", sa.Date(), nullable=False),
            sa.Column("payment_method", sa.String(30), nullable=False, server_default="CASH"),
            sa.Column("payment_reference_details", sa.String(255), nullable=True),
            sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    if "workforce_payment_terms_history" not in tables:
        op.create_table(
            "workforce_payment_terms_history",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("worker_id", sa.Integer(), sa.ForeignKey("workforce_workers.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("previous_amount", sa.Numeric(12, 2), nullable=True),
            sa.Column("new_amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("payment_frequency", sa.String(20), nullable=False),
            sa.Column("payment_due_day", sa.Integer(), nullable=False),
            sa.Column("payment_method", sa.String(30), nullable=False),
            sa.Column("effective_date", sa.Date(), nullable=False),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("changed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    if "workforce_obligations" not in tables:
        op.create_table(
            "workforce_obligations",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("worker_id", sa.Integer(), sa.ForeignKey("workforce_workers.id", ondelete="RESTRICT"), nullable=False, index=True),
            sa.Column("year", sa.Integer(), nullable=False, index=True),
            sa.Column("month", sa.Integer(), nullable=False, index=True),
            sa.Column("period_label", sa.String(40), nullable=False),
            sa.Column("due_date", sa.Date(), nullable=False, index=True),
            sa.Column("agreed_amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("adjusted_amount", sa.Numeric(12, 2), nullable=True),
            sa.Column("adjustment_reason", sa.Text(), nullable=True),
            sa.Column("amount_paid", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
            sa.Column("status", sa.String(20), nullable=False, server_default="PENDING", index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("worker_id", "year", "month", name="uq_workforce_worker_period"),
        )

    if "workforce_payments" not in tables:
        op.create_table(
            "workforce_payments",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("payment_code", sa.String(40), unique=True, nullable=False, index=True),
            sa.Column("obligation_id", sa.Integer(), sa.ForeignKey("workforce_obligations.id", ondelete="RESTRICT"), nullable=False, index=True),
            sa.Column("worker_id", sa.Integer(), sa.ForeignKey("workforce_workers.id", ondelete="RESTRICT"), nullable=False, index=True),
            sa.Column("worker_code_snapshot", sa.String(40), nullable=False),
            sa.Column("worker_name_snapshot", sa.String(150), nullable=False),
            sa.Column("category_name_snapshot", sa.String(120), nullable=False),
            sa.Column("period_label", sa.String(40), nullable=False),
            sa.Column("amount_paid", sa.Numeric(12, 2), nullable=False),
            sa.Column("payment_date", sa.Date(), nullable=False, index=True),
            sa.Column("payment_method", sa.String(30), nullable=False),
            sa.Column("reference_number", sa.String(120), nullable=True),
            sa.Column("remarks", sa.Text(), nullable=True),
            sa.Column("is_reversal", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("reverses_payment_id", sa.Integer(), sa.ForeignKey("workforce_payments.id", ondelete="SET NULL"), nullable=True),
            sa.Column("recorded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    # Seed default non-department workforce categories idempotently
    defaults = [
        ("CLEAN", "Cleaning Staff", "Office and facility cleaning personnel", "MONTHLY"),
        ("COOK", "Cooking Staff", "Kitchen and pantry cooking staff", "MONTHLY"),
        ("HOUSE", "Housekeeping", "General housekeeping support staff", "MONTHLY"),
        ("SEC", "Security", "Office security guards and watch staff", "MONTHLY"),
        ("DRV", "Driver", "Company vehicle and delivery drivers", "MONTHLY"),
        ("HELP", "Office Helper", "General office errands and assistance", "MONTHLY"),
        ("MAINT", "Maintenance", "Electrical, plumbing and facility maintenance", "MONTHLY"),
        ("OTHER", "Other", "Other non-department support workers", "MONTHLY"),
    ]
    for code, name, desc, freq in defaults:
        exists = bind.execute(sa.text("SELECT id FROM workforce_categories WHERE code = :c OR name = :n"), {"c": code, "n": name}).first()
        if not exists:
            bind.execute(
                sa.text(
                    "INSERT INTO workforce_categories (code, name, description, payment_frequency, is_active) "
                    "VALUES (:c, :n, :d, :f, 1)"
                ),
                {"c": code, "n": name, "d": desc, "f": freq},
            )


def downgrade() -> None:
    pass
