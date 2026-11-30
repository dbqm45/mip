"""Migration Overview dashboard and export (Sprint 6)."""

from __future__ import annotations

import csv
import io
from collections import Counter, defaultdict

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..enums import AppRole, Coverage, GapStatus, JobStatus, MigrationStatus, ReviewStatus
from ..models import AnalysisRun, Application, Evidence, Feature, FeatureMapping, Project
from ..services import status
from .common import get_or_404, mapping_out

router = APIRouter(tags=["dashboard"])

DONE = {MigrationStatus.FUNCTIONALLY_VERIFIED, MigrationStatus.IMPLEMENTED, MigrationStatus.DIFFERENT_BY_DESIGN}


def _progress(statuses: list[str]) -> float:
    if not statuses:
        return 0.0
    done = sum(s in DONE for s in statuses)
    partial = sum(s == MigrationStatus.PARTIALLY_MIGRATED for s in statuses)
    return round((done + 0.5 * partial) / len(statuses), 3)


def _project_llm_usage(db: Session, project_id: str) -> dict | None:
    """Tokens and estimated cost of all LLM-assisted analyses of the project (incl. failed runs that spent tokens)."""
    runs = db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == project_id)).all()
    llm_runs = [r for r in runs if (r.summary or {}).get("llm")]
    if not llm_runs:
        return None
    tot = {"analyses": len(llm_runs), "calls": 0, "total_tokens": 0, "input_tokens": 0, "output_tokens": 0,
           "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0, "cost_usd": 0.0}
    for r in llm_runs:
        s = r.summary["llm"]
        tot["calls"] += s.get("calls", 0)
        tot["total_tokens"] += s.get("total_tokens", 0)
        tot["cost_usd"] += s.get("cost_usd") or 0
        for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
            tot[k] += (s.get("usage") or {}).get(k, 0)
    last = max(llm_runs, key=lambda r: r.created_at)
    tot["cost_usd"] = round(tot["cost_usd"], 4)
    tot["last_analysis_cost_usd"] = round(last.summary["llm"].get("cost_usd") or 0, 4)
    return tot


@router.get("/projects/{project_id}/dashboard")
def dashboard(project_id: str, db: Session = Depends(get_db)):
    project = get_or_404(db, Project, project_id)
    apps = {a.role: a for a in project.applications}
    run = status.latest_completed_analysis(db, project_id)
    last_any = db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == project_id)
                          .order_by(AnalysisRun.created_at.desc()).limit(1)).first()
    base = {
        "project": {"id": project.id, "name": project.name},
        "applications": {r: {"id": a.id, "name": a.name, "repositories": len(a.repositories)} for r, a in apps.items()},
        "latest_analysis": None,
        "running_analysis": (
            {"id": last_any.id, "status": last_any.status} if last_any and last_any.status in (JobStatus.QUEUED, JobStatus.RUNNING) else None
        ),
        "last_failed_analysis": (
            {"id": last_any.id, "error": last_any.error} if last_any and last_any.status == JobStatus.FAILED else None
        ),
    }
    base["llm_usage"] = _project_llm_usage(db, project_id)
    if run is None:
        return base

    mappings = db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == run.id)).all()
    src_feats = [m.source_feature for m in mappings]
    statuses = [f.status for f in src_feats]
    st = Counter(statuses)
    total = len(src_feats) or 1

    by_cap: dict[str, list[str]] = defaultdict(list)
    for f in src_feats:
        by_cap[f.business_capability or "—"].append(f.status)
    capabilities = sorted(
        ({"name": k, "features": len(v), "progress": _progress(v), "statuses": dict(Counter(v))} for k, v in by_cap.items()),
        key=lambda c: c["progress"],
    )

    gaps = [g for m in mappings for g in m.gaps]
    open_gaps = [g for g in gaps if g.status in (GapStatus.OPEN, GapStatus.IN_PROGRESS)]
    coverage: dict[str, Counter] = defaultdict(Counter)
    for m in mappings:
        for t in m.targets:
            if t.target_feature_id is None:
                coverage[t.coverage_dimension][t.coverage] += 1

    ids = [f.id for f in src_feats]
    with_ev = db.scalar(select(func.count(func.distinct(Evidence.feature_id))).where(Evidence.feature_id.in_(ids))) or 0
    recs = [r for g in gaps for r in g.recommendations]
    tgt_count = 0
    if AppRole.TARGET in apps:
        tgt_count = db.scalar(select(func.count(Feature.id)).where(
            Feature.application_id == apps[AppRole.TARGET].id, Feature.active.is_(True))) or 0

    return {
        **base,
        "latest_analysis": {
            "id": run.id, "finished_at": run.finished_at, "scope": run.scope,
            "source_commits": (run.snapshots or {}).get("source_commits", []),
            "target_commits": (run.snapshots or {}).get("target_commits", []),
        },
        "kpi": {
            "source_features": len(src_feats),
            "target_features": tgt_count,
            "progress": _progress(statuses),
            "verified_pct": round(st[MigrationStatus.FUNCTIONALLY_VERIFIED] / total, 3),
            "implemented_pct": round(st[MigrationStatus.IMPLEMENTED] / total, 3),
            "partial_pct": round(st[MigrationStatus.PARTIALLY_MIGRATED] / total, 3),
            "missing_pct": round(st[MigrationStatus.NOT_STARTED] / total, 3),
            "review_pending": sum(1 for m in mappings if m.review_status in (ReviewStatus.PENDING, ReviewStatus.NEEDS_REVIEW)),
            "open_gaps": len(open_gaps),
            "critical_gaps": sum(1 for g in open_gaps if g.severity in ("CRITICAL", "HIGH")),
            "evidence_ratio": round(with_ev / total, 3),
            "recommendations": len(recs),
        },
        "status_distribution": dict(st),
        "capabilities": capabilities,
        "gaps_by_category": dict(Counter(g.category for g in open_gaps)),
        "gaps_by_severity": dict(Counter(g.severity for g in open_gaps)),
        "coverage_by_dimension": {k: {c: v.get(c, 0) for c in Coverage} for k, v in coverage.items()},
        "relations": dict(Counter(m.relation_type for m in mappings)),
        "recommendations_by_status": dict(Counter(r.status for r in recs)),
    }


@router.get("/projects/{project_id}/export")
def export(project_id: str, format: str = Query("csv", pattern="^(csv|json)$"), db: Session = Depends(get_db)):
    project = get_or_404(db, Project, project_id)
    run = status.latest_completed_analysis(db, project_id)
    mappings = db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == run.id)).all() if run else []
    rows = []
    for m in mappings:
        mo = mapping_out(m)
        rows.append({
            "capability": mo.source_feature.business_capability,
            "source_feature": mo.source_feature.name,
            "source_key": mo.source_feature.key,
            "status": mo.source_feature.status,
            "relation": mo.relation_type,
            "targets": "; ".join(c.feature.name for c in mo.candidates),
            "confidence": mo.confidence,
            "review_status": mo.review_status,
            **{f"coverage_{k.lower()}": v for k, v in mo.coverage.items()},
            "open_gaps": mo.open_gaps,
        })
    if format == "json":
        return JSONResponse({"project": project.name, "analysis_id": run.id if run else None,
                             "snapshots": run.snapshots if run else None, "mappings": rows})
    buf = io.StringIO()
    fields = sorted({k for r in rows for k in r}, key=lambda k: (not k.startswith(("capability", "source", "status")), k))
    w = csv.DictWriter(buf, fieldnames=fields or ["capability"])
    w.writeheader()
    w.writerows(rows)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="mip-{project_id[:8]}.csv"'})


_ = Application
