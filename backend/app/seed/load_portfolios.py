"""Load a department's portfolio list (who holds which responsibility).

    python -m app.seed.load_portfolios            # seed/sources/ict_portfolios_2026.json

Replaces that department's portfolios with the file's. Each name is matched to
the department's faculty record ignoring titles, spaces and dots; the known
spelling differences in the department's sheet are listed in ALIASES. A name
that matches nobody is kept as written (shown without a faculty link) and
reported — never guessed. Informational only: grants no permission.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.enums import AuditAction
from app.models.identity import (
    Department, DepartmentPortfolio, Faculty, PortfolioMember, User,
)
from app.services import audit

SOURCE = Path(__file__).parent / "sources" / "ict_portfolios_2026.json"

#: The sheet's spelling → the faculty roster's (both normalised). Checked
#: against PDEU's published ICT list; "bksingh" is an inference and reported.
ALIASES = {
    "deepaksharma": "deepakkumarsharma",
    "prashantdwivedi": "prashantdwivedy",
    "santoshstapathy": "santoshsatapathy",
    "maheshkumarumar": "maheshkumar",
    "bksingh": "bablukumarsingh",
}
INFERRED = {"bksingh"}


def normalise(name: str) -> str:
    name = re.sub(r"^\s*(dr|prof|mr|ms|mrs)\.?\s+", "", name.strip(), flags=re.I)
    return re.sub(r"[^a-z]", "", name.lower())


def load(db: Session, path: Path = SOURCE, *, quiet: bool = False) -> dict:
    doc = json.loads(path.read_text(encoding="utf-8"))
    department = db.scalar(select(Department).where(Department.code == doc["department"]))
    if department is None:
        raise SystemExit(f"Department {doc['department']} not found.")
    roster: dict[str, Faculty] = {}
    for faculty, full_name in db.execute(
            select(Faculty, User.full_name).join(User, User.id == Faculty.user_id)
            .where(Faculty.department_id == department.id)):
        key = normalise(full_name)
        # A real record wins over a demo persona of the same name.
        if key not in roster or roster[key].is_demo:
            roster[key] = faculty

    db.execute(delete(DepartmentPortfolio).where(DepartmentPortfolio.department_id == department.id))
    unresolved, inferred, linked = set(), set(), 0
    for position, item in enumerate(doc["portfolios"], 1):
        portfolio = DepartmentPortfolio(
            department_id=department.id, title=item["title"], kind=item.get("kind", "PORTFOLIO"),
            position=position, remarks=item.get("remarks"))
        db.add(portfolio)
        db.flush()
        for order, name in enumerate(item["members"], 1):
            key = normalise(name)
            faculty = roster.get(ALIASES.get(key, key))
            if faculty is None:
                unresolved.add(name)
            else:
                linked += 1
                if key in INFERRED:
                    inferred.add(name)
            db.add(PortfolioMember(portfolio_id=portfolio.id, faculty_id=faculty.id if faculty else None,
                                   name=name, position=order))
    audit.record(db, action=AuditAction.UPDATE, entity_type="department_portfolio",
                 entity_id=department.id,
                 description=f"{department.code}: {len(doc['portfolios'])} portfolios loaded from "
                             f"{doc.get('source', {}).get('file', path.name)}",
                 meta={"linked": linked, "unresolved": sorted(unresolved), "inferred": sorted(inferred)})
    db.flush()
    report = {"portfolios": len(doc["portfolios"]), "linked": linked,
              "unresolved": sorted(unresolved), "inferred": sorted(inferred)}
    if not quiet:
        print(f"{department.code}: {report['portfolios']} portfolios, {linked} members linked to faculty")
        for name in report["inferred"]:
            print(f"  INFERRED (please confirm): {name}")
        for name in report["unresolved"]:
            print(f"  NOT MATCHED (shown by name only): {name}")
    return report


def main() -> int:
    from app.db.session import SessionLocal

    path = Path(sys.argv[1]) if len(sys.argv) > 1 else SOURCE
    with SessionLocal() as db:
        load(db, path)
        db.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
