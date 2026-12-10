"""MIP — Migration Intelligence Platform API (FastAPI)."""

from __future__ import annotations

import logging
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from .api import ai as ai_api, analysis, audit as audit_api, capabilities, changes, dashboard, declared, demo, exit_plan, features, gaps, inventory, me, projects, questions, readiness, reference, requirements, variants, verification
from .config import settings
from .db import init_db, session_scope
from .logging_config import configure_logging, log_context
from . import auth, frontend, metrics
from .services import audit, jobs, liveness

configure_logging(settings.log_format, settings.log_level)
request_log = logging.getLogger("mip.request")
audit_log = logging.getLogger("mip.audit")  # who changed what: one line per request that changes something
_CHANGING = {"POST", "PUT", "PATCH", "DELETE"}
_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auth_mode == "dev":
        logging.getLogger("mip.auth").warning("MIP_AUTH_MODE=dev: anybody can sign in as anybody, with any group. For local work only.")
    init_db()
    audit.purge()  # the old history, at start; then now and then, after a write
    with session_scope() as db:
        liveness.recover_interrupted(db)  # jobs left by a server that stopped
    liveness.heartbeat.start()
    metrics.start_server(settings.metrics_port)
    if settings.seed_demo and settings.enable_demo:
        _seed_if_empty()
    try:
        yield
    finally:
        metrics.stop_server()
        liveness.heartbeat.stop()
        jobs.shutdown()
        with session_scope() as db:
            liveness.interrupt_own(db)  # say so now, instead of leaving it to the others to notice after a timeout


def _seed_if_empty() -> None:
    """MIP_SEED_DEMO=true: load the demo project on first start (empty database)."""
    from sqlalchemy import func, select

    from . import seed
    from .db import SessionLocal
    from .models import Project
    from .services import jobs

    with SessionLocal() as db:
        if (db.scalar(select(func.count(Project.id))) or 0) == 0:
            jobs.submit(seed.seed_demo)


app = FastAPI(
    lifespan=lifespan,
    title="MIP — Migration Intelligence Platform",
    version="0.1.0",
    description="Migration analysis of application B → A: feature catalog, mapping, gaps, recommendations, verification.",
)
app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["*"], allow_headers=["*"])


def _check_sign_in(request: Request) -> JSONResponse | None:
    """With the sign-in switched on, an address of the API needs a valid token of the load balancer; the identity is kept
    for the endpoints and for the log. Returns the answer to give when there is none, else None."""
    if not auth.requires_sign_in(request.url.path):
        return None
    try:
        identity = auth.identity_of(request.headers)
    except auth.AuthError as exc:
        return JSONResponse(status_code=401, content={"error": {"code": "unauthenticated", "message": str(exc), "details": None}})
    request.state.identity = identity
    if request.method in _CHANGING and auth.read_only(identity):
        return JSONResponse(status_code=403, content={"error": {
            "code": "read_only", "message": "You can read here, not change anything: your role is viewer", "details": None}})
    return None


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """One log line per request, with an id that is also sent back (X-Request-ID) and carried by every line written while
    the request is handled. The query string and the headers are never logged: they may hold a token."""
    incoming = request.headers.get("x-request-id", "")
    request_id = incoming if _REQUEST_ID.match(incoming) else uuid.uuid4().hex
    started = time.perf_counter()
    path = request.url.path
    with log_context(request_id=request_id):
        refused = _check_sign_in(request)
        if refused is not None:
            # refused before routing: a label of its own, so that it is not mixed with the 404 of an address that does not exist
            metrics.observe_request(request.method, "unauthenticated", 401, time.perf_counter() - started)
            request_log.info("%s %s 401 not signed in", request.method, path,
                             extra={"method": request.method, "path": path, "status": 401})
            refused.headers["X-Request-ID"] = request_id
            return refused
        try:
            response = await call_next(request)
        except Exception:
            metrics.observe_request(request.method, metrics.route_of(request.scope), 500, time.perf_counter() - started)
            request_log.exception("%s %s failed", request.method, path, extra={"method": request.method, "path": path})
            raise
        metrics.observe_request(request.method, metrics.route_of(request.scope), response.status_code, time.perf_counter() - started)
        ms = round((time.perf_counter() - started) * 1000, 1)
        # the load balancer asks /health every few seconds, a page loads dozens of files: not worth a line each
        request_log.log(logging.DEBUG if path == "/health" or path.startswith("/assets/") else logging.INFO, "%s %s %s %sms", request.method, path,
                        response.status_code, ms,
                        extra={"method": request.method, "path": path, "status": response.status_code, "duration_ms": ms,
                               **({"user": identity.name} if (identity := getattr(request.state, "identity", None)) else {})})
        if request.method in _CHANGING and path.startswith("/api/") and path not in auth.OPEN_PATHS:
            identity = getattr(request.state, "identity", None)
            # signed in: the name from the token of the load balancer; in development only a claim of the X-User header
            who = identity.name if identity else (request.headers.get("x-user") or "anonymous").strip()[:200]
            route = metrics.route_of(request.scope)
            summary = getattr(request.state, "audit_summary", None)
            audit_log.info("%s %s %s by %s", request.method, route, response.status_code, who,
                           extra={"method": request.method, "route": route, "status": response.status_code,
                                  "user": who, "signed_in": identity is not None})
            await run_in_threadpool(audit.record, user=who, signed_in=identity is not None, method=request.method, route=route,
                                    path=path, status=response.status_code, request_id=request_id, summary=summary)
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "http_error", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content={"error": detail})


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"error": {"code": "validation_error", "message": "Invalid request",
                                                            "details": [
        {k: v for k, v in e.items() if k in ("loc", "msg", "type")} for e in exc.errors()]}})


@app.api_route("/health", methods=["GET", "HEAD"])  # HEAD too: monitors use it
def health():
    return {"status": "ok", "ai_provider": settings.ai_provider}


for r in (ai_api.router, capabilities.router, projects.router, analysis.router, features.router, changes.router, reference.router, requirements.router, questions.router, exit_plan.router, inventory.router, variants.router, declared.router, readiness.router, gaps.router, verification.router,
          dashboard.router, demo.router, me.router, audit_api.router):
    app.include_router(r, prefix="/api/v1")

if settings.static_dir:  # last: it answers every address that nothing above did
    frontend.mount(app, settings.static_dir)
