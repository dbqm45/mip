"""The systems and teams the tool has not looked at, that the features depend on (todo G4).

What a feature waits for in somebody else's work (an external prerequisite: "Depends on Driivz") is outside what was scanned. The
tool can say that the feature depends on it, and not whether it is ready: so such a system is shown as "not analysed", with the
features that lean on it, and those that are not known to be harmless are at risk. A lead nobody has checked is shown too (it is a
dependency somebody pointed to); it is marked as such and, as everywhere, holds nothing back.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import PrerequisiteKind, PrerequisiteStatus
from ..models import MigrationRequirement, Project
from . import exit_plan
from . import prerequisites as prereq_svc


def build(db: Session, project: Project) -> dict[str, Any]:
    plan = {i["requirement_id"]: i for i in exit_plan.build(db, project)["items"]}
    reqs = {r.id: r for r in db.scalars(select(MigrationRequirement).where(MigrationRequirement.project_id == project.id))}
    systems: dict[str, dict[str, Any]] = {}
    for rid, prerequisites in prereq_svc.by_requirement(db, project.id).items():
        item = plan.get(rid)
        if item is None or not item["in_scope"] or rid not in reqs:
            continue
        for p in prerequisites:
            if p.kind != PrerequisiteKind.EXTERNAL or prereq_svc.status_of(p) != PrerequisiteStatus.OPEN:
                continue
            s = systems.setdefault(prereq_svc.who(p), {"name": prereq_svc.who(p), "features": []})
            if any(f["requirement_id"] == rid for f in s["features"]):
                continue  # a feature is counted once under a system, whatever it waits for there
            s["features"].append({"requirement_id": rid, "feature": item["feature"], "feature_key": item["feature_key"],
                                  "verdict": item["verdict"], "at_risk": item["at_risk"], "waiting_for": p.title,
                                  "certainty": p.certainty})
    out = [{**s, "count": len(s["features"]), "at_risk": sum(1 for f in s["features"] if f["at_risk"])} for s in systems.values()]
    out.sort(key=lambda s: (-s["at_risk"], -s["count"], s["name"].lower()))
    return {"systems": out, "features": len({f["requirement_id"] for s in out for f in s["features"]}),
            "at_risk": len({f["requirement_id"] for s in out for f in s["features"] if f["at_risk"]})}
