"""Migration requirements, equivalence assessments and the human decisions on them."""

from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..enums import GapStatus, QuestionStatus, RequirementDecision
from ..models import (Decision, EquivalenceAssessment, Feature, FeatureMapping, FeatureUsage, FeatureUser, MigrationRequirement,
                      Prerequisite, Project, Question, Variant)
from ..schemas import (AssessmentOut, AssessmentRecord, DecisionOut, Page, PrerequisiteOut, QuestionOut, RequirementDecisionRequest,
                       RequirementDetail, RequirementOut, UsageOut, UserOut, VariantOut)
from ..services import prerequisites as prereq_svc
from ..services import questions as question_svc
from ..services import requirements as svc
from ..services import queue, status
from ..services import usage as usage_svc
from ..services import users as user_svc
from ..services import variants as variant_svc
from ..services.verdict import variant_verdict, verdict_for
from .common import ROLE_DOMAIN_EXPERT, ApiError, Paging, acting_as, audit_note, current_user, feature_ref, get_or_404, require_role

router = APIRouter(tags=["migration requirements"])


def _open_gaps(db: Session, req: MigrationRequirement) -> int:
    run = status.latest_completed_analysis(db, req.project_id)
    if run is None:
        return 0
    m = db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == run.id,
                                                FeatureMapping.source_feature_id == req.source_feature_id)).first()
    return sum(1 for g in m.gaps if g.status in (GapStatus.OPEN, GapStatus.IN_PROGRESS)) if m else 0


def variant_out(v: Variant, open_qs: list[Question]) -> VariantOut:
    verdict, why = variant_verdict(v, open_qs)
    own = [q for q in open_qs if q.variant_id == v.id]
    return VariantOut(id=v.id, requirement_id=v.requirement_id, name=v.name, outcome=v.outcome, rationale=v.rationale, verdict=verdict,
                      verdict_reason=why, open_questions=len(own), blocking_questions=len(question_svc.blocking(own)))


@dataclass
class Declared:
    """What people declared about one requirement, read once: its open questions, variants, prerequisites and users."""

    open_qs: list[Question] = field(default_factory=list)
    variants: list[Variant] = field(default_factory=list)
    prerequisites: list[Prerequisite] = field(default_factory=list)
    users: list[FeatureUser] = field(default_factory=list)
    usage: list[FeatureUsage] = field(default_factory=list)


def declared_for(db: Session, req: MigrationRequirement, open_qs: list[Question] | None = None) -> Declared:
    return Declared(question_svc.open_for(db, req.id) if open_qs is None else open_qs, variant_svc.for_requirement(db, req.id),
                    prereq_svc.for_requirement(db, req.id), user_svc.for_feature(db, req.source_feature_id),
                    usage_svc.for_feature(db, req.source_feature_id))


def user_out(u: FeatureUser) -> UserOut:
    return UserOut.model_validate(u)


def prerequisite_out(p: Prerequisite) -> PrerequisiteOut:
    return PrerequisiteOut(id=p.id, requirement_id=p.requirement_id, title=p.title, kind=p.kind, target_requirement_id=p.target_requirement_id,
                           target_feature=p.target.source_feature.name if p.target is not None else None, team=p.team,
                           external_ref=p.external_ref, who=prereq_svc.who(p), status=prereq_svc.status_of(p), certainty=p.certainty,
                           holds=prereq_svc.holds(p), source_note=p.source_note, closing_note=p.closing_note)


def _out(db: Session, req: MigrationRequirement, latest: EquivalenceAssessment | None, d: Declared | None = None) -> RequirementOut:
    d = d or declared_for(db, req)
    open_qs = d.open_qs
    verdict, why = verdict_for(req, latest.outcome if latest else None, latest.rationale if latest else None, open_qs, d.variants,
                               d.prerequisites)
    return RequirementOut(
        variants=[variant_out(v, open_qs) for v in d.variants],
        users=[user_out(u) for u in d.users], usage=[UsageOut.model_validate(u) for u in d.usage], prerequisites=[prerequisite_out(p) for p in d.prerequisites],
        feature_kind=req.source_feature.kind, feature_manual=req.source_feature.manual,
        scope=req.scope, scope_reason=req.scope_reason, sunset_blocker=req.sunset_blocker,
        sunset_blocker_reason=req.sunset_blocker_reason, verdict=verdict, verdict_reason=why,
        owner_team=req.owner_team, owner_source=req.owner_source, owner_certainty=req.owner_certainty,
        open_questions=len(open_qs), blocking_questions=len(question_svc.blocking(open_qs)),
        inventory=(req.source_feature.components or {}).get("inventory"),
        id=req.id, project_id=req.project_id, feature=feature_ref(req.source_feature),
        capability=req.capability.name if req.capability else None,
        transformation_type=req.transformation_type, transformation_proposed=req.transformation_proposed,
        migration_status=req.migration_status, lifecycle_state=req.lifecycle_state,
        acceptance_criteria=req.acceptance_criteria or [], rationale=req.rationale, retirement=req.retirement,
        deviations=req.deviations or [], blocker=req.blocker, needs_input_from=req.needs_input_from,
        approved_by=req.approved_by, approved_role=req.approved_role, approved_at=req.approved_at,
        outcome=latest.outcome if latest else None, outcome_rationale=latest.rationale if latest else None,
        open_gaps=_open_gaps(db, req))


