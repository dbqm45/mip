#!/usr/bin/env bash
# Run MIP locally with demo data (sample repositories from ./samples) — no repositories or API key needed.
#
#   ./scripts/demo.sh           start (creates the demo project on first run)
#   ./scripts/demo.sh --reset   start with a fresh demo database
#
# Uses its own Python virtualenv (backend/.venv) and its own database (backend/mip-demo.db), so it neither
# changes globally installed packages nor touches your development database (backend/mip.db).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

DEMO_DB="$ROOT/backend/mip-demo.db"
if [[ "${1:-}" == "--reset" ]]; then
  rm -f "$DEMO_DB" "$DEMO_DB-wal" "$DEMO_DB-shm"
fi

PY="${PYTHON:-python3}"
if ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  echo "MIP needs Python 3.11 or newer ($("$PY" --version 2>&1) found). Set PYTHON=/path/to/python3.11." >&2
  exit 1
fi
if [[ ! -x backend/.venv/bin/python ]]; then
  echo "Creating Python virtualenv in backend/.venv"
  "$PY" -m venv backend/.venv
fi
backend/.venv/bin/python -m pip install -q --disable-pip-version-check -r backend/requirements.txt
(cd frontend && npm install --no-audit --no-fund --silent)

# The demo project is created on first start of the API when the database is empty.
(cd backend && MIP_SEED_DEMO=true MIP_DATABASE_URL="sqlite:///$DEMO_DB" .venv/bin/python -m uvicorn mip.main:app --port 8000) &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT

echo "MIP: http://localhost:5173  (API: http://localhost:8000/docs, demo database: backend/mip-demo.db)"
cd frontend && npm run dev
