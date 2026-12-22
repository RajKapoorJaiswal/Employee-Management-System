"""Additive columns for meetings, tasks, and approval_requests (preserves all existing records).

Revision ID: 0002_meetings_tasks_approvals
Revises: 0001_initial_schema
Create Date: 2026-12-22
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0002_meetings_tasks_approvals"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_col(bind, table: str, col: str) -> bool:
    insp = sa.inspect(bind)
    return col in [c["name"] for c in insp.get_columns(table)]


def upgrade() -> None:
    bind = op.get_bind()
    for col_name, col_obj in [
        ("agenda", sa.Column("agenda", sa.Text(), nullable=True)),
        ("end_time", sa.Column("end_time", sa.DateTime(timezone=True), nullable=True)),
        ("meeting_type", sa.Column("meeting_type", sa.String(20), nullable=False, server_default="ONLINE")),
        ("meeting_url", sa.Column("meeting_url", sa.String(500), nullable=True)),
        ("status", sa.Column("status", sa.String(20), nullable=False, server_default="SCHEDULED")),
        ("participant_ids", sa.Column("participant_ids", sa.Text(), nullable=True)),
    ]:
        if not _has_col(bind, "meetings", col_name):
            op.add_column("meetings", col_obj)

    if not _has_col(bind, "tasks", "start_date"):
        op.add_column("tasks", sa.Column("start_date", sa.Date(), nullable=True))

    if not _has_col(bind, "approval_requests", "department_id"):
        op.add_column("approval_requests", sa.Column("department_id", sa.Integer(), nullable=True))
    if not _has_col(bind, "approval_requests", "team_id"):
        op.add_column("approval_requests", sa.Column("team_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    pass
