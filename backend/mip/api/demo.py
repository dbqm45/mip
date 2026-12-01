"""Demo data: a project built from the bundled sample repositories (no repositories of your own needed)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from .. import seed
from ..db import get_db
from ..services import jobs

router = APIRouter(tags=["demo"])


def _state(db: Session) -> dict:
    p = seed.find_demo(db)
    return {"project_id": p.id if p else None, "loading": seed._lock.locked()}


@router.get("/demo")
def demo_status(db: Session = Depends(get_db)):
    return _state(db)


@router.post("/demo")
def load_demo(db: Session = Depends(get_db)):
    """Create the demo project in the background (202), or return the existing one (200)."""
    state = _state(db)
    if state["project_id"] or state["loading"]:
        return JSONResponse(status_code=200, content={**state, "status": "exists" if state["project_id"] else "loading"})
    jobs.submit(seed.seed_demo)
    return JSONResponse(status_code=202, content={"project_id": None, "loading": True, "status": "QUEUED",
                                                  "status_url": "/api/v1/demo"})