def _detail(db: Session, req: MigrationRequirement) -> RequirementDetail:
    history = db.scalars(select(EquivalenceAssessment).where(EquivalenceAssessment.requirement_id == req.id)
                         .order_by(EquivalenceAssessment.created_at.desc())).all()
    decisions = db.scalars(select(Decision).where(Decision.requirement_id == req.id).order_by(Decision.created_at.desc())).all()
    questions = db.scalars(select(Question).where(Question.requirement_id == req.id).order_by(Question.created_at.desc())).all()
    open_qs = [q for q in questions if q.status == QuestionStatus.OPEN][::-1]  # the oldest first, as the verdict names them
    return RequirementDetail(**_out(db, req, history[0] if history else None, declared_for(db, req, open_qs)).model_dump(),
                             assessments=[AssessmentOut.model_validate(a) for a in history],
                             decisions=[DecisionOut.model_validate(d) for d in decisions],
                             questions=[QuestionOut.model_validate(q) for q in questions])


@router.get("/projects/{project_id}/requirements", response_model=Page[RequirementOut])
def list_requirements(
    project_id: str,
    lifecycle_state: str | None = None,
    migration_status: str | None = None,
    transformation_type: str | None = None,
    q: str | None = None,
    paging: Paging = Depends(),
    db: Session = Depends(get_db),
):
    get_or_404(db, Project, project_id)
    stmt = select(MigrationRequirement).join(Feature, Feature.id == MigrationRequirement.source_feature_id).where(
        MigrationRequirement.project_id == project_id)
    if lifecycle_state:
        stmt = stmt.where(MigrationRequirement.lifecycle_state.in_(lifecycle_state.split(",")))
    if migration_status:
        stmt = stmt.where(MigrationRequirement.migration_status.in_(migration_status.split(",")))
    if transformation_type:
        stmt = stmt.where(MigrationRequirement.transformation_type.in_(transformation_type.split(",")))
    if q:
        stmt = stmt.where(Feature.name.ilike(f"%{q}%"))
    items, total = paging.apply(db, stmt.order_by(Feature.business_capability, Feature.key))
    latest: dict[str, EquivalenceAssessment] = {}
    for a in db.scalars(select(EquivalenceAssessment).where(EquivalenceAssessment.requirement_id.in_([r.id for r in items]))
                        .order_by(EquivalenceAssessment.created_at.desc())):
        latest.setdefault(a.requirement_id, a)
    open_qs = question_svc.open_by_requirement(db, project_id)
    variants, prerequisites, users = (variant_svc.by_requirement(db, project_id), prereq_svc.by_requirement(db, project_id),
                                      user_svc.by_feature(db, project_id))
    return Page(items=[_out(db, r, latest.get(r.id), Declared(open_qs.get(r.id, []), variants.get(r.id, []), prerequisites.get(r.id, []),
                                                              users.get(r.source_feature_id, []))) for r in items],
                total=total, page=paging.page, limit=paging.limit)


@router.get("/projects/{project_id}/decision-queue")
def decision_queue(project_id: str, db: Session = Depends(get_db)):
    """What needs a person, riskiest first. Derived from requirements and mappings; nothing is stored."""
    get_or_404(db, Project, project_id)
    return queue.build(db, project_id)


@router.get("/requirements/{requirement_id}", response_model=RequirementDetail)
def get_requirement(requirement_id: str, db: Session = Depends(get_db)):
    return _detail(db, get_or_404(db, MigrationRequirement, requirement_id))


# What a requirement is, what departs from it and what is taken away: for a domain expert, not for everybody who signed in.
EXPERT_DECISIONS = {RequirementDecision.APPROVE_REQUIREMENT, RequirementDecision.WITHDRAW_REQUIREMENT,
                    RequirementDecision.ACCEPT_DEVIATION, RequirementDecision.RETIRE_BY_DESIGN,
                    RequirementDecision.MARK_OUT_OF_SCOPE, RequirementDecision.MARK_IN_SCOPE, RequirementDecision.SET_SUNSET_BLOCKER,
                    RequirementDecision.SET_OWNER}


@router.post("/requirements/{requirement_id}/assessments", response_model=RequirementDetail, status_code=201)
def record_assessment(requirement_id: str, body: AssessmentRecord, request: Request, db: Session = Depends(get_db),
                      user: str = Depends(current_user)):
    """A person's own assessment, for what no analysis can read (a feature listed in a table). For a domain expert; the
    newest assessment counts and the earlier ones stay in the history."""
    req = get_or_404(db, MigrationRequirement, requirement_id)
    audit_note(request, f"Assessment {body.outcome} recorded on the requirement of {req.source_feature.name}")
    require_role(request, ROLE_DOMAIN_EXPERT)
    try:
        svc.record_assessment(db, req, outcome=body.outcome, rationale=body.rationale, by=user)
    except svc.RequirementError as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    db.commit()
    db.refresh(req)
    return _detail(db, req)


@router.post("/requirements/{requirement_id}/decisions", response_model=RequirementDetail)
def decide(requirement_id: str, body: RequirementDecisionRequest, request: Request, db: Session = Depends(get_db),
           user: str = Depends(current_user)):
    req = get_or_404(db, MigrationRequirement, requirement_id)
    feature = db.get(Feature, req.source_feature_id)
    audit_note(request, f"{body.decision} on the requirement of {feature.name if feature else req.source_feature_id}")
    if body.decision in EXPERT_DECISIONS:
        require_role(request, ROLE_DOMAIN_EXPERT)
    reviewer = acting_as(user, body.reviewer)
    try:
        svc.apply_decision(db, req, body.decision, reviewer=reviewer, comment=body.comment,
                           transformation_type=body.transformation_type, acceptance_criteria=body.acceptance_criteria,
                           impact=body.impact, category=body.category, needs_input_from=body.needs_input_from,
                           sunset_blocker=body.sunset_blocker, owner_team=body.owner_team, owner_certainty=body.owner_certainty)
    except svc.RequirementError as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    db.commit()
    db.refresh(req)
    return _detail(db, req)
