"""Semester promotion and year-back (detention) rules.

Only a department's Head of Department (for their own department) or the
registrar (Super Admin, for any department) may mark/clear a student's
year-back hold or promote a semester cohort.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.models.academics import Program
from app.models.enums import AuditAction, NotificationType, Role, StudentStatus
from app.models.identity import Department, Student, User
from app.services import audit, notifications, scope


def _roman(num: int) -> str:
    table = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII",
             9: "IX", 10: "X", 11: "XI", 12: "XII"}
    return table.get(num, str(num))


def resolve_authorized_department(
    db: Session, user: User, department_id: int | None, *, require_explicit_for_admin: bool = False
) -> Department:
    """Resolve the department `user` may inspect or promote.

    * ``SUPER_ADMIN`` may act on any active department.
    * ``HOD`` may act on the single department they head, and never another.
    * Everyone else is refused.
    """
    if user.has_role(Role.SUPER_ADMIN):
        if department_id is None:
            if require_explicit_for_admin:
                raise BusinessRuleError("Choose a department first.")
            dept = db.scalar(
                select(Department)
                .where(Department.is_active.is_(True))
                .order_by(Department.code)
            )
            if dept is None:
                raise NotFoundError("No active departments found.")
            return dept
        dept = db.get(Department, department_id)
        if dept is None:
            raise NotFoundError("Department not found.")
        return dept

    if user.has_role(Role.HOD):
        own = scope.hod_department(db, user)
        if own is None:
            raise PermissionDeniedError("Only a Head of Department or Super Admin can manage semester promotion.")
        if department_id is not None and department_id != own.id:
            raise PermissionDeniedError(
                f"You head {own.code}; you cannot manage semester promotion for another department."
            )
        return own

    raise PermissionDeniedError("Only a Head of Department or Super Admin can manage semester promotion.")


def department_options(db: Session, user: User, own: Department) -> list[Department]:
    if user.has_role(Role.SUPER_ADMIN):
        return list(db.scalars(
            select(Department).where(Department.is_active.is_(True)).order_by(Department.code)
        ))
    return [own]


def department_summary(db: Session, department: Department) -> dict:
    """Per-semester headcounts (active, eligible, year-back, inactive) for a department."""
    programs = list(db.scalars(
        select(Program)
        .where(Program.department_id == department.id, Program.is_active.is_(True))
        .order_by(Program.code)
    ))
    max_sem = max((p.total_semesters for p in programs), default=8)

    rows = db.execute(
        select(
            Student.current_semester,
            func.sum(case((Student.status == StudentStatus.ACTIVE, 1), else_=0)).label("active_count"),
            func.sum(
                case(
                    (
                        (Student.status == StudentStatus.ACTIVE) & Student.is_year_back.is_(False),
                        1,
                    ),
                    else_=0,
                )
            ).label("eligible_count"),
            func.sum(
                case(
                    (
                        (Student.status == StudentStatus.ACTIVE) & Student.is_year_back.is_(True),
                        1,
                    ),
                    else_=0,
                )
            ).label("year_back_count"),
            func.sum(case((Student.status != StudentStatus.ACTIVE, 1), else_=0)).label("inactive_count"),
        )
        .where(Student.department_id == department.id)
        .group_by(Student.current_semester)
    ).all()

    by_sem = {
        int(r.current_semester): {
            "active_count": int(r.active_count or 0),
            "eligible_count": int(r.eligible_count or 0),
            "year_back_count": int(r.year_back_count or 0),
            "inactive_count": int(r.inactive_count or 0),
        }
        for r in rows
    }

    semesters = [
        {
            "semester": sem,
            **by_sem.get(
                sem,
                {"active_count": 0, "eligible_count": 0, "year_back_count": 0, "inactive_count": 0},
            ),
        }
        for sem in range(1, max_sem + 1)
    ]

    return {
        "department": department,
        "programs": programs,
        "semesters": semesters,
    }


def _validate_program_in_department(db: Session, program_id: int | None, department_id: int) -> Program | None:
    if program_id is None:
        return None
    program = db.get(Program, program_id)
    if program is None:
        raise NotFoundError("Programme not found.")
    if program.department_id != department_id:
        raise BusinessRuleError("That programme does not belong to the selected department.")
    return program


def list_candidates(
    db: Session,
    department: Department,
    from_semester: int,
    *,
    program_id: int | None = None,
    q: str | None = None,
) -> list[dict]:
    _validate_program_in_department(db, program_id, department.id)
    stmt = (
        select(Student)
        .join(User, User.id == Student.user_id)
        .options(selectinload(Student.user), selectinload(Student.program))
        .where(
            Student.department_id == department.id,
            Student.current_semester == from_semester,
        )
        .order_by(Student.roll_number)
    )
    if program_id is not None:
        stmt = stmt.where(Student.program_id == program_id)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                User.full_name.ilike(pattern),
                Student.roll_number.ilike(pattern),
                User.email.ilike(pattern),
            )
        )

    students = list(db.scalars(stmt))
    out: list[dict] = []
    for s in students:
        total_semesters = s.program.total_semesters if s.program else 8
        is_active = s.status == StudentStatus.ACTIVE
        eligible = is_active and not s.is_year_back
        will_graduate = eligible and s.current_semester >= total_semesters
        target_semester = None if will_graduate else (s.current_semester + 1 if eligible else None)

        if not is_active:
            block_reason = f"Status: {s.status.value.replace('_', ' ').title()}"
        elif s.is_year_back:
            block_reason = s.year_back_reason or "Year back"
        else:
            block_reason = None

        out.append({
            "id": s.id,
            "roll_number": s.roll_number,
            "full_name": s.user.full_name,
            "email": s.user.email,
            "avatar_url": s.user.avatar_url,
            "program_id": s.program_id,
            "program_code": s.program.code if s.program else None,
            "program_name": s.program.name if s.program else None,
            "total_semesters": total_semesters,
            "division": s.division,
            "admission_year": s.admission_year,
            "current_semester": s.current_semester,
            "cpi": float(s.cpi) if s.cpi is not None else None,
            "backlog_count": s.backlog_count,
            "status": s.status,
            "is_year_back": s.is_year_back,
            "year_back_reason": s.year_back_reason,
            "eligible_for_promotion": eligible,
            "will_graduate": will_graduate,
            "target_semester": target_semester,
            "block_reason": block_reason,
        })
    return out


def set_year_back(
    db: Session,
    *,
    actor: User,
    student_ids: list[int],
    is_year_back: bool,
    reason: str | None = None,
) -> list[Student]:
    """Flag or clear year-back status for one or more students within scope."""
    unique_ids = list(dict.fromkeys(student_ids))
    students = list(
        db.scalars(
            select(Student)
            .options(selectinload(Student.user))
            .where(Student.id.in_(unique_ids))
            .with_for_update()
        )
    )
    found_ids = {s.id for s in students}
    missing = [sid for sid in unique_ids if sid not in found_ids]
    if missing:
        raise NotFoundError(f"Student(s) not found: {', '.join(map(str, missing))}.")

    if not actor.has_role(Role.SUPER_ADMIN):
        own = scope.hod_department(db, actor)
        if own is None:
            raise PermissionDeniedError(
                "Only a Head of Department or Super Admin can update year-back status."
            )
        foreign = [s.roll_number for s in students if s.department_id != own.id]
        if foreign:
            raise PermissionDeniedError(
                f"You head {own.code}; you cannot update students in another department "
                f"({', '.join(foreign[:3])})."
            )

    clean_reason = reason.strip() if reason else None
    changed: list[Student] = []
    for s in students:
        if s.status != StudentStatus.ACTIVE and is_year_back:
            raise BusinessRuleError(
                f"{s.roll_number} has status {s.status.value}; only active students can be flagged year back."
            )
        new_reason = clean_reason if is_year_back else None
        if s.is_year_back == is_year_back and s.year_back_reason == new_reason:
            continue
        s.is_year_back = is_year_back
        s.year_back_reason = new_reason
        changed.append(s)

        audit.record(
            db,
            action=AuditAction.STATUS_CHANGE,
            entity_type="student",
            entity_id=s.id,
            actor=actor,
            description=(
                f"Marked {s.roll_number} as year back (Semester {_roman(s.current_semester)})"
                if is_year_back
                else f"Cleared year-back hold for {s.roll_number}"
            ),
            meta={
                "is_year_back": is_year_back,
                "reason": new_reason,
                "current_semester": s.current_semester,
            },
        )
        notifications.notify(
            db,
            user_id=s.user_id,
            type=NotificationType.SYSTEM,
            title="Year-back hold recorded" if is_year_back else "Year-back hold cleared",
            message=(
                f"A year-back hold has been recorded on your academic profile for Semester "
                f"{_roman(s.current_semester)}"
                + (f": {new_reason}." if new_reason else ".")
                if is_year_back
                else f"Your year-back hold for Semester {_roman(s.current_semester)} has been cleared."
            ),
            link="/academics/curriculum",
        )

    return changed


@dataclass(slots=True)
class PromotionOutcome:
    department: Department
    from_semester: int
    to_semester: int | None
    dry_run: bool
    total_in_semester: int
    promoted_count: int
    graduated_count: int
    held_year_back_count: int
    held_manual_count: int
    skipped_inactive_count: int
    promoted_students: list[dict]
    held_students: list[dict]


def promote_semester(
    db: Session,
    *,
    actor: User,
    department: Department,
    from_semester: int,
    program_id: int | None = None,
    hold_student_ids: list[int] | None = None,
    mark_held_as_year_back: bool = False,
    hold_reason: str | None = None,
    graduate_final_semester: bool = True,
    dry_run: bool = False,
) -> PromotionOutcome:
    """Promote all eligible active students in `department` × `from_semester`.

    Students flagged ``is_year_back`` and any IDs in ``hold_student_ids`` stay
    in ``from_semester`` while eligible peers advance to ``from_semester + 1``
    (or transition to ``GRADUATED`` when completing their programme's final
    semester).
    """
    _validate_program_in_department(db, program_id, department.id)

    stmt = (
        select(Student)
        .options(selectinload(Student.user), selectinload(Student.program))
        .where(
            Student.department_id == department.id,
            Student.current_semester == from_semester,
        )
        .order_by(Student.roll_number)
        .with_for_update()
    )
    if program_id is not None:
        stmt = stmt.where(Student.program_id == program_id)

    cohort = list(db.scalars(stmt))
    if not cohort:
        raise BusinessRuleError(
            f"No students found in {department.code} Semester {_roman(from_semester)}."
        )

    hold_set = set(hold_student_ids or [])
    cohort_ids = {s.id for s in cohort}
    stray_holds = sorted(hold_set - cohort_ids)
    if stray_holds:
        raise BusinessRuleError(
            "One or more held student IDs do not belong to the selected department and semester."
        )

    clean_hold_reason = hold_reason.strip() if hold_reason else None
    promoted_count = 0
    graduated_count = 0
    held_year_back_count = 0
    held_manual_count = 0
    skipped_inactive_count = 0
    promoted_students: list[dict] = []
    held_students: list[dict] = []
    advancing_semesters: set[int] = set()

    for student in cohort:
        if student.status != StudentStatus.ACTIVE:
            skipped_inactive_count += 1
            held_students.append({
                "id": student.id,
                "roll_number": student.roll_number,
                "full_name": student.user.full_name,
                "reason": f"Inactive ({student.status.value.replace('_', ' ').lower()})",
                "kind": "inactive",
            })
            continue

        if student.is_year_back:
            held_year_back_count += 1
            held_students.append({
                "id": student.id,
                "roll_number": student.roll_number,
                "full_name": student.user.full_name,
                "reason": student.year_back_reason or "Year back",
                "kind": "year_back",
            })
            continue

        if student.id in hold_set:
            held_manual_count += 1
            reason_label = clean_hold_reason or "Held back in this promotion"
            if mark_held_as_year_back and not dry_run:
                student.is_year_back = True
                student.year_back_reason = clean_hold_reason or "Year back (held during semester promotion)"
                audit.record(
                    db,
                    action=AuditAction.STATUS_CHANGE,
                    entity_type="student",
                    entity_id=student.id,
                    actor=actor,
                    description=f"Marked {student.roll_number} as year back during Semester {_roman(from_semester)} promotion",
                    meta={
                        "is_year_back": True,
                        "reason": student.year_back_reason,
                        "current_semester": from_semester,
                    },
                )
                notifications.notify(
                    db,
                    user_id=student.user_id,
                    type=NotificationType.SYSTEM,
                    title="Year-back hold recorded",
                    message=(
                        f"You were not promoted from Semester {_roman(from_semester)} due to a year-back hold"
                        + (f": {student.year_back_reason}." if student.year_back_reason else ".")
                    ),
                    link="/academics/curriculum",
                )
            held_students.append({
                "id": student.id,
                "roll_number": student.roll_number,
                "full_name": student.user.full_name,
                "reason": reason_label,
                "kind": "year_back" if mark_held_as_year_back else "manual_hold",
            })
            continue

        total_semesters = student.program.total_semesters if student.program else 8
        if student.current_semester >= total_semesters:
            if not graduate_final_semester:
                raise BusinessRuleError(
                    f"{student.roll_number} is already in final Semester {_roman(total_semesters)}. "
                    "Enable graduation for final-semester promotion."
                )
            graduated_count += 1
            if not dry_run:
                student.status = StudentStatus.GRADUATED
                notifications.notify(
                    db,
                    user_id=student.user_id,
                    type=NotificationType.SYSTEM,
                    title=f"Semester {_roman(from_semester)} completed — Graduated",
                    message=(
                        f"You have completed Semester {_roman(from_semester)} and your status "
                        f"has been updated to Graduated. Set up your alumni profile and choose "
                        f"whether to share it with juniors."
                    ),
                    link="/alumni/me",
                )
            promoted_students.append({
                "id": student.id,
                "roll_number": student.roll_number,
                "full_name": student.user.full_name,
                "new_semester": student.current_semester,
                "status": StudentStatus.GRADUATED.value,
            })
        else:
            new_sem = student.current_semester + 1
            promoted_count += 1
            advancing_semesters.add(new_sem)
            if not dry_run:
                student.current_semester = new_sem
                notifications.notify(
                    db,
                    user_id=student.user_id,
                    type=NotificationType.SYSTEM,
                    title=f"Promoted to Semester {_roman(new_sem)}",
                    message=(
                        f"You have been promoted from Semester {_roman(from_semester)} "
                        f"to Semester {_roman(new_sem)}."
                    ),
                    link="/academics/curriculum",
                )
            promoted_students.append({
                "id": student.id,
                "roll_number": student.roll_number,
                "full_name": student.user.full_name,
                "new_semester": new_sem,
                "status": StudentStatus.ACTIVE.value,
            })

    to_semester = next(iter(advancing_semesters)) if len(advancing_semesters) == 1 else None

    if not dry_run:
        audit.record(
            db,
            action=AuditAction.STATUS_CHANGE,
            entity_type="semester_promotion",
            entity_id=department.id,
            actor=actor,
            description=(
                f"Promoted {department.code} Semester {_roman(from_semester)}: "
                f"{promoted_count} promoted, {graduated_count} graduated, "
                f"{held_year_back_count + held_manual_count} held back"
            ),
            meta={
                "department_id": department.id,
                "department_code": department.code,
                "program_id": program_id,
                "from_semester": from_semester,
                "to_semester": to_semester,
                "promoted_count": promoted_count,
                "graduated_count": graduated_count,
                "held_year_back_count": held_year_back_count,
                "held_manual_count": held_manual_count,
                "skipped_inactive_count": skipped_inactive_count,
                "held_student_ids": [h["id"] for h in held_students],
            },
        )

    return PromotionOutcome(
        department=department,
        from_semester=from_semester,
        to_semester=to_semester,
        dry_run=dry_run,
        total_in_semester=len(cohort),
        promoted_count=promoted_count,
        graduated_count=graduated_count,
        held_year_back_count=held_year_back_count,
        held_manual_count=held_manual_count,
        skipped_inactive_count=skipped_inactive_count,
        promoted_students=promoted_students,
        held_students=held_students,
    )
