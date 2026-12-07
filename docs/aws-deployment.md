# AWS backend and Vercel frontend

The backend runs in AWS account `467894634190`, region `ap-south-1`, in the
`campushub-live` CloudFormation stack. The frontend stays in the existing Vercel
project `campus-hub`, at `https://campus-hub-orcin-nine.vercel.app`.

The backend uses ECS Express Mode for managed HTTPS ingress, private RDS
PostgreSQL, private versioned S3 document storage, Secrets Manager, and encrypted
CloudWatch logs. The account's Free plan requires a single database instance and
one day of automated backup retention. Free-plan compatibility does not mean
the account has unlimited free usage: credit and plan limits still apply.

The initial migration uses the local `campushub_postgres-data` and
`campushub_uploads-data` Docker volumes. The source has 57 tables, 1,804 users,
and 718 recorded uploads. Every recorded upload was checked against its stored
size and SHA-256 checksum before transfer. The restore checks every table's row
count and verifies each copied object by reading it back from S3. Source backups
are stored privately under `migration/` in the stack's artifact bucket.

The existing administrator is `admin@campushub.example.com`. Its shared demo
password is replaced during migration; the temporary password is stored in the
secret identified by the stack output `AdministratorLoginSecret`. The first
sign-in requires a password change. Other demo accounts are disabled. All
existing non-demo accounts retain their records and passwords.

The web container uses a separate database role with data permissions. Only the
one-off migration task can read database-owner credentials. New physical
database connections retrieve the current credential from Secrets Manager.
Neither service uses static AWS access keys. The API never seeds the database
or applies schema changes while starting.

## Update the backend

After authenticating the AWS CLI with short-lived credentials for this account,
run `bash infra/aws/deploy.sh`. Docker must be running. The script builds an
amd64 image, pushes it to the stack's private ECR repository, applies migrations
as a separate Fargate task, checks its exit code, and updates the API through
CloudFormation. It does not re-import the original database or uploads.

The previous GitHub deployment workflow has been disabled and removed from the
source tree, and its unused deployment token has been deleted. Normal CI remains
enabled. No cloud build quota is required.

## Frontend routing

The browser uses `/api/v1` on its own Vercel origin. The Vercel rewrite forwards
`/api/*` to the HTTPS ECS endpoint before the SPA fallback. This also keeps
protected file URLs and signed image links on the correct API route.

Set `VITE_API_BASE_URL=/api/v1` and `VITE_DEMO_MODE=false` when building the
frontend. These variables are public build configuration and contain no secrets.

## Recovery and operations

Retrieve resource names from CloudFormation outputs instead of guessing them.
API and migration logs are under `/campushub/campushub-live/api`. Failed
migrations must be investigated before any traffic change. The initial restore
refuses a destination that already has application tables.

The database has deletion protection. The database, documents, encryption key,
and secrets are retained if a successfully created stack is deleted. Deleting
the stack is therefore not a complete data-removal operation.

The stopped Railway application and database services have been removed. The
old detached `postgres-volume` is retained as an offline recovery copy because
the expired trial prevented inspecting its contents. The site does not use it.

The previous Vercel Git link targeted `itejas29/campus-hub`, while this workspace
uses `itejas29/CampusHub`. That stale link was disconnected so a push to the old
repository cannot replace the verified production build. Commit the deployment
changes before reconnecting the intended repository for automatic builds.


## Public demo logins

The live login page links to `https://campus-hub-demo.vercel.app`, a separate
Vercel project. It offers one-click Student, Faculty/Mentor, HoD, Coordinator,
Department Admin, Club Admin and Super Admin logins. All sample accounts use
`Campus@123`; the live administrator keeps its private password.

The separate `campushub-demo` CloudFormation stack uses service `demo` in the
existing ECS cluster, database `campushub_demo` on the existing RDS instance,
a separate database role, JWT key, IAM roles and private document bucket.
The demo database role cannot connect to the live database. Browser sessions
are separated by origin, and the live API rejects demo JWTs.

`infra/aws/demo-stack.json` captures the deployed demo resources for this
account. Create with `DeployApi=false`, run `ops.aws_demo_init` once with the
migration role and a temporary grant to read the demo database secret, then run
the stack's `SeedTask` and check its exit code before setting `DeployApi=true`.
Remove the temporary migration-role grant after initialization. Never run this
seed against the live database. `CAMPUSHUB_SEED_SYNTHETIC=1` excludes private
student lists and real faculty identities; it provides a fictional HoD and
sample mentors. The web service does not seed or migrate at startup.

Live frontend build: `VITE_DEMO_MODE=false`,
`VITE_DEMO_PORTAL_URL=https://campus-hub-demo.vercel.app`.
Demo frontend build: `VITE_DEMO_MODE=true`,
`VITE_LIVE_PORTAL_URL=https://campus-hub-orcin-nine.vercel.app`.
Both use `VITE_API_BASE_URL=/api/v1`, with each Vercel project's `/api/*` rewrite
pointing to its respective ECS service. `?demo=` accepts only the published
sample account roster and signs in directly; it also switches a previous demo
session to the selected role. Passwords are never put in the URL.

For a source deployment of the demo frontend, run Vercel from `frontend/` with
`--local-config vercel.demo.json` and explicitly select project `campus-hub-demo`.
The normal `frontend/vercel.json` routes to the live API and belongs to project
`campus-hub`. Do not use that routing file for a demo deployment.
