"""Migration Orchestrator: runs repository scans and the analysis pipeline.

Pipeline (design doc §3): repository discovery -> architecture discovery -> feature discovery ->
semantic mapping -> gap analysis -> recommendations -> status update. Verification runs separately.
"""

from __future__ import annotations

import logging
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents import architecture, behavior, feature_discovery, gap_analysis, llm, recommendation, semantic_mapping
from ..agents.base import agent_run
from ..agents.contracts import PROMPT_VERSIONS
from ..agents.vocabulary import DEFAULT_SYNONYMS
from ..config import settings
from ..db import SessionLocal
from ..enums import DECISION_TO_REVIEW, DecisionType, JobStatus
from .. import metrics
from ..logging_config import with_log_context
from ..models import (
    AnalysisRun,
    Application,
    Decision,
    AgentRun,
    Feature,
    FeatureMapping,
    MappingTarget,
    Repository,
    RepositorySnapshot,
    Service,
    utcnow,
)
from . import ai_register, decision_carry, scanner, status

log = logging.getLogger("mip.orchestrator")


# --------------------------------------------------------------------------- scanning


def _do_scan(db: Session, snap: RepositorySnapshot) -> None:
    repo = snap.repository
    snap.status = JobStatus.RUNNING
    db.commit()
    try:
        res = scanner.scan(repo.id, repo.name, repo.provider_url, snap.branch or repo.default_branch, repo.kind)
        snap.commit_sha = res.commit_sha
        snap.branch = res.branch
        snap.stats = res.stats
        snap.artifacts = [scanner.artifact_to_dict(a) for a in res.artifacts]
        for s in res.services:
            db.add(Service(snapshot_id=snap.id, name=s.name, path=s.path, kind=s.kind, language=s.language, framework=s.framework))
        snap.status = JobStatus.COMPLETED
        snap.scanned_at = utcnow()
        db.commit()
    except Exception as exc:
        db.rollback()
        snap.status = JobStatus.FAILED
        snap.error = str(exc)[:2000]
        db.commit()
        raise


def run_scan(snapshot_id: str) -> None:
    with SessionLocal() as db:
        snap = db.get(RepositorySnapshot, snapshot_id)
        if snap and snap.status not in (JobStatus.FAILED, JobStatus.COMPLETED):
            started = time.perf_counter()
            try:
                _do_scan(db, snap)
            finally:
                metrics.job_finished("scan", str(snap.status), time.perf_counter() - started)


def latest_snapshot(db: Session, repository_id: str) -> RepositorySnapshot | None:
    return db.scalars(
        select(RepositorySnapshot)
        .where(RepositorySnapshot.repository_id == repository_id, RepositorySnapshot.status == JobStatus.COMPLETED)
        .order_by(RepositorySnapshot.scanned_at.desc())
        .limit(1)
    ).first()


# --------------------------------------------------------------------------- analysis


def _resolve_snapshots(db: Session, app_id: str, requested: list[str]) -> list[RepositorySnapshot]:
    if requested:
        snaps = [db.get(RepositorySnapshot, sid) for sid in requested]
        missing = [sid for sid, s in zip(requested, snaps) if s is None or s.status != JobStatus.COMPLETED]
        if missing:
            raise ValueError(f"Snapshots not available: {missing}")
        return [s for s in snaps if s]
    out = []
    for repo in db.scalars(select(Repository).where(Repository.application_id == app_id)):
        snap = latest_snapshot(db, repo.id)
        if snap is None:  # auto-scan repositories that were never scanned
            snap = RepositorySnapshot(repository_id=repo.id, branch=repo.default_branch, status=JobStatus.QUEUED)
            db.add(snap)
            db.commit()
            _do_scan(db, snap)
        out.append(snap)
    return out


