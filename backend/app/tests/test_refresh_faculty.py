"""Production faculty changes preserve students, real accounts and history."""
from sqlalchemy import func, select
from app.models.identity import FacultyRoleAssignment, Student
from ops.refresh_faculty import refresh


def test_refresh_retires_sample_accounts_without_deleting_student_records(db, world):
    sample = world.cssi_ict
    sample.faculty.is_demo = True
    world.plain.faculty.is_demo = False
    db.flush()
    student_ids = list(db.scalars(select(Student.id).order_by(Student.id)))
    result = refresh(db, retire_samples=True)
    db.flush()
    assert result["portfolios"]["portfolios"] == 31
    assert result["retired_sample_faculty"] == 1
    assert sample.faculty.is_active is False
    assert sample.user.is_active is False
    assert sample.user.sessions_valid_after is not None
    assert world.plain.user.is_active is True
    assert world.admin.is_active is True
    assert list(db.scalars(select(Student.id).order_by(Student.id))) == student_ids
    assert all(not a.is_active for a in db.scalars(select(FacultyRoleAssignment).where(
        FacultyRoleAssignment.faculty_id == sample.faculty.id)))
    assert refresh(db, retire_samples=True)["retired_sample_faculty"] == 0
