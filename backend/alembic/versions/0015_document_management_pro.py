"""Additive migration upgrading documents table with categories, versions, expiry, verification, archive, confidentiality & activity logs.

Revision ID: 0015_document_management_pro
Revises: 0014_task_management_pro
Create Date: 2026-12-23
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0015_document_management_pro"
down_revision: Union[str, None] = "0014_task_management_pro"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _add_if_missing(table: str, cols: set[str], col: sa.Column) -> None:
    if col.name not in cols:
        op.add_column(table, col)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    d_cols = {c["name"] for c in insp.get_columns("documents")}

    for col in [
        sa.Column("workforce_worker_id", sa.Integer(), sa.ForeignKey("workforce_workers.id", ondelete="CASCADE"), nullable=True, index=True),
        sa.Column("document_type", sa.String(80), nullable=True),
        sa.Column("title", sa.String(180), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("reference_number", sa.String(80), nullable=True),
        sa.Column("confidentiality", sa.String(30), nullable=False, server_default="RESTRICTED"),
        sa.Column("issue_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True, index=True),
        sa.Column("verification_status", sa.String(30), nullable=False, server_default="PENDING_REVIEW"),
        sa.Column("verification_note", sa.Text(), nullable=True),
        sa.Column("verified_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.text("0"), index=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]:
        _add_if_missing("documents", d_cols, col)

    tables = set(insp.get_table_names())

    if "document_categories" not in tables:
        op.create_table(
            "document_categories",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code", sa.String(40), unique=True, nullable=False, index=True),
            sa.Column("name", sa.String(120), unique=True, nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("default_confidentiality", sa.String(30), nullable=False, server_default="RESTRICTED"),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    if "document_versions" not in tables:
        op.create_table(
            "document_versions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("document_id", sa.Integer(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("version_number", sa.Integer(), nullable=False),
            sa.Column("original_filename", sa.String(255), nullable=False),
            sa.Column("stored_filename", sa.String(255), unique=True, nullable=False),
            sa.Column("content_type", sa.String(120), nullable=False),
            sa.Column("size_bytes", sa.Integer(), nullable=False),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("uploaded_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    if "document_activity_logs" not in tables:
        op.create_table(
            "document_activity_logs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("document_id", sa.Integer(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=True, index=True),
            sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("actor_role", sa.String(20), nullable=True),
            sa.Column("action", sa.String(50), nullable=False),
            sa.Column("details", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    # Seed default document categories
    default_cats = [
        ("PERSONAL", "Personal Documents", "Identity documents: Aadhaar, PAN, Passport, Voter ID, Driving Licence", "HIGHLY_CONFIDENTIAL"),
        ("EDUCATION", "Education Documents", "10th, 12th, Diploma, Degree, PG Certificates & Mark Sheets", "RESTRICTED"),
        ("EMPLOYMENT", "Employment Documents", "Resume/CV, Offer Letter, Appointment Letter, Experience, Relieving", "RESTRICTED"),
        ("TRAINING", "Training and Certifications", "Professional certifications, technical trainings, course completions", "GENERAL"),
        ("COMPANY", "Company Documents", "Policies, signed agreements, company-issued letters", "RESTRICTED"),
    ]
    for code, name, desc, conf in default_cats:
        if not bind.execute(sa.text("SELECT id FROM document_categories WHERE code = :c"), {"c": code}).first():
            bind.execute(
                sa.text(
                    "INSERT INTO document_categories (code, name, description, default_confidentiality, is_active) "
                    "VALUES (:c, :n, :d, :cf, 1)"
                ),
                {"c": code, "n": name, "d": desc, "cf": conf},
            )

    # Seed granular document permissions for Managers
    perms = [
        ("documents.view", "View Team Member Documents", "Documents", "View authorized team member documents"),
        ("documents.upload", "Upload Documents", "Documents", "Upload documents for authorized team members"),
        ("documents.replace", "Replace Documents", "Documents", "Replace documents and create new versions"),
        ("documents.download", "Download Documents", "Documents", "Download authorized team member documents"),
        ("documents.edit_metadata", "Edit Document Metadata", "Documents", "Edit titles, dates, descriptions of authorized documents"),
        ("documents.view_history", "View Document History", "Documents", "View previous document versions and activity"),
        ("documents.verify", "Verify Documents", "Documents", "Mark team documents as verified or rejected"),
        ("documents.view_confidential", "View Confidential Documents", "Documents", "Access HIGHLY_CONFIDENTIAL identity documents when authorized"),
    ]
    for code, name, cat, desc in perms:
        if not bind.execute(sa.text("SELECT id FROM permissions WHERE code = :c"), {"c": code}).first():
            bind.execute(
                sa.text("INSERT INTO permissions (code, name, category, description) VALUES (:c, :n, :cat, :d)"),
                {"c": code, "n": name, "cat": cat, "d": desc},
            )


def downgrade() -> None:
    pass
