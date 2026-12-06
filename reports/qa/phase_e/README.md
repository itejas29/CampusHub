# Phase E — wider regression coverage (in progress)

Started 6 Dec 2026 on `qa/remediation`. The brief: behavioural tests that fail
if the defect returns — not counts or coverage percentages. Each new test
below was run with the protection it guards switched off (restored afterwards,
`git diff` empty) and failed.

## Gap analysis

The ~1,100 existing tests were mapped onto the 15 areas in the brief. Most
are well covered (scope and RBAC, elective rounds and allocation, NPTEL rounds,
HoD rules, minors, internship windows, file security, sessions — password
change already ends other sessions). Gaps found and closed so far:

| Area | Gap | Batch |
|---|---|---|
| Pagination and filtering; department isolation | `GET /mooc/admin/registrations` loaded every department's registrations, then asked per row (≈5 queries a row) | E1 |
| Notifications | no API test at all for whose notifications a route touches | E1 |
| Empty states and error handling | nothing checked that screens survive a portal with no activity | E1 |

## E1 results

| Change / test | What it proves | Control (protection off) |
|---|---|---|
| `api/v1/mooc.py` `all_registrations`: the viewer's departments are asked once per department and filtered in SQL; students, accounts and certificates loaded in batches | — | — |
| `test_nptel_admin_queue.py` (3) | registrar sees all; a department's NPTEL coordinator only theirs; a department office only theirs; a student 403; the status filter still applies; **query count flat** as registrations grow | old code: 27 → **127** queries for 20 more rows (fails); the visibility tests **pass on the old code too** — nobody's access changed |
| `test_notifications_ownership.py` (6) | list and unread count are your own; marking another's read (by id or "all") changes nothing; another's cannot be dismissed, and answers exactly like a missing one; page size bounded | ownership filters removed: 4 of 4 ownership tests fail |
| `test_empty_states.py` (6) | every GET list / dashboard route without a path parameter (**63 routes**) answers below 500 for registrar, student, mentor, coordinator and HoD on a portal with people but no activity | a list route made to crash: fails |

## Still to do in Phase E

* Stale updates: two people changing the same record (round deadlines,
  allocations) — last-writer behaviour made explicit.
* Playwright workflows beyond page loads: a student filling elective choices
  in an open round; NPTEL choice; minor application; HoD appointing a
  coordinator.
* Re-check of upload authorisation / signed-URL expiry tests against the
  brief (16 existing tests in `test_file_security.py`).
