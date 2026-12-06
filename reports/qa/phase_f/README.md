# Phase F — load testing (local baseline; staging benchmark blocked)

6–7 Dec 2026, branch `qa/remediation`. **Nothing here touched production**:
every run targeted an API bound to `127.0.0.1` and an isolated, disposable
PostgreSQL database (`qa_load` in the throwaway `campushub_pytest` container);
`qa_common.py` and `spike.sh` refuse Railway and Vercel URLs. Synthetic
accounts only (`CAMPUSHUB_SEED_SKIP_PRIVATE=1`; no private lists on this
machine either).

**The staging benchmark the brief asks for is still BLOCKED** — there is no
staging deployment. This phase reproduced the October workload locally, found
**no performance regression in the code since 19 Oct**, measured what the
QA-18 overload settings do under a spike, and made the per-worker pool
configurable so workers and pool can be sized together. The absolute numbers
below are this laptop's, not a capacity claim (see "Why these numbers are not
capacity").

## Setup

| Item | Value |
|---|---|
| Host | Intel Core Ultra 5 125H (18 threads), 15.4 GB, Windows 11; Docker Desktop VM 18 CPUs / 8 GB. Load generator on the same machine. |
| Database | PostgreSQL 16 (throwaway container), database `qa_load`: migrated from empty, demo seed (1,685 students), scaled with `tools/scale_dataset.sql` to **10,000 students**, 9,334 mentor assignments, 2,698 enrolments, 21,566 stage rows — the October dataset (10,000 / 9,334 / 2,699 / 21,574). |
| API | The project's backend image (`campushub-backend`, Python 3.12, same pinned packages as `requirements.txt`) with this branch's `backend/app` mounted read-only, run as production runs it — `uvicorn app.main:app`, one process — on a private Docker network next to the database (0.27 ms per query round trip). |
| Load | `reports/qa/tools/loadtest.py` unchanged (October's tool): each virtual user signs in, then loops journeys with ~1 s think time; 85% students, 10% mentors, 4% coordinators, 1% registrar; ~8% of student iterations write. |
| New tools | `tools/run_series.sh` (ramp series), `tools/spike.sh` (spike + recovery), `tools/proc_sampler.py` (CPU/memory via `docker stats`; the October tool's `ps` sampling does not exist on Windows) |

A first series ran the API natively on Windows (Python 3.13) against the
database through Docker's port forwarding (1 ms per query): far slower, and
not like production. Kept for the record in `load-windows-native/`, not used
below.

## 1. No regression since 19 October (A/B)

The same 50-user run against the **19 Oct build** (`9d6e54c`, the code behind
the October report) and **this branch**, in identical containers on the same
database, one after the other:

| 50 users, 60 s | req/s | p50 | p95 | errors | CPU max |
|---|---:|---:|---:|---:|---:|
| 19 Oct build | 12.4 | 1.8 s | 5.1 s | 0.59% | 335% |
| This branch | 14.2 | 1.5 s | 5.4 s | 0.89% | 346% |

Within run-to-run noise. The dashboard redesign, the acting-HoD rule and
Phases C–E cost no measurable throughput.

## 2. Ramp (this branch, one process)

| Users | req/s | p50 | p95 | p99 | errors | CPU max | October (M2), same users |
|---:|---:|---:|---:|---:|---:|---:|---|
| 5 | 3.8 | 78 ms | 462 ms | 736 ms | 0% | 93% | 4.0 req/s, p95 353 ms |
| 10 | 7.8 | 77 ms | 394 ms | 629 ms | 0.34% | 114% | 8.6, p95 137 ms |
| 25 | 15.3 | 247 ms | 1.2 s | 1.9 s | 0.25% | 243% | 20.7, p95 236 ms |
| 50 | 13.0 | 1.6 s | 6.0 s | 7.9 s | 0.78% | 397% | 37.9, p95 483 ms |
| 100 | 12.1 | 4.6 s | 11.3 s | 17.6 s | 2.12% | 506% | 53.6, p95 1.4 s |

Saturation here begins between 10 and 25 users (~15 req/s); in October,
between 50 and 100. The "errors" include expected refusals (409 already
registered, 422 preference rules) and the October tool's coordinator persona
opening a round list that is not theirs (403) — same as October.

### Why these numbers are not capacity

At 100 users this machine spent ~5 cores for 12 req/s — about **0.4
core-seconds per request**; October's laptop spent ~0.055 for the same code
(the A/B above shows the code is not the difference). Docker Desktop's VM on
Windows, a laptop power plan and the load generator sharing the CPU all inflate
the cost of every request. Only a staging host shaped like production can say
how many students the portal holds.

## 3. Spike and recovery — what the QA-18 settings do

20 steady users throughout; after 30 s, **200 more arrive within 5 s** for
40 s. Recovery: from the spike's end until the health check *and* a signed-in
student dashboard both answer under 1 s, three times running.

| `MAX_IN_FLIGHT_REQUESTS` | off (0, today's default) | 40 | 80 |
|---|---:|---:|---:|
| Spike users: requests completed | 543 | 1,085 | 987 |
| Spike users: errors | 27% (mostly 30 s timeouts) | 62% (mostly instant 503 "busy") | 54% |
| Steady users: errors | **0.8%** | 11.3% | 6.4% |
| Steady users: p95 | 4.3 s | **2.0 s** | 2.1 s |
| **Recovery after the spike** | 39 s | 22 s | **6 s** |

October (one process, no shedding): recovery 88 s. Shedding turns slow
timeouts into quick "try again" answers and the portal recovers far sooner —
but it refuses requests from anyone, including users already mid-task, so
steady users see more refusals. **The limit is the owner's call**, to be set
from a staging run; it stays off until then. If it is switched on, the
frontend should treat a 503 with `Retry-After` as "busy, retrying" rather than
an error.

## 4. Workers and connection pool

Each worker process has its own pool (default 10 kept + 20 overflow), so the
database sees up to **workers × 30** connections. The pool was hard-coded; it
is now set with `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` (defaults unchanged, test
in `test_overload.py`).

| 100 users, 60 s | req/s | p95 | errors | CPU max | max DB connections possible |
|---|---:|---:|---:|---:|---:|
| 1 worker, pool 10+20 | 12.1 | 11.3 s | 2.1% | 506% | 30 |
| 4 workers, pool 10+20 | 18.9 | 9.3 s | 0.2% | 1,402% | 120 |
| 4 workers, pool 5+5 | 15.9 | 11.3 s | 1.3% | 1,052% | 40 |

More workers helped (CPU-bound here), and a much smaller pool per worker cost
little — this workload waits on CPU, not on connections. For production:
**workers × (DB_POOL_SIZE + DB_MAX_OVERFLOW) must stay under the database
plan's connection limit minus a reserve** for migrations and admin sessions
(e.g. a 100-connection plan: 4 workers × (10 + 10) = 80, leaving 20). Check
the Railway plan's limit before raising workers; PgBouncer only if the plan
and the session settings allow it.

## Proposed for the owner (not adopted)

From the brief, still proposals until approved: page-load p95 < 1 s, sign-in
p95 < 2 s, server errors < 0.5%, a peak of ~250 students arriving over two
minutes. **None can be judged on this machine**; all need the staging run.

## To run the staging benchmark (blocked)

1. A staging deployment shaped like production (Railway service + its own
   PostgreSQL, same plan) — never the live one.
2. Seed it synthetically (`CAMPUSHUB_SEED_SKIP_PRIVATE=1`, then
   `tools/scale_dataset.sql`).
3. Run the load generator from a *different* machine:
   `QA_BASE_URL=https://<staging>/api/v1 sh tools/run_series.sh "5 10 25 50 100 250"`, then
   `TAG=off sh tools/spike.sh` with shedding off, 40 and 80.
4. Read CPU and connections from Railway's metrics; compare with the table above.

## Evidence

`load/*.json` (per-endpoint latencies, errors, database samples), `load/*.cpu.json`
(CPU and memory per second), `load/spike-recovery-*.txt`, `load-windows-native/`
(the discarded first series).
