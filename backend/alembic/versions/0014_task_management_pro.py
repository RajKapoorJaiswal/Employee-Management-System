"""Additive migration upgrading Task Management with unique Task IDs, employee assignments, attachments & activity logs.

Revision ID: 0014_task_management_pro
Revises: 0013_partial_employee_payments
Create Date: 2026-12-23
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0014_task_management_pro"
down_revision: Union[str, None] = "0013_partial_employee_payments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _add_if_missing(table: str, cols: set[str], col: sa.Column) -> None:
    if col.name not in cols:
        op.add_column(table, col)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    t_cols = {c["name"] for c in insp.get_columns("tasks")}

    for col in [
        sa.Column("task_code", sa.String(40), nullable=True, index=True),
        sa.Column("category", sa.String(60), nullable=True),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("deliverables", sa.Text(), nullable=True),
        sa.Column("estimated_effort", sa.String(60), nullable=True),
        sa.Column("original_deadline", sa.Date(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
    ]:
        _add_if_missing("tasks", t_cols, col)

    # Backfill unique task_code & original_deadline for existing tasks
    existing = bind.execute(sa.text("SELECT id, task_code, deadline, original_deadline FROM tasks ORDER BY id ASC")).all()
    for tid, tcode, dl, od in existing:
        if not tcode:
            bind.execute(sa.text("UPDATE tasks SET task_code = :c WHERE id = :id"), {"c": f"RAJEVO-TASK-{tid:04d}", "id": tid})
        if dl and not od:
            bind.execute(sa.text("UPDATE tasks SET original_deadline = :d WHERE id = :id"), {"d": dl, "id": tid})

    tables = set(insp.get_table_names())

    if "task_employee_assignments" not in tables:
        op.create_table(
            "task_employee_assignments",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("task_id", sa.Integer(), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("employee_code_snapshot", sa.String(40), nullable=False),
            sa.Column("employee_name_snapshot", sa.String(150), nullable=False),
            sa.Column("assigned_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("responsibility", sa.Text(), nullable=True),
            sa.Column("internal_deadline", sa.Date(), nullable=True),
            sa.Column("work_status", sa.String(30), nullable=False, server_default="ASSIGNED"),
            sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("completion_notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("task_id", "employee_id", name="uq_task_employee"),
        )

    if "task_attachments" not in tables:
        op.create_table(
            "task_attachments",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("task_id", sa.Integer(), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("original_name", sa.String(255), nullable=False),
            sa.Column("stored_name", sa.String(255), nullable=False),
            sa.Column("mime_type", sa.String(120), nullable=True),
            sa.Column("size_bytes", sa.Integer(), nullable=False),
            sa.Column("uploaded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    if "task_activity_logs" not in tables:
        op.create_table(
            "task_activity_logs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("task_id", sa.Integer(), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("action", sa.String(60), nullable=False),
            sa.Column("details", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )


def downgrade() -> None:
    pass
