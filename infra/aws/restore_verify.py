"""Read-only RDS snapshot verification, executed inside an isolated ECS task.

Uses the application secret only inside AWS. Never logs rows, object keys,
credentials, file contents or personal identifiers.
"""
from __future__ import annotations
import hashlib
import json
import os

import boto3
import psycopg
from botocore.config import Config


def main():
    host = os.environ['RESTORE_HOST']
    if not host.startswith('campushub-restore-drill-') or not host.endswith('.rds.amazonaws.com'):
        raise RuntimeError('Refusing a target outside the isolated restore drill.')
    config = Config(connect_timeout=3, read_timeout=10, retries={'mode':'standard','total_max_attempts':2})
    secret = json.loads(boto3.client('secretsmanager',config=config).get_secret_value(
        SecretId=os.environ['APPLICATION_DATABASE_SECRET'])['SecretString'])
    s3 = boto3.client('s3',config=config)
    with psycopg.connect(host=host, dbname='campushub', user=secret['username'], password=secret['password'],
                         sslmode='require', connect_timeout=5,
                         options='-c default_transaction_read_only=on -c statement_timeout=10000') as db:
        if db.execute('SHOW transaction_read_only').fetchone()[0] != 'on':
            raise RuntimeError('Read-only transaction enforcement failed.')
        counts = {}
        # Fixed identifiers, never interpolated from requests or environment.
        for table in ('users','students','faculty','internship_enrollments','files'):
            from psycopg import sql
            counts[table] = db.execute(sql.SQL('SELECT count(*) FROM {}').format(sql.Identifier(table))).fetchone()[0]
        revision = db.execute('SELECT version_num FROM alembic_version').fetchone()[0]
        orphaned = db.execute('''SELECT
            (SELECT count(*) FROM students s LEFT JOIN users u ON u.id=s.user_id WHERE u.id IS NULL),
            (SELECT count(*) FROM internship_enrollments e LEFT JOIN students s ON s.id=e.student_id WHERE s.id IS NULL),
            (SELECT count(*) FROM internship_enrollments e LEFT JOIN faculty f ON f.id=e.mentor_faculty_id
                WHERE e.mentor_faculty_id IS NOT NULL AND f.id IS NULL)''').fetchone()
        assert all(value == 0 for value in orphaned), 'Restored foreign-key integrity check failed.'
        assert counts['users'] > 0 and counts['students'] > 0, 'Expected restored records are missing.'
        checked = 0
        for key, checksum in db.execute('SELECT storage_key,checksum FROM files WHERE checksum IS NOT NULL ORDER BY id LIMIT 10'):
            response = s3.get_object(Bucket=os.environ['DOCUMENTS_BUCKET'],Key=key)
            digest = hashlib.sha256()
            for block in response['Body'].iter_chunks(chunk_size=65536):
                digest.update(block)
            assert digest.hexdigest() == checksum, 'Stored document checksum differs from the restored reference.'
            checked += 1
    print(json.dumps({'restored_counts':counts,'schema_revision':revision,
                      'orphan_counts':list(orphaned),'documents_verified':checked,
                      'transaction_read_only':True,'live_database_modified':False}),flush=True)


if __name__ == '__main__':
    main()
