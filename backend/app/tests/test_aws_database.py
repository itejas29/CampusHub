"""Regression coverage for cloud credentials and URL encoding."""
import json
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy.engine import make_url

from app.core.config import Settings


def test_database_password_is_url_encoded():
    settings = Settings(POSTGRES_PASSWORD="p@ss:/%word", POSTGRES_SSLMODE="require")
    url = make_url(settings.sqlalchemy_url)
    assert url.password == "p@ss:/%word"
    assert url.query["sslmode"] == "require"


def test_promoted_admin_is_not_a_shared_demo_account():
    from app.services import accounts

    with patch.object(accounts.settings, "PRODUCTION_ACCOUNT_EMAILS", "admin@campushub.example.com"):
        assert not accounts.is_demo_account(SimpleNamespace(email="admin@campushub.example.com"))
        assert accounts.is_demo_account(SimpleNamespace(email="student@campushub.example.com"))


def test_database_connection_fetches_current_secret():
    from app.db import engine as module

    settings = SimpleNamespace(sqlalchemy_url="postgresql+psycopg://unused:unused@localhost/campushub",
                               AWS_DATABASE_SECRET_ARN="test-secret", AWS_REGION="ap-south-1")
    callbacks = []
    secrets = SimpleNamespace(get_secret_value=lambda **kw: {"SecretString": json.dumps(
        {"username": "app", "password": passwords.pop(0)})})
    passwords = ["before-rotation", "after-rotation"]
    with patch.object(module, "settings", settings), \
         patch.object(module.event, "listens_for", side_effect=lambda *a: lambda f: callbacks.append(f) or f), \
         patch("boto3.client", return_value=secrets):
        engine = module.make_engine()
        params = {}
        callbacks[0](None, None, [], params)
        assert params == {"user": "app", "password": "before-rotation"}
        callbacks[0](None, None, [], params)
        assert params["password"] == "after-rotation"
        engine.dispose()
