"""MIP — Migration Intelligence Platform API (FastAPI)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import analysis, dashboard, demo, features, gaps, projects, verification
from .config import settings
from .db import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if settings.seed_demo:
        _seed_if_empty()
    yield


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
    description="Analiza migracji aplikacji B → A: katalog funkcjonalności, mapowanie, luki, rekomendacje, weryfikacja.",
)
app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "http_error", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content={"error": detail})


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"error": {"code": "validation_error", "message": "Invalid request",
                                                            "details": [
        {k: v for k, v in e.items() if k in ("loc", "msg", "type")} for e in exc.errors()]}})


@app.get("/health")
def health():
    return {"status": "ok", "ai_provider": settings.ai_provider}


for r in (projects.router, analysis.router, features.router, gaps.router, verification.router, dashboard.router,
          demo.router):
    app.include_router(r, prefix="/api/v1")
