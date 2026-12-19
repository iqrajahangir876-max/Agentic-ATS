#!/usr/bin/env bash
# One command to set up (first run) and start backend + frontend.  Usage: bash scripts/run_all.sh
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY=python3; command -v python3 >/dev/null || PY=python
if [ ! -d .venv ]; then
  echo "» Creating virtualenv"; $PY -m venv .venv
fi
if [ -f .venv/bin/python ]; then VPY=.venv/bin/python; else VPY=.venv/Scripts/python; fi
if [ ! -f .venv/.deps_ok ]; then
  echo "» Installing backend dependencies (first run, a few minutes)"
  $VPY -m pip install -q --upgrade pip && $VPY -m pip install -q -r backend/requirements.txt && touch .venv/.deps_ok
fi
[ -f .env ] || cp .env.example .env
if [ ! -f backend/data/runtime/ats.db ]; then
  echo "» Seeding demo data"; $VPY scripts/seed.py
fi
if [ ! -d frontend/node_modules ]; then
  echo "» Installing frontend dependencies"; (cd frontend && npm install)
fi
echo "» Starting backend on http://localhost:8000 (API docs: /docs)"
(cd backend && ../$VPY -m uvicorn app.main:app --port 8000) &
BACK=$!
trap "kill $BACK 2>/dev/null" EXIT INT TERM
echo "» Starting frontend on http://localhost:5173"
cd frontend && npm run dev
