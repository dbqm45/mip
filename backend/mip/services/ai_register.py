"""What was sent to a language model, and what it cost (todo #12, #13).

Every request is written down as it was sent: the text (the excerpts of code already stripped of secrets), the files it comes from,
the features it was asked to compare, the tokens and the price. Somebody who has to answer "what left the application, and what did
it cost this month" reads it here. The month and the analysis each have a limit; at 80% of the month's the application says so, and
when a limit is reached no further call is made.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import AiCall

PROMPT_CAP = 30_000  # characters of the text kept: more is a feature with a lot of code, and the hash still tells it apart
ALERT_AT = 0.8


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def month_spent(db: Session, now: datetime | None = None) -> float:
    """What the calls of this calendar month cost, in dollars (a call of a model that has no price counts as nothing)."""
    return float(db.scalar(select(func.coalesce(func.sum(AiCall.cost_usd), 0.0)).where(AiCall.created_at >= month_start(now))) or 0.0)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def find_answer(db: Session, project_id: str, sha256: str, prompt_version: str | None) -> AiCall | None:
    """The newest record of this very request (same text, same version of the prompt) that got an answer, in this project.
    The same request gets the same answer to be paid for once; it is looked for in the project and nowhere else, since the text is
    code of that project."""
    return db.scalars(select(AiCall).where(
        AiCall.project_id == project_id, AiCall.prompt_sha256 == sha256, AiCall.prompt_version == prompt_version,
        AiCall.response.is_not(None), AiCall.error.is_(None), AiCall.provider != "demo").order_by(AiCall.created_at.desc()).limit(1)).first()


def record(db: Session, *, project_id: str, run_id: str, provider: str, model: str | None, prompt_version: str | None,
           jobs: list[tuple[dict, list[dict], list[str]]], results: dict[str, Any], render, files_of, usage_of) -> int:
    """Write down a request for each job. `render` makes the text of a job, `files_of` the files in it, `usage_of` tokens and price.
    A job answered from an earlier record is written down too, with where it came from and no cost."""
    n = 0
    for source, candidates, dims in jobs:
        text = render(source, candidates, dims)
        res = results.get(source["id"])
        tokens, cost = usage_of(res)
        judgement = getattr(res, "judgement", None)
        files = sorted({*files_of(source), *(f for c in candidates for f in files_of(c))})
        db.add(AiCall(project_id=project_id, analysis_run_id=run_id, source_feature_id=source["id"], provider=provider,
                      model=(getattr(res, "model", None) or model), prompt_version=prompt_version,
                      prompt_sha256=digest(text), prompt_chars=len(text), prompt=text[:PROMPT_CAP],
                      files=files, candidates=[c.get("key") for c in candidates], input_tokens=tokens[0], output_tokens=tokens[1],
                      cost_usd=cost, error=getattr(res, "error", None), created_by="analysis",
                      response=judgement.model_dump(mode="json") if judgement is not None else None,
                      reused_from=getattr(res, "reused_from", None)))
        n += 1
    db.flush()
    return n


def spend(db: Session, now: datetime | None = None) -> dict[str, Any]:
    """Where the month stands against its limit, and the limit of an analysis."""
    spent, limit = month_spent(db, now), settings.llm_month_budget_usd
    share = (spent / limit) if limit > 0 else None
    return {"month": month_start(now).strftime("%Y-%m"), "spent_usd": round(spent, 4), "month_budget_usd": limit or None,
            "run_budget_usd": settings.llm_run_budget_usd or None, "share": None if share is None else round(share, 3),
            "alert": share is not None and share >= ALERT_AT, "exhausted": share is not None and share >= 1.0}
