"""The NPTEL verification queue: the right departments, at a fixed cost (QA Phase E).

`GET /mooc/admin/registrations` loaded every registration in the institution,
then asked "may this viewer see it?" — and looked up the student, the account
and the certificate — once per row. The question is now asked once per
department and applied in SQL, and the rest is loaded in batches. Who sees
what is unchanged; these pin both down.
"""
from __future__ import annotations

from sqlalchemy import event

from app.models.academics import MoocRegistration
from app.models.enums import Role, VerificationStatus
from app.models.identity import Student, UserRole
from app.models.system import StoredFile
from app.tests.test_module_audit_fixes import mooc  # noqa: F401  (fixture)
from app.tests.test_registration_rounds_api import campus  # noqa: F401  (fixture)

QUEUE = "/api/v1/mooc/admin/registrations"


def _register(db, make_student, offering_id, program, count):
    rows = []
    for _ in range(count):
        student = make_student(program, 2023, semester=5)
        stored = StoredFile(filename="c.pdf", storage_key=f"k/{student.id}.pdf",
                            original_name="c.pdf", content_type="application/pdf",
                            size_bytes=10, category="CERTIFICATE")
        db.add(stored)
        db.flush()
        reg = MoocRegistration(student_id=student.id, course_offering_id=offering_id,
                               platform="NPTEL", certificate_file_id=stored.id,
                               verification_status=VerificationStatus.PENDING)
        db.add(reg)
        rows.append(reg)
    db.flush()
    return rows


def _queue(api, headers):
    response = api.get(QUEUE, headers=headers)
    assert response.status_code == 200, response.text
    return {r["id"] for r in response.json()}


def test_each_viewer_sees_exactly_the_departments_they_verify_for(
        api, db, world, login, make_student, mooc):  # noqa: F811
    ict = {mooc.id} | {r.id for r in _register(db, make_student, mooc.course_offering_id,
                                                 "B.TECH-ICT", 3)}
    cse = {r.id for r in _register(db, make_student, mooc.course_offering_id, "B.TECH-CE", 4)}

    assert _queue(api, login(world.admin.email)) == ict | cse          # registrar: all
    assert _queue(api, login(world.summer_ict.email)) == ict           # ICT's NPTEL coordinator
    office = world.summer_cse                                          # CSE's office
    db.add(UserRole(user_id=office.user.id, role=Role.DEPARTMENT_ADMIN))
    db.flush()
    assert _queue(api, login(office.email)) == cse
    assert api.get(QUEUE, headers=login(world.student_a.email)).status_code == 403


def test_the_status_filter_still_applies_within_the_viewers_departments(
        api, db, world, login, make_student, mooc):  # noqa: F811
    done = _register(db, make_student, mooc.course_offering_id, "B.TECH-ICT", 2)
    for reg in done:
        reg.verification_status = VerificationStatus.VERIFIED
    db.flush()
    response = api.get(QUEUE, headers=login(world.summer_ict.email),
                       params={"verification_status": "VERIFIED"})
    assert {r["id"] for r in response.json()} == {r.id for r in done}


def test_the_queue_costs_the_same_queries_however_many_registrations(
        api, db, world, login, make_student, mooc):  # noqa: F811
    headers = login(world.summer_ict.email)

    def queries():
        count = [0]

        def tick(*_):
            count[0] += 1
        engine = db.get_bind()
        event.listen(engine, "before_cursor_execute", tick)
        try:
            rows = api.get(QUEUE, headers=headers).json()
        finally:
            event.remove(engine, "before_cursor_execute", tick)
        assert all(r["student_name"] and r["certificate_url"] for r in rows)
        return count[0], len(rows)

    _register(db, make_student, mooc.course_offering_id, "B.TECH-ICT", 2)
    _register(db, make_student, mooc.course_offering_id, "B.TECH-CE", 2)
    few, seen_few = queries()
    _register(db, make_student, mooc.course_offering_id, "B.TECH-ICT", 10)
    _register(db, make_student, mooc.course_offering_id, "B.TECH-CE", 10)
    many, seen_many = queries()
    assert (seen_few, seen_many) == (3, 13)
    assert many == few
    assert db.get(Student, world.student_a.student.id) is not None
