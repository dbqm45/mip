"""Repository changes reported by webhooks, and the refresh that takes them into account.

A push never changes a result by itself: it marks the analysis as out of date. A person starts the refresh, which
rescans only the repositories that changed and runs a new analysis; earlier runs stay as they are.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..enums import JobStatus
from ..models import AnalysisRun, Application, Repository, RepositoryChange, RepositorySnapshot, utcnow
from . import liveness, orchestrator


def normalize_url(url: str | None) -> str:
    """host/owner/repo in lower case, whatever the clone URL looked like (https, ssh, git@host:path, .git suffix)."""
    u = (url or "").strip().lower()
    u = re.sub(r"^[a-z+]+://", "", u)
    u = re.sub(r"^[^@/]+@", "", u)          # user@ or git@
    u = u.replace(":", "/", 1) if re.match(r"^[^/]+:[^/0-9]", u) else u  # host:owner/repo (scp style)
    return re.sub(r"(\.git)?/*$", "", u)


def _candidates(repo: dict[str, Any]) -> set[str]:
    return {normalize_url(repo.get(k)) for k in ("clone_url", "html_url", "ssh_url", "git_url", "url") if repo.get(k)} - {""}


def record_push(db: Session, payload: dict[str, Any], delivery_id: str | None) -> dict[str, Any]:
    """Store a push for every analysed repository it belongs to. Returns what happened, for the webhook response."""
    ref = payload.get("ref") or ""
    if not ref.startswith("refs/heads/") or payload.get("deleted"):
        return {"recorded": 0, "ignored": "not a push to a branch"}
    branch = ref.removeprefix("refs/heads/")
    wanted = _candidates(payload.get("repository") or {})
    if not wanted:
        return {"recorded": 0, "ignored": "the payload names no repository"}
    recorded, other_branch = 0, 0
    for repo in db.scalars(select(Repository)):
        if normalize_url(repo.provider_url) not in wanted:
            continue
        if repo.default_branch and repo.default_branch != branch:
            other_branch += 1  # only the analysed branch counts
            continue
        if delivery_id and db.scalars(select(RepositoryChange).where(
                RepositoryChange.repository_id == repo.id, RepositoryChange.delivery_id == delivery_id)).first():
            continue  # GitHub redelivers; the same delivery is stored once
        app = db.get(Application, repo.application_id)
        head = payload.get("head_commit") or {}
        db.add(RepositoryChange(
            project_id=app.project_id, repository_id=repo.id, side=app.role, delivery_id=delivery_id, branch=branch,
            commit_sha=payload.get("after"), pusher=(payload.get("pusher") or {}).get("name"),
            message=(head.get("message") or "").splitlines()[0][:400] if head.get("message") else None, created_by="github"))
        recorded += 1
    db.flush()
    if recorded:
        return {"recorded": recorded}
    return {"recorded": 0, "ignored": f"branch {branch} is not analysed" if other_branch else "no analysed repository matches"}


def pending(db: Session, project_id: str) -> list[RepositoryChange]:
    return list(db.scalars(select(RepositoryChange).where(
        RepositoryChange.project_id == project_id, RepositoryChange.handled_analysis_id.is_(None))
        .order_by(RepositoryChange.created_at.desc())))


def start_refresh(db: Session, project_id: str, user: str) -> AnalysisRun:
    """Queue an analysis that first rescans the repositories with pending changes. Raises ValueError with a reason."""
    from . import status

    changes = pending(db, project_id)
    if not changes:
        raise ValueError("nothing_to_refresh")
    liveness.recover_interrupted(db)
    if db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == project_id,
                                            AnalysisRun.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))).first():
        raise ValueError("analysis_in_progress")
    last = status.latest_completed_analysis(db, project_id)
    if last is None:
        raise ValueError("no_analysis")
    config = {"trigger": "repository_changes", "changes": [c.id for c in changes]}
    if (last.config or {}).get("mapping_provider"):
        config["mapping_provider"] = last.config["mapping_provider"]
    run = AnalysisRun(project_id=project_id, source_application_id=last.source_application_id,
                      target_application_id=last.target_application_id, scope=list(last.scope or []),
                      status=JobStatus.QUEUED, created_by=user, config=config, snapshots={"source": [], "target": []})
    db.add(run)
    db.flush()
    return run


def refresh_job(run_id: str) -> None:
    """Rescan the changed repositories only (the rest keep their latest snapshot), then analyse."""
    with SessionLocal() as db:
        run = db.get(AnalysisRun, run_id)
        if run is None or run.status in (JobStatus.FAILED, JobStatus.COMPLETED):
            return
        ids = list((run.config or {}).get("changes", []))
        changes = list(db.scalars(select(RepositoryChange).where(RepositoryChange.id.in_(ids))))
        try:
            for repo_id in sorted({c.repository_id for c in changes}):
                repo = db.get(Repository, repo_id)
                snap = RepositorySnapshot(repository_id=repo.id, branch=repo.default_branch, status=JobStatus.QUEUED, created_by=run.created_by)
                db.add(snap)
                db.commit()
                orchestrator._do_scan(db, snap)
        except Exception as exc:
            db.rollback()
            run = db.get(AnalysisRun, run_id)
            run.status, run.finished_at = JobStatus.FAILED, utcnow()
            run.error = f"Rescan failed: {type(exc).__name__}: {exc}"[:2000]
            db.commit()
            return
    orchestrator.run_analysis(run_id)
    with SessionLocal() as db:
        run = db.get(AnalysisRun, run_id)
        if run is not None and run.status == JobStatus.COMPLETED:
            for c in db.scalars(select(RepositoryChange).where(RepositoryChange.id.in_(ids))):
                c.handled_analysis_id = run_id
            db.commit()
