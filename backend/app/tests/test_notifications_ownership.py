"""Notifications are private to the person they were sent to (QA Phase E).

Notifications name students, marks, mentors and deadlines. Each route must
work on the caller's own rows only: listing, the unread count, marking read
(one by one or all) and dismissing. Someone else's notification answers
exactly as a missing one does, so its existence is not revealed either.
"""
from __future__ import annotations

from sqlalchemy import select

from app.models.engagement import Notification
from app.models.enums import NotificationType

URL = "/api/v1/notifications"


def _notes(db, account, count, title):
    rows = [Notification(user_id=account.user.id, type=NotificationType.EVENT_ANNOUNCEMENT,
                         title=f"{title} {n}", message="m") for n in range(count)]
    db.add_all(rows)
    db.flush()
    return rows


def _unread(db, rows):
    db.expire_all()
    return [n.id for n in db.scalars(select(Notification).where(
        Notification.id.in_([r.id for r in rows]), Notification.is_read.is_(False)))]


def test_the_list_and_the_unread_count_are_your_own(api, db, world, login):
    mine = _notes(db, world.student_a, 2, "Mine")
    _notes(db, world.student_b, 3, "Theirs")
    body = api.get(URL, headers=login(world.student_a.email)).json()
    assert {n["id"] for n in body["items"]} == {n.id for n in mine}
    assert body["unread"] == 2


def test_marking_someone_elses_notification_read_changes_nothing(api, db, world, login):
    theirs = _notes(db, world.student_b, 2, "Theirs")
    response = api.post(f"{URL}/read", headers=login(world.student_a.email),
                        json={"ids": [n.id for n in theirs]})
    assert response.status_code == 200
    assert _unread(db, theirs) == [n.id for n in theirs]


def test_mark_all_read_marks_only_your_own(api, db, world, login):
    mine = _notes(db, world.student_a, 2, "Mine")
    theirs = _notes(db, world.student_b, 2, "Theirs")
    assert api.post(f"{URL}/read", headers=login(world.student_a.email),
                    json={"all": True}).status_code == 200
    assert _unread(db, mine) == []
    assert _unread(db, theirs) == [n.id for n in theirs]


def test_someone_elses_notification_cannot_be_dismissed_or_detected(api, db, world, login):
    (theirs,) = _notes(db, world.student_b, 1, "Theirs")
    headers = login(world.student_a.email)
    refused = api.delete(f"{URL}/{theirs.id}", headers=headers)
    missing = api.delete(f"{URL}/999999", headers=headers)
    assert refused.status_code == missing.status_code == 404
    assert refused.json() == missing.json()
    db.expire_all()
    assert db.get(Notification, theirs.id) is not None


def test_your_own_notification_can_be_dismissed(api, db, world, login):
    (mine,) = _notes(db, world.student_a, 1, "Mine")
    assert api.delete(f"{URL}/{mine.id}", headers=login(world.student_a.email)).status_code == 200
    db.expire_all()
    assert db.get(Notification, mine.id) is None


def test_the_page_size_is_bounded(api, world, login):
    headers = login(world.student_a.email)
    assert api.get(URL, headers=headers, params={"limit": 101}).status_code == 422
    assert api.get(URL, headers=headers, params={"limit": 0}).status_code == 422
