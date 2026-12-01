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

    from . import models  # noqa: F401  (register mappers)

    try:
        Base.metadata.create_all(eng)
        _add_missing_columns(eng)
    except OperationalError as exc:
        if "readonly" in str(exc).lower() or "read-only" in str(exc).lower():
            where = eng.url.database if eng.url.get_backend_name() == "sqlite" else eng.url.render_as_string(hide_password=True)
            raise DatabaseNotWritable(
                f"Baza danych {where} jest tylko do odczytu, a MIP musi ją utworzyć lub zaktualizować schemat. "
                "Sprawdź właściciela i uprawnienia pliku bazy, plików -wal/-shm i katalogu (np. po uruchomieniu z sudo), "
                "usuń starą bazę deweloperską albo wskaż inną przez MIP_DATABASE_URL."
            ) from exc
        raise


def _add_missing_columns(eng) -> None:
    """Minimal forward migration for dev databases: add nullable columns introduced after a table was created.
    (Use Alembic once the schema stabilises.)"""
    from sqlalchemy import inspect, text

    insp = inspect(eng)
    missing = []
    for table in Base.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        have = {c["name"] for c in insp.get_columns(table.name)}
        missing += [(table, col) for col in table.columns if col.name not in have and col.nullable]
    if not missing:
        return  # nothing to write: a read-only database with a current schema still works
    with eng.begin() as conn:
        for table, col in missing:
            ddl = col.type.compile(dialect=eng.dialect)
            conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN "{col.name}" {ddl}'))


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
