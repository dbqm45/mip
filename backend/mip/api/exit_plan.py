"""The exit plan: what can move, what stands, who it waits for, and the date the switch-off is aimed at."""

from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Project
from ..services import exit_export, not_analysed
from ..services import exit_plan as svc
from .common import audit_note, get_or_404

router = APIRouter(tags=["exit plan"])


class DeadlineBody(BaseModel):
    deadline: date | None = None  # null removes it


@router.get("/projects/{project_id}/exit-plan")
def get_exit_plan(project_id: str, db: Session = Depends(get_db)):
    return svc.build(db, get_or_404(db, Project, project_id))


@router.get("/projects/{project_id}/exit-plan/export")
def export_exit_plan(project_id: str, format: Literal["csv", "markdown"] = "csv", db: Session = Depends(get_db)):
    """The exit plan as a file, with the analysis and the commits it was read from."""
    project = get_or_404(db, Project, project_id)
    if format == "markdown":
        return PlainTextResponse(exit_export.markdown_text(db, project), media_type="text/markdown; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="exit-plan-{project_id[:8]}.md"'})
    return PlainTextResponse(exit_export.csv_text(db, project), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="exit-plan-{project_id[:8]}.csv"'})


@router.get("/projects/{project_id}/not-analysed")
def get_not_analysed(project_id: str, db: Session = Depends(get_db)):
    """Systems and teams outside the scan that features depend on, with the features that lean on them."""
    return not_analysed.build(db, get_or_404(db, Project, project_id))


@router.put("/projects/{project_id}/exit-deadline")
def set_exit_deadline(project_id: str, body: DeadlineBody, request: Request, db: Session = Depends(get_db)):
    """The date the switch-off is aimed at. It only measures the distance on the exit plan; it forecasts nothing."""
    project = get_or_404(db, Project, project_id)
    audit_note(request, f"Exit deadline {'set to ' + body.deadline.isoformat() if body.deadline else 'removed'}")
    svc.set_deadline(project, body.deadline)
    db.commit()
    return {"deadline": body.deadline.isoformat() if body.deadline else None, "days_left": svc.days_left(body.deadline)}
