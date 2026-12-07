"""The ICT faculty roster is PDEU's published list, and real people are handled
as real people.

* Every entry comes from the source file, which records where it was taken from.
* Nothing PDEU does not publish is invented — no cabin, no phone.
* A real faculty member signs in at their PDEU first.last address (project
  owner's decision, 7 Dec 2026; the portal sends no email).
* A real person holds a role only when it is recorded as confirmed
  (`CONFIRMED_REAL_ROLES`).
"""
from __future__ import annotations

from app.seed import data as D


def test_the_roster_is_the_published_ict_list_with_its_source():
    source = D.ICT_FACULTY_SOURCE["source"]
    assert source["url"] == "https://pdeu.ac.in/faculties-and-staff"
    assert source["retrieved_at"]
    faculty = D.ICT_FACULTY_SOURCE["faculty"]
    assert len(faculty) == len(D.ICT_FACULTY_ROSTER) > 0
    for person in faculty:
        assert person["name"] and person["designation"]
        assert person["official_email"].lower().endswith("@sot.pdpu.ac.in")


def test_nothing_unpublished_is_invented_for_real_faculty():
    for _name, _email, _code, dept, _designation, cabin, _spec, extra in D.ICT_FACULTY_ROSTER:
        assert dept == "ICT"
        assert cabin is None          # PDEU does not publish cabins
        assert extra == []            # no system roles beyond Faculty
    for person in D.ICT_FACULTY_SOURCE["faculty"]:
        assert "phone" not in person and "cabin" not in person


def test_a_real_faculty_login_is_their_first_last_pdeu_address():
    emails = [email for _name, email, *_ in D.ICT_FACULTY_ROSTER]
    assert len(set(emails)) == len(emails)
    for email in emails:
        local, domain = email.split("@")
        assert domain == "sot.pdpu.ac.in" and "." in local and local == local.lower()


def test_a_real_person_holds_only_roles_recorded_as_confirmed():
    real = {code for _n, _e, code, *_ in D.ICT_FACULTY_ROSTER}
    confirmed_hods = {code for code, (role, *_rest) in D.CONFIRMED_REAL_ROLES.items()
                      if role == "HOD"}
    assert real & set(D.HEADS_OF_DEPARTMENT.values()) <= confirmed_hods
    coordinators = {code for code, role, *_ in D.ROLE_ASSIGNMENTS if role == "COORDINATOR"}
    confirmed = {code for code, (role, *_rest) in D.CONFIRMED_REAL_ROLES.items()
                 if role == "COORDINATOR"}
    assert real & coordinators <= confirmed


def test_the_hod_is_in_no_mentor_pool():
    hods = set(D.HEADS_OF_DEPARTMENT.values())
    assert not hods & {code for code, role, *_ in D.ROLE_ASSIGNMENTS if role == "MENTOR"}
