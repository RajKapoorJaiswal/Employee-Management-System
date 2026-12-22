"""Additive migration for employee_categories, employee_id_sequences, and employees.category_id.

Preserves ALL existing employee IDs and records untouched.

Revision ID: 0006_employee_categories
Revises: 0005_message_attachments
Create Date: 2026-12-22
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0006_employee_categories"
down_revision: Union[str, None] = "0005_message_attachments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(bind, name: str) -> bool:
    return name in sa.inspect(bind).get_table_names()


def _has_col(bind, table: str, col: str) -> bool:
    return col in [c["name"] for c in sa.inspect(bind).get_columns(table)]


def upgrade() -> None:
    bind = op.get_bind()

    if not _has_table(bind, "employee_categories"):
        op.create_table(
            "employee_categories",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code", sa.String(40), unique=True, nullable=False, index=True),
            sa.Column("name", sa.String(120), unique=True, nullable=False),
            sa.Column("id_prefix", sa.String(30), unique=True, nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("department_id", sa.Integer(), sa.ForeignKey("departments.id", ondelete="SET NULL"), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    if not _has_table(bind, "employee_id_sequences"):
        op.create_table(
            "employee_id_sequences",
            sa.Column("prefix", sa.String(40), primary_key=True),
            sa.Column("last_number", sa.Integer(), nullable=False, server_default=sa.text("0")),
        )

    if not _has_col(bind, "employees", "category_id"):
        op.add_column("employees", sa.Column("category_id", sa.Integer(), nullable=True))

    # Idempotently seed default workforce categories (never touches existing employees)
    defaults = [
        ("TECH", "Technical Staff", "TECH", "Software engineering, DevOps, Cloud, QA"),
        ("DEVOPS", "DevOps & Infrastructure", "DEVOPS", "DevOps and site reliability engineers"),
        ("JAVA", "Java Development", "JAVA", "Java & enterprise backend developers"),
        ("NONTECH", "Non-Technical Staff", "STAFF", "Operations and general business roles"),
        ("HOUSEKEEPING", "Housekeeping / Cleaning", "HOUSEKEEPING", "Office cleaning and maintenance staff"),
        ("COOKING", "Cooking / Kitchen Staff", "COOKING", "Pantry, cooking and kitchen support staff"),
        ("SECURITY", "Security Staff", "SECURITY", "Office security guards and supervisors"),
        ("SUPPORT", "Office Support", "SUPPORT", "Office assistants, drivers and logistics"),
        ("ADMIN_STAFF", "Administrative Staff", "ADMIN", "Administration and front-desk staff"),
        ("MGMT", "Management", "MGMT", "Department and team management"),
    ]
    for code, name, prefix, desc in defaults:
        exists = bind.execute(sa.text("SELECT id FROM employee_categories WHERE code = :c"), {"c": code}).first()
        if not exists:
            bind.execute(
                sa.text(
                    "INSERT INTO employee_categories (code, name, id_prefix, description, is_active) "
                    "VALUES (:c, :n, :p, :d, 1)"
                ),
                {"c": code, "n": name, "p": prefix, "d": desc},
            )


def downgrade() -> None:
    pass
