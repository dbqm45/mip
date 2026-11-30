"""Enumerations from the MIP design document (section 5)."""

from enum import StrEnum


class AppRole(StrEnum):
    SOURCE = "SOURCE"  # application B - being migrated
    TARGET = "TARGET"  # application A - target solution


class RepoKind(StrEnum):
    BACKEND = "BACKEND"
    FRONTEND = "FRONTEND"
    LIBRARY = "LIBRARY"
    OTHER = "OTHER"


class JobStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class MigrationStatus(StrEnum):
    NOT_STARTED = "NOT_STARTED"
    IDENTIFIED = "IDENTIFIED"
    PARTIALLY_MIGRATED = "PARTIALLY_MIGRATED"
    IMPLEMENTED = "IMPLEMENTED"
    FUNCTIONALLY_VERIFIED = "FUNCTIONALLY_VERIFIED"
    DIFFERENT_BY_DESIGN = "DIFFERENT_BY_DESIGN"
    REQUIRES_REVIEW = "REQUIRES_REVIEW"


class RelationType(StrEnum):
    ONE_TO_ONE = "ONE_TO_ONE"
    ONE_TO_MANY = "ONE_TO_MANY"
    MANY_TO_ONE = "MANY_TO_ONE"
    MANY_TO_MANY = "MANY_TO_MANY"
    NO_EQUIVALENT = "NO_EQUIVALENT"


class Dimension(StrEnum):
    FUNCTIONAL = "FUNCTIONAL"
    BACKEND = "BACKEND"
    API = "API"
    FRONTEND = "FRONTEND"
    DATA = "DATA"
    INTEGRATION = "INTEGRATION"
    SECURITY = "SECURITY"
    CONFIGURATION = "CONFIGURATION"
    TESTING = "TESTING"


class Coverage(StrEnum):
    FULL = "FULL"
    PARTIAL = "PARTIAL"
    NONE = "NONE"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class ReviewStatus(StrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    DIFFERENT_BY_DESIGN = "DIFFERENT_BY_DESIGN"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    NOT_REQUIRED = "NOT_REQUIRED"


class DecisionType(StrEnum):
    ACCEPT_MAPPING = "ACCEPT_MAPPING"
    REJECT_MAPPING = "REJECT_MAPPING"
    DIFFERENT_BY_DESIGN = "DIFFERENT_BY_DESIGN"
    NEEDS_REVIEW = "NEEDS_REVIEW"


DECISION_TO_REVIEW = {
    DecisionType.ACCEPT_MAPPING: ReviewStatus.ACCEPTED,
    DecisionType.REJECT_MAPPING: ReviewStatus.REJECTED,
    DecisionType.DIFFERENT_BY_DESIGN: ReviewStatus.DIFFERENT_BY_DESIGN,
    DecisionType.NEEDS_REVIEW: ReviewStatus.NEEDS_REVIEW,
}


class Severity(StrEnum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class GapStatus(StrEnum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    ACCEPTED = "ACCEPTED"  # accepted difference (different by design)


class Priority(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"


class RecommendationStatus(StrEnum):
    PROPOSED = "PROPOSED"
    APPROVED = "APPROVED"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"
    REJECTED = "REJECTED"


class EvidenceKind(StrEnum):
    CODE = "CODE"
    API = "API"
    FRONTEND_ROUTE = "FRONTEND_ROUTE"
    SCHEMA = "SCHEMA"
    INTEGRATION = "INTEGRATION"
    TEST = "TEST"
    DOC = "DOC"
    RUN = "RUN"


class VerificationResult(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    PASSED = "PASSED"
    FAILED = "FAILED"
    ERROR = "ERROR"


class AnalysisScope(StrEnum):
    BACKEND = "BACKEND"
    FRONTEND = "FRONTEND"
    API = "API"
    DATA = "DATA"
    INTEGRATION = "INTEGRATION"
    TESTING = "TESTING"
