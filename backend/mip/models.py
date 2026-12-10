"""SQLAlchemy model implementing the logical ERD from the MIP design package (section 5).

Audit fields (created_at, updated_at, created_by) are present on every table.
UUIDs are stored as 36-char strings so the same model runs on SQLite (dev) and PostgreSQL.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .instance import INSTANCE_ID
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


class JobLiveness:
    """Who runs a job and when it last showed a sign of life.

    A job runs in a thread of the process that created it, and that process may stop at any moment (a deploy, scaling in,
    a crash). `owner` is the process (see `instance.py`), `heartbeat_at` is refreshed while it is alive. A job whose
    heartbeat has stopped is marked as interrupted by `services/liveness.py` instead of staying "running" for ever.
    """

    owner: Mapped[str | None] = mapped_column(String(100), default=lambda: INSTANCE_ID)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utcnow)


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


class RepositorySnapshot(AuditMixin, JobLiveness, Base):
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


class BusinessCapability(AuditMixin, Base):
    """A stable business responsibility, independent of names and technology; groups features of both applications."""

    __tablename__ = "business_capability"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_capability_project_name"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)


class CapabilityAlias(AuditMixin, Base):
    """Another name that leads to a capability. A scan, an import or a person may say "Party" for what the project calls
    "Customer"; once the two were put together, the old name stays here so that it finds its way to the same capability."""

    __tablename__ = "capability_alias"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_capability_alias_project_name"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    capability_id: Mapped[str] = mapped_column(ForeignKey("business_capability.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))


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
    capability_id: Mapped[str | None] = mapped_column(ForeignKey("business_capability.id", ondelete="SET NULL"), index=True)
    # Why it is in that capability: NAME (the name the scan gave it), TABLE (an imported table), MAPPING (an accepted mapping tied it to a
    # feature of the other side), PERSON (somebody put it there: a merge, a correction). A scan does not overwrite what a person or a mapping said.
    capability_source: Mapped[str | None] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(32), default=MigrationStatus.IDENTIFIED, index=True)
    # VIEW, PROCESS or OTHER: what the people who use it call it. Grouping is the business capability.
    kind: Mapped[str] = mapped_column(String(16), default="OTHER", server_default="OTHER")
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
    requirement_id: Mapped[str | None] = mapped_column(ForeignKey("migration_requirement.id", ondelete="SET NULL"), index=True)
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
    # The epic or ticket this task was put under by hand (a key such as EBO-123 or a link); kept through a new analysis.
    ticket: Mapped[str | None] = mapped_column(String(500))
    # A person set the priority: the analysis keeps it. Otherwise it follows the severity of the gap and what the feature means.
    priority_by_hand: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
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


class VerificationRun(AuditMixin, JobLiveness, Base):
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


class AnalysisRun(AuditMixin, JobLiveness, Base):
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
    # Who decided is stored as data so that a later split (business / technical) needs no schema change.
    reviewer_role: Mapped[str | None] = mapped_column(String(32), default="DOMAIN_EXPERT")
    requirement_id: Mapped[str | None] = mapped_column(ForeignKey("migration_requirement.id", ondelete="SET NULL"), index=True)
    # The answer a decision gives, when it gives one (SET_SUNSET_BLOCKER: YES, NO or UNKNOWN).
    value: Mapped[str | None] = mapped_column(String(32))
    # A decision on a mapping: the keys of the target features it was taken on. After a new analysis it is compared with what the
    # analysis maps now; when they differ the decision no longer holds and goes back to review. None: taken before this was kept.
    decided_targets: Mapped[list[str] | None] = mapped_column(JSON)
    # How long the person looked at it before deciding, in seconds, as the interface measured it (open to decision). Only a number
    # for the effort of review (todo U05); none when the decision came from elsewhere (the API, the demo) or from the analysis.
    spent_seconds: Mapped[int | None] = mapped_column(Integer)

    mapping: Mapped[FeatureMapping | None] = relationship(back_populates="decisions")


class MigrationRequirement(AuditMixin, Base):
    """What must happen to one source feature: be kept, changed or retired on purpose.

    Exists whether or not the target has done anything yet. `migration_status` is derived (never set by hand);
    `lifecycle_state` changes only through recorded human decisions, apart from the NEEDS_REVIEW flag set when the
    evidence behind an accepted assessment changes.
    """

    __tablename__ = "migration_requirement"
    __table_args__ = (UniqueConstraint("source_feature_id", name="uq_requirement_source_feature"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    source_feature_id: Mapped[str] = mapped_column(FK("feature.id"), index=True)
    capability_id: Mapped[str | None] = mapped_column(ForeignKey("business_capability.id", ondelete="SET NULL"), index=True)
    transformation_type: Mapped[str] = mapped_column(String(32))
    transformation_proposed: Mapped[bool] = mapped_column(Boolean, default=True)  # True until a person confirms the type
    migration_status: Mapped[str] = mapped_column(String(16), default="IDENTIFIED", index=True)
    lifecycle_state: Mapped[str] = mapped_column(String(16), default="DRAFT", index=True)
    acceptance_criteria: Mapped[list[str]] = mapped_column(JSON, default=list)
    rationale: Mapped[str | None] = mapped_column(Text)
    # RETIRED_BY_DESIGN: {"reason", "impact", "decided_by", "decided_at"}
    retirement: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    # Differences a person accepted: [{"category", "comment", "decided_by", "decided_at"}]
    deviations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    blocker: Mapped[str | None] = mapped_column(Text)
    needs_input_from: Mapped[str | None] = mapped_column(String(200))
    # Scope and sunset blocker change only through decisions (MARK_OUT_OF_SCOPE, MARK_IN_SCOPE, SET_SUNSET_BLOCKER);
    # these columns read the latest one. The reason is the decision's comment.
    scope: Mapped[str] = mapped_column(String(16), default="IN_SCOPE", server_default="IN_SCOPE", index=True)
    scope_reason: Mapped[str | None] = mapped_column(Text)
    sunset_blocker: Mapped[str] = mapped_column(String(8), default="UNKNOWN", server_default="UNKNOWN")
    sunset_blocker_reason: Mapped[str | None] = mapped_column(Text)
    # One owning team, with where the name came from and how sure it is. Changes only through SET_OWNER.
    owner_team: Mapped[str | None] = mapped_column(String(200), index=True)
    owner_source: Mapped[str | None] = mapped_column(String(16))
    owner_certainty: Mapped[str] = mapped_column(String(16), default="UNKNOWN", server_default="UNKNOWN")
    # Outcome a person accepted; if a later assessment differs, the requirement returns to NEEDS_REVIEW.
    accepted_outcome: Mapped[str | None] = mapped_column(String(48))
    approved_by: Mapped[str | None] = mapped_column(String(200))
    approved_role: Mapped[str | None] = mapped_column(String(32))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_commits: Mapped[list[str]] = mapped_column(JSON, default=list)
    target_commits: Mapped[list[str]] = mapped_column(JSON, default=list)

    source_feature: Mapped[Feature] = relationship()
    capability: Mapped[BusinessCapability | None] = relationship()
    assessments: Mapped[list[EquivalenceAssessment]] = relationship(
        back_populates="requirement", cascade="all, delete-orphan", order_by="EquivalenceAssessment.created_at.desc()"
    )


class EquivalenceAssessment(AuditMixin, Base):
    """The tool's (or a person's) judgement of how far the target meets a requirement. Append-only."""

    __tablename__ = "equivalence_assessment"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    requirement_id: Mapped[str] = mapped_column(FK("migration_requirement.id"), index=True)
    analysis_run_id: Mapped[str | None] = mapped_column(ForeignKey("analysis_run.id", ondelete="SET NULL"), index=True)
    outcome: Mapped[str] = mapped_column(String(48))
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    rationale: Mapped[str | None] = mapped_column(Text)
    differences: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    source_commits: Mapped[list[str]] = mapped_column(JSON, default=list)
    target_commits: Mapped[list[str]] = mapped_column(JSON, default=list)
    superseded_by: Mapped[str | None] = mapped_column(String(36))

    requirement: Mapped[MigrationRequirement] = relationship(back_populates="assessments")


class Variant(AuditMixin, Base):
    """One context of a requirement that may be answered differently, such as Transit, Home or Workplace for a charger view.

    The requirement is one; its variants each have their own assessment (a person's, with reasons) and their own open
    questions. A requirement with variants can move only where every variant can: its verdict is the worst of theirs.
    """

    __tablename__ = "variant"
    __table_args__ = (UniqueConstraint("requirement_id", "name", name="uq_variant_requirement_name"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    requirement_id: Mapped[str] = mapped_column(FK("migration_requirement.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    outcome: Mapped[str | None] = mapped_column(String(48))  # the assessment of a person; none until somebody judges it
    rationale: Mapped[str | None] = mapped_column(Text)

    requirement: Mapped[MigrationRequirement] = relationship()


class FeatureUser(AuditMixin, Base):
    """Who uses a feature and what they may do there (read, or write): "Control Tower, read and write". Said by a person, with
    how sure they are; it is information for whoever decides, and it decides nothing itself."""

    __tablename__ = "feature_user"
    __table_args__ = (UniqueConstraint("feature_id", "user_group", name="uq_feature_user_group"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    feature_id: Mapped[str] = mapped_column(FK("feature.id"), index=True)
    user_group: Mapped[str] = mapped_column(String(200))
    access: Mapped[str] = mapped_column(String(8), default="READ")
    certainty: Mapped[str] = mapped_column(String(12), default="STATED")
    source_note: Mapped[str | None] = mapped_column(Text)

    feature: Mapped[Feature] = relationship()


class AiCall(AuditMixin, Base):
    """One request to a language model, as it was sent: for the audit of what left the application, and for the account of what it
    cost. The text is what the model was given (code excerpts already stripped of secrets); it is removed when the migration is
    closed, the rest stays."""

    __tablename__ = "ai_call"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    analysis_run_id: Mapped[str | None] = mapped_column(String(36), index=True)
    source_feature_id: Mapped[str | None] = mapped_column(String(36))
    provider: Mapped[str] = mapped_column(String(16))  # anthropic | demo
    model: Mapped[str | None] = mapped_column(String(80))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    prompt_sha256: Mapped[str] = mapped_column(String(64))
    prompt_chars: Mapped[int] = mapped_column(Integer)
    prompt: Mapped[str | None] = mapped_column(Text)
    files: Mapped[list[str]] = mapped_column(JSON, default=list)  # the files the excerpts in it come from
    candidates: Mapped[list[str]] = mapped_column(JSON, default=list)  # keys of the features it was asked to compare with
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float | None] = mapped_column(Float)  # none: the model is not in the price list
    error: Mapped[str | None] = mapped_column(Text)
    # What the model answered (its judgement of the mapping), so that the same request is not paid for twice; and, when this record
    # is not a request but the reuse of an earlier answer, the record it was taken from (nothing was sent, nothing was billed).
    response: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    reused_from: Mapped[str | None] = mapped_column(String(36))


class FeatureUsage(AuditMixin, Base):
    """What somebody found out about how much a feature of the source is still used: "3 actions in the last 90 days, last on
    1 November", with where it comes from and how sure they are. Typed in by a person, nothing measures it here. Each record stays
    (the newest one is the answer, the older ones are how it changed). It informs whoever decides; it decides nothing itself."""

    __tablename__ = "feature_usage"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    feature_id: Mapped[str] = mapped_column(FK("feature.id"), index=True)
    actions: Mapped[int] = mapped_column(Integer)  # how many times the feature was used in the window; 0 is an answer
    window_days: Mapped[int] = mapped_column(Integer)  # the window the count is about, in days, up to today
    last_seen: Mapped[date | None] = mapped_column(Date)  # the day of the last use, when it is known
    certainty: Mapped[str] = mapped_column(String(12), default="STATED")
    source_note: Mapped[str | None] = mapped_column(Text)

    feature: Mapped[Feature] = relationship()


class Prerequisite(AuditMixin, Base):
    """Something a requirement waits for that a person declared: another requirement of the project, or work somewhere else (the
    login of the new application depends on another team's work). Not a Dependency in the sense of the glossary, which is only
    what the code shows. While it is open, and stated or assumed, it holds the feature back; an unverified lead is shown and holds
    nothing. A requirement it waits for ends it when that one is accepted; other work is marked done by a person."""

    __tablename__ = "prerequisite"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    requirement_id: Mapped[str] = mapped_column(FK("migration_requirement.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(12))
    target_requirement_id: Mapped[str | None] = mapped_column(ForeignKey("migration_requirement.id", ondelete="CASCADE"), index=True)
    team: Mapped[str | None] = mapped_column(String(200))  # whose work it is, for other work
    external_ref: Mapped[str | None] = mapped_column(String(300))  # a Jira key or a link, typed by hand
    status: Mapped[str] = mapped_column(String(12), default="OPEN", index=True)
    certainty: Mapped[str] = mapped_column(String(12), default="STATED")
    source_note: Mapped[str | None] = mapped_column(Text)
    closing_note: Mapped[str | None] = mapped_column(Text)  # what was done, or why it is dropped

    requirement: Mapped[MigrationRequirement] = relationship(foreign_keys=[requirement_id])
    target: Mapped[MigrationRequirement | None] = relationship(foreign_keys=[target_requirement_id])


class Question(AuditMixin, Base):
    """Something nobody in this tool can answer, put to a person or team, about one requirement (todo #22).

    An open BLOCKING question holds the feature back (verdict NEEDS_WORK, waiting for `asked_of`); a LATER one is only shown.
    The answer is kept with its source and who gave it, and is written to the decision history of the requirement.
    """

    __tablename__ = "question"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    requirement_id: Mapped[str] = mapped_column(FK("migration_requirement.id"), index=True)
    gap_id: Mapped[str | None] = mapped_column(ForeignKey("gap.id", ondelete="SET NULL"), index=True)
    # A question about one variant holds back only that variant; one without a variant holds back the whole requirement.
    variant_id: Mapped[str | None] = mapped_column(ForeignKey("variant.id", ondelete="SET NULL"), index=True)
    text: Mapped[str] = mapped_column(Text)
    asked_of: Mapped[str] = mapped_column(String(200), index=True)  # a person or a team
    weight: Mapped[str] = mapped_column(String(16), default="BLOCKING")
    status: Mapped[str] = mapped_column(String(16), default="OPEN", index=True)
    due: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    external_ref: Mapped[str | None] = mapped_column(String(300))  # a Jira key or a link, typed by hand
    answer: Mapped[str | None] = mapped_column(Text)
    answer_source: Mapped[str | None] = mapped_column(String(300))  # where the answer comes from: a person, a page, a meeting
    answered_by: Mapped[str | None] = mapped_column(String(200))
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    drop_reason: Mapped[str | None] = mapped_column(Text)

    requirement: Mapped[MigrationRequirement] = relationship()


class ReadinessAttestation(AuditMixin, Base):
    """A person's statement about one replacement-readiness criterion the tool cannot see. Append-only.

    Valid only for the commits it was given on; after a new analysis on other commits it counts as stale.
    """

    __tablename__ = "readiness_attestation"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    criterion: Mapped[str] = mapped_column(String(48), index=True)
    status: Mapped[str] = mapped_column(String(16))  # MET | NOT_MET
    comment: Mapped[str] = mapped_column(Text)
    attested_by: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(32), default="DOMAIN_EXPERT")
    source_commits: Mapped[list[str]] = mapped_column(JSON, default=list)
    target_commits: Mapped[list[str]] = mapped_column(JSON, default=list)

class RepositoryChange(AuditMixin, Base):
    """A push to an analysed repository, reported by a webhook. Pending until an analysis has taken it into account."""

    __tablename__ = "repository_change"
    __table_args__ = (UniqueConstraint("repository_id", "delivery_id", name="uq_change_repo_delivery"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    repository_id: Mapped[str] = mapped_column(FK("repository.id"), index=True)
    side: Mapped[str] = mapped_column(String(16))  # SOURCE | TARGET
    delivery_id: Mapped[str | None] = mapped_column(String(80))
    branch: Mapped[str | None] = mapped_column(String(200))
    commit_sha: Mapped[str | None] = mapped_column(String(80))
    pusher: Mapped[str | None] = mapped_column(String(200))
    message: Mapped[str | None] = mapped_column(String(400))
    handled_analysis_id: Mapped[str | None] = mapped_column(ForeignKey("analysis_run.id", ondelete="SET NULL"), index=True)

    repository: Mapped[Repository] = relationship()

class ReferenceRow(AuditMixin, Base):
    """One row of the human-made inventory of the source application, used as a yardstick for what the tool found.

    Not a feature and not the truth. Matching to features is computed on demand; only a person's override is stored.
    """

    __tablename__ = "reference_row"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(FK("project.id"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    name: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    area: Mapped[str | None] = mapped_column(String(200))
    override: Mapped[str | None] = mapped_column(String(16))  # None | "feature" | "none"
    override_feature_id: Mapped[str | None] = mapped_column(ForeignKey("feature.id", ondelete="SET NULL"))
    override_by: Mapped[str | None] = mapped_column(String(200))


class AuditEvent(Base):
    """One request that changed something: who, what and how it ended. Append-only; never edited or deleted by the application.

    Written by the middleware for every POST, PUT, PATCH and DELETE of the API (see main.py). `user` is the name from the
    sign-in; without it (development) only a claim of the X-User header, which `signed_in` says. A decision on a mapping or a
    requirement has its own history (`Decision`); this one is for everything else too: deleting a project, a status of a gap.
    """

    __tablename__ = "audit_event"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    user: Mapped[str] = mapped_column(String(200), index=True)
    signed_in: Mapped[bool] = mapped_column(Boolean, default=False)
    method: Mapped[str] = mapped_column(String(8))
    route: Mapped[str] = mapped_column(String(200))  # the template: /api/v1/projects/{project_id}
    path: Mapped[str] = mapped_column(String(400))  # the address with the ids (never the query string)
    status: Mapped[int] = mapped_column(Integer)
    request_id: Mapped[str | None] = mapped_column(String(64))
    summary: Mapped[str | None] = mapped_column(String(300))  # what was changed, in words, where the endpoint says it
