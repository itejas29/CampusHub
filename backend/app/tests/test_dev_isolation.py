from types import SimpleNamespace

import pytest

from ops import dev_bootstrap


def config(**changes):
    values = dict(ENVIRONMENT='development', AWS_DATABASE_SECRET_ARN='',
                  sqlalchemy_url='postgresql+psycopg://dev:dev@postgres/campushub_dev',
                  STORAGE_BACKEND='local')
    return SimpleNamespace(**(values | changes))


@pytest.mark.parametrize('changes', [
    {'ENVIRONMENT': 'production'},
    {'AWS_DATABASE_SECRET_ARN': 'arn:aws:secretsmanager:example'},
    {'sqlalchemy_url': 'postgresql://dev:dev@live.example/campushub_dev'},
    {'sqlalchemy_url': 'postgresql://dev:dev@postgres/campushub'},
    {'STORAGE_BACKEND': 's3'},
])
def test_bootstrap_refuses_live_or_ambiguous_targets(monkeypatch, changes):
    monkeypatch.setattr(dev_bootstrap, 'settings', config(**changes))
    with pytest.raises(RuntimeError, match='Refusing'):
        dev_bootstrap.assert_isolated()


@pytest.mark.parametrize('database', ['campushub_dev', 'campushub_stage'])
def test_explicit_isolated_database_is_allowed(monkeypatch, database):
    monkeypatch.setattr(dev_bootstrap, 'settings', config(
        sqlalchemy_url=f'postgresql://dev:dev@postgres/{database}'))
    dev_bootstrap.assert_isolated()
