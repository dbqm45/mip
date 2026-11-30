from __future__ import annotations

from typing import Any, TypeVar

from fastapi import Header, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..enums import GapStatus
from ..models import Evidence, Feature, FeatureMapping, Gap
from ..schemas import EvidenceOut, FeatureRef, MappingCandidate, MappingOut

M = TypeVar("M")


class ApiError(HTTPException):
    def __init__(self, status_code: int, code: str, message: str, details: Any = None):
        super().__init__(status_code=status_code, detail={"code": code, "message": message, "details": details})


def get_or_404(db: Session, model: type[M], obj_id: str) -> M:
    obj = db.get(model, obj_id)
    if obj is None:
        raise ApiError(404, "not_found", f"{model.__name__} {obj_id} not found")
    return obj


class Paging:
    def __init__(self, page: int = Query(1, ge=1), limit: int = Query(50, ge=1, le=500)):
        self.page = page
        self.limit = limit

    def apply(self, db: Session, stmt):
        total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
        items = db.scalars(stmt.offset((self.page - 1) * self.limit).limit(self.limit)).all()
        return items, total


def current_user(x_user: str | None = Header(default=None)) -> str:
    """MVP identity: X-User header (to be replaced by SSO/OIDC + project-level RBAC)."""
    return (x_user or "anonymous").strip()[:200] or "anonymous"


def feature_ref(f: Feature) -> FeatureRef:
    return FeatureRef.model_validate(f)


def mapping_out(m: FeatureMapping) -> MappingOut:
    cands, coverage = [], {}
    for t in m.targets:
        if t.target_feature_id and t.target_feature:
            cands.append(MappingCandidate(feature=feature_ref(t.target_feature), score=t.score, coverage=t.coverage, reason=t.notes))
        elif t.target_feature_id is None:
            coverage[t.coverage_dimension] = t.coverage
    cands.sort(key=lambda c: -(c.score or 0))
    return MappingOut(
        id=m.id,
        analysis_run_id=m.analysis_run_id,
        source_feature=feature_ref(m.source_feature),
        relation_type=m.relation_type,
        confidence=m.confidence,
        rationale=m.rationale,
        review_required=m.review_required,
        review_status=m.review_status,
        candidates=cands,
        coverage=coverage,
        open_gaps=sum(1 for g in m.gaps if g.status in (GapStatus.OPEN, GapStatus.IN_PROGRESS)),
        method=m.method,
        findings=m.findings or [],
        llm_usage=m.llm_usage,
    )


def evidence_out(items: list[Evidence]) -> list[EvidenceOut]:
    return [EvidenceOut.model_validate(e) for e in items]


def gap_feature(g: Gap) -> Feature:
    return g.mapping.source_feature
