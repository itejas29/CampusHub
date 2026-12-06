"""Per-user limits on uploads and expensive reads (QA Phase G).

Sign-in has its own throttle (`services/accounts.py`). Uploads write to storage
and the database, and exports read a whole cohort, so one account — or one
stolen token — repeating them could load the server for everyone. These limits
are generous: a person working normally never meets them.

    UPLOADS_PER_10_MIN   every stored upload (`services/files.save_upload`)
    EXPORTS_PER_10_MIN   CSV exports and the NPTEL sheet import

0 turns a limit off. The window is per process: with several workers a user
can do up to `workers ×` the limit — still a bound, documented in the Phase G
report.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Depends

from app.core.config import settings
from app.core.deps import CurrentUser
from app.core.errors import AppError

WINDOW_S = 600


class RateLimitedError(AppError):
    status_code = 429
    code = "rate_limited"

    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.headers = {"Retry-After": str(retry_after)}


class _Limiter:
    def __init__(self) -> None:
        self._hits: dict[tuple[str, int], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, bucket: str, user_id: int, limit: int, what: str) -> None:
        if not limit:
            return
        now = time.monotonic()
        with self._lock:
            hits = self._hits[(bucket, user_id)]
            while hits and hits[0] <= now - WINDOW_S:
                hits.popleft()
            if len(hits) >= limit:
                retry = int(hits[0] + WINDOW_S - now) + 1
                raise RateLimitedError(
                    f"Too many {what} in a short time. Please try again in "
                    f"{max(1, retry // 60) if retry >= 60 else retry} "
                    f"{'minute(s)' if retry >= 60 else 'second(s)'}.", retry)
            hits.append(now)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = _Limiter()


def check_upload(user_id: int) -> None:
    limiter.hit("upload", user_id, settings.UPLOADS_PER_10_MIN, "uploads")


def limit_exports(user: CurrentUser) -> None:
    """Dependency for exports and imports that read or write a whole cohort."""
    limiter.hit("export", user.id, settings.EXPORTS_PER_10_MIN, "exports")


ExportLimit = Depends(limit_exports)
