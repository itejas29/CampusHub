"""Confidential faculty → assigned mentor → mentorship coordinator → HoD cases.

Cases record concerns, not findings of guilt. Only the current handler can move
the case; the student record and academic outcomes are never changed here.
"""
from __future__ import annotations

import datetime as dt
from typing import Literal

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select

from app.core.deps import CurrentFaculty, CurrentUser, DbSession
from app.core.errors import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError, ValidationError
from app.models.alumni_conduct import ConcernEvent, StudentConcern
from app.models.enums import AssignedRole, AuditAction, CoordinationDomain, NotificationType, StudentStatus
from app.models.identity import Department, Faculty, FacultyRoleAssignment, Student, User
from app.schemas.fields import block, line
from app.services import achievements, audit, notifications

router = APIRouter(prefix="/concerns", tags=["student concerns"])


class ConcernIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: int = Field(gt=0)
    title: line(200, min_length=5)
    category: Literal["DISCIPLINE", "ATTENDANCE", "ACADEMIC_SUPPORT", "WELLBEING", "OTHER"]
    description: block(5000, min_length=20)
    occurred_on: dt.date


class ActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["FORWARD", "RETURN", "RESOLVE", "DISMISS"]
    note: block(3000, min_length=10)
    expected_version: int = Field(ge=1)
    coordinator_faculty_id: int | None = Field(default=None, gt=0)


def _active(db, faculty_id):
    f = db.get(Faculty, faculty_id) if faculty_id else None
    return f if f and f.is_active and f.user.is_active else None


def _require_faculty(faculty):
    if not faculty.is_active:
        raise PermissionDeniedError("An active faculty account is required.")


def _coordinators(db, department_id):
    assignments = db.scalars(select(FacultyRoleAssignment).where(
        FacultyRoleAssignment.role == AssignedRole.COORDINATOR,
        FacultyRoleAssignment.domain == CoordinationDomain.MENTORSHIP,
        or_(FacultyRoleAssignment.department_id == department_id,
            FacultyRoleAssignment.department_id.is_(None))))
    return sorted({a.faculty_id for a in assignments if a.is_current() and _active(db, a.faculty_id)})


def _handler_id(case):
    return {"MENTOR_REVIEW": case.mentor_faculty_id,
            "COORDINATOR_REVIEW": case.coordinator_faculty_id,
            "HOD_REVIEW": case.hod_faculty_id}.get(case.status)


def _can_read(case, user, faculty):
    # Being HoD, superadmin, teacher or coordinator by itself does not expose
    # cases. A recipient gains access only after an explicit handoff.
    return user.id == case.reporter_user_id or faculty.id in (
        case.mentor_faculty_id, case.coordinator_faculty_id, case.hod_faculty_id)


def _allowed_actions(db, case, faculty):
    if _handler_id(case) != faculty.id:
        return []
    if case.status == "MENTOR_REVIEW":
        return ["FORWARD"]
    if case.status == "COORDINATOR_REVIEW":
        return ["FORWARD", "RETURN"] if faculty.id in _coordinators(db, case.department_id) else []
    dept = db.get(Department, case.department_id)
    if case.status == "HOD_REVIEW" and dept.hod_faculty_id == faculty.id:
        return ["RESOLVE", "DISMISS", "RETURN"]
    return []


def _out(db, case, user, faculty, *, detail=False):
    student = db.get(Student, case.student_id)
    staff_participant = faculty.id in (case.mentor_faculty_id, case.coordinator_faculty_id, case.hod_faculty_id)
    data = {"id": case.id, "student_id": student.id, "student_name": student.user.full_name,
            "roll_number": student.roll_number, "semester": student.current_semester,
            "department": student.department.code, "title": case.title,
            "category": case.category, "occurred_on": case.occurred_on,
            "status": case.status, "version": case.version, "created_at": case.created_at,
            "reporter_name": db.get(User, case.reporter_user_id).full_name,
            "mentor_name": db.get(Faculty, case.mentor_faculty_id).user.full_name,
            "coordinator_name": db.get(Faculty, case.coordinator_faculty_id).user.full_name if case.coordinator_faculty_id else None,
            "hod_name": db.get(Faculty, case.hod_faculty_id).user.full_name if case.hod_faculty_id else None,
            "allowed_actions": _allowed_actions(db, case, faculty)}
    if detail:
        from app.services.student_access import visibility
        data["can_open_student_profile"] = bool(visibility(db, user, student))
        data["description"] = case.description
        events = db.scalars(select(ConcernEvent).where(ConcernEvent.concern_id == case.id).order_by(ConcernEvent.id))
        # A reporting teacher follows status but does not receive confidential
        # review notes unless they are also an assigned case handler.
        data["events"] = [{"id": e.id, "action": e.action, "from_status": e.from_status,
                           "to_status": e.to_status, "note": e.note if staff_participant or e.action == "RAISED" else None,
                           "actor": db.get(User, e.actor_user_id).full_name,
                           "created_at": e.created_at} for e in events]
        data["coordinators"] = ([{"id": fid, "name": db.get(Faculty, fid).user.full_name}
                                  for fid in _coordinators(db, case.department_id)]
                                 if case.status == "MENTOR_REVIEW" and faculty.id == case.mentor_faculty_id else [])
    return data


def _notify(db, case, faculty):
    notifications.notify(db, user_id=faculty.user_id, type=NotificationType.SYSTEM,
                         title="A confidential student concern needs your review",
                         message="Open the case to read the report and its review history.",
                         link=f"/concerns/{case.id}")


