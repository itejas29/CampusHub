from __future__ import annotations

from pathlib import Path
from app.core.safe_logging import install_access_log_filter
install_access_log_filter()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import api_router
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.core.hardening import HardeningMiddleware
from app.core.request_metrics import RequestMetricsMiddleware
from app.core.staging import StagingAccessMiddleware
from app.core.overload import LoadShedMiddleware, register_overload_handlers

DESCRIPTION = """
CampusHub — PDEU centralised student portal.

**Phase 1** delivers the foundation: authentication, RBAC, a configuration-driven
curriculum, elective/MOOC/minor skeletons, a reusable internship engine (CSSI and
Summer Internship), clubs and events, mentorship, notifications, file storage and
an audit trail.

Institutional business rules — elective allocation formulas, merit weighting and
grade boundaries — are intentionally **not** implemented; they plug into
`app/services/allocation` once the department confirms them.
"""

# The interactive docs publish every route and schema; useful in development,
# not something to hand the internet in production.
_DOCS = settings.ENVIRONMENT != "production"

app = FastAPI(
    title=settings.PROJECT_NAME,
    description=DESCRIPTION,
    version="1.0.0-phase1",
    docs_url="/docs" if _DOCS else None,
    redoc_url="/redoc" if _DOCS else None,
    openapi_url="/openapi.json" if _DOCS else None,
)

# Innermost of the three: a request shed for overload still gets CORS and
# security headers, so the browser can read the 503 (QA-18).
app.add_middleware(LoadShedMiddleware)
app.add_middleware(StagingAccessMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    # Was any *.vercel.app site — anyone can deploy one. Now opt-in and exact
    # to this project's deployments (see BACKEND_CORS_ORIGIN_REGEX).
    allow_origin_regex=settings.BACKEND_CORS_ORIGIN_REGEX or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Outermost: security headers on every response, CORS ones included.
app.add_middleware(HardeningMiddleware)
app.add_middleware(RequestMetricsMiddleware)

register_exception_handlers(app)
register_overload_handlers(app)

app.include_router(api_router, prefix=settings.API_V1_PREFIX)

# Uploads are NOT mounted as static files.
#
# They used to be, and it meant every stored document — internship certificates,
# offer letters, weekly reports — was readable by anyone who knew or guessed its
# object key, with no login at all. Uploads now reach clients only through
# `GET /api/v1/files/{id}/download`, which authorises the caller (or verifies a
# short-lived signed token) before streaming a byte.
#
# The directory is still created so the local backend has somewhere to write.
if settings.STORAGE_BACKEND == "local":
    Path(settings.LOCAL_STORAGE_DIR).mkdir(parents=True, exist_ok=True)


@app.get("/health", tags=["system"])
def health() -> dict:
    return {"status": "ok", "environment": settings.ENVIRONMENT,
            "version": app.version}


@app.get("/ready", tags=["system"])
def readiness():
    from sqlalchemy import text
    from sqlalchemy.exc import SQLAlchemyError
    from fastapi.responses import JSONResponse
    from app.db.session import engine
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "unavailable"}, headers={"Cache-Control": "no-store"})
    return JSONResponse(content={"status": "ready"}, headers={"Cache-Control": "no-store"})


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {"name": settings.PROJECT_NAME, "docs": "/docs",
            "api": settings.API_V1_PREFIX}
