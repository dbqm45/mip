"""SQLAlchemy model implementing the logical ERD from the MIP design package (section 5).

Audit fields (created_at, updated_at, created_by) are present on every table.
UUIDs are stored as 36-char strings so the same model runs on SQLite (dev) and PostgreSQL.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .enums import (
    Coverage,
    GapStatus,
    JobStatus,
    MigrationStatus,
    RecommendationStatus,
    RepoKind,
    ReviewStatus,
    VerificationResult,
)


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AuditMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(120), default="system")


FK = lambda target: ForeignKey(target, ondelete="CASCADE")  # noqa: E731


class Project(AuditMixin, Base):
    __tablename__ = "project"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    # Analysis configuration (enabled scopes, synonyms used by semantic mapping, ...)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    applications: Mapped[list[Application]] = relationship(back_populates="project", cascade="all, delete-orphan")


class Application(AuditMixin, Base):
    __tablename__ = "application"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(16))  # AppRole
    description: Mapped[str | None] = mapped_column(Text)

    project: Mapped[Project] = relationship(back_populates="applications")
    repositories: Mapped[list[Repository]] = relationship(back_populates="application", cascade="all, delete-orphan")


class Repository(AuditMixin, Base):
    __tablename__ = "repository"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    application_id: Mapped[str] = mapped_column(FK("application.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    # Git URL (https://...) or a local path. Never contains credentials.
    provider_url: Mapped[str] = mapped_column(String(1000))
    default_branch: Mapped[str | None] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(16), default=RepoKind.BACKEND)

    application: Mapped[Application] = relationship(back_populates="repositories")
    snapshots: Mapped[list[RepositorySnapshot]] = relationship(
        back_populates="repository", cascade="all, delete-orphan", order_by="RepositorySnapshot.created_at.desc()"
    )


class RepositorySnapshot(AuditMixin, Base):
    """Immutable snapshot of a repository at a specific commit."""

    __tablename__ = "repository_snapshot"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    repository_id: Mapped[str] = mapped_column(FK("repository.id"), index=True)
    commit_sha: Mapped[str | None] = mapped_column(String(80))
    branch: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), default=JobStatus.QUEUED)
    error: Mapped[str | None] = mapped_column(Text)
    stats: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Code-intelligence output: extracted endpoints, routes, entities, integrations, tests.
    artifacts: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    repository: Mapped[Repository] = relationship(back_populates="snapshots")
    services: Mapped[list[Service]] = relationship(back_populates="snapshot", cascade="all, delete-orphan")


class Service(AuditMixin, Base):
    __tablename__ = "service"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    snapshot_id: Mapped[str] = mapped_column(FK("repository_snapshot.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    path: Mapped[str] = mapped_column(String(1000), default=".")
    kind: Mapped[str | None] = mapped_column(String(32))
    language: Mapped[str | None] = mapped_column(String(64))
    framework: Mapped[str | None] = mapped_column(String(64))

    snapshot: Mapped[RepositorySnapshot] = relationship(back_populates="services")


class Feature(AuditMixin, Base):
    """A business capability discovered in an application (not a class nor an endpoint)."""

    __tablename__ = "feature"
    __table_args__ = (UniqueConstraint("application_id", "key", name="uq_feature_app_key"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    application_id: Mapped[str] = mapped_column(FK("application.id"), index=True)
    key: Mapped[str] = mapped_column(String(300))
    name: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    business_capability: Mapped[str | None] = mapped_column(String(200), index=True)
    status: Mapped[str] = mapped_column(String(32), default=MigrationStatus.IDENTIFIED, index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    # Structured components: api endpoints, frontend routes, data entities, integrations, tests, services.
    components: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    manual: Mapped[bool] = mapped_column(Boolean, default=False)
    last_analysis_run_id: Mapped[str | None] = mapped_column(String(36))

    application: Mapped[Application] = relationship()
    evidence: Mapped[list[Evidence]] = relationship(back_populates="feature", cascade="all, delete-orphan")


class FeatureMapping(AuditMixin, Base):
    __tablename__ = "feature_mapping"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    analysis_run_id: Mapped[str] = mapped_column(FK("analysis_run.id"), index=True)
    source_feature_id: Mapped[str] = mapped_column(FK("feature.id"), index=True)
    relation_type: Mapped[str] = mapped_column(String(32))
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    rationale: Mapped[str | None] = mapped_column(Text)
    review_required: Mapped[bool] = mapped_column(Boolean, default=False)
    review_status: Mapped[str] = mapped_column(String(32), default=ReviewStatus.PENDING)
    # How the mapping was produced: heuristic | llm | heuristic_fallback
    method: Mapped[str | None] = mapped_column(String(32), default="heuristic")
    # LLM findings: [{dimension, severity, description, intentional_difference_suspected, source_path, ...}]
    findings: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, default=list)
    # Token usage and estimated cost of the LLM call(s) behind this mapping: {model, input_tokens, ..., cost_usd}
    llm_usage: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    source_feature: Mapped[Feature] = relationship(foreign_keys=[source_feature_id])
    targets: Mapped[list[MappingTarget]] = relationship(back_populates="mapping", cascade="all, delete-orphan")
    gaps: Mapped[list[Gap]] = relationship(back_populates="mapping", cascade="all, delete-orphan")
    decisions: Mapped[list[Decision]] = relationship(back_populates="mapping", order_by="Decision.created_at.desc()")


class MappingTarget(AuditMixin, Base):
    """Coverage of a mapping, decomposed per dimension (and per target feature where applicable)."""

    __tablename__ = "mapping_target"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    mapping_id: Mapped[str] = mapped_column(FK("feature_mapping.id"), index=True)
    target_feature_id: Mapped[str | None] = mapped_column(ForeignKey("feature.id", ondelete="SET NULL"), index=True)
    coverage_dimension: Mapped[str] = mapped_column(String(32))
    coverage: Mapped[str] = mapped_column(String(32), default=Coverage.NONE)
    score: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)

    mapping: Mapped[FeatureMapping] = relationship(back_populates="targets")
    target_feature: Mapped[Feature | None] = relationship()


class Gap(AuditMixin, Base):
    __tablename__ = "gap"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    mapping_id: Mapped[str] = mapped_column(FK("feature_mapping.id"), index=True)
    category: Mapped[str] = mapped_column(String(32), index=True)  # Dimension
    severity: Mapped[str] = mapped_column(String(16), index=True)
    status: Mapped[str] = mapped_column(String(16), default=GapStatus.OPEN, index=True)
    title: Mapped[str] = mapped_column(String(400))
    description: Mapped[str | None] = mapped_column(Text)
    business_impact: Mapped[str | None] = mapped_column(Text)
    technical_impact: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    evidence_refs: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)

    mapping: Mapped[FeatureMapping] = relationship(back_populates="gaps")
    recommendations: Mapped[list[Recommendation]] = relationship(back_populates="gap", cascade="all, delete-orphan")


class Recommendation(AuditMixin, Base):
    __tablename__ = "recommendation"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    gap_id: Mapped[str] = mapped_column(FK("gap.id"), index=True)
    title: Mapped[str] = mapped_column(String(400))
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(16), default=RecommendationStatus.PROPOSED)
    assignee: Mapped[str | None] = mapped_column(String(200))
    acceptance_criteria: Mapped[list[str]] = mapped_column(JSON, default=list)
    suggested_tests: Mapped[list[str]] = mapped_column(JSON, default=list)
    dependencies: Mapped[list[str]] = mapped_column(JSON, default=list)

    gap: Mapped[Gap] = relationship(back_populates="recommendations")


class Evidence(AuditMixin, Base):
    __tablename__ = "evidence"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    feature_id: Mapped[str] = mapped_column(FK("feature.id"), index=True)
    snapshot_id: Mapped[str | None] = mapped_column(ForeignKey("repository_snapshot.id", ondelete="SET NULL"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    repository: Mapped[str | None] = mapped_column(String(200))
    commit_sha: Mapped[str | None] = mapped_column(String(80))
    path: Mapped[str] = mapped_column(String(1000))
    symbol: Mapped[str | None] = mapped_column(String(400))
    line_start: Mapped[int | None] = mapped_column(Integer)
    line_end: Mapped[int | None] = mapped_column(Integer)
    excerpt: Mapped[str | None] = mapped_column(Text)

    feature: Mapped[Feature] = relationship(back_populates="evidence")


class VerificationRun(AuditMixin, Base):
    __tablename__ = "verification_run"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    feature_id: Mapped[str] = mapped_column(FK("feature.id"), index=True)
    repository_id: Mapped[str | None] = mapped_column(ForeignKey("repository.id", ondelete="SET NULL"))
    result: Mapped[str] = mapped_column(String(16), default=VerificationResult.QUEUED)
    commit_sha: Mapped[str | None] = mapped_column(String(80))
    environment: Mapped[str | None] = mapped_column(String(200))
    test_suite: Mapped[str | None] = mapped_column(String(400))
    command: Mapped[str | None] = mapped_column(Text)
    exit_code: Mapped[int | None] = mapped_column(Integer)
    output: Mapped[str | None] = mapped_column(Text)
    artifacts: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AnalysisRun(AuditMixin, Base):
    __tablename__ = "analysis_run"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default=JobStatus.QUEUED)
    source_application_id: Mapped[str] = mapped_column(String(36))
    target_application_id: Mapped[str] = mapped_column(String(36))
    scope: Mapped[list[str]] = mapped_column(JSON, default=list)
    # {"source": [snapshot ids], "target": [snapshot ids]}  + resolved commit SHAs, for reproducibility
    snapshots: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # provider, model, prompt versions, synonyms - everything needed to reproduce the run
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    agents: Mapped[list[AgentRun]] = relationship(
        back_populates="analysis_run", cascade="all, delete-orphan", order_by="AgentRun.started_at"
    )


class AgentRun(AuditMixin, Base):
    __tablename__ = "agent_run"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    analysis_run_id: Mapped[str] = mapped_column(FK("analysis_run.id"), index=True)
    agent_name: Mapped[str] = mapped_column(String(100))
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(16), default=JobStatus.RUNNING)
    input_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    output_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    rejected_outputs: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    analysis_run: Mapped[AnalysisRun] = relationship(back_populates="agents")


class Decision(AuditMixin, Base):
    """Explicit human decision on a mapping. Append-only audit trail."""

    __tablename__ = "decision"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    mapping_id: Mapped[str | None] = mapped_column(ForeignKey("feature_mapping.id", ondelete="SET NULL"), index=True)
    # Kept so that a decision survives re-analysis (mappings are re-created per analysis run).
    source_feature_id: Mapped[str] = mapped_column(FK("feature.id"), index=True)
    decision: Mapped[str] = mapped_column(String(32))
    comment: Mapped[str | None] = mapped_column(Text)
    reviewer: Mapped[str] = mapped_column(String(200))

    mapping: Mapped[FeatureMapping | None] = relationship(back_populates="decisions")
