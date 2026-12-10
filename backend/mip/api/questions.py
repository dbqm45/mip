"""Open questions on requirements: put to a person or team, answered with a source, or dropped with a reason."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import MigrationRequirement, Project, Question
from ..schemas import Page, QuestionAnswer, QuestionCreate, QuestionDrop, QuestionOut
from ..services import questions as svc
from .common import ROLE_DOMAIN_EXPERT, ApiError, Paging, audit_note, current_user, get_or_404, require_role

router = APIRouter(tags=["open questions"])


def _wrap(db: Session, action):
    try:
        out = action()
    except svc.QuestionError as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    db.commit()
    return QuestionOut.model_validate(out)


@router.post("/requirements/{requirement_id}/questions", response_model=QuestionOut, status_code=201)
def ask(requirement_id: str, body: QuestionCreate, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    req = get_or_404(db, MigrationRequirement, requirement_id)
    audit_note(request, f"Question to {body.asked_of} about {req.source_feature.name}")
    return _wrap(db, lambda: svc.ask(db, req, text=body.text, asked_of=body.asked_of, weight=body.weight, by=user, due=body.due,
                                      external_ref=body.external_ref, gap_id=body.gap_id, variant_id=body.variant_id))


@router.get("/projects/{project_id}/questions", response_model=Page[QuestionOut])
def list_questions(project_id: str, status: str | None = None, asked_of: str | None = None, weight: str | None = None,
                   paging: Paging = Depends(), db: Session = Depends(get_db)):
    """The questions of a project, for example the open ones put to one team (`?status=OPEN&asked_of=Homekeepers`)."""
    get_or_404(db, Project, project_id)
    stmt = select(Question).where(Question.project_id == project_id)
    if status:
        stmt = stmt.where(Question.status.in_(status.split(",")))
    if asked_of:
        stmt = stmt.where(Question.asked_of.ilike(asked_of))
    if weight:
        stmt = stmt.where(Question.weight.in_(weight.split(",")))
    items, total = paging.apply(db, stmt.order_by(Question.created_at.desc()))
    return Page(items=[QuestionOut.model_validate(q) for q in items], total=total, page=paging.page, limit=paging.limit)


@router.post("/questions/{question_id}/answer", response_model=QuestionOut)
def answer(question_id: str, body: QuestionAnswer, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    q = get_or_404(db, Question, question_id)
    audit_note(request, f"Answer from {q.asked_of} on {q.requirement.source_feature.name}")
    return _wrap(db, lambda: svc.answer(db, q, answer=body.answer, source=body.source, by=user))


@router.post("/questions/{question_id}/drop", response_model=QuestionOut)
def drop(question_id: str, body: QuestionDrop, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Dropping a question lifts what it held back, so it is for a domain expert, like the other things that take something away."""
    q = get_or_404(db, Question, question_id)
    audit_note(request, f"Question to {q.asked_of} dropped on {q.requirement.source_feature.name}")
    require_role(request, ROLE_DOMAIN_EXPERT)
    return _wrap(db, lambda: svc.drop(db, q, reason=body.reason, by=user))
