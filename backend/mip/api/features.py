"""P1 — Features & Mapping, human review; P2 — decision history."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..agents.recommendation import PRIORITY, _template
from ..db import get_db
from ..enums import (
    DECISION_TO_REVIEW,
    DecisionType,
    Dimension,
    GapStatus,
    ReviewStatus,
    Severity,
)
from ..models import (
    Application,
    Decision,
    Evidence,
    Feature,
    FeatureMapping,
    Gap,
    MappingTarget,
    MigrationRequirement,
    Project,
    Recommendation,
)
from ..schemas import (
    DecisionOut,
    FeatureCreate,
    FeatureDetail,
    FeatureEdit,
    FeatureOut,
    MappingDetail,
    MappingOut,
    Page,
    RequirementSummary,
    ReviewRequest,
)
from ..services import capabilities, decision_carry, feature_edit, requirements, review_time, status
from .common import (
    ROLE_DOMAIN_EXPERT,
    ApiError,
    Paging,
    acting_as,
    audit_note,
    current_user,
    evidence_out,
    get_or_404,
    mapping_out,
    require_role,
)

router = APIRouter(tags=["features & mapping"])


def _feature_out(f: Feature, ev_count: int) -> FeatureOut:
    out = FeatureOut.model_validate(f)
    out.evidence_count = ev_count
    return out


@router.get("/applications/{application_id}/features", response_model=Page[FeatureOut])
def list_features(
    application_id: str,
    status_: str | None = Query(None, alias="status"),
    capability: str | None = None,
    q: str | None = None,
    include_inactive: bool = False,
    paging: Paging = Depends(),
    db: Session = Depends(get_db),
):
    get_or_404(db, Application, application_id)
    stmt = select(Feature).where(Feature.application_id == application_id)
    if not include_inactive:
        stmt = stmt.where(Feature.active.is_(True))
    if status_:
        stmt = stmt.where(Feature.status.in_(status_.split(",")))
    if capability:
        stmt = stmt.where(Feature.business_capability == capability)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Feature.name).like(like), func.lower(Feature.key).like(like),
                              func.lower(Feature.description).like(like)))
    stmt = stmt.order_by(Feature.business_capability, Feature.key)
    items, total = paging.apply(db, stmt)
    counts = dict(db.execute(select(Evidence.feature_id, func.count()).where(
        Evidence.feature_id.in_([f.id for f in items])).group_by(Evidence.feature_id)).all())
    return Page(items=[_feature_out(f, counts.get(f.id, 0)) for f in items], total=total, page=paging.page, limit=paging.limit)


@router.post("/applications/{application_id}/features", response_model=FeatureOut, status_code=201)
def create_manual_feature(application_id: str, body: FeatureCreate, db: Session = Depends(get_db), user: str = Depends(current_user)):
    get_or_404(db, Application, application_id)
    if db.scalars(select(Feature).where(Feature.application_id == application_id, Feature.key == body.key)).first():
        raise ApiError(409, "duplicate_key", "Feature with this key already exists")
    f = Feature(application_id=application_id, key=body.key, name=body.name, description=body.description,
                business_capability=body.business_capability, kind=body.kind, manual=True, confidence=1.0, components={},
                created_by=user)
    db.add(f)
    db.commit()
    return _feature_out(f, 0)


@router.patch("/features/{feature_id}", response_model=FeatureOut)
def edit_feature(feature_id: str, body: FeatureEdit, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Correct the name, the group or the kind (view or process) of a feature. For a domain expert; the name and group of a
    feature found in the code cannot be corrected, since every analysis writes them again."""
    f = get_or_404(db, Feature, feature_id)
    audit_note(request, f"Correction of the feature {f.name}")
    require_role(request, ROLE_DOMAIN_EXPERT)
    try:
        feature_edit.edit(db, f, fields={k: getattr(body, k) for k in body.model_fields_set}, by=user)
    except feature_edit.FeatureEditError as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    db.commit()
    return _feature_out(f, db.scalar(select(func.count()).select_from(Evidence).where(Evidence.feature_id == f.id)) or 0)


