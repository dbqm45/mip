"""How much effort the review of mappings takes, from what the interface measured (todo U05, and the quality metrics of the plan).

A person who opens a mapping and decides takes some seconds; the interface sends them with the decision. They say nothing about
whether the decision was right, only how much time it took to take, so they are summed and put in order, not judged. Decisions
without a number (from the API, the demo, or the analysis) are not counted.
"""

from __future__ import annotations

from statistics import median
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import DecisionType
from ..models import Decision
from . import decision_carry


def _about(values: list[int]) -> dict[str, Any]:
    ordered = sorted(values)
    return {"decisions": len(ordered), "total_seconds": sum(ordered), "median_seconds": median(ordered) if ordered else None,
            "slowest_seconds": ordered[-1] if ordered else None}


def summary(db: Session, project_id: str) -> dict[str, Any]:
    rows = [d for d in db.scalars(select(Decision).where(Decision.project_id == project_id, Decision.requirement_id.is_(None),
                                                         Decision.spent_seconds.is_not(None)))
            if d.decision in DecisionType._value2member_map_ and d.reviewer != decision_carry.ANALYSIS]
    by_kind: dict[str, list[int]] = {}
    for d in rows:
        by_kind.setdefault(d.decision, []).append(d.spent_seconds)
    return {**_about([d.spent_seconds for d in rows]), "by_decision": {k: _about(v) for k, v in sorted(by_kind.items())}}
