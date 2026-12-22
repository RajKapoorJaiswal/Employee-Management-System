"""Additive migration creating team_manager_assignments for multi-manager team ownership & backfilling existing primary owners.

Revision ID: 0008_team_managers
Revises: 0007_incidents_and_dept_history
Create Date: 2026-12-22
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0008_team_managers"
down_revision: Union[str, None] = "0007_incidents_and_dept_history"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if "team_manager_assignments" not in sa.inspect(bind).get_table_names():
        op.create_table(
            "team_manager_assignments",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("manager_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("role_type", sa.String(20), nullable=False, server_default="ADDITIONAL"),
            sa.Column("can_edit_team", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("can_manage_members", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("can_view_attendance", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("can_assign_tasks", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("assigned_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("team_id", "manager_user_id", name="uq_team_manager"),
        )

    # Idempotently backfill existing primary team managers
    teams = bind.execute(sa.text("SELECT id, manager_user_id FROM teams WHERE manager_user_id IS NOT NULL")).all()
    for team_id, mgr_id in teams:
        exists = bind.execute(
            sa.text("SELECT id FROM team_manager_assignments WHERE team_id = :t AND manager_user_id = :m"),
            {"t": team_id, "m": mgr_id},
        ).first()
        if not exists:
            bind.execute(
                sa.text(
                    "INSERT INTO team_manager_assignments "
                    "(team_id, manager_user_id, role_type, can_edit_team, can_manage_members, can_view_attendance, can_assign_tasks) "
                    "VALUES (:t, :m, 'PRIMARY', 1, 1, 1, 1)"
                ),
                {"t": team_id, "m": mgr_id},
            )


def downgrade() -> None:
    pass
