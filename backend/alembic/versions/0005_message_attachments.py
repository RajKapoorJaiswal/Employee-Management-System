"""Additive migration adding attachment metadata columns to messages table.

Revision ID: 0005_message_attachments
Revises: 0004_specialization
Create Date: 2026-12-22
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0005_message_attachments"
down_revision: Union[str, None] = "0004_specialization"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    cols = [c["name"] for c in sa.inspect(bind).get_columns("messages")]
    for name, col in [
        ("attachment_name", sa.Column("attachment_name", sa.String(255), nullable=True)),
        ("attachment_stored", sa.Column("attachment_stored", sa.String(255), nullable=True)),
        ("attachment_type", sa.Column("attachment_type", sa.String(30), nullable=True)),
        ("attachment_mime", sa.Column("attachment_mime", sa.String(120), nullable=True)),
        ("attachment_size", sa.Column("attachment_size", sa.Integer(), nullable=True)),
    ]:
        if name not in cols:
            op.add_column("messages", col)


def downgrade() -> None:
    pass
