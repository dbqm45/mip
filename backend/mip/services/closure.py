"""Closing a migration (todo #28).

When the source application has been switched off, what the tool keeps of its code has no use and a cost: raw fragments of code
sit in the database. Closing removes them: the excerpts of evidence and of gaps, and the snippets of the scan. What stays is what the
migration decided: the features, the mappings, the decisions with who took them and why, the gaps, the requirements and the plan.

Closing can not be undone (the fragments are gone), so it is asked for by the project's name, and a closed project takes no new scan
or analysis: they would bring the fragments back.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from ..models import AiCall, Application, Evidence, Feature, Gap, Project, Repository, RepositorySnapshot

KEY = "closed"
SNIPPET_KEYS = ("snippet", "snippet_start")


class ClosureError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


def closed(project: Project) -> dict[str, Any] | None:
    return (project.config or {}).get(KEY)


def require_open(project: Project) -> None:
    if closed(project):
        raise ClosureError(409, "migration_closed", "This migration is closed: a new scan or analysis would bring back the code that was removed")


def _strip(value: Any, keys: tuple[str, ...]) -> int:
    """Remove `keys` from every dict inside `value`; how many were removed."""
    n = 0
    if isinstance(value, dict):
        for k in keys:
            if value.pop(k, None) is not None:
                n += 1
        n += sum(_strip(v, keys) for v in value.values())
    elif isinstance(value, list):
        n += sum(_strip(v, keys) for v in value)
    return n


def close(db: Session, project: Project, *, confirm: str, by: str, reason: str | None = None) -> dict[str, Any]:
    if closed(project):
        raise ClosureError(409, "already_closed", "This migration is already closed")
    if confirm.strip() != project.name:
        raise ClosureError(422, "confirmation_mismatch", "Type the name of the project to close it")
    removed = {"evidence_excerpts": 0, "gap_excerpts": 0, "scan_snippets": 0, "feature_snippets": 0, "ai_prompts": 0}
    for c in db.scalars(select(AiCall).where(AiCall.project_id == project.id, AiCall.prompt.is_not(None))):
        c.prompt = None  # the text that was sent to a model is code too; what was sent, when, and what it cost stay
        removed["ai_prompts"] += 1
    app_ids = [a.id for a in db.scalars(select(Application).where(Application.project_id == project.id))]
    feature_ids = [f.id for f in db.scalars(select(Feature).where(Feature.application_id.in_(app_ids)))] if app_ids else []
    if feature_ids:
        for e in db.scalars(select(Evidence).where(Evidence.feature_id.in_(feature_ids), Evidence.excerpt.is_not(None))):
            e.excerpt = None
            removed["evidence_excerpts"] += 1
        for f in db.scalars(select(Feature).where(Feature.id.in_(feature_ids))):
            n = _strip(f.components, SNIPPET_KEYS)
            if n:
                flag_modified(f, "components")
                removed["feature_snippets"] += n
    for g in db.scalars(select(Gap).where(Gap.project_id == project.id)):
        n = _strip(g.evidence_refs, ("excerpt",))
        if n:
            flag_modified(g, "evidence_refs")
            removed["gap_excerpts"] += n
    if app_ids:
        for s in db.scalars(select(RepositorySnapshot).join(Repository).where(Repository.application_id.in_(app_ids))):
            n = _strip(s.artifacts, SNIPPET_KEYS)
            if n:
                flag_modified(s, "artifacts")
                removed["scan_snippets"] += n
    info = {"at": datetime.now(timezone.utc).isoformat(), "by": by, "reason": (reason or "").strip() or None, "removed": removed}
    project.config = {**(project.config or {}), KEY: info}
    db.flush()
    return info
