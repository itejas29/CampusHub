# Phase G — operational and security readiness

6–7 Dec 2026, branch `qa/remediation`, worked overnight while the owner was
away. The brief: *implement or document* each item, and **never claim**
university approval, configured backups, monitoring or malware protection
without evidence. So every item below is marked:

* **DONE** — implemented here and proven by a test or a run;
* **READY** — procedure written and tested locally; an owner runs it on Railway;
* **OWNER** — needs a decision, an account or an approval only the owner, the
  department or PDEU can give. Nothing is assumed.

Nothing in this phase touched production (Railway, Vercel, the live database or
its secrets). All runs used the local Docker stack and disposable databases.

## Summary

| Item | Status | Where |
|---|---|---|
| Dependency vulnerability scanning — Python and Node | **DONE**: scanned; upgrades within the same major fixed 3 runtime packages; Node 0 left | §1 |
| PostgreSQL automated backups | **OWNER** (Railway setting); restore procedure **READY** | §2 |
| Restore rehearsal on a disposable environment | **DONE** — 57 tables, 78,007 rows, identical; app signs in on the copy | §2 |
| Error, latency, connection and sign-in-failure monitoring; alert thresholds; incident owner | **OWNER** (Railway / an alerting tool, a named person); signals and thresholds **READY** | §3 |
| Safe production configuration; `DEMO_MODE`, `SEED_ON_START`; a real secret | **DONE**: `check_production_config` (never prints a value); running it on Railway is **OWNER** | §4 |
| Clean production database, controlled account provisioning | **READY** (procedure, existing `create_registrar`); doing it is **OWNER** | §5 |
| Rate limiting for expensive endpoints and uploads | **DONE** — per-user limits, 429 + Retry-After; oversized bodies refused before they are read | §6 |
| Upload malware scanning, or a documented interim restriction | Interim restriction **documented**; scanning is **OWNER** (service and cost) | §7 |
| Frontend and API security headers verified | API **DONE** (tests); frontend **OWNER** — the Vercel preview is behind Vercel sign-in | §8 |
| Deployment health checks and rollback | Health check exists (Railway `/health`); rollback **READY** | §9 |
| Retention, privacy and access-control plan | Draft **READY** for PDEU; approval **OWNER** | §10 |
| PDEU approval for student data, hosting location, retention | **OWNER** — not obtained; nothing here implies it | §10 |
| Faculty confirmation of flagged academic rules | List **READY** (generated from the data); confirmation **OWNER** | §11 |

## 1. Dependency vulnerability scanning

Scanned with `pip-audit` (Python) and `npm audit` (Node) on 6 Dec 2026. Raw
output: `pip_audit_requirements*.json`, `npm_audit.json`.

**Python — 3 runtime packages had advisories** (48 entries, many duplicates):

| Package | Was | Now | Kind of upgrade | What it fixes for CampusHub |
|---|---|---|---|---|
| PyJWT | 2.10.1 | **2.15.1** | minor (2.x) | token-verification advisories (crit header, key confusion, JWKS) |
| python-multipart | 0.0.20 | **0.0.34** | minor | form/upload parsing denial of service, path traversal (non-default config) |
| FastAPI | 0.115.6 | **0.120.4** | minor (0.x) | allows Starlette 0.49 |
| Starlette | 0.41.3 | **0.49.3** (now pinned) | minor (0.x) | large-multipart DoS (1941), Range-header DoS (1942) |

Starlette had to be **pinned**: FastAPI accepts any 0.40–0.49 and pip keeps an
installed version that satisfies the range, so the first trial still ran 0.41.3.

**Verification with the new versions** (a throwaway container from the project
image, the new packages installed in it only — the dev container untouched):
the upgrade alone — SQLite 1,140 passed, PostgreSQL 1,152 passed
(`deps_upgrade_*.log`); then all of Phase G — see Evidence. A re-scan after the
upgrade (`pip_audit_after.json`) shows only the six items below.

**Left, needing a major upgrade (Starlette 1.x) — not done, by the agreed rule:**

| Advisory | Affects CampusHub? |
|---|---|
| 161 — URL rebuilt from the Host header | **No**: the app never builds a URL from the request; it reads only the path |
| 248 — request path not validated | Low: the one use of the path (`must_change_password` gate) compares fixed suffixes of routed paths |
| 249 — `request.form()` limits | **Partly**: uploads are multipart forms. Mitigated now by refusing over-size bodies before reading (§6) |
| 2280 — `HTTPEndpoint` method dispatch | **No**: not used |
| 2281 — `StaticFiles` on Windows | **No**: not used (uploads are never served statically) |

