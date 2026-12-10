"""What was sent to a language model, and what it cost (todo #12, #13)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AiCall, Project
from ..services import ai_register
from .common import Paging, get_or_404

router = APIRouter(tags=["ai"])


def _row(c: AiCall, with_prompt: bool = False) -> dict:
    out = {"id": c.id, "analysis_id": c.analysis_run_id, "source_feature_id": c.source_feature_id, "provider": c.provider, "model": c.model,
           "prompt_version": c.prompt_version, "prompt_sha256": c.prompt_sha256, "prompt_chars": c.prompt_chars, "files": c.files,
           "candidates": c.candidates, "input_tokens": c.input_tokens, "output_tokens": c.output_tokens, "cost_usd": c.cost_usd,
           "error": c.error, "at": c.created_at, "prompt_removed": c.prompt is None,
           "reused_from": c.reused_from}  # the request this answer was taken from, when nothing was sent for it
    if with_prompt:
        out["prompt"] = c.prompt
    return out


@router.get("/ai/spend")
def ai_spend(db: Session = Depends(get_db)):
    """What the calls of this month cost against the limit of the month (the alert is at 80%), and the limit of one analysis."""
    return ai_register.spend(db)


@router.get("/projects/{project_id}/ai-calls")
def ai_calls(project_id: str, analysis_id: str | None = Query(None), paging: Paging = Depends(), db: Session = Depends(get_db)):
    """The requests sent to a model for the project, newest first, without the text (the card of one has it)."""
    get_or_404(db, Project, project_id)
    stmt = select(AiCall).where(AiCall.project_id == project_id).order_by(AiCall.created_at.desc(), AiCall.id)
    if analysis_id:
        stmt = stmt.where(AiCall.analysis_run_id == analysis_id)
    items, total = paging.apply(db, stmt)
    return {"items": [_row(c) for c in items], "total": total, "page": paging.page, "limit": paging.limit,
            "cost_usd": round(sum(c.cost_usd or 0.0 for c in db.scalars(stmt)), 6)}


@router.get("/ai-calls/{call_id}")
def ai_call(call_id: str, db: Session = Depends(get_db)):
    """One request as it was sent: the text, the files it comes from, the features compared, the tokens and the price."""
    return _row(get_or_404(db, AiCall, call_id), with_prompt=True)
