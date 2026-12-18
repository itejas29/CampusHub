"""Opt-in alumni profiles and confidential student concern handoffs.

No existing student data, statuses, passwords or permissions are rewritten.
"""
import sqlalchemy as sa
from alembic import op

revision = "0024_alumni_concerns"
down_revision = "0023_student_group_code"
branch_labels = None
depends_on = None


def timestamps():
    return [sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)]


def fk(name, target, *, nullable=False, ondelete="RESTRICT"):
    return sa.Column(name, sa.Integer(), sa.ForeignKey(target, ondelete=ondelete), nullable=nullable)


def upgrade():
    op.create_table("alumni_profiles", sa.Column("id", sa.Integer(), primary_key=True),
        fk("student_id", "students.id", ondelete="CASCADE"),
        sa.Column("graduation_year", sa.Integer()),
        *[sa.Column(name, sa.String(length)) for name, length in (
            ("personal_email", 255), ("phone", 30), ("linkedin_url", 500), ("organization", 200),
            ("job_title", 150), ("location", 150), ("tech_stack", 500), ("interests", 500))],
        sa.Column("bio", sa.Text()),
        *[sa.Column(name, sa.Boolean(), nullable=False) for name in (
            "available_for_mentoring", "is_listed", "share_email", "share_phone", "share_linkedin")],
        sa.Column("consent_version", sa.String(30)),
        sa.Column("consent_updated_at", sa.DateTime(timezone=True)),
        *timestamps(), sa.UniqueConstraint("student_id"))
    op.create_index("ix_alumni_profiles_is_listed", "alumni_profiles", ["is_listed"])
    op.create_table("student_concerns", sa.Column("id", sa.Integer(), primary_key=True),
        fk("student_id", "students.id"), fk("department_id", "departments.id"),
        fk("reporter_user_id", "users.id"), fk("mentor_faculty_id", "faculty.id"),
        fk("coordinator_faculty_id", "faculty.id", nullable=True),
        fk("hod_faculty_id", "faculty.id", nullable=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("category", sa.String(30), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False), *timestamps())
    for field in ("student_id", "department_id", "reporter_user_id", "mentor_faculty_id",
                  "coordinator_faculty_id", "hod_faculty_id", "status"):
        op.create_index(f"ix_student_concerns_{field}", "student_concerns", [field])
    op.create_table("student_concern_events", sa.Column("id", sa.Integer(), primary_key=True),
        fk("concern_id", "student_concerns.id", ondelete="CASCADE"), fk("actor_user_id", "users.id"),
        sa.Column("action", sa.String(30), nullable=False), sa.Column("from_status", sa.String(30)),
        sa.Column("to_status", sa.String(30), nullable=False), sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_student_concern_events_concern_id", "student_concern_events", ["concern_id"])


def downgrade():
    op.drop_table("student_concern_events")
    op.drop_table("student_concerns")
    op.drop_table("alumni_profiles")
