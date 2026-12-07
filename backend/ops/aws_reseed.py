"""One-off: replace the live database's contents with the default (real ICT) seed.

Run only through `.github/workflows/reseed-live.yml`, which asks for a typed
confirmation. Requested by the project owner on 7 Dec 2026 to show the real
ICT data (real faculty logins, roll-numbered students) on the live portal.

1. Backs up every table (CSV per table, one tar.gz) to the private documents
   bucket under `ops-backups/`, and checks the upload. Nothing is dropped if
   the backup fails.
2. Drops the application tables, as the database owner, keeping the schema so
   the web role's default privileges still apply to the new tables.
3. Runs the migrations and the seed (DEMO_MODE on for this process only; the
   seed refuses otherwise). The API keeps DEMO_MODE off.
4. Restores the registrar from the stack's administrator secret, as the
   original restore did.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import os
import subprocess
import tarfile

import bcrypt
import boto3
import psycopg
from psycopg import sql


def main() -> None:
    region = os.environ["AWS_REGION"]
    s3 = boto3.client("s3", region_name=region)
    secrets = boto3.client("secretsmanager", region_name=region)

    def secret(arn):
        return json.loads(secrets.get_secret_value(SecretId=arn)["SecretString"])

    owner = secret(os.environ["AWS_DATABASE_SECRET_ARN"])
    administrator = secret(os.environ["AWS_ADMIN_SECRET_ARN"])
    host, dbname = os.environ["POSTGRES_HOST"], os.environ["POSTGRES_DB"]
    connection = dict(host=host, port=5432, dbname=dbname, user=owner["username"],
                      password=owner["password"], sslmode=os.environ.get("POSTGRES_SSLMODE", "require"))

    # 1. Backup.
    with psycopg.connect(**connection) as db:
        tables = [row[0] for row in db.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")]
        buffer = io.BytesIO()
        counts = {}
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            for table in tables:
                data = io.BytesIO()
                with db.cursor().copy(sql.SQL("COPY {} TO STDOUT WITH CSV HEADER").format(
                        sql.Identifier(table))) as copy:
                    for chunk in copy:
                        data.write(chunk)
                counts[table] = db.execute(sql.SQL("SELECT count(*) FROM {}").format(
                    sql.Identifier(table))).fetchone()[0]
                info = tarfile.TarInfo(f"{table}.csv")
                info.size = data.tell()
                data.seek(0)
                archive.addfile(info, data)
            manifest = json.dumps({"tables": counts}).encode()
            info = tarfile.TarInfo("manifest.json")
            info.size = len(manifest)
            archive.addfile(info, io.BytesIO(manifest))
    payload = buffer.getvalue()
    key = f"ops-backups/pre-reseed-{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}.tar.gz"
    bucket = os.environ["S3_BUCKET_NAME"]
    s3.put_object(Bucket=bucket, Key=key, Body=payload)
    saved = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
    if hashlib.sha256(saved).digest() != hashlib.sha256(payload).digest():
        raise RuntimeError("Backup verification failed; nothing was dropped")
    print(json.dumps({"backup": key, "bytes": len(payload), "tables": counts}), flush=True)

    # 2. Drop the application tables (and any leftover enum types).
    with psycopg.connect(**connection) as db:
        for table in tables:
            db.execute(sql.SQL("DROP TABLE IF EXISTS {} CASCADE").format(sql.Identifier(table)))
        for (name,) in db.execute(
                "SELECT t.typname FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace "
                "WHERE n.nspname='public' AND t.typtype='e'").fetchall():
            db.execute(sql.SQL("DROP TYPE IF EXISTS {} CASCADE").format(sql.Identifier(name)))
    print("Dropped application tables", flush=True)

    # 3. Migrate and seed as the owner.
    env = os.environ.copy()
    env.update(
        # The engine signs in as the owner through AWS_DATABASE_SECRET_ARN, as
        # the schema-only migration does.
        SECRET_KEY=os.urandom(32).hex(),
        DEMO_MODE="true",
        CAMPUSHUB_SEED_SKIP_PRIVATE="1",
    )
    env.pop("CAMPUSHUB_SEED_SYNTHETIC", None)
    subprocess.run(["alembic", "upgrade", "head"], env=env, check=True)
    subprocess.run(["python", "-m", "app.seed.run"], env=env, check=True)

    # 4. The registrar from the stack's secret.
    with psycopg.connect(**connection) as db:
        email = administrator["username"].strip().lower()
        hashed = bcrypt.hashpw(administrator["password"].encode(), bcrypt.gensalt()).decode()
        row = db.execute("SELECT id FROM users WHERE lower(email)=%s", (email,)).fetchone()
        if row is None:
            row = db.execute(
                "INSERT INTO users (email, hashed_password, full_name, is_active, "
                "must_change_password, created_at, updated_at) "
                "VALUES (%s, %s, 'Registrar', true, true, now(), now()) RETURNING id",
                (email, hashed)).fetchone()
        else:
            db.execute("UPDATE users SET hashed_password=%s, must_change_password=true, "
                       "sessions_valid_after=now() WHERE id=%s", (hashed, row[0]))
        if db.execute("SELECT 1 FROM user_roles WHERE user_id=%s AND role='SUPER_ADMIN'",
                      (row[0],)).fetchone() is None:
            db.execute("INSERT INTO user_roles (user_id, role) VALUES (%s, 'SUPER_ADMIN')", (row[0],))
        students = db.execute("SELECT count(*) FROM students").fetchone()[0]
        faculty = db.execute("SELECT count(*) FROM faculty").fetchone()[0]
    print(json.dumps({"reseed": "done", "students": students, "faculty": faculty}), flush=True)


if __name__ == "__main__":
    main()