@router.get("/features/{feature_id}", response_model=FeatureDetail)
def get_feature(feature_id: str, db: Session = Depends(get_db)):
    f = get_or_404(db, Feature, feature_id)
    out = FeatureDetail(**FeatureOut.model_validate(f).model_dump(exclude={"evidence_count"}),
                        evidence_count=len(f.evidence), evidence=evidence_out(f.evidence))
    run = status.latest_completed_analysis(db, f.application.project_id)
    if run:
        m = db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == run.id,
                                                    FeatureMapping.source_feature_id == f.id)).first()
        out.mapping_id = m.id if m else None
        # reverse lookup for target features: which B features map onto this one
        rev = db.scalars(select(FeatureMapping).join(MappingTarget).where(
            FeatureMapping.analysis_run_id == run.id, MappingTarget.target_feature_id == f.id)).all()
        out.mapped_from = [{"mapping_id": r.id, "feature_id": r.source_feature.id, "name": r.source_feature.name,
                            "status": r.source_feature.status} for r in rev]
    return out


def _with_requirement(db: Session, out: MappingOut) -> MappingOut:
    req = db.scalars(select(MigrationRequirement).where(MigrationRequirement.source_feature_id == out.source_feature.id)).first()
    if req is not None:
        out.requirement = RequirementSummary(**requirements.summary(db, req))
    return out


def _latest_mappings_stmt(db: Session, project_id: str):
    run = status.latest_completed_analysis(db, project_id)
    if run is None:
        return None
    return select(FeatureMapping).where(FeatureMapping.analysis_run_id == run.id)


@router.get("/projects/{project_id}/mappings", response_model=Page[MappingOut])
def list_mappings(
    project_id: str,
    relation_type: str | None = None,
    review_status: str | None = None,
    review_required: bool | None = None,
    capability: str | None = None,
    feature_status: str | None = None,
    q: str | None = None,
    paging: Paging = Depends(),
    db: Session = Depends(get_db),
):
    get_or_404(db, Project, project_id)
    stmt = _latest_mappings_stmt(db, project_id)
    if stmt is None:
        return Page(items=[], total=0, page=paging.page, limit=paging.limit)
    stmt = stmt.join(Feature, Feature.id == FeatureMapping.source_feature_id)
    if relation_type:
        stmt = stmt.where(FeatureMapping.relation_type.in_(relation_type.split(",")))
    if review_status:
        stmt = stmt.where(FeatureMapping.review_status.in_(review_status.split(",")))
    if review_required is not None:
        stmt = stmt.where(FeatureMapping.review_required.is_(review_required))
    if capability:
        stmt = stmt.where(Feature.business_capability == capability)
    if feature_status:
        stmt = stmt.where(Feature.status.in_(feature_status.split(",")))
    if q:
        stmt = stmt.where(func.lower(Feature.name).like(f"%{q.lower()}%"))
    stmt = stmt.order_by(Feature.business_capability, Feature.key)
    items, total = paging.apply(db, stmt)
    return Page(items=[_with_requirement(db, mapping_out(m)) for m in items], total=total, page=paging.page, limit=paging.limit)


@router.get("/mappings/{mapping_id}", response_model=MappingDetail)
def get_mapping(mapping_id: str, db: Session = Depends(get_db)):
    m = get_or_404(db, FeatureMapping, mapping_id)
    base = _with_requirement(db, mapping_out(m))
    decisions = db.scalars(select(Decision).where(Decision.source_feature_id == m.source_feature_id,
                                                  Decision.requirement_id.is_(None))
                           .order_by(Decision.created_at.desc())).all()
    tgt_ev = {t.target_feature.id: evidence_out(t.target_feature.evidence) for t in m.targets if t.target_feature}
    return MappingDetail(**base.model_dump(), decisions=[DecisionOut.model_validate(d) for d in decisions],
                         source_evidence=evidence_out(m.source_feature.evidence), target_evidence=tgt_ev)


