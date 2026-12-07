"""Semester promotion and year-back holds (HoD + Super Admin)."""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core.security import hash_password
from app.models.engagement import Notification
from app.models.enums import Role, StudentStatus
from app.models.identity import Faculty, User, UserRole
from app.models.system import AuditLog
from app.services import scope

PROMOTIONS = "/api/v1/admin/promotions"


@pytest.fixture
def hod_ict(db, world):
    """Make `world.plain` the Head of ICT."""
    scope.set_hod(db, world.departments["ICT"], world.plain.faculty)
    db.flush()
    return world.plain


def _make_dept_admin(db, world, *, email="dept.admin@test.example.com", dept="ICT"):
    user = User(email=email, hashed_password=hash_password(world.password), full_name="Dept Admin")
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role=Role.FACULTY))
    db.add(UserRole(user_id=user.id, role=Role.DEPARTMENT_ADMIN))
    db.add(Faculty(
        user_id=user.id,
        employee_code="F-DADMIN-ICT",
        department_id=world.departments[dept].id,
        designation="Professor",
    ))
    db.flush()
    return user


def test_hod_promotes_semester_cohort_and_stops_year_back_student(api, db, world, login, hod_ict):
    headers = login(hod_ict.email)
    ict_id = world.departments["ICT"].id

    # Mark student_b as year back before running semester promotion.
    yb_res = api.post(
        f"{PROMOTIONS}/year-back",
        headers=headers,
        json={
            "student_ids": [world.student_b.student.id],
            "is_year_back": True,
            "reason": "Excess backlogs in Sem IV",
        },
    )
    assert yb_res.status_code == 200, yb_res.text
    assert yb_res.json()["updated_count"] == 1

    # Dry-run preview must report exact counts without changing semesters.
    preview = api.post(
        f"{PROMOTIONS}/promote",
        headers=headers,
        json={"department_id": ict_id, "from_semester": 4, "dry_run": True},
    )
    assert preview.status_code == 200, preview.text
    pdata = preview.json()
    assert pdata["dry_run"] is True
    assert pdata["promoted_count"] == 1
    assert pdata["held_year_back_count"] == 1
    assert [h["id"] for h in pdata["held_students"]] == [world.student_b.student.id]

    db.refresh(world.student_a.student)
    db.refresh(world.student_b.student)
    assert world.student_a.student.current_semester == 4
    assert world.student_b.student.current_semester == 4

    # Live run advances student_a to Sem V and leaves student_b at Sem IV.
    run = api.post(
        f"{PROMOTIONS}/promote",
        headers=headers,
        json={"department_id": ict_id, "from_semester": 4, "dry_run": False},
    )
    assert run.status_code == 200, run.text
    rdata = run.json()
    assert rdata["dry_run"] is False
    assert rdata["promoted_count"] == 1
    assert rdata["held_year_back_count"] == 1
    assert rdata["promoted_students"][0]["id"] == world.student_a.student.id
    assert rdata["promoted_students"][0]["new_semester"] == 5

    db.refresh(world.student_a.student)
    db.refresh(world.student_b.student)
    assert world.student_a.student.current_semester == 5
    assert world.student_b.student.current_semester == 4
    assert world.student_b.student.is_year_back is True
    assert world.student_b.student.year_back_reason == "Excess backlogs in Sem IV"

    # Both year-back hold and promotion must be audited.
    promo_logs = db.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "semester_promotion",
            AuditLog.actor_user_id == hod_ict.user.id,
        )
    ).all()
    assert len(promo_logs) == 1
    assert promo_logs[0].meta["promoted_count"] == 1

    # Promoted student receives a notification.
    notifs = db.scalars(
        select(Notification).where(Notification.user_id == world.student_a.user.id)
    ).all()
    assert any("Promoted to Semester V" in n.title for n in notifs)


