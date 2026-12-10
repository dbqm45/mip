"""How far a mapping and a piece of evidence can be trusted, said in words that do not depend on a score (todo G5, G6).

An edge, the line "this feature of B is that feature of A", is one of:

- confirmed: a person decided on it (accepted, or an intentional difference);
- conflicting: the tool's own findings argue with it: a person rejected it, the analysis sent it back because what it maps to changed,
  or the code shows differences of high or critical weight;
- inferred: nobody decided and nothing argues with it: the tool's proposal.

A piece of evidence says where it comes from: code, specification, configuration, documentation or test. What a person said (an
interview) is not evidence found in a repository; it is kept in the declared facts, with its certainty.
"""

from __future__ import annotations

from ..enums import EvidenceKind, ReviewStatus, Severity
from ..models import FeatureMapping
from . import decision_carry

CONFIRMED, CONFLICTING, INFERRED = "CONFIRMED", "CONFLICTING", "INFERRED"
SPEC_FILE = ("openapi", "swagger")
CONFIG_SUFFIXES = (".properties", ".yml", ".yaml", ".ini", ".toml", ".cfg", ".conf", ".env")
HEAVY = (Severity.HIGH, Severity.CRITICAL)


def edge_status(m: FeatureMapping) -> str:
    if m.review_status in (ReviewStatus.ACCEPTED, ReviewStatus.DIFFERENT_BY_DESIGN):
        return CONFIRMED
    if m.review_status == ReviewStatus.REJECTED:
        return CONFLICTING
    if m.review_status == ReviewStatus.NEEDS_REVIEW and m.decisions and max(m.decisions, key=lambda d: d.created_at).reviewer == decision_carry.ANALYSIS:
        return CONFLICTING
    if any(f.get("severity") in HEAVY for f in m.findings or []):
        return CONFLICTING
    return INFERRED


def source_type(kind: str, path: str | None) -> str:
    """Where a piece of evidence comes from: code, specification, configuration, documentation or test."""
    name = (path or "").lower().rsplit("/", 1)[-1]
    if kind == EvidenceKind.DOC:
        return "documentation"
    if kind in (EvidenceKind.TEST, EvidenceKind.RUN):
        return "test"
    if name.startswith(SPEC_FILE):
        return "specification"
    if name.startswith(".env") or name.endswith(CONFIG_SUFFIXES):
        return "configuration"
    return "code"
