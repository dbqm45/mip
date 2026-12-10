"""Decision queue: what needs a person, in the order it is worth looking at.

Derived, nothing stored. Confidence only orders items inside a group; it never settles anything.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import AssessmentOutcome as Outcome
from ..enums import DecisionType, GapStatus, ReviewStatus, Scope
from ..enums import RequirementState as State
from ..models import Decision, EquivalenceAssessment, Feature, FeatureMapping, MigrationRequirement
from . import decision_carry
from . import questions as question_svc
from . import status as status_svc

# group order = priority; the label is shown to the user
KINDS: dict[str, tuple[int, str]] = {
    "changed": (0, "Changed since you decided"),
    "gone": (1, "No longer matching"),
    "mapping": (2, "Mapping to review"),
    "approve": (3, "Requirement to approve"),
    "accept": (4, "Ready to accept"),
    "blocked": (5, "Waiting for an answer"),
    "question": (6, "Open question"),
}


def _label(outcome: str | None) -> str:
    return (outcome or "undetermined").replace("_", " ").lower()


def build(db: Session, project_id: str) -> dict[str, Any]:
    run = status_svc.latest_completed_analysis(db, project_id)
    items: list[dict[str, Any]] = []
    if run is None:
        return {"analysis_id": None, "commits": {"source": [], "target": []}, "counts": {}, "total": 0, "items": []}

    mappings = list(db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == run.id)))
    open_gaps = {m.id: sum(1 for g in m.gaps if g.status in (GapStatus.OPEN, GapStatus.IN_PROGRESS)) for m in mappings}
    mapping_of = {m.source_feature_id: m for m in mappings}
    # what was left out of scope is not for anybody to decide on
    reqs = list(db.scalars(select(MigrationRequirement).where(
        MigrationRequirement.project_id == project_id, MigrationRequirement.scope == Scope.IN_SCOPE,
        MigrationRequirement.lifecycle_state.in_([State.DRAFT, State.NEEDS_REVIEW, State.APPROVED]))))
    open_qs = question_svc.open_by_requirement(db, project_id)
    latest: dict[str, EquivalenceAssessment] = {}
    for a in db.scalars(select(EquivalenceAssessment).where(EquivalenceAssessment.requirement_id.in_([r.id for r in reqs]))
                        .order_by(EquivalenceAssessment.created_at.desc())):
        latest.setdefault(a.requirement_id, a)

    def add(kind: str, name: str, key: str, capability: str | None, reason: str, *, requirement_id: str | None, mapping_id: str | None,
            confidence: float | None, gaps: int, outcome: str | None = None) -> None:
        items.append({"kind": kind, "label": KINDS[kind][1], "feature": name, "feature_key": key, "capability": capability, "reason": reason,
                      "requirement_id": requirement_id, "mapping_id": mapping_id, "confidence": confidence,
                      "open_gaps": gaps, "outcome": outcome})

    for r in reqs:
        a = latest.get(r.id)
        outcome = a.outcome if a else None
        m = mapping_of.get(r.source_feature_id)
        f = r.source_feature
        common = dict(requirement_id=r.id, mapping_id=m.id if m else None, confidence=a.confidence if a else None,
                      gaps=open_gaps.get(m.id, 0) if m else 0, outcome=outcome)
        if r.lifecycle_state == State.NEEDS_REVIEW:
            add("changed", f.name, f.key, f.business_capability, f"The assessment changed after it was accepted: now {_label(outcome)}.", **common)
        elif r.lifecycle_state == State.DRAFT:
            add("approve", f.name, f.key, f.business_capability,
                f"Proposed as {r.transformation_type.replace('_', ' ').lower()}; assessment {_label(outcome)}.", **common)
        elif r.blocker:
            add("blocked", f.name, f.key, f.business_capability,
                f"{r.blocker}" + (f" (waiting for {r.needs_input_from})" if r.needs_input_from else ""), **common)
        elif question_svc.blocking(open_qs.get(r.id, [])):
            holding = question_svc.blocking(open_qs[r.id])
            add("question", f.name, f.key, f.business_capability,
                f"{holding[0].text} (waiting for {', '.join(sorted({q.asked_of for q in holding}))})"
                + (f"; {len(holding) - 1} more" if len(holding) > 1 else ""), **common)
        elif outcome in (Outcome.EQUIVALENT, Outcome.EQUIVALENT_WITH_APPROVED_DEVIATIONS):
            add("accept", f.name, f.key, f.business_capability, f"Assessment is {_label(outcome)}; accept it to close the requirement.", **common)

    # A mapping an analysis sent back, because what it maps now is not what a person decided on, says so in its own words.
    last: dict[str, Decision] = {}
    for d in db.scalars(select(Decision).where(Decision.project_id == project_id, Decision.requirement_id.is_(None))
                        .order_by(Decision.created_at.asc())):
        if d.decision in DecisionType._value2member_map_:
            last[d.source_feature_id] = d
    for m in mappings:
        if m.review_required and m.review_status in (ReviewStatus.PENDING, ReviewStatus.NEEDS_REVIEW):
            f = m.source_feature
            req = next((r for r in reqs if r.source_feature_id == f.id), None)
            sent_back = last.get(f.id) if m.review_status == ReviewStatus.NEEDS_REVIEW else None
            if sent_back is not None and sent_back.reviewer == decision_carry.ANALYSIS and sent_back.comment:
                add("changed", f.name, f.key, f.business_capability, sent_back.comment,
                    requirement_id=req.id if req else None, mapping_id=m.id, confidence=m.confidence, gaps=open_gaps.get(m.id, 0))
                continue
            add("mapping", f.name, f.key, f.business_capability, m.rationale or "The proposed mapping is uncertain.",
                requirement_id=req.id if req else None, mapping_id=m.id, confidence=m.confidence, gaps=open_gaps.get(m.id, 0))

    # A person decided on a feature that the latest analysis does not map at all any more: the decision has nothing to hold on to.
    for fid, d in last.items():
        if fid in mapping_of or d.decision == DecisionType.NEEDS_REVIEW:
            continue
        f = db.get(Feature, fid)
        if f is None:
            continue
        what = d.decision.replace("_MAPPING", "").replace("_", " ").lower()
        add("gone", f.name, f.key, f.business_capability,
            f"You decided ({what}) on this feature, but the latest analysis does not map it to anything. Look at it again or leave it.",
            requirement_id=None, mapping_id=None, confidence=None, gaps=0)

    # Group by priority; inside a group the riskiest first (most open gaps, then lowest confidence).
    items.sort(key=lambda i: (KINDS[i["kind"]][0], -i["open_gaps"], i["confidence"] if i["confidence"] is not None else 0, i["feature"]))
    counts: dict[str, int] = {}
    for i in items:
        counts[i["kind"]] = counts.get(i["kind"], 0) + 1
    snaps = run.snapshots or {}
    return {"analysis_id": run.id, "commits": {"source": snaps.get("source_commits", []), "target": snaps.get("target_commits", [])},
            "counts": counts, "total": len(items), "items": items}

