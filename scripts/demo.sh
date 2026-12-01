#!/usr/bin/env bash
# Run MIP locally with demo data (sample repositories from ./samples) — no repositories or API key needed.
# Usage: ./scripts/demo.sh   then open http://localhost:5173
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m pip install -q -r backend/requirements.txt
(cd frontend && npm install --no-audit --no-fund --silent)

# Demo project is created on first start of the API when the database is empty.
(cd backend && MIP_SEED_DEMO=true python3 -m uvicorn mip.main:app --port 8000) &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT

echo "MIP: http://localhost:5173  (API: http://localhost:8000/docs)"
cd frontend && npm run dev
