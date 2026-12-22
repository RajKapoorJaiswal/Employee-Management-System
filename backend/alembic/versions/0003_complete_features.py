"""Additive migration for banking/identity fields, salary bonus fields, temp password expiry,
Admin-to-Manager task assignment, and internal Admin<->Manager messaging table.

Revision ID: 0003_complete_features
Revises: 0002_meetings_tasks_approvals
Create Date: 2026-12-22
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0003_complete_features"
down_revision: Union[str, None] = "0002_meetings_tasks_approvals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_col(bind, table: str, col: str) -> bool:
    insp = sa.inspect(bind)
    return col in [c["name"] for c in insp.get_columns(table)]


def _has_table(bind, table: str) -> bool:
    return table in sa.inspect(bind).get_table_names()


def upgrade() -> None:
    bind = op.get_bind()

    for col_name, col_obj in [
        ("permanent_address", sa.Column("permanent_address", sa.Text(), nullable=True)),
        ("bank_name", sa.Column("bank_name", sa.String(120), nullable=True)),
        ("account_holder_name", sa.Column("account_holder_name", sa.String(150), nullable=True)),
        ("account_number", sa.Column("account_number", sa.String(60), nullable=True)),
        ("ifsc_code", sa.Column("ifsc_code", sa.String(30), nullable=True)),
        ("pan_number", sa.Column("pan_number", sa.String(20), nullable=True)),
        ("uan_number", sa.Column("uan_number", sa.String(30), nullable=True)),
    ]:
        if not _has_col(bind, "employees", col_name):
            op.add_column("employees", col_obj)

    for col_name, col_obj in [
        ("bonus_eligible", sa.Column("bonus_eligible", sa.Boolean(), nullable=False, server_default=sa.text("0"))),
        ("bonus_type", sa.Column("bonus_type", sa.String(20), nullable=True)),
        ("bonus_value", sa.Column("bonus_value", sa.Numeric(14, 2), nullable=True)),
    ]:
        if not _has_col(bind, "salary_structures", col_name):
            op.add_column("salary_structures", col_obj)

    if not _has_col(bind, "users", "temp_password_expires_at"):
        op.add_column("users", sa.Column("temp_password_expires_at", sa.DateTime(timezone=True), nullable=True))

    if not _has_col(bind, "tasks", "assigned_to_manager_id"):
        op.add_column("tasks", sa.Column("assigned_to_manager_id", sa.Integer(), nullable=True))

    if not _has_table(bind, "messages"):
        op.create_table(
            "messages",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("sender_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("receiver_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("0"), index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
        )


def downgrade() -> None:
    pass
