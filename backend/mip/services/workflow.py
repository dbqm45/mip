"""Functional Equivalence Assessment Workflow: eight steps, read from what the analysis already recorded.

Nothing is stored here. Every step is derived from the append-only agent runs, mappings, gaps, verification runs,
requirements and assessments, so earlier results are never lost when a step is run again (a new analysis adds new
agent runs; the history of earlier runs stays readable).

Three parts are kept apart on purpose (todo/functional-equivalence.md):
  * the workflow   - how far the analysis has got (a step may be COMPLETED with a bad result);
  * the results    - what the analysis found (outcomes, differences, evidence);
  * the decision   - what people have decided about the requirements.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..enums import GapStatus, JobStatus, ReviewStatus, VerificationResult
from ..enums import RequirementState as State
from ..models import (
    AnalysisRun,
    Application,
    Evidence,
    Feature,
    FeatureMapping,
    Gap,
    MigrationRequirement,
    Project,
    Repository,
    RepositorySnapshot,
    VerificationRun,
)
from . import requirements as req_svc
from . import status as status_svc
from . import trust, ui_journey

# status values (kept as plain strings in the API)
NOT_STARTED, IN_PROGRESS, COMPLETED, NEEDS_REVIEW, BLOCKED, FAILED, SKIPPED = (
    "NOT_STARTED", "IN_PROGRESS", "COMPLETED", "NEEDS_REVIEW", "BLOCKED", "FAILED", "SKIPPED")

STEPS: list[dict[str, Any]] = [
    {"key": "discovery", "title": "Functional Discovery", "agents": ["feature_discovery"],
     "goal": "Find what each application offers as features a person can name and use.",
     "scope": "Endpoints, UI routes, data and integrations of both applications, grouped into features with evidence."},
    {"key": "semantic", "title": "Semantic Analysis", "agents": ["semantic_mapping"],
     "goal": "Judge the business meaning of features independent of names, so differently named features can match.",
     "scope": "Language-model judgement of candidate pairs. Without a model only the synonym vocabulary is used (step skipped)."},
    {"key": "behavioral", "title": "Behavioral Analysis", "agents": ["behavioral_analysis"],
     "goal": "Compare what a feature accepts: its inputs and request bodies, independent of how the endpoints are named.",
     "scope": "Query parameters and request bodies read from the endpoints. Business rules, validation, outputs and scenarios are not read yet."},
    {"key": "structural", "title": "Structural Analysis", "agents": ["architecture_discovery", "gap_analysis"],
     "goal": "Compare services, APIs, components, data and dependencies.",
     "scope": "Service architecture of both sides and the gaps found per dimension."},
    {"key": "journey", "title": "UI Journey Analysis", "agents": [],
     "goal": "Compare what a user can do, not how screens look.",
     "scope": "The screens of the frontends, the API each calls and the screens it links to; what a user can reach in B and in A, and in how many clicks."},
    {"key": "mapping", "title": "Equivalence Mapping", "agents": ["semantic_mapping"],
     "goal": "Link every source feature to its realisation in the target, in any count, or to none.",
     "scope": "Proposed mappings with confidence and rationale; a person reviews uncertain ones."},
    {"key": "evidence", "title": "Evidence & Verification", "agents": [],
     "goal": "Back the findings with evidence and passing tests on the analysed commit.",
     "scope": "Evidence attached to features and test runs against the target."},
    {"key": "assessment", "title": "Equivalence Assessment", "agents": [],
     "goal": "Assess, per requirement, how far the target meets it, and record the decision of a person.",
     "scope": "Migration requirements, their assessments and the decisions on them."},
]
UNAVAILABLE: set[str] = set()  # every step is available now; kept for a step that cannot be derived


def _agent_status(run: AnalysisRun | None, names: list[str]) -> str:
    """Status of a step from the agents that ran in one analysis run."""
    if run is None:
        return NOT_STARTED
    agents = [a for a in run.agents if a.agent_name in names]
    if any(a.status == JobStatus.FAILED for a in agents):
        return FAILED
    if len(agents) < len(names):
        if run.status == JobStatus.FAILED:
            return BLOCKED  # an earlier step failed, so this one never ran
        return IN_PROGRESS if run.status == JobStatus.RUNNING and agents else NOT_STARTED
    if any(a.status == JobStatus.RUNNING for a in agents):
        return IN_PROGRESS
    return COMPLETED


def _history(db: Session, project_id: str, names: list[str]) -> list[dict[str, Any]]:
    runs = db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == project_id)
                      .order_by(AnalysisRun.created_at.desc()).limit(5)).all()
    return [{"analysis_id": r.id, "status": _agent_status(r, names), "finished_at": r.finished_at,
             "reused": any(a.agent_name in names and (a.input_summary or {}).get("reused_from") for a in r.agents),
             "from_stage": (r.config or {}).get("from_stage"),
             "source_commits": (r.snapshots or {}).get("source_commits", []),
             "target_commits": (r.snapshots or {}).get("target_commits", [])} for r in runs]


EVIDENCE_SHOWN = 5  # a step shows a few pieces of what its result stands on, not all of them


def _from_row(e: Evidence, feature: str) -> dict[str, Any]:
    return {"id": e.id, "kind": e.kind, "repository": e.repository, "commit_sha": e.commit_sha, "path": e.path, "symbol": e.symbol,
            "line_start": e.line_start, "line_end": e.line_end, "excerpt": e.excerpt, "source_type": trust.source_type(e.kind, e.path),
            "feature": feature}


def _from_ref(ref: dict[str, Any], feature: str) -> dict[str, Any]:
    kind, path = str(ref.get("kind") or "CODE"), str(ref.get("path") or "")
    return {"kind": kind, "repository": ref.get("repository"), "commit_sha": ref.get("commit_sha"), "path": path, "symbol": ref.get("symbol"),
            "line_start": ref.get("line_start"), "line_end": ref.get("line_end"), "excerpt": ref.get("excerpt"),
            "source_type": trust.source_type(kind, path), "feature": feature}


def _evidence_of(key: str, db: Session, project_id: str, mappings: list[FeatureMapping], open_gaps: list[Gap],
                 pending: list[FeatureMapping]) -> list[dict[str, Any]]:
    """A few pieces of evidence that the result of a step stands on, with the feature each belongs to (todo: step detail view).
    Discovery: what the features were found from. Semantic analysis and mapping: the evidence of the features mapped (those awaiting
    a decision first). Behavioral: the lines where a difference was seen. Structural: the evidence of the gaps still open."""
    out: list[dict[str, Any]] = []
    if key == "discovery":
        rows = db.execute(select(Evidence, Feature.name).join(Feature, Feature.id == Evidence.feature_id).join(Application)
                          .where(Application.project_id == project_id, Feature.active.is_(True)).order_by(Feature.name, Evidence.path).limit(400)).all()
        seen: set[str] = set()
        for e, name in rows:  # one piece per feature, so that the few shown are of different features
            if e.feature_id not in seen:
                seen.add(e.feature_id)
                out.append(_from_row(e, name))
    elif key in ("semantic", "mapping"):
        for m in [*pending, *[x for x in mappings if x not in pending]]:
            row = db.scalars(select(Evidence).where(Evidence.feature_id == m.source_feature_id).order_by(Evidence.path).limit(1)).first()
            if row is not None:
                out.append(_from_row(row, m.source_feature.name))
    elif key == "behavioral":
        for m in mappings:
            for f in m.findings or []:
                if f.get("origin") == "behavior" and f.get("source_path"):
                    out.append(_from_ref({"kind": "CODE", "path": f["source_path"], "line_start": f.get("source_line"),
                                          "excerpt": f.get("description")}, m.source_feature.name))
    elif key == "structural":
        for g in sorted(open_gaps, key=lambda g: ("CRITICAL", "HIGH", "MEDIUM", "LOW").index(g.severity) if g.severity in ("CRITICAL", "HIGH", "MEDIUM", "LOW") else 9):
            for ref in (g.evidence_refs or [])[:1]:
                out.append(_from_ref(ref, g.mapping.source_feature.name))
    return out[:EVIDENCE_SHOWN]


def _facts(**kv: Any) -> list[dict[str, Any]]:
    return [{"label": k.replace("_", " "), "value": v} for k, v in kv.items() if v is not None]


def build(db: Session, project_id: str) -> dict[str, Any]:
    latest = db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == project_id)
                        .order_by(AnalysisRun.created_at.desc()).limit(1)).first()
    done = status_svc.latest_completed_analysis(db, project_id)

    mappings: list[FeatureMapping] = []
    gaps: list[Gap] = []
    if done:
        mappings = list(db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == done.id)))
        gaps = [g for m in mappings for g in m.gaps]
    open_gaps = [g for g in gaps if g.status in (GapStatus.OPEN, GapStatus.IN_PROGRESS)]
    pending = [m for m in mappings if m.review_required and m.review_status in (ReviewStatus.PENDING, ReviewStatus.NEEDS_REVIEW)]
    llm_used = any(m.method == "llm" for m in mappings)

    apps = {a.role: a.id for a in db.scalars(select(Application).where(Application.project_id == project_id))}
    source_total = db.scalar(select(func.count(Feature.id)).where(Feature.application_id == apps.get("SOURCE"), Feature.active.is_(True))) or 0
    target_total = db.scalar(select(func.count(Feature.id)).where(Feature.application_id == apps.get("TARGET"), Feature.active.is_(True))) or 0
    with_evidence = db.scalar(select(func.count(func.distinct(Evidence.feature_id))).join(Feature, Feature.id == Evidence.feature_id)
                              .join(Application).where(Application.project_id == project_id)) or 0
    all_features = source_total + target_total

    verifications = db.scalars(select(VerificationRun).join(Feature, Feature.id == VerificationRun.feature_id).join(Application)
                               .where(Application.project_id == project_id, VerificationRun.result.in_(
                                   [VerificationResult.PASSED, VerificationResult.FAILED, VerificationResult.ERROR]))).all()
    latest_by_feature: dict[str, VerificationRun] = {}
    for v in sorted(verifications, key=lambda v: v.finished_at or v.created_at):
        latest_by_feature[v.feature_id] = v
    failing = [v for v in latest_by_feature.values() if v.result != VerificationResult.PASSED]

    reqs = list(db.scalars(select(MigrationRequirement).where(MigrationRequirement.project_id == project_id)))
    live = [r for r in reqs if r.lifecycle_state != State.WITHDRAWN]
    states = Counter(r.lifecycle_state for r in reqs)
    outcomes: Counter[str] = Counter()
    differences: list[dict[str, Any]] = []
    for r in live:
        a = req_svc.latest_assessment(db, r.id)
        if a:
            outcomes[a.outcome] += 1
            for d in a.differences[:3]:
                differences.append({**d, "feature": r.source_feature.name, "requirement_id": r.id})
    confidence = round(sum(m.confidence for m in mappings) / len(mappings), 2) if mappings else None

    # the scans: the newest snapshot of each repository decides ("failed" is the last one, not an old one that a later scan replaced)
    scans: list[tuple[str, RepositorySnapshot | None]] = []
    for repo in db.scalars(select(Repository).join(Application).where(Application.project_id == project_id).order_by(Repository.name)):
        scans.append((repo.name, db.scalars(select(RepositorySnapshot).where(RepositorySnapshot.repository_id == repo.id)
                                            .order_by(RepositorySnapshot.created_at.desc()).limit(1)).first()))
    scanned = sum(1 for _, s in scans if s is not None and s.status == JobStatus.COMPLETED)
    failed_scans = [(name, s.error) for name, s in scans if s is not None and s.status == JobStatus.FAILED]

    steps: list[dict[str, Any]] = []
    for i, spec in enumerate(STEPS, start=1):
        key = spec["key"]
        step: dict[str, Any] = {"key": key, "number": i, "title": spec["title"], "goal": spec["goal"], "scope": spec["scope"],
                                "available": key not in UNAVAILABLE, "status": NOT_STARTED, "facts": [], "issues": [],
                                "decisions_required": [], "confidence": None, "evidence": [], "history": []}
        if key in UNAVAILABLE:
            step["status"] = NOT_STARTED
            step["issues"] = [spec["scope"]]
        elif key == "journey":
            j = ui_journey.build(db, db.get(Project, project_id))
            if done is None:
                step["status"] = NOT_STARTED
            elif not j["followed"]:
                step["status"] = NOT_STARTED  # a side whose journeys cannot be followed: nothing to compare yet
            else:
                step["status"] = NEEDS_REVIEW if j["counts"]["NOT_REACHED"] else COMPLETED
            step["facts"] = _facts(screens_in_b=len(j["source"]["screens"]), screens_in_a=len(j["target"]["screens"]),
                                   operations_users_reach_in_b=len(j["source"]["operations"]),
                                   operations_users_reach_in_a=len(j["target"]["operations"]),
                                   reached_in_a=j["counts"]["REACHED"], not_reached_in_a=j["counts"]["NOT_REACHED"])
            step["issues"] = [*j["source"]["say"], *j["target"]["say"],
                              *[f"{c['feature']}: a user reaches it in B in {c['source_steps']} clicks; no screen of A leads to {', '.join(c['targets'])}."
                                for c in j["compare"] if c["verdict"] == "NOT_REACHED"][:5]]
            if j["counts"]["NOT_REACHED"]:
                step["decisions_required"] = [f"{j['counts']['NOT_REACHED']} feature(s) that A has can not be reached from its screens."]
        elif key == "evidence":
            step["status"] = (NEEDS_REVIEW if failing else COMPLETED) if verifications else NOT_STARTED
            step["facts"] = _facts(features_with_evidence=f"{with_evidence} of {all_features}", test_runs=len(verifications),
                                   features_with_a_passing_test=sum(1 for v in latest_by_feature.values() if v.result == VerificationResult.PASSED))
            names = dict(db.execute(select(Feature.id, Feature.name).where(Feature.id.in_([v.feature_id for v in failing[:5]]))).all())
            step["issues"] = [f"Latest test of '{names.get(v.feature_id, v.feature_id)}' did not pass ({v.result})." for v in failing[:5]]
            if failing:
                step["decisions_required"] = [f"{len(failing)} feature(s) with a failing latest test need a look."]
            if not verifications and done:
                step["issues"].append("No test has been run against the target yet; nothing can be verified.")
        elif key == "assessment":
            if not live:
                step["status"] = NOT_STARTED
            elif states[State.DRAFT] or states[State.NEEDS_REVIEW]:
                step["status"] = NEEDS_REVIEW
            elif states[State.APPROVED]:
                step["status"] = IN_PROGRESS
            else:
                step["status"] = COMPLETED
            step["facts"] = _facts(requirements=len(reqs), **{k.lower(): v for k, v in sorted(states.items())})
            step["decisions_required"] = [t for t in (
                f"{states[State.DRAFT]} requirement(s) await approval." if states[State.DRAFT] else None,
                f"{states[State.NEEDS_REVIEW]} requirement(s) changed since they were accepted." if states[State.NEEDS_REVIEW] else None,
                f"{states[State.APPROVED]} approved requirement(s) await acceptance of the assessment." if states[State.APPROVED] else None,
            ) if t]
        else:
            step["status"] = _agent_status(latest, spec["agents"])
            step["history"] = _history(db, project_id, spec["agents"])
            if key == "discovery":
                step["facts"] = _facts(repositories_scanned=f"{scanned} of {len(scans)}", source_features=source_total,
                                       target_features=target_total, features_with_evidence=with_evidence)
                if all_features > with_evidence:
                    step["issues"] = [f"{all_features - with_evidence} feature(s) have no evidence."]
                # a scan is its own job, before the analysis: one that failed is said here, and is scanned again on its own
                step["issues"] += [f"The last scan of {name} failed: {(error or 'no reason given')[:200]}" for name, error in failed_scans]
                step["issues"] += [f"{name} has not been scanned yet." for name, snap in scans if snap is None]
            elif key == "semantic":
                if step["status"] == COMPLETED and not llm_used:
                    step["status"], step["issues"] = SKIPPED, ["No language model was used in the latest analysis; only synonyms."]
                step["facts"] = _facts(mappings_judged_by_a_model=sum(1 for m in mappings if m.method == "llm"),
                                       mappings_total=len(mappings))
            elif key == "behavioral":
                found = [f for m in mappings for f in (m.findings or []) if f.get("origin") == "behavior"]
                step["facts"] = _facts(differences_found=len(found), mappings_compared=sum(
                    1 for m in mappings if m.relation_type != "NO_EQUIVALENT"))
                step["issues"] = [f["description"] for f in found[:5]]
                step["decisions_required"] = [f"{len(found)} candidate difference(s) need a person to say whether they matter."] if found else []
            elif key == "structural":
                step["facts"] = _facts(open_gaps=len(open_gaps), gaps_total=len(gaps),
                                       **{f"gaps_{k.lower()}": v for k, v in sorted(Counter(g.category for g in open_gaps).items())})
                step["issues"] = [g.title for g in sorted(open_gaps, key=lambda g: g.severity)[:5]]
            elif key == "mapping":
                step["confidence"] = confidence
                if step["status"] == COMPLETED and pending:
                    step["status"] = NEEDS_REVIEW
                step["facts"] = _facts(mappings=len(mappings), awaiting_review=len(pending),
                                       no_counterpart=sum(1 for m in mappings if m.relation_type == "NO_EQUIVALENT"))
                if pending:
                    step["decisions_required"] = [f"{len(pending)} mapping(s) need a decision."]
        if latest is not None and step["status"] in (FAILED, BLOCKED) and latest.error and step["status"] == FAILED:
            step["issues"].append(latest.error)
        step["evidence"] = _evidence_of(key, db, project_id, mappings, open_gaps, pending)
        # a step that finished in an analysis that stopped later: its result is there, and the run is not whole
        step["partial"] = bool(spec["agents"]) and latest is not None and latest.status == JobStatus.FAILED and step["status"] == COMPLETED
        steps.append(step)

    from . import orchestrator  # here: the orchestrator reads this module's neighbours

    retry_from = None
    if latest is not None and latest.status == JobStatus.FAILED:
        done_stages = orchestrator.stages_done(db, latest)
        retry_from = orchestrator.RERUN_STAGES[len(done_stages)] if len(done_stages) < len(orchestrator.RERUN_STAGES) else None
    return {
        "analysis": ({"id": latest.id, "status": latest.status, "retry_from": retry_from, "finished_at": latest.finished_at,
                      "from_stage": (latest.config or {}).get("from_stage"), "rerun_of": (latest.config or {}).get("rerun_of"),
                      "source_commits": (latest.snapshots or {}).get("source_commits", []),
                      "target_commits": (latest.snapshots or {}).get("target_commits", [])} if latest else None),
        "steps": steps,
        "results": {"outcomes": dict(outcomes), "differences": differences[:10], "mappings": len(mappings)},
        "decision": {"requirements": len(reqs), "states": dict(states),
                     "accepted": states[State.SATISFIED], "open": states[State.DRAFT] + states[State.NEEDS_REVIEW] + states[State.APPROVED]},
    }