Recommendation: plan the FastAPI/Starlette 1.x upgrade as its own change, with
the full suites and browser tests, not as an overnight patch. pytest 8.3.4 →
9.0.3 (test-only, a `/tmp` directory issue on shared machines) is left for the
same reason.

**Node — 4 advisories, all fixed within the current version ranges** (`npm audit
fix`; only `package-lock.json` changed): react-router / react-router-dom 7.18.7
(server-side-rendering DoS — CampusHub renders in the browser, so not reachable,
fixed anyway), vite 6.4.6 (dev-server "open in editor" — never shipped),
postcss-selector-parser 6.1.6 (build time). **`npm audit`: 0 vulnerabilities.**
Build passes.

CI now runs both scans on every pull request (Phase H).

## 2. Backups and a restore rehearsal

**Rehearsal — DONE** (`tools/restore_rehearsal.sh`, `restore_rehearsal.log`), on
the disposable 10,000-student database from Phase F:

| Step | Result |
|---|---|
| `pg_dump -Fc qa_load` | 1.0 MB in 1 s |
| `pg_restore` into a new database `qa_restore` | 3 s, no errors |
| Row counts, every table | **57 tables, 78,007 rows — identical** |
| Migration version | `0019_one_active_mentor` on both |
| `alembic check` on the copy | no differences from the models |
| The app on the copy | sign-in 200, student dashboard 200 |

**Automated backups — OWNER.** Not configured by this work and not claimed.
On Railway: the PostgreSQL service's *Backups* tab (plan-dependent) — enable a
daily schedule and keep at least 7 days. Independently of Railway, a weekly
`pg_dump` to storage the department controls:

```
pg_dump "$DATABASE_URL" -Fc -f campushub-$(date +%F).dump        # run from a trusted machine
```

**Restore procedure (READY)** — always into a *new* database first, never over
the live one:

1. Create an empty database (a Railway PostgreSQL service for staging, or local).
2. `pg_restore -d "<new database URL>" --no-owner --exit-on-error <file>.dump`
3. Check it: `python -m alembic check` with `DATABASE_URL` set to the copy; compare
   row counts (the query in `restore_rehearsal.sh`); sign in.
4. Only then point the API at it (Railway variable `DATABASE_URL`), redeploy, and
   keep the old database until the new one has run a day.

Rehearse it once a term; record the date and the timings here.

## 3. Monitoring and alerts (OWNER — not configured, not claimed)

What to watch, where it already comes from, and a starting threshold. Railway
shows CPU, memory and logs per service; an external uptime monitor (e.g. an
HTTP check on `/health` every minute) covers availability.

| Signal | Source | Proposed alert |
|---|---|---|
| API up | `/health` (Railway health check; external uptime monitor) | 2 failed checks in a row |
| Server errors | uvicorn access log status codes in Railway logs | 5xx > 1% of requests over 5 min |
| Latency | access log timings / Railway metrics | p95 > 2 s over 10 min |
| Overload refusals | 503 `service_busy` and 429 `rate_limited` in logs | any sustained (> 5 min) |
| Database connections | Railway PostgreSQL metrics; `pg_stat_activity` | > 80% of the plan's limit |
| Sign-in failures | `login_throttle` table (per account / address, 15-min windows) | > 100 failures in 15 min, or one address locked repeatedly |
| Disk / storage | Railway volume or S3 metrics | > 80% |

**Incident owner — OWNER.** Name one person (and a deputy) who receives the
alerts and may roll back (§9). Until then, nobody is on call.

## 4. Safe production configuration — `check_production_config` (DONE)

`python -m app.seed.check_production_config` — run it where the API runs (a
Railway shell). It reads settings only, prints PASS / WARN / FAIL per item and
**never a value**, and exits 1 on any FAIL. `--real-users` is for the switch from
the demo to real students: demo accounts and seeding must then be off.

