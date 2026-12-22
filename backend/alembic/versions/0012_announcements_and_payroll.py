"""Additive migration extending announcements with multi-audience targeting, lifecycle, attachments & read receipts.

Revision ID: 0012_announcements_and_payroll
Revises: 0011_non_dept_workforce
Create Date: 2026-12-23
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0012_announcements_and_payroll"
down_revision: Union[str, None] = "0011_non_dept_workforce"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _add_if_missing(table: str, cols: set[str], col: sa.Column) -> None:
    if col.name not in cols:
        op.add_column(table, col)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    a_cols = {c["name"] for c in insp.get_columns("announcements")}

    for col in [
        sa.Column("priority", sa.String(20), nullable=False, server_default="NORMAL"),
        sa.Column("status", sa.String(20), nullable=False, server_default="PUBLISHED"),
        sa.Column("publish_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expiry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attachment_name", sa.String(255), nullable=True),
        sa.Column("attachment_stored", sa.String(255), nullable=True),
        sa.Column("attachment_mime", sa.String(120), nullable=True),
        sa.Column("attachment_size", sa.Integer(), nullable=True),
        sa.Column("target_manager_ids", sa.Text(), nullable=True),
        sa.Column("target_department_ids", sa.Text(), nullable=True),
        sa.Column("target_team_ids", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]:
        _add_if_missing("announcements", a_cols, col)

    if "announcement_read_receipts" not in set(insp.get_table_names()):
        op.create_table(
            "announcement_read_receipts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("announcement_id", sa.Integer(), sa.ForeignKey("announcements.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("announcement_id", "user_id", name="uq_announcement_read_user"),
        )


def downgrade() -> None:
    pass
