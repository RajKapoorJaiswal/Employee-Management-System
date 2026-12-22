"""Additive migration adding history columns to team_memberships and backfilling active memberships.

Revision ID: 0009_team_membership_history
Revises: 0008_team_managers
Create Date: 2026-12-22
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0009_team_membership_history"
down_revision: Union[str, None] = "0008_team_managers"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("team_memberships")}

    if "left_at" not in cols:
        op.add_column("team_memberships", sa.Column("left_at", sa.Date(), nullable=True))
    if "previous_manager_id" not in cols:
        op.add_column(
            "team_memberships",
            sa.Column("previous_manager_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        )
    if "new_manager_id" not in cols:
        op.add_column(
            "team_memberships",
            sa.Column("new_manager_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        )
    if "changed_by_id" not in cols:
        op.add_column(
            "team_memberships",
            sa.Column("changed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        )

    # Idempotently backfill active team memberships from employees.team_id
    emps = bind.execute(
        sa.text(
            "SELECT e.id, e.team_id, e.joining_date, e.is_active, e.is_demo, t.manager_user_id "
            "FROM employees e LEFT JOIN teams t ON t.id = e.team_id "
            "WHERE e.team_id IS NOT NULL"
        )
    ).all()
    for emp_id, team_id, joining_date, is_active, is_demo, mgr_id in emps:
        exists = bind.execute(
            sa.text("SELECT id FROM team_memberships WHERE employee_id = :e AND team_id = :t"),
            {"e": emp_id, "t": team_id},
        ).first()
        if not exists:
            active_flag = 1 if is_active else 0
            bind.execute(
                sa.text(
                    "INSERT INTO team_memberships "
                    "(team_id, employee_id, role_in_team, joined_at, is_active, is_demo, new_manager_id) "
                    "VALUES (:t, :e, 'Member', :j, :a, :d, :m)"
                ),
                {
                    "t": team_id,
                    "e": emp_id,
                    "j": joining_date,
                    "a": active_flag,
                    "d": 1 if is_demo else 0,
                    "m": mgr_id,
                },
            )


def downgrade() -> None:
    pass
