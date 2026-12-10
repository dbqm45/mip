#!/usr/bin/env python3
"""Run MIP locally with demo data (sample repositories from ./samples) - works on Windows, macOS and Linux.

    python run.py            start (creates the demo project on first run)
    python run.py --reset    start with a fresh demo database

Uses backend/.venv and its own database (backend/mip-demo.db). Press Ctrl+C to stop both servers.
"""
import argparse
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
DEMO_DB = BACKEND / "mip-demo.db"
VENV = BACKEND / ".venv"
VENV_PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(cmd, **kw):
    subprocess.run(cmd, check=True, **kw)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reset", action="store_true", help="recreate the demo database")
    args = ap.parse_args()

    if sys.version_info < (3, 11):
        sys.exit(f"MIP needs Python 3.11 or newer (running {sys.version.split()[0]}).")
    npm = shutil.which("npm")
    if not npm:
        sys.exit("npm not found - install Node.js to run the frontend.")

    if args.reset:
        for f in BACKEND.glob("mip-demo.db*"):
            f.unlink()

    if not VENV_PY.exists():
        print("Creating Python virtualenv in backend/.venv")
        venv.create(VENV, with_pip=True)
    run([str(VENV_PY), "-m", "pip", "install", "-q", "--disable-pip-version-check",
         "-r", str(BACKEND / "requirements.txt")])
    run([npm, "install", "--no-audit", "--no-fund", "--silent"], cwd=FRONTEND)

    # The demo project is created on first start of the API when the database is empty.
    api_env = {**os.environ,
               "MIP_SEED_DEMO": "true",
               "MIP_ALLOW_LOCAL_VERIFICATION": "true",  # demo only: lets "run tests" execute on this machine
               "MIP_DATABASE_URL": f"sqlite:///{DEMO_DB.as_posix()}"}
    # 127.0.0.1 explicitly: "localhost" may resolve to IPv6 while the API listens on IPv4.
    web_env = {**os.environ, "MIP_API_URL": "http://127.0.0.1:8000"}

    api = subprocess.Popen([str(VENV_PY), "-m", "uvicorn", "mip.main:app", "--host", "127.0.0.1", "--port", "8000"],
                           cwd=BACKEND, env=api_env)
    try:
        print("MIP: http://localhost:5173  (API: http://localhost:8000/docs, demo database: backend/mip-demo.db)")
        return subprocess.run([npm, "run", "dev"], cwd=FRONTEND, env=web_env).returncode
    except KeyboardInterrupt:
        return 0
    finally:
        api.terminate()
        try:
            api.wait(timeout=5)
        except subprocess.TimeoutExpired:
            api.kill()


if __name__ == "__main__":
    sys.exit(main())
