"""API request/response schemas (REST /api/v1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .enums import AnalysisScope, AppRole, DecisionType, GapStatus, Priority, RecommendationStatus, RepoKind

T = TypeVar("T")


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    limit: int


class Accepted(BaseModel):
    id: str
    status: str
    status_url: str


# ---------------------------------------------------------------- projects


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    config: dict[str, Any] = {}


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    config: dict[str, Any] | None = None


class ProjectOut(ORM):
    id: str
    name: str
    description: str | None
    config: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ProjectSummary(ProjectOut):
    applications: int = 0
    repositories: int = 0
    source_features: int = 0
    progress: float | None = None
    last_analysis_status: str | None = None
    last_analysis_at: datetime | None = None


# ---------------------------------------------------------------- applications / repos


class ApplicationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    role: AppRole
    description: str | None = None


class ApplicationOut(ORM):
    id: str
    project_id: str
    name: str
    role: str
    description: str | None
    created_at: datetime


class RepositoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    provider_url: str = Field(min_length=1, max_length=1000)
    default_branch: str | None = None
    kind: RepoKind = RepoKind.BACKEND

    @field_validator("provider_url")
    @classmethod
    def no_credentials(cls, v: str) -> str:
        # Tokens belong in a secrets manager, never in stored URLs (they could leak into prompts/logs).
        if "@" in v.split("://", 1)[-1].split("/", 1)[0] and v.startswith("http"):
            raise ValueError("provider_url must not contain credentials")
        return v.strip()


class ServiceOut(ORM):
    id: str
    name: str
    path: str
    kind: str | None
    language: str | None
    framework: str | None


class SnapshotOut(ORM):
    id: str
    repository_id: str
    commit_sha: str | None
    branch: str | None
    status: str
    error: str | None
    stats: dict[str, Any]
    scanned_at: datetime | None
    created_at: datetime
    services: list[ServiceOut] = []


class RepositoryOut(ORM):
    id: str
    application_id: str
    name: str
    provider_url: str
    default_branch: str | None
    kind: str
    created_at: datetime
    latest_snapshot: SnapshotOut | None = None


class ScanRequest(BaseModel):
    branch: str | None = None


# ---------------------------------------------------------------- analysis


class AnalysisSnapshots(BaseModel):
    source: list[str] = []
    target: list[str] = []


class AnalysisCreate(BaseModel):
    source_application_id: str
    target_application_id: str
    analysis_scope: list[AnalysisScope] = [
        AnalysisScope.BACKEND, AnalysisScope.FRONTEND, AnalysisScope.API, AnalysisScope.DATA,
        AnalysisScope.INTEGRATION, AnalysisScope.TESTING,
    ]
    repository_snapshots: AnalysisSnapshots = AnalysisSnapshots()
    # "heuristic" (no LLM) or "anthropic" (Claude judges equivalence). Defaults to MIP_AI_PROVIDER.
    # "demo" simulates the LLM judge offline (no API call, zero cost) for exploring the UI.
    mapping_provider: Literal["heuristic", "anthropic", "demo"] | None = None


class AnalysisAccepted(BaseModel):
    analysis_id: str
    status: str
    status_url: str


class AgentRunOut(ORM):
    id: str
    agent_name: str
    model: str
    prompt_version: str | None
    status: str
    input_summary: dict[str, Any]
    output_summary: dict[str, Any]
    rejected_outputs: int
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None


class AnalysisOut(ORM):
    id: str
    project_id: str
    status: str
    source_application_id: str
    target_application_id: str
    scope: list[str]
    snapshots: dict[str, Any]
    config: dict[str, Any]
    summary: dict[str, Any]
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class AnalysisResults(BaseModel):
    analysis: AnalysisOut
    status_distribution: dict[str, int]
    links: dict[str, str]


# ---------------------------------------------------------------- features / evidence


class EvidenceOut(ORM):
    id: str
    kind: str
    repository: str | None
    commit_sha: str | None
    path: str
    symbol: str | None
    line_start: int | None
    line_end: int | None
    excerpt: str | None
    snapshot_id: str | None


class FeatureOut(ORM):
    id: str
    application_id: str
    key: str
    name: str
    description: str | None
    business_capability: str | None
    status: str
    confidence: float
    components: dict[str, Any]
    active: bool
    manual: bool
    evidence_count: int = 0


class FeatureDetail(FeatureOut):
    evidence: list[EvidenceOut]
    mapping_id: str | None = None
    mapped_from: list[dict[str, Any]] = []


class FeatureCreate(BaseModel):
    """Manual feature (e.g. architect adds a capability AI did not detect)."""

    key: str = Field(min_length=3, max_length=300)
    name: str = Field(min_length=2, max_length=300)
    description: str | None = None
    business_capability: str | None = None


# ---------------------------------------------------------------- mappings / decisions


class FeatureRef(ORM):
    id: str
    key: str
    name: str
    status: str
    business_capability: str | None


class MappingCandidate(BaseModel):
    feature: FeatureRef
    score: float | None
    coverage: str
    reason: str | None


class DecisionOut(ORM):
    id: str
    mapping_id: str | None
    source_feature_id: str
    decision: str
    comment: str | None
    reviewer: str
    created_at: datetime


class MappingOut(BaseModel):
    id: str
    analysis_run_id: str
    source_feature: FeatureRef
    relation_type: str
    confidence: float
    rationale: str | None
    review_required: bool
    review_status: str
    candidates: list[MappingCandidate]
    coverage: dict[str, str]
    open_gaps: int
    method: str | None = None
    findings: list[dict[str, Any]] = []
    llm_usage: dict[str, Any] | None = None


class MappingDetail(MappingOut):
    decisions: list[DecisionOut]
    source_evidence: list[EvidenceOut]
    target_evidence: dict[str, list[EvidenceOut]]


class ReviewRequest(BaseModel):
    decision: DecisionType
    comment: str | None = Field(default=None, max_length=4000)
    reviewer: str | None = Field(default=None, max_length=200)


# ---------------------------------------------------------------- gaps / recommendations


class RecommendationOut(ORM):
    id: str
    gap_id: str
    title: str
    description: str | None
    priority: str
    status: str
    assignee: str | None
    acceptance_criteria: list[str]
    suggested_tests: list[str]
    dependencies: list[str]
    updated_at: datetime


class RecommendationWithContext(RecommendationOut):
    gap_title: str
    gap_category: str
    gap_severity: str
    feature: FeatureRef


class RecommendationUpdate(BaseModel):
    status: RecommendationStatus | None = None
    assignee: str | None = None
    priority: Priority | None = None


class GapOut(BaseModel):
    id: str
    mapping_id: str
    category: str
    severity: str
    status: str
    title: str
    description: str | None
    business_impact: str | None
    technical_impact: str | None
    confidence: float
    feature: FeatureRef
    recommendations: int


class GapDetail(GapOut):
    evidence_refs: list[dict[str, Any]]
    recommendation_items: list[RecommendationOut]


class GapUpdate(BaseModel):
    status: GapStatus


# ---------------------------------------------------------------- verification


class VerificationCreate(BaseModel):
    repository_id: str | None = None
    command: str = Field(min_length=1, max_length=2000)
    test_suite: str | None = None
    environment: str | None = "local"


class VerificationOut(ORM):
    id: str
    feature_id: str
    repository_id: str | None
    result: str
    commit_sha: str | None
    environment: str | None
    test_suite: str | None
    command: str | None
    exit_code: int | None
    output: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
