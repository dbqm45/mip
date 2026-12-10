"""Metrics for the platform's Prometheus (scraped by the OTel collector, see `docs/infra.md`).

They are served on **a port of their own** (`MIP_METRICS_PORT`, 0 = off), never by the API: the API is behind the load
balancer, so a path of it would be visible to every user, while a separate port is reachable only by what the security
group lets in (the collector). Labels have a small, fixed set of values: the route is the template of the path
(`/api/v1/projects/{project_id}`), never the path itself, and nothing taken from a request (an id, a query, a user) is a label.

What the process counts itself (requests, jobs it finished, the model calls it made) restarts with the process, which
Prometheus handles. What lives in the database (jobs that are running now) is read there when scraped, so every server
reports the same.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Any

from prometheus_client import REGISTRY, Counter, Gauge, Histogram, start_http_server
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector

log = logging.getLogger("mip.metrics")

HTTP_REQUESTS = Counter("mip_http_requests_total", "HTTP requests handled by the API.", ["method", "route", "status"])
HTTP_DURATION = Histogram(
    "mip_http_request_duration_seconds", "Time to handle an HTTP request.", ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
JOBS_FINISHED = Counter(
    "mip_jobs_finished_total", "Jobs that ended: kind is analysis, scan or verification; outcome completed, failed, "
    "passed, error or interrupted (the server that ran it stopped).", ["kind", "outcome"])
JOB_DURATION = Histogram(
    "mip_job_duration_seconds", "How long a job ran.", ["kind"],
    buckets=(1, 5, 15, 30, 60, 120, 300, 600, 1200, 1800, 3600))
LLM_CALLS = Counter("mip_llm_calls_total", "Calls to the model made by the analyses.")
LLM_FAILURES = Counter("mip_llm_failures_total", "Calls to the model that did not give a usable answer.")
LLM_TOKENS = Counter("mip_llm_tokens_total", "Tokens used by the model calls (including cached ones).", ["kind"])
LLM_COST = Counter("mip_llm_cost_usd_total", "Estimated cost of the model calls in USD (list prices, see agents/pricing.py).")
LLM_COST_INCOMPLETE = Counter(
    "mip_llm_cost_incomplete_total", "Analyses that used a model without a known price: their cost is understated.")
BUILD_INFO = Gauge("mip_build_info", "The version of the software that is running.", ["version"])
BUILD_INFO.labels(version=os.getenv("MIP_VERSION", "dev")).set(1)

_TOKEN_KINDS = {"input_tokens": "input", "output_tokens": "output",
                "cache_read_input_tokens": "cache_read", "cache_creation_input_tokens": "cache_write"}


def observe_request(method: str, route: str, status: int, seconds: float) -> None:
    HTTP_REQUESTS.labels(method=method, route=route, status=str(status)).inc()
    HTTP_DURATION.labels(method=method, route=route).observe(seconds)


def route_of(scope: dict[str, Any]) -> str:
    """The template of the route that handled the request, or `unmatched`: a bounded set, whatever was asked for.

    The route knows its own path only without the prefix of the router it was included with (`/projects/{project_id}`),
    so the template is the path of the request with the value of every path parameter put back as its name; if that
    does not end like the route's own path (something unforeseen), the route's own path is used: still a template.
    """
    route = scope.get("route")
    own = getattr(route, "path", None)
    if not own:
        return "unmatched"
    template = scope.get("path") or ""
    for name, value in (scope.get("path_params") or {}).items():
        template = template.replace(f"/{value}", f"/{{{name}}}", 1)
    return template if template.endswith(own) else own


def job_finished(kind: str, outcome: str, seconds: float | None = None) -> None:
    JOBS_FINISHED.labels(kind=kind, outcome=outcome.lower()).inc()
    if seconds is not None:
        JOB_DURATION.labels(kind=kind).observe(seconds)


def record_llm(summary: dict[str, Any]) -> None:
    """The totals of one analysis (`semantic_mapping.llm_usage_summary`)."""
    LLM_CALLS.inc(summary.get("calls") or 0)
    LLM_FAILURES.inc(summary.get("failures") or 0)
    for key, kind in _TOKEN_KINDS.items():
        LLM_TOKENS.labels(kind=kind).inc((summary.get("usage") or {}).get(key) or 0)
    LLM_COST.inc(summary.get("cost_usd") or 0)
    if summary.get("cost_complete") is False:
        LLM_COST_INCOMPLETE.inc()


class _ActiveJobs(Collector):
    """Jobs that are queued or running now, counted in the database when Prometheus asks."""

    def describe(self):  # noqa: D102
        # Without it the registry calls collect() when the collector is registered, to learn its names: at import,
        # before the database exists. The names are known without asking anybody.
        return [GaugeMetricFamily("mip_jobs_active", "Jobs that are queued or running now.", labels=["kind", "state"])]

    def collect(self):  # noqa: D102
        family = GaugeMetricFamily("mip_jobs_active", "Jobs that are queued or running now.", labels=["kind", "state"])
        try:
            from sqlalchemy import func, select

            from .db import SessionLocal
            from .models import AnalysisRun, RepositorySnapshot, VerificationRun

            with SessionLocal() as db:
                for kind, model, column in (("analysis", AnalysisRun, AnalysisRun.status),
                                            ("scan", RepositorySnapshot, RepositorySnapshot.status),
                                            ("verification", VerificationRun, VerificationRun.result)):
                    counts = dict(db.execute(select(column, func.count()).where(column.in_(("QUEUED", "RUNNING"))).group_by(column)).all())
                    for state in ("QUEUED", "RUNNING"):
                        family.add_metric([kind, state.lower()], counts.get(state, 0))
        except Exception:  # noqa: BLE001 - a database that is away must not break the scrape of everything else
            log.warning("could not count the active jobs", exc_info=True)
        yield family


REGISTRY.register(_ActiveJobs())

_server: tuple[Any, threading.Thread] | None = None


def start_server(port: int, host: str = "0.0.0.0") -> int | None:  # noqa: S104 - a container port, kept off the load balancer
    """Serve the metrics on their own port. Returns the port in use, or None when switched off (port 0)."""
    global _server
    if port <= 0 or _server is not None:
        return None if port <= 0 else _server[0].server_port
    _server = start_http_server(port, addr=host)
    log.info("metrics are served on port %s", _server[0].server_port)
    return _server[0].server_port


def stop_server() -> None:
    global _server
    if _server is not None:
        _server[0].shutdown()
        _server[0].server_close()
        _server = None
