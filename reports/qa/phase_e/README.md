# Phase E — wider regression coverage

6 Dec 2026, branch `qa/remediation`. The brief: behavioural tests that fail if
the defect returns — not counts or coverage percentages. Every new test below
was also run with the protection it guards switched off (restored afterwards,
`git diff` empty) and failed; where a test first passed that way, it was
tightened until it did not.

Phase E found **three new defects** — two fixed, one waiting for the owner's
number:

| ID | Finding | Status |
|---|---|---|
| QA-24 | Five file links (NPTEL certificates ×4, a student's documents) opened with no sign-in: the API answered 401, and in production the relative link reached the frontend host, not the API | **Fixed** |
| QA-25 | Two changes to one internship programme's settings at the same instant — the mentor cap, a confirmation, the mentor allocation — lost one of them | **Fixed** |
| QA-26 | Minor applications: the screen allows 3 preferences, the server accepts 5 | **Open — which number is policy is the department's call** |

## Gap analysis

The ~1,100 existing tests were mapped onto the 15 areas in the brief. Most are
well covered — scope and RBAC, elective rounds and allocation, NPTEL rounds, HoD
rules, minors, internship windows, sessions (a password change already ends
other sessions), signing of file links, and stale pages (a locked round, a
passed deadline, a locked mentor allocation all refuse writes on the server).
The gaps, by batch:

| Batch | Area | Gap |
|---|---|---|
| E1 | Pagination, filtering, department isolation | `GET /mooc/admin/registrations` loaded every department's registrations and asked per row |
| E1 | Notifications | no API test of whose notifications a route touches |
| E1 | Empty states and error handling | nothing checked that screens survive a portal with no activity |
| E2 | Upload authorisation, signed links | the internship-document rules and the download route's headers had no route-level test → found QA-24 |
| E3 | Concurrent submissions, stale updates | nothing raced two changes to one record → found QA-25 |
| E4 | Playwright beyond page loads | no browser test of a student's elective choices or minor application → found QA-26 |

## Results

### E1 — NPTEL queue, notifications, empty states (committed `5876859`)

| Change / test | What it proves | Control |
|---|---|---|
| `mooc.all_registrations`: each department asked once, filtered in SQL; students and certificates in batches | — | — |
| `test_nptel_admin_queue.py` (3) | registrar sees all; a department's NPTEL coordinator and office only theirs; a student 403; status filter applies; **query count flat** | old code 27 → **127** queries for 20 more rows; visibility tests pass on old code too |
| `test_notifications_ownership.py` (6) | list, unread count, mark read (ids / all) and dismiss touch only your own; another's answers like a missing one | ownership filters removed: 4 of 4 fail |
| `test_empty_states.py` (6) | **63** GET list/dashboard routes answer < 500 for 5 kinds of account on an empty portal | a list route made to crash: fails |

### E2 — who may open a student's internship document (QA-24)

`test_internship_document_access.py` (10), through the real routes:

* the student, their mentor, the programme's coordinator and the registrar can
  open it; downloads are `nosniff` and `no-store`;
* another student, another ICT faculty member (academic staff, but not theirs),
  the Summer Internship coordinator of the same department and another
  department are refused both the file and its details;
* a link signed for another file, or expired, is refused; no sign-in is 401;
* **a guard on the frontend source**: no screen may link a stored file with a
  plain `href` — it must open it signed in (`ProtectedFileLink`).

**QA-24, found here.** The download route requires a signed-in caller, but five
screens opened file links with `<a href target="_blank">`, which sends none:

| Reproduction (local stack, a real signed link) | Result |
|---|---|
| plain link, as a new tab sends it | **401** `application/json` |
| same link with the sign-in header | 200, the file |

In production the link is relative, so it reached the Vercel host, which
answers every path with the app shell (`vercel.json` rewrites). Fix: one
component, `ProtectedFileLink`, opens the file the way `openProtectedFile`
already does elsewhere — signed in, authorised on every open; nothing on the
server was loosened. The guard test fails on the old frontend (lists the five
links) and passes now.

### E3 — two changes to one programme at once (QA-25)

The mentor cap, each "requires faculty confirmation" item and the locked mentor
allocation share one JSON column, `internship_programs.config`. Each writer read
it, changed its key and wrote the whole column back.

`test_pg_concurrency_rounds.py::test_two_settings_changed_at_once_both_survive`
(PostgreSQL, 10 trials per pair):

| Pair, at the same instant | Before | After |
|---|---|---|
| set the mentor cap + confirm an item | **cap lost** | both kept |
| confirm two different items | **one confirmation came back** | both kept |

Fix: every writer locks the programme row and re-reads `config` first
(`locked()`, as the other race fixes): `update_program`, `program_setup.confirm`,
and the five mentor-allocation actions. The allocation actions are locked the
same way but not raced in a test. The rest of "stale updates" was already
covered: edits save only the fields sent (`exclude_unset`), and the screens
that change one thing (deadline, cap) send only that field.

### E4 — browser tests of student workflows

Run against the e2e harness's own throwaway API and seed (never the local
demo database), set up on this Windows machine with a repo-root `.venv`.

