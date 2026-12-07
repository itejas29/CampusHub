"""Import a private ICT roster by roll number, preserving student IDs and history."""
from __future__ import annotations

import datetime as dt
import re
import secrets

from sqlalchemy import select, update

from app.core.security import hash_password
from app.models.academics import Program, ProgramDivision
from app.models.enums import AuditAction, Role, StudentStatus
from app.models.identity import Department, Student, User, UserRole
from app.services import audit


def validate(document: dict) -> list[dict]:
    rows = document.get("students")
    if not isinstance(rows, list) or not rows:
        raise ValueError("The roster must contain students.")
    validated, seen = [], set()
    for raw in rows:
        if not isinstance(raw, dict) or not isinstance(raw.get("name", raw.get("full_name")), str):
            raise ValueError("Each row needs a student name.")
        roll = str(raw.get("roll_number", "")).strip().upper()
        name = str(raw.get("name", raw.get("full_name", ""))).strip()
        division = str(raw.get("division", "")).strip()
        group = str(raw.get("group", "")).strip()
        if not re.fullmatch(r"(?:21|22|23)BIT\d{3}D?", roll) or roll in seen:
            raise ValueError("Invalid or duplicate ICT roll number.")
        if not name or len(name) > 150 or any(ord(c) < 32 for c in name):
            raise ValueError("Invalid student name.")
        if raw.get("semester") != 7 or not re.fullmatch(r"Div-[1-4]", division):
            raise ValueError("This importer accepts Semester 7 ICT divisions only.")
        if not re.fullmatch(r"H(?:[1-9]|1[0-2])", group):
            raise ValueError("Invalid teaching group.")
        initial_hash = raw.get("initial_password_hash")
        if initial_hash and not re.fullmatch(r"\$2[aby]\$12\$[./A-Za-z0-9]{53}", initial_hash):
            raise ValueError("Invalid initial password hash.")
        seen.add(roll)
        validated.append({"roll": roll, "name": name, "division": division,
                          "group": group, "year": 2000 + int(roll[:2]),
                          "initial_hash": initial_hash})
    return validated


def apply_roster(db, document: dict, *, retire_missing=False, apply=False) -> dict:
    rows = validate(document)
    department = db.scalar(select(Department).where(Department.code == "ICT"))
    program = db.scalar(select(Program).where(Program.code == "B.TECH-ICT"))
    if not department or not program or program.department_id != department.id:
        raise ValueError("ICT department and programme must already exist.")
    # Validate every identity before staging any mutation.
    existing = {s.roll_number: s for s in db.scalars(select(Student))}
    accounts = {u.email.lower(): u for u in db.scalars(select(User))}
    for row in rows:
        student = existing.get(row["roll"])
        if student and (student.department_id != department.id or student.program_id != program.id):
            raise ValueError("A roll number belongs to another department or programme.")
        email = row["roll"].lower() + "@sot.pdpu.ac.in"
        if not student and email in accounts:
            raise ValueError("A new student's email is already assigned to another account.")
    rolls = {r["roll"] for r in rows}
    missing = [s for s in existing.values() if s.department_id == department.id
               and s.program_id == program.id and s.current_semester == 7
               and s.roll_number not in rolls and s.status == StudentStatus.ACTIVE]
    report = {"source_sha256": document.get("source", {}).get("sha256"),
              "roster_count": len(rows), "matched": sum(r["roll"] in existing for r in rows),
              "created": sum(r["roll"] not in existing for r in rows),
              "retired": len(missing) if retire_missing else 0}
    if not apply:
        return {**report, "dry_run": True}
    divisions = {(d.admission_year, d.name) for d in db.scalars(select(ProgramDivision).where(
        ProgramDivision.program_id == program.id))}
    for row in rows:
        student = existing.get(row["roll"])
        if student is None:
            user = User(full_name=row["name"], email=row["roll"].lower() + "@sot.pdpu.ac.in",
                        hashed_password=row["initial_hash"] or hash_password(secrets.token_urlsafe(48)),
                        must_change_password=True)
            db.add(user)
            db.flush()
            db.add(UserRole(user_id=user.id, role=Role.STUDENT))
            student = Student(user_id=user.id, roll_number=row["roll"],
                              program_id=program.id, department_id=department.id,
                              admission_year=row["year"], current_semester=7, backlog_count=0)
            db.add(student)
        else:
            # Remove identifiable seed-only contact details, never real edited contacts.
            old = student.user.full_name
            if (student.guardian_name == old.split()[-1] + " family contact"
                    and student.enrollment_number == f"PDEU{student.admission_year}{student.roll_number[-3:]}"
                    and student.updated_at == student.created_at
                    and student.user.updated_at == student.user.created_at):
                student.user.phone = None
                student.enrollment_number = None
                student.guardian_name = student.guardian_phone = student.address = None
                student.backlog_count = 0
            student.user.full_name = row["name"]
        student.current_semester = 7
        student.admission_year = row["year"]
        student.division, student.group_code = row["division"], row["group"]
        student.batch = f"{row['year']}-{row['year'] + 4}"
        student.cpi = None
        if (row["year"], row["division"]) not in divisions:
            db.add(ProgramDivision(program_id=program.id, admission_year=row["year"], name=row["division"]))
            divisions.add((row["year"], row["division"]))
    if retire_missing:
        for student in missing:
            student.status = StudentStatus.INACTIVE
            student.user.is_active = False
            student.user.sessions_valid_after = dt.datetime.now(dt.timezone.utc)
    # Academic grades are not part of the portal; internship evaluations are separate.
    from app.models.minors import MinorApplication, MinorCourseResult
    db.execute(update(Student).values(cpi=None))
    db.execute(update(MinorApplication).values(cpi_at_application=None))
    db.execute(update(MinorCourseResult).values(marks=None, grade=None))
    audit.record(db, action=AuditAction.UPDATE, entity_type="student_roster",
                 entity_id=department.id, description="Imported official ICT Semester 7 provisional roster",
                 meta={**report, "student_ids_preserved": True, "academic_grades_removed": True})
    db.flush()
    return {**report, "dry_run": False}
