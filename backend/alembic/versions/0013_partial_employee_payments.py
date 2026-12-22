"""Allow multiple partial payment_records per payroll_record by replacing unique index with non-unique index.

Revision ID: 0013_partial_employee_payments
Revises: 0012_announcements_and_payroll
Create Date: 2026-12-23
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0013_partial_employee_payments"
down_revision: Union[str, None] = "0012_announcements_and_payroll"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SHOW INDEX FROM payment_records")).all()
    idx_names = {r[2]: r[1] for r in rows}  # name -> non_unique (0=unique, 1=non-unique)

    if "ix_payment_records_payroll_record_id" not in idx_names:
        op.create_index("ix_payment_records_payroll_record_id", "payment_records", ["payroll_record_id"], unique=False)
    if "payroll_record_id" in idx_names and idx_names["payroll_record_id"] == 0:
        op.drop_index("payroll_record_id", table_name="payment_records")


def downgrade() -> None:
    pass
