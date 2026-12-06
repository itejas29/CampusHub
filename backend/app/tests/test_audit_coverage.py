"""Every data-changing action leaves an audit row (QA-14, permanent test).

A static scan of the 137 write routes found five that changed data and wrote
nothing to the audit log: leaving a club, cancelling an event registration,
marking interest in an event, uploading a file, and copying an NPTEL list into
a round. Each is now audited; each test drives the real route and finds the
row, naming who did it.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select

from app.core.config import settings
from app.models.community import Club, ClubMember, Event
from app.models.enums import EventStatus
from app.models.system import AuditLog
from app.tests.test_nptel_rounds import (  # noqa: F401  (fixtures)
    PDF, ROUNDS, coord, ict, live, make_round,
)

NOW = dt.datetime.now(dt.timezone.utc)


def audited(db, entity_type, actor_user_id):
    return db.scalars(select(AuditLog).where(
        AuditLog.entity_type == entity_type,
        AuditLog.actor_user_id == actor_user_id)).all()


def _event(db):
    event = Event(title="Audit Workshop", slug="audit-workshop",
                  start_at=NOW + dt.timedelta(days=3), status=EventStatus.PUBLISHED,
                  registration_required=True)
    db.add(event)
    db.flush()
    return event


def test_leaving_a_club_is_audited(api, db, world, login):
    club = Club(name="Audit Club", slug="audit-club")
    db.add(club)
    db.flush()
    db.add(ClubMember(club_id=club.id, student_id=world.student_a.student.id))
    db.flush()
    response = api.delete(f"/api/v1/clubs/{club.id}/leave", headers=login(world.student_a.email))
    assert response.status_code == 200, response.text
    assert audited(db, "club_member", world.student_a.user.id)


def test_cancelling_an_event_registration_is_audited(api, db, world, login):
    event = _event(db)
    headers = login(world.student_a.email)
    assert api.post(f"/api/v1/events/{event.id}/register", headers=headers,
                    json={}).status_code == 200
    response = api.delete(f"/api/v1/events/{event.id}/register", headers=headers)
    assert response.status_code == 200, response.text
    # Registering is audited too; the cancellation needs its own row.
    rows = audited(db, "event_registration", world.student_a.user.id)
    assert [r.description for r in rows] == [f"Registered for {event.title}",
                                              "Cancelled registration"]


def test_marking_interest_in_an_event_is_audited(api, db, world, login):
    event = _event(db)
    response = api.post(f"/api/v1/events/{event.id}/interest",
                        headers=login(world.student_a.email), json={"interested": True})
    assert response.status_code == 200, response.text
    assert audited(db, "event_interest", world.student_a.user.id)


def test_uploading_a_file_is_audited(api, db, world, login, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "LOCAL_STORAGE_DIR", str(tmp_path))
    response = api.post("/api/v1/files", headers=login(world.student_a.email),
                        files={"file": ("report.pdf", PDF, "application/pdf")})
    assert response.status_code == 201, response.text
    rows = audited(db, "file", world.student_a.user.id)
    assert [r.entity_id for r in rows] == [response.json()["id"]]


def test_copying_an_nptel_list_into_a_round_is_audited(api, db, coord, ict, live):
    rid = make_round(api, coord, ict, title="Semester VI round")
    response = api.post(f"{ROUNDS}/{rid}/courses/copy/{live}", headers=coord)
    assert response.status_code == 200, response.text
    # Creating the round is audited too; the copy needs its own row.
    descriptions = db.scalars(select(AuditLog.description).where(
        AuditLog.entity_type == "mooc_round", AuditLog.entity_id == rid)).all()
    assert any(d.startswith("Copied ") for d in descriptions), descriptions