It checks: `ENVIRONMENT=production`; `SECRET_KEY` long, varied, not a
development value; `DEBUG` off; `DEMO_MODE` (WARN on the demo, FAIL with
`--real-users`); `SEED_ON_START` not true (same); CORS origins https and no `*`;
the preview pattern anchored at both ends without `.*`; `S3_PUBLIC_BASE_URL`
empty (security invariant 2); local storage warned (lost on redeploy without a
volume); PostgreSQL; statement timeout on; the connection budget (workers ×
pool); shedding; `SCORE_REAL_FACULTY`. 13 tests, including that the output never
contains the secret or the database address (`test_production_config_check.py`).

On the local dev container it fails, correctly (development environment,
development secret, debug on).

**A real secret (OWNER):** generate on a trusted machine and paste straight into
Railway's variables — never into a file, a chat or a commit:

```
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Changing it signs everyone out (every token is signed with it). The API already
refuses to start in production with the development key.

## 5. Clean production database and account provisioning (READY)

For the switch from the demo to real students (OWNER decides when):

1. A **new, empty** PostgreSQL database — never the demo one.
2. `DEMO_MODE=false`, `SEED_ON_START=false` (the seed refuses to run anyway with
   demo mode off), a real `SECRET_KEY`; run `check_production_config --real-users`.
3. Deploy; migrations create the schema.
4. The first registrar: `python -m app.seed.create_registrar` (exists).
5. Real accounts get one-time passwords from the registrar or the department
   office (security invariant 8); they must replace them before anything else.
6. Real student lists are imported from the department's sheets, never from
   `seed/private` copies on a laptop.

## 6. Rate limiting — DONE

Sign-in already had its throttle. New (`core/rate_limit.py`, per user, per 10
minutes, `0` = off):

| Limit | Default | Covers |
|---|---|---|
| `UPLOADS_PER_10_MIN` | 60 | every stored upload (all five upload routes go through `save_upload`) |
| `EXPORTS_PER_10_MIN` | 30 | the three CSV exports and the NPTEL sheet import |

Over the limit: **429** `rate_limited` with `Retry-After`. Defaults are generous
— a person working normally never meets them. Counts are per worker process;
with several workers a user can do up to workers × the limit (still a bound).

**Oversized bodies are refused before they are read** (`core/hardening.py`):
a request declaring more than `MAX_UPLOAD_SIZE_MB` + 1 MB answers **413**.
Uploads used to be read whole into memory and only then measured, so one huge
request could exhaust memory.

Tests: `test_rate_limits.py` (6) — limit reached, Retry-After, per-user, off at
0, exports, window expiry; `test_hardening.py` (+2) — 413 before the app is
reached, the largest real upload still accepted. Controls: with the upload
check removed, both upload tests fail.

## 7. Uploads and malware (interim restriction documented; scanning OWNER)

**No malware scanning exists — not claimed.** What protects users today:

* only PDF, JPEG/PNG/WebP and Word/PowerPoint are accepted, **checked on the
  file's first bytes**, not the browser's claim (`services/files.py`);
* 15 MB per file; oversized requests refused before they are read (§6);
* files are never served as static files; every download is authorised and sent
  with `nosniff` and `no-store`; filenames are sanitised (security invariants 1–4);
* per-user upload limit (§6).

**Remaining risk:** legacy `.doc` / `.ppt` can carry macros, and a faculty member
opens students' files. **Interim recommendation (OWNER decides — would change
what users can upload):** accept only PDF and images for student submissions,
or ask staff to open Office files only in a viewer that does not run macros.
**Scanning (OWNER):** e.g. ClamAV beside the API, or a storage provider's
scanning on upload — a service and a cost to choose.

## 8. Security headers

* **API — DONE.** nosniff, `X-Frame-Options: DENY`, `Referrer-Policy`,
  `Permissions-Policy`, a deny-all CSP on JSON, HSTS in production
  (`test_hardening.py`).
* **Frontend — OWNER.** `vercel.json` sets them (QA-19, CSP report-only). The
  branch preview answers only after Vercel sign-in (deployment protection), so
  it could not be checked from here. With the preview open in a signed-in
  browser: DevTools → Network → the document → Response Headers should show
  `content-security-policy-report-only`, `x-frame-options: DENY`,
  `x-content-type-options: nosniff`; the Console should show no CSP reports.
  For the live API, from any machine:
  `curl -sI https://<api-host>/health` — expect the API headers above.

## 9. Health checks and rollback (READY)

