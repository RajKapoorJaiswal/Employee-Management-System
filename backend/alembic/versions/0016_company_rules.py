"""Additive migration creating Company Rules, Rule Categories & Rule Acknowledgements tables.

Revision ID: 0016_company_rules
Revises: 0015_document_management_pro
Create Date: 2026-12-23
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0016_company_rules"
down_revision: Union[str, None] = "0015_document_management_pro"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())

    if "company_rule_categories" not in tables:
        op.create_table(
            "company_rule_categories",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(120), unique=True, nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    if "company_rules" not in tables:
        op.create_table(
            "company_rules",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("title", sa.String(180), nullable=False),
            sa.Column("category", sa.String(120), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("effective_date", sa.Date(), nullable=True),
            sa.Column("review_date", sa.Date(), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="PUBLISHED", index=True),
            sa.Column("audience_scope", sa.String(30), nullable=False, server_default="ALL_MANAGERS"),
            sa.Column("target_manager_ids", sa.Text(), nullable=True),
            sa.Column("target_department_ids", sa.Text(), nullable=True),
            sa.Column("target_team_ids", sa.Text(), nullable=True),
            sa.Column("requires_acknowledgement", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    if "rule_acknowledgements" not in tables:
        op.create_table(
            "rule_acknowledgements",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("rule_id", sa.Integer(), sa.ForeignKey("company_rules.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("rule_id", "user_id", name="uq_rule_ack_user"),
        )

    defaults = [
        "General Company Policies",
        "Attendance Rules",
        "Working Hours",
        "Leave and Holidays",
        "Workplace Conduct",
        "Security and Data Protection",
        "Communication Rules",
        "Meeting Etiquette",
        "Employee Responsibilities",
        "Other Company Rules",
    ]
    for name in defaults:
        if not bind.execute(sa.text("SELECT id FROM company_rule_categories WHERE name = :n"), {"n": name}).first():
            bind.execute(sa.text("INSERT INTO company_rule_categories (name, is_active) VALUES (:n, 1)"), {"n": name})


def downgrade() -> None:
    pass
