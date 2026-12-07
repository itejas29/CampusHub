"""Database engine shared by the API and migration runner."""
from __future__ import annotations

import json

from sqlalchemy import create_engine, event

from app.core.config import settings


def make_engine(**kwargs):
    engine = create_engine(settings.sqlalchemy_url, **kwargs)
    if settings.AWS_DATABASE_SECRET_ARN:
        # Fetch on each new physical connection. Existing pooled connections
        # remain usable when a password rotates; new ones get the current secret.
        @event.listens_for(engine, "do_connect")
        def credentials(dialect, conn_rec, cargs, cparams):
            import boto3

            response = boto3.client("secretsmanager", region_name=settings.AWS_REGION).get_secret_value(
                SecretId=settings.AWS_DATABASE_SECRET_ARN
            )
            secret = json.loads(response["SecretString"])
            cparams["user"] = secret["username"]
            cparams["password"] = secret["password"]
    return engine
