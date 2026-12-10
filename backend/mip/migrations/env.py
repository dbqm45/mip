"""Alembic environment: the models are the source of truth, the URL is the one of the application.

Normally migrations are run by the application itself (`mip.migrate`), which hands over an open connection; run on its
own (`python -m mip.migrate`) the database of `MIP_DATABASE_URL` / the platform's values is used.
"""

from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine

from mip import models  # noqa: F401  (registers every table on the metadata)
from mip.config import settings
from mip.db import Base

config = context.config
target_metadata = Base.metadata


def _run(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        render_as_batch=connection.dialect.name == "sqlite",  # SQLite cannot alter a table in place
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return
    engine = create_engine(settings.database_url, future=True)
    try:
        with engine.begin() as conn:
            _run(conn)
    finally:
        engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("Offline mode (SQL scripts) is not supported: run the migrations against the database.")
run_migrations_online()
