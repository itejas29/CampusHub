from __future__ import annotations

from collections.abc import Generator

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.engine import make_engine


def engine_options(url: str, *, statement_timeout_ms: int | None = None) -> dict:
    """Pool and per-connection limits (QA-18). On PostgreSQL every connection
    carries `statement_timeout`, so a runaway query is cancelled by the server
    rather than holding a connection while requests queue behind it."""
    options: dict = {"pool_pre_ping": True, "pool_size": settings.DB_POOL_SIZE,
                     "max_overflow": settings.DB_MAX_OVERFLOW,
                     "pool_timeout": settings.DB_POOL_TIMEOUT_S, "echo": False}
    timeout = (settings.DB_STATEMENT_TIMEOUT_MS if statement_timeout_ms is None
               else statement_timeout_ms)
    if url.startswith("postgresql"):
        options["connect_args"] = {"connect_timeout": 5}
        if timeout:
            options["connect_args"]["options"] = f"-c statement_timeout={int(timeout)}"
    return options


# Built through make_engine, which adds the AWS Secrets Manager credentials.
engine = make_engine(**engine_options(settings.sqlalchemy_url))

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False,
                            expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: one session per request, always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
