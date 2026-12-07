"""Apply a private roster; never run the full seeder against a populated database.

python -m ops.import_student_roster --s3-key migration/private-roster.json [--apply --retire-missing]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import secrets
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?")
    parser.add_argument("--s3-key")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--retire-missing", action="store_true")
    args = parser.parse_args()
    os.environ.setdefault("SECRET_KEY", secrets.token_hex(32))
    if args.s3_key:
        if not args.s3_key.startswith("migration/"):
            raise ValueError("Import sources must be in the private migration prefix.")
        import boto3
        s3 = boto3.client("s3", region_name=os.environ["AWS_REGION"])
        response = s3.get_object(Bucket=os.environ["ARTIFACT_BUCKET"], Key=args.s3_key)
        with response["Body"] as body:
            payload = body.read(2_000_001)
        if len(payload) > 2_000_000:
            raise ValueError("Roster exceeds the import size limit.")
    elif args.path:
        payload = Path(args.path).read_bytes()
    else:
        parser.error("Supply a local path or --s3-key.")
    expected = os.environ.get("CAMPUSHUB_ROSTER_SHA256")
    if expected and hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError("Roster checksum does not match.")
    document = json.loads(payload)
    from sqlalchemy import select
    from app.db.session import SessionLocal
    from app.models.identity import Student
    from app.services.student_roster import apply_roster

    with SessionLocal() as db:
        # Validate identities before backing up or changing anything.
        preview = apply_roster(db, document, retire_missing=args.retire_missing)
        if args.apply:
            backup_url = os.environ.get("CAMPUSHUB_IMPORT_BACKUP_URL")
            backup = {"created_at": dt.datetime.now(dt.timezone.utc).isoformat(), "students": []}
            for student in db.scalars(select(Student)):
                data = {c.name: getattr(student, c.name) for c in Student.__table__.columns}
                data["user"] = {"id": student.user.id, "full_name": student.user.full_name,
                                "phone": student.user.phone, "is_active": student.user.is_active,
                                "sessions_valid_after": student.user.sessions_valid_after}
                backup["students"].append(data)
            from app.models.minors import MinorApplication, MinorCourseResult
            backup["minor_application_cpis"] = [dict(id=a.id, cpi_at_application=a.cpi_at_application)
                for a in db.scalars(select(MinorApplication))]
            backup["minor_course_grades"] = [dict(id=r.id, marks=r.marks, grade=r.grade)
                for r in db.scalars(select(MinorCourseResult))]
            encoded = json.dumps(backup, default=str).encode()
            if args.s3_key:
                if not backup_url:
                    raise ValueError("An encrypted recovery upload URL is required for live imports.")
                import httpx
                response = httpx.put(backup_url, content=encoded, timeout=120)
                if not response.is_success:
                    # Do not expose the presigned URL in an exception or logs.
                    raise RuntimeError(f"Recovery backup upload failed ({response.status_code}).")
            else:
                recovery = Path(args.path).with_suffix(".before-import.json")
                # Do not truncate the original recovery file on a rerun.
                if not recovery.exists():
                    with open(recovery, "x", opener=lambda p, f: os.open(p, f, 0o600)) as out:
                        out.write(encoded.decode())
            report = apply_roster(db, document, retire_missing=args.retire_missing, apply=True)
            db.commit()
            print(json.dumps({**report, "backup_bytes": len(encoded), "backup_sha256": hashlib.sha256(encoded).hexdigest()}), flush=True)
        else:
            print(json.dumps(preview), flush=True)


if __name__ == "__main__":
    main()
