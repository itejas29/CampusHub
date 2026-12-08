"""Summer is offered to Semester VI, while existing work survives promotion."""
from types import SimpleNamespace

import pytest
from app.core.errors import BusinessRuleError
from app.models.enums import InternshipType, ProgramStatus
from app.models.internships import InternshipEnrollment, InternshipProgram
from app.services import internships as engine
from app.services import internship_windows as windows


@pytest.fixture
def summer(db, world):
    program = InternshipProgram(
        code="SUMMER-SIX", name="Summer Internship", type=InternshipType.SUMMER,
        department_id=world.departments["ICT"].id, target_semester=6,
        announce_from_semester=6, visible_to_semester=None,
        requires_organization=False, requires_industry_mentor=False,
        status=ProgramStatus.REGISTRATION_OPEN, config={},
    )
    db.add(program)
    db.flush()
    return program


@pytest.mark.parametrize("semester", [5, 6, 7, 8])
def test_listing_and_direct_fetch_offer_only_semester_six(api, db, world, login, summer, semester):
    world.student_a.student.current_semester = semester
    db.flush()
    headers = login(world.student_a.email)
    listing = api.get("/api/v1/internships/programs", headers=headers)
    assert listing.status_code == 200, listing.text
    assert (summer.id in {p["id"] for p in listing.json()}) is (semester == 6)
    direct = api.get(f"/api/v1/internships/programs/{summer.id}", headers=headers)
    assert direct.status_code == (200 if semester == 6 else 404), direct.text


@pytest.mark.parametrize("window_run", [False, True])
@pytest.mark.parametrize("semester", [7, 8])
def test_direct_new_registration_is_refused_even_for_window_run_program(api, db, world, login, summer, semester, window_run):
    world.student_a.student.current_semester = semester
    summer.config = {"windows": ["REGISTRATION"]} if window_run else {}
    db.flush()
    response = api.post(f"/api/v1/internships/programs/{summer.id}/enroll",
                        headers=login(world.student_a.email), json={})
    assert response.status_code == 409, response.text
    assert "Semester 6" in response.json()["error"]["message"]
    assert not list(db.query(InternshipEnrollment).all())


@pytest.mark.parametrize("target", [6, 7])
def test_semester_six_can_register(api, db, world, login, summer, target):
    summer.target_semester = target
    world.student_a.student.current_semester = 6
    db.flush()
    response = api.post(f"/api/v1/internships/programs/{summer.id}/enroll",
                        headers=login(world.student_a.email), json={})
    assert response.status_code == 201, response.text


@pytest.mark.parametrize("semester", [7, 8])
def test_promoted_student_keeps_record_and_submission_access(api, db, world, login, summer, semester):
    student = world.student_a.student
    student.current_semester = semester
    record = InternshipEnrollment(program_id=summer.id, student_id=student.id)
    db.add(record)
    db.flush()
    headers = login(world.student_a.email)
    listing = api.get("/api/v1/internships/programs", headers=headers)
    [program] = [p for p in listing.json() if p["id"] == summer.id]
    assert program["my_enrollment_id"] == record.id
    assert program["can_enroll"] is False
    assert api.get(f"/api/v1/internships/enrollments/{record.id}", headers=headers).status_code == 200
    edited = api.patch(f"/api/v1/internships/enrollments/{record.id}", headers=headers, json={"location": "Sample City"})
    assert edited.status_code == 200, edited.text
    engine.assert_submissions_open(summer, semester)
    assert db.get(InternshipEnrollment, record.id) is record


def test_window_service_rejects_late_new_registration_before_any_window_lookup(summer):
    with pytest.raises(BusinessRuleError, match="Semester 6"):
        windows.assert_can_register(None, summer, SimpleNamespace(current_semester=7), already_enrolled=False)
