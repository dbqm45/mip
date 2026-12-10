"""Business capabilities: see them, give one a new name, put two together (docs/capability-model.md, step 1)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import BusinessCapability, Project
from ..services import capabilities as svc
from .common import ROLE_DOMAIN_EXPERT, ApiError, audit_note, current_user, get_or_404, require_role

router = APIRouter(tags=["capabilities"])


class RenameBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class MergeBody(BaseModel):
    into: str  # the capability to put this one into


@router.get("/projects/{project_id}/areas")
def list_areas(project_id: str, db: Session = Depends(get_db)):
    """The capabilities with their other names and what they hold. (`/projects/{id}/capabilities` is the plain list of names that
    the filters of the Features and Mapping pages use; it stays as it was.)"""
    get_or_404(db, Project, project_id)
    return {"items": svc.listing(db, project_id)}


@router.patch("/capabilities/{capability_id}")
def rename_capability(capability_id: str, body: RenameBody, request: Request, db: Session = Depends(get_db),
                      user: str = Depends(current_user)):
    """Give a capability another name; the old one stays as an alias. For a domain expert."""
    cap = get_or_404(db, BusinessCapability, capability_id)
    audit_note(request, f"capability {cap.name} renamed to {body.name.strip()}")
    require_role(request, ROLE_DOMAIN_EXPERT)
    try:
        svc.rename(db, cap, body.name, by=user)
    except svc.CapabilityError as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    db.commit()
    return next(c for c in svc.listing(db, cap.project_id) if c["id"] == cap.id)


@router.post("/capabilities/{capability_id}/merge")
def merge_capability(capability_id: str, body: MergeBody, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Put this capability into another one: its features and requirements move, its name stays as an alias. For a domain expert."""
    cap = get_or_404(db, BusinessCapability, capability_id)
    into = get_or_404(db, BusinessCapability, body.into)
    audit_note(request, f"capability {cap.name} put into {into.name}")
    require_role(request, ROLE_DOMAIN_EXPERT)
    try:
        svc.merge(db, cap, into, by=user)
    except svc.CapabilityError as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    db.commit()
    return next(c for c in svc.listing(db, into.project_id) if c["id"] == into.id)
