"""The exit plan: what can move, what stands and who it waits for, in one reading for people who are not engineers.

Derived from the requirements, their latest assessments and their open questions (nothing is stored but the deadline).
The verdict of each feature is the one of `verdict.py`; this module only counts and groups.

What "threatens the deadline" means: a feature in scope that cannot move yet (not READY) and that has not been said to be
harmless for the switch-off (a sunset blocker of NO). A feature whose sunset blocker is not answered counts as a threat:
silence is not an answer. This is not a forecast of dates.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import SunsetBlocker, Verdict
from ..models import EquivalenceAssessment, MigrationRequirement, Project
from . import questions as question_svc
from . import status as status_svc
from . import prerequisites as prereq_svc
from . import usage as usage_svc
from . import users as user_svc
from . import variants as variant_svc
from . import verdict as verdict_svc

DEADLINE_KEY = "exit_deadline"  # in Project.config, an ISO date
MOVING = (Verdict.READY, Verdict.NEEDS_WORK, Verdict.BLOCKED, Verdict.UNKNOWN)


def deadline_of(project: Project) -> date | None:
    raw = (project.config or {}).get(DEADLINE_KEY)
    try:
        return date.fromisoformat(raw) if raw else None
    except (TypeError, ValueError):
        return None


def set_deadline(project: Project, deadline: date | None) -> None:
    config = dict(project.config or {})  # a new dict, so that the change is saved
    if deadline is None:
        config.pop(DEADLINE_KEY, None)
    else:
        config[DEADLINE_KEY] = deadline.isoformat()
    project.config = config


def days_left(deadline: date | None, today: date | None = None) -> int | None:
    """Days until the deadline; negative once it has passed."""
    return None if deadline is None else (deadline - (today or datetime.now(timezone.utc).date())).days


def _tally() -> dict[str, int]:
    return {v: 0 for v in MOVING}


def commit_state(g: dict[str, Any]) -> dict[str, Any]:
    """Can the scope of an area be committed to? Not when it is not known what is in it: a feature nobody has assessed, or work that
    has no owner. This says nothing about the work being done; READY features are the ones that need none."""
    why = []
    if g["not_assessed"]:
        why.append(f"{g['not_assessed']} not assessed yet")
    if g["without_owner"]:
        why.append(f"{g['without_owner']} with work and no owner")
    return {"ready_to_commit": not why, "commit_blockers": why}


def build(db: Session, project: Project, today: date | None = None) -> dict[str, Any]:
    run = status_svc.latest_completed_analysis(db, project.id)
    deadline = deadline_of(project)
    left = days_left(deadline, today)
    snaps = (run.snapshots or {}) if run else {}
    analysis = {"id": run.id, "finished_at": run.finished_at, "source_commits": list(snaps.get("source_commits", [])),
                "target_commits": list(snaps.get("target_commits", []))} if run else None

    reqs = list(db.scalars(select(MigrationRequirement).where(MigrationRequirement.project_id == project.id)))
    latest: dict[str, EquivalenceAssessment] = {}
    for a in db.scalars(select(EquivalenceAssessment).where(EquivalenceAssessment.requirement_id.in_([r.id for r in reqs]))
                        .order_by(EquivalenceAssessment.created_at.desc())):
        latest.setdefault(a.requirement_id, a)
    open_qs = question_svc.open_by_requirement(db, project.id)
    all_variants = variant_svc.by_requirement(db, project.id)
    all_prerequisites = prereq_svc.by_requirement(db, project.id)
    all_users = user_svc.by_feature(db, project.id)
    all_usage = usage_svc.latest_by_feature(db, project.id)

    items: list[dict[str, Any]] = []
    verdicts, sunset = _tally(), {s: 0 for s in SunsetBlocker}
    groups: dict[str | None, dict[str, Any]] = {}
    waiting: dict[str, list[dict[str, Any]]] = defaultdict(list)
    out_of_scope = classified = at_risk = needs_owner = 0

    for r in sorted(reqs, key=lambda r: ((r.capability.name if r.capability else "~"), r.source_feature.key)):
        a = latest.get(r.id)
        qs = open_qs.get(r.id, [])
        variants = all_variants.get(r.id, [])
        prerequisites = all_prerequisites.get(r.id, [])
        verdict, why = verdict_svc.verdict_for(r, a.outcome if a else None, a.rationale if a else None, qs, variants, prerequisites)
        in_scope = verdict != Verdict.OUT_OF_SCOPE
        risky = in_scope and verdict != Verdict.READY and r.sunset_blocker != SunsetBlocker.NO
        done = in_scope and verdict_svc.is_classified(r, verdict)
        lacks_owner = in_scope and verdict in (Verdict.NEEDS_WORK, Verdict.BLOCKED) and not r.owner_team
        f = r.source_feature
        items.append({
            "requirement_id": r.id, "feature": f.name, "feature_key": f.key, "kind": f.kind,
            "capability": r.capability.name if r.capability else None, "verdict": verdict, "verdict_reason": why,
            "sunset_blocker": r.sunset_blocker, "owner_team": r.owner_team, "owner_certainty": r.owner_certainty,
            "open_questions": len(qs), "blocking_questions": len(question_svc.blocking(qs)),
            "variants": [{"name": v.name, "verdict": vv, "verdict_reason": vw} for v in variants
                         for vv, vw in [verdict_svc.variant_verdict(v, qs)]],
            "users": [{"user_group": u.user_group, "access": u.access, "certainty": u.certainty} for u in all_users.get(f.id, [])],
            "usage": ({"said": usage_svc.say(u), "actions": u.actions, "window_days": u.window_days, "certainty": u.certainty}
                      if (u := all_usage.get(f.id)) else None),
            "prerequisites": [{"title": p.title, "who": prereq_svc.who(p), "status": prereq_svc.status_of(p), "certainty": p.certainty,
                               "holds": prereq_svc.holds(p)} for p in prerequisites],
            "in_scope": in_scope, "at_risk": risky, "classified": done,
        })
        if not in_scope:
            out_of_scope += 1
            continue
        verdicts[verdict] += 1
        sunset[r.sunset_blocker] = sunset.get(r.sunset_blocker, 0) + 1
        classified += done
        at_risk += risky
        needs_owner += lacks_owner

        g = groups.setdefault(r.capability.name if r.capability else None, {"in_scope": 0, "verdicts": _tally(), "sunset_blockers": 0, "at_risk": 0,
                                                                                  "not_assessed": 0, "without_owner": 0})
        g["in_scope"] += 1
        g["verdicts"][verdict] += 1
        g["sunset_blockers"] += r.sunset_blocker == SunsetBlocker.YES
        g["at_risk"] += risky
        g["not_assessed"] += verdict == Verdict.UNKNOWN
        g["without_owner"] += lacks_owner

        holding = question_svc.blocking(qs)
        names = {v.id: v.name for v in variants}
        for who in sorted({q.asked_of for q in holding}):
            first = next(q for q in holding if q.asked_of == who)
            reason = f"{names[first.variant_id]}: {first.text}" if first.variant_id in names else first.text  # which variant it holds back
            waiting[who].append({"requirement_id": r.id, "feature": f.name, "feature_key": f.key, "reason": reason, "verdict": verdict,
                                 "at_risk": risky})
        for p in prereq_svc.holding(prerequisites):  # waiting for other work, not for an answer
            if any(x["requirement_id"] == r.id for x in waiting[prereq_svc.who(p)]):
                continue  # a feature is counted once under whoever holds it back, whatever the reasons
            waiting[prereq_svc.who(p)].append({"requirement_id": r.id, "feature": f.name, "feature_key": f.key,
                                               "reason": f"Prerequisite: {p.title}", "verdict": verdict, "at_risk": risky})
        if not holding and r.needs_input_from and verdict in (Verdict.NEEDS_WORK, Verdict.BLOCKED):
            waiting[r.needs_input_from].append({"requirement_id": r.id, "feature": f.name, "feature_key": f.key,
                                                "reason": r.blocker or why, "verdict": verdict, "at_risk": risky})

    in_scope_total = len(reqs) - out_of_scope
    return {
        "analysis": analysis,
        "deadline": deadline.isoformat() if deadline else None,
        "days_left": left,
        "counts": {"total": len(reqs), "in_scope": in_scope_total, "out_of_scope": out_of_scope, "verdicts": verdicts,
                   "sunset_blocker": sunset, "classified": classified, "unclassified": in_scope_total - classified,
                   "at_risk": at_risk, "needs_owner": needs_owner},
        "groups": sorted(({"name": name, **g, **commit_state(g)} for name, g in groups.items()), key=lambda g: (-g["at_risk"], g["name"] is None, g["name"] or "")),
        "waiting": sorted(({"who": who, "count": len(rows), "at_risk": sum(1 for x in rows if x["at_risk"]), "items": rows}
                           for who, rows in waiting.items()), key=lambda w: (-w["at_risk"], -w["count"], w["who"])),
        "items": items,
    }
