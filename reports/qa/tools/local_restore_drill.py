"""Rehearse an isolated synthetic PG18 restore, never an AWS recovery claim."""
from __future__ import annotations
import datetime as dt
import json
from pathlib import Path
import subprocess
import tempfile
import time

import psycopg

from isolated_load import target_port

CONTAINER = 'campushub-dev-postgres-1'
URL = 'postgresql://campushub_dev:campushub_dev_password@127.0.0.1:15432/campushub_dev'
FINGERPRINT = '''SELECT
 (SELECT count(*) FROM students), (SELECT count(*) FROM faculty),
 (SELECT count(*) FROM internship_enrollments),
 (SELECT md5(string_agg(id::text || ':' || email, ',' ORDER BY id)) FROM users),
 (SELECT string_agg(version_num, ',' ORDER BY version_num) FROM alembic_version)'''


def main():
    backend = json.loads(subprocess.check_output(['docker','inspect','campushub-dev-backend-1']))[0]
    if target_port(backend) != 8000:
        raise RuntimeError('Refusing an unexpected development port.')
    database = json.loads(subprocess.check_output(['docker','inspect',CONTAINER]))[0]
    if database['Config']['Labels'].get('com.docker.compose.project') != 'campushub-dev':
        raise RuntimeError('Refusing a database outside isolated development.')
    binding = database['NetworkSettings']['Ports']['5432/tcp']
    if binding != [{'HostIp': '127.0.0.1', 'HostPort': '15432'}]:
        raise RuntimeError('Refusing an unexpected database binding.')
    target = 'campushub_restore_' + dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d%H%M%S')
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='campushub-synthetic-restore-') as work:
        archive = Path(work)/'synthetic.dump'
        # Keep the export transaction open until pg_dump consumes its snapshot.
        with psycopg.connect(URL) as source:
            source.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            snapshot = source.execute('SELECT pg_export_snapshot()').fetchone()[0]
            expected = source.execute(FINGERPRINT).fetchone()
            with archive.open('wb') as output:
                archive.chmod(0o600)
                subprocess.run(['docker','exec',CONTAINER,'pg_dump','-U','campushub_dev',
                    '-d','campushub_dev','-Fc','--no-owner','--snapshot='+snapshot], stdout=output, check=True)
        with psycopg.connect(URL, autocommit=True) as admin:
            from psycopg import sql
            admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(target)))
        try:
            with archive.open('rb') as source_dump:
                subprocess.run(['docker','exec','-i',CONTAINER,'pg_restore','-U','campushub_dev',
                    '-d',target,'--no-owner','--exit-on-error'], stdin=source_dump, check=True)
            with psycopg.connect(URL.rsplit('/',1)[0]+'/'+target) as restored:
                actual = restored.execute(FINGERPRINT).fetchone()
                if actual != expected:
                    raise RuntimeError('Restored snapshot integrity fingerprint differs.')
            print(json.dumps({'environment':'isolated-local-postgres18','restored':True,
                'snapshot_consistent':True,'fingerprint_matches':True,
                'elapsed_seconds':round(time.monotonic()-start,2),
                'scope':'schema, student/faculty/enrollment counts and user identity fingerprint; no S3 or AWS recovery assertion'}))
        finally:
            # Only the uniquely created synthetic restore target is removed.
            with psycopg.connect(URL, autocommit=True) as admin:
                admin.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(target)))


if __name__ == '__main__':
    main()
