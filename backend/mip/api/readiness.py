"""Replacement readiness: can the source application be switched off?"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Project, ReadinessAttestation
from ..services import readiness
from .common import ApiError, current_user, get_or_404

router = APIRouter(tags=["replacement readiness"])


class AttestationCreate(BaseModel):
    criterion: str
    status: Literal["MET", "NOT_MET"]
    comment: str = Field(min_length=1, max_length=4000)
    role: Literal["DOMAIN_EXPERT", "BUSINESS", "TECHNICAL"] = "DOMAIN_EXPERT"


@router.get("/projects/{project_id}/replacement-readiness")
def get_readiness(project_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Project, project_id)
    return readiness.build(db, project_id)


@router.post("/projects/{project_id}/replacement-readiness/attestations")
def attest(project_id: str, body: AttestationCreate, db: Session = Depends(get_db), user: str = Depends(current_user)):
    get_or_404(db, Project, project_id)
    try:
        readiness.attest(db, project_id, body.criterion, body.status, body.comment, user, body.role)
    except readiness.ReadinessError as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    db.commit()
    return readiness.build(db, project_id)


@router.get("/projects/{project_id}/replacement-readiness/attestations")
def attestation_history(project_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Project, project_id)
    rows = db.scalars(select(ReadinessAttestation).where(ReadinessAttestation.project_id == project_id)
                      .order_by(ReadinessAttestation.created_at.desc())).all()
    return [{"id": a.id, "criterion": a.criterion, "status": a.status, "comment": a.comment, "by": a.attested_by, "role": a.role,
             "at": a.created_at, "source_commits": a.source_commits, "target_commits": a.target_commits} for a in rows]
