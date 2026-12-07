"""Apply the supplied faculty portfolios without resetting users or student data.

python -m ops.refresh_faculty --retire-samples
The same operation works on an existing local or AWS database.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import secrets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retire-samples", action="store_true")
    args = parser.parse_args()
    # A database maintenance task never signs application tokens.
    os.environ.setdefault("SECRET_KEY", secrets.token_hex(32))
    from app.db.session import SessionLocal
    with SessionLocal() as db:
        report = refresh(db, retire_samples=args.retire_samples)
        db.commit()
        print(json.dumps(report), flush=True)


def refresh(db, *, retire_samples=False):
    from sqlalchemy import select
    from app.models.identity import Department, Faculty, FacultyRoleAssignment
    from app.seed.load_portfolios import load
    from app.models.enums import AuditAction
    from app.services import audit

    department = db.scalar(select(Department).where(Department.code == "ICT"))
    real = list(db.scalars(select(Faculty).where(
        Faculty.department_id == department.id, Faculty.is_demo.is_(False)))) if department else []
    if not real:
        raise RuntimeError("Real ICT faculty must already exist; no accounts were changed.")
    report = load(db, quiet=True)
    retired = 0
    if retire_samples:
        for faculty in db.scalars(select(Faculty).where(Faculty.is_demo.is_(True))):
            if faculty.is_active:
                retired += 1
            faculty.is_active = False
            faculty.is_mentor = False
            faculty.user.is_active = False
            faculty.user.sessions_valid_after = dt.datetime.now(dt.timezone.utc)
            for assignment in db.scalars(select(FacultyRoleAssignment).where(
                    FacultyRoleAssignment.faculty_id == faculty.id)):
                assignment.is_active = False
    audit.record(db, action=AuditAction.UPDATE, entity_type="faculty_roster",
                 entity_id=department.id,
                 description="Applied owner-supplied ICT portfolios; retired sample faculty accounts",
                 meta={"retired_sample_faculty": retired, "student_records_preserved": True})
    return {"real_ict_faculty": len(real), "retired_sample_faculty": retired,
                      "portfolios": report, "student_records_preserved": True}

if __name__ == "__main__":
    main()
