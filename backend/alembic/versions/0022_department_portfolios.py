"""Department portfolios (who holds each responsibility) — informational only.

Revision ID: 0022_department_portfolios
Revises: 0021_student_year_back
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0022_department_portfolios"
down_revision = "0021_student_year_back"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "department_portfolios",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("department_id", sa.Integer(),
                  sa.ForeignKey("departments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False, server_default="PORTFOLIO"),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("remarks", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )
    op.create_index("ix_department_portfolios_department_id", "department_portfolios",
                    ["department_id"])
    op.create_table(
        "portfolio_members",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("portfolio_id", sa.Integer(),
                  sa.ForeignKey("department_portfolios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("faculty_id", sa.Integer(), sa.ForeignKey("faculty.id", ondelete="SET NULL")),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_portfolio_members_portfolio_id", "portfolio_members", ["portfolio_id"])
    op.create_index("ix_portfolio_members_faculty_id", "portfolio_members", ["faculty_id"])


def downgrade() -> None:
    op.drop_table("portfolio_members")
    op.drop_table("department_portfolios")
