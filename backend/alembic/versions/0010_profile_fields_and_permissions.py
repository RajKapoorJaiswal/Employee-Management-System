"""Additive migration adding rich profile fields to users & employees and seeding granular Manager permissions.

Revision ID: 0010_profile_fields_and_perms
Revises: 0009_team_membership_history
Create Date: 2026-12-23
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0010_profile_fields_and_perms"
down_revision: Union[str, None] = "0009_team_membership_history"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _add_if_missing(table: str, cols_set: set[str], col: sa.Column) -> None:
    if col.name not in cols_set:
        op.add_column(table, col)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    u_cols = {c["name"] for c in insp.get_columns("users")}
    for col in [
        sa.Column("personal_email", sa.String(191), nullable=True),
        sa.Column("alt_phone", sa.String(30), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("gender", sa.String(30), nullable=True),
        sa.Column("marital_status", sa.String(40), nullable=True),
        sa.Column("nationality", sa.String(80), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("city", sa.String(100), nullable=True),
        sa.Column("state", sa.String(100), nullable=True),
        sa.Column("country", sa.String(100), nullable=True),
        sa.Column("education", sa.Text(), nullable=True),
        sa.Column("qualifications", sa.Text(), nullable=True),
        sa.Column("skills", sa.Text(), nullable=True),
        sa.Column("certifications", sa.Text(), nullable=True),
        sa.Column("experience", sa.Text(), nullable=True),
        sa.Column("bio", sa.Text(), nullable=True),
        sa.Column("emergency_contact_name", sa.String(120), nullable=True),
        sa.Column("emergency_contact_phone", sa.String(30), nullable=True),
    ]:
        _add_if_missing("users", u_cols, col)

    e_cols = {c["name"] for c in insp.get_columns("employees")}
    for col in [
        sa.Column("alt_phone", sa.String(30), nullable=True),
        sa.Column("marital_status", sa.String(40), nullable=True),
        sa.Column("nationality", sa.String(80), nullable=True),
        sa.Column("qualifications", sa.Text(), nullable=True),
        sa.Column("bio", sa.Text(), nullable=True),
        sa.Column("photo_updated_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("photo_updated_at", sa.DateTime(timezone=True), nullable=True),
    ]:
        _add_if_missing("employees", e_cols, col)

    new_perms = [
        ("employees.edit_personal", "Edit Employee Personal Info", "Employees", "Edit personal details of authorized team members"),
        ("employees.edit_photo", "Change Employee Profile Photos", "Employees", "Upload or replace profile photos for authorized team members"),
        ("employees.edit_contact", "Edit Employee Contact Details", "Employees", "Edit phone, alternate phone, personal email, address, emergency contact"),
        ("employees.edit_education_skills", "Edit Education & Skills", "Employees", "Edit education, qualifications, skills, certifications, experience, bio"),
        ("attendance.mark", "Mark Team Attendance", "Attendance", "Mark attendance for authorized team members"),
        ("teams.create", "Create Teams", "Teams", "Create new teams within authorized departments"),
        ("teams.edit", "Edit Team Information", "Teams", "Edit name and description of owned teams"),
    ]
    for code, name, cat, desc in new_perms:
        exists = bind.execute(sa.text("SELECT id FROM permissions WHERE code = :c"), {"c": code}).first()
        if not exists:
            bind.execute(
                sa.text(
                    "INSERT INTO permissions (code, name, category, description) "
                    "VALUES (:c, :n, :cat, :d)"
                ),
                {"c": code, "n": name, "cat": cat, "d": desc},
            )


def downgrade() -> None:
    pass
