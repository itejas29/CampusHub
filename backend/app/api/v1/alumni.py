"""Alumni edit their own profile; directory responses honour field-level consent."""
from __future__ import annotations

import datetime as dt
from urllib.parse import urlsplit

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import func, or_, select

from app.core.deps import CurrentStudent, CurrentUser, DbSession
from app.core.errors import PermissionDeniedError, ValidationError
from app.models.alumni_conduct import AlumniProfile
from app.models.enums import AuditAction, StudentStatus
from app.models.identity import Student, User
from app.schemas.fields import Phone, block, line, optional
from app.services import audit

router = APIRouter(prefix="/alumni", tags=["alumni"])
CONSENT_VERSION = "2026-12-18-v1"
CONSENT_TEXT = (
    "I choose to list my name, programme, graduation year and career profile in the "
    "CampusHub alumni directory for signed-in campus users, including juniors. "
    "Only the contact channels I select will be shared, so juniors may contact me "
    "for career guidance and networking. Participation is optional. I can change "
    "these choices or withdraw at any time. Withdrawal hides my profile from future "
    "directory requests; it cannot recall information someone already copied."
)


class ProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    graduation_year: int | None = Field(default=None, ge=1950, le=2100)
    personal_email: optional(EmailStr) = None
    phone: optional(Phone) = None
    linkedin_url: optional(line(500)) = None
    organization: optional(line(200)) = None
    job_title: optional(line(150)) = None
    location: optional(line(150)) = None
    tech_stack: optional(line(500)) = None
    interests: optional(line(500)) = None
    bio: optional(block(2000)) = None
    available_for_mentoring: bool = False

    @field_validator("linkedin_url")
    @classmethod
    def linkedin(cls, value):
        if value:
            url = urlsplit(value)
            if (url.scheme != "https" or url.hostname not in ("linkedin.com", "www.linkedin.com")
                    or url.username or url.password or url.port
                    or not url.path.startswith("/in/") or len(url.path) <= 4):
                raise ValueError("Use an https://www.linkedin.com/in/ profile URL.")
        return value


class ConsentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_listed: bool
    share_email: bool = False
    share_phone: bool = False
    share_linkedin: bool = False
    accepted: bool = False
    version: str


def _eligible(student):
    if student.status != StudentStatus.GRADUATED:
        raise PermissionDeniedError("Your alumni profile becomes available after official graduation.")


def _profile(db, student_id):
    return db.scalar(select(AlumniProfile).where(AlumniProfile.student_id == student_id))


PROFILE_FIELDS = tuple(ProfileIn.model_fields)


def _out(student, profile, *, owner=False):
    data = {"student_id": student.id, "name": student.user.full_name,
            "program": student.program.name, "department": student.department.code}
    for field in PROFILE_FIELDS:
        data[field] = getattr(profile, field) if profile else (False if field == "available_for_mentoring" else None)
    # Never fall back to login email or account phone. Even staff directory reads
    # receive exactly the fields alumni chose to share.
    for field, flag in (("personal_email", "share_email"), ("phone", "share_phone"), ("linkedin_url", "share_linkedin")):
        if not owner and (not profile or not profile.is_listed or not getattr(profile, flag)):
            data[field] = None
    if owner:
        data.update({flag: bool(profile and getattr(profile, flag))
                     for flag in ("is_listed", "share_email", "share_phone", "share_linkedin")})
        data.update(consent_version=CONSENT_VERSION, consent_text=CONSENT_TEXT,
                    consent_updated_at=profile.consent_updated_at if profile else None)
    return data


@router.get("/me")
def mine(db: DbSession, student: CurrentStudent, response: Response):
    response.headers["Cache-Control"] = "no-store"
    _eligible(student)
    return _out(student, _profile(db, student.id), owner=True)


@router.put("/me")
def save_profile(payload: ProfileIn, db: DbSession, user: CurrentUser, student: CurrentStudent, response: Response):
    response.headers["Cache-Control"] = "no-store"
    _eligible(student)
    if payload.graduation_year and payload.graduation_year > dt.date.today().year:
        raise ValidationError("Graduation year cannot be in the future.")
    profile = _profile(db, student.id)
    if profile is None:
        profile = AlumniProfile(student_id=student.id)
        db.add(profile)
    for key, value in payload.model_dump().items():
        setattr(profile, key, value)
    db.flush()
    audit.record(db, actor=user, action=AuditAction.UPDATE, entity_type="alumni_profile",
                 entity_id=profile.id, description="Updated own alumni profile")
    db.commit()
    return _out(student, profile, owner=True)


@router.put("/me/consent")
def consent(payload: ConsentIn, db: DbSession, user: CurrentUser, student: CurrentStudent, response: Response):
    response.headers["Cache-Control"] = "no-store"
    _eligible(student)
    if payload.is_listed and (not payload.accepted or payload.version != CONSENT_VERSION):
        raise ValidationError("Read and accept the current directory consent before sharing.")
    profile = _profile(db, student.id)
    if profile is None:
        if not payload.is_listed:
            return _out(student, None, owner=True)
        raise ValidationError("Save your alumni profile before setting sharing choices.")
    profile.is_listed = payload.is_listed
    for flag in ("share_email", "share_phone", "share_linkedin"):
        setattr(profile, flag, payload.is_listed and getattr(payload, flag))
    profile.consent_version = CONSENT_VERSION
    profile.consent_updated_at = dt.datetime.now(dt.timezone.utc)
    audit.record(db, actor=user, action=AuditAction.UPDATE, entity_type="alumni_consent",
                 entity_id=profile.id, description="Updated alumni directory consent",
                 meta={"version": CONSENT_VERSION, "is_listed": profile.is_listed,
                       **{f: getattr(profile, f) for f in ("share_email", "share_phone", "share_linkedin")}})
    db.commit()
    return _out(student, profile, owner=True)


@router.get("")
def directory(db: DbSession, user: CurrentUser, response: Response,
              q: str = Query(default="", max_length=100),
              graduation_year: int | None = None, mentoring: bool = False,
              page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=50)):
    response.headers["Cache-Control"] = "no-store"
    stmt = (select(AlumniProfile, Student).join(Student, Student.id == AlumniProfile.student_id)
            .join(User, User.id == Student.user_id).where(AlumniProfile.is_listed.is_(True),
            AlumniProfile.consent_version == CONSENT_VERSION,
            Student.status == StudentStatus.GRADUATED, User.is_active.is_(True)))
    if q.strip():
        term = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(or_(*(col.ilike(term, escape="\\") for col in (
            User.full_name, AlumniProfile.organization, AlumniProfile.job_title, AlumniProfile.tech_stack, AlumniProfile.location))))
    if graduation_year:
        stmt = stmt.where(AlumniProfile.graduation_year == graduation_year)
    if mentoring:
        stmt = stmt.where(AlumniProfile.available_for_mentoring.is_(True))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.execute(stmt.order_by(User.full_name, Student.id).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [_out(s, p) for p, s in rows], "total": total, "page": page, "page_size": page_size}
