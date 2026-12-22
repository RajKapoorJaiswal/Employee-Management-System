"""Additive migration adding employees.specialization for separate job specialization tracking.

Revision ID: 0004_specialization
Revises: 0003_complete_features
Create Date: 2026-12-22
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0004_specialization"
down_revision: Union[str, None] = "0003_complete_features"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    cols = [c["name"] for c in sa.inspect(bind).get_columns("employees")]
    if "specialization" not in cols:
        op.add_column("employees", sa.Column("specialization", sa.String(120), nullable=True))


def downgrade() -> None:
    pass