def _event(db, case, user, action, previous, note):
    db.add(ConcernEvent(concern_id=case.id, actor_user_id=user.id, action=action,
                        from_status=previous, to_status=case.status, note=note))
    # Generic audit records deliberately omit student identity and allegations.
    audit.record(db, actor=user, action=AuditAction.STATUS_CHANGE, entity_type="student_concern",
                 entity_id=case.id, description="Student concern workflow updated",
                 meta={"action": action, "from": previous, "to": case.status})


@router.get("/students")
def student_search(db: DbSession, user: CurrentUser, faculty: CurrentFaculty, response: Response,
                   q: str = Query(min_length=2, max_length=100)):
    _require_faculty(faculty)
    response.headers["Cache-Control"] = "no-store"
    term = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    rows = db.scalars(select(Student).join(User, User.id == Student.user_id).where(
        Student.status == StudentStatus.ACTIVE, User.is_active.is_(True),
        or_(User.full_name.ilike(term, escape="\\"), Student.roll_number.ilike(term, escape="\\")))
        .order_by(Student.roll_number).limit(20))
    return [{"id": s.id, "name": s.user.full_name, "roll_number": s.roll_number,
             "department": s.department.code, "semester": s.current_semester,
             "mentor_name": m.user.full_name if (m := achievements.mentor_of(db, s.id)) else None} for s in rows]


@router.post("", status_code=201)
def create(payload: ConcernIn, db: DbSession, user: CurrentUser, faculty: CurrentFaculty, response: Response):
    _require_faculty(faculty)
    response.headers["Cache-Control"] = "no-store"
    student = db.get(Student, payload.student_id)
    if not student or student.status != StudentStatus.ACTIVE or not student.user.is_active:
        raise ValidationError("Choose an active student.")
    if payload.occurred_on > dt.date.today():
        raise ValidationError("The incident date cannot be in the future.")
    mentor = achievements.mentor_of(db, student.id)
    if not mentor or not _active(db, mentor.id):
        raise BusinessRuleError("This student has no active mentor. Ask the department to assign a mentor before raising the concern.")
    case = StudentConcern(**payload.model_dump(), department_id=student.department_id,
                          reporter_user_id=user.id, mentor_faculty_id=mentor.id)
    db.add(case)
    db.flush()
    _event(db, case, user, "RAISED", None, payload.description)
    _notify(db, case, mentor)
    db.commit()
    return _out(db, case, user, faculty, detail=True)


@router.get("")
def inbox(db: DbSession, user: CurrentUser, faculty: CurrentFaculty, response: Response,
          page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=50)):
    _require_faculty(faculty)
    response.headers["Cache-Control"] = "no-store"
    stmt = select(StudentConcern).where(or_(StudentConcern.reporter_user_id == user.id,
        StudentConcern.mentor_faculty_id == faculty.id, StudentConcern.coordinator_faculty_id == faculty.id,
        StudentConcern.hod_faculty_id == faculty.id))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(StudentConcern.created_at.desc(), StudentConcern.id.desc())
                      .offset((page - 1) * page_size).limit(page_size))
    return {"items": [_out(db, c, user, faculty) for c in rows], "total": total, "page": page, "page_size": page_size}


def _get(db, case_id, user, faculty, *, lock=False):
    _require_faculty(faculty)
    stmt = select(StudentConcern).where(StudentConcern.id == case_id)
    if lock:
        stmt = stmt.with_for_update()
    case = db.scalar(stmt)
    if case is None or not _can_read(case, user, faculty):
        raise NotFoundError("Student concern not found.")
    return case


@router.get("/{case_id}")
def detail(case_id: int, db: DbSession, user: CurrentUser, faculty: CurrentFaculty, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return _out(db, _get(db, case_id, user, faculty), user, faculty, detail=True)


@router.post("/{case_id}/actions")
def act(case_id: int, payload: ActionIn, db: DbSession, user: CurrentUser, faculty: CurrentFaculty, response: Response):
    response.headers["Cache-Control"] = "no-store"
    case = _get(db, case_id, user, faculty, lock=True)
    if payload.expected_version != case.version:
        raise ConflictError("This case changed. Reload it before taking an action.")
    if payload.action not in _allowed_actions(db, case, faculty):
        raise PermissionDeniedError("Only the current handler can take this action at this stage.")
    previous = case.status
    target = None
    if payload.action == "FORWARD" and previous == "MENTOR_REVIEW":
        if payload.coordinator_faculty_id not in _coordinators(db, case.department_id):
            raise ValidationError("Choose a current Mentor–Mentee coordinator for this student's department.")
        case.coordinator_faculty_id = payload.coordinator_faculty_id
        case.status = "COORDINATOR_REVIEW"
        target = _active(db, case.coordinator_faculty_id)
    elif payload.action == "FORWARD":
        dept = db.get(Department, case.department_id)
        target = _active(db, dept.hod_faculty_id)
        if target is None:
            raise BusinessRuleError("The department has no active HoD. Ask the registrar to appoint one.")
        case.hod_faculty_id = target.id
        case.status = "HOD_REVIEW"
    elif payload.action == "RETURN":
        next_status = "MENTOR_REVIEW" if previous == "COORDINATOR_REVIEW" else "COORDINATOR_REVIEW"
        target = _active(db, case.mentor_faculty_id if next_status == "MENTOR_REVIEW" else case.coordinator_faculty_id)
        if target is None:
            raise BusinessRuleError("The previous handler is inactive. Ask the department to restore case routing.")
        case.status = next_status
    else:
        case.status = "RESOLVED" if payload.action == "RESOLVE" else "DISMISSED"
    case.version += 1
    _event(db, case, user, payload.action, previous, payload.note)
    if target:
        _notify(db, case, target)
    db.commit()
    return _out(db, case, user, faculty, detail=True)
