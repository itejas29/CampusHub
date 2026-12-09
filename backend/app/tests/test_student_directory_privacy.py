"""The generic directory must not bypass the full profile's privacy policy."""
import pytest
from app.tests.test_hod import hod
from app.tests.test_internship_windows import _student


def test_hod_directory_cannot_cross_department(api, db, world, login, hod):
    other = _student(db, world, '26BCE998', semester=7, dept='CSE')
    headers = login(hod.email)
    response = api.get('/api/v1/students', headers=headers)
    assert response.status_code == 200
    ids = {row['id'] for row in response.json()['items']}
    assert world.student_a.student.id in ids
    assert other.id not in ids
    assert api.get(f'/api/v1/students/{other.id}', headers=headers).status_code == 403


def test_plain_faculty_cannot_use_generic_detail_to_read_guardian_and_address(api, world, login):
    response = api.get(f'/api/v1/students/{world.student_a.student.id}', headers=login(world.plain.email))
    assert response.status_code == 403


def test_hod_can_read_own_department_generic_detail(api, world, login, hod):
    response = api.get(f'/api/v1/students/{world.student_a.student.id}', headers=login(hod.email))
    assert response.status_code == 200
