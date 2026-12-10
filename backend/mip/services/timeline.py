"""Migration timeline: what happened, newest first. Derived from analyses, decisions, attestations and repository changes."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import JobStatus
from ..models import AnalysisRun, Decision, Feature, ReadinessAttestation, Repository, RepositoryChange

DECISION_TITLE = {
    "ACCEPT_MAPPING": "Mapping accepted", "REJECT_MAPPING": "Mapping rejected", "DIFFERENT_BY_DESIGN": "Marked as an intentional difference",
    "NEEDS_REVIEW": "Sent back for analysis", "APPROVE_REQUIREMENT": "Requirement approved", "WITHDRAW_REQUIREMENT": "Requirement withdrawn",
    "ACCEPT_ASSESSMENT": "Assessment accepted", "ACCEPT_DEVIATION": "Deviation accepted", "RETIRE_BY_DESIGN": "Marked as an intentional difference",
    "BLOCK": "Requirement blocked", "UNBLOCK": "Requirement unblocked", "REOPEN": "Requirement reopened",
    "MARK_OUT_OF_SCOPE": "Left out of scope", "MARK_IN_SCOPE": "Back in scope", "SET_SUNSET_BLOCKER": "Sunset blocker answered",
    "SET_OWNER": "Owner set", "QUESTION_ASKED": "Question asked", "QUESTION_ANSWERED": "Question answered",
    "QUESTION_DROPPED": "Question dropped", "ASSESSMENT_RECORDED": "Assessment recorded by a person",
    "FEATURE_EDITED": "Feature corrected",
    "USER_ADDED": "Users of the feature added", "USER_CHANGED": "Users of the feature changed", "USER_REMOVED": "Users of the feature removed",
    "PREREQUISITE_ADDED": "Prerequisite added", "PREREQUISITE_DONE": "Prerequisite done", "PREREQUISITE_DROPPED": "Prerequisite dropped",
    "VARIANT_ADDED": "Variant added", "VARIANT_ASSESSED": "Variant judged by a person", "VARIANT_REMOVED": "Variant removed",
}


def _commits(run: AnalysisRun) -> tuple[list, list]:
    s = run.snapshots or {}
    return list(s.get("source_commits", [])), list(s.get("target_commits", []))


def build(db: Session, project_id: str, limit: int = 100) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []

    runs = list(db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == project_id).order_by(AnalysisRun.created_at.asc())))
    previous: AnalysisRun | None = None
    for r in runs:
        if r.status not in (JobStatus.COMPLETED, JobStatus.FAILED):
            continue
        cfg, (src, tgt) = r.config or {}, _commits(r)
        if r.status == JobStatus.FAILED:
            title, detail = "Analysis failed", r.error or ""
        else:
            title = f"Analysis run again from {cfg['from_stage']}" if cfg.get("from_stage") else (
                "Analysis after repository changes" if cfg.get("trigger") == "repository_changes" else "Analysis completed")
            if previous is None:
                detail = "First analysis."
            else:
                psrc, ptgt = _commits(previous)
                moved = [s for s, same in (("B", psrc == src), ("A", ptgt == tgt)) if not same]
                detail = f"{' and '.join(moved)} changed since the previous analysis." if moved else "Same commits as the previous analysis."
            previous = r
        events.append({"at": r.finished_at or r.created_at, "kind": "analysis", "title": title, "detail": detail,
                       "actor": r.created_by, "analysis_id": r.id, "requirement_id": None})

    names = dict(db.execute(select(Feature.id, Feature.name)).all())
    for d in db.scalars(select(Decision).where(Decision.project_id == project_id).order_by(Decision.created_at.desc()).limit(limit)):
        detail = names.get(d.source_feature_id, "")
        # decision, subject and comment let a client show the decided item with the decision as its state
        events.append({"at": d.created_at, "kind": "decision", "title": DECISION_TITLE.get(d.decision, d.decision),
                       "detail": f"{detail}: {d.comment}" if d.comment else detail, "actor": d.reviewer, "analysis_id": None,
                       "requirement_id": d.requirement_id, "decision": d.decision, "subject": detail or None,
                       "comment": d.comment})

    for a in db.scalars(select(ReadinessAttestation).where(ReadinessAttestation.project_id == project_id)
                        .order_by(ReadinessAttestation.created_at.desc()).limit(limit)):
        events.append({"at": a.created_at, "kind": "attestation", "title": f"Readiness: {a.criterion.replace('_', ' ')} "
                       f"{'confirmed' if a.status == 'MET' else 'rejected'}", "detail": a.comment, "actor": a.attested_by,
                       "analysis_id": None, "requirement_id": None})

    repos = {r.id: r.name for r in db.scalars(select(Repository))}
    for c in db.scalars(select(RepositoryChange).where(RepositoryChange.project_id == project_id)
                        .order_by(RepositoryChange.created_at.desc()).limit(limit)):
        side = "B" if c.side == "SOURCE" else "A"
        events.append({"at": c.created_at, "kind": "change", "title": f"Push to {repos.get(c.repository_id, 'repository')} ({side})",
                       "detail": " · ".join(x for x in (c.message, f"{c.branch}", (c.commit_sha or "")[:10]) if x), "actor": c.pusher,
                       "analysis_id": c.handled_analysis_id, "requirement_id": None})

    events.sort(key=lambda e: e["at"], reverse=True)
    return events[:limit]
