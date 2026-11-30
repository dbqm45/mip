from __future__ import annotations

import logging
from collections.abc import Iterable
from contextlib import contextmanager
from typing import TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from ..enums import JobStatus
from ..models import AgentRun, AnalysisRun, utcnow
from .contracts import PROMPT_VERSIONS

log = logging.getLogger("mip.agents")
T = TypeVar("T", bound=BaseModel)

HEURISTIC_MODEL = "heuristic-v1"


class AgentContext:
    """Book-keeping for a single agent execution (stored as AGENT_RUN)."""

    def __init__(self, db: Session, run: AgentRun):
        self.db = db
        self.run = run

    def validate(self, model: type[T], items: Iterable[dict]) -> list[T]:
        """Validate raw agent outputs; invalid items are dropped and counted, never persisted as facts."""
        ok: list[T] = []
        for raw in items:
            try:
                ok.append(model.model_validate(raw))
            except ValidationError as exc:
                self.run.rejected_outputs += 1
                log.warning("agent %s produced invalid output: %s", self.run.agent_name, exc.errors()[:2])
        return ok


@contextmanager
def agent_run(db: Session, analysis: AnalysisRun, name: str, input_summary: dict | None = None,
              model: str | None = None, prompt_version: str | None = None):
    model = model or HEURISTIC_MODEL
    run = AgentRun(
        analysis_run_id=analysis.id,
        agent_name=name,
        model=model,
        prompt_version=prompt_version or PROMPT_VERSIONS.get(name),
        status=JobStatus.RUNNING,
        input_summary=input_summary or {},
        started_at=utcnow(),
    )
    db.add(run)
    db.flush()
    ctx = AgentContext(db, run)
    try:
        yield ctx
        run.status = JobStatus.COMPLETED
    except Exception as exc:
        run.status = JobStatus.FAILED
        run.error = f"{type(exc).__name__}: {exc}"[:2000]
        raise
    finally:
        run.finished_at = utcnow()
        db.flush()
