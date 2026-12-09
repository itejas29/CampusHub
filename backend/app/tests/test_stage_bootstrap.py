from types import SimpleNamespace
import pytest
from ops import stage_bootstrap


def config(**changes):
    return SimpleNamespace(**(dict(ENVIRONMENT='staging',AWS_DATABASE_SECRET_ARN='',
        DATABASE_URL='sqlite:////tmp/campushub-stage/campushub.db',STORAGE_BACKEND='local',
        LOCAL_STORAGE_DIR='/tmp/campushub-stage/uploads',STAGING_ACCESS_KEY='s'*64) | changes))


@pytest.mark.parametrize('changes',[
    {'ENVIRONMENT':'production'},{'AWS_DATABASE_SECRET_ARN':'arn:example'},
    {'DATABASE_URL':'postgresql://live.example/campushub'},
    {'DATABASE_URL':'sqlite:////tmp/another.db'},{'STORAGE_BACKEND':'s3'},
    {'LOCAL_STORAGE_DIR':'/app/uploads'},{'STAGING_ACCESS_KEY':''},
])
def test_stage_seed_refuses_ambiguous_or_live_configuration(monkeypatch,changes):
    monkeypatch.setattr(stage_bootstrap,'settings',config(**changes))
    with pytest.raises(RuntimeError,match='Refusing'):
        stage_bootstrap.assert_staging()


def test_explicit_synthetic_staging_configuration_is_allowed(monkeypatch):
    monkeypatch.setattr(stage_bootstrap,'settings',config())
    stage_bootstrap.assert_staging()
