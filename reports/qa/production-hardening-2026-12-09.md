# Production hardening — 9 December 2026

Scope: priorities 2–6 authorized by the owner. Testing account passwords and first-login policy are explicitly excluded. Baseline: master 5cd6285. This is engineering evidence, not college approval or an external certification.

## Initial findings (before remediation)

| ID | Severity | Confirmed evidence | Expected / impact | Regression / remedy |
|---|---|---|---|---|
| PH-01 | High | `npm run dev` launches `dev-live.mjs`, which sets the production API target. | Everyday development must not mutate live college records. | Force isolated local defaults and test refusal of remote targets. |
| PH-02 | High | GitHub branch-protection GET returns 404, “Branch not protected”. | Production changes require review and passing checks; direct/forced pushes are currently possible. | Enable administrator-enforced PR reviews/checks after the reviewed hardening release. |
| PH-03 | Medium | Live HTTP response has `Content-Security-Policy-Report-Only` only. | A violation is reported but does not block execution. | Build-generated script hashes, enforced CSP, production-browser violation tests. |
| PH-04 | High | All four upload paths call `save_upload`; it checks size/type/signature but invokes no malware scanner. | Stored untrusted files must remain unavailable until a trusted scanner clears them. | Independent queued S3/ClamAV scanning with trusted result tags; pending/infected/failure regression tests. |
| PH-05 | High — reproduced | Generic student list/detail require only `students:read`; department scope is absent. Full profile has separate scope checks. Synthetic HoD cross-department list and unrelated faculty detail tests both failed before the fix (HTTP 200). | A generic detail endpoint must not bypass profile privacy. | Reproduce with synthetic cross-department HoD/faculty, then share scope policy. |

## Verification boundaries

AWS access was restored through the newly connected AWS Core entry. A private RDS restore and document checksum verification passed; the alert subscription was confirmed and controlled ALARM/recovery emails were delivered. Independent cloud malware scanning and protected synthetic staging passed the checks below. Full production quarantine is enabled only after the application release is verified. College UAT signatures, data authorization, retention approval and commercial acceptance require human sign-off and must not be pre-marked approved.

## Evidence and final status

Full backend regression: 1,226 SQLite tests passed (12 PostgreSQL-specific skips) and all 1,238 PostgreSQL 18 tests passed. All 34 browser journeys passed, including network-interruption session recovery. Strict production-build CSP browser checks: 3 passed. Node configuration/proxy guards: 13 passed. Dependency audits: no known Python vulnerabilities and zero npm advisories. Additional scanner/staging tests are recorded separately before release. No load test may target the live API or the live database. No source-controlled report may contain student names, credentials, database dumps, signed URLs or tokens.


## AWS checks performed before release

- A private PostgreSQL 18.3 clone restored from `rds:campushub-live-postgres-2026-12-08-19-11` passed a read-only verification: 468 users, 425 student profiles, 41 faculty profiles, 100 internship enrollments and 141 file rows; no orphan relationships; all 10 sampled S3 document SHA-256 checks matched. Migration revision: `0023_student_group_code`. The verification task exited 0 on 9 December, 04:01:32 UTC. The temporary clone was then scheduled for deletion; the source database and snapshots were preserved. These timestamps do not establish a contractual recovery-time objective.
- The operations subscription is confirmed. A controlled test alarm entered ALARM and returned to OK; both SNS actions succeeded and both email messages arrived. Availability probes run every minute. Daily manual snapshots retain seven days, alongside the existing one-day automated retention. The first scheduled-purpose snapshot, `campushub-scheduled-2026-12-09`, became available.
- The independent private ClamAV worker scanned all 859 existing current S3 objects; separate tag verification found 859 clean results. A clean test upload passed and the standard harmless EICAR test was detected. A temporary bucket policy allowed clean content (HTTP 200) and denied the detected object (403). Both test object versions were removed. Application-wide quarantine is a separate release activation step.
- Protected Vercel preview performed a real synthetic student login through the server-side staging proxy (POST 200), then loaded internship and profile pages with zero observed CSP violations. The staging API rejects requests without its private gateway key (403); health and readiness remain probe-accessible. No production records were copied into staging.
- CI passed static checks, both database suites, browser flows, security regressions, infrastructure checks and dependency audits on commit `2e97bcd`.

## Controlled capacity evidence

Only the isolated, quarter-vCPU AWS staging task with synthetic SQLite data was load-tested. At 10 virtual users, dashboard p95 was 1,302 ms; at 25, dashboard p95 rose to 7,310 ms. All sampled requests, writes and recovery probes returned HTTP 200. After the 25-user spike, dashboard recovery measured 80 ms. The high spike latency is a capacity limitation to resolve against the college's agreed workload; it is not a production PostgreSQL capacity certification. The sanitized endpoint aggregates are in `aws-staging-load-10.json` and `aws-staging-load-25.json`. No load traffic targeted live records.

## Human acceptance still required

College representatives must execute and sign the acceptance checklist, approve data authority and retention, nominate the support backup and agree expected concurrency and response times. The repository security review and regression tests are engineering checks, not an independent paid security assessment. Shared testing passwords remain unchanged at the owner's explicit request and must be addressed before a paid production launch.
