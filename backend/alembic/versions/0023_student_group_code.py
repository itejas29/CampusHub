"""Preserve the teaching group supplied in an official student roster."""
import sqlalchemy as sa
from alembic import op

revision = "0023_student_group_code"
down_revision = "0022_department_portfolios"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("students", sa.Column("group_code", sa.String(10), nullable=True))


def downgrade():
    op.drop_column("students", "group_code")
