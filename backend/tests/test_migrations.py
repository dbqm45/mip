"""Schema migrations: they lead to exactly the schema of the models, adopt an old database, and are safe to run in parallel."""

import threading
from dataclasses import replace

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from mip import db as mip_db
from mip import migrate
from mip.db import Base, engine as app_engine


def sqlite_engine(tmp_path, name="m.db"):
    return create_engine(f"sqlite:///{(tmp_path / name).as_posix()}", future=True)


# --------------------------------------------------------------------------- the schema equals the models

def test_the_migrations_lead_to_exactly_the_schema_of_the_models(tmp_path):
    engine = sqlite_engine(tmp_path)
    migrate.upgrade(engine)
    assert migrate.current(engine) == migrate.head()
    assert migrate.differences(engine) == []
    assert set(inspect(engine).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}


def test_the_database_the_tests_run_on_is_at_the_newest_schema_too():
    """SQLite locally, PostgreSQL in CI: a model changed without a migration fails here on the real server."""
    assert migrate.current(app_engine) == migrate.head()
    assert migrate.differences(app_engine) == []


def test_a_difference_from_the_models_is_noticed(tmp_path):
    engine = sqlite_engine(tmp_path)
    migrate.upgrade(engine)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE project ADD COLUMN surprise TEXT"))
    assert any("surprise" in str(d) for d in migrate.differences(engine))


def test_running_the_migrations_again_changes_nothing(tmp_path):
    engine = sqlite_engine(tmp_path)
    migrate.upgrade(engine)
    migrate.upgrade(engine)
    assert migrate.current(engine) == migrate.head()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM alembic_version")).scalar() == 1


# --------------------------------------------------------------------------- an old database

def _old_database(tmp_path):
    """A database as `create_all` made it before migrations existed, without the columns added since."""
    engine = sqlite_engine(tmp_path, "old.db")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO project (id, name, config, created_at, updated_at) "
                          "VALUES ('p1', 'kept', '{}', '2026-01-01', '2026-01-01')"))
        for table in ("analysis_run", "repository_snapshot", "verification_run"):
            for column in ("owner", "heartbeat_at"):
                conn.execute(text(f"ALTER TABLE {table} DROP COLUMN {column}"))
    return engine


def test_a_database_made_before_migrations_is_adopted_and_keeps_its_data(tmp_path):
    engine = _old_database(tmp_path)
    assert migrate.current(engine) is None
    migrate.upgrade(engine)
    assert migrate.current(engine) == migrate.head()
    assert migrate.differences(engine) == []  # the columns it lacked are there now
    with engine.connect() as conn:
        assert conn.execute(text("SELECT name FROM project WHERE id = 'p1'")).scalar() == "kept"


# --------------------------------------------------------------------------- not migrating at start

def test_the_application_refuses_a_database_that_is_not_at_the_newest_schema(tmp_path):
    engine = sqlite_engine(tmp_path)
    with pytest.raises(RuntimeError, match="python -m mip.migrate"):
        migrate.require_head(engine)  # empty
    migrate.upgrade(engine)
    migrate.require_head(engine)  # at the newest: fine


def test_with_migrating_switched_off_the_start_only_checks(tmp_path, monkeypatch):
    engine = sqlite_engine(tmp_path)
    monkeypatch.setattr(mip_db, "settings", replace(mip_db.settings, migrate_on_start=False))
    with pytest.raises(RuntimeError, match="schema is at no revision"):
        mip_db._init(engine)
    assert "project" not in inspect(engine).get_table_names(), "it did not create anything"
    monkeypatch.setattr(mip_db, "settings", replace(mip_db.settings, migrate_on_start=True))
    mip_db._init(engine)
    assert migrate.current(engine) == migrate.head()


# --------------------------------------------------------------------------- the tool

def test_the_command_line_checks_the_database(capsys):
    assert migrate.main(["check"]) == 0
    assert migrate.main(["current"]) == 0
    assert f"newest {migrate.head()}" in capsys.readouterr().out


def test_the_next_migration_gets_the_next_number():
    assert migrate.head() == "0015"
    assert migrate._next_revision_id() == "0016"


# --------------------------------------------------------------------------- several servers at once

@pytest.mark.skipif(app_engine.dialect.name != "postgresql", reason="the advisory lock is a PostgreSQL feature")
def test_servers_that_start_together_migrate_one_after_the_other():
    admin_url = make_url(app_engine.url.render_as_string(hide_password=False))
    name = "mip_migration_race"
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT", future=True)
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    race = create_engine(admin_url.set(database=name), future=True, pool_size=8)
    errors: list[BaseException] = []
    gate = threading.Barrier(6)

    def start() -> None:
        try:
            gate.wait()
            migrate.upgrade(race)
        except BaseException as exc:  # noqa: BLE001 - collected, reported below
            errors.append(exc)

    try:
        threads = [threading.Thread(target=start) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        assert not [t for t in threads if t.is_alive()], "a server is still waiting: the migrations block each other"
        assert errors == [], errors
        assert migrate.current(race) == migrate.head()
        assert migrate.differences(race) == []
        with race.connect() as conn:
            assert conn.execute(text("SELECT COUNT(*) FROM alembic_version")).scalar() == 1
    finally:
        race.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()
