"""Student achievements, verified by the student's faculty mentor.

Revision ID: 0020_achievements
Revises: 0019_one_active_mentor
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0020_achievements"
down_revision = "0019_one_active_mentor"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "achievements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("student_id", sa.Integer(),
                  sa.ForeignKey("students.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("achieved_on", sa.Date(), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("file_id", sa.Integer(), sa.ForeignKey("files.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("reviewed_by_user_id", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("review_note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )
    op.create_index("ix_achievements_student_id", "achievements", ["student_id"])
    op.create_index("ix_achievements_status", "achievements", ["status"])


def downgrade() -> None:
    op.drop_index("ix_achievements_status", table_name="achievements")
    op.drop_index("ix_achievements_student_id", table_name="achievements")
    op.drop_table("achievements")
