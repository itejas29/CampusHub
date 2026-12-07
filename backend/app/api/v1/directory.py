"""The Coordinator Directory — who coordinates what, across every department.

Read-only. Any faculty member (which includes HoDs, coordinators and department
offices) and the registrar can see every current coordinator and Head of
Department in the institution, whatever their own department or module.
Students cannot. Appointing and removing stays on the role board
(`api/v1/roles.py`), which this module never touches.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.v1.roles import DOMAIN_LABELS
from app.core.deps import CurrentUser, DbSession
from app.core.errors import PermissionDeniedError
from app.models.enums import AssignedRole, Role
from app.models.identity import (
    Department, DepartmentPortfolio, Faculty, FacultyRoleAssignment, PortfolioMember,
)

router = APIRouter(prefix="/directory", tags=["directory"])


class DirectoryEntry(BaseModel):
    #: MODULE (a module coordinator on the role board), HOD, PORTFOLIO or LAB
    #: (the department's portfolio list — informational, grants nothing).
    kind: str
    faculty_id: int | None = None
    name: str
    employee_code: str | None = None
    designation: str | None = None
    faculty_department_code: str | None = None
    faculty_department_name: str | None = None
    responsibility: str            # e.g. "NPTEL / MOOC", "Head of Department"
    responsibility_code: str       # the CoordinationDomain, or "HOD"
    scope_department_code: str | None = None   # None = institution-wide
    scope_department_name: str | None = None
    email: str | None = None
    phone: str | None = None
    cabin: str | None = None
    since: dt.datetime | None = None
    remarks: str | None = None


def _contact(faculty: Faculty) -> dict:
    return {"email": faculty.public_email or faculty.user.email,
            "phone": faculty.public_phone, "cabin": faculty.cabin}


def _person(faculty: Faculty) -> dict:
    return {"faculty_id": faculty.id, "name": faculty.user.full_name,
            "employee_code": faculty.employee_code, "designation": faculty.designation,
            "faculty_department_code": faculty.department.code if faculty.department else None,
            "faculty_department_name": faculty.department.name if faculty.department else None,
            **_contact(faculty)}


@router.get("/coordinators", response_model=list[DirectoryEntry])
def coordinators(db: DbSession, user: CurrentUser) -> list[DirectoryEntry]:
    is_faculty = db.scalar(select(Faculty.id).where(Faculty.user_id == user.id)) is not None
    if not (is_faculty or user.has_role(Role.SUPER_ADMIN)):
        raise PermissionDeniedError("The coordinator directory is for faculty.")

    entries: list[DirectoryEntry] = []
    faculty_load = (selectinload(FacultyRoleAssignment.faculty).selectinload(Faculty.user),
                    selectinload(FacultyRoleAssignment.faculty).selectinload(Faculty.department),
                    selectinload(FacultyRoleAssignment.department))
    for a in db.scalars(select(FacultyRoleAssignment).options(*faculty_load).where(
            FacultyRoleAssignment.role == AssignedRole.COORDINATOR,
            FacultyRoleAssignment.is_active.is_(True))):
        if not a.is_current() or a.faculty is None or not a.faculty.is_active:
            continue
        entries.append(DirectoryEntry(
            kind="MODULE", **_person(a.faculty), responsibility=DOMAIN_LABELS[a.domain],
            responsibility_code=a.domain.value,
            scope_department_code=a.department.code if a.department else None,
            scope_department_name=a.department.name if a.department else None,
            since=a.assigned_at))

    for department in db.scalars(select(Department).where(Department.hod_faculty_id.is_not(None))):
        hod = db.scalar(select(Faculty).options(selectinload(Faculty.user),
                                                selectinload(Faculty.department))
                        .where(Faculty.id == department.hod_faculty_id))
        if hod is not None and hod.is_active:
            entries.append(DirectoryEntry(
                kind="HOD", **_person(hod), responsibility="Head of Department",
                responsibility_code="HOD",
                scope_department_code=department.code, scope_department_name=department.name))

    # The department's portfolio list. A name the loader could not match to a
    # faculty record is shown as written, without contact details.
    order = {"HOD": 0, "MODULE": 1, "PORTFOLIO": 2, "LAB": 3}
    portfolios = db.scalars(select(DepartmentPortfolio).options(
        selectinload(DepartmentPortfolio.department),
        selectinload(DepartmentPortfolio.members).selectinload(PortfolioMember.faculty)
        .selectinload(Faculty.user),
        selectinload(DepartmentPortfolio.members).selectinload(PortfolioMember.faculty)
        .selectinload(Faculty.department),
    ).order_by(DepartmentPortfolio.department_id, DepartmentPortfolio.position))
    position = {}
    for p in portfolios:
        position[p.title] = p.position
        for m in p.members:
            person = _person(m.faculty) if m.faculty else {"name": m.name}
            entries.append(DirectoryEntry(
                kind=p.kind, **person, responsibility=p.title,
                responsibility_code=p.kind, remarks=p.remarks,
                scope_department_code=p.department.code if p.department else None,
                scope_department_name=p.department.name if p.department else None))

    entries.sort(key=lambda e: (e.scope_department_code or "", order.get(e.kind, 9),
                                position.get(e.responsibility, 0), e.responsibility, e.name))
    return entries
