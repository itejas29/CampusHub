# Phase D — re-verification of QA-01…QA-14 and QA-23

Date: 6 Dec 2026. Branch `qa/remediation`, after master (the dashboard
redesign, calendar fixes and acting-HoD rule) was merged into it.
Environments: the local Docker stack; SQLite in memory and an isolated,
throwaway PostgreSQL 16 database (`qa_tests2`). Nothing deployed was touched.

Every finding now has a permanent automated test. Where a test is new, it
was shown to **fail with the fix switched off** (the fix restored afterwards,
`git diff` empty) — a test that passes either way proves nothing.

## Results

| Run | Result | Evidence |
|---|---|---|
| Re-verification set (below), SQLite | **68 passed**, 6 skipped (PostgreSQL-only) | `reverify_sqlite.log`, `reverify_sqlite_junit.xml` |
| Re-verification set, PostgreSQL 16 | **74 passed** | `reverify_pg.log`, `reverify_pg_junit.xml` |

## Finding by finding

| ID | Finding | Regression test | New in D | Fails without the fix |
|---|---|---|---|---|
| QA-01 | Minor oversubscribed under simultaneous allocations | `test_pg_concurrency.py::…minor_never_takes_more_students…` | — | shown in the QA cycle |
| QA-02 | Event confirmed more than capacity | `test_pg_concurrency.py::…event_never_confirms_more…` | — | shown in the QA cycle |
| QA-03 | Mentor cap exceeded by simultaneous assignments | `test_pg_concurrency_rounds.py::test_a_mentor_never_takes_more_students_than_the_cap` (10 at once, cap 3) | **yes** (was a script) | **yes** — more than 3 accepted |
| QA-04 | Simultaneous preference submissions errored | `test_pg_concurrency_rounds.py::test_simultaneous_preference_lists_leave_exactly_one_of_them` (4 at once × 5 trials) | **yes** (was a script) | **yes** — 3 of 4 got "conflicts with existing data" |
| QA-05 | Seat counters read-modify-write (fixed preventively) | `test_pg_concurrency_rounds.py::test_manual_placements_at_once_keep_the_seat_count_true` (12 at once; uncapped and capped at 5) | **yes** (never tested) | **yes** — 12 placements left the counter at **1**; the 5-seat course took more than 5. A real bug, now proved fixed |
| QA-06 | Mentee list N+1 | `test_query_counts.py` | — | shown in the QA cycle |
| QA-07 | Coordinator portfolio loaded every assignment | `test_query_counts.py` | — | shown in the QA cycle |
| QA-08 | Faculty score loaded accounts per item | `test_query_counts.py`, `test_faculty_scoring.py` | — | shown in the QA cycle (QA-17 in Phase C) |
| QA-09 | Login timing revealed existing emails | `test_account_security.py` | — | shown in the QA cycle |
| QA-10 | Sign-in burst starved the portal (mitigated) | `test_account_security.py::test_a_sign_in_that_cannot_get_a_slot_is_told_to…` | — | capacity of one process remains (QA-18, Phase F) |
| QA-11 | NUL byte answered 500 on PostgreSQL | `test_hardening.py` | — | shown in the QA cycle |
| QA-12 | API sent no security headers | `test_hardening.py` | — | frontend part is QA-19 (Phase C) |
| QA-13 | API docs public in production | `test_docs_hidden_in_production.py` (builds the app fresh per environment) | **yes** (was inspection) | production 404 on `/docs`, `/redoc`, `/openapi.json`; development and staging 200 — the control that the probe sees them |
| QA-14 | Five write routes wrote no audit row | `test_audit_coverage.py` — leave club, cancel event registration, event interest, file upload, NPTEL list copy | **yes** (was a static scan) | **yes**, each of the 5. Two first passed anyway (registering and creating the round write rows of the same kind); they now look for their own row |
| QA-23 | SQLite zone-less times under a lock | `test_e2e_scenarios.py` (the two waitlist tests) | — | shown in the QA cycle |

## Also checked: master's acting-HoD rule against the QA fixes

`test_acting_hod_with_qa_fixes.py` (2): the paged internship list (QA-16)
shows an acting HoD the students of the seat they cover and none while the
seat has a coordinator; covering a seat never lets the HoD be given a mentee
(QA-15).

## How the race tests work

They reuse the suite's own fixtures (`world`, `campus`) on a session whose
commits are real, then switch the app to one session per request, as in
production, and fire the requests together through `httpx` + ASGI. Every table
is emptied afterwards. They run only when `CAMPUSHUB_TEST_DATABASE_URL` points
at PostgreSQL (SQLite serialises every write, so a race cannot happen there) —
CI's PostgreSQL job runs them on every pull request.

## Left for later phases

* QA-10 / QA-18 capacity limits need a staging load test (Phase F, blocked
  until a staging environment exists).
* `GET /mooc/admin/registrations` still loads every department, then filters
  in Python (Phase E).
