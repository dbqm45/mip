"""P0 — Projects, Applications, Repositories, Scans/Snapshots."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..enums import AppRole, JobStatus, MigrationStatus
from ..models import AnalysisRun, Application, Feature, Project, Repository, RepositorySnapshot
from ..schemas import (
    Accepted,
    ApplicationCreate,
    ApplicationOut,
    ProjectCreate,
    ProjectOut,
    ProjectSummary,
    ProjectUpdate,
    RepositoryCreate,
    RepositoryOut,
    ScanRequest,
    SnapshotOut,
)
from ..services import closure, jobs, liveness, orchestrator, scan_coverage, scanner
from .common import ROLE_DOMAIN_EXPERT, ApiError, audit_note, current_user, get_or_404, require_role

router = APIRouter(tags=["projects"])


def _require_open(db: Session, project_id: str) -> None:
    try:
        closure.require_open(get_or_404(db, Project, project_id))
    except closure.ClosureError as exc:
        raise ApiError(exc.status_code, exc.code, exc.message) from exc


def _progress(db: Session, project_id: str) -> tuple[int, float | None]:
    src = db.scalars(
        select(Feature).join(Application).where(
            Application.project_id == project_id, Application.role == AppRole.SOURCE, Feature.active.is_(True)
        )
    ).all()
    if not src:
        return 0, None
    done = sum(f.status in (MigrationStatus.FUNCTIONALLY_VERIFIED, MigrationStatus.IMPLEMENTED,
                            MigrationStatus.DIFFERENT_BY_DESIGN) for f in src)
    partial = sum(f.status == MigrationStatus.PARTIALLY_MIGRATED for f in src)
    return len(src), round((done + 0.5 * partial) / len(src), 3)


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(body: ProjectCreate, db: Session = Depends(get_db), user: str = Depends(current_user)):
    p = Project(name=body.name, description=body.description, config=body.config, created_by=user)
    db.add(p)
    db.commit()
    return p


@router.get("/projects", response_model=list[ProjectSummary])
def list_projects(db: Session = Depends(get_db)):
    out = []
    for p in db.scalars(select(Project).order_by(Project.created_at.desc())):
        n_feat, progress = _progress(db, p.id)
        last = db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == p.id)
                          .order_by(AnalysisRun.created_at.desc()).limit(1)).first()
        n_repos = db.scalar(select(func.count(Repository.id)).join(Application).where(Application.project_id == p.id))
        out.append(ProjectSummary(
            **ProjectOut.model_validate(p).model_dump(),
            applications=len(p.applications), repositories=n_repos or 0, source_features=n_feat, progress=progress,
            last_analysis_status=last.status if last else None,
            last_analysis_at=(last.finished_at or last.created_at) if last else None,
        ))
    return out


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, db: Session = Depends(get_db)):
    return get_or_404(db, Project, project_id)


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(project_id: str, body: ProjectUpdate, request: Request, db: Session = Depends(get_db)):
    p = get_or_404(db, Project, project_id)
    changed = ", ".join(body.model_dump(exclude_unset=True))
    audit_note(request, f"project {p.name} edited: {changed}")
    shut = closure.closed(p)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    if shut:  # a closed migration is not opened again by writing the configuration over it
        p.config = {**(p.config or {}), closure.KEY: shut}
    db.commit()
    return p


class CloseBody(BaseModel):
    confirm: str  # the name of the project
    reason: str | None = Field(default=None, max_length=2000)


@router.get("/projects/{project_id}/closure")
def get_closure(project_id: str, db: Session = Depends(get_db)):
    info = closure.closed(get_or_404(db, Project, project_id))
    return {"closed": info is not None, **(info or {})}


@router.post("/projects/{project_id}/closure")
def close_migration(project_id: str, body: CloseBody, request: Request, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Close the migration: the raw fragments of code are removed, what was decided stays. It can not be undone, so it is asked for by
    the name of the project, and by a domain expert."""
    p = get_or_404(db, Project, project_id)
    audit_note(request, f"project {p.name} closed")
    require_role(request, ROLE_DOMAIN_EXPERT)
    try:
        info = closure.close(db, p, confirm=body.confirm, by=user, reason=body.reason)
    except closure.ClosureError as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    db.commit()
    return {"closed": True, **info}


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: str, request: Request, db: Session = Depends(get_db)):
    p = get_or_404(db, Project, project_id)
    audit_note(request, f"project {p.name} deleted")
    db.delete(p)
    db.commit()


# ---------------------------------------------------------------- applications


@router.post("/projects/{project_id}/applications", response_model=ApplicationOut, status_code=201)
def create_application(project_id: str, body: ApplicationCreate, db: Session = Depends(get_db), user: str = Depends(current_user)):
    get_or_404(db, Project, project_id)
    app = Application(project_id=project_id, name=body.name, role=body.role, description=body.description, created_by=user)
    db.add(app)
    db.commit()
    return app


@router.get("/projects/{project_id}/applications", response_model=list[ApplicationOut])
def list_applications(project_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Project, project_id)
    return db.scalars(select(Application).where(Application.project_id == project_id).order_by(Application.role)).all()


@router.get("/applications/{application_id}", response_model=ApplicationOut)
def get_application(application_id: str, db: Session = Depends(get_db)):
    return get_or_404(db, Application, application_id)


@router.delete("/applications/{application_id}", status_code=204)
def delete_application(application_id: str, request: Request, db: Session = Depends(get_db)):
    a = get_or_404(db, Application, application_id)
    audit_note(request, f"application {a.name} ({a.role}) deleted")
    db.delete(a)
    db.commit()