@router.post("/mappings/{mapping_id}/review", response_model=MappingDetail)
def review_mapping(mapping_id: str, body: ReviewRequest, request: Request, db: Session = Depends(get_db),
                   user: str = Depends(current_user)):
    m = get_or_404(db, FeatureMapping, mapping_id)
    audit_note(request, f"{body.decision} on the mapping of {m.source_feature.name}")
    if body.decision == DecisionType.DIFFERENT_BY_DESIGN:  # a departure from the requirement: for a domain expert
        require_role(request, ROLE_DOMAIN_EXPERT)
    return apply_review(mapping_id, body, db, user)


def apply_review(mapping_id: str, body: ReviewRequest, db: Session, user: str):
    """The decision itself, without the checks of a request (the demo data is made by the application, not by a person)."""
    m = get_or_404(db, FeatureMapping, mapping_id)
    reviewer = acting_as(user, body.reviewer)
    if body.decision == DecisionType.DIFFERENT_BY_DESIGN and not (body.comment or "").strip():
        raise ApiError(422, "comment_required", "DIFFERENT_BY_DESIGN requires a justification comment")
    db.add(Decision(project_id=m.project_id, mapping_id=m.id, source_feature_id=m.source_feature_id,
                    decision=body.decision, comment=body.comment, reviewer=reviewer, created_by=reviewer,
                    decided_targets=decision_carry.target_keys(m),  # what it was decided on: see decision_carry.py
                    spent_seconds=body.spent_seconds))
    m.review_status = DECISION_TO_REVIEW[body.decision]

    if body.decision == DecisionType.DIFFERENT_BY_DESIGN:
        for g in m.gaps:
            if g.status in (GapStatus.OPEN, GapStatus.IN_PROGRESS):
                g.status = GapStatus.ACCEPTED
    elif body.decision == DecisionType.REJECT_MAPPING:
        if not any(g.category == Dimension.FUNCTIONAL and g.status == GapStatus.OPEN for g in m.gaps):
            src = m.source_feature
            g = Gap(project_id=m.project_id, mapping_id=m.id, category=Dimension.FUNCTIONAL, severity=Severity.HIGH,
                    title=f"No equivalent (mapping rejected): {src.name}",
                    description=f"The reviewer rejected the proposed mapping. {body.comment or ''}".strip(),
                    business_impact="The feature will be lost once application B is switched off.",
                    technical_impact="Implementation required in A.", confidence=1.0, evidence_refs=[])
            db.add(g)
            db.flush()
            db.refresh(g)
            title, desc, ac, tests = _template(g)
            db.add(Recommendation(gap_id=g.id, title=title, description=desc, priority=PRIORITY[Severity.HIGH],
                                  acceptance_criteria=ac, suggested_tests=tests, dependencies=[]))
    elif body.decision == DecisionType.ACCEPT_MAPPING:
        for g in m.gaps:
            if g.status == GapStatus.ACCEPTED:
                g.status = GapStatus.OPEN
        capabilities.join_by_mapping(db, m, by=reviewer)  # the features of A it ties to the one of B are of the same capability
    db.flush()
    status.recompute_project(db, m.project_id)
    db.commit()
    db.refresh(m)
    return get_mapping(m.id, db)


@router.get("/projects/{project_id}/review-time")
def review_time_summary(project_id: str, db: Session = Depends(get_db)):
    """How much time the decisions on mappings took, as the interface measured it (decisions without a measure are not counted)."""
    get_or_404(db, Project, project_id)
    return review_time.summary(db, project_id)


@router.get("/projects/{project_id}/decisions", response_model=list[DecisionOut])
def list_decisions(project_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Project, project_id)
    return db.scalars(select(Decision).where(Decision.project_id == project_id).order_by(Decision.created_at.desc())).all()


@router.get("/projects/{project_id}/capabilities", response_model=list[str])
def list_capabilities(project_id: str, db: Session = Depends(get_db)):
    rows = db.scalars(select(Feature.business_capability).join(Application).where(
        Application.project_id == project_id, Feature.active.is_(True)).distinct()).all()
    return sorted(r for r in rows if r)


_ = ReviewStatus  # re-exported for type hints in docs
