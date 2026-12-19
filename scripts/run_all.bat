@echo off
REM One command to set up (first run) and start backend + frontend.  Usage: scripts\run_all.bat
setlocal
cd /d "%~dp0\.."
if not exist .venv (
  echo ^> Creating virtualenv
  python -m venv .venv || goto :error
)
if not exist .venv\.deps_ok (
  echo ^> Installing backend dependencies - first run, a few minutes
  .venv\Scripts\python -m pip install -q --upgrade pip
  .venv\Scripts\python -m pip install -q -r backend\requirements.txt || goto :error
  echo ok> .venv\.deps_ok
)
if not exist .env copy .env.example .env >nul
if not exist backend\data\runtime\ats.db (
  echo ^> Seeding demo data
  .venv\Scripts\python scripts\seed.py || goto :error
)
if not exist frontend\node_modules (
  echo ^> Installing frontend dependencies
  pushd frontend && call npm install && popd
)
echo ^> Starting backend on http://localhost:8000  (API docs: /docs)
start "ATS backend" cmd /k "cd backend && ..\.venv\Scripts\python -m uvicorn app.main:app --port 8000"
echo ^> Starting frontend on http://localhost:5173
cd frontend && call npm run dev
goto :eof
:error
echo Setup failed. See the messages above.
exit /b 1
