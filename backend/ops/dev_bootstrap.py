"""Migrate/seed an explicitly isolated development database; never reset it."""
from __future__ import annotations
import os
import subprocess
import sys
from sqlalchemy.engine import make_url
from app.core.config import settings


def assert_isolated() -> None:
    url = make_url(settings.sqlalchemy_url)
    if (settings.ENVIRONMENT not in ('development', 'staging')
            or settings.AWS_DATABASE_SECRET_ARN
            or url.host not in ('postgres', 'localhost', '127.0.0.1', '::1')
            or url.database not in ('campushub_dev', 'campushub_stage')
            or settings.STORAGE_BACKEND != 'local'):
        raise RuntimeError('Refusing to bootstrap a database outside isolated development/staging.')


def main() -> None:
    assert_isolated()
    subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], check=True)
    env = {**os.environ, 'CAMPUSHUB_SEED_SYNTHETIC': '1', 'CAMPUSHUB_SEED_SKIP_PRIVATE': '1'}
    subprocess.run([sys.executable, '-m', 'app.seed.run'], env=env, check=True)
    os.execv(sys.executable, [sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '0.0.0.0', '--port', '8000'])


if __name__ == '__main__':
    main()
