"""Production ignores academic grades while internship evaluation remains separate."""
from types import SimpleNamespace
import pytest
from app.core.config import settings
from app.core.errors import BusinessRuleError, ValidationError
from app.services.eligibility import check_minor_eligibility
from app.services.minors import ranking_policy
from app.services.minor_portal import record_results
from app.tests.test_eligibility import _minor


def test_missing_cpi_does_not_block_minor_without_academic_grading(student, monkeypatch):
    monkeypatch.setattr(settings, "ACADEMIC_GRADES_ENABLED", False)
    student.current_semester, student.cpi, student.backlog_count = 3, None, 0
    result = check_minor_eligibility(student, _minor(min_cpi=9.5))
    assert result.eligible, result.reasons


def test_grade_ranking_removed_without_inventing_a_replacement(monkeypatch):
    monkeypatch.setattr(settings, "ACADEMIC_GRADES_ENABLED", False)
    p = SimpleNamespace(name="Test", rules={"ranking": {"criteria": [
        {"field": "cpi", "direction": "desc"}, {"field": "preference_order", "direction": "asc"}]}})
    assert ranking_policy(p) == [{"field": "preference_order", "direction": "asc"}]
    p.rules = {"ranking": {"criteria": [{"field": "cpi"}]}}
    with pytest.raises(BusinessRuleError, match="non-grade"):
        ranking_policy(p)


def test_academic_marks_cannot_be_recorded_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, "ACADEMIC_GRADES_ENABLED", False)
    with pytest.raises(ValidationError, match="disabled"):
        record_results(None, None, 0, [{"marks": 80}], actor=None)


from app.tests.test_minor_portal import minor, seat  # shared synthetic fixtures


def test_course_completion_still_works_without_academic_marks(db, world, minor, seat, monkeypatch):
    monkeypatch.setattr(settings, "ACADEMIC_GRADES_ENABLED", False)
    student, enrollment = seat
    count = record_results(db, minor, minor.courses[0].id,
        [{"enrollment_id": enrollment.id, "status": "PASSED", "marks": None, "grade": None}],
        actor=world.admin)
    assert count == 1
    from app.models.minors import MinorCourseResult
    from sqlalchemy import select
    result = db.scalar(select(MinorCourseResult).where(MinorCourseResult.enrollment_id == enrollment.id))
    assert result.marks is None and result.grade is None
    assert result.status.value == "PASSED"


def test_production_configuration_defaults_to_no_academic_grading():
    from app.core.config import Settings
    assert Settings(_env_file=None).ACADEMIC_GRADES_ENABLED is False
