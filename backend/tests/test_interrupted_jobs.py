"""A job that loses its server must not stay "running" for ever, nor block its project."""

import time
from dataclasses import replace
from datetime import timedelta

import pytest
from sqlalchemy import create_engine, inspect, select, text, update

from mip.db import Base, SessionLocal, _add_missing_columns
from mip.enums import JobStatus, VerificationResult
from mip.instance import INSTANCE_ID
from mip.models import AgentRun, AnalysisRun, Feature, RepositorySnapshot, VerificationRun, utcnow
from mip.services import liveness, orchestrator

API = "/api/v1"
GHOST = "a-server-that-has-stopped-1a2b3c"


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def made(db):
    """Rows a test creates are removed afterwards: the database is shared by the whole run."""
    rows: list = []
    yield rows
    db.rollback()
    for row in rows:
        db.delete(db.get(type(row), row.id))
    db.commit()


def _run(db, made, demo, status=JobStatus.RUNNING, owner=GHOST, beat_ago=timedelta(minutes=10), created_ago=None):
    run = AnalysisRun(project_id=demo["project"]["id"], source_application_id=demo["source"]["id"],
                      target_application_id=demo["target"]["id"], status=status, owner=owner,
                      heartbeat_at=None if beat_ago is None else utcnow() - beat_ago)
    if created_ago is not None:
        run.created_at = utcnow() - created_ago
    db.add(run)
    db.commit()
    made.append(run)
    return run


def _reload(db, row):
    db.expire_all()
    return db.get(type(row), row.id)


def _age(db, row):
    """How long ago the job showed a sign of life (SQLite gives back dates without a time zone, PostgreSQL with)."""
    beat = _reload(db, row).heartbeat_at
    return utcnow() - (beat if beat.tzinfo else beat.replace(tzinfo=utcnow().tzinfo))


# --------------------------------------------------------------------------- recovering

def test_a_run_left_by_a_stopped_server_is_marked_as_interrupted(db, made, demo):
    run = _run(db, made, demo)
    agent = AgentRun(analysis_run_id=run.id, agent_name="semantic_mapping", model="x", status=JobStatus.RUNNING)
    db.add(agent)
    db.commit()

    assert liveness.recover_interrupted(db) == 1

    run, agent = _reload(db, run), _reload(db, agent)
    assert run.status == JobStatus.FAILED
    assert run.error.startswith("Interrupted") and "Start it again" in run.error
    assert run.finished_at is not None
    assert (agent.status, agent.finished_at is not None) == (JobStatus.FAILED, True)  # the stage in progress too


def test_a_run_that_is_alive_or_finished_or_this_servers_is_left_alone(db, made, demo):
    alive = _run(db, made, demo, beat_ago=timedelta(seconds=5))                      # another server, a recent sign of life
    mine = _run(db, made, demo, owner=INSTANCE_ID, beat_ago=timedelta(minutes=10))   # this server keeps its own (its thread beats)
    done = _run(db, made, demo, status=JobStatus.COMPLETED)
    liveness.recover_interrupted(db)
    assert _reload(db, alive).status == JobStatus.RUNNING
    assert _reload(db, mine).status == JobStatus.RUNNING
    assert _reload(db, done).status == JobStatus.COMPLETED


def test_a_queued_run_that_nobody_will_start_is_recovered_too(db, made, demo):
    waiting = _run(db, made, demo, status=JobStatus.QUEUED)
    assert liveness.recover_interrupted(db) == 1
    assert _reload(db, waiting).status == JobStatus.FAILED


def test_a_run_from_before_the_columns_existed_is_recovered(db, made, demo):
    old = _run(db, made, demo, created_ago=timedelta(hours=3))
    # the ORM puts the default in place of an explicit None: write the NULLs the way an old database has them
    db.execute(update(AnalysisRun).where(AnalysisRun.id == old.id).values(owner=None, heartbeat_at=None))
    db.commit()
    assert liveness.recover_interrupted(db) == 1
    assert _reload(db, old).status == JobStatus.FAILED


def test_scans_and_verifications_are_recovered(db, made, demo):
    repo_id = demo["repos"]["customer-service"]["id"]
    snap = RepositorySnapshot(repository_id=repo_id, status=JobStatus.RUNNING, owner=GHOST, heartbeat_at=utcnow() - timedelta(minutes=10))
    feature = db.scalars(select(Feature).limit(1)).first()
    ver = VerificationRun(feature_id=feature.id, result=VerificationResult.RUNNING, owner=GHOST, heartbeat_at=utcnow() - timedelta(minutes=10))
    db.add_all([snap, ver])
    db.commit()
    made.extend([snap, ver])
    assert liveness.recover_interrupted(db) == 2
    assert _reload(db, snap).status == JobStatus.FAILED
    ver = _reload(db, ver)
    assert ver.result == VerificationResult.ERROR and ver.output.startswith("Interrupted")


# --------------------------------------------------------------------------- the server's own jobs

