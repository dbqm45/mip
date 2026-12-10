"""Verification Engine (MVP).

Executes a test command against a read-only checkout of a target repository and stores the real
result. The status FUNCTIONALLY_VERIFIED is derived exclusively from these results.

Security: execution is disabled unless MIP_ALLOW_LOCAL_VERIFICATION=true. The command runs without
a shell, with a timeout and a minimal environment (no credentials). Production deployments should
replace `_execute` with an isolated container runner (CPU/RAM/time/network limits).
"""

from __future__ import annotations

import os
import shlex
import subprocess
import time

from ..config import settings
from ..db import SessionLocal
from ..enums import VerificationResult
from .. import metrics
from ..logging_config import with_log_context
from ..models import Feature, Repository, VerificationRun, utcnow
from . import scanner, status

MAX_OUTPUT = 20000


def _execute(cmd: str, cwd: str) -> tuple[int, str]:
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": cwd, "LANG": "C.UTF-8", "CI": "true"}
    proc = subprocess.run(shlex.split(cmd), cwd=cwd, capture_output=True, text=True,
                          timeout=settings.verification_timeout_s, env=env)
    out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    return proc.returncode, out[-MAX_OUTPUT:]


@with_log_context("verification_id")
def run_verification(run_id: str, force: bool = False) -> None:
    """Run a queued verification. `force` is used only by the demo seed for the bundled sample repositories."""
    with SessionLocal() as db:
        run = db.get(VerificationRun, run_id)
        if run is None or run.result in (VerificationResult.PASSED, VerificationResult.FAILED, VerificationResult.ERROR):
            return  # finished, or interrupted while it waited
        run.result = VerificationResult.RUNNING
        run.started_at = utcnow()
        db.commit()
        started = time.perf_counter()
        try:
            if not (force or settings.allow_local_verification):
                run.result = VerificationResult.ERROR
                run.output = ("Test execution is disabled. Set MIP_ALLOW_LOCAL_VERIFICATION=true "
                              "(development environments only) or connect an isolated runner.")
            else:
                repo = db.get(Repository, run.repository_id)
                path, sha, _ = scanner.checkout(repo.id, repo.provider_url, repo.default_branch)
                run.commit_sha = sha
                code, out = _execute(run.command or "", str(path))
                run.exit_code = code
                run.output = out
                run.result = VerificationResult.PASSED if code == 0 else VerificationResult.FAILED
        except subprocess.TimeoutExpired:
            run.result = VerificationResult.ERROR
            run.output = f"Timeout po {settings.verification_timeout_s}s"
        except Exception as exc:  # noqa: BLE001
            run.result = VerificationResult.ERROR
            run.output = f"{type(exc).__name__}: {exc}"
        run.finished_at = utcnow()
        db.commit()
        metrics.job_finished("verification", str(run.result), time.perf_counter() - started)
        feature = db.get(Feature, run.feature_id)
        status.recompute_project(db, feature.application.project_id)
        db.commit()
