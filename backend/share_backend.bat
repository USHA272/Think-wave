@echo off
cd /d "%~dp0"
echo ============================================================
echo   GHOST PAPER - Starting Backend + Public Shareable Link
echo ============================================================
start "GHOST PAPER Backend Server" /min cmd /c "".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8000"
echo Waiting for backend server to warm up...
timeout /t 5 /nobreak >nul
echo.
echo Generating your public HTTPS shareable link below...
echo Copy the https://....trycloudflare.com link and share it with teammates!
echo Keep this window open while teammates are testing.
echo.
"tools\cloudflared.exe" tunnel --url http://127.0.0.1:8000
pause
