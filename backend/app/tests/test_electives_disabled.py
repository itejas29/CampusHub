"""Disabled electives retain their data and do not disable other academic modules."""
import pytest
from app.core.config import Settings, settings
from app.core.modules import module_enabled
from app.tests.test_student_dashboard import campus  # shared synthetic curriculum fixture


@pytest.fixture(autouse=True)
def disabled(monkeypatch):
    monkeypatch.setattr(settings, "ELECTIVES_ENABLED", False)


def test_production_default_and_other_modules():
    assert Settings.model_fields["ELECTIVES_ENABLED"].default is False
    assert not module_enabled("OPEN_ELECTIVE")
    assert not module_enabled("PROGRAM_CORE_ELECTIVE")
    assert not module_enabled("CORE_ELECTIVE")
    assert module_enabled("MOOC")
    assert module_enabled("MINOR")


@pytest.mark.parametrize("method,path,body", [
    ("get", "/electives/components", None),
    ("get", "/electives/components/1/workspace", None),
    ("get", "/electives/admin/windows", None),
    ("post", "/electives/preferences", {"curriculum_component_id": 1, "preferences": []}),
])
def test_direct_elective_requests_are_unavailable(api, login, world, method, path, body):
    headers = login(world.student_a.email)
    response = api.request(method, "/api/v1" + path, headers=headers, json=body)
    assert response.status_code == 404, response.text
    assert response.json()["error"]["message"] == "The elective module is unavailable."


def test_dashboards_and_role_board_exclude_electives_but_mooc_still_works(api, login, world):
    student_headers = login(world.student_a.email)
    dashboard = api.get("/api/v1/dashboard/student", headers=student_headers)
    assert dashboard.status_code == 200, dashboard.text
    assert not any("electives" in (a.get("link") or "") for a in dashboard.json()["action_items"])
    assert api.get("/api/v1/mooc/me", headers=student_headers).status_code == 200
    headers = login(world.admin.email)
    domains = api.get("/api/v1/admin/roles/domains", headers=headers)
    assert domains.status_code == 200, domains.text
    assert {d["value"] for d in domains.json()}.isdisjoint({"OPEN_ELECTIVE", "CORE_ELECTIVE"})
    assert "MOOC" in {d["value"] for d in domains.json()}
    hod = api.get("/api/v1/dashboard/hod", headers=headers)
    assert hod.status_code == 200, hod.text
    assert {m["domain"] for m in hod.json()["modules"]}.isdisjoint({"OPEN_ELECTIVE", "CORE_ELECTIVE"})
    assert hod.json()["rounds"] == []
    admin = api.get("/api/v1/dashboard/admin", headers=headers)
    assert admin.status_code == 200, admin.text
    assert all(s["key"] != "elective_allocation" for s in admin.json()["pending_actions"])


def test_disabled_requirements_disappear_without_removing_curriculum_rows(api, login, world, db, campus):
    from app.models.academics import CurriculumComponent
    world.student_a.student.current_semester = 5
    db.flush()
    headers = login(world.student_a.email)
    response = api.get("/api/v1/dashboard/student", headers=headers)
    assert response.status_code == 200, response.text
    components = response.json()["curriculum_semester"]["components"]
    assert [c["component_type"] for c in components] == ["MOOC"]
    # Hiding a feature must never delete official curriculum or historical rows.
    assert db.get(CurriculumComponent, campus.components["PE1"].id) is not None
    assert db.get(CurriculumComponent, campus.components["OE1"].id) is not None
    reply = api.post("/api/v1/chatbot/query", headers=headers, json={"query": "are electives open"})
    assert reply.status_code == 200, reply.text
    assert reply.json()["action_links"] == []


def test_disabled_deadlines_do_not_appear_in_calendar(api, login, world, db, campus):
    import datetime as dt
    offering = campus.offering("OE1")
    offering.registration_closes_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)
    db.flush()
    response = api.get("/api/v1/calendar", headers=login(world.student_a.email))
    assert response.status_code == 200, response.text
    assert not any("electives" in (item.get("link") or "") for item in response.json())
    assert offering.registration_closes_at is not None