* **Health:** the image declares a `HEALTHCHECK` on `/health`; Railway checks
  `/health` before switching traffic and restarts on failure
  (`backend/railway.toml`). A deploy that fails its health check never takes
  traffic.
* **Rollback — the app:** Railway → the service → Deployments → the last good
  one → *Redeploy*. Vercel → Deployments → the last good one → *Promote to
  Production*. Either takes about a minute.
* **Rollback — the database:** migrations run forward on deploy. Before a
  deploy that migrates, take a `pg_dump` (§2). Rolling the app back past a
  migration needs `alembic downgrade` **only if** that migration's downgrade
  keeps data: 0019's downgrade drops only an index — but the duplicate mentor
  assignments it retired stay retired (by design). Never downgrade on the live
  database without a fresh dump.

## 10. Retention, privacy and access control — draft for PDEU (OWNER approves)

**Not approved by PDEU; this is a draft for them to amend.**

| Topic | What the portal does today | Proposed (needs PDEU) |
|---|---|---|
| Data held | student identity, roll number, programme, semester, CPI and backlogs (minor eligibility only), internship records and documents, elective choices and seats, NPTEL certificates, mentor meetings, audit log | — |
| Who sees a student's records | the student; their mentor (per student, not per department); the coordinators of that module in that department; the HoD read-only; the registrar (security invariants 5, CLAUDE.md scope rules) | confirm |
| Retention | nothing is deleted automatically | records: graduation + N years; uploaded documents: shorter; audit log: N years — **PDEU sets N** |
| Hosting location | Railway and Vercel regions as configured by the owner — **not verified here** | PDEU to approve the provider and region |
| Backups | §2 — subject to the same retention | — |
| Access to production | whoever holds the Railway / Vercel accounts | list the people; remove leavers |
| Real faculty | not scored until `SCORE_REAL_FACULTY` is on | — |

## 11. Academic rules awaiting faculty confirmation (READY — list from the data)

Generated from the demo database (the same rows the live seed creates):

**Curriculum components flagged `REQUIRES_FACULTY_CONFIRMATION` (a curriculum
cannot be published while any remain):**

| Programme | Scheme | Sem | Component |
|---|---|---|---|
| B.Tech BIO | 2023 | II | CSSI — Civic Services & Social Internship |
| B.Tech CHEM | 2024 | VII | PE4 — Program Elective 4 |
| B.Tech CSBS | 2024-28 | IV | OE1 — Financial Management |
| B.Tech CSBS | 2024-28 | VI | OE3 — Business Communication & Value Science IV |
| B.Tech CSBS | 2024-28 | VII | OE4 — Marketing Research & Marketing Management |
| B.Tech MECH | 2024-28 | IV | OE1 — Open Elective 1 |

**Project programmes (items listed in their `requires_faculty_confirmation`):**
MP7-2025 — credits, stages, rubric, admission batches, team size, guide
preferences; MP8-2025 — stages, rubric, report cadence, credits for batches
before 2024, team size, guide preferences; SEM7-2025 — stages, rubric, guide
preferences.

**Mentor caps** — still the portal default of 10 in all 19 internship
programmes (confirmed per programme by setting it).

**Other department-described practices, not from a written rule** (CLAUDE.md):
the minor coordinator scope (`MINOR_COORDINATOR_SCOPE=EITHER`), the faculty-score
weights, early registration rounds, CSSI windows, the NPTEL/NCC round practice,
and the minor preference count (QA-26: screen 3, server 5).

## Evidence (6–7 Dec 2026)

| Run | Environment | Result |
|---|---|---|
| Full backend suite, upgraded packages, all Phase G code | SQLite (throwaway container, project image) | **1,148 passed**, 12 skipped (PostgreSQL-only), 0 failed — `final_backend_sqlite.log` / `_junit.xml` |
| Same | isolated PostgreSQL 16 | **1,160 passed**, 0 failed — `final_backend_pg.log` / `_junit.xml` |
| Full browser suite (12 specs), upgraded packages and lockfile | local, own seeded API | **26 passed** — `e2e_full.log`, `e2e_junit.xml` |
| Frontend build | local | passes |
| Restore rehearsal | disposable PostgreSQL | identical, 57 tables / 78,007 rows — `restore_rehearsal.log` |

During the night Docker Desktop stopped every container once (a clean
shutdown at 00:32 IST, not a crash); they were restarted with their data intact
and the affected step was re-run. Nothing was lost.
