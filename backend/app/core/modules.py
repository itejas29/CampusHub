"""Availability of retained academic modules; historical rows are never deleted."""
from app.core.config import settings
from app.core.errors import NotFoundError

ELECTIVE_TYPES = frozenset({"OPEN_ELECTIVE", "PROGRAM_CORE_ELECTIVE", "CORE_ELECTIVE"})


def module_enabled(kind: str) -> bool:
    return settings.ELECTIVES_ENABLED or kind not in ELECTIVE_TYPES


def require_electives_enabled() -> None:
    if not settings.ELECTIVES_ENABLED:
        raise NotFoundError("The elective module is unavailable.")
