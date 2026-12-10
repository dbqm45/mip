"""Jobs that outlive the server that ran them.

Scans, analyses and verifications run in threads of the API process. On the platform that process is a container that is
replaced at every deploy, and scaled in and out, so a job can lose its server at any moment. Without this module such a
job stays "running" for ever, and since only one analysis per project (and one scan per repository) may run, it also
blocks the project.

* Every job row records its `owner` (this process) and a `heartbeat_at` that this process refreshes (`beat`).
* A job whose owner is not this process and whose heartbeat is older than `MIP_STALE_AFTER_S` has no server any more:
  `recover_interrupted` marks it as failed with the reason, so that it can be started again. Every server does this
  for the others, and an endpoint that refuses to start a job because "one is running" does it first.
* A server that is stopped in a controlled way marks its own jobs at once (`interrupt_own`).
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from .. import metrics
from ..config import settings
from ..db import session_scope
from ..enums import JobStatus, VerificationResult
from ..instance import INSTANCE_ID
from ..models import AgentRun, AnalysisRun, RepositorySnapshot, VerificationRun, utcnow

log = logging.getLogger("mip.liveness")

ACTIVE = (JobStatus.QUEUED, JobStatus.RUNNING)  # the same words for the states of a verification

# model, the column with the state, the state of an interrupted job, the column that says why
_JOBS: tuple[tuple[Any, str, str, str], ...] = (
    (AnalysisRun, "status", JobStatus.FAILED, "error"),
    (RepositorySnapshot, "status", JobStatus.FAILED, "error"),
    (VerificationRun, "result", VerificationResult.ERROR, "output"),
)

LOST_SERVER = ("Interrupted: the server that was running this job stopped before it was done (a new version may have "
               "been deployed). Start it again.")
SHUTDOWN = "Interrupted: the server was stopped while this job was running (a new version may be being deployed). Start it again."


_KIND = {AnalysisRun: "analysis", RepositorySnapshot: "scan", VerificationRun: "verification"}


def _interrupt(db: Session, job: Any, state_column: str, state: str, reason_column: str, reason: str) -> None:
    metrics.job_finished(_KIND[type(job)], "interrupted")
    setattr(job, state_column, state)
    setattr(job, reason_column, reason)
    if hasattr(job, "finished_at"):
        job.finished_at = utcnow()
    if isinstance(job, AnalysisRun):  # the stage that was in progress shows as failed too, not as running
        for agent in db.scalars(select(AgentRun).where(AgentRun.analysis_run_id == job.id, AgentRun.status == JobStatus.RUNNING)):
            agent.status, agent.error, agent.finished_at = JobStatus.FAILED, reason, utcnow()


def recover_interrupted(db: Session, now: datetime | None = None) -> int:
    """Mark the jobs of servers that have stopped as interrupted. Returns how many."""
    cutoff = (now or utcnow()) - timedelta(seconds=settings.stale_after_s)
    count = 0
    for model, state_column, state, reason_column in _JOBS:
        stale = db.scalars(select(model).where(
            getattr(model, state_column).in_(ACTIVE),
            or_(model.owner.is_(None), model.owner != INSTANCE_ID),  # rows from before the columns existed have no owner
            func.coalesce(model.heartbeat_at, model.created_at) < cutoff,
        )).all()
        for job in stale:
            log.warning("%s %s was left by a server that stopped; marking it as interrupted", model.__name__, job.id)
            _interrupt(db, job, state_column, state, reason_column, LOST_SERVER)
            count += 1
    if count:
        db.commit()
    return count


def interrupt_own(db: Session) -> int:
    """This server is going down: its unfinished jobs are interrupted at once, not after a timeout."""
    count = 0
    for model, state_column, state, reason_column in _JOBS:
        for job in db.scalars(select(model).where(getattr(model, state_column).in_(ACTIVE), model.owner == INSTANCE_ID)):
            _interrupt(db, job, state_column, state, reason_column, SHUTDOWN)
            count += 1
    if count:
        db.commit()
        log.warning("shutting down: %d unfinished job(s) marked as interrupted", count)
    return count


def beat(db: Session, now: datetime | None = None) -> None:
    """A sign of life for every unfinished job of this server."""
    stamp = now or utcnow()
    for model, state_column, _state, _reason in _JOBS:
        db.execute(update(model).where(getattr(model, state_column).in_(ACTIVE), model.owner == INSTANCE_ID)
                   .values(heartbeat_at=stamp, updated_at=model.updated_at))  # not a change of the job: keep updated_at
    db.commit()


class _Heartbeat:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="mip-heartbeat", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self) -> None:
        while not self._stop.wait(settings.heartbeat_s):
            try:
                with session_scope() as db:
                    beat(db)
                    recover_interrupted(db)
            except Exception:  # noqa: BLE001 - a database that is away for a moment must not end the thread
                log.warning("heartbeat failed; will try again", exc_info=True)


heartbeat = _Heartbeat()
