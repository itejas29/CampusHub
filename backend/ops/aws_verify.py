"""Verify the deployed application, restoring the admin handoff state afterward."""
import hashlib
import json
import os

import boto3
import httpx
import psycopg


def main():
    region = os.environ["AWS_REGION"]
    secrets = boto3.client("secretsmanager", region_name=region)
    read_secret = lambda arn: json.loads(secrets.get_secret_value(SecretId=arn)["SecretString"])
    owner = read_secret(os.environ["AWS_DATABASE_SECRET_ARN"])
    administrator = read_secret(os.environ["AWS_ADMIN_SECRET_ARN"])
    db = psycopg.connect(host=os.environ["POSTGRES_HOST"], dbname="campushub",
                         user=owner["username"], password=owner["password"],
                         sslmode="require", autocommit=True)
    admin_id, original_flag = db.execute(
        "SELECT id,must_change_password FROM users WHERE email=%s",
        (administrator["username"],)).fetchone()
    file_id, checksum = db.execute("SELECT id,checksum FROM files ORDER BY id LIMIT 1").fetchone()
    new_file_id = None
    cleanup_key = None
    checks = {}
    db.execute("UPDATE users SET must_change_password=false WHERE id=%s", (admin_id,))
    try:
        with httpx.Client(base_url=os.environ["VERIFY_BASE_URL"], timeout=45) as client:
            config = client.get("/api/v1/auth/config")
            config.raise_for_status()
            assert config.json()["demo_mode"] is False
            checks["production_config"] = config.status_code
            login = client.post("/api/v1/auth/login", json={"email":administrator["username"],
                                                          "password":administrator["password"]})
            login.raise_for_status()
            token = login.json()["tokens"]["access_token"]
            headers = {"Authorization":"Bearer " + token}
            checks["administrator_login"] = login.status_code
            for path in ["/auth/me", "/dashboard/admin", "/students?page_size=1", "/faculty?page_size=1"]:
                response = client.get("/api/v1" + path, headers=headers)
                response.raise_for_status()
                checks[path] = response.status_code
            original = client.get(f"/api/v1/files/{file_id}/download", headers=headers)
            original.raise_for_status()
            assert hashlib.sha256(original.content).hexdigest() == checksum
            assert "no-store" in original.headers.get("cache-control", "")
            checks["migrated_document_checksum"] = "matched"
            refused = client.get(f"/api/v1/files/{file_id}/download")
            assert refused.status_code in (401, 403)
            checks["anonymous_document_denied"] = refused.status_code
            payload = b"%PDF-1.4\n% CampusHub AWS deployment verification\n%%EOF\n"
            uploaded = client.post("/api/v1/files", headers=headers,
                                   files={"file":("aws-migration-verification.pdf",payload,"application/pdf")},
                                   data={"category":"OTHER"})
            uploaded.raise_for_status()
            new_file_id = uploaded.json()["id"]
            cleanup_key = db.execute("SELECT storage_key FROM files WHERE id=%s", (new_file_id,)).fetchone()[0]
            downloaded = client.get(f"/api/v1/files/{new_file_id}/download",headers=headers)
            downloaded.raise_for_status()
            assert downloaded.content == payload
            checks["upload_and_download"] = "matched"
    finally:
        if new_file_id is not None:
            db.execute("DELETE FROM files WHERE id=%s", (new_file_id,))
        db.execute("UPDATE users SET must_change_password=%s,sessions_valid_after=now() WHERE id=%s",
                   (original_flag,admin_id))
        db.close()
        print(json.dumps({"checks":checks,"admin_handoff_restored":True,
                          "test_object_to_remove":cleanup_key}),flush=True)


if __name__ == "__main__":
    main()
