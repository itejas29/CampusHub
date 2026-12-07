"""One-off owner task to create an isolated sample database without copying data.

Run with the migration role, DEMO_DATABASE_SECRET_ARN, and existing RDS owner
secret in AWS_DATABASE_SECRET_ARN. Runtime demo tasks never receive the owner
secret or this role. All credentials stay in the task and Secrets Manager.
"""
from __future__ import annotations

import json
import os

import boto3
import psycopg
from psycopg import sql


def main() -> None:
    sm = boto3.client('secretsmanager', region_name=os.environ['AWS_REGION'])
    def secret(name):
        return json.loads(sm.get_secret_value(SecretId=os.environ[name])['SecretString'])
    owner = secret('AWS_DATABASE_SECRET_ARN')
    demo = secret('DEMO_DATABASE_SECRET_ARN')
    app = secret('APP_DATABASE_SECRET_ARN')
    assert demo['username'] == 'campushub_demo'
    def connect(credentials, database):
        return psycopg.connect(host=os.environ['POSTGRES_HOST'], port=5432, dbname=database,
                               user=credentials['username'], password=credentials['password'],
                               sslmode='require', connect_timeout=15, autocommit=True)
    with connect(owner, 'postgres') as conn:
        if not conn.execute('SELECT 1 FROM pg_roles WHERE rolname=%s', (demo['username'],)).fetchone():
            conn.execute(sql.SQL('CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD {}').format(sql.Identifier(demo['username']), sql.Literal(demo['password'])))
        if not conn.execute('SELECT 1 FROM pg_database WHERE datname=%s', ('campushub_demo',)).fetchone():
            conn.execute('CREATE DATABASE campushub_demo')
        conn.execute('REVOKE CONNECT ON DATABASE campushub FROM PUBLIC')
        conn.execute(sql.SQL('GRANT CONNECT ON DATABASE campushub TO {}').format(sql.Identifier(app['username'])))
        conn.execute('REVOKE ALL ON DATABASE campushub_demo FROM PUBLIC')
        conn.execute('GRANT CONNECT, CREATE, TEMPORARY ON DATABASE campushub_demo TO campushub_demo')
    with connect(owner, 'campushub_demo') as conn:
        conn.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
        conn.execute('GRANT USAGE, CREATE ON SCHEMA public TO campushub_demo')
    with connect(demo, 'campushub_demo') as conn:
        assert conn.execute('SELECT current_database()').fetchone()[0] == 'campushub_demo'
    try:
        connect(demo, 'campushub').close()
    except psycopg.OperationalError as exc:
        if 'permission denied for database' not in str(exc):
            raise
    else:
        raise RuntimeError('Isolation failed: demo credentials can connect to live database')
    with connect(app, 'campushub') as conn:
        count = conn.execute('SELECT count(*) FROM users').fetchone()[0]
    print(json.dumps({'demo_database_ready': True, 'demo_blocked_from_live_database': True,
                      'live_application_connects': True, 'live_user_count': count}))


if __name__ == '__main__':
    main()
