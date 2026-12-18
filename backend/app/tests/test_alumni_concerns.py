"""Consent is enforced on the wire; concerns cannot skip their handlers."""
import datetime as dt

import pytest
from sqlalchemy import select

from app.models.alumni_conduct import ConcernEvent, StudentConcern
from app.models.engagement import MentorAssignment, Notification
from app.models.enums import AssignedRole, CoordinationDomain, Role, StudentStatus
from app.models.identity import FacultyRoleAssignment, UserRole


@pytest.fixture
def routed(db, world):
    db.add(MentorAssignment(student_id=world.student_a.student.id,
                            faculty_id=world.mentor_ict.faculty.id, is_active=True))
    coordinator = world.summer_ict
    db.add(FacultyRoleAssignment(faculty_id=coordinator.faculty.id,
        role=AssignedRole.COORDINATOR, domain=CoordinationDomain.MENTORSHIP,
        department_id=world.departments["ICT"].id, is_active=True))
    world.departments["ICT"].hod_faculty_id = world.cssi_ict.faculty.id
    db.add(UserRole(user_id=world.cssi_ict.user.id, role=Role.HOD))
    db.commit()
    return world


def raise_case(api, headers, world):
    return api.post("/api/v1/concerns", headers=headers, json={
        "student_id": world.student_a.student.id, "title": "Classroom incident for review",
        "description": "A factual observation that needs private review by the assigned mentor.",
        "category": "DISCIPLINE", "occurred_on": dt.date.today().isoformat()})


def action(api, headers, case, verb="FORWARD", **kwargs):
    return api.post(f"/api/v1/concerns/{case['id']}/actions", headers=headers,
                    json={"action": verb, "note": "Reviewed the factual observation and requested follow-up.",
                          "expected_version": case["version"], **kwargs})


def test_alumni_private_by_default_granular_consent_and_revocation(api, db, world, login):
    world.student_a.student.status = StudentStatus.GRADUATED
    db.commit()
    owner, junior = login(world.student_a.email), login(world.student_b.email)
    data = {"personal_email": "alumnus@example.org", "phone": "+91 98765 43210",
            "linkedin_url": "https://www.linkedin.com/in/test-alumnus",
            "organization": "Example Labs", "job_title": "Engineer", "tech_stack": "Python, React",
            "graduation_year": dt.date.today().year, "available_for_mentoring": True}
    saved = api.put("/api/v1/alumni/me", headers=owner, json=data)
    assert saved.status_code == 200, saved.text
    assert saved.json()["is_listed"] is False
    assert api.get("/api/v1/alumni", headers=junior).json()["total"] == 0
    consent = {"is_listed": True, "share_linkedin": True,
               "version": saved.json()["consent_version"], "accepted": False}
    assert api.put("/api/v1/alumni/me/consent", headers=owner, json=consent).status_code == 422
    consent["accepted"] = True
    assert api.put("/api/v1/alumni/me/consent", headers=owner, json=consent).status_code == 200
    directory = api.get("/api/v1/alumni?q=Python&mentoring=true", headers=junior)
    assert directory.headers["cache-control"] == "no-store"
    profile = directory.json()["items"][0]
    assert profile["linkedin_url"] == data["linkedin_url"]
    assert profile["personal_email"] is None and profile["phone"] is None
    assert "email" not in profile and "consent_text" not in profile
    # Even staff cannot override the alumni's sharing choices.
    assert api.get("/api/v1/alumni", headers=login(world.admin.email)).json()["items"][0]["phone"] is None
    assert api.get("/api/v1/alumni?q=alumnus@example.org", headers=junior).json()["total"] == 0
    consent.update(is_listed=False, accepted=False)
    revoked = api.put("/api/v1/alumni/me/consent", headers=owner, json=consent)
    assert revoked.status_code == 200
    assert revoked.json()["share_linkedin"] is False
    assert api.get("/api/v1/alumni", headers=junior).json()["total"] == 0


def test_alumni_requires_graduation_even_in_semester_eight(api, db, world, login):
    world.student_a.student.current_semester = 8
    db.commit()
    headers = login(world.student_a.email)
    assert api.get("/api/v1/alumni/me", headers=headers).status_code == 403
    assert api.put("/api/v1/alumni/me", headers=headers, json={}).status_code == 403
    assert api.get("/api/v1/alumni").status_code == 401
    assert api.get("/api/v1/auth/me", headers=headers).json()["student"]["status"] == "ACTIVE"


def test_withdrawing_before_profile_creation_is_safe_and_idempotent(api, db, world, login):
    world.student_a.student.status = StudentStatus.GRADUATED
    db.commit()
    headers = login(world.student_a.email)
    for _ in range(2):
        response = api.put("/api/v1/alumni/me/consent", headers=headers,
                          json={"is_listed": False, "version": "old"})
        assert response.status_code == 200
        assert response.json()["is_listed"] is False


