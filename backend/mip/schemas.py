"""API request/response schemas (REST /api/v1)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from .enums import (
    Access,
    AnalysisScope,
    AppRole,
    AssessmentOutcome,
    Certainty,
    PrerequisiteKind,
    DecisionType,
    FeatureKind,
    GapStatus,
    OwnerCertainty,
    Priority,
    QuestionWeight,
    RecommendationStatus,
    RepoKind,
    RequirementDecision,
    SunsetBlocker,
    TransformationType,
)
from .services import trust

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

    @computed_field  # where it comes from: code, specification, configuration, documentation or test
    @property
    def source_type(self) -> str:
        return trust.source_type(self.kind, self.path)


class FeatureOut(ORM):
    id: str
    application_id: str
    key: str
    name: str
    description: str | None
    business_capability: str | None
    status: str
    kind: str = "OTHER"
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
    kind: FeatureKind = FeatureKind.OTHER


class FeatureEdit(BaseModel):
    """A correction. Only what is given is changed; an empty group takes the feature out of its group."""

    name: str | None = Field(default=None, max_length=300)
    business_capability: str | None = Field(default=None, max_length=200, description="The group (area); empty for none")
    kind: FeatureKind | None = None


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
    value: str | None = None
    decided_targets: list[str] | None = None  # the targets a mapping decision was taken on
    spent_seconds: int | None = None  # how long the person looked at it before deciding (as the interface measured)
    created_at: datetime


class RequirementSummary(BaseModel):
    id: str
    transformation_type: str
    transformation_proposed: bool
    migration_status: str
    lifecycle_state: str
    outcome: str | None = None
    blocker: str | None = None


class MappingOut(BaseModel):
    requirement: RequirementSummary | None = None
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
    edge_status: str = "INFERRED"  # CONFIRMED (a person decided), CONFLICTING (something argues with it) or INFERRED (the tool's proposal)


class MappingDetail(MappingOut):
    decisions: list[DecisionOut]
    source_evidence: list[EvidenceOut]
    target_evidence: dict[str, list[EvidenceOut]]


class ReviewRequest(BaseModel):
    decision: DecisionType
    comment: str | None = Field(default=None, max_length=4000)
    reviewer: str | None = Field(default=None, max_length=200)
    spent_seconds: int | None = Field(default=None, ge=0, le=86400, description="How long the person looked at it, as the interface measured")


# ---------------------------------------------------------------- migration requirements


class AssessmentOut(ORM):
    id: str
    analysis_run_id: str | None
    outcome: str
    confidence: float
    rationale: str | None
    differences: list[dict[str, Any]]
    source_commits: list[str | None]
    target_commits: list[str | None]
    superseded_by: str | None
    created_by: str | None
    created_at: datetime


class UserOut(ORM):
    id: str
    feature_id: str
    user_group: str
    access: str
    certainty: str
    source_note: str | None


class UserPut(BaseModel):
    user_group: str = Field(min_length=1, max_length=200, description="Who they are: a team, a role, a department")
    access: Access = Access.READ
    certainty: Certainty = Certainty.STATED
    source_note: str | None = Field(default=None, max_length=2000)


class UsageOut(ORM):
    id: str
    feature_id: str
    actions: int
    window_days: int
    last_seen: date | None
    certainty: str
    source_note: str | None
    created_by: str | None
    created_at: datetime

    @computed_field  # the signal in a sentence
    @property
    def said(self) -> str:
        what = f"{self.actions} {'action' if self.actions == 1 else 'actions'} in the last {self.window_days} days"
        return what + (f", last used {self.last_seen.isoformat()}" if self.last_seen else "")


class UsagePut(BaseModel):
    actions: int = Field(ge=0, le=10_000_000, description="How many times the feature was used in the window; 0 is an answer")
    window_days: int = Field(ge=1, le=3660, description="The window the count is about, in days, up to today")
    last_seen: date | None = None
    certainty: Certainty = Certainty.STATED
    source_note: str | None = Field(default=None, max_length=2000)


class PrerequisiteOut(BaseModel):
    id: str
    requirement_id: str
    title: str
    kind: str
    target_requirement_id: str | None
    target_feature: str | None  # the name of the feature of the requirement it waits for
    team: str | None
    external_ref: str | None
    who: str  # whose work it is
    status: str  # as it stands now: a requirement it waits for ends it by being accepted
    certainty: str
    holds: bool  # does it hold the requirement back now
    source_note: str | None
    closing_note: str | None


class PrerequisiteCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300, description="What it waits for")
    kind: PrerequisiteKind
    target_requirement_id: str | None = Field(default=None, description="For another requirement of the project")
    team: str | None = Field(default=None, max_length=200, description="For other work: whose it is")
    external_ref: str | None = Field(default=None, max_length=300, description="A Jira key or a link, typed by hand")
    certainty: Certainty = Certainty.STATED
    source_note: str | None = Field(default=None, max_length=2000)


class PrerequisiteDone(BaseModel):
    note: str = Field(min_length=1, max_length=4000, description="What was done, and where it can be seen")


class PrerequisiteDrop(BaseModel):
    reason: str = Field(min_length=1, max_length=4000)


class VariantOut(ORM):
    id: str
    requirement_id: str
    name: str
    outcome: str | None
    rationale: str | None
    verdict: str = "UNKNOWN"  # the verdict of this variant alone
    verdict_reason: str = ""
    open_questions: int = 0
    blocking_questions: int = 0


class VariantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100, description="A context of the requirement, for example Transit")


class VariantAssess(BaseModel):
    outcome: AssessmentOutcome | None = Field(default=None, description="Empty takes the judgement back")
    rationale: str | None = Field(default=None, max_length=4000)


class RequirementOut(BaseModel):
    id: str
    project_id: str
    feature: FeatureRef
    capability: str | None
    transformation_type: str
    transformation_proposed: bool
    migration_status: str
    lifecycle_state: str
    acceptance_criteria: list[str]
    rationale: str | None
    retirement: dict[str, Any] | None
    deviations: list[dict[str, Any]]
    blocker: str | None
    needs_input_from: str | None
    scope: str
    scope_reason: str | None
    sunset_blocker: str
    sunset_blocker_reason: str | None
    owner_team: str | None
    owner_source: str | None
    owner_certainty: str
    open_questions: int  # all open questions of the requirement
    blocking_questions: int  # the ones that hold it back (the verdict says who is awaited)
    verdict: str
    verdict_reason: str
    inventory: dict[str, Any] | None = None  # what an inventory table said about it: priority, dependencies, notes; unverified
    variants: list[VariantOut] = []  # when there are any, the verdict is the worst of theirs
    feature_kind: str = "OTHER"  # view, process or other
    feature_manual: bool = False  # added by hand or imported: its name and group can be corrected
    users: list[UserOut] = []  # who uses the feature and what they may do there
    usage: list[UsageOut] = []  # how much it is still used, as somebody said it: the newest first, up to five
    prerequisites: list[PrerequisiteOut] = []  # what it waits for that a person declared
    approved_by: str | None
    approved_role: str | None
    approved_at: datetime | None
    outcome: str | None
    outcome_rationale: str | None
    open_gaps: int


class QuestionOut(ORM):
    id: str
    project_id: str
    requirement_id: str
    gap_id: str | None
    variant_id: str | None = None
    text: str
    asked_of: str
    weight: str
    status: str
    due: datetime | None
    external_ref: str | None
    answer: str | None
    answer_source: str | None
    answered_by: str | None
    answered_at: datetime | None
    drop_reason: str | None
    created_by: str | None
    created_at: datetime


class QuestionCreate(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    asked_of: str = Field(min_length=1, max_length=200, description="A person or a team")
    weight: QuestionWeight = QuestionWeight.BLOCKING
    due: datetime | None = None
    external_ref: str | None = Field(default=None, max_length=300, description="A Jira key or a link, typed by hand")
    gap_id: str | None = None
    variant_id: str | None = Field(default=None, description="Holds back only this variant of the requirement")


class QuestionAnswer(BaseModel):
    answer: str = Field(min_length=1, max_length=4000)
    source: str = Field(min_length=1, max_length=300, description="Where the answer comes from: a person, a page, a meeting")


class QuestionDrop(BaseModel):
    reason: str = Field(min_length=1, max_length=4000)


class AssessmentRecord(BaseModel):
    outcome: AssessmentOutcome
    rationale: str = Field(min_length=1, max_length=4000)


class InventoryImport(BaseModel):
    table: str = Field(min_length=1, max_length=2_000_000, description="The table as text: a header row, then one row per item")
    mapping: dict[str, str] | None = Field(default=None, description="Which header is which field; what is not given is read from the headers")
    carry_group: bool = True
    default_kind: FeatureKind = FeatureKind.OTHER
    leave_out_groups: list[str] = []
    leave_out_reason: str | None = Field(default=None, max_length=4000)
    dry_run: bool = False


class RequirementDetail(RequirementOut):
    assessments: list[AssessmentOut]
    decisions: list[DecisionOut]
    questions: list[QuestionOut] = []


class RequirementDecisionRequest(BaseModel):
    decision: RequirementDecision
    comment: str | None = Field(default=None, max_length=4000)
    reviewer: str | None = Field(default=None, max_length=200)
    # APPROVE_REQUIREMENT
    transformation_type: TransformationType | None = None
    acceptance_criteria: list[str] | None = None
    # RETIRE_BY_DESIGN
    impact: str | None = Field(default=None, max_length=4000)
    # ACCEPT_DEVIATION
    category: str | None = Field(default=None, max_length=64)
    # BLOCK
    needs_input_from: str | None = Field(default=None, max_length=200)
    # SET_SUNSET_BLOCKER (the comment is the criterion the answer rests on)
    sunset_blocker: SunsetBlocker | None = None
    # SET_OWNER (a person's entry; the certainty is required, so a guess is never recorded as a fact)
    owner_team: str | None = Field(default=None, max_length=200)
    owner_certainty: OwnerCertainty | None = None


# ---------------------------------------------------------------- gaps / recommendations


class RecommendationOut(ORM):
    id: str
    gap_id: str
    title: str
    description: str | None
    priority: str
    status: str
    assignee: str | None
    ticket: str | None = None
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
    ticket: str | None = Field(None, max_length=500)  # "" clears it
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
