#!/usr/bin/env python3
"""The whole of MIP on this machine with one command: `python scripts/dev.py`.

It makes the Python environment of the backend (backend/.venv) and installs the interface (npm) when they are missing or
out of date, then starts the API (http://localhost:8000, with the demo project made from ./samples on the first start) and the
interface (http://localhost:5173). Ctrl+C stops both. Works on Windows, macOS and Linux; needs Python 3.11+ and Node 20+.

Options:
  --reset      start with a fresh database (backend/mip-dev.db)
  --no-demo    do not make the demo project
  --no-auth    no sign-in at all (a name field, nothing is restricted). By default the *local sign-in* is on: you choose a name
               and groups in the sidebar, and the roles (a domain expert may approve requirements) follow from the groups, as
               they would from the company sign-in on the platform. It is for this machine only: anybody can be anybody.
  --open       open the interface in the browser
  --api-port N, --ui-port N   other ports than 8000 and 5173 (when those are taken, for example by a copy that is running)
"""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import venv
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV = BACKEND / ".venv"
DB = BACKEND / "mip-dev.db"
API_PORT, UI_PORT = 8000, 5173
# must be the same sentence as in backend/mip/config.py (a test checks it)
DEV_SIGN_IN_CONFIRMATION = "anybody-can-sign-in-as-anybody"
MIN_PYTHON = (3, 11)


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def api_environment(*, demo: bool = True, auth: bool = True, base: dict[str, str] | None = None) -> dict[str, str]:
    """The environment of the API. Whatever the caller already set for MIP_ stays (so a key for the AI can be given)."""
    env = dict(os.environ if base is None else base)
    defaults = {
        "MIP_DATABASE_URL": f"sqlite:///{DB.as_posix()}",
        "MIP_SEED_DEMO": "true" if demo else "false",
        "MIP_LOG_FORMAT": "text",
    }
    if auth:
        defaults.update({
            "MIP_AUTH_MODE": "dev",
            "MIP_AUTH_DEV_CONFIRM": DEV_SIGN_IN_CONFIRMATION,
            "MIP_AUTH_ROLES": '{"domain_expert": ["MIP Experts"]}',
        })
    for key, value in defaults.items():
        env.setdefault(key, value)
    return env


def _run(cmd: list[str], cwd: Path) -> None:
    subprocess.run(cmd, cwd=cwd, check=True)


def prepare(npm: str) -> None:
    """Make what is missing: the virtual environment, its packages, the packages of the interface."""
    if sys.version_info < MIN_PYTHON:
        sys.exit(f"MIP needs Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer, this is {sys.version.split()[0]}")
    fresh = not venv_python().exists()
    if fresh:
        print("Creating the Python environment in backend/.venv ...")
        venv.EnvBuilder(with_pip=True).create(VENV)
    marker = VENV / ".mip-installed"
    requirements = [BACKEND / "requirements.txt"]
    if fresh or not marker.exists() or any(r.stat().st_mtime > marker.stat().st_mtime for r in requirements):
        print("Installing the packages of the backend ...")
        _run([str(venv_python()), "-m", "pip", "install", "-q", "--disable-pip-version-check",
              *[arg for r in requirements for arg in ("-r", str(r))]], BACKEND)
        marker.write_text("ok\n", encoding="utf-8")
    modules = FRONTEND / "node_modules"
    stamp = modules / ".package-lock.json"
    if not modules.exists() or not stamp.exists() or (FRONTEND / "package-lock.json").stat().st_mtime > stamp.stat().st_mtime:
        print("Installing the packages of the interface ...")
        _run([npm, "install", "--no-audit", "--no-fund", "--silent"], FRONTEND)


def port_taken(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def stop(proc: subprocess.Popen) -> None:
    """Stop a process and what it started (npm starts node, which a plain terminate would leave running)."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False)
    else:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run MIP (API and interface) on this machine.")
    ap.add_argument("--reset", action="store_true", help="start with a fresh database")
    ap.add_argument("--no-demo", action="store_true", help="do not make the demo project")
    ap.add_argument("--no-auth", action="store_true", help="no sign-in (a name field, nothing restricted)")
    ap.add_argument("--open", action="store_true", help="open the interface in the browser")
    ap.add_argument("--api-port", type=int, default=API_PORT)
    ap.add_argument("--ui-port", type=int, default=UI_PORT)
    args, vite_args = ap.parse_known_args(argv)  # what is not ours goes to vite (for example --bypass-lock)
    for name, port in (("API", args.api_port), ("interface", args.ui_port)):
        if port_taken(port):
            sys.exit(f"Port {port} ({name}) is already in use, probably by a copy of MIP that is running. "
                     f"Stop it, or choose other ports with --api-port and --ui-port.")

    npm = shutil.which("npm")
    if npm is None:
        sys.exit("npm was not found: install Node.js 20 or newer (https://nodejs.org)")
    prepare(npm)
    if args.reset:
        for suffix in ("", "-wal", "-shm"):
            Path(str(DB) + suffix).unlink(missing_ok=True)

    posix = os.name != "nt"
    api = subprocess.Popen(
        [str(venv_python()), "-m", "uvicorn", "mip.main:app", "--host", "127.0.0.1", "--port", str(args.api_port)],
        cwd=BACKEND, env=api_environment(demo=not args.no_demo, auth=not args.no_auth), start_new_session=posix)
    ui = subprocess.Popen([npm, "run", "dev", "--", "--host", "127.0.0.1", "--port", str(args.ui_port), "--strictPort", *vite_args],
                          cwd=FRONTEND, env={**os.environ, "MIP_API_URL": f"http://localhost:{args.api_port}"}, start_new_session=posix)
    print(f"\nMIP:  http://localhost:{args.ui_port}   (API: http://localhost:{args.api_port}/docs, database: {DB.relative_to(ROOT)})")
    print("Ctrl+C stops both." + ("" if args.no_auth else " Sign in as anybody in the sidebar; tick \"MIP Experts\" to be a domain expert."))
    if args.open:
        webbrowser.open(f"http://localhost:{args.ui_port}")
    try:
        while api.poll() is None and ui.poll() is None:
            time.sleep(0.5)
        failed = api if api.poll() is not None else ui
        print(f"\n{'The API' if failed is api else 'The interface'} stopped (exit code {failed.returncode}).", file=sys.stderr)
        return failed.returncode or 1
    except KeyboardInterrupt:
        return 0
    finally:
        stop(ui)
        stop(api)


if __name__ == "__main__":
    sys.exit(main())