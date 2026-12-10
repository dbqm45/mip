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


class TransformationType(StrEnum):
    """How a source feature changes in the target (independent of how far the migration has got)."""

    DIRECT_REPLACEMENT = "DIRECT_REPLACEMENT"
    REIMPLEMENTATION = "REIMPLEMENTATION"
    ENHANCEMENT = "ENHANCEMENT"
    FUNCTIONAL_TRANSFORMATION = "FUNCTIONAL_TRANSFORMATION"
    RETIRED_BY_DESIGN = "RETIRED_BY_DESIGN"


class RequirementStatus(StrEnum):
    """Migration status of a requirement. Derived from the feature status, decisions and tests; never set by hand."""

    IDENTIFIED = "IDENTIFIED"
    REQUIRED = "REQUIRED"
    IN_PROGRESS = "IN_PROGRESS"
    IMPLEMENTED = "IMPLEMENTED"
    VERIFIED = "VERIFIED"
    ACCEPTED = "ACCEPTED"
    BLOCKED = "BLOCKED"


class RequirementState(StrEnum):
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    SATISFIED = "SATISFIED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    WITHDRAWN = "WITHDRAWN"
    CLOSED = "CLOSED"


class AssessmentOutcome(StrEnum):
    EQUIVALENT = "EQUIVALENT"
    EQUIVALENT_WITH_APPROVED_DEVIATIONS = "EQUIVALENT_WITH_APPROVED_DEVIATIONS"
    PARTIAL = "PARTIAL"
    NOT_EQUIVALENT = "NOT_EQUIVALENT"
    UNDETERMINED = "UNDETERMINED"


class RequirementDecision(StrEnum):
    """Human decisions on a migration requirement. Stored in the same table as mapping decisions."""

    APPROVE_REQUIREMENT = "APPROVE_REQUIREMENT"
    WITHDRAW_REQUIREMENT = "WITHDRAW_REQUIREMENT"
    ACCEPT_ASSESSMENT = "ACCEPT_ASSESSMENT"
    ACCEPT_DEVIATION = "ACCEPT_DEVIATION"
    RETIRE_BY_DESIGN = "RETIRE_BY_DESIGN"
    BLOCK = "BLOCK"
    UNBLOCK = "UNBLOCK"
    REOPEN = "REOPEN"
    MARK_OUT_OF_SCOPE = "MARK_OUT_OF_SCOPE"
    MARK_IN_SCOPE = "MARK_IN_SCOPE"
    SET_SUNSET_BLOCKER = "SET_SUNSET_BLOCKER"
    SET_OWNER = "SET_OWNER"


class OwnerSource(StrEnum):
    """Where the owning team of a requirement came from. A person's entry beats what is read from CODEOWNERS."""

    CODEOWNERS = "CODEOWNERS"
    MANUAL = "MANUAL"
    IMPORT = "IMPORT"


class OwnerCertainty(StrEnum):
    CONFIRMED = "CONFIRMED"
    PROBABLE = "PROBABLE"  # for example "Sparks?" in an inventory table
    UNKNOWN = "UNKNOWN"  # nobody is named


class QuestionStatus(StrEnum):
    OPEN = "OPEN"
    ANSWERED = "ANSWERED"
    DROPPED = "DROPPED"  # no longer needed, with a reason


class QuestionWeight(StrEnum):
    """Does the question hold the feature back? Only a BLOCKING open question changes the verdict; a LATER one is shown."""

    BLOCKING = "BLOCKING"
    LATER = "LATER"


class FeatureKind(StrEnum):
    """What a feature is to the people who use it. A view group is a BusinessCapability, not a kind."""

    VIEW = "VIEW"
    PROCESS = "PROCESS"
    OTHER = "OTHER"


class Scope(StrEnum):
    IN_SCOPE = "IN_SCOPE"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"  # left out on purpose, by a decision with a reason; not counted in readiness


class SunsetBlocker(StrEnum):
    """Does this feature stop the source application from being switched off? Unknown until a person answers."""

    YES = "YES"
    NO = "NO"
    UNKNOWN = "UNKNOWN"


class Verdict(StrEnum):
    """Feature readiness (todo #24, #25): can this move, and if not, why not. Derived, never set by hand."""

    READY = "READY"
    NEEDS_WORK = "NEEDS_WORK"
    BLOCKED = "BLOCKED"
    UNKNOWN = "UNKNOWN"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"


class Access(StrEnum):
    """What a group of people may do in a view."""

    READ = "READ"
    WRITE = "WRITE"


class Certainty(StrEnum):
    """How a declared fact is known. Nothing declared is a measurement: it says who said it and how sure that person was."""

    STATED = "STATED"  # somebody who knows said so
    ASSUMED = "ASSUMED"  # a reasonable guess
    UNVERIFIED = "UNVERIFIED"  # a lead nobody has checked


class PrerequisiteKind(StrEnum):
    INTERNAL = "INTERNAL"  # another requirement of this project
    EXTERNAL = "EXTERNAL"  # work somewhere else: another team, another system


class PrerequisiteStatus(StrEnum):
    OPEN = "OPEN"
    DONE = "DONE"
    DROPPED = "DROPPED"  # it turned out not to be a prerequisite, with a reason


class Severity(StrEnum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class GapStatus(StrEnum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    ACCEPTED = "ACCEPTED"  # an intentional difference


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