@pytest.mark.parametrize("body", [
    {"linkedin_url": "javascript:alert(1)"}, {"linkedin_url": "https://www.linkedin.com.evil.org/in/abc"},
    {"linkedin_url": "https://www.linkedin.com@evil.org/in/abc"}, {"phone": "99"},
    {"organization": "x" * 201}, {"is_listed": True}, {"graduation_year": 2101},
])
def test_alumni_validation_and_no_consent_mass_assignment(api, db, world, login, body):
    world.student_a.student.status = StudentStatus.GRADUATED
    db.commit()
    assert api.put("/api/v1/alumni/me", headers=login(world.student_a.email), json=body).status_code == 422


def test_concern_full_chain_privacy_notifications_and_finality(api, db, routed, login):
    w = routed
    reporter, mentor, coordinator, hod = [login(p.email) for p in
        (w.plain, w.mentor_ict, w.summer_ict, w.cssi_ict)]
    result = raise_case(api, reporter, w)
    assert result.status_code == 201, result.text
    case = result.json()
    path = f"/api/v1/concerns/{case['id']}"
    assert case["status"] == "MENTOR_REVIEW"
    assert api.get(path, headers=coordinator).status_code == 404
    assert api.get(path, headers=hod).status_code == 404
    assert api.get(path, headers=login(w.student_a.email)).status_code == 403
    assert action(api, reporter, case).status_code == 403
    assert api.get("/api/v1/concerns", headers=coordinator).json()["total"] == 0
    forwarded = action(api, mentor, case, coordinator_faculty_id=w.summer_ict.faculty.id)
    assert forwarded.status_code == 200, forwarded.text
    next_case = forwarded.json()
    assert next_case["status"] == "COORDINATOR_REVIEW"
    assert action(api, mentor, case, coordinator_faculty_id=w.summer_ict.faculty.id).status_code == 409
    assert action(api, coordinator, next_case, "RESOLVE").status_code == 403
    result = action(api, coordinator, next_case)
    assert result.status_code == 200, result.text
    final = action(api, hod, result.json(), "RESOLVE")
    assert final.status_code == 200, final.text
    assert final.json()["status"] == "RESOLVED"
    assert len(final.json()["events"]) == 4
    assert action(api, hod, final.json()).status_code == 403
    assert w.student_a.student.status == StudentStatus.ACTIVE
    # Reporter sees their original report and status, not private reviewer notes.
    own = api.get(path, headers=reporter).json()
    assert own["events"][0]["note"] is not None
    assert all(e["note"] is None for e in own["events"][1:])
    notes = db.scalars(select(Notification).where(Notification.link == f"/concerns/{case['id']}")).all()
    assert {n.user_id for n in notes} == {w.mentor_ict.user.id, w.summer_ict.user.id, w.cssi_ict.user.id}
    assert all(w.student_a.user.full_name not in n.message for n in notes)


def test_concern_requires_mentor_and_cannot_choose_unrelated_coordinator(api, db, world, login):
    reporter = login(world.plain.email)
    assert raise_case(api, reporter, world).status_code == 409
    assert db.scalar(select(StudentConcern)) is None
    assert db.scalar(select(ConcernEvent)) is None


def test_concern_returns_preserve_history_and_wrong_scope_refused(api, db, routed, login):
    w = routed
    case = raise_case(api, login(w.plain.email), w).json()
    mentor = login(w.mentor_ict.email)
    assert action(api, mentor, case, coordinator_faculty_id=w.summer_cse.faculty.id).status_code == 422
    next_case = action(api, mentor, case, coordinator_faculty_id=w.summer_ict.faculty.id).json()
    returned = action(api, login(w.summer_ict.email), next_case, "RETURN")
    assert returned.status_code == 200
    assert returned.json()["status"] == "MENTOR_REVIEW"
    assert len(returned.json()["events"]) == 3
    assert api.get(f"/api/v1/concerns/{case['id']}", headers=login(w.summer_cse.email)).status_code == 404


def test_concern_missing_hod_does_not_partially_forward(api, db, routed, login):
    w = routed
    case = raise_case(api, login(w.plain.email), w).json()
    case = action(api, login(w.mentor_ict.email), case, coordinator_faculty_id=w.summer_ict.faculty.id).json()
    w.departments["ICT"].hod_faculty_id = None
    db.commit()
    failed = action(api, login(w.summer_ict.email), case)
    assert failed.status_code == 409
    assert db.get(StudentConcern, case["id"]).status == "COORDINATOR_REVIEW"
