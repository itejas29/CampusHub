"""Check a deployment's settings before real people use it — without showing them.

    python -m app.seed.check_production_config               # the demo deployment
    python -m app.seed.check_production_config --real-users  # before real students

Run it in the AWS maintenance task with the deployment settings. Each line says PASS,
WARN or FAIL and why; no setting's value is ever printed, so the output can be
pasted into a ticket. Exits 1 if anything FAILs. It reads settings only: it
connects to nothing and changes nothing.

`--real-users` is for the switch from the demo to real students: demo accounts
then must be off, and so must anything that could put demo data into a real
database.
"""
from __future__ import annotations

import argparse
import os
import sys

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
_DEV_MARKERS = ("dev-only", "change-me", "changeme", "secret", "insecure")


def check(settings, env: dict[str, str], *, real_users: bool = False) -> list[tuple[str, str, str]]:
    """(level, setting, reason) for each check. Never includes a value."""
    out: list[tuple[str, str, str]] = []

    def add(level, name, reason):
        out.append((level, name, reason))

    production = settings.ENVIRONMENT == "production"
    add(PASS if production else FAIL, "ENVIRONMENT",
        "production" if production else
        "is not 'production': API docs stay public and the secret is not enforced")

    key = settings.SECRET_KEY or ""
    weak = (len(key) < 32 or len(set(key)) < 10
            or any(marker in key.lower() for marker in _DEV_MARKERS))
    add(FAIL if weak else PASS, "SECRET_KEY",
        "too short, too repetitive or a development value: anyone could sign tokens"
        if weak else "long and random-looking (value not shown)")

    add(FAIL if settings.DEBUG else PASS, "DEBUG",
        "on: errors may expose internals" if settings.DEBUG else "off")

    if settings.DEMO_MODE:
        add(FAIL if real_users else WARN, "DEMO_MODE",
            "on: demo accounts with the published password can sign in"
            + (" — switch it off before real students use the portal" if not real_users else ""))
    else:
        add(PASS, "DEMO_MODE", "off: demo accounts refused, the seed refuses to run")

    seed_on_start = env.get("SEED_ON_START", "false").lower() == "true"
    if seed_on_start:
        add(FAIL if real_users else WARN, "SEED_ON_START",
            "true: the container reseeds demo data at start (refused only while DEMO_MODE is off)")
    else:
        add(PASS, "SEED_ON_START", "not set to true")

    origins = settings.cors_origins
    if any(o == "*" for o in origins):
        add(FAIL, "BACKEND_CORS_ORIGINS", "contains '*': any site may call the API with credentials")
    elif any(not o.startswith("https://") for o in origins):
        add(WARN, "BACKEND_CORS_ORIGINS", "lists a non-https origin")
    else:
        add(PASS, "BACKEND_CORS_ORIGINS", f"{len(origins)} https origin(s)")
    regex = settings.BACKEND_CORS_ORIGIN_REGEX or ""
    if regex and (not (regex.startswith("^") and regex.endswith("$")) or ".*" in regex):
        add(FAIL, "BACKEND_CORS_ORIGIN_REGEX",
            "not anchored at both ends, or contains '.*': other sites (any Vercel app) could match")
    else:
        add(PASS, "BACKEND_CORS_ORIGIN_REGEX", "unset or anchored to the project" if regex else "unset")

    if settings.STORAGE_BACKEND == "s3":
        add(FAIL if settings.S3_PUBLIC_BASE_URL else PASS, "S3_PUBLIC_BASE_URL",
            "set: stored documents become readable without sign-in (security invariant 2)"
            if settings.S3_PUBLIC_BASE_URL else "empty: documents only through the authorised route")
    else:
        add(WARN, "STORAGE_BACKEND",
            "local: uploads live on the server's own disk — lost on redeploy unless it is a volume")

    scan_mode = getattr(settings, "MALWARE_SCAN_MODE", "disabled")
    add(FAIL if scan_mode == "disabled" else PASS, "MALWARE_SCAN_MODE",
        "disabled: uploads are not malware-scanned" if scan_mode == "disabled" else "enabled; scanner health must also be verified")

    url = settings.sqlalchemy_url
    add(PASS if url.startswith("postgresql") else FAIL, "DATABASE_URL",
        "PostgreSQL" if url.startswith("postgresql") else "not PostgreSQL (value not shown)")

    add(PASS if settings.DB_STATEMENT_TIMEOUT_MS > 0 else WARN, "DB_STATEMENT_TIMEOUT_MS",
        "a runaway query is cancelled" if settings.DB_STATEMENT_TIMEOUT_MS > 0
        else "0: a runaway query can hold a connection indefinitely")

    workers = int(env.get("WEB_CONCURRENCY", "1") or 1)
    per_worker = settings.DB_POOL_SIZE + settings.DB_MAX_OVERFLOW
    add(PASS, "DB pool", f"up to {workers} worker(s) x {per_worker} = {workers * per_worker} "
        "connections — must fit the database plan's limit, with a reserve")

    add(PASS, "MAX_IN_FLIGHT_REQUESTS",
        "off (no load shedding)" if not settings.MAX_IN_FLIGHT_REQUESTS
        else f"sheds load above {settings.MAX_IN_FLIGHT_REQUESTS} requests")

    if settings.SCORE_REAL_FACULTY:
        add(WARN, "SCORE_REAL_FACULTY",
            "on: real faculty are scored — only once the portal runs on real activity")
    else:
        add(PASS, "SCORE_REAL_FACULTY", "off: real faculty are not scored on demo data")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--real-users", action="store_true",
                        help="check for real students: demo accounts and seeding must be off")
    args = parser.parse_args(argv)
    try:
        from app.core.config import settings
    except Exception as exc:  # noqa: BLE001 — the settings refusing to load is itself the answer
        print(f"FAIL  settings: refused to load — {type(exc).__name__}: "
              f"{str(exc).splitlines()[0][:160]}")
        return 1
    results = check(settings, dict(os.environ), real_users=args.real_users)
    for level, name, reason in results:
        print(f"{level:4}  {name}: {reason}")
    failed = sum(1 for level, *_ in results if level == FAIL)
    warned = sum(1 for level, *_ in results if level == WARN)
    print(f"\n{failed} failed, {warned} warning(s)"
          + (" — for real students" if args.real_users else " — demo deployment"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
