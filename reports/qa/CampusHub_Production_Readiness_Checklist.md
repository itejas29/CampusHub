# CampusHub — Production Readiness Checklist

Status as of **7 Dec 2026**, after the post-QA remediation (phases C–H, branch
`qa/remediation`, PR #20 — **not yet merged or deployed**). The 19 Oct status
is kept in the last column where it changed.

✅ verified · 🟡 partly / conditions · ❌ not done · ⛔ blocked (needs a decision,
data, access or approval the team does not have). "Where" says how it was
verified: **local** (dev machine), **isolated PG** (a throwaway PostgreSQL 16),
**CI** (GitHub Actions), **staging** (none exists), **deployed** (live).
Evidence paths are under `reports/qa/`.

## Functional correctness
| Item | Status | Where | Evidence / note | 19 Oct |
|---|---|---|---|---|
| Full backend suite (SQLite) | ✅ | local, CI | 1,148 passed, 0 failed, 12 PostgreSQL-only skipped — `phase_g/final_backend_sqlite.log` | ✅ 1,026 |
| Full backend suite (PostgreSQL 16) | ✅ | isolated PG, CI | 1,160 passed, 0 failed — `phase_g/final_backend_pg.log` | ✅ 1,026 |
| Frontend type-check and build | ✅ | local, CI | `tsc -b`, `vite build` | ✅ |
| Browser end-to-end | ✅ | local (own seeded API); CI from Phase H | 26 / 26, 12 specs incl. student elective choices and minor application — `phase_g/e2e_full.log` | ✅ 15/15 |
| Every list and dashboard survives an empty portal | ✅ | local | 63 GET routes × 5 accounts, none < 500 — `test_empty_states` | — |
| Academic policy regressions (OE 40/75, Core combined, CPI only for Minor, Minor 7.5/0/75, batch-scoped curriculum) | ✅ | local, isolated PG | existing suites pass on both | ✅ |
| Rules awaiting faculty confirmation | ⛔ | — | 6 curriculum components, 3 project programmes, 19 mentor caps — listed in `phase_g/README.md` §11 | ⛔ |
| Minor preference count (screen 3, server 5) | ⛔ | — | QA-26 — the department's number | — |

## Data integrity
| Item | Status | Where | Evidence / note | 19 Oct |
|---|---|---|---|---|
| Capacity limits under simultaneous requests (minors, events, mentor cap, seat counters, preferences) | ✅ | isolated PG, CI | QA-01–05; each race test fails with its lock removed — `phase_d/README.md` | ✅ (scripts) |
| Two settings changed at once both survive | ✅ | isolated PG | QA-25 found and fixed in Phase E | — |
| One active mentor per student | ✅ | isolated PG | QA-15, migration 0019 + race test | ❌ |
| Migrations: clean install, latest down/up, schema = models | ✅ | isolated PG, CI | `alembic check` clean (QA-21) | 🟡 |
| Every mutation audited | ✅ | local | QA-14 permanent tests, one per route | ✅ (scan) |
| Live data has no duplicate active mentors before 0019 deploys | ⛔ | — | owner runs `python -m app.seed.report_mentor_duplicates` on live (read-only) | — |

## Security
| Item | Status | Where | Evidence / note | 19 Oct |
|---|---|---|---|---|
| Authorisation, sessions, throttling, timing, NUL bytes, docs hidden | ✅ | local, isolated PG, CI | `security-regression` CI stage (17 files) | ✅ |
| Notifications private to their recipient | ✅ | local | Phase E | — |
| Stored files: who may open them, signed links, no plain links | ✅ | local | QA-24 fixed; guard on the frontend source | — |
| Frontend security headers / CSP | 🟡 | — | QA-19 in `vercel.json` (CSP report-only); preview behind Vercel sign-in — **owner checks** the preview console | ❌ |
| Dependency audit | ✅ | local, CI | Python: 3 runtime packages upgraded; 5 Starlette advisories need 1.x (documented, 3 not reachable); Node: 0 — `phase_g/README.md` §1 | ❌ |
| Rate limits on uploads and exports; oversized bodies refused | ✅ | local | Phase G §6 | — |
| Upload malware scanning | ❌ | — | not claimed; interim restriction documented (Phase G §7) | ❌ |
| Production settings (`DEMO_MODE`, `SEED_ON_START`, real secret, CORS, public bucket) | 🟡 | local | `check_production_config` exists and is tested; **owner runs it** on Railway | ⛔ |

## Performance & capacity
| Item | Status | Where | Evidence / note | 19 Oct |
|---|---|---|---|---|
| No N+1 on main lists | ✅ | local, isolated PG | query-count tests (QA-06/07/08/16/17, NPTEL queue) | ✅ |
| Lists paginated | ✅ | local | QA-16 | ❌ |
| No regression since 19 Oct | ✅ | local (isolated containers) | A/B against the 19 Oct build: 12.4 vs 14.2 req/s at 50 users — `phase_f/README.md` | — |
| Timeouts and load shedding | 🟡 | local | QA-18 mechanisms; shedding limit is the owner's (spike: recovery 39 s off / 22 s at 40 / 6 s at 80) | ❌ |
| Workers × pool sized to the database plan | 🟡 | local | pool now configurable; owner checks the plan's connection limit | ❌ |
| Agreed service-level objective | ⛔ | — | proposed targets need owner approval | ❌ |
| Capacity measured on real hosting | ⛔ | — | no staging; local numbers are not capacity | ⛔ |

## Operations
| Item | Status | Where | Evidence / note | 19 Oct |
|---|---|---|---|---|
| Health check | ✅ | repo | Dockerfile `HEALTHCHECK`, Railway `/health` | ✅ |
| Restore rehearsed | ✅ | isolated PG | 57 tables, 78,007 rows identical; app signs in on the copy — `phase_g/restore_rehearsal.log` | ⛔ |
| Automated backups configured | ⛔ | — | owner enables on Railway; not claimed | ⛔ |
| Monitoring and alerting | ⛔ | — | signals and thresholds ready (Phase G §3); not configured, not claimed | ❌ |
| Incident owner | ⛔ | — | a named person | — |
| Rollback procedure | 🟡 | — | written (Phase G §9); not rehearsed on Railway | — |
| CI with PostgreSQL, migrations, E2E, audits and a release gate | ✅ | CI | Phase H; `release-gate` fails unless every stage succeeds | ❌ |
| The gate is binding (branch protection) | ⛔ | — | repository admin requires `release-gate` on `master` | — |
| Email service | ⛔ | — | provider credentials | ⛔ |

## Governance & privacy
| Item | Status | Where | Evidence / note | 19 Oct |
|---|---|---|---|---|
| PDEU approval: student data, hosting location, retention | ⛔ | — | draft plan in Phase G §10 — **not approved** | ⛔ |
| Clean production database with real records only | ⛔ | — | procedure ready (Phase G §5) | ⛔ |
| Named owner for support | ⛔ | — | PDEU | ⛔ |
