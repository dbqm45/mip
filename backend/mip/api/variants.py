"""Variants of a requirement (Transit, Home, Workplace): added, judged by a person and removed. For a domain expert, because
what a variant is judged to be decides whether the feature can move."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import MigrationRequirement, Variant
from ..schemas import VariantAssess, VariantCreate, VariantOut
from ..services import questions as question_svc
from ..services import variants as svc
from .common import ROLE_DOMAIN_EXPERT, ApiError, audit_note, current_user, get_or_404, require_role
from .requirements import variant_out

router = APIRouter(tags=["variants"])


def _run(db: Session, action):
    try:
        out = action()
    except svc.VariantError as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    db.commit()
    return out


@router.post("/requirements/{requirement_id}/variants", response_model=VariantOut, status_code=201)
def add_variant(requirement_id: str, body: VariantCreate, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    req = get_or_404(db, MigrationRequirement, requirement_id)
    audit_note(request, f"Variant {body.name} added to {req.source_feature.name}")
    require_role(request, ROLE_DOMAIN_EXPERT)
    v = _run(db, lambda: svc.add(db, req, name=body.name, by=user))
    return variant_out(v, question_svc.open_for(db, req.id))


@router.put("/variants/{variant_id}/assessment", response_model=VariantOut)
def assess_variant(variant_id: str, body: VariantAssess, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    v = get_or_404(db, Variant, variant_id)
    audit_note(request, f"Variant {v.name} of {v.requirement.source_feature.name} judged")
    require_role(request, ROLE_DOMAIN_EXPERT)
    _run(db, lambda: svc.assess(db, v, outcome=body.outcome, rationale=body.rationale, by=user))
    return variant_out(v, question_svc.open_for(db, v.requirement_id))


@router.delete("/variants/{variant_id}", status_code=204)
def remove_variant(variant_id: str, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    v = get_or_404(db, Variant, variant_id)
    audit_note(request, f"Variant {v.name} removed from {v.requirement.source_feature.name}")
    require_role(request, ROLE_DOMAIN_EXPERT)
    _run(db, lambda: svc.remove(db, v, by=user))
    return Response(status_code=204)
