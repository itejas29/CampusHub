# CampusHub — context for Claude Code

PDEU centralised student portal. FastAPI + React/TypeScript + PostgreSQL.

**Read this before changing anything.** Several rules here look like details and
are actually load-bearing university policy; a "tidy-up" that flattens them
breaks the thing the portal exists to do.

---

## Commands

```bash
make up          # build + start the whole stack (Docker)
make reset-db    # rebuild schema + reseed
make seed        # load demo data
make test        # backend tests            (or: cd backend && pytest -q)
make migrate     # alembic upgrade head
make revision    # autogenerate a migration

cd frontend && npm run dev     # vite dev server
cd frontend && npm run build   # tsc -b && vite build
cd frontend && npm run test:e2e  # browser tests: sign in → allocate → review
                                 # (own seeded SQLite API on :8100, Vite on :5180,
                                 #  installed Chrome; needs the repo-root .venv)
```

Demo password for every seeded account: `Campus@123`.
Accounts are listed in [README.md](README.md#demo-accounts).

### iCloud, and why builds fail here

The project sits in an iCloud-synced `~/Desktop` folder. iCloud **evicts** file
contents to save space, leaving zero-byte "dataless" placeholders. Reading one
triggers a download, and for a directory of thousands of small files that
download times out:

```
[plugin:vite:css] Failed to load PostCSS config:
Error: Loading PostCSS Plugin failed: ETIMEDOUT: connection timed out, read
```

That error is not a PostCSS problem. It means `node_modules` was evicted.

**`frontend/node_modules` is therefore a symlink** to
`~/.campushub-modules/frontend/node_modules`, outside the synced tree, where
iCloud cannot touch it. Run `npm ci` normally — it installs through the symlink.
If the symlink is ever lost, recreate it before installing:

```bash
cd frontend
rm -rf node_modules
mkdir -p ~/.campushub-modules/frontend/node_modules
ln -s ~/.campushub-modules/frontend/node_modules node_modules
npm ci
```

The target **must itself be named `node_modules`.** TypeScript and Node resolve
a package's own imports from its *real* path, walking up looking for a
`node_modules` folder. Point the link at `~/.campushub-modules/frontend` and that
walk finds none until `~/node_modules` — any stray packages in your home folder —
and `tsc` fails with "no exported member" errors from the wrong React types.

`backend/.venv` has the same disease and has not been moved — it is why Python
commands here take minutes. The same treatment fixes it, or recreate the venv
outside the synced tree. Either way: **run long commands in the background
rather than assuming they hung.**

---

## The four ideas the design rests on

### 1. The curriculum is data, not code

A programme's structure lives in `curriculum_components` rows. Never write:

```python
if student.department == "ICT" and student.semester == 4:   # NO
```

Ten B.Tech programmes are modelled and they genuinely differ — Mechanical
distributes Program Electives 1/1/3 where ICT does 1/2/2, CSBS prescribes its
Open Electives by name, Petroleum runs a Rural Internship instead of CSSI. If a
change requires a per-programme branch, the model is wrong, not the programme.

### 2. The admission batch is part of the key

Curriculum versions are scoped to a range of admission years. Two ECE students
in the same lecture hall can be governed by different structures — the 2020-24
scheme has **no NPTEL component at all**.

Resolution goes through `services/curriculum.resolve_curriculum()`, which uses
`Curriculum.governs_batch()`. Never `student.department + semester`.

### 3. One internship engine

CSSI, Rural Internship, Industrial Training and Summer Internship are all rows
in `internship_programs` differing only in configuration — stages, group size,
report cadence, evaluation rubric. They share every route, service and screen.
Adding a variant means inserting a row, never a new code path.

### 4. Policy is pluggable, and unconfirmed policy stays unconfirmed

Allocation strategies implement a documented interface (`services/allocation/`).
Curriculum components whose official source was ambiguous carry
`REQUIRES_FACULTY_CONFIRMATION`, and a curriculum **cannot be published** while
any remain.

---

## Rules that must not be "simplified"

These were verified against official PDEU documents. Changing one silently
changes university policy.

The elective minimum and section size below are **defaults**, not fixed
policy: the department changes them year to year, so a registration round
carries its own (`min_students_to_run`, `section_capacity`), set by the
coordinator and copied onto the round's courses. What stays fixed is *how* they
are applied — per section, combined across divisions.

| Rule | Value | Where |
|---|---|---|
| Open Elective minimum to run | **40** by default; the round's own when set | `services/sections.py` |
| Open Elective section capacity | **75 per section** by default, not course-wide | `services/sections.py` |
| Open Elective 90 / 150 / 151 | `[75,15]` / `[75,75]` / `[75,75,1]` | `test_sections.py` |
| Core Elective minimum | **40 combined across divisions**, never per division | `services/sections.py` |
| Core Elective ceiling | **none** — one combined class however large | `services/sections.py` |
| CSSI window | Sem I hidden · II announced · III active · IV+ concluded — **except** that the coordinator's registration window lets the Sem II cohort register early (below) | `services/internships.py`, `services/internship_windows.py` |
| Summer Internship rubric | 25 + 25 + 25 + 25 = 100 | seeded `EvaluationCriteria` |
| Minor eligibility | CPI ≥ 7.5, 0 backlogs, 75 seats, from Sem III | `MinorProgram` rows |

### CPI belongs to Minor Specialisation and nowhere else

**CPI/CGPA is never an input to elective allocation.** Viability is a headcount
question; capacity is a room question. Academic merit governs Minor eligibility
and ranking only — and that is official policy (Academic Rules, Annexure II),
not an assumption. Tests assert zero CPI references in the elective path.

### Minor: apply in Semester III, then follow it as a programme

How the ICT department runs it, as described to the project team (Annexure II
says only that minors run from Semester III):

- **Applications are made in Semester III** (`minors.application_semesters`,
  default `[eligible_from_semester]`, override `rules["application_semesters"]`).
  A later student who never applied neither sees the minor nor can apply; one
  who applied keeps it, whatever the outcome.
- **A seat turns the page into "My minor"** (`services/minor_portal.py`):
  each semester's courses (`MinorCourse`; semester = `eligible_from_semester +
  semester_offset - 1`), the student's result in each, credits earned, and the
  semester's fee.
- **Each semester's syllabus**: every minor course carries the syllabus the
  offering department publishes — units (title, topics, hours), outcomes,
  references, and the official PDF (`courses.syllabus`, `syllabus_file_id`,
  migration 0016). The coordinator publishes and revises it (dated, audited);
  the student sees this semester's open and the rest a click away. No syllabus
  text is assumed — none is shown until published. A course's published
  syllabus PDF is readable by any signed-in user; every other file keeps its
  own authorisation.
- **Results** (`minor_course_results`) and **payments** (`minor_fee_payments`,
  migration 0015) are recorded by the minor's coordinator only. Marks and
  grade are stored as given — no grading scale is assumed; a PASSED course
  counts its credits. **Fees** are `rules["fees"]`, set by the coordinator;
  no amount is assumed, and none is shown until set.

### Divisions are programme data

Not A/B/C/D. `program_divisions` is keyed on programme × admission batch:
Computer Engineering runs four, ICT three, CSBS one. No divisions configured
means "no division restriction", never a fallback to four.

---

## Who appoints whom, and who runs a round

Scope for now is **the ICT department, end to end**; other departments keep
their data but are not being built out yet. ICT runs on **the 2024-28 scheme
alone** — the old hand-built 2022 scheme was removed. Every ICT batch in the
demo resolves to 2024-28, and the Program Elective courses are the subjects the
handbook lists (`backend/curriculum/ict/2024-28.json`), not invented ones. Three rules came out of that work,
and each is enforced in one place.

### The Head of Department (`services/scope.py`)

- *Which* department someone heads is `departments.hod_faculty_id`.
  `Role.HOD` only carries the permissions. `scope.set_hod` is the single writer
  and keeps the pointer, the role and `is_mentor` in step — never set one alone.
- **Only a department's own HoD appoints into it** (`roles:assign`,
  `scope.assert_can_assign_roles`): the scope granted *and* the person appointed
  must both be theirs. The registrar (super admin) can act anywhere. Internship
  coordinators and Department Admin cannot appoint — `faculty:manage` is for
  faculty *records* only.
- **The HoD holds no scoped role and has no mentees.** Every place that makes
  someone a coordinator, a mentor, a group lead or a student's mentor asks
  `scope.assert_can_hold_scoped_role` / `scope.assert_can_mentor` first. A new
  route that assigns a mentor must ask too.
- **One active faculty mentor per student, in any academic year**
  (`services/mentoring.assign`, confirmed by the project owner 24 Oct 2026,
  QA-15). Assigning a new mentor retires the old assignment, which stays as
  inactive history; a partial unique index (migration 0019) refuses a second
  active row. Never create a `MentorAssignment` outside that service.
- **The HoD reads their department, and runs only the modules nobody
  coordinates** (`scope.oversees`, `scope.acting_seats`). Decided by the project
  owner on 27 Oct 2026: removing the last coordinator used to stop the module.
  Now, while a department has no current Coordinator for a module (an
  institution-wide one counts; a Mentor does not), its HoD acts as that
  coordinator — computed on every `coordinates()` check, **never stored**, so
  appointing anyone ends it. An acting HoD gets exactly what an appointment
  would: the same scope, and for an internship seat the internship
  coordinator's permissions (`scope.acting_permissions`, honoured by
  `require_permission` and `/auth/me`). Read routes may admit any HoD; a write
  route must still ask `coordinates()`, which an HoD satisfies only for an
  empty seat in their own department. The HoD is notified when a seat falls to
  them (`scope.notify_if_seat_falls_to_hod`).

### One elective family, one department

Open Electives and Program Core Electives have separate coordinators. Every
elective admin route — rounds, preferences, allocation, sections — is scoped by
the **slot** (`_assert_manages_component` / `_assert_manages_window` in
`api/v1/electives.py`), not by the coarse `electives:manage` permission. Holding
that permission alone must never open another department's students; being an
appointed coordinator without it must never lock someone out of their own slot.

### A round, not the semester, opens registration early

Choice filling for a Semester N elective starts mid-way through Semester N−1,
so the timetable can be built over the vacation. (This is how the ICT department
described its practice to the project team; it is not from a written rule.)

- The curriculum alone still says "opens in semester N". What lets the earlier
  student in is a registration round the coordinator has opened for *their
  current* semester — `registration.access_for`. **No round, no early access.**
  Do not relax `student_can_access_component`; route through `access_for`.
- A round covers one family and the slots of one semester, and may be aimed at
  Semester N−1 or N only (`registration.validate_round`). A course belongs to one
  round at a time, and a student sees only the courses of the round that covers
  them — so two cohorts can be choosing for the same slot at once. The next
  cohort's courses are next year's offerings (a course is offered once per slot
  per term).
- The coordinator sets and moves the deadline; the server enforces it. A live
  round's deadline cannot be moved into the past — that is Lock, which has its
  own audit entry. Opening, reopening and moving a deadline notify the students.
- The student's sidebar, dashboard and elective list follow the round
  (`registration.early_rounds`), so they are never told to choose without a
  screen to do it on.
- **A round can be deleted until allocation has run** (Draft, Open, Locked —
  `registration.delete_round`, `DELETE /electives/admin/windows/{id}`), by the
  same coordinator who may run it. Its courses go back to no round, the choices
  filled in it are removed, and students who were told it opened are told it
  was withdrawn. From Allocated on — or once a run has committed seats — it is
  refused: students hold seats from it.

### Two-stage rounds: interest, shortlist, final (`services/two_stage.py`)

How the ICT department chooses its Semester VII electives (its written
*Guidelines and Procedure for Elective Course Offering*). A round's
`selection_mode` is `RANKED` (the original flow) or `TWO_STAGE`:

1. **Interest** (`stage = INTEREST`): each student ticks **exactly**
   `interest_pick_count` subjects (`ElectiveRoundChoice`, unranked). Only the
   coordinator and the HoD see the votes.
2. **Shortlist** (`POST .../shortlist`, interest round LOCKED): the coordinator
   keeps whichever subjects they choose — never a fixed "top N". The others
   leave the round (free for another); their votes stay on record. The final
   round opens to **every** covered student, voter or not, with new dates.
3. **Final** (`stage = FINAL`): each student ticks exactly `final_pick_count`
   shortlisted subjects — at most one per slot the round covers (PE4 + PE5 → 2).
4. **Finalise** (`POST .../finalise`, final round LOCKED; dry run by default):
   a subject runs with at least the round's minimum, or as the coordinator
   decides (`run_course_ids`). A student whose pick was withdrawn, and one who
   never submitted, is placed at random (seeded, so preview = run) in running
   subjects; one seat per slot, creating the slot's offering if it lacks one.
   The round becomes ALLOCATED; students hear on Publish. A two-stage round is
   never allocated by `/admin/allocate` or moved to ALLOCATED by hand.

A subject is a **course**, not an offering: one course can be offered in each
of the round's slots. Every number above is the coordinator's, per round —
none is a constant. Ranking (`/preferences`) is refused in a two-stage round.

**Subjects** (`/admin/slots/{id}/subjects`, `/admin/subjects/{offering_id}`):
the slot's coordinator adds a subject (a new course, or an existing one by
code), edits a course's code/name/credits **everywhere it is offered**, or
removes it from the slot (refused once it holds seats or sits in a live round;
the course stays in the catalogue).

### NPTEL / NCC rounds (`services/mooc_rounds.py`)

How the ICT department runs the Semester V Open Elective (the coordinator's
emails to the 2024 batch, and the department's answers to the project team):

- The NPTEL coordinator runs a **round** (`mooc_rounds`): DRAFT → OPEN
  (choosing) → LOCKED (choices fixed; certificates still come in) → CLOSED.
  It replaces the Google Form. The **approved list** (`mooc_round_courses`) is
  imported from the department's sheet (.xlsx or .csv, read without a library)
  or added by hand; **only 12-week courses, each 3 credits** — `REQUIRED_WEEKS`
  and `CREDITS`, the one place those numbers live.
- Each covered student picks **one listed course or NCC** (`MoocOption`), with
  no limit per course, and may change it until the deadline. Students register
  on the NPTEL portal **themselves**; the portal does not track it (the round's
  `platform_deadline` is shown for information only).
- The result is a **certificate** (NPTEL certifies only those who pass; NCC
  students submit theirs) verified by the coordinator, or the student's report
  that they **did not pass** (`MoocStatus.FAILED`).
- **Closing the semester** writes one `mooc_round_outcomes` row per covered
  student: CLEARED (verified), CARRIED_OVER, or — if they were already
  carrying it over — BACKLOG. A carried-over student is covered by the next
  round whatever their semester, chooses again (NPTEL or NCC) from the same or
  an updated list, and sees it on the dashboard. Closing waits while a
  certificate is unverified unless the coordinator forces it.
- While a round covers a student, the old free `/mooc/register` is refused.
- Demo/live: `python -m app.seed.add_nptel_round` adds the department's
  2026-27 list (`seed/sources/nptel_ict_2026-27.json`, 15 courses) as a
  **draft** round, without a reseed; the full seed does the same.

### Allocation is per round, and first come, first served

- **A run allocates one round**, never the whole slot (`registration_window_id`
  on `POST /electives/admin/allocate`; inferred only when exactly one round
  has the slot's courses). Two cohorts can share a slot, and a slot-wide run
  used to seat and notify both. Only the round's courses and the students it
  covers are touched. A real run needs the round **LOCKED**; a dry run does not.
- **Students hear on Publish, not at run time.** A run for a round sends no
  notification; `_notify_allocation_published` tells exactly the covered students.
- `first_come_first_served` (`services/allocation/strategies.py`): lists are
  served in submission order, each student seated in their highest choice with
  a seat left. Covered students who never submitted, and submitters whose every
  choice filled, are placed **at random** in the seats that remain. The draw is
  seeded by round and slot, so the preview equals the run. Who did not submit
  is computed by the server; a client-sent `non_submitter_ids` is overwritten.
- With no seat limit every course is unlimited (Open Electives add sections,
  Core Electives have no cap), so the order would not matter. The coordinator
  sets `seats_per_course` for the run; the screen suggests an even split. That
  number is the coordinator's call, not a university rule.

---

## CSSI runs in coordinator-opened windows

How the ICT department runs CSSI, as described to the project team (not from a
written rule). It is configuration on the one internship engine —
`internship_programs.config["windows"] = ["REGISTRATION", "PRESENTATION"]` — and
a programme that lists no windows keeps the semester-only rules. Enforced in
`services/internship_windows.py`.

1. The HoD appoints the CSSI coordinator.
2. The coordinator opens **registration** with a message, an opening date and a
   deadline, aimed at the Semester II cohort. Opening it notifies those
   students. While it is open they record the NGO and their **NGO supervisor's
   name and phone number** (required). **No window, no early access** — the
   Sem II "announced" phase is still view-only otherwise.
3. **Mentor allocation needs registration to have started** (`assert_can_allocate_mentors`).
4. In Semester III the coordinator opens **presentations** with the poster
   deadline, presentation day(s) and the process deadline. It needs
   registration closed and every registered student to have a mentor; opening
   it tells each student their mentor (with the full roll-range list) and each
   mentor their students.
5. Posters are accepted until the poster deadline; **marks lock when the window
   closes** — for the coordinator too.
6. The coordinator may extend, reschedule or reopen a window (audited, notifies);
   nobody else can.

**Summer Internship registration** runs the same way (`config["windows"] =
["REGISTRATION"]`), for the Semester VI cohort — the coordinator opens it,
the cohort is notified. It lists no presentation window, so marks keep the
semester rules until the department says how the Semester VII assessment is
scheduled. A window's cohort may be only the programme's
`announce_from_semester` or `target_semester` (the form offers exactly those).
Live: `python -m app.seed.enable_summer_window`. Demo: Meera Joshi (22BIT004)
is left unregistered to register live.

Two things the engine does so nobody clicks twice:

- **Registering completes the Registration stage** (a student-owned,
  document-free stage coded `REGISTRATION`): the form is the registration.
  No submission time is set, so it is never scored as a review.
- **Approving a stage verifies the document waiting on it**, and sending it
  back returns the document (`_review_stage_document`). The stage and its file
  used to be reviewed separately.

Lists of records compute progress with `documents.progress_many` (a handful
of queries for any number of rows), never `progress()` per row.

## Semester VII and VIII projects

Rows on the one internship engine (`seed/run.py` `PROJECT_PROGRAMS`), each
programme type mapped to one coordinator role in `INTERNSHIP_DOMAIN_FOR_TYPE`
(`models/enums.py`) — the only place that mapping is written. An unmapped type
has no coordinator (only the registrar can manage it); it no longer falls back
to the Summer Internship coordinator.

| Programme | Type | Role | Batches | Source |
|---|---|---|---|---|
| Minor Project (Sem VII) | `MINOR_PROJECT` | `PROJECT` | admitted ≤ 2023 | department's request; credits unconfirmed |
| Seminar (Sem VII), 1 cr | `SEMINAR` | `PROJECT` | admitted ≥ 2024 | 2024-28 handbook |
| Major Project / Industry Internship (Sem VIII), 12 cr | `MAJOR_PROJECT` | `MAJOR_PROJECT` | all | 2024-28 handbook; tracks per the department |

- **Batch scoping** is configuration: `config["admission_years"] = {"from"/"to"}`
  (`internships.governs_batch`). Never branch on the batch in code.
- **Tracks** are configuration: `config["tracks"]`, each with what registering
  needs (host, its kinds, a supervisor) and the stage codes it runs. Stages
  outside a student's track are SKIPPED and never count as missing.
  `enrollment.track` records the choice (migration 0013).
- **Stages, rubrics, report cadence and the Minor Project's credits are a
  starting point**, listed per programme in
  `config["requires_faculty_confirmation"]` and shown to the coordinator. Do not
  present them as PDEU rules.
- Assigning a mentor or guide completes the coordinator-owned, document-free
  allocation stage (`_sync_allocation_stage`), for every programme; taking the
  mentor away reopens it.
- Real students (seed/private) get no seeded activity of any kind — internship
  work, elective choices, seats, meetings, memberships (`demo_students` in
  `seed/run.py`). They keep their account and appear in rosters.
- The registrar can open a department's Head-of-Department screen read-only
  (`/hod-view`, `GET /dashboard/hod?department_code=`): the ICT HoD is a real
  person who cannot sign in to the demo.
- Real students get no seeded project work. Demo: Dr. Rakesh Bhatt coordinates
  both roles; Arjun Verma (VII) and Pooja Shah (VIII) are left to register.

## Coordinator tools on the internship engine

- **Stages and rubric are edited by the coordinator** (`services/program_setup.py`,
  `PUT /internships/programs/{id}/stages|criteria`). A new stage reaches every
  record; a stage with submitted work or a document cannot be removed; a
  stage's code never changes. The rubric is fixed once any evaluation exists.
  Each item in `requires_faculty_confirmation` is confirmed separately
  (`POST …/confirm`); editing confirms nothing.
- **Final marks wait for the work** (`internships.finalise_blockers`): every
  mandatory stage of the student's track approved, its document verified and,
  for a reporting programme, every scheduled report approved. Drafts are
  always allowed; an absent student can be finalised.
- **One marker per student** (`internships.can_review`): the student's own
  mentor (or the coordinator). A group lead reads the record but neither
  reviews nor marks, unless a programme sets `config["group_lead_reviews"]`.
- **Project teams and guide preferences** (`services/project_teams.py`,
  `project_teams` table, migration 0014): `config["team_size"]` and
  `config["guide_preferences"]`, which a track can switch off (the industry
  track is individual). A team shares one guide — assigning one member assigns
  all — and is fixed once it has one. "Allocate by preference" serves teams and
  solo students in registration order, each to the best-ranked guide with room.
- **Early registration**: `config["register_from_semester"]` lets an announced
  programme take registrations a semester ahead (Semester VIII from VII); work
  is still submitted only from the programme's own semester.
- **Undo an elective allocation** (`registration.undo_allocation`,
  `POST /electives/admin/windows/{id}/undo-allocation`): before publishing
  only. Removes the round's seats, recounts courses, drops the sections left
  empty, and returns the round to Locked. Nobody is notified — students hear
  only on Publish.

## Student achievements (`services/achievements.py`, migration 0020)

Requested by the department (Dec 2026). A student adds an achievement
(competition, hackathon, paper, sport, certification, other) with an optional
certificate; **their academic mentor** — the active `MentorAssignment`, one per
student — verifies it or rejects it with a reason; the student is notified.
The student may change or remove it only while PENDING. The **HoD reads their
department's** (read-only) and the registrar any. Nobody else sees them, and the
certificate follows the same rule in `documents.assert_can_read_file` — not the
"any academic staff" fallback for ordinary files.

## Coordinator Directory (`api/v1/directory.py`, migration 0022)

Read-only, for **every faculty account** (HoDs, coordinators and department
offices included) and the registrar; students are refused. It lists, across all
departments: each HoD, every current module coordinator (the role board's
`FacultyRoleAssignment`), and the department's **portfolio list**
(`department_portfolios`: IQAC, timetable, placements, labs, …) loaded from the
department's sheet by `python -m app.seed.load_portfolios`
(`seed/sources/ict_portfolios_2026.json`). Portfolios are **informational and
grant no permission** — module access stays with the role board. Names are
matched to faculty records with the aliases in `load_portfolios.ALIASES`; an
unmatched name is shown as written, never guessed.

## Faculty performance score

Requested by the department (not a PDEU rule — weights are flagged as
department-set). `services/faculty_scoring.py` holds the policy and the rules;
the screens read them from `/faculty-scores/policy` and never restate them.

- Points come only from dated records: review turnaround (stages, reports,
  documents), marks entered by a presentation window's deadline, and how fast
  meeting requests are answered (`mentor_meetings.responded_at`).
- Work is credited to whoever reviewed it; waiting work is the mentor's.
- The headline is a **score out of 100**: each item placed between the worst
  (0) and best (100) outcome its category allows, averaged — so workloads
  compare fairly. The points total grows with workload and is never the
  headline. Bands (Excellent ≥ 90, Good ≥ 75, …) read the score.
- A faculty member sees their own; the HoD their department (not themselves);
  the registrar any. Students and colleagues see none.
- **Real faculty are not scored until `SCORE_REAL_FACULTY` is on.** While the
  portal runs on seeded activity, their score would be a judgement about a real
  person made of demo data. Department office accounts are never scored.

### Locking the mentor allocation (`services/mentor_allocation.py`)

Asked for by the department (not from a written rule). One click of
**Auto-allocate** picks the mentors the cohort needs (name order, as many as the
cap requires) and allocates by roll number. Once every student has a mentor the
coordinator may **lock** it; the mentors carrying students become the
allocation (`config["mentor_allocation"]`). While locked, no run, auto-distribute
or Reset all is accepted, and a student can be moved only to a mentor in the
allocation. Changes are one step at a time — add a mentor, remove one (their
students move within the cap, or wait), replace one (the whole block moves) —
each audited and notified. Unlocking is audited.

## Security invariants

Phase 4 closed two real vulnerabilities. Do not undo them.

1. **Uploads are never served as static files.** They used to be, at `/media`,
   which made every stored document readable by anyone who guessed its object
   key — no login. Documents reach clients only via
   `GET /api/v1/files/{id}/download`, which authorises first.
2. **A storage key never crosses the API boundary.** The only URL returned is a
   short-lived HMAC-signed link back to the API (`services/files.signed_url`).
   In production, `S3_PUBLIC_BASE_URL` must stay **empty** for the documents
   bucket — setting it re-opens the hole.
3. **File metadata is authorised like a download.** Being signed in is not
   enough; `GET /files/{id}` calls `assert_can_read_file`.
4. **Uploads are validated on magic bytes**, not the browser's `Content-Type`.
5. **Scoped roles are exact.** Coordinating Summer Internship for ICT grants
   nothing over CSSI, and nothing over CSE. Mentor and Coordinator are
   independent grants; neither implies the other. Mentor access to a student
   record is earned **per student**, not per department.
6. **Sign-in is throttled** (`services/accounts.py`, table `login_throttle`):
   5 failures per account per address, 20 per account anywhere, 100 per
   address, each in 15 minutes. The client address is the *last*
   X-Forwarded-For entry (the trusted proxy adds it). Demo accounts, while
   `DEMO_MODE` is on, count only under the address.
7. **A password change ends every other session**: tokens carry the
   account's session version (`sv`), bumped by any change or reset.
8. **No email yet**, so a forgotten password is a one-time password issued by
   the registrar (anyone but another registrar) or a department office (its own
   students only), which must be replaced before anything else works.
9. **`faculty:manage` never grants a system role** and never reaches another
   department (`people._assert_manages_department`) — it used to let an
   internship coordinator create a super admin. The HoD is set only through
   `scope.set_hod`.
10. **`DEMO_MODE`** (default on). Off: demo accounts are refused, the seed
    refuses to run, new accounts start on a one-time password, and the first
    real registrar is made with `python -m app.seed.create_registrar`. While it
    is on, no real account can be given a password and demo passwords cannot
    be changed. Production refuses to start with the development `SECRET_KEY`.

---

## Layout

```
backend/app/
  api/v1/        routers            — thin; business logic lives in services
  services/      the rules          — curriculum, registration, sections,
                                      allocation, documents, scope, internships
  models/        SQLAlchemy         — enums.py holds every vocabulary
  schemas/       pydantic I/O
  seed/          demo data + curriculum importer
  tests/         620+ tests
backend/curriculum/<programme>/<version>.json   researched curricula, reviewable
frontend/src/
  features/      one folder per module
  components/ui/ the design system  — use it, don't hand-roll
docs/            phase reports, curriculum research, deployment
```

## Demo data

**ICT faculty are real**: PDEU's published list (`backend/app/seed/sources/pdeu_ict_faculty.json`,
with the source URL and retrieval date inside). Only published fields are used.
Since 7 Dec 2026 (the project owner's decision) the default seed (`data.REAL_MODE`)
works like this:

- **Faculty** sign in at `first.last@sot.pdpu.ac.in` with `Campus@123`.
  `LOGIN_LOCAL_FIXES` maps the published addresses that are not plain first.last.
- **Coordinators** are the people the department's portfolio sheet names
  (`REAL_ICT_COORDINATORS`, recorded in `CONFIRMED_REAL_ROLES`). A coordinator
  gets no mentor grant for the module they coordinate.
- **The fictional ICT personas are gone.** The old `ICT-F-10x` codes are
  aliased to the real people who stand in for them (`ICT_PERSONA_STANDIN`).
- **Students** are ICT only: rolls `<batch>001-050`, odd term
  (23BIT Sem VII, 24BIT V, 25BIT III, 26BIT I), signing in as
  `<roll>@sot.pdpu.ac.in`. No other programme gets generated students.
- **Mentors** are allocated at random across the ICT faculty, excluding the HoD.
- **Calendar**: the current term is the odd term of 2026-27 (Semester VII).

The live portal keeps `DEMO_MODE` off, and the seed refuses to run there. To
load this data on live, run the manual workflow `reseed-live.yml` from master
and type the confirmation phrase. It runs `ops/aws_reseed.py` in an ECS task,
which:

1. backs up every table to the documents bucket (`ops-backups/`);
2. drops the tables and migrates;
3. seeds;
4. restores the registrar from the stack secret.

The synthetic demo (`CAMPUSHUB_SEED_SYNTHETIC=1`) is unchanged: it has fictional
personas only, and those are the accounts on the sign-in page.

The seed is the demo. After pulling a change to `seed/`, reseed — the database
keeps its old rows otherwise, and new demo logins will not exist:

```bash
docker compose exec backend python -m app.seed.run --reset
```

This rebuilds everything, so anything changed by hand in the app is lost.
Generated (non-named) student names can shift when the seed changes; check the
sign-in shortcuts in `frontend/src/features/auth/LoginPage.tsx` afterwards.

## Conventions

- Business rules go in `services/`, not in routers and never in React.
- Every mutation writes an audit row (`services/audit.record`).
- New vocabularies go in `models/enums.py` as `StrEnum` with
  `native_enum=False`, so values can be added in a plain migration.
- Frontend tables live inside a scroll container; the page body never scrolls
  sideways.
- Request schemas type every free-text string with `schemas/fields.py`
  (`Phone`, `PersonName`, `Url`, `line(n)`, `block(n)`, `identifier(n)`,
  `optional(...)`), never a bare `str` (passwords and tokens excepted). Forms mirror them from `frontend/src/lib/validation.ts`;
  the server is the one that decides. CSV export cells go through `csv_safe`.
- Tests are named for the behaviour they protect, not the function they call.

## Before you claim something works

Run `make test`. Then check the thing you changed against the seeded data —
`docs/PHASE4-REPORT.md` §7 shows how endpoints were measured, and
`docs/PHASE3B-RESEARCH.md` records which policies are confirmed versus still
awaiting faculty confirmation. Do not invent a university rule to fill a gap;
flag it instead.
