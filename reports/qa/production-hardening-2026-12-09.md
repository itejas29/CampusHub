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

AWS access was restored through the newly connected AWS Core entry. A private RDS restore and document checksum verification passed; the alert subscription was confirmed and controlled ALARM/recovery emails were delivered. Independent cloud malware scanning and staging are being validated before activation. College UAT signatures, data authorization, retention approval and commercial acceptance require human sign-off and must not be pre-marked approved.

## Evidence and final status

Full backend regression: 1,226 SQLite tests passed (12 PostgreSQL-specific skips) and all 1,238 PostgreSQL 18 tests passed. All 34 browser journeys passed, including network-interruption session recovery. Strict production-build CSP browser checks: 3 passed. Node configuration/proxy guards: 13 passed. Dependency audits: no known Python vulnerabilities and zero npm advisories. Additional scanner/staging tests are recorded separately before release. No load test may target the live API or the live database. No source-controlled report may contain student names, credentials, database dumps, signed URLs or tokens.
