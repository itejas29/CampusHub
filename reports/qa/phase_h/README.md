# Phase H — CI and release gates

7 Dec 2026, branch `qa/remediation`. One workflow, `.github/workflows/ci.yml`,
runs on every pull request and branch push. It **deploys nothing** and reads no
secret; deployment stays in `deploy-backend.yml` (master only) and Vercel, both
behind a human merge. No load or destructive test runs in any workflow.

## Stages (the brief's list → the job that does it)

| # | Brief | Job | What it runs | Published |
|---|---|---|---|---|
| 1 | Formatting, linting, static analysis *where configured* | `static-checks` | TypeScript type-check (`npm run lint`, the repo's configured lint); Python byte-compile of `backend/app` and migrations | job log |
| 2 | Frontend type-check and production build | `frontend` (+ `static-checks`) | `npm ci`, `npm run build` (`tsc -b && vite build`) | job log |
| 3 | Backend tests on SQLite | `backend-sqlite` | the full suite | `junit-sqlite` |
| 4 | Backend integration tests on PostgreSQL | `backend-postgres` | full suite on a PostgreSQL 16 service container | `postgres-results` |
| 5 | Alembic migration checks | `backend-postgres` | upgrade from empty; latest down and up; `alembic check` (schema = models) | migration logs |
| 6 | PostgreSQL concurrency regression tests | `backend-postgres` | `test_pg_concurrency`, `test_pg_concurrency_rounds` (QA-01–05, QA-25), `test_mentor_one_active` | `junit-concurrency` |
| 7 | Security regression tests | `security-regression` | 17 security test files (auth, sessions, scope, files and signed links, headers, CORS, notifications, rate limits, overload, docs in production, config check, audit) | `junit-security` |
| 8 | Playwright E2E | `e2e` | the 12 specs against their own seeded SQLite API and Vite — never a deployment; Playwright's Chromium | `e2e-results`: JUnit, HTML report, traces/screenshots of failures |
| 9 | Dependency audits | `dependency-audit` | `pip-audit` (fails on any advisory not on the documented list — Phase G §1); `npm audit --audit-level=high` | job log |
| 10 | Optional scheduled staging performance tests | — | **BLOCKED** (below) | — |
| — | "A release candidate is not ready when required jobs fail or are skipped" | `release-gate` | runs last, `if: always()`; fails unless **every** stage above reports `success` — a failed, cancelled **or skipped** stage all block | job log |

**Logs are sanitised by construction:** the workflow has no secrets to leak,
the databases are throwaway service containers with throwaway passwords, and
the seeded accounts are synthetic.

## For the owner: make the gate binding (OWNER — repository settings)

CI can report but cannot stop a merge by itself. In GitHub → the repository →
*Settings → Branches* (or *Rules → Rulesets*) → a rule for `master`:

1. **Require a pull request before merging** (and at least one approval, if
   two people review).
2. **Require status checks to pass** → add **`release-gate`** (it covers every
   stage; requiring it alone is enough) → *Require branches to be up to date*.
3. **Do not allow bypassing**, and block force pushes to `master`.

Only a repository admin (itejas29) can do this. Until then the gate is advice.

## Deployment stays manual

* `deploy-backend.yml` runs only on pushes to `master` that touch `backend/**`,
  and still runs the SQLite suite before deploying; this phase does not touch it.
* Vercel deploys `master` to production and every branch to a protected preview.
* The remediation branch deploys nowhere: nothing here enables it.

## BLOCKED — staging performance tests (stage 10)

The load tool (`reports/qa/tools/loadtest.py`) picks its virtual users by
querying the database directly through Docker, which a remote staging service
does not allow. To schedule it: (1) a staging deployment (Phase F); (2) a
persona list exported once from the staging seed instead of live queries;
(3) a `workflow_dispatch` workflow with the staging URL as an input that refuses
the production hosts. Until a staging environment exists there is nothing to
point it at, and load tests must never run against production.

## Recommendations (not done — configuration that does not exist yet)

* A Python linter (e.g. `ruff` with a small rule set) and formatter: adopting
  one means first cleaning the existing code, so it is a change of its own.
* Cache Playwright's browser between runs if the `e2e` job becomes slow.