def test_manual_hold_during_promotion_stops_student_and_can_persist_year_back(
    api, db, world, login, hod_ict, make_student
):
    headers = login(hod_ict.email)
    ict_id = world.departments["ICT"].id
    extra = make_student("B.TECH-ICT", 2024, semester=4)

    res = api.post(
        f"{PROMOTIONS}/promote",
        headers=headers,
        json={
            "department_id": ict_id,
            "from_semester": 4,
            "hold_student_ids": [world.student_b.student.id],
            "mark_held_as_year_back": True,
            "hold_reason": "Detained — short attendance",
            "dry_run": False,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["promoted_count"] == 2
    assert body["held_manual_count"] == 1

    db.refresh(world.student_a.student)
    db.refresh(extra)
    db.refresh(world.student_b.student)
    assert world.student_a.student.current_semester == 5
    assert extra.current_semester == 5
    assert world.student_b.student.current_semester == 4
    assert world.student_b.student.is_year_back is True
    assert world.student_b.student.year_back_reason == "Detained — short attendance"


def test_clearing_year_back_allows_subsequent_promotion(api, db, world, login, hod_ict):
    headers = login(hod_ict.email)
    ict_id = world.departments["ICT"].id

    # Mark and then clear student_b's year-back hold.
    api.post(
        f"{PROMOTIONS}/year-back",
        headers=headers,
        json={"student_ids": [world.student_b.student.id], "is_year_back": True, "reason": "Pending re-exam"},
    )
    clear_res = api.post(
        f"{PROMOTIONS}/year-back",
        headers=headers,
        json={"student_ids": [world.student_b.student.id], "is_year_back": False},
    )
    assert clear_res.status_code == 200, clear_res.text

    db.refresh(world.student_b.student)
    assert world.student_b.student.is_year_back is False
    assert world.student_b.student.year_back_reason is None

    promo = api.post(
        f"{PROMOTIONS}/promote",
        headers=headers,
        json={"department_id": ict_id, "from_semester": 4, "dry_run": False},
    )
    assert promo.status_code == 200, promo.text
    assert promo.json()["promoted_count"] == 2
    db.refresh(world.student_b.student)
    assert world.student_b.student.current_semester == 5


def test_super_admin_can_promote_final_semester_to_graduated(api, db, world, login, make_student):
    admin_headers = login(world.admin.email)
    cse_id = world.departments["CSE"].id

    passing = make_student("B.TECH-CE", 2022, semester=8)
    detained = make_student("B.TECH-CE", 2022, semester=8)
    detained.is_year_back = True
    detained.year_back_reason = "Backlog in Sem VIII"
    db.flush()

    res = api.post(
        f"{PROMOTIONS}/promote",
        headers=admin_headers,
        json={"department_id": cse_id, "from_semester": 8, "graduate_final_semester": True},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["promoted_count"] == 0
    assert body["graduated_count"] == 1
    assert body["held_year_back_count"] == 1

    db.refresh(passing)
    db.refresh(detained)
    assert passing.status == StudentStatus.GRADUATED
    assert passing.current_semester == 8
    assert detained.status == StudentStatus.ACTIVE
    assert detained.current_semester == 8


def test_hod_cannot_promote_or_flag_another_departments_students(
    api, db, world, login, hod_ict, make_student
):
    headers = login(hod_ict.email)
    cse_id = world.departments["CSE"].id
    cse_student = make_student("B.TECH-CE", 2024, semester=4)

    assert api.get(f"{PROMOTIONS}/summary?department_id={cse_id}", headers=headers).status_code == 403
    assert api.get(
        f"{PROMOTIONS}/candidates?department_id={cse_id}&from_semester=4", headers=headers
    ).status_code == 403
    assert api.post(
        f"{PROMOTIONS}/year-back",
        headers=headers,
        json={"student_ids": [cse_student.id], "is_year_back": True},
    ).status_code == 403
    assert api.post(
        f"{PROMOTIONS}/promote",
        headers=headers,
        json={"department_id": cse_id, "from_semester": 4},
    ).status_code == 403


def test_non_hod_non_super_admin_cannot_promote_or_flag_year_back(api, db, world, login):
    dept_admin = _make_dept_admin(db, world)
    for account in (world.student_a, world.summer_ict, world.plain):
        headers = login(account.email)
        assert api.get(f"{PROMOTIONS}/summary", headers=headers).status_code == 403
        assert api.post(
            f"{PROMOTIONS}/year-back",
            headers=headers,
            json={"student_ids": [world.student_a.student.id], "is_year_back": True},
        ).status_code == 403
        assert api.post(
            f"{PROMOTIONS}/promote",
            headers=headers,
            json={"from_semester": 4},
        ).status_code == 403

    da_headers = login(dept_admin.email)
    assert api.get(f"{PROMOTIONS}/summary", headers=da_headers).status_code == 403
    assert api.post(
        f"{PROMOTIONS}/promote",
        headers=da_headers,
        json={"from_semester": 4},
    ).status_code == 403


def test_inactive_students_are_skipped_and_stray_hold_ids_rejected(
    api, db, world, login, hod_ict, make_student
):
    headers = login(hod_ict.email)
    ict_id = world.departments["ICT"].id

    world.student_b.student.status = StudentStatus.ON_LEAVE
    other_sem = make_student("B.TECH-ICT", 2025, semester=2)
    db.flush()

    bad = api.post(
        f"{PROMOTIONS}/promote",
        headers=headers,
        json={
            "department_id": ict_id,
            "from_semester": 4,
            "hold_student_ids": [other_sem.id],
        },
    )
    assert bad.status_code == 409

    res = api.post(
        f"{PROMOTIONS}/promote",
        headers=headers,
        json={"department_id": ict_id, "from_semester": 4},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["promoted_count"] == 1
    assert body["skipped_inactive_count"] == 1

    db.refresh(world.student_a.student)
    db.refresh(world.student_b.student)
    assert world.student_a.student.current_semester == 5
    assert world.student_b.student.current_semester == 4