def test_the_heartbeat_touches_only_unfinished_jobs_of_this_server(db, made, demo):
    long_ago = timedelta(minutes=10)
    mine = _run(db, made, demo, owner=INSTANCE_ID, beat_ago=long_ago)
    theirs = _run(db, made, demo, owner=GHOST, beat_ago=long_ago)
    finished = _run(db, made, demo, owner=INSTANCE_ID, status=JobStatus.COMPLETED, beat_ago=long_ago)
    before = _reload(db, mine).updated_at
    liveness.beat(db)
    assert _age(db, mine) < timedelta(seconds=30)
    assert _age(db, theirs) > timedelta(minutes=5)
    assert _age(db, finished) > timedelta(minutes=5)
    assert _reload(db, mine).updated_at == before  # a sign of life is not a change of the job


def test_a_server_that_is_stopped_marks_its_own_jobs_at_once(db, made, demo):
    mine = _run(db, made, demo, owner=INSTANCE_ID, beat_ago=timedelta(seconds=1))
    theirs = _run(db, made, demo, owner=GHOST, beat_ago=timedelta(seconds=1))
    assert liveness.interrupt_own(db) == 1
    mine = _reload(db, mine)
    assert mine.status == JobStatus.FAILED and "stopped" in mine.error
    assert _reload(db, theirs).status == JobStatus.RUNNING


def test_the_heartbeat_thread_keeps_its_jobs_alive_and_recovers_the_others(db, made, demo, monkeypatch):
    monkeypatch.setattr(liveness, "settings", replace(liveness.settings, heartbeat_s=0.05))
    mine = _run(db, made, demo, owner=INSTANCE_ID, beat_ago=timedelta(minutes=10))
    orphan = _run(db, made, demo, owner=GHOST, beat_ago=timedelta(minutes=10))
    beat_was = _reload(db, mine).heartbeat_at
    liveness.heartbeat.stop()  # the application started it with the real interval (30 s)
    liveness.heartbeat.start()
    try:
        for _ in range(60):
            if _reload(db, orphan).status == JobStatus.FAILED:
                break
            time.sleep(0.1)
    finally:
        liveness.heartbeat.stop()
    assert _reload(db, orphan).status == JobStatus.FAILED
    assert _reload(db, mine).heartbeat_at > beat_was and _reload(db, mine).status == JobStatus.RUNNING


# --------------------------------------------------------------------------- what the user sees

def _start_body(demo):
    return {"source_application_id": demo["source"]["id"], "target_application_id": demo["target"]["id"]}


def test_an_orphan_does_not_block_a_new_analysis(client, db, made, demo, monkeypatch):
    from mip.api import analysis as analysis_api

    monkeypatch.setattr(analysis_api.jobs, "submit", lambda *a, **k: None)  # do not run the pipeline here
    orphan = _run(db, made, demo)
    r = client.post(f"{API}/projects/{demo['project']['id']}/analyses", json=_start_body(demo))
    assert r.status_code == 202, r.text
    made.append(db.get(AnalysisRun, r.json()["analysis_id"]))
    assert _reload(db, orphan).status == JobStatus.FAILED


def test_a_run_that_is_really_running_still_blocks(client, db, made, demo, monkeypatch):
    from mip.api import analysis as analysis_api

    monkeypatch.setattr(analysis_api.jobs, "submit", lambda *a, **k: None)
    live = _run(db, made, demo, beat_ago=timedelta(seconds=5))
    r = client.post(f"{API}/projects/{demo['project']['id']}/analyses", json=_start_body(demo))
    assert r.status_code == 409
    assert r.json()["error"]["details"]["analysis_id"] == live.id


def test_an_orphan_does_not_block_a_scan(client, db, made, demo, monkeypatch):
    from mip.api import projects as projects_api

    monkeypatch.setattr(projects_api.jobs, "submit", lambda *a, **k: None)
    repo_id = demo["repos"]["order-service"]["id"]
    snap = RepositorySnapshot(repository_id=repo_id, status=JobStatus.RUNNING, owner=GHOST, heartbeat_at=utcnow() - timedelta(minutes=10))
    db.add(snap)
    db.commit()
    made.append(snap)
    r = client.post(f"{API}/repositories/{repo_id}/scans")
    assert r.status_code == 202, r.text
    made.append(db.get(RepositorySnapshot, r.json()["id"]))
    assert _reload(db, snap).status == JobStatus.FAILED


def test_an_interrupted_run_is_not_started_when_its_turn_comes(db, made, demo):
    run = _run(db, made, demo, status=JobStatus.QUEUED)
    liveness.recover_interrupted(db)  # marked as interrupted while it waited in the queue
    orchestrator.run_analysis(run.id)
    run = _reload(db, run)
    assert run.status == JobStatus.FAILED and run.started_at is None
    assert db.scalars(select(AgentRun).where(AgentRun.analysis_run_id == run.id)).first() is None


def test_the_columns_are_added_to_a_database_made_before_them(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/old.db")
    Base.metadata.create_all(engine)
    tables = ("analysis_run", "repository_snapshot", "verification_run")
    with engine.begin() as conn:  # what an existing database looks like
        for table in tables:
            for column in ("owner", "heartbeat_at"):
                conn.execute(text(f"ALTER TABLE {table} DROP COLUMN {column}"))
    assert "owner" not in {c["name"] for c in inspect(engine).get_columns("analysis_run")}
    _add_missing_columns(engine)
    for table in tables:
        assert {"owner", "heartbeat_at"} <= {c["name"] for c in inspect(engine).get_columns(table)}
