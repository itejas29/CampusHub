"""Ephemeral AWS staging: synthetic SQLite only, with no live data credentials."""
import os
from pathlib import Path
import subprocess
import sys
from app.core.config import settings


def assert_staging():
    if (settings.ENVIRONMENT != 'staging' or settings.AWS_DATABASE_SECRET_ARN
            or settings.DATABASE_URL != 'sqlite:////tmp/campushub-stage/campushub.db'
            or settings.STORAGE_BACKEND != 'local'
            or settings.LOCAL_STORAGE_DIR != '/tmp/campushub-stage/uploads'
            or len(settings.STAGING_ACCESS_KEY) < 32):
        raise RuntimeError('Refusing staging bootstrap outside the isolated synthetic environment.')


def main():
    assert_staging()
    Path('/tmp/campushub-stage/uploads').mkdir(parents=True,exist_ok=True)
    import app.models
    from app.db.base import Base
    from app.db.session import engine
    Base.metadata.create_all(engine)
    env = {**os.environ,'CAMPUSHUB_SEED_SYNTHETIC':'1','CAMPUSHUB_SEED_SKIP_PRIVATE':'1'}
    subprocess.run([sys.executable,'-m','app.seed.run'],env=env,check=True)
    os.execv(sys.executable,[sys.executable,'-m','uvicorn','app.main:app','--host','0.0.0.0','--port','8000'])


if __name__ == '__main__':
    main()
