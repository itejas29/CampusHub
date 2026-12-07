"""Student year-back flag for semester promotion holds.

Revision ID: 0021_student_year_back
Revises: 0020_achievements
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0021_student_year_back"
down_revision = "0020_achievements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "students",
        sa.Column("is_year_back", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "students",
        sa.Column("year_back_reason", sa.String(length=250), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("students", "year_back_reason")
    op.drop_column("students", "is_year_back")
