@echo off
cd /d "%~dp0"
echo ============================================
echo   GHOST PAPER - Starting Ready-Made Backend
echo ============================================
if not exist "ghost_paper_dev.db" (
    echo Initializing database for the first time...
    ".venv\Scripts\python.exe" -m app.seed --with-sample-questions
)
echo Starting server on http://127.0.0.1:8000 ...
echo Keep this window open while using the backend.
start "" cmd /c "timeout /t 5 /nobreak >nul && start http://127.0.0.1:8000/"
".venv\Scripts\python.exe" -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
pause
