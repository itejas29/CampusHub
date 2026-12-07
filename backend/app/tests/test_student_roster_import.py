"""Official rosters replace identity data without replacing student records."""
import copy
import datetime as dt

import pytest
from sqlalchemy import func, select

from app.models.engagement import MentorAssignment
from app.models.enums import StudentStatus
from app.models.identity import Student, User
from app.services.student_roster import apply_roster


def roster():
    return {"source": {"sha256": "test-source"}, "students": [
        {"roll_number": "23BIT900", "name": "Roster Student", "semester": 7,
         "division": "Div-4", "group": "H12"},
        {"roll_number": "21BIT901", "name": "Older Intake Student", "semester": 7,
         "division": "Div-3", "group": "H9"},
    ]}


def test_import_is_idempotent_and_preserves_student_links(db, world):
    existing = world.student_a.student
    existing.roll_number, existing.current_semester = "23BIT900", 7
    old_id, old_user = existing.id, existing.user_id
    db.add(MentorAssignment(student_id=old_id, faculty_id=world.mentor_ict.faculty.id,
                            is_active=True, assigned_at=dt.datetime.now(dt.timezone.utc)))
    db.flush()
    count = db.scalar(select(func.count()).select_from(Student))
    assert apply_roster(db, roster())["created"] == 1
    assert db.scalar(select(func.count()).select_from(Student)) == count
    result = apply_roster(db, roster(), apply=True)
    assert result["created"] == 1 and result["matched"] == 1
    assert (existing.id, existing.user_id) == (old_id, old_user)
    assert existing.user.full_name == "Roster Student"
    assert existing.group_code == "H12" and existing.cpi is None
    assert db.scalar(select(MentorAssignment.student_id)) == old_id
    added = db.scalar(select(Student).where(Student.roll_number == "21BIT901"))
    assert added.current_semester == 7 and added.admission_year == 2021
    assert added.user.must_change_password is True and added.cpi is None
    assert added.guardian_name is None and added.user.phone is None
    assert apply_roster(db, roster(), apply=True)["created"] == 0
    assert world.student_b.student.current_semester == 4


def test_retires_only_missing_students_in_the_target_semester(db, world):
    world.student_a.student.current_semester = 7
    db.flush()
    report = apply_roster(db, roster(), retire_missing=True, apply=True)
    assert report["retired"] == 1
    assert world.student_a.student.status == StudentStatus.INACTIVE
    assert world.student_a.user.is_active is False
    assert world.student_b.user.is_active is True
    assert db.get(Student, world.student_a.student.id) is not None


def test_duplicate_rolls_fail_before_any_mutation(db, world):
    doc = roster()
    doc["students"].append(copy.deepcopy(doc["students"][0]))
    original = world.student_a.user.full_name
    with pytest.raises(ValueError, match="duplicate"):
        apply_roster(db, doc, apply=True)
    assert world.student_a.user.full_name == original


def test_cross_department_collision_does_not_rename_anyone(db, world):
    world.student_a.student.roll_number = "23BIT900"
    world.student_a.student.department_id = world.departments["CSE"].id
    db.flush()
    with pytest.raises(ValueError, match="another department"):
        apply_roster(db, roster(), apply=True)
    assert world.student_a.user.full_name == "Student A"


def test_removing_academic_grades_preserves_internship_evaluation_scores(db, world):
    from app.models.internships import InternshipProgram, InternshipEnrollment, InternshipEvaluation
    from app.models.enums import InternshipType
    program = InternshipProgram(code="ROSTER-I", name="Internship", type=InternshipType.CSSI,
                                department_id=world.departments["ICT"].id, config={})
    db.add(program)
    db.flush()
    enrollment = InternshipEnrollment(program_id=program.id, student_id=world.student_a.student.id)
    db.add(enrollment)
    db.flush()
    evaluation = InternshipEvaluation(enrollment_id=enrollment.id, total_marks=85, max_marks=100, grade="A")
    db.add(evaluation)
    db.flush()
    apply_roster(db, roster(), apply=True)
    assert world.student_a.student.cpi is None
    assert evaluation.total_marks == 85 and evaluation.grade == "A"


def test_group_is_available_in_lists_profiles_and_auth_without_cpi(api, db, world, login, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "ACADEMIC_GRADES_ENABLED", False)
    world.student_a.student.group_code = "H2"
    db.flush()
    headers = login(world.admin.email)
    result = api.get(f"/api/v1/students/{world.student_a.student.id}", headers=headers)
    assert result.status_code == 200
    assert result.json()["group_code"] == "H2"
    assert result.json()["cpi"] is None
    personal = api.get(f"/api/v1/student-profile/{world.student_a.student.id}", headers=headers)
    assert personal.json()["personal"]["group_code"] == "H2"
    assert personal.json()["academic"]["cpi"] is None


def test_edited_contact_details_are_not_replaced_by_missing_pdf_fields(db, world):
    student = world.student_a.student
    student.roll_number = "23BIT900"
    student.guardian_name = student.user.full_name.split()[-1] + " family contact"
    student.enrollment_number = f"PDEU{student.admission_year}{student.roll_number[-3:]}"
    student.user.phone = "+91 9000000000"
    student.address = "A confirmed address"
    student.updated_at = student.created_at + dt.timedelta(days=1)
    db.flush()
    apply_roster(db, roster(), apply=True)
    assert student.user.phone == "+91 9000000000"
    assert student.address == "A confirmed address"
