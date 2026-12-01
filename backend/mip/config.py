"""Runtime configuration, read from environment variables (prefix MIP_)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv("MIP_DATABASE_URL", f"sqlite:///{BACKEND_DIR / 'mip.db'}"))
    # Directory for read-only clones of remote repositories.
    workdir: Path = field(default_factory=lambda: Path(os.getenv("MIP_WORKDIR", str(BACKEND_DIR / ".mip-work"))))
    # Run long jobs (scan / analysis / verification) inline instead of in a worker thread (useful in tests).
    sync_jobs: bool = field(default_factory=lambda: _bool("MIP_SYNC_JOBS", False))
    # Verification executes test commands; disabled unless explicitly allowed (MVP has no isolated containers yet).
    allow_local_verification: bool = field(default_factory=lambda: _bool("MIP_ALLOW_LOCAL_VERIFICATION", False))
    verification_timeout_s: int = field(default_factory=lambda: int(os.getenv("MIP_VERIFICATION_TIMEOUT", "300")))
    # Which analysis provider the agents use. "heuristic" is deterministic and needs no LLM.
    ai_provider: str = field(default_factory=lambda: os.getenv("MIP_AI_PROVIDER", "heuristic"))
    # LLM-backed semantic mapping (MIP_AI_PROVIDER=anthropic). Credentials: ANTHROPIC_API_KEY or `ant auth login`.
    llm_model: str = field(default_factory=lambda: os.getenv("MIP_LLM_MODEL", "claude-opus-5-5"))
    llm_effort: str = field(default_factory=lambda: os.getenv("MIP_LLM_EFFORT", "high"))
    # Hard cap on model calls per analysis run (one call per B feature that has candidates).
    llm_max_calls: int = field(default_factory=lambda: int(os.getenv("MIP_LLM_MAX_CALLS", "200")))
    llm_concurrency: int = field(default_factory=lambda: int(os.getenv("MIP_LLM_CONCURRENCY", "4")))
    # Candidate A-features sent to the model per B feature.
    llm_max_candidates: int = field(default_factory=lambda: int(os.getenv("MIP_LLM_MAX_CANDIDATES", "5")))
    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            o.strip() for o in os.getenv("MIP_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()
        )
    )
    # Load the demo project (sample repositories from ./samples) on startup when the database has no projects.
    seed_demo: bool = field(default_factory=lambda: _bool("MIP_SEED_DEMO", False))
    max_file_bytes: int = 512 * 1024


settings = Settings()