| Spec | Workflow | Checked on the server |
|---|---|---|
| `11-elective-choices.spec.ts` | Semester IV student clears their Open Elective 1 list, is stopped below the round's minimum (button disabled, message shown), ranks four courses, submits | the held order is exactly the four, ranked; a reload shows it; **a too-short list sent directly is refused** and changes nothing |
| `12-minor-application.spec.ts` | Semester III student withdraws, finds their own department's minor not selectable, applies to two minors in order | the held order is exactly the two; **an own-department minor sent directly is refused** |

Both specs pass twice in a row on the same database (they leave state another
run can start from), and on a fresh seed.

**Two timing races in the specs, fixed.** The first full run had 24 of 26: my
minor spec checked for the Withdraw button before the page's data had loaded
(`isVisible()` does not wait), and the existing
`7-coordinator-tools.spec.ts` › "a student forms a team" clicked the *last*
"Open workflow" link straight after enrolling — until the list redraws, that is
the Summer Internship's. Both passed alone (the team spec also on master,
checked in a separate checkout), so neither was a product defect. Both now
wait for the right element: the minor spec for the page's data, the team spec
for the Minor Project card's own link — stricter, not looser.

**Windows.** The harness ran its frontend as `./node_modules/.bin/vite`, which
Windows' shell cannot start; `playwright.config.ts` now runs it through `node`
(same on macOS and Linux). On Windows set `CAMPUSHUB_PYTHON` to
`.venv/Scripts/python.exe` and `E2E_WORK_DIR` to a Windows path.

**QA-26, found here.** The minor screen limits a student to three preferences
(`MinorsPage`), the API to five (`MinorApplyRequest.preferences`,
`max_length=5`). Not changed: the right number is the department's.

## Evidence

| Run | Result | Evidence |
|---|---|---|
| Full browser suite (12 specs), fresh seed | **26 passed** in 4.6 min | `e2e_full.log`, `e2e_junit.xml` |
| Full backend suite, SQLite | **1,138 tests, 0 failures** (12 PostgreSQL-only skipped) | `backend_sqlite.log`, `backend_sqlite_junit.xml` |
| Full backend suite, PostgreSQL 16 | **1,138 tests, 0 failures** | `backend_pg.log`, `backend_pg_junit.xml` |

## Test isolation: stored files

The first full run had 4 failures, all in the new document-access test, all
"File not found in storage". `app.storage.get_storage()` is cached
(`@lru_cache`), so a test that changed `LOCAL_STORAGE_DIR` kept the backend of
whichever test first touched storage. Worse, tests that upload without asking
wrote into the real `./uploads` of the machine running the suite — in a
developer's container, its uploads volume (about ten small test PDFs from
today's runs are there; nothing in the database refers to them, and they were
left in place). `conftest.local_storage` is now **autouse**: every test gets
its own folder and a cleared cache. Re-run: 0 failures, and **0 files written
to the real uploads folder**. Not a product defect — production never changes
the folder at runtime.
