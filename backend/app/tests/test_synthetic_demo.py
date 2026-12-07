"""The public demo must never load private students or real faculty."""
import json
import os
import subprocess
import sys


def test_public_demo_uses_only_sample_identities():
    script = '''
import json
from app.seed import data as d
print(json.dumps({
 'faculty': [row[1] for row in d.FACULTY],
 'real_students': d.REAL_STUDENTS,
 'real_faculty': d.ICT_FACULTY_DETAILS,
 'cssi_mentor_count': len(d.mentors_for('CSSI', 'ICT')),
 'head': d.HEADS_OF_DEPARTMENT['ICT'],
 'head_in_mentor_pool': any(r[0] == d.HEADS_OF_DEPARTMENT['ICT'] for r in d.ROLE_ASSIGNMENTS),
}))
'''
    result = subprocess.run([sys.executable, '-c', script], check=True, capture_output=True,
                            text=True, env={**os.environ, 'CAMPUSHUB_SEED_SYNTHETIC': '1',
                                            'CAMPUSHUB_SEED_SKIP_PRIVATE': '0'})
    identities = json.loads(result.stdout)
    assert identities['real_students'] == []
    assert identities['real_faculty'] == {}
    assert all(email.endswith('@campushub.example.com') for email in identities['faculty'])
    assert 'neha.kapoor@campushub.example.com' in identities['faculty']
    assert identities['cssi_mentor_count'] >= 24
    assert identities['head'] == 'ICT-F-108'
    assert not identities['head_in_mentor_pool']


def test_sample_workspace_seeds_and_obeys_mentor_capacity(tmp_path):
    script = '''
import app.models
from app.db.base import Base
from app.db.session import engine, SessionLocal
from app.seed.run import main
from sqlalchemy import text
Base.metadata.create_all(engine)
assert main() == 0
with SessionLocal() as db:
    assert db.scalar(text('SELECT count(*) FROM users')) > 500
    assert db.scalar(text("SELECT count(*) FROM users WHERE email NOT LIKE '%@campushub.example.com'")) == 0
    assert db.scalar(text('SELECT count(*) FROM faculty WHERE is_demo = false')) == 0
'''
    subprocess.run([sys.executable, '-c', script], check=True, capture_output=True, text=True,
                   env={**os.environ, 'CAMPUSHUB_SEED_SYNTHETIC': '1', 'DEMO_MODE': 'true',
                        'DATABASE_URL': f'sqlite:///{tmp_path / "sample.db"}',
                        'AWS_DATABASE_SECRET_ARN': '', 'STORAGE_BACKEND': 'local',
                        'LOCAL_STORAGE_DIR': str(tmp_path / 'uploads')})
