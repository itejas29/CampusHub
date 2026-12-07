"""Who may open a student's internship document, through the real routes (QA Phase E).

An internship document (offer letter, certificate, report) is the student's,
their mentor's and the programme's coordinator's — nobody else's. Other
faculty and other coordinators, even in the same department, are refused: the
"academic staff may read it" rule for ordinary files must never reach an
internship artefact. A signed link works only for the file and the time it
was issued for. Downloads are never cached and never sniffed.
"""
from __future__ import annotations

import time

import pytest

from app.models.enums import DocumentType, FileCategory, InternshipType
from app.models.internships import InternshipDocument, InternshipEnrollment, InternshipProgram
from app.models.system import StoredFile
from app.services.files import sign_file_token

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@pytest.fixture
def document(db, world, local_storage):
    """Student A's CSSI offer letter; the ICT mentor is their mentor."""
    (local_storage / "internships").mkdir()
    (local_storage / "internships" / "offer.pdf").write_bytes(PDF)
    program = InternshipProgram(code="CSSI-DOC", name="CSSI", type=InternshipType.CSSI,
                                department_id=world.departments["ICT"].id, config={})
    db.add(program)
    db.flush()
    enrollment = InternshipEnrollment(program_id=program.id,
                                      student_id=world.student_a.student.id,
                                      mentor_faculty_id=world.mentor_ict.faculty.id)
    stored = StoredFile(filename="offer.pdf", original_name="offer.pdf",
                        content_type="application/pdf", size_bytes=len(PDF),
                        storage_backend="local", storage_key="internships/offer.pdf",
                        category=FileCategory.CERTIFICATE,
                        uploaded_by_user_id=world.student_a.user.id, checksum="x")
    db.add_all([enrollment, stored])
    db.flush()
    db.add(InternshipDocument(enrollment_id=enrollment.id, file_id=stored.id,
                              document_type=DocumentType.OFFER_LETTER,
                              uploaded_by_user_id=world.student_a.user.id))
    db.flush()
    return stored


def _download(api, file_id, headers=None, token=None):
    return api.get(f"/api/v1/files/{file_id}/download", headers=headers or {},
                   params={"token": token} if token else None)


@pytest.mark.parametrize("who", ["student_a", "mentor_ict", "cssi_ict", "admin"])
def test_the_student_their_mentor_and_their_coordinator_can_open_it(
        api, world, login, document, who):
    response = _download(api, document.id, login(getattr(world, who).email))
    assert response.status_code == 200, response.text
    assert response.content == PDF
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in response.headers["cache-control"]


@pytest.mark.parametrize("who", [
    "student_b",     # another student
    "plain",         # another ICT faculty member — academic staff, but not theirs
    "summer_ict",    # coordinates Summer Internship in ICT, not CSSI
    "summer_cse",    # another department
])
def test_everyone_else_is_refused_the_file_and_its_details(api, world, login, document, who):
    headers = login(getattr(world, who).email)
    assert _download(api, document.id, headers).status_code == 403
    assert api.get(f"/api/v1/files/{document.id}", headers=headers).status_code == 403


def test_a_signed_link_is_for_its_own_file_and_its_own_time(api, db, world, login, document):
    """Someone who is not entitled to the file gets nowhere with a link for a
    different file, an expired link, or no sign-in at all."""
    other = StoredFile(filename="x.pdf", original_name="x.pdf", content_type="application/pdf",
                       size_bytes=1, storage_backend="local", storage_key="internships/x.pdf",
                       category=FileCategory.REPORT,
                       uploaded_by_user_id=world.student_b.user.id, checksum="x")
    db.add(other)
    db.flush()
    intruder = login(world.student_b.email)
    for_other_file = sign_file_token(other.id, int(time.time()) + 300)
    expired = sign_file_token(document.id, int(time.time()) - 1)
    assert _download(api, document.id, intruder, token=for_other_file).status_code == 403
    assert _download(api, document.id, intruder, token=expired).status_code == 403
    live = sign_file_token(document.id, int(time.time()) + 300)
    assert _download(api, document.id, token=live).status_code == 401   # never anonymous


def test_no_screen_links_a_protected_file_without_signing_in():
    """A file URL needs the sign-in token, so a screen must open it through
    `openProtectedFile` (`ProtectedFileLink`). A plain `<a href>` sent none: the
    API answered 401, and in production the relative link reached the frontend
    host instead of the API (QA Phase E)."""
    import re
    from pathlib import Path

    src = Path(__file__).resolve().parents[3] / "frontend" / "src"
    assert src.is_dir(), src
    # Whole words: a faculty member's public `profile_url` is not a stored file.
    plain = re.compile(r"href=\{[^}]*(\bfile_url\b|\bcertificate_url\b|/download)")
    offenders = [f"{path.relative_to(src)}:{n}"
                 for path in src.rglob("*.tsx")
                 for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                 if plain.search(line)]
    assert offenders == []


def test_department_head_can_download_student_documents_with_coordinator_appointed(
        api, world, login, document, db):
    from app.services import scope
    scope.set_hod(db, world.departments["ICT"], world.plain.faculty)
    db.flush()
    response = _download(api, document.id, login(world.plain.email))
    assert response.status_code == 200, response.text
    assert response.content == PDF


def test_other_department_head_cannot_download_student_document(api, world, login, document, db):
    from app.models.identity import Department, Faculty
    from app.models.enums import Role
    from app.models.identity import UserRole
    # A separate department's HoD gets no access merely by holding that title.
    world.departments["CSE"].hod_faculty_id = world.plain.faculty.id
    world.plain.faculty.department_id = world.departments["CSE"].id
    db.add(UserRole(user_id=world.plain.user.id, role=Role.HOD))
    db.flush()
    assert _download(api, document.id, login(world.plain.email)).status_code == 403
