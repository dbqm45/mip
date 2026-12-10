"""Schema migrations (Alembic).

The models in `models.py` are the source of truth; `migrations/versions/` holds the steps that take a database from one
schema to the next. A change of a model comes with a migration (`python -m mip.migrate new "what changed"`), and a test
fails if it does not (the migrations must lead to exactly the schema the models describe).

Three situations when the application starts:

* an empty database: all migrations run;
* a database made before migrations existed (by `create_all`, even a much older version of it): the tables and columns
  added since are put in as every start used to do, which makes it the schema of the models, and the database is adopted at
  the newest revision (the baseline was only the first; stamping it and then running a migration that creates a table
  `create_all` has just made would fail);
* a database that is under migrations already: the missing ones run.

Several servers can start at once (a rolling deploy starts a new task while the old one runs): on PostgreSQL the whole
step runs under an advisory lock, so one migrates and the others wait, then find nothing to do.

`MIP_MIGRATE_ON_START=false` makes the application only check that the database is at the newest schema (and refuse to
start if it is not), for a deployment that migrates in a step of its own: `python -m mip.migrate`.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection, Engine

log = logging.getLogger("mip.migrate")

BASELINE = "0001"  # the schema as it was when migrations began (an older database is adopted at the newest revision)
_LOCK_KEY = 0x4D4950  # "MIP": the advisory lock of the migration step on PostgreSQL
_SCRIPTS = Path(__file__).resolve().parent / "migrations"


def _config(connection: Connection | None = None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(_SCRIPTS))
    cfg.attributes["connection"] = connection
    return cfg


def head() -> str:
    """The newest revision of the migrations in the source."""
    return ScriptDirectory.from_config(_config()).get_current_head()


def current(engine: Engine) -> str | None:
    """The revision the database is at, or None if it is not under migrations."""
    with engine.connect() as conn:
        return MigrationContext.configure(conn).get_current_revision()


def upgrade(engine: Engine) -> None:
    """Bring the database to the newest schema (see the module docstring)."""
    from . import models  # noqa: F401  (the tables must be on the metadata)
    from .db import Base, _add_missing_columns  # only for a database made before migrations existed

    with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _LOCK_KEY})  # released when the transaction ends
        cfg = _config(conn)
        tables = set(inspect(conn).get_table_names())
        if "alembic_version" not in tables and tables & set(Base.metadata.tables):
            # Made before migrations existed, perhaps by a much older version (a few tables, some columns missing):
            # bring it up the way every start used to (that is the schema of the models, the newest), then adopt it there.
            log.info("the database was made before migrations existed: adopting it as revision %s", head())
            Base.metadata.create_all(conn)
            _add_missing_columns(conn)
            command.stamp(cfg, "head")
        before = MigrationContext.configure(conn).get_current_revision()
        command.upgrade(cfg, "head")
    after = current(engine)
    if before != after:
        log.info("the database schema moved from %s to %s", before or "empty", after)


def require_head(engine: Engine) -> None:
    """The application does not migrate: it only starts on a database that is at the newest schema."""
    found, wanted = current(engine), head()
    if found != wanted:
        raise RuntimeError(
            f"The database schema is at {found or 'no revision'}, the application needs {wanted}. "
            "Run `python -m mip.migrate` (or start the application with MIP_MIGRATE_ON_START=true)."
        )


def differences(engine: Engine) -> list:
    """What the models describe that the database does not have (or the other way round): empty when they agree."""
    with engine.connect() as conn:
        from . import models  # noqa: F401  (the tables must be on the metadata)
        from .db import Base

        return compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)


def _next_revision_id() -> str | None:
    newest = head()
    return f"{int(newest) + 1:04d}" if newest.isdigit() else None  # otherwise Alembic makes up an id


def main(argv: list[str] | None = None) -> int:
    from .db import engine

    parser = argparse.ArgumentParser(prog="python -m mip.migrate", description="Migrate the database of MIP.")
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("upgrade", help="bring the database to the newest schema (the default)")
    sub.add_parser("current", help="show the revision of the database and the newest one")
    sub.add_parser("check", help="exit 1 if the database is not at the newest schema or differs from the models")
    new = sub.add_parser("new", help="write a migration for what the models changed since the database's schema")
    new.add_argument("message", help="what changed, in a few words")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("alembic").setLevel(logging.WARNING)  # its own progress messages are noise here

    shown = engine.url.render_as_string(hide_password=True)
    action = args.action or "upgrade"
    if action == "upgrade":
        upgrade(engine)
        print(f"{shown}: at {current(engine)}")
    elif action == "current":
        print(f"{shown}: at {current(engine) or 'no revision'}, newest {head()}")
    elif action == "check":
        found, wanted = current(engine), head()
        diff = differences(engine) if found == wanted else []
        if found != wanted:
            print(f"{shown}: at {found or 'no revision'}, newest {wanted}: run `python -m mip.migrate`")
        for d in diff:
            print(f"{shown}: differs from the models: {d}")
        return 1 if found != wanted or diff else 0
    elif action == "new":
        upgrade(engine)  # the new migration is the difference between the models and a database at the newest schema
        with engine.begin() as conn:
            command.revision(_config(conn), message=args.message, autogenerate=True, rev_id=_next_revision_id())
        print(f"written to {_SCRIPTS / 'versions'}: read it before committing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
