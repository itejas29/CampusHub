"""More limits that hold when requests arrive at the same instant (PostgreSQL only).

The QA run reproduced these with scripts against a running server
(reports/qa/tools/race_mentor_cap.py, race_preferences.py); these are the
permanent versions (Phase D):

* QA-03 — a mentor capped at N took N+3…N+5 students when the coordinator's
  assignments landed together;
* QA-04 — a student submitting two different preference lists at once got a
  500 for all but one of them; each submission must succeed in turn, the
  last replacing the list whole.

The test data is the same world the rest of the suite uses (`world`,
`campus`), built on a session whose commits are real — simultaneous requests
need separate transactions — then the app is switched to one session per
request, as in production. Every table is emptied afterwards.
"""
from __future__ import annotations

import asyncio
import os

import pytest
from sqlalchemy import func, select

from app.models.academics import CourseOffering, ElectiveAllocation, ElectivePreference
from app.models.enums import InternshipType
from app.models.internships import InternshipEnrollment, InternshipProgram
from app.tests.test_mentor_allocation import _enrol
from app.tests.test_pg_concurrency import _at_once, committed  # noqa: F401  (fixture)
from app.tests.test_registration_rounds_api import (  # noqa: F401  (fixtures)
    campus, draft, live,
)

pytestmark = pytest.mark.skipif(not os.environ.get("CAMPUSHUB_TEST_DATABASE_URL"),
                                reason="needs PostgreSQL (CAMPUSHUB_TEST_DATABASE_URL)")


@pytest.fixture
def db(committed):  # noqa: F811
    """The suite's fixtures, built on committed data."""
    return committed


def _one_session_per_request(db):
    """Commit the setup, then serve each request with its own session."""
    from sqlalchemy.orm import sessionmaker

    from app.db.session import get_db
    from app.main import app

    db.commit()
    factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)

    def per_request():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = per_request


def test_a_mentor_never_takes_more_students_than_the_cap(db, world, api, login):
    program = InternshipProgram(code="SI-RACE", name="Summer (race)",
                                type=InternshipType.SUMMER,
                                department_id=world.departments["ICT"].id,
                                config={"mentor_capacity": 3})
    db.add(program)
    db.flush()
    records = _enrol(db, world, program, 10)
    mentor = world.mentor_ict.faculty
    headers = login(world.admin.email)
    _one_session_per_request(db)

    responses = asyncio.run(_at_once([
        (lambda c, e=e: c.post(f"/api/v1/internships/enrollments/{e.id}/mentor",
                               headers=headers,
                               json={"mentor_faculty_id": mentor.id, "reason": "QA-03 race"}))
        for e in records]))

    assert sorted(r.status_code for r in responses) == [200] * 3 + [409] * 7
    db.expire_all()
    assert db.scalar(select(func.count(InternshipEnrollment.id)).where(
        InternshipEnrollment.program_id == program.id,
        InternshipEnrollment.mentor_faculty_id == mentor.id)) == 3


def test_simultaneous_preference_lists_leave_exactly_one_of_them(
        db, world, api, login, campus, live):
    offerings = campus.offerings["OE1"]
    component = campus.components["OE1"].id
    forward = [{"course_offering_id": o.id, "preference_order": i + 1}
               for i, o in enumerate(offerings)]
    backward = [{"course_offering_id": o.id, "preference_order": i + 1}
                for i, o in enumerate(reversed(offerings))]
    headers = login(world.student_a.email)
    student = world.student_a.student.id
    _one_session_per_request(db)

    for _trial in range(5):
        responses = asyncio.run(_at_once([
            (lambda c, p=p: c.post("/api/v1/electives/preferences", headers=headers,
                                   json={"curriculum_component_id": component,
                                         "preferences": p}))
            for p in (forward, backward, forward, backward)]))
        # Each takes its turn and replaces the list whole. Without the lock the
        # losers hit the unique index: a 500 at first, then a "conflicts with
        # existing data" 409 — an error for a double-click either way.
        assert [r.status_code for r in responses] == [200] * 4, [r.text for r in responses]
        db.expire_all()
        held = [{"course_offering_id": o, "preference_order": n} for o, n in db.execute(
            select(ElectivePreference.course_offering_id, ElectivePreference.preference_order)
            .where(ElectivePreference.student_id == student,
                   ElectivePreference.curriculum_component_id == component)
            .order_by(ElectivePreference.preference_order)).all()]
        assert held in (forward, backward)


@pytest.mark.parametrize("capacity, placed", [(None, 12), (5, 5)])
def test_manual_placements_at_once_keep_the_seat_count_true(
        db, world, api, login, campus, make_student, capacity, placed):
    """QA-05 (fixed preventively, now proved): the coordinator placing many
    students by hand at once loses no seat-counter update, and a single-section
    capped course never takes more than its seats."""
    offering = campus.offerings["OE1"][0]
    offering.section_capacity = capacity
    offering.allow_multiple_sections = capacity is None
    students = [make_student("B.TECH-ICT", 2024, semester=3) for _ in range(12)]
    headers = login(world.admin.email)
    _one_session_per_request(db)

    responses = asyncio.run(_at_once([
        (lambda c, s=s: c.post("/api/v1/electives/admin/allocations/manual", headers=headers,
                               json={"student_id": s.id, "course_offering_id": offering.id,
                                     "curriculum_component_id": campus.components["OE1"].id}))
        for s in students]))

    assert sorted(r.status_code for r in responses) == [200] * placed + [409] * (12 - placed)
    db.expire_all()
    seated = db.scalar(select(func.count(ElectiveAllocation.id)).where(
        ElectiveAllocation.course_offering_id == offering.id))
    assert seated == placed and db.get(CourseOffering, offering.id).seats_filled == placed


@pytest.mark.parametrize("second", ["cap", "other_item"])
def test_two_settings_changed_at_once_both_survive(db, world, api, login, second):
    """Stale updates (QA Phase E): the mentor cap, each confirmation and the
    locked mentor allocation all live in the programme's `config`. Two changes
    landing together must both be kept — neither may write back a copy it
    read before the other one was saved."""
    from app.models.internships import InternshipProgram as Program

    program = Program(code="CFG-RACE", name="Config race", type=InternshipType.SUMMER,
                      department_id=world.departments["ICT"].id, config={})
    db.add(program)
    db.flush()
    headers = login(world.admin.email)
    _one_session_per_request(db)
    base = f"/api/v1/internships/programs/{program.id}"
    calls = {
        "cap": lambda c: c.patch(base, headers=headers, json={"mentor_capacity": 7}),
        "other_item": lambda c: c.post(f"{base}/confirm", headers=headers,
                                       json={"item": "Rubric"}),
    }
    for _trial in range(10):
        db.get(Program, program.id).config = {
            "requires_faculty_confirmation": ["Stages", "Rubric"], "windows": ["REGISTRATION"]}
        db.commit()
        responses = asyncio.run(_at_once([
            lambda c: c.post(f"{base}/confirm", headers=headers, json={"item": "Stages"}),
            calls[second]]))
        assert [r.status_code for r in responses] == [200, 200], [r.text for r in responses]
        db.expire_all()
        config = db.get(Program, program.id).config
        assert config["windows"] == ["REGISTRATION"]
        if second == "cap":
            assert (config.get("mentor_capacity"), config["requires_faculty_confirmation"]) \
                == (7, ["Rubric"])
        else:
            assert config["requires_faculty_confirmation"] == []
