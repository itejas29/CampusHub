"""One-off AWS restore. Refuses to overwrite a nonempty application database."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
import tempfile

import boto3
import bcrypt
import psycopg
from psycopg import sql


def main():
    region = os.environ["AWS_REGION"]
    if "--schema-only" in sys.argv:
        env = os.environ.copy()
        env["SECRET_KEY"] = os.urandom(32).hex()
        subprocess.run(["alembic", "upgrade", "head"], env=env, check=True)
        print("Database migrations completed", flush=True)
        return
    s3 = boto3.client("s3", region_name=region)
    secrets = boto3.client("secretsmanager", region_name=region)

    def secret(arn):
        return json.loads(secrets.get_secret_value(SecretId=arn)["SecretString"])

    owner = secret(os.environ["AWS_DATABASE_SECRET_ARN"])
    app = secret(os.environ["APP_DATABASE_SECRET_ARN"])
    administrator = secret(os.environ["AWS_ADMIN_SECRET_ARN"])
    connection = dict(host=os.environ["POSTGRES_HOST"], port=5432,
                      dbname=os.environ["POSTGRES_DB"], user=owner["username"],
                      password=owner["password"], sslmode="require")
    with psycopg.connect(**connection) as db:
        existing = db.execute("SELECT count(*) FROM pg_tables WHERE schemaname='public'").fetchone()[0]
        if existing:
            raise RuntimeError("Target already has application tables; restore refused")

    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        bucket = os.environ["ARTIFACT_BUCKET"]
        for name in ("database.dump", "uploads.tar.gz", "manifest.json"):
            s3.download_file(bucket, "migration/" + name, str(folder / name))
        manifest = json.loads((folder / "manifest.json").read_text())
        env = os.environ.copy()
        # The migration runner imports production settings but never signs tokens.
        env["SECRET_KEY"] = os.urandom(32).hex()
        env.update(PGHOST=connection["host"], PGPORT="5432", PGDATABASE=connection["dbname"],
                   PGUSER=owner["username"], PGPASSWORD=owner["password"], PGSSLMODE="require")
        subprocess.run(["pg_restore", "--exit-on-error", "--single-transaction",
                        "--no-owner", "--no-acl", "--dbname", connection["dbname"],
                        str(folder / "database.dump")], env=env, check=True)
        # Migrate with the owner role before granting the web role DML access.
        subprocess.run(["alembic", "upgrade", "head"], env=env, check=True)

        with psycopg.connect(**connection) as db:
            for table, expected in manifest["table_counts"].items():
                count = db.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))).fetchone()[0]
                if count != expected:
                    raise RuntimeError(f"Row count differs for {table}: {count} != {expected}")
            files = db.execute("SELECT storage_key, checksum, size_bytes FROM files").fetchall()
            members = {}
            with tarfile.open(folder / "uploads.tar.gz", "r:gz") as archive:
                for member in archive:
                    if not member.isfile():
                        continue
                    key = str(PurePosixPath(member.name))
                    if key.startswith("/") or ".." in PurePosixPath(key).parts:
                        raise RuntimeError("Unsafe upload archive member")
                    members[key.removeprefix("./")] = member
                for key, checksum, size in files:
                    member = members.get(key)
                    if member is None:
                        raise RuntimeError(f"Missing upload for stored file: {key}")
                    data = archive.extractfile(member).read()
                    if len(data) != size or (checksum and hashlib.sha256(data).hexdigest() != checksum):
                        raise RuntimeError(f"Upload integrity check failed: {key}")
                    s3.put_object(Bucket=os.environ["S3_BUCKET_NAME"], Key=key, Body=data)
                    saved = s3.get_object(Bucket=os.environ["S3_BUCKET_NAME"], Key=key)["Body"].read()
                    if hashlib.sha256(saved).digest() != hashlib.sha256(data).digest():
                        raise RuntimeError(f"S3 verification failed: {key}")
            db.execute("UPDATE files SET storage_backend='s3'")
            admin = db.execute("SELECT u.id FROM users u JOIN user_roles r ON r.user_id=u.id "
                               "WHERE lower(u.email)=lower(%s) AND r.role='SUPER_ADMIN'",
                               (administrator["username"],)).fetchone()
            if admin is None:
                raise RuntimeError("The selected existing administrator was not found")
            hashed = bcrypt.hashpw(administrator["password"].encode(), bcrypt.gensalt()).decode()
            db.execute("UPDATE users SET hashed_password=%s, must_change_password=true, "
                       "sessions_valid_after=now() WHERE id=%s", (hashed, admin[0]))
            db.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                sql.Identifier(app["username"]), sql.Literal(app["password"])))
            role = sql.Identifier(app["username"])
            db.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(connection["dbname"]), role))
            db.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role))
            db.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}").format(role))
            db.execute(sql.SQL("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}").format(role))
            db.execute(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}").format(role))
            db.execute(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {}").format(role))
        print(json.dumps({"restore": "verified", "table_counts": manifest["table_counts"],
                          "uploaded_files_verified": len(files)}), flush=True)


if __name__ == "__main__":
    main()
