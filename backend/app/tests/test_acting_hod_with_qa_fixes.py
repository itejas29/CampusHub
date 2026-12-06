"""The acting HoD (27 Oct 2026) and the QA fixes (QA-15, QA-16) together.

Both arrived on master separately; these pin down how they meet:

* the paged internship list (QA-16) shows an acting HoD exactly the students
  of the seat they cover, and nothing while the seat has a coordinator;
* covering a seat never lets the HoD be made a student's mentor, through the
  one-active-mentor service (QA-15) or otherwise.
"""
from __future__ import annotations

from sqlalchemy import select

from app.models.engagement import MentorAssignment
from app.tests.test_hod_acting_coordinator import (  # noqa: F401  (fixtures)
    ROLES, cssi_assignment, hod, ict_cssi,
)
from app.tests.test_mentor_allocation import _enrol

PAGE = "/api/v1/internships/enrollments/page"
ASSIGN = "/api/v1/mentorship/assignments"


def _ids(api, headers):
    response = api.get(PAGE, headers=headers, params={"page_size": 200})
    assert response.status_code == 200, response.text
    return {r["id"] for r in response.json()["items"]}


def test_the_paged_list_follows_the_seat_the_hod_covers(api, db, world, login, hod, ict_cssi):
    students = {e.id for e in _enrol(db, world, ict_cssi, 4)}
    headers = login(hod.email)
    assert not students & _ids(api, headers)          # CSSI has a coordinator

    removed = api.delete(f"{ROLES}/{cssi_assignment(db, world).id}",
                         headers=login(world.admin.email))
    assert removed.status_code == 200, removed.text
    assert students <= _ids(api, headers)             # the seat fell to the HoD


def test_an_acting_hod_still_cannot_be_given_a_mentee(api, db, world, login, hod):
    api.delete(f"{ROLES}/{cssi_assignment(db, world).id}", headers=login(world.admin.email))
    student = world.student_a.student
    response = api.post(ASSIGN, headers=login(world.admin.email),
                        params={"student_id": student.id, "faculty_id": hod.faculty.id})
    assert response.status_code in (400, 403, 409), response.text
    assert not db.scalars(select(MentorAssignment).where(
        MentorAssignment.faculty_id == hod.faculty.id,
        MentorAssignment.is_active.is_(True))).all()
