"""Semester promotion & year-back hold endpoints (HoD + Super Admin)."""
from __future__ import annotations

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.core.deps import CurrentUser, DbSession
from app.models.enums import StudentStatus
from app.schemas.fields import line, optional
from app.services import promotion as svc

router = APIRouter(prefix="/admin/promotions", tags=["admin", "students"])


class DepartmentBrief(BaseModel):
    id: int
    code: str
    name: str


class ProgramBrief(BaseModel):
    id: int
    code: str
    name: str
    total_semesters: int


class SemesterBucketOut(BaseModel):
    semester: int
    active_count: int
    eligible_count: int
    year_back_count: int
    inactive_count: int


class PromotionSummaryOut(BaseModel):
    department: DepartmentBrief
    departments: list[DepartmentBrief]
    programs: list[ProgramBrief]
    semesters: list[SemesterBucketOut]


class PromotionCandidateOut(BaseModel):
    id: int
    roll_number: str
    full_name: str
    email: str
    avatar_url: str | None = None
    program_id: int
    program_code: str | None = None
    program_name: str | None = None
    total_semesters: int
    division: str | None = None
    admission_year: int
    current_semester: int
    cpi: float | None = None
    backlog_count: int
    status: StudentStatus
    is_year_back: bool
    year_back_reason: str | None = None
    eligible_for_promotion: bool
    will_graduate: bool
    target_semester: int | None = None
    block_reason: str | None = None


class PromotionRosterOut(BaseModel):
    department: DepartmentBrief
    from_semester: int
    candidates: list[PromotionCandidateOut]


class YearBackUpdateIn(BaseModel):
    student_ids: list[int] = Field(..., min_length=1, max_length=500)
    is_year_back: bool
    reason: optional(line(250)) = None


class YearBackResultOut(BaseModel):
    updated_count: int
    is_year_back: bool
    student_ids: list[int]


class PromoteSemesterIn(BaseModel):
    department_id: int | None = None
    from_semester: int = Field(..., ge=1, le=12)
    program_id: int | None = None
    hold_student_ids: list[int] = Field(default_factory=list, max_length=500)
    mark_held_as_year_back: bool = False
    hold_reason: optional(line(250)) = None
    graduate_final_semester: bool = True
    dry_run: bool = False


class PromotedStudentBrief(BaseModel):
    id: int
    roll_number: str
    full_name: str
    new_semester: int
    status: str


class HeldStudentBrief(BaseModel):
    id: int
    roll_number: str
    full_name: str
    reason: str
    kind: str


class PromotionResultOut(BaseModel):
    department: DepartmentBrief
    from_semester: int
    to_semester: int | None = None
    dry_run: bool
    total_in_semester: int
    promoted_count: int
    graduated_count: int
    held_year_back_count: int
    held_manual_count: int
    skipped_inactive_count: int
    promoted_students: list[PromotedStudentBrief]
    held_students: list[HeldStudentBrief]


@router.get("/summary", response_model=PromotionSummaryOut)
def get_promotion_summary(
    db: DbSession,
    user: CurrentUser,
    department_id: int | None = None,
) -> PromotionSummaryOut:
    department = svc.resolve_authorized_department(db, user, department_id)
    summary = svc.department_summary(db, department)
    depts = svc.department_options(db, user, department)
    return PromotionSummaryOut(
        department=DepartmentBrief(id=department.id, code=department.code, name=department.name),
        departments=[DepartmentBrief(id=d.id, code=d.code, name=d.name) for d in depts],
        programs=[
            ProgramBrief(id=p.id, code=p.code, name=p.name, total_semesters=p.total_semesters)
            for p in summary["programs"]
        ],
        semesters=[SemesterBucketOut(**s) for s in summary["semesters"]],
    )


@router.get("/candidates", response_model=PromotionRosterOut)
def get_promotion_candidates(
    db: DbSession,
    user: CurrentUser,
    from_semester: int = Query(..., ge=1, le=12),
    department_id: int | None = None,
    program_id: int | None = None,
    q: str | None = None,
) -> PromotionRosterOut:
    department = svc.resolve_authorized_department(db, user, department_id)
    rows = svc.list_candidates(db, department, from_semester, program_id=program_id, q=q)
    return PromotionRosterOut(
        department=DepartmentBrief(id=department.id, code=department.code, name=department.name),
        from_semester=from_semester,
        candidates=[PromotionCandidateOut(**r) for r in rows],
    )


@router.post("/year-back", response_model=YearBackResultOut)
def update_year_back(
    payload: YearBackUpdateIn,
    db: DbSession,
    user: CurrentUser,
) -> YearBackResultOut:
    changed = svc.set_year_back(
        db,
        actor=user,
        student_ids=payload.student_ids,
        is_year_back=payload.is_year_back,
        reason=payload.reason,
    )
    db.commit()
    return YearBackResultOut(
        updated_count=len(changed),
        is_year_back=payload.is_year_back,
        student_ids=[s.id for s in changed],
    )


@router.post("/promote", response_model=PromotionResultOut)
def run_semester_promotion(
    payload: PromoteSemesterIn,
    db: DbSession,
    user: CurrentUser,
) -> PromotionResultOut:
    department = svc.resolve_authorized_department(
        db, user, payload.department_id, require_explicit_for_admin=True
    )
    outcome = svc.promote_semester(
        db,
        actor=user,
        department=department,
        from_semester=payload.from_semester,
        program_id=payload.program_id,
        hold_student_ids=payload.hold_student_ids,
        mark_held_as_year_back=payload.mark_held_as_year_back,
        hold_reason=payload.hold_reason,
        graduate_final_semester=payload.graduate_final_semester,
        dry_run=payload.dry_run,
    )
    if not payload.dry_run:
        db.commit()
    return PromotionResultOut(
        department=DepartmentBrief(
            id=outcome.department.id,
            code=outcome.department.code,
            name=outcome.department.name,
        ),
        from_semester=outcome.from_semester,
        to_semester=outcome.to_semester,
        dry_run=outcome.dry_run,
        total_in_semester=outcome.total_in_semester,
        promoted_count=outcome.promoted_count,
        graduated_count=outcome.graduated_count,
        held_year_back_count=outcome.held_year_back_count,
        held_manual_count=outcome.held_manual_count,
        skipped_inactive_count=outcome.skipped_inactive_count,
        promoted_students=[PromotedStudentBrief(**p) for p in outcome.promoted_students],
        held_students=[HeldStudentBrief(**h) for h in outcome.held_students],
    )
