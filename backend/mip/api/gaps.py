"""P1 — Gaps & Recommendations."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Feature, FeatureMapping, Gap, Project, Recommendation
from ..schemas import (
    GapDetail,
    GapOut,
    GapUpdate,
    Page,
    RecommendationOut,
    RecommendationUpdate,
    RecommendationWithContext,
)
from ..services import status
from .common import Paging, audit_note, feature_ref, get_or_404

router = APIRouter(tags=["gaps & recommendations"])

SEVERITY_ORDER = case({"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}, value=Gap.severity, else_=4)


def _gap_out(g: Gap) -> GapOut:
    return GapOut(
        id=g.id, mapping_id=g.mapping_id, category=g.category, severity=g.severity, status=g.status, title=g.title,
        description=g.description, business_impact=g.business_impact, technical_impact=g.technical_impact,
        confidence=g.confidence, feature=feature_ref(g.mapping.source_feature), recommendations=len(g.recommendations),
    )


@router.get("/projects/{project_id}/gaps", response_model=Page[GapOut])
def list_gaps(
    project_id: str,
    category: str | None = None,
    severity: str | None = None,
    status_: str | None = Query(None, alias="status"),
    capability: str | None = None,
    feature_id: str | None = None,
    paging: Paging = Depends(),
    db: Session = Depends(get_db),
):
    get_or_404(db, Project, project_id)
    run = status.latest_completed_analysis(db, project_id)
    if run is None:
        return Page(items=[], total=0, page=paging.page, limit=paging.limit)
    stmt = (select(Gap).join(FeatureMapping).join(Feature, Feature.id == FeatureMapping.source_feature_id)
            .where(FeatureMapping.analysis_run_id == run.id))
    if category:
        stmt = stmt.where(Gap.category.in_(category.split(",")))
    if severity:
        stmt = stmt.where(Gap.severity.in_(severity.split(",")))
    if status_:
        stmt = stmt.where(Gap.status.in_(status_.split(",")))
    if capability:
        stmt = stmt.where(Feature.business_capability == capability)
    if feature_id:
        stmt = stmt.where(Feature.id == feature_id)
    stmt = stmt.order_by(SEVERITY_ORDER, Feature.business_capability, Gap.title)
    items, total = paging.apply(db, stmt)
    return Page(items=[_gap_out(g) for g in items], total=total, page=paging.page, limit=paging.limit)


@router.get("/gaps/{gap_id}", response_model=GapDetail)
def get_gap(gap_id: str, db: Session = Depends(get_db)):
    g = get_or_404(db, Gap, gap_id)
    return GapDetail(**_gap_out(g).model_dump(), evidence_refs=g.evidence_refs or [],
                     recommendation_items=[RecommendationOut.model_validate(r) for r in g.recommendations])


@router.patch("/gaps/{gap_id}", response_model=GapDetail)
def update_gap(gap_id: str, body: GapUpdate, request: Request, db: Session = Depends(get_db)):
    g = get_or_404(db, Gap, gap_id)
    audit_note(request, f"gap {g.title}: {g.status} to {body.status}")
    g.status = body.status
    db.commit()
    return get_gap(gap_id, db)


@router.get("/gaps/{gap_id}/recommendations", response_model=list[RecommendationOut])
def gap_recommendations(gap_id: str, db: Session = Depends(get_db)):
    return get_or_404(db, Gap, gap_id).recommendations


@router.patch("/recommendations/{recommendation_id}", response_model=RecommendationOut)
def update_recommendation(recommendation_id: str, body: RecommendationUpdate, request: Request, db: Session = Depends(get_db)):
    r = get_or_404(db, Recommendation, recommendation_id)
    changed = ", ".join(body.model_dump(exclude_unset=True))
    audit_note(request, f"recommendation {r.title} edited: {changed}")
    return apply_recommendation_update(r, body, db)


def apply_recommendation_update(r: Recommendation, body: RecommendationUpdate, db: Session):
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(r, k, (v.strip() or None) if k == "ticket" and v is not None else v)
    if body.priority is not None:
        r.priority_by_hand = True
    db.commit()
    return r


@router.get("/projects/{project_id}/recommendations", response_model=Page[RecommendationWithContext])
def list_recommendations(
    project_id: str,
    priority: str | None = None,
    category: str | None = None,
    status_: str | None = Query(None, alias="status"),
    assignee: str | None = None,
    paging: Paging = Depends(),
    db: Session = Depends(get_db),
):
    """Migration backlog across the latest analysis (extension of the API backlog for the UI)."""
    get_or_404(db, Project, project_id)
    run = status.latest_completed_analysis(db, project_id)
    if run is None:
        return Page(items=[], total=0, page=paging.page, limit=paging.limit)
    stmt = (select(Recommendation).join(Gap).join(FeatureMapping).join(Feature, Feature.id == FeatureMapping.source_feature_id)
            .where(FeatureMapping.analysis_run_id == run.id))
    if priority:
        stmt = stmt.where(Recommendation.priority.in_(priority.split(",")))
    if category:  # the category of the gap the task comes from
        stmt = stmt.where(Gap.category.in_(category.split(",")))
    if status_:
        stmt = stmt.where(Recommendation.status.in_(status_.split(",")))
    if assignee:
        stmt = stmt.where(Recommendation.assignee == assignee)
    # P1 first, and within a priority the most severe gaps first (Critical before High, and so on)
    stmt = stmt.order_by(Recommendation.priority, SEVERITY_ORDER, Feature.business_capability, Recommendation.title)
    items, total = paging.apply(db, stmt)
    out = [
        RecommendationWithContext(
            **RecommendationOut.model_validate(r).model_dump(), gap_title=r.gap.title, gap_category=r.gap.category,
            gap_severity=r.gap.severity, feature=feature_ref(r.gap.mapping.source_feature),
        )
        for r in items
    ]
    return Page(items=out, total=total, page=paging.page, limit=paging.limit)
