"""What people declare about a requirement besides decisions: who uses the feature, and what it waits for (prerequisites).

Saying who uses a feature, or that something is a prerequisite, is information put in by anybody who knows, like a question.
Taking it away (removing a user, marking other work done, dropping a prerequisite) lifts what it held back, so that is for a
domain expert."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import FeatureUser, MigrationRequirement, Prerequisite
from ..schemas import PrerequisiteCreate, PrerequisiteDone, PrerequisiteDrop, PrerequisiteOut, UsageOut, UsagePut, UserOut, UserPut
from ..services import prerequisites as prereq_svc
from ..services import usage as usage_svc
from ..services import users as user_svc
from .common import ROLE_DOMAIN_EXPERT, ApiError, audit_note, current_user, get_or_404, require_role
from .requirements import prerequisite_out, user_out

router = APIRouter(tags=["users and prerequisites"])


def _run(db: Session, action):
    try:
        out = action()
    except (user_svc.UserError, prereq_svc.PrerequisiteError) as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    db.commit()
    return out


@router.post("/requirements/{requirement_id}/users", response_model=UserOut)
def put_user(requirement_id: str, body: UserPut, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Add a group of users of the feature, or change what is said about one that is there (one line per group)."""
    req = get_or_404(db, MigrationRequirement, requirement_id)
    audit_note(request, f"Users of {req.source_feature.name}: {body.user_group}")
    u = _run(db, lambda: user_svc.put(db, req, user_group=body.user_group, access=body.access, certainty=body.certainty,
                                      source_note=body.source_note, by=user))
    return user_out(u)


@router.post("/requirements/{requirement_id}/usage", response_model=UsageOut, status_code=201)
def record_usage(requirement_id: str, body: UsagePut, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Say how much the feature is still used (typed in; nothing here measures it). Anybody who knows may say it; every record stays."""
    req = get_or_404(db, MigrationRequirement, requirement_id)
    audit_note(request, f"Usage of {req.source_feature.name}: {body.actions} in {body.window_days} days")
    try:
        u = usage_svc.record(db, req, actions=body.actions, window_days=body.window_days, last_seen=body.last_seen,
                             certainty=body.certainty, source_note=body.source_note, by=user)
    except usage_svc.UsageError as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    db.commit()
    return UsageOut.model_validate(u)


@router.delete("/users/{user_id}", status_code=204)
def remove_user(user_id: str, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    u = get_or_404(db, FeatureUser, user_id)
    req = db.scalars(select(MigrationRequirement).where(MigrationRequirement.source_feature_id == u.feature_id)).first()
    audit_note(request, f"User group {u.user_group} removed from {u.feature.name}")
    require_role(request, ROLE_DOMAIN_EXPERT)
    _run(db, lambda: user_svc.remove(db, u, req, by=user))
    return Response(status_code=204)


@router.post("/requirements/{requirement_id}/prerequisites", response_model=PrerequisiteOut, status_code=201)
def add_prerequisite(requirement_id: str, body: PrerequisiteCreate, request: Request, db: Session = Depends(get_db),
                     user: str = Depends(current_user)):
    req = get_or_404(db, MigrationRequirement, requirement_id)
    audit_note(request, f"Prerequisite of {req.source_feature.name}: {body.title}")
    p = _run(db, lambda: prereq_svc.add(db, req, title=body.title, kind=body.kind, target_requirement_id=body.target_requirement_id,
                                        team=body.team, external_ref=body.external_ref, certainty=body.certainty,
                                        source_note=body.source_note, by=user))
    return prerequisite_out(p)


@router.post("/prerequisites/{prerequisite_id}/done", response_model=PrerequisiteOut)
def finish_prerequisite(prerequisite_id: str, body: PrerequisiteDone, request: Request, db: Session = Depends(get_db),
                        user: str = Depends(current_user)):
    p = get_or_404(db, Prerequisite, prerequisite_id)
    audit_note(request, f"Prerequisite {p.title} marked done on {p.requirement.source_feature.name}")
    require_role(request, ROLE_DOMAIN_EXPERT)
    _run(db, lambda: prereq_svc.done(db, p, note=body.note, by=user))
    return prerequisite_out(p)


@router.post("/prerequisites/{prerequisite_id}/drop", response_model=PrerequisiteOut)
def drop_prerequisite(prerequisite_id: str, body: PrerequisiteDrop, request: Request, db: Session = Depends(get_db),
                      user: str = Depends(current_user)):
    p = get_or_404(db, Prerequisite, prerequisite_id)
    audit_note(request, f"Prerequisite {p.title} dropped on {p.requirement.source_feature.name}")
    require_role(request, ROLE_DOMAIN_EXPERT)
    _run(db, lambda: prereq_svc.drop(db, p, reason=body.reason, by=user))
    return prerequisite_out(p)
