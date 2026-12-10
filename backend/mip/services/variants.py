"""Variants of a requirement: the contexts in which it may be answered differently (Transit, Home, Workplace).

A variant is added, judged by a person (with reasons) and removed; each step is in the decision history of the requirement.
Its open questions hold back that variant only. How the variants make the verdict is in `verdict.py`.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import AssessmentOutcome as Outcome
from ..enums import QuestionStatus
from ..models import Decision, MigrationRequirement, Question, Variant
from .requirements import PERSON_OUTCOMES

VARIANT_ADDED, VARIANT_ASSESSED, VARIANT_REMOVED = "VARIANT_ADDED", "VARIANT_ASSESSED", "VARIANT_REMOVED"


class VariantError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


def by_requirement(db: Session, project_id: str) -> dict[str, list[Variant]]:
    out: dict[str, list[Variant]] = {}
    for v in db.scalars(select(Variant).where(Variant.project_id == project_id).order_by(Variant.created_at, Variant.name)):
        out.setdefault(v.requirement_id, []).append(v)
    return out


def for_requirement(db: Session, requirement_id: str) -> list[Variant]:
    return list(db.scalars(select(Variant).where(Variant.requirement_id == requirement_id).order_by(Variant.created_at, Variant.name)))


def _log(db: Session, req: MigrationRequirement, kind: str, text: str, by: str) -> None:
    db.add(Decision(project_id=req.project_id, source_feature_id=req.source_feature_id, requirement_id=req.id, decision=kind,
                    comment=text, reviewer=by, reviewer_role="DOMAIN_EXPERT", created_by=by))


def add(db: Session, req: MigrationRequirement, *, name: str, by: str) -> Variant:
    name = " ".join(name.split())
    if not name:
        raise VariantError(422, "name_required", "A variant needs a name, for example Transit")
    if any(v.name.lower() == name.lower() for v in for_requirement(db, req.id)):
        raise VariantError(409, "duplicate_variant", f"The requirement already has a variant called {name}")
    v = Variant(project_id=req.project_id, requirement_id=req.id, name=name, created_by=by)
    db.add(v)
    _log(db, req, VARIANT_ADDED, f"Variant {name}", by)
    db.flush()
    return v


def assess(db: Session, variant: Variant, *, outcome: str | None, rationale: str | None, by: str) -> Variant:
    """A person's judgement of one variant. No outcome takes the judgement back, and the variant is not known again."""
    req = variant.requirement
    if outcome is None:
        variant.outcome, variant.rationale = None, None
        _log(db, req, VARIANT_ASSESSED, f"{variant.name}: judgement taken back", by)
    else:
        if outcome not in PERSON_OUTCOMES:
            raise VariantError(422, "outcome_not_allowed", "A person records one of: equivalent, equivalent with approved deviations, partial, not equivalent")
        text = (rationale or "").strip()
        if not text:
            raise VariantError(422, "rationale_required", "A judgement needs the reasons it rests on")
        variant.outcome, variant.rationale = Outcome(outcome), text
        _log(db, req, VARIANT_ASSESSED, f"{variant.name}: {outcome}: {text}", by)
    db.flush()
    return variant


def remove(db: Session, variant: Variant, *, by: str) -> None:
    """Remove a variant. What was asked about it only was for it, so those questions are dropped, not left to hold back the rest."""
    req = variant.requirement
    for q in db.scalars(select(Question).where(Question.variant_id == variant.id)):
        if q.status == QuestionStatus.OPEN:
            q.status, q.drop_reason = QuestionStatus.DROPPED, f"The variant {variant.name} was removed"
        q.variant_id = None
    _log(db, req, VARIANT_REMOVED, f"Variant {variant.name}", by)
    db.delete(variant)
    db.flush()
