"""Build CampusHub_Test_Case_Matrix.csv from the final JUnit reports.

    python build_test_case_matrix.py <sqlite_junit.xml> <postgres_junit.xml> <e2e_junit.xml> <out.csv>

Counts come from the reports, never by hand. Every test file must belong to a
module below; an unmapped file stops the build, so nothing drops out silently.
"""
import csv
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict

MODULES = [
    ("Authentication, sessions & accounts",
     "test_security test_account_security test_rbac test_cors test_hardening",
     "SEC-1/3/9; spike & stress load; QA-09/10"),
    ("Authorisation & scope (HoD, acting HoD, coordinators, departments)",
     "test_scope test_hod test_hod_view test_divisions_and_scope test_api_security test_minor_scope "
     "test_hod_acting_coordinator test_acting_hod_with_qa_fixes",
     "SEC-1 230 routes; SEC-2 92 routes; SEC-7; SEC-8"),
    ("Input validation & CSV safety", "test_input_validation", ""),
    ("Uploads, downloads & documents",
     "test_file_security test_documents test_progress test_internship_document_access",
     "QA-24: plain file links fixed; guard on the frontend source"),
    ("Curriculum (data-driven, batch-scoped)",
     "test_curriculum_import test_curriculum_versioning test_curriculum_lifecycle "
     "test_program_curricula test_semester_requirements test_eligibility test_student_visibility", ""),
    ("Electives: rounds, preferences, allocation, sections",
     "test_registration_windows test_registration_rounds_api test_round_allocation test_round_deletion "
     "test_two_stage_rounds test_allocation test_sections test_exports_and_allocations_view",
     "QA-04/05 races (PostgreSQL); browser: 11-elective-choices"),
    ("NPTEL / NCC", "test_nptel_rounds test_nptel_admin_queue",
     "Phase E: verification queue scoped in SQL, flat query count"),
    ("Minor specialisation", "test_minor_ranking test_minor_portal",
     "RACE-6 minor seats; browser: 12-minor-application; QA-26 open"),
    ("Internship engine (CSSI, Summer, projects)",
     "test_internship_engine test_internship_windows test_program_phase test_project_modules "
     "test_coordinator_tools test_registration_stage test_module_audit_fixes test_internship_pagination",
     "QA-16 paging; QA-25 settings race fixed"),
    ("Mentor allocation & mentoring",
     "test_mentor_allocation test_mentor_allocation_lock test_mentor_one_active",
     "QA-03 cap race; QA-15 one active mentor"),
    ("Faculty performance score", "test_faculty_scoring test_real_faculty_roster",
     "QA-17: ~190 -> ~25 ms, identical scores"),
    ("Dashboards, profiles, announcements, calendar, chatbot",
     "test_student_dashboard test_student_profile test_announcement_audience test_chatbot "
     "test_chatbot_answers test_calendar", "browser: 10-dashboard-audit, 9-mobile-chatbot"),
    ("Notifications", "test_notifications_ownership", "Phase E: ownership, 4/4 fail without filters"),
    ("Audit logging", "test_audit_coverage", "QA-14: each of 5 routes fails without its audit call"),
    ("Empty states & error handling", "test_empty_states", "63 GET routes x 5 accounts"),
    ("Cross-module journeys", "test_e2e_scenarios test_academic_tracks_e2e", "QA-23 waitlist"),
    ("Performance regressions (query counts)", "test_query_counts", "QA-06/07/08"),
    ("Availability: overload, rate limits, request size", "test_overload test_rate_limits",
     "QA-18; Phase F spike runs; Phase G limits"),
    ("Production configuration", "test_docs_hidden_in_production test_production_config_check",
     "QA-13; check_production_config"),
    ("Schema & migrations (PostgreSQL)", "test_schema_matches_models",
     "QA-21; CI: upgrade from empty, down/up, alembic check"),
    ("Concurrency (PostgreSQL only)", "test_pg_concurrency test_pg_concurrency_rounds",
     "QA-01/02/03/04/05/25; each fails with its lock removed"),
]


def counts(path):
    per = defaultdict(lambda: [0, 0, 0])       # passed, failed, skipped
    for case in ET.parse(path).getroot().iter("testcase"):
        cls = case.get("classname", "")
        m = re.search(r"(test_[a-z0-9_]+)", cls)
        name = m.group(1) if m else cls
        if case.find("failure") is not None or case.find("error") is not None:
            per[name][1] += 1
        elif case.find("skipped") is not None:
            per[name][2] += 1
        else:
            per[name][0] += 1
    return per


def main(sqlite_xml, pg_xml, e2e_xml, out):
    sqlite, pg = counts(sqlite_xml), counts(pg_xml)
    mapped = {f for _, files, _ in MODULES for f in files.split()}
    unmapped = (set(sqlite) | set(pg)) - mapped
    if unmapped:
        sys.exit(f"unmapped test files: {sorted(unmapped)}")
    rows = [["module", "test_files", "sqlite_passed", "sqlite_failed", "sqlite_skipped",
             "postgresql_passed", "postgresql_failed", "postgresql_skipped",
             "additional_qa_evidence", "status"]]
    for module, files, evidence in MODULES:
        s = [sum(sqlite[f][i] for f in files.split()) for i in range(3)]
        p = [sum(pg[f][i] for f in files.split()) for i in range(3)]
        status = "PASS" if s[1] == p[1] == 0 and (s[0] or p[0]) else "FAIL"
        rows.append([module, files, *s, *p, evidence, status])
    e2e = ET.parse(e2e_xml).getroot()
    total, fails = int(e2e.get("tests", 0)), int(e2e.get("failures", 0)) + int(e2e.get("errors", 0))
    skipped = int(e2e.get("skipped", 0))
    rows.append(["Browser workflows (Playwright, 12 specs)", "frontend/e2e/*.spec.ts",
                 total - fails - skipped, fails, skipped, "", "", "",
                 "own seeded SQLite API; not run against PostgreSQL",
                 "PASS" if not fails else "FAIL"])
    with open(out, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh, lineterminator="\n").writerows(rows)
    print(f"{len(rows) - 1} modules; sqlite {sum(v[0] for v in sqlite.values())} passed, "
          f"postgres {sum(v[0] for v in pg.values())} passed, e2e {total - fails - skipped} passed")


if __name__ == "__main__":
    main(*sys.argv[1:5])
