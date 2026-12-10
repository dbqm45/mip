"""Structured output contracts of the analysis agents.

Every agent output is validated against these Pydantic models before it is written to the
knowledge base; invalid outputs are rejected and counted on the AgentRun (NFR: "AI results
validated by schema, invalid answers never become facts").

The prompt texts are versioned here as well so that every analysis run can record exactly
which prompt version produced its results (reproducibility requirement).
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from ..enums import Coverage, Dimension, EvidenceKind, Priority, RelationType, Severity


class EvidenceRef(BaseModel):
    kind: EvidenceKind
    repository: str | None = None
    snapshot_id: str | None = None
    commit_sha: str | None = None
    path: str = Field(min_length=1)
    symbol: str | None = None
    line_start: int | None = Field(default=None, ge=1)
    line_end: int | None = Field(default=None, ge=1)
    excerpt: str | None = None


class DiscoveredFeature(BaseModel):
    key: str = Field(min_length=3)
    name: str = Field(min_length=2)
    description: str
    business_capability: str
    resource: str
    operation: str
    api_endpoints: list[dict] = []
    frontend_routes: list[dict] = []
    data_entities: list[dict] = []
    integrations: list[dict] = []
    tests: list[dict] = []
    services: list[str] = []
    secured: bool = False
    api_contract: dict[str, list[str]] = {}  # what the spec and the code disagree on: "unimplemented", "undocumented"
    evidence: list[EvidenceRef] = Field(min_length=1)  # a finding without evidence is not accepted
    confidence: float = Field(ge=0, le=1)


class CandidateScore(BaseModel):
    target_feature_id: str
    score: float = Field(ge=0, le=1)
    coverage: Coverage
    reason: str


class MappingProposal(BaseModel):
    source_feature_id: str
    relation_type: RelationType
    candidates: list[CandidateScore] = []
    coverage: dict[Dimension, Coverage]
    confidence: float = Field(ge=0, le=1)
    human_review_required: bool
    rationale: str
    method: str = "heuristic"  # heuristic | llm | heuristic_fallback
    findings: list[dict] = []  # behavioural differences found by the LLM, each citing supplied files

    @field_validator("candidates")
    @classmethod
    def _no_dupes(cls, v: list[CandidateScore]):
        ids = [c.target_feature_id for c in v]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate target candidates")
        return v


class GapProposal(BaseModel):
    mapping_id: str
    category: Dimension
    severity: Severity
    title: str = Field(min_length=5)
    description: str
    business_impact: str
    technical_impact: str
    confidence: float = Field(ge=0, le=1)
    evidence: list[EvidenceRef] = []


class RecommendationProposal(BaseModel):
    gap_id: str
    title: str = Field(min_length=5)
    description: str
    priority: Priority
    acceptance_criteria: list[str] = Field(min_length=1)
    suggested_tests: list[str] = []
    dependencies: list[str] = []


PROMPT_VERSIONS = {
    "architecture_discovery": "arch-1.0",
    "feature_discovery": "fd-1.0",
    "semantic_mapping": "sm-1.0",
    "gap_analysis": "gap-1.0",
    "recommendation": "rec-1.0",
}

# Prompt contracts from the Technical Design Document (section 7). Used by LLM-backed providers.
PROMPTS = {
    "feature_discovery": """You are a senior software architect specializing in domain-driven design and microservice architectures.
Identify business capabilities and technical features implemented in the provided repository context.
Rules: 1. Do not invent functionality. 2. Use only supplied repository evidence. 3. Distinguish business capabilities
from technical implementation details. 4. Identify dependencies between components. 5. Reference source files and
symbols. 6. Indicate uncertainty. 7. Return structured JSON only.""",
    "semantic_mapping": """You are a senior software architect responsible for evaluating functional equivalence between two
independently developed applications. Determine whether features implemented in Application B have equivalent
implementations in Application A. Rules: 1. Do not compare only names. 2. Analyze business responsibility.
3. Consider different architectural boundaries. 4. Support many-to-many mappings. 5. Distinguish equivalent, partial
and missing functionality. 6. Identify intentional architectural differences only when supported by evidence.
7. Never claim functional equivalence without supporting evidence. 8. Return structured JSON.""",
    "gap_analysis": """You are a senior migration architect analyzing functional and technical differences between two
applications. Identify what must be implemented or changed in Application A to achieve the required functional
behavior of Application B. Distinguish intentional differences from missing functionality, define acceptance
criteria, reference evidence, indicate uncertainty and risks.""",
    "recommendation": """You are a software delivery architect preparing an actionable migration backlog. Convert the
verified gaps into implementation tasks (title, description, business value, technical scope, dependencies, priority,
acceptance criteria, testing requirements, source references). Do not create duplicate tasks. Do not invent
dependencies. Flag missing information for human review.""",
}