# ---------------------------------------------------------------- repositories


@router.get("/projects/{project_id}/secret-findings")
def secret_findings(project_id: str, db: Session = Depends(get_db)):
    """Where the last completed scan of each repository found what looks like a secret: file, line and kind, never the value."""
    get_or_404(db, Project, project_id)
    rows, unscanned = [], []
    for app in db.scalars(select(Application).where(Application.project_id == project_id).order_by(Application.role.desc(), Application.name)):
        for repo in app.repositories:
            snap = db.scalars(select(RepositorySnapshot).where(RepositorySnapshot.repository_id == repo.id,
                                                              RepositorySnapshot.status == JobStatus.COMPLETED)
                              .order_by(RepositorySnapshot.created_at.desc()).limit(1)).first()
            if snap is None:
                unscanned.append(repo.name)
                continue
            rows.extend({"repository": repo.name, "application": app.name, "role": app.role, "file": a["file"], "line": a.get("line"),
                         "kind": a.get("name"), "commit": snap.commit_sha}
                        for a in snap.artifacts or [] if a.get("kind") == "secret")
    rows.sort(key=lambda r: (r["repository"], r["file"], r["line"] or 0, r["kind"] or ""))
    return {"total": len(rows), "findings": rows, "not_scanned": unscanned}


@router.get("/repositories/{repository_id}/readability")
def repository_readability(repository_id: str, db: Session = Depends(get_db)):
    """What the last scan of the repository could read and what it could not, in words."""
    return scan_coverage.build(db, get_or_404(db, Repository, repository_id))


def _repo_out(db: Session, r: Repository) -> RepositoryOut:
    latest = db.scalars(select(RepositorySnapshot).where(RepositorySnapshot.repository_id == r.id)
                        .order_by(RepositorySnapshot.created_at.desc()).limit(1)).first()
    out = RepositoryOut.model_validate(r)
    out.latest_snapshot = SnapshotOut.model_validate(latest) if latest else None
    return out


@router.post("/applications/{application_id}/repositories", response_model=RepositoryOut, status_code=201)
def create_repository(application_id: str, body: RepositoryCreate, db: Session = Depends(get_db), user: str = Depends(current_user)):
    get_or_404(db, Application, application_id)
    if not settings.allow_local_paths and not scanner.is_remote(body.provider_url):
        raise ApiError(422, "local_path_not_allowed",
                       "Give the repository as a git URL (https://… or ssh); local paths are switched off on this server (MIP_ALLOW_LOCAL_PATHS=false)")
    try:
        scanner.check_repository_allowed(body.provider_url)
    except scanner.RepositoryNotAllowed as e:
        raise ApiError(422, "repository_not_allowed", str(e)) from e
    r = Repository(application_id=application_id, name=body.name, provider_url=body.provider_url,
                   default_branch=body.default_branch, kind=body.kind, created_by=user)
    db.add(r)
    db.commit()
    return _repo_out(db, r)


@router.get("/applications/{application_id}/repositories", response_model=list[RepositoryOut])
def list_repositories(application_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Application, application_id)
    repos = db.scalars(select(Repository).where(Repository.application_id == application_id).order_by(Repository.name)).all()
    return [_repo_out(db, r) for r in repos]


@router.delete("/repositories/{repository_id}", status_code=204)
def delete_repository(repository_id: str, request: Request, db: Session = Depends(get_db)):
    r = get_or_404(db, Repository, repository_id)
    audit_note(request, f"repository {r.name} deleted")
    db.delete(r)
    db.commit()


@router.post("/repositories/{repository_id}/scans", response_model=Accepted, status_code=202)
def start_scan(repository_id: str, body: ScanRequest | None = None, db: Session = Depends(get_db), user: str = Depends(current_user)):
    r = get_or_404(db, Repository, repository_id)
    _require_open(db, r.application.project_id)
    liveness.recover_interrupted(db)
    busy = db.scalars(select(RepositorySnapshot).where(
        RepositorySnapshot.repository_id == r.id,
        RepositorySnapshot.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))).first()
    if busy:
        raise ApiError(409, "scan_in_progress", "A scan of this repository is already running", {"snapshot_id": busy.id})
    snap = RepositorySnapshot(repository_id=r.id, branch=(body.branch if body else None) or r.default_branch,
                              status=JobStatus.QUEUED, created_by=user)
    db.add(snap)
    db.commit()
    jobs.submit(orchestrator.run_scan, snap.id)
    return Accepted(id=snap.id, status=JobStatus.QUEUED, status_url=f"/api/v1/snapshots/{snap.id}")


@router.get("/repositories/{repository_id}/snapshots", response_model=list[SnapshotOut])
def list_snapshots(repository_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Repository, repository_id)
    return db.scalars(select(RepositorySnapshot).where(RepositorySnapshot.repository_id == repository_id)
                      .order_by(RepositorySnapshot.created_at.desc())).all()


@router.get("/snapshots/{snapshot_id}", response_model=SnapshotOut)
def get_snapshot(snapshot_id: str, db: Session = Depends(get_db)):
    return get_or_404(db, RepositorySnapshot, snapshot_id)


@router.get("/snapshots/{snapshot_id}/artifacts")
def snapshot_artifacts(snapshot_id: str, kind: str | None = None, db: Session = Depends(get_db)):
    snap = get_or_404(db, RepositorySnapshot, snapshot_id)
    items = snap.artifacts or []
    return [a for a in items if kind is None or a.get("kind") == kind]
