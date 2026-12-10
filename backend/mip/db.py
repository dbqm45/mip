from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    kwargs: dict = {"future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    eng = create_engine(url, **kwargs)
    if url.startswith("sqlite"):

        @event.listens_for(eng, "connect")
        def _fk_on(dbapi_conn, _):  # pragma: no cover - trivial
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()

    return eng


engine = _make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class DatabaseNotWritable(RuntimeError):
    pass


def init_db() -> None:
    _init(engine)


def _init(eng) -> None:
    from sqlalchemy.exc import OperationalError

    from . import migrate, models  # noqa: F401  (register mappers)

    try:
        if settings.migrate_on_start:
            migrate.upgrade(eng)
        else:
            migrate.require_head(eng)
    except OperationalError as exc:
        if "readonly" in str(exc).lower() or "read-only" in str(exc).lower():
            where = eng.url.database if eng.url.get_backend_name() == "sqlite" else eng.url.render_as_string(hide_password=True)
            raise DatabaseNotWritable(
                f"The database {where} is read-only, but MIP must create it or update its schema. "
                "Check the owner and permissions of the database file, the -wal/-shm files and the directory (e.g. after running with sudo), "
                "delete the old development database or point to another one via MIP_DATABASE_URL."
            ) from exc
        raise


def _add_missing_columns(bind) -> None:
    """Put in the nullable columns that were added to the models after a database was made, without migrations.

    Only for adopting a database that was made before migrations existed (see `migrate.upgrade`); every change since is
    a migration. `bind` is an engine or an open connection."""
    from sqlalchemy import inspect, text
    from sqlalchemy.engine import Engine

    if isinstance(bind, Engine):
        with bind.begin() as conn:
            _add_missing_columns(conn)
        return
    eng = bind
    insp = inspect(eng)
    missing = []
    for table in Base.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        have = {c["name"] for c in insp.get_columns(table.name)}
        missing += [(table, col) for col in table.columns if col.name not in have and col.nullable]
    if not missing:
        return  # nothing to write: a read-only database with a current schema still works
    for table, col in missing:
        ddl = col.type.compile(dialect=eng.dialect)
        eng.execute(text(f'ALTER TABLE {table.name} ADD COLUMN "{col.name}" {ddl}'))


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
