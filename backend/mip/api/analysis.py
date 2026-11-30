"""P0 — Analysis; P2 — agent trace."""

from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..enums import AppRole, JobStatus
from ..models import AnalysisRun, Application, Feature, FeatureMapping, Project
from ..schemas import AgentRunOut, AnalysisAccepted, AnalysisCreate, AnalysisOut, AnalysisResults
from ..services import jobs, orchestrator
from .common import ApiError, current_user, get_or_404

router = APIRouter(tags=["analysis"])


@router.post("/projects/{project_id}/analyses", response_model=AnalysisAccepted, status_code=202)
def start_analysis(project_id: str, body: AnalysisCreate, db: Session = Depends(get_db), user: str = Depends(current_user)):
    get_or_404(db, Project, project_id)
    src = get_or_404(db, Application, body.source_application_id)
    tgt = get_or_404(db, Application, body.target_application_id)
    if src.project_id != project_id or tgt.project_id != project_id:
        raise ApiError(422, "invalid_application", "Applications must belong to the project")
    if src.role != AppRole.SOURCE or tgt.role != AppRole.TARGET:
        raise ApiError(422, "invalid_roles", "source_application_id must be SOURCE and target_application_id TARGET")
    if not src.repositories or not tgt.repositories:
        raise ApiError(422, "no_repositories", "Both applications need at least one repository")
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


@router.get("/analysis-runs/{run_id}/agents", response_model=list[AgentRunOut])
def agent_trace(run_id: str, db: Session = Depends(get_db)):
    run = get_or_404(db, AnalysisRun, run_id)
    return run.agents
