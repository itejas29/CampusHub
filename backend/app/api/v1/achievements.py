"""Student achievements — the student adds, the mentor verifies, the HoD reads.

Rules live in `services/achievements.py`.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.deps import CurrentStudent, CurrentUser, DbSession
from app.core.errors import NotFoundError, PermissionDeniedError, ValidationError
from app.models.engagement import Achievement, MentorAssignment
from app.models.enums import AchievementCategory, AchievementStatus, AuditAction, Role
from app.models.identity import Department, Faculty, Student
from app.models.system import StoredFile
from app.schemas.common import Message
from app.schemas.fields import block, line, optional
from app.services import achievements as rules
from app.services import audit, scope
from app.services.serializers import file_url

router = APIRouter(prefix="/achievements", tags=["achievements"])


class AchievementIn(BaseModel):
    title: line(200, min_length=3)
    category: AchievementCategory
    achieved_on: dt.date
    description: optional(block(2000)) = None
    file_id: int | None = None


class AchievementReview(BaseModel):
    decision: AchievementStatus
    note: optional(block(1000)) = None


class AchievementOut(BaseModel):
    id: int
    student_id: int
    student_name: str | None = None
    roll_number: str | None = None
    semester: int | None = None
    title: str
    category: AchievementCategory
    achieved_on: dt.date
    description: str | None = None
    file_url: str | None = None
    file_name: str | None = None
    status: AchievementStatus
    reviewed_by: str | None = None
    reviewed_at: dt.datetime | None = None
    review_note: str | None = None
    created_at: dt.datetime | None = None
    mentor_name: str | None = None


def _out(db, a: Achievement, *, mentor_name: str | None = None) -> AchievementOut:
    stored = db.get(StoredFile, a.file_id) if a.file_id else None
    return AchievementOut(
        id=a.id, student_id=a.student_id,
        student_name=a.student.user.full_name if a.student else None,
        roll_number=a.student.roll_number if a.student else None,
        semester=a.student.current_semester if a.student else None,
        title=a.title, category=a.category, achieved_on=a.achieved_on,
        description=a.description, file_url=file_url(db, a.file_id),
        file_name=stored.original_name if stored else None, status=a.status,
        reviewed_by=a.reviewer.full_name if a.reviewer else None,
        reviewed_at=a.reviewed_at, review_note=a.review_note, created_at=a.created_at,
        mentor_name=mentor_name)


def _query():
    return (select(Achievement)
            .options(selectinload(Achievement.student).selectinload(Student.user),
                     selectinload(Achievement.reviewer))
            .order_by(Achievement.created_at.desc(), Achievement.id.desc()))


def _get(db, achievement_id: int) -> Achievement:
    a = db.get(Achievement, achievement_id)
    if a is None:
        raise NotFoundError("Achievement not found.")
    return a


def _check_file(db, file_id: int | None, user) -> None:
    if file_id is None:
        return
    stored = db.get(StoredFile, file_id)
    if stored is None or stored.uploaded_by_user_id != user.id:
        raise ValidationError("Attach a certificate you uploaded yourself.")


# ── the student ───────────────────────────────────────────────────────────
@router.get("/me", response_model=list[AchievementOut])
def my_achievements(db: DbSession, student: CurrentStudent) -> list[AchievementOut]:
    mentor = rules.mentor_of(db, student.id)
    name = mentor.user.full_name if mentor else None
    return [_out(db, a, mentor_name=name)
            for a in db.scalars(_query().where(Achievement.student_id == student.id))]


@router.post("", response_model=AchievementOut, status_code=201)
def add_achievement(payload: AchievementIn, db: DbSession, user: CurrentUser,
                    student: CurrentStudent) -> AchievementOut:
    if payload.achieved_on > dt.date.today():
        raise ValidationError("The date cannot be in the future.")
    _check_file(db, payload.file_id, user)
    a = Achievement(student_id=student.id, **payload.model_dump())
    db.add(a)
    db.flush()
    audit.record(db, action=AuditAction.CREATE, entity_type="achievement", entity_id=a.id,
                 actor=user, description=f"Added achievement: {a.title}")
    rules.notify_mentor(db, a, student)
    db.commit()
    db.refresh(a)
    return _out(db, a)


@router.put("/{achievement_id}", response_model=AchievementOut)
def edit_achievement(achievement_id: int, payload: AchievementIn, db: DbSession,
                     user: CurrentUser) -> AchievementOut:
    a = _get(db, achievement_id)
    rules.assert_own_pending(db, user, a)
    if payload.achieved_on > dt.date.today():
        raise ValidationError("The date cannot be in the future.")
    if payload.file_id != a.file_id:
        _check_file(db, payload.file_id, user)
    for key, value in payload.model_dump().items():
        setattr(a, key, value)
    audit.record(db, action=AuditAction.UPDATE, entity_type="achievement", entity_id=a.id,
                 actor=user, description=f"Edited achievement: {a.title}")
    db.commit()
    db.refresh(a)
    return _out(db, a)


@router.delete("/{achievement_id}", response_model=Message)
def delete_achievement(achievement_id: int, db: DbSession, user: CurrentUser) -> Message:
    a = _get(db, achievement_id)
    rules.assert_own_pending(db, user, a)
    audit.record(db, action=AuditAction.DELETE, entity_type="achievement", entity_id=a.id,
                 actor=user, description=f"Removed achievement: {a.title}")
    db.delete(a)
    db.commit()
    return Message(message="Achievement removed.")


# ── the mentor ────────────────────────────────────────────────────────────
@router.get("/mentees", response_model=list[AchievementOut])
def mentee_achievements(db: DbSession, user: CurrentUser,
                        status: AchievementStatus | None = None) -> list[AchievementOut]:
    faculty = db.scalar(select(Faculty).where(Faculty.user_id == user.id))
    if faculty is None:
        raise PermissionDeniedError("Only faculty mentors see mentees' achievements.")
    mentees = select(MentorAssignment.student_id).where(
        MentorAssignment.faculty_id == faculty.id, MentorAssignment.is_active.is_(True))
    stmt = _query().where(Achievement.student_id.in_(mentees))
    if status:
        stmt = stmt.where(Achievement.status == status)
    return [_out(db, a) for a in db.scalars(stmt)]


@router.post("/{achievement_id}/review", response_model=AchievementOut)
def review_achievement(achievement_id: int, payload: AchievementReview, db: DbSession,
                       user: CurrentUser) -> AchievementOut:
    a = _get(db, achievement_id)
    rules.review(db, a, user=user, decision=payload.decision, note=payload.note)
    db.commit()
    db.refresh(a)
    return _out(db, a)


# ── the HoD (read-only) and the registrar ─────────────────────────────────
@router.get("/department", response_model=list[AchievementOut])
def department_achievements(
    db: DbSession, user: CurrentUser,
    status: AchievementStatus | None = None,
    category: AchievementCategory | None = None,
    semester: int | None = Query(None, ge=1, le=10),
    department_code: str | None = Query(None, max_length=20),
) -> list[AchievementOut]:
    if user.has_role(Role.SUPER_ADMIN):
        department = db.scalar(select(Department).where(
            Department.code == (department_code or "ICT")))
    else:
        department = scope.hod_department(db, user)
    if department is None:
        raise PermissionDeniedError("Only the Head of Department sees the department's "
                                    "achievements.")
    stmt = _query().join(Student, Student.id == Achievement.student_id).where(
        Student.department_id == department.id)
    if status:
        stmt = stmt.where(Achievement.status == status)
    if category:
        stmt = stmt.where(Achievement.category == category)
    if semester:
        stmt = stmt.where(Student.current_semester == semester)
    rows = list(db.scalars(stmt.limit(500)))
    mentors = {}
    return [_out(db, a, mentor_name=mentors.setdefault(
        a.student_id, (lambda m: m.user.full_name if m else None)(
            rules.mentor_of(db, a.student_id)))) for a in rows]
