# CampusHub — Release Decision

**Date:** 7 Dec 2026 · **Code:** branch `qa/remediation` at the commit named in
§7, pull request itejas29/CampusHub#20 · **Prepared by:** the QA remediation
work (phases A–I), for the project owners.

## Decision

# **B — ENGINEERING READY FOR STAGING**

The code is ready to go to a staging environment: every QA finding is fixed or
mitigated in code and has a regression test; the full test suites pass on SQLite
and on PostgreSQL, the browser workflows pass, migrations are clean, dependencies
are audited, and CI now enforces all of it with a release gate.

It is **not** C (controlled pilot): none of this is deployed yet (PR #20 is not
merged), there is no staging or pilot environment, no support owner, and no
evidence of backups or monitoring on the real hosting. It is far from D: PDEU's
approval for student data, capacity on real hosting, monitoring and the support
model are all missing. **Passing tests alone cannot qualify C or D** — and the
operational evidence those need does not exist yet.

Not A: no critical defect or regression remains. The open items are one
low-severity policy number (QA-26) and owner decisions (§5).

## 1. What was verified, and where

The brief asks to distinguish five levels. Every metric below has its
environment and date.

| Level | What | Result | Date |
|---|---|---|---|
| **Verified locally** | Full backend suite, SQLite (upgraded packages, all phases' code) | **1,148 passed, 0 failed**, 12 skipped (PostgreSQL-only) | 7 Dec 2026 |
| | Full browser suite — 12 specs incl. elective choices and minor application | **26 / 26** | 7 Dec 2026 |
| | Frontend type-check and production build | pass | 7 Dec 2026 |
| | Original defects reproduced: each new regression test fails with its fix switched off (QA-03, -04, -05, -13, -14, -24, -25 and others) | all fail without the fix, pass with it | 6 Dec 2026 |
| | Load baseline + A/B vs the 19 Oct build (isolated containers, 10,000-student synthetic DB) | no regression (12.4 vs 14.2 req/s at 50 users); spike recovery 39 / 22 / 6 s (shedding off / 40 / 80) | 6–7 Dec 2026 |
| | Dependency audits | Python: 3 runtime packages upgraded, 6 documented items left (5 need Starlette 1.x — 3 unreachable, 2 mitigated; 1 test-only); Node: 0 | 7 Dec 2026 |
| **Verified on isolated PostgreSQL** | Full backend suite, PostgreSQL 16 | **1,160 passed, 0 failed** | 7 Dec 2026 |
| | Concurrency: minors, events, mentor cap, preferences, seat counters, programme settings | every race test passes; each fails with its lock removed | 6 Dec 2026 |
| | Migrations: from empty, latest down/up, `alembic check` (schema = models) | clean | 6–7 Dec 2026 |
| | Backup and restore rehearsal | 57 tables, 78,007 rows identical; the app signs in on the copy | 7 Dec 2026 |
| **Verified in CI** (GitHub Actions) | All stages incl. PostgreSQL, migrations, security regression, Playwright, audits | **all succeeded; release-gate passed** (§7) | 7 Dec 2026 |
| **Verified on staging** | — | **BLOCKED: no staging environment exists** | — |
| **Verified on the deployed environment** | — | **Nothing in PR #20 is deployed.** The live demo runs `master` (the 19 Oct fixes plus later features), not this work | — |
| **Blocked / awaiting the owner** | see §5 | | |

## 2. What changed

Fixes and features, by finding (details: `CampusHub_Remediation_Tracker.csv`):

* **Data integrity:** one active mentor per student (QA-15, migration 0019);
  simultaneous changes to a programme's settings no longer lose one (QA-25).
* **Performance:** the internship list is paged (QA-16); the faculty score reads
  only what it needs (QA-17); the NPTEL verification queue is scoped in SQL.
* **Availability:** statement timeout, 503 instead of 500 on pool or statement
  timeouts, optional load shedding (QA-18); a configurable per-worker pool;
  per-user limits on uploads and exports; oversized bodies refused before reading.
* **Security:** frontend headers (QA-19, CSP report-only); stored-file links
  that sign in (QA-24); dependency upgrades; a production-settings check that
  never prints a value.
* **Schema:** model defaults match the migrations (QA-21).
* **UI:** the chatbot button no longer covers content on phones (QA-22).
* **Tests and CI:** a permanent test for every QA finding; notification
  ownership, empty states, internship-document access, audit coverage, race
  tests; two new browser workflows; CI stages for PostgreSQL, migrations,
  security, Playwright, audits and a release gate (QA-20, Phase H).

## 3. Which tests actually ran

| Run | Where | Result |
|---|---|---|
| Backend suite, SQLite | local, throwaway container from the project image, upgraded packages | 1,148 passed, 12 skipped, 0 failed |
| Backend suite, PostgreSQL 16 | isolated PostgreSQL (`campushub_pytest`) | 1,160 passed, 0 failed |
| Browser suite (Playwright, 12 specs) | local, own seeded SQLite API and Vite | 26 passed |
| Frontend build | local | pass |
| CI | GitHub Actions | §7 |

JUnit: `reports/qa/phase_g/final_backend_*_junit.xml`, `phase_g/e2e_junit.xml`;
per-module counts: `CampusHub_Test_Case_Matrix.csv` (22 modules, all PASS).

## 4. Findings still open

| ID | Severity | What | Needs |
|---|---|---|---|
| QA-26 | Low | Minor preferences: the screen allows 3, the server 5 | the department's number |
| QA-18 | Low | Shedding limit and worker count not chosen | owner, from a staging run |
| QA-19 | Medium | CSP is report-only; the preview console not yet checked | owner (Vercel sign-in), then enforce |
| QA-10 | High (mitigated) | One process saturates under a cohort sign-in burst | staging capacity run, worker sizing |
| — | — | Five Starlette advisories need the 1.x upgrade (3 unreachable, 2 mitigated) | a planned upgrade, not a patch |
| — | — | Upload malware scanning | owner: a scanning service, or restrict to PDF/images |

## 5. Blocked or awaiting the owner (nothing here is claimed done)

1. **Merge PR #20** after: the read-only duplicate-mentor report on the live
   database (`python -m app.seed.report_mentor_duplicates`), and the Vercel
   preview's console showing no CSP reports.
2. **Staging environment** (a Railway service with its own PostgreSQL) — then the
   staging load benchmark and a pilot.
3. **Backups** enabled on Railway, and a restore rehearsed there (procedure ready).
4. **Monitoring and alerts**, and a named **incident owner** (signals and
   thresholds ready).
5. **Production settings:** run `check_production_config`; a real `SECRET_KEY`;
   `DEMO_MODE=false` and a clean database when real students come.
6. **Branch protection** requiring `release-gate` (repository admin).
7. **PDEU:** approval for student data, hosting location and retention; a support
   owner.
8. **Faculty:** confirmation of 6 curriculum components, 3 project programmes and
   19 mentor caps (`phase_g/README.md` §11).

## 6. To move to C (controlled pilot)

Merge PR #20 to a staging deployment → run the staging benchmark and choose the
shedding limit and workers → enable backups and rehearse a restore on Railway →
set up monitoring with a named owner → define the pilot's rollback and support →
the owner accepts the pilot's risks (demo data, the open items in §4).

## 7. Commits, files and reports

**Commits on `qa/remediation`** (all by Deepsherathiya; the branch also contains
master up to `3ae1aeb`, merged by itejas29 in `061bf80`):

```
1bbfefe QA Phase A: repository recovery, baseline comparison and change plan
c0a3b80 QA-15: one active faculty mentor per student, in any academic year
1791c85 QA-16: page the internship student list on the server
6e2bfd6 QA-20: CI on PostgreSQL 16 for every pull request
c786e95 QA-22: keep the chatbot button off content on phones
34ff47f QA-19: security headers on the frontend (CSP report-only)
5a0b00a QA-21: declare the 12 migration server defaults on the models
b5a8763 QA-17: score one faculty member without reading the institution
a478072 QA-18: refuse overload quickly instead of queueing it
bb30e10 QA Phase C: evidence, tracker and final verification
7de9413 Check the acting-HoD rule against the QA fixes; suites after the merge
0c469f0 QA Phase D: a permanent test for every QA finding
5876859 QA Phase E1: NPTEL queue in SQL, notification ownership, empty states
5277033 QA-24: open stored files signed in, not through a plain link
e6aed8e QA-25: lock the programme before changing its settings
231f6d7 QA Phase E: browser tests of student workflows; phase report
c5d6599 Size the database pool per worker from settings
2f6eb0f QA Phase F: local load baseline, spike and overload settings
2532a8c Upgrade dependencies with known vulnerabilities (same major)
c42b18d Limit uploads and exports per user; refuse oversized bodies early
960a8df Check a deployment's settings without showing them
f9e4af1 QA Phase G: operational and security readiness report
4ff1364 QA Phase H: CI stages and a release gate
95b3db9 CI: run the browser tests on Ubuntu 24.04
```

and the Phase I commit that adds this document.

**Diff against master** (`3ae1aeb`): 178 files; 116 are reports and evidence,
the rest are the application, tests, migrations and CI listed in §2. Checked: no
`.env`, secrets, private student lists, virtual environments, database dumps or
local-only files. Two token-shaped strings in the committed `pip-audit` output
are an example quoted inside a public PyJWT advisory, not CampusHub's.

**No production data or configuration was changed** at any point: every run
used the local stack, throwaway PostgreSQL databases (`campushub_pytest`), or
GitHub Actions service containers. No Railway or Vercel setting, variable or
database was touched; the only request to a Vercel host was one read-only
header check of the branch's protected preview.

**CI on the final commit:** run 47700853760 on `95b3db9` (7 Dec 2026) — **every stage succeeded**: static-checks, frontend, backend-sqlite, security-regression, backend-postgres (migrations, alembic check, full suite, concurrency), e2e (Playwright, 26 tests, own seeded API), dependency-audit, and **release-gate**. The Phase I commit adds documents only.

**Reports:** `reports/qa/CampusHub_Post_QA_Review.md`,
`CampusHub_Remediation_Tracker.csv`, `CampusHub_Test_Case_Matrix.csv`,
`CampusHub_Load_Test_Report.md`, `CampusHub_Security_Report.md`,
`CampusHub_Production_Readiness_Checklist.md`, this document; phase reports and
evidence in `reports/qa/phase_c` … `phase_h`; tools in `reports/qa/tools`,
`phase_f/tools`, `phase_g/tools`.

## 8. Recommended next action

Review and merge PR #20 (after the two checks in §5.1), then create the staging
environment. Everything after that — capacity numbers, the shedding limit,
backups on Railway, monitoring, a pilot — depends on staging existing.
