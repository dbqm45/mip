"""A decision on a mapping that survives a new analysis only while it still holds (todo #18).

A person decided "this feature of B is that feature of A". The next analysis carries the decision over, by the feature of B. But
an analysis may now map the same feature of B to something else, and an acceptance that nobody gave to that would be a silent
one. So a decision keeps the targets it was taken on (`Decision.decided_targets`), and after an analysis the mappings that carry a
decision are compared with it: when the targets differ, the mapping goes back to review as "changed since you decided", with a
sentence saying what it was and what it is, and a decision of the analysis in the history. A decision taken before the targets
were kept (None) is carried as it always was.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import DecisionType, ReviewStatus
from ..models import Decision, FeatureMapping

ANALYSIS = "analysis"  # who sends a decision back: the analysis, not a person
DECIDED = (ReviewStatus.ACCEPTED, ReviewStatus.REJECTED, ReviewStatus.DIFFERENT_BY_DESIGN)


def target_keys(m: FeatureMapping) -> list[str]:
    """The keys of the target features a mapping points to, sorted."""
    return sorted(t.target_feature.key for t in m.targets if t.target_feature is not None)


def _say(keys: list[str]) -> str:
    return ", ".join(keys) if keys else "nothing"


def reconcile(db: Session, project_id: str, mappings: list[FeatureMapping]) -> list[Decision]:
    """Send back to review the mappings whose carried decision was taken on other targets than the ones they have now."""
    latest: dict[str, Decision] = {}
    for d in db.scalars(select(Decision).where(Decision.project_id == project_id, Decision.requirement_id.is_(None))
                        .order_by(Decision.created_at.asc())):
        if d.decision in DecisionType._value2member_map_:  # a decision on a mapping, not on a requirement
            latest[d.source_feature_id] = d
    sent: list[Decision] = []
    for m in mappings:
        d = latest.get(m.source_feature_id)
        if d is None or m.review_status not in DECIDED or d.decided_targets is None:
            continue
        current = target_keys(m)
        if current == sorted(d.decided_targets):
            continue
        m.review_status, m.review_required = ReviewStatus.NEEDS_REVIEW, True
        note = Decision(project_id=project_id, mapping_id=m.id, source_feature_id=m.source_feature_id, decision=DecisionType.NEEDS_REVIEW,
                        comment=f"Changed since you decided: you decided on {_say(sorted(d.decided_targets))}; "
                                f"the analysis now maps it to {_say(current)}.",
                        reviewer=ANALYSIS, reviewer_role=None, created_by=ANALYSIS, decided_targets=current)
        db.add(note)
        sent.append(note)
    db.flush()
    return sent
