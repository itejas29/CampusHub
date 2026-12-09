"""Application settings, loaded from environment (12-factor)."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


_DEV_SECRET = "dev-only-insecure-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    ELECTIVES_ENABLED: bool = False
    ACADEMIC_GRADES_ENABLED: bool = False
    PROJECT_NAME: str = "CampusHub"
    ENVIRONMENT: Literal["development", "staging", "production"] = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    STAGING_ACCESS_KEY: str = ""

    # --- database -----------------------------------------------------------
    POSTGRES_USER: str = "campushub"
    POSTGRES_PASSWORD: str = "campushub_dev_password"
    POSTGRES_DB: str = "campushub"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    DATABASE_URL: str | None = None
    POSTGRES_SSLMODE: str = "prefer"
    # Resolved by the database connection factory; never placed in a public URL.
    AWS_DATABASE_SECRET_ARN: str = ""

    # --- overload (QA-18; see core/overload.py) -----------------------------
    #: PostgreSQL cancels a statement running longer than this (0 = no limit).
    DB_STATEMENT_TIMEOUT_MS: int = 30_000
    #: The longest a request waits for a database connection, in seconds.
    DB_POOL_TIMEOUT_S: int = 30
    #: Connections per process: kept open, and extra under load. Every worker
    #: process has its own pool, so the database sees workers × (both): size
    #: them together against the plan's connection limit (QA Phase F).
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    #: Requests running at once before new ones are answered 503 (0 = no
    #: limit). Choose it from the staging load test.
    MAX_IN_FLIGHT_REQUESTS: int = 0
    #: Per user, per 10 minutes (core/rate_limit.py; 0 = no limit): stored
    #: uploads, and CSV exports / sheet imports. Generous — a person working
    #: normally never meets them.
    UPLOADS_PER_10_MIN: int = 60
    EXPORTS_PER_10_MIN: int = 30

    # --- auth ---------------------------------------------------------------
    SECRET_KEY: str = _DEV_SECRET
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14

    # Comma-separated in .env; parsed by the `cors_origins` property below.
    # Kept as a plain string so pydantic-settings does not attempt JSON decoding.
    BACKEND_CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    #: Optional pattern for origins that cannot be listed exactly — Vercel gives
    #: every preview deployment its own URL. Anchor it to the project, e.g.
    #: ^https://campus-hub-fyb9(-[a-z0-9-]+)?\.vercel\.app$ — never a bare
    #: *.vercel.app, which any Vercel user can deploy to.
    BACKEND_CORS_ORIGIN_REGEX: str = ""

    # --- storage ------------------------------------------------------------
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    LOCAL_STORAGE_DIR: str = "./uploads"
    LOCAL_STORAGE_PUBLIC_URL: str = "/media"
    MAX_UPLOAD_SIZE_MB: int = 15
    MALWARE_SCAN_MODE: Literal["disabled", "clamav", "guardduty", "s3scanner"] = "disabled"
    MALWARE_SCAN_TIMEOUT_SECONDS: int = 20
    CLAMAV_HOST: str = "clamav"
    CLAMAV_PORT: int = 3310

    AWS_REGION: str = "ap-south-1"
    S3_BUCKET_NAME: str = ""
    S3_PUBLIC_BASE_URL: str = ""
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""

    SEED_DEFAULT_PASSWORD: str = "Campus@123"

    #: Whether real (non-demo) faculty get a performance score. Off until the
    #: portal runs on real activity: before that, a real person's score would be
    #: made of seeded demo data — a judgement nobody earned. Demo personas are
    #: always scored. See `services/faculty_scoring`.
    SCORE_REAL_FACULTY: bool = False

    #: How a Minor coordinator's department scope is read — see
    #: `services/scope.MinorScopeRule`. "OFFERING" limits them to the minors
    #: their department offers; "APPLICANT" to applications from their own
    #: students; "EITHER" accepts both. Left at EITHER until the university
    #: confirms which rule applies, so the choice stays a policy decision rather
    #: than an assumption baked into the code.
    MINOR_COORDINATOR_SCOPE: str = "EITHER"

    #: Whether the demo accounts (one shared, published password) may sign in.
    #: Switch it off before real people use the portal: demo accounts are then
    #: refused, the sign-in shortcuts disappear, and the registrar may issue
    #: passwords to real accounts (services/accounts.py). While it is on, a real
    #: account cannot be given a password — anyone with the demo password could
    #: otherwise take it over.
    DEMO_MODE: bool = True
    # Explicitly promoted existing accounts, after replacing their demo password.
    PRODUCTION_ACCOUNT_EMAILS: str = ""

    @model_validator(mode="after")
    def _production_needs_a_real_secret(self) -> "Settings":
        # Every token is signed with SECRET_KEY; the default is in a public repo.
        if self.ENVIRONMENT == "production" and (
                self.SECRET_KEY == _DEV_SECRET or len(self.SECRET_KEY) < 32):
            raise ValueError("Set SECRET_KEY to a random value of at least 32 characters "
                             "before running in production.")
        return self


    @computed_field  # type: ignore[prop-decorator]
    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.BACKEND_CORS_ORIGINS.split(",") if o.strip()]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def sqlalchemy_url(self) -> str:
        if self.DATABASE_URL:
            url = self.DATABASE_URL
            if url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql+psycopg://", 1)
            elif url.startswith("postgresql://") and not url.startswith("postgresql+psycopg://"):
                url = url.replace("postgresql://", "postgresql+psycopg://", 1)
            return url
        from sqlalchemy.engine import URL

        return URL.create(
            "postgresql+psycopg", username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD, host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT, database=self.POSTGRES_DB,
            query={"sslmode": self.POSTGRES_SSLMODE},
        ).render_as_string(hide_password=False)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
