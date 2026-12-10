"""Runtime configuration, read from environment variables (prefix MIP_)."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.engine import URL

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent


DEV_SIGN_IN_CONFIRMATION = "anybody-can-sign-in-as-anybody"


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# The platform writes the database of a service into SSM as three separate values: DB_URL as `host:port/database`
# (no scheme, no credentials), DB_USERNAME and DB_PASSWORD.
_PLATFORM_DB_URL = re.compile(r"^(?P<host>[^:/\s]+):(?P<port>\d+)/(?P<database>[^/\s?]+)$")


def database_url_from_env(env: Mapping[str, str]) -> str:
    """The SQLAlchemy URL of the database.

    1. `MIP_DATABASE_URL` is used as it is (local development, tests, Docker Compose).
    2. Otherwise the three values of the platform (`DB_URL`, `DB_USERNAME`, `DB_PASSWORD`) are put together into a
       PostgreSQL URL. The password is encoded, so any character is fine, and TLS is required (`MIP_DB_SSLMODE`).
    3. Otherwise a SQLite file next to the backend.

    A half-set platform configuration is an error at start-up, not a silent fall back to a local file.
    """
    explicit = env.get("MIP_DATABASE_URL")
    if explicit:
        return explicit
    values = {name: (env.get(name) or "").strip() for name in ("DB_URL", "DB_USERNAME", "DB_PASSWORD")}
    if any(values.values()):
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise ValueError(f"Incomplete database settings: {', '.join(missing)} not set (set all of DB_URL, DB_USERNAME, DB_PASSWORD)")
        parsed = _PLATFORM_DB_URL.match(values["DB_URL"])
        if parsed is None:
            raise ValueError("DB_URL must be host:port/database (the format the platform writes), without a scheme or credentials")
        url = URL.create(
            "postgresql+psycopg", username=values["DB_USERNAME"], password=values["DB_PASSWORD"],
            host=parsed["host"], port=int(parsed["port"]), database=parsed["database"],
            query={"sslmode": env.get("MIP_DB_SSLMODE", "require")},
        )
        return url.render_as_string(hide_password=False)
    return f"sqlite:///{BACKEND_DIR / 'mip.db'}"


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: database_url_from_env(os.environ))
    # `json` (one JSON object per line, for Fluent Bit on the platform) or `text` (readable, for local work).
    log_format: str = field(default_factory=lambda: os.getenv("MIP_LOG_FORMAT", "text").strip().lower())
    log_level: str = field(default_factory=lambda: os.getenv("MIP_LOG_LEVEL", "INFO").strip().upper())
    # A running job (scan, analysis, verification) shows a sign of life every `heartbeat_s` seconds. One that has shown none
    # for `stale_after_s` seconds belongs to a server that has stopped and is marked as interrupted.
    heartbeat_s: float = field(default_factory=lambda: float(os.getenv("MIP_HEARTBEAT_S", "30")))
    stale_after_s: float = field(default_factory=lambda: float(os.getenv("MIP_STALE_AFTER_S", "90")))
    # Switches for a shared deployment. All on by default (local development); the container image turns them off.
    # The demo project is built from the sample repositories bundled in the image (POST /demo, MIP_SEED_DEMO).
    enable_demo: bool = field(default_factory=lambda: _bool("MIP_ENABLE_DEMO", True))
    # A repository given as a directory of the machine the API runs on (not as a git URL).
    allow_local_paths: bool = field(default_factory=lambda: _bool("MIP_ALLOW_LOCAL_PATHS", True))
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
    # Ask the API to re-run a request declined by policy on a fallback model (the `server-side-fallback` beta of the first-party
    # API). false: a plain request, for a gateway or a cloud provider that does not know the beta.
    llm_fallback: bool = field(default_factory=lambda: _bool("MIP_LLM_FALLBACK", True))
    # Hard cap on model calls per analysis run (one call per B feature that has candidates).
    llm_max_calls: int = field(default_factory=lambda: int(os.getenv("MIP_LLM_MAX_CALLS", "200")))
    llm_concurrency: int = field(default_factory=lambda: int(os.getenv("MIP_LLM_CONCURRENCY", "4")))
    # Spend limits in US dollars, 0 = none. When one is reached no further call is made (the heuristic result stays and is flagged);
    # calls already running finish, so the limit can be passed by what they cost. The month is the calendar month (UTC).
    llm_run_budget_usd: float = field(default_factory=lambda: float(os.getenv("MIP_LLM_RUN_BUDGET_USD", "0")))
    llm_month_budget_usd: float = field(default_factory=lambda: float(os.getenv("MIP_LLM_MONTH_BUDGET_USD", "0")))
    # Candidate A-features sent to the model per B feature.
    llm_max_candidates: int = field(default_factory=lambda: int(os.getenv("MIP_LLM_MAX_CANDIDATES", "5")))
    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            o.strip() for o in os.getenv("MIP_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()
        )
    )
    # Load the demo project (sample repositories from ./samples) on startup when the database has no projects.
    seed_demo: bool = field(default_factory=lambda: _bool("MIP_SEED_DEMO", False))
    # Shared secret of the GitHub webhook (X-Hub-Signature-256). Without it the webhook endpoint is disabled.
    github_webhook_secret: str = field(default_factory=lambda: os.getenv("MIP_GITHUB_WEBHOOK_SECRET", ""))
    # Private repositories from a container, which has no git credential manager. A read-only token (a GitHub token, a
    # GitHub App installation token), sent only to `git_token_host` and only to git itself: never in a URL, an argument,
    # a log or the configuration of a clone. Not part of repr(), so it cannot end up in a log through the settings.
    git_token: str = field(default_factory=lambda: os.getenv("MIP_GIT_TOKEN", "").strip(), repr=False)
    git_token_host: str = field(default_factory=lambda: os.getenv("MIP_GIT_TOKEN_HOST", "github.com").strip().lower())
    # Which remote repositories may be registered and cloned: `host` or `host/organisation`, comma separated. Empty: any.
    allowed_repo_hosts: tuple[str, ...] = field(default_factory=lambda: tuple(
        e.strip().lower().strip("/") for e in os.getenv("MIP_ALLOWED_REPO_HOSTS", "").split(",") if e.strip()))
    # Migrate the database to the newest schema when the application starts. false: only check that it is there (the
    # deployment migrates in a step of its own with python -m mip.migrate) and refuse to start if it is not.
    migrate_on_start: bool = field(default_factory=lambda: _bool("MIP_MIGRATE_ON_START", True))
    # The built interface (the `dist` of `npm run build`), served by the API. Empty: not served (development, where vite does).
    static_dir: str = field(default_factory=lambda: os.getenv("MIP_STATIC_DIR", "").strip())
    # The history of changes (audit_event) older than this many days is deleted. 0: kept for ever.
    audit_retention_days: int = field(default_factory=lambda: int(os.getenv("MIP_AUDIT_RETENTION_DAYS", "0")))
    # Port on which the Prometheus metrics are served, apart from the API (see metrics.py). 0: not served.
    metrics_port: int = field(default_factory=lambda: int(os.getenv("MIP_METRICS_PORT", "0")))
    # Who the user is. `none`: whoever says so in the X-User header (development only: anybody can sign as anybody).
    # `alb-oidc`: the load balancer signs the user in (Okta) and sends a signed token; only that is believed. See auth.py.
    auth_mode: str = field(default_factory=lambda: os.getenv("MIP_AUTH_MODE", "none").strip().lower())
    # The load balancer that is trusted to sign tokens (its ARN is in the header of every token it signs).
    # `dev` only: the sentence that confirms that anybody can sign in as anybody (see auth.py). Never set it on a platform.
    auth_dev_confirm: str = field(default_factory=lambda: os.getenv("MIP_AUTH_DEV_CONFIRM", "").strip())
    auth_alb_arn: str = field(default_factory=lambda: os.getenv("MIP_AUTH_ALB_ARN", "").strip())
    # The identity provider that must have issued the token (the Okta URL), checked when set.
    auth_issuer: str = field(default_factory=lambda: os.getenv("MIP_AUTH_ISSUER", "").strip())
    auth_region: str = field(default_factory=lambda: (os.getenv("MIP_AUTH_REGION") or os.getenv("AWS_REGION")
                                                       or os.getenv("AWS_DEFAULT_REGION") or "eu-central-1").strip())
    # The claim that lists the groups of the user, and which groups give which role: {"domain_expert": ["MIP Experts"]}.
    auth_groups_claim: str = field(default_factory=lambda: os.getenv("MIP_AUTH_GROUPS_CLAIM", "groups").strip())
    auth_roles: dict = field(default_factory=lambda: json.loads(os.getenv("MIP_AUTH_ROLES") or "{}"))
    max_file_bytes: int = 512 * 1024

    def __post_init__(self) -> None:
        if self.auth_mode not in ("none", "alb-oidc", "dev"):
            raise ValueError(f"MIP_AUTH_MODE must be none, alb-oidc or dev, not {self.auth_mode!r}")
        if self.auth_mode == "dev" and self.auth_dev_confirm != DEV_SIGN_IN_CONFIRMATION:
            # a switch that lets anybody be anybody must not be turned on by a typo or a copied setting
            raise ValueError("MIP_AUTH_MODE=dev lets anybody sign in as anybody, with any group. For local work only: "
                             f"set MIP_AUTH_DEV_CONFIRM={DEV_SIGN_IN_CONFIRMATION} to confirm it (python scripts/dev.py does)")
        if not re.match(r"^[a-z]{2}(-[a-z]+)+-[0-9]{1,2}$", self.auth_region):  # it becomes part of a host name
            raise ValueError(f"MIP_AUTH_REGION must be an AWS region such as eu-central-1, not {self.auth_region!r}")
        if self.auth_mode == "alb-oidc" and not self.auth_alb_arn:
            # without it a token signed by any load balancer in the world would be believed
            raise ValueError("MIP_AUTH_MODE=alb-oidc needs MIP_AUTH_ALB_ARN, the load balancer whose tokens are trusted")


settings = Settings()
