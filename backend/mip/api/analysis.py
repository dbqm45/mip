"""P0 — Analysis; P2 — agent trace."""

from __future__ import annotations

from collections import Counter

from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..enums import AppRole, JobStatus
from ..models import AnalysisRun, Application, Feature, FeatureMapping, Project
from ..schemas import AgentRunOut, AnalysisAccepted, AnalysisCreate, AnalysisOut, AnalysisResults
from ..services import closure, graph_export, jobs, liveness, orchestrator, ui_journey
from .common import ApiError, current_user, get_or_404

router = APIRouter(tags=["analysis"])


@router.get("/projects/{project_id}/ui-journeys")
def ui_journeys(project_id: str, db: Session = Depends(get_db)):
    """What a user can reach in the interface of B and of A, in how many clicks, and whether A leads to what B does (derived)."""
    return ui_journey.build(db, get_or_404(db, Project, project_id))


@router.get("/projects/{project_id}/architecture-export")
def architecture_export(project_id: str, format: Literal["json", "mermaid", "markdown"] = "markdown", db: Session = Depends(get_db)):
    """The architecture graph of the latest analysis as Mermaid, Markdown or JSON, with the analysis and the commits it was read from."""
    graph = graph_export.build(db, get_or_404(db, Project, project_id))
    if format == "json":
        return graph
    text = graph_export.mermaid(graph) if format == "mermaid" else graph_export.markdown(graph)
    return PlainTextResponse(text, media_type="text/plain; charset=utf-8")


@router.post("/projects/{project_id}/analyses", response_model=AnalysisAccepted, status_code=202)
def start_analysis(project_id: str, body: AnalysisCreate, db: Session = Depends(get_db), user: str = Depends(current_user)):
    _require_open(get_or_404(db, Project, project_id))
    src = get_or_404(db, Application, body.source_application_id)
    tgt = get_or_404(db, Application, body.target_application_id)
    if src.project_id != project_id or tgt.project_id != project_id:
        raise ApiError(422, "invalid_application", "Applications must belong to the project")
    if src.role != AppRole.SOURCE or tgt.role != AppRole.TARGET:
        raise ApiError(422, "invalid_roles", "source_application_id must be SOURCE and target_application_id TARGET")
    if not src.repositories or not tgt.repositories:
        raise ApiError(422, "no_repositories", "Both applications need at least one repository")
    liveness.recover_interrupted(db)  # a run left by a server that stopped must not block the project
    running = db.scalars(select(AnalysisRun).where(
        AnalysisRun.project_id == project_id, AnalysisRun.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))).first()
    if running:
        raise ApiError(409, "analysis_in_progress", "An analysis is already running", {"analysis_id": running.id})
    run = AnalysisRun(
        project_id=project_id, source_application_id=src.id, target_application_id=tgt.id,
        scope=[s.value for s in body.analysis_scope], status=JobStatus.QUEUED, created_by=user,
        snapshots={"source": body.repository_snapshots.source, "target": body.repository_snapshots.target},
        config={"mapping_provider": body.mapping_provider} if body.mapping_provider else {},
    )
    db.add(run)
    db.commit()
    jobs.submit(orchestrator.run_analysis, run.id)
    return AnalysisAccepted(analysis_id=run.id, status=JobStatus.QUEUED, status_url=f"/api/v1/analyses/{run.id}")


def _require_open(project: Project) -> None:
    try:
        closure.require_open(project)
    except closure.ClosureError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc


class RerunRequest(BaseModel):
    from_stage: Literal["architecture", "discovery", "mapping", "gaps"]


@router.post("/analyses/{analysis_id}/rerun", response_model=AnalysisAccepted, status_code=202)
def rerun_from_stage(analysis_id: str, body: RerunRequest, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Run again from one stage on the same commits. Earlier stages are taken over from this run; nothing is overwritten:
    the result is a new analysis run next to the old one."""
    base = get_or_404(db, AnalysisRun, analysis_id)
    _require_open(get_or_404(db, Project, base.project_id))
    if base.status not in (JobStatus.COMPLETED, JobStatus.FAILED):
        raise ApiError(409, "base_not_completed", "Only a finished analysis can be run again from a stage")
    if base.status == JobStatus.FAILED:
        # a run that stopped is started again from the stage it stopped in: the stages before it are taken over, and they must be done
        done = orchestrator.stages_done(db, base)
        if orchestrator.RERUN_STAGES.index(body.from_stage) > len(done):
            first = orchestrator.RERUN_STAGES[len(done)]
            raise ApiError(409, "stages_missing", f"This analysis stopped before it finished the stages that come before {body.from_stage}; "
                                                  f"run it again from {first}", {"from_stage": first, "done": done})
    liveness.recover_interrupted(db)
    running = db.scalars(select(AnalysisRun).where(
        AnalysisRun.project_id == base.project_id, AnalysisRun.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))).first()
    if running:
        raise ApiError(409, "analysis_in_progress", "An analysis is already running", {"analysis_id": running.id})
    snaps = base.snapshots or {}
    config = {"rerun_of": base.id, "from_stage": body.from_stage}
    if (base.config or {}).get("mapping_provider"):
        config["mapping_provider"] = base.config["mapping_provider"]
    run = AnalysisRun(
        project_id=base.project_id, source_application_id=base.source_application_id, target_application_id=base.target_application_id,
        scope=list(base.scope or []), status=JobStatus.QUEUED, created_by=user, config=config,
        snapshots={"source": snaps.get("source", []), "target": snaps.get("target", [])},  # the same snapshots, so the same commits
    )
    db.add(run)
    db.commit()
    jobs.submit(orchestrator.run_analysis, run.id)
    return AnalysisAccepted(analysis_id=run.id, status=JobStatus.QUEUED, status_url=f"/api/v1/analyses/{run.id}")


@router.get("/projects/{project_id}/analyses", response_model=list[AnalysisOut])
def list_analyses(project_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Project, project_id)
    return db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == project_id).order_by(AnalysisRun.created_at.desc())).all()


@router.get("/analyses/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: str, db: Session = Depends(get_db)):
    return get_or_404(db, AnalysisRun, analysis_id)


@router.get("/analyses/{analysis_id}/results", response_model=AnalysisResults)
def analysis_results(analysis_id: str, db: Session = Depends(get_db)):
    run = get_or_404(db, AnalysisRun, analysis_id)
    feats = db.scalars(select(Feature).join(FeatureMapping, FeatureMapping.source_feature_id == Feature.id)
                       .where(FeatureMapping.analysis_run_id == run.id)).all()
    return AnalysisResults(
        analysis=AnalysisOut.model_validate(run),
        status_distribution=dict(Counter(f.status for f in feats)),
        links={
            "source_features": f"/api/v1/applications/{run.source_application_id}/features",
            "target_features": f"/api/v1/applications/{run.target_application_id}/features",
            "mappings": f"/api/v1/projects/{run.project_id}/mappings",
            "gaps": f"/api/v1/projects/{run.project_id}/gaps",
            "agents": f"/api/v1/analysis-runs/{run.id}/agents",
        },
    )


@router.get("/projects/{project_id}/assessment-workflow")
def assessment_workflow(project_id: str, db: Session = Depends(get_db)):
    """The eight assessment steps with their status, results and decisions still needed (derived, nothing stored)."""
    from ..services import workflow

    get_or_404(db, Project, project_id)
    return workflow.build(db, project_id)


@router.get("/analysis-runs/{run_id}/agents", response_model=list[AgentRunOut])
def agent_trace(run_id: str, db: Session = Depends(get_db)):
    run = get_or_404(db, AnalysisRun, run_id)
    return run.agents