def _previous_state(db: Session, project_id: str, current_run_id: str):
    """Human decisions and backlog state survive re-analysis."""
    reviews: dict[str, str] = {}
    for d in db.scalars(select(Decision).where(Decision.project_id == project_id).order_by(Decision.created_at.asc())):
        if d.decision in DecisionType._value2member_map_:  # requirement decisions are carried by the requirement itself
            reviews[d.source_feature_id] = DECISION_TO_REVIEW[DecisionType(d.decision)]
    gap_status: dict[tuple[str, str], str] = {}
    rec_state: dict[tuple[str, str], dict] = {}
    prev = db.scalars(
        select(AnalysisRun)
        .where(AnalysisRun.project_id == project_id, AnalysisRun.status == JobStatus.COMPLETED, AnalysisRun.id != current_run_id)
        .order_by(AnalysisRun.finished_at.desc())
        .limit(1)
    ).first()
    if prev:
        for m in db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == prev.id)):
            for g in m.gaps:
                gap_status[(m.source_feature_id, g.category)] = g.status
                for r in g.recommendations:
                    rec_state[(m.source_feature_id, g.category)] = {"status": r.status, "assignee": r.assignee, "priority": r.priority,
                                                                 "ticket": r.ticket, "priority_by_hand": r.priority_by_hand}
    return reviews, gap_status, rec_state


# Stages a run can be restarted from. Everything before the chosen stage is reused from the base run (same commits, so the
# result is the same); the chosen stage and everything after it run again. "gaps" covers gap analysis and recommendations.
RERUN_STAGES = ("architecture", "discovery", "mapping", "gaps")
STAGE_AGENTS = {"architecture": ["architecture_discovery"], "discovery": ["feature_discovery"],
                "mapping": ["semantic_mapping", "behavioral_analysis"], "gaps": ["gap_analysis", "recommendation"]}


def stages_done(db: Session, run: AnalysisRun) -> list[str]:
    """The stages a run finished, in order, up to the first one it did not. A run that stopped can be started again from the first
    stage after these, and not from a later one: the stages before are taken over from it."""
    done: list[str] = []
    finished = {a.agent_name for a in run.agents if a.status == JobStatus.COMPLETED}
    for stage in RERUN_STAGES:
        if not set(STAGE_AGENTS[stage]) <= finished:
            break
        if stage == "mapping" and db.scalar(select(FeatureMapping.id).where(FeatureMapping.analysis_run_id == run.id).limit(1)) is None:
            break  # the agents are recorded, but the mappings they made were not kept (the run failed before they were saved)
        done.append(stage)
    return done


def _reuse_agent(db: Session, run: AnalysisRun, base: AnalysisRun, name: str) -> AgentRun | None:
    """Record that a stage was taken over from the base run instead of being executed again."""
    old = next((a for a in reversed(base.agents) if a.agent_name == name and a.status == JobStatus.COMPLETED), None)
    if old is None:
        return None
    now = utcnow()
    row = AgentRun(analysis_run_id=run.id, agent_name=name, model=old.model, prompt_version=old.prompt_version,
                   status=JobStatus.COMPLETED, input_summary={**(old.input_summary or {}), "reused_from": base.id},
                   output_summary=dict(old.output_summary or {}), started_at=now, finished_at=now)
    db.add(row)
    db.flush()
    return row


def _copy_mappings(db: Session, base: AnalysisRun, run: AnalysisRun, reviews: dict[str, str]) -> list[FeatureMapping]:
    """Carry the mappings of the base run into the new run. Decisions made since then are applied on top."""
    out: list[FeatureMapping] = []
    for m in db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == base.id)):
        c = FeatureMapping(project_id=m.project_id, analysis_run_id=run.id, source_feature_id=m.source_feature_id,
                           relation_type=m.relation_type, confidence=m.confidence, rationale=m.rationale,
                           review_required=m.review_required, review_status=reviews.get(m.source_feature_id, m.review_status),
                           method=m.method, findings=list(m.findings or []), llm_usage=m.llm_usage)
        db.add(c)
        db.flush()
        for t in m.targets:
            db.add(MappingTarget(mapping_id=c.id, target_feature_id=t.target_feature_id, coverage_dimension=t.coverage_dimension,
                                 coverage=t.coverage, score=t.score, notes=t.notes))
        out.append(c)
    db.flush()
    return out

