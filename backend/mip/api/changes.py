"""Continuous migration intelligence: GitHub webhook, pending repository changes, refresh and the migration timeline."""

from __future__ import annotations

import hashlib
import hmac
import json

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Project, Repository
from ..schemas import AnalysisAccepted
from ..services import changes, jobs, timeline
from .common import ApiError, current_user, get_or_404

router = APIRouter(tags=["continuous analysis"])


def _secret() -> str:
    return settings.github_webhook_secret


@router.post("/webhooks/github")
async def github_webhook(request: Request, db: Session = Depends(get_db)):
    """Receives push events. Only the signature proves the sender, so without a configured secret the endpoint is off."""
    secret = _secret()
    if not secret:
        raise ApiError(503, "webhook_disabled", "The GitHub webhook is not configured (MIP_GITHUB_WEBHOOK_SECRET)")
    body = await request.body()
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, request.headers.get("x-hub-signature-256", "")):
        raise ApiError(401, "bad_signature", "The signature of the payload does not match")
    event = request.headers.get("x-github-event", "")
    if event == "ping":
        return {"ok": True}
    if event != "push":
        return {"recorded": 0, "ignored": f"event {event or 'unknown'} is not used"}
    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise ApiError(400, "invalid_json", "The payload is not valid JSON") from exc
    result = changes.record_push(db, payload, request.headers.get("x-github-delivery"))
    db.commit()
    return result


@router.get("/projects/{project_id}/changes")
def repository_changes(project_id: str, db: Session = Depends(get_db)):
    """Pushes the latest analysis has not taken into account, per side, plus the newest ones."""
    get_or_404(db, Project, project_id)
    pending = changes.pending(db, project_id)
    repos = {r.id: r.name for r in db.scalars(select(Repository))}
    return {
        "pending": {"source": sum(1 for c in pending if c.side == "SOURCE"), "target": sum(1 for c in pending if c.side == "TARGET")},
        "repositories": sorted({repos.get(c.repository_id, "?") for c in pending}),
        "items": [{"id": c.id, "side": c.side, "repository": repos.get(c.repository_id), "branch": c.branch, "commit_sha": c.commit_sha,
                   "pusher": c.pusher, "message": c.message, "at": c.created_at} for c in pending[:20]],
    }


@router.post("/projects/{project_id}/refresh", response_model=AnalysisAccepted, status_code=202)
def refresh(project_id: str, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Rescan the repositories that changed and analyse again. Earlier analyses stay."""
    get_or_404(db, Project, project_id)
    try:
        run = changes.start_refresh(db, project_id, user)
    except ValueError as exc:
        messages = {"nothing_to_refresh": (409, "No repository has changed since the last analysis"),
                    "analysis_in_progress": (409, "An analysis is already running"),
                    "no_analysis": (409, "Run a first analysis before refreshing")}
        status_code, message = messages[str(exc)]
        raise ApiError(status_code, str(exc), message) from exc
    db.commit()
    jobs.submit(changes.refresh_job, run.id)
    return AnalysisAccepted(analysis_id=run.id, status=run.status, status_url=f"/api/v1/analyses/{run.id}")


@router.get("/projects/{project_id}/timeline")
def migration_timeline(project_id: str, limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    get_or_404(db, Project, project_id)
    return timeline.build(db, project_id, limit)
