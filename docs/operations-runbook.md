# Operations runbook

## Environment boundaries

Use `make dev-up` for the isolated PostgreSQL 18 and malware-scanner stack, then `cd frontend && npm run dev`. Development uses a separate Docker project, database volume and uploads volume. It seeds synthetic records. The pre-existing `campushub-postgres` container and its data must remain untouched.

For a second local staging environment, set `CAMPUSHUB_STAGE_PROJECT=campushub-stage`, `CAMPUSHUB_STAGE_DATABASE=campushub_stage`, `CAMPUSHUB_STAGE_DATABASE_PORT=15433`, `CAMPUSHUB_STAGE_API_PORT=8001`, `CAMPUSHUB_STAGE_FRONTEND_PORT=5174`, and `CAMPUSHUB_STAGE_ENVIRONMENT=staging` before starting `compose.isolated.yml`. Start its frontend with `CAMPUSHUB_DEV_API_URL=http://127.0.0.1:8001 npm run dev -- --port 5174`.

Never put a live database URL, live AWS database-secret ARN or live storage credentials in these stacks. Normal development ignores old production frontend API variables. Vercel previews return an unavailable API response until a separate HTTPS staging API is configured; they must never fall back to the live API. Local capacity measurements are not AWS capacity guarantees.

## Incident and rollback

1. Identify the affected environment and deployment SHA. Check `/health` (process) and `/ready` (database) separately. Do not paste request tokens, signed links or student records into public tickets.
2. Inspect aggregate request status/duration and database connection/storage/CPU metrics. Check recent deployments and service events. Keep diagnostic exports private and limit access.
3. If a deployment caused the incident, roll back to a previously healthy backend image and frontend deployment. Check migration compatibility first; never downgrade a database blindly or restore over live data to undo an application change.
4. Verify login, scoped student access, document upload/download and internship workflows. Record the incident timeline, affected functions, recovery evidence and follow-up fixes.

## Backup and restore rehearsal

Live RDS is currently configured with one-day automated backup retention under the account plan. Additional snapshot automation, backup-age alarms and a restore drill must be activated and verified in AWS before claiming recovery readiness. S3 versioning alone is not a verified document recovery process.

For every rehearsal:

1. Record the available snapshot identifier, creation time, encryption-key availability and source database. Confirm a recent available snapshot rather than a successful `CreateDBSnapshot` request alone.
2. Restore to a uniquely named temporary database in an isolated security group. Disable application jobs and all outbound notifications; do not attach the live application service or expose the database publicly.
3. With read-only queries, compare schema revision, counts and aggregate integrity fingerprints to the captured backup reference. Validate relationships and representative document metadata without publishing personal records. Verify a sample of document versions from an isolated bucket/copy.
4. Record restore start, ready time, validation time, observed recovery point and measured recovery time. Define RPO/RTO commitments only after repeated evidence and college agreement.
5. Delete only resources tagged for that rehearsal after recording evidence. Preserve the source snapshot and any failed recovery evidence. Never delete the live database, bucket, KMS key or backups as cleanup.

## Malware-scanning activation

Local isolated development scans uploads through ClamAV before storing bytes. The image requires amd64 emulation on Apple silicon; wait for scanner health and allow signature updates.

AWS uses the separate `campushub-document-scanner` stack: a private ClamAV daemon, an encrypted S3-event queue, and an independent version-aware worker. The queue consumer runs at most two workers without reserving Lambda concurrency. Only the worker can write `CampusHubMalwareScanStatus` tags. It cannot access the application database or secrets, and the daemon has no task IAM role.

Before activation, scan every existing current object and check successful result tags. Never mark content clean manually. Keep document keys and version history. Configure the live bucket's notification to the scan queue, preserving unrelated notifications. Enable `MALWARE_SCAN_MODE=s3scanner`, grant the application read-only tag access, and enforce a bucket-policy deny on `GetObject`/`GetObjectVersion` unless the exact version is marked `NO_THREATS_FOUND`; exempt only the trusted worker role. The application role must not gain tagging rights.

Test a clean file, a harmless standard EICAR test document in isolated staging, pending content, scan failures, and direct presigned object reads. Failed, unscanned or unsupported uploads must not create a document row or become downloadable. SQS partial failures retry only the failed messages; exhausted retries enter the encrypted failure queue. Investigate worker-failure alarms and queue age promptly.

The upload request waits a bounded time for a verdict. A slow or unavailable scanner returns a retryable error and removes the unaccepted object instead of storing a pending document record. Monitor this under realistic document sizes before setting a college service target.

## Alert verification

Send operational alerts to the private owner contact configured in AWS. The owner must confirm any SNS email subscription. Test delivery using an isolated alarm state or a staging probe failure; do not deliberately stop the live database. Confirm receipt and recovery notification, record the time and verify escalation to the backup engineer. Monitor availability, probe failure, request errors/latency, database storage/connections and backup age. Configuration without a confirmed delivery test is not a working alert system.

## Change control

The intended live branch is `master`. Require a pull request, an approving teammate review, current passing CI/release checks and resolved conversations; disable force pushes and deletion, including for administrators. Protect the branch after the hardening change is reviewed and released so that the owner cannot bypass the same checks. GitHub protection and AWS activation are separate tasks; confirm their actual remote state before reporting completion.

## Staging limitations

AWS staging contains synthetic SQLite records and local uploads on one task. Redeploying resets them; it is an acceptance-test environment, not durable college storage or a PostgreSQL capacity benchmark. It uses separate signing and gateway secrets and has no live data role or database access. Only the server-side Vercel preview proxy holds the gateway key. Keep previews protected by Vercel Authentication. Never expose the key in a `VITE_` variable.

Vercel's function request-size limit applies to preview uploads (approximately 4.5 MB); the production external API rewrite retains the backend's 15 MB upload limit. Validate large-document behaviour against an approved isolated API test harness as well as the preview UI.