@with_log_context("analysis_id")
def run_analysis(analysis_id: str) -> None:
    with SessionLocal() as db:
        run = db.get(AnalysisRun, analysis_id)
        if run is None or run.status in (JobStatus.FAILED, JobStatus.COMPLETED):  # e.g. interrupted while it waited
            return
        started = time.perf_counter()
        try:
            _pipeline(db, run)
        except Exception as exc:
            log.exception("analysis %s failed", analysis_id)
            db.rollback()
            run = db.get(AnalysisRun, analysis_id)
            run.status = JobStatus.FAILED
            run.error = f"{type(exc).__name__}: {exc}"[:2000]
            run.finished_at = utcnow()
            db.commit()
        metrics.job_finished("analysis", str(db.get(AnalysisRun, analysis_id).status), time.perf_counter() - started)


def _pipeline(db: Session, run: AnalysisRun) -> None:
    run.status = JobStatus.RUNNING
    run.started_at = utcnow()
    db.commit()

    project = run.project_id
    src_app = db.get(Application, run.source_application_id)
    tgt_app = db.get(Application, run.target_application_id)
    from ..models import Project

    proj = db.get(Project, project)
    scope = set(run.scope or [])
    synonyms = (proj.config or {}).get("synonyms") or DEFAULT_SYNONYMS
    cfg = run.config or {}
    provider = cfg.get("mapping_provider") or settings.ai_provider
    # A restart from a stage takes the earlier stages over from the base run (same commits, same result).
    base = db.get(AnalysisRun, cfg["rerun_of"]) if cfg.get("rerun_of") else None
    from_stage = cfg.get("from_stage") if base else None

    def reuse(stage: str) -> bool:
        return from_stage is not None and RERUN_STAGES.index(stage) < RERUN_STAGES.index(from_stage)

    run.config = {
        **({"rerun_of": base.id, "from_stage": from_stage} if base else {}),
        **{k: cfg[k] for k in ("trigger", "changes") if k in cfg},  # why this run started (repository changes)
        "provider": provider,
        "mapping_provider": provider,
        "llm": {"model": llm.DEMO_MODEL if provider == "demo" else settings.llm_model, "effort": settings.llm_effort, "prompt_version": llm.LLM_PROMPT_VERSION,
                "max_calls": settings.llm_max_calls, "max_candidates": settings.llm_max_candidates}
        if provider in ("anthropic", "demo") else None,
        "prompt_versions": PROMPT_VERSIONS,
        "synonyms": synonyms,
        "scope": sorted(scope),
    }

    # 1. Repository discovery
    requested = run.snapshots or {}
    src_snaps = _resolve_snapshots(db, src_app.id, requested.get("source", []))
    tgt_snaps = _resolve_snapshots(db, tgt_app.id, requested.get("target", []))
    run.snapshots = {
        "source": [s.id for s in src_snaps],
        "target": [s.id for s in tgt_snaps],
        "source_commits": [s.commit_sha for s in src_snaps],
        "target_commits": [s.commit_sha for s in tgt_snaps],
        "repositories": {s.id: s.repository.name for s in src_snaps + tgt_snaps},
    }
    db.commit()

    # 2. Architecture discovery
    reused_arch = _reuse_agent(db, run, base, "architecture_discovery") if reuse("architecture") else None
    if reused_arch is not None:
        # the summary of a run is written when it ends; a run that stopped has only what its agent recorded
        old_arch = (base.summary or {}).get("architecture") or {"source": (reused_arch.output_summary or {}).get("SOURCE"),
                                                                "target": (reused_arch.output_summary or {}).get("TARGET")}
        arch_b, arch_a = old_arch.get("source"), old_arch.get("target")
    else:
        with agent_run(db, run, "architecture_discovery", {"source_repos": len(src_snaps), "target_repos": len(tgt_snaps)}) as ctx:
            arch_b = architecture.run(ctx, "SOURCE", src_snaps)
            arch_a = architecture.run(ctx, "TARGET", tgt_snaps)
    db.commit()

    # 3. Feature discovery (B and A)
    if not (reuse("discovery") and _reuse_agent(db, run, base, "feature_discovery")):
        with agent_run(db, run, "feature_discovery", {"scope": sorted(scope)}) as ctx:
            feature_discovery.discover(ctx, src_app, src_snaps, scope, run.id)
            feature_discovery.discover(ctx, tgt_app, tgt_snaps, scope, run.id)
    db.commit()

    sources = db.scalars(select(Feature).where(Feature.application_id == src_app.id, Feature.active.is_(True))).all()
    targets = db.scalars(select(Feature).where(Feature.application_id == tgt_app.id, Feature.active.is_(True))).all()
    reviews, gap_status, rec_state = _previous_state(db, project, run.id)

    # 4. Semantic mapping
    reused_map = _reuse_agent(db, run, base, "semantic_mapping") if reuse("mapping") else None
    if reused_map is not None:
        mappings = _copy_mappings(db, base, run, reviews)
        _reuse_agent(db, run, base, "behavioral_analysis")
        llm_summary = (reused_map.output_summary or {}).get("llm")
    else:
        judge, judge_error = None, None
        if provider in ("anthropic", "demo"):
            try:
                judge = llm.make_judge(provider)
                if hasattr(judge, "month_spent"):  # a judge that spends money knows what the month has cost so far
                    judge.month_spent = ai_register.month_spent(db)
            except Exception as exc:  # e.g. SDK not installed or no credentials: continue heuristically, say so
                judge_error = f"{type(exc).__name__}: {exc}"[:500]
                log.warning("LLM judge unavailable: %s", judge_error)
        with agent_run(db, run, "semantic_mapping", {"source_features": len(sources), "target_features": len(targets),
                                                     "provider": provider, "llm_unavailable": judge_error},
                       model=judge.model if judge else None,
                       prompt_version=llm.LLM_PROMPT_VERSION if judge else None) as ctx:
            mappings = semantic_mapping.map_features(ctx, run, list(sources), list(targets), synonyms, scope, reviews, judge)
            if judge_error:
                ctx.run.error = f"LLM unavailable, heuristics used: {judge_error}"
            llm_summary = (ctx.run.output_summary or {}).get("llm")
        with agent_run(db, run, "behavioral_analysis", {"mappings": len(mappings)}) as ctx:
            behavior.analyze(ctx, mappings)
    if llm_summary:  # keep spend on record even if a later step fails
        run.summary = {"llm": llm_summary}
    decision_carry.reconcile(db, project, mappings)  # a carried decision that no longer holds goes back to review
    db.commit()

    # 5. Gap analysis
    with agent_run(db, run, "gap_analysis", {"mappings": len(mappings)}) as ctx:
        gaps = gap_analysis.analyze(ctx, project, mappings, gap_status)
    db.commit()

    # 6. Recommendations
    with agent_run(db, run, "recommendation", {"gaps": len(gaps)}) as ctx:
        recs = recommendation.recommend(ctx, gaps, rec_state)
    db.commit()

    # 8. Status update (7. verification is triggered separately per feature)
    run.status = JobStatus.COMPLETED
    run.finished_at = utcnow()
    db.flush()
    status.recompute_project(db, project)
    run.summary = {
        "source_features": len(sources),
        "target_features": len(targets),
        "mappings": len(mappings),
        "gaps": len(gaps),
        "recommendations": len(recs),
        "review_required": sum(1 for m in mappings if m.review_required),
        "architecture": {"source": arch_b, "target": arch_a},
        "llm": llm_summary,
    }
    db.commit()
