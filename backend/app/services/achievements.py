"""Student achievements: added by the student, verified by their mentor.

* The **student** adds an achievement (optionally with a certificate) and may
  change or remove it while it is PENDING. Once reviewed it stays on record.
* Their **mentor** — the faculty member with the student's active
  `MentorAssignment` (one at a time, QA-15) — verifies it or rejects it with a
  reason. A new mentor inherits the pending ones.
* The **HoD** reads their department's, and the **registrar** any; neither
  changes them. Nobody else sees a student's achievements or certificate.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, PermissionDeniedError, ValidationError
from app.models.engagement import Achievement, MentorAssignment
from app.models.enums import AchievementStatus, AuditAction, NotificationType, Role
from app.models.identity import Faculty, Student, User
from app.services import audit, notifications, scope


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def mentor_of(db: Session, student_id: int) -> Faculty | None:
    return db.scalar(select(Faculty).join(
        MentorAssignment, MentorAssignment.faculty_id == Faculty.id).where(
        MentorAssignment.student_id == student_id, MentorAssignment.is_active.is_(True)))


def is_mentor_of(db: Session, user: User, student_id: int) -> bool:
    mentor = mentor_of(db, student_id)
    return mentor is not None and mentor.user_id == user.id


def can_read(db: Session, user: User, achievement: Achievement) -> bool:
    if user.has_role(Role.SUPER_ADMIN):
        return True
    student = db.get(Student, achievement.student_id)
    if student is None:
        return False
    if student.user_id == user.id or is_mentor_of(db, user, student.id):
        return True
    headed = scope.hod_department(db, user)
    return headed is not None and headed.id == student.department_id


def assert_own_pending(db: Session, user: User, achievement: Achievement) -> None:
    student = db.get(Student, achievement.student_id)
    if student is None or student.user_id != user.id:
        raise PermissionDeniedError("This achievement is not yours.")
    if achievement.status != AchievementStatus.PENDING:
        raise BusinessRuleError("Your mentor has already reviewed this achievement; "
                                "it can no longer be changed.")


def notify_mentor(db: Session, achievement: Achievement, student: Student) -> None:
    mentor = mentor_of(db, student.id)
    if mentor is not None:
        notifications.notify(
            db, user_id=mentor.user_id, type=NotificationType.ACHIEVEMENT,
            title=f"{student.user.full_name} added an achievement",
            message=f"“{achievement.title}” is waiting for you to verify.",
            link="/mentorship/achievements")


def review(db: Session, achievement: Achievement, *, user: User, decision: AchievementStatus,
           note: str | None) -> Achievement:
    if not is_mentor_of(db, user, achievement.student_id):
        raise PermissionDeniedError("Only the student's mentor can verify their achievements.")
    if decision not in (AchievementStatus.VERIFIED, AchievementStatus.REJECTED):
        raise ValidationError("Verify or reject the achievement.")
    if decision == AchievementStatus.REJECTED and not (note or "").strip():
        raise ValidationError("Say why the achievement is rejected.")
    previous = achievement.status
    achievement.status = decision
    achievement.reviewed_by_user_id = user.id
    achievement.reviewed_at = utcnow()
    achievement.review_note = (note or "").strip() or None
    student = db.get(Student, achievement.student_id)
    verb = "verified" if decision == AchievementStatus.VERIFIED else "rejected"
    notifications.notify(
        db, user_id=student.user_id, type=NotificationType.ACHIEVEMENT,
        title=f"Your achievement was {verb}",
        message=f"“{achievement.title}”" + (f": {achievement.review_note}"
                                            if achievement.review_note else ""),
        link="/achievements")
    audit.record(db, action=AuditAction.STATUS_CHANGE, entity_type="achievement",
                 entity_id=achievement.id, actor=user,
                 description=f"Achievement {verb}: {achievement.title}",
                 meta={"from": previous.value, "to": decision.value})
    return achievement
