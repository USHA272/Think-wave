@echo off
cd /d "%~dp0"
echo ======================================================
echo   GHOST PAPER - Unified Production Website Launcher
echo ======================================================
echo Cleaning up any previous instances on ports 8000 and 3000...
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8000,3000 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"

echo Starting Backend Engine (FastAPI + Supabase + Gemini AI)...
start "GHOST PAPER Backend" /min cmd /c "cd /d "%~dp0backend" && ".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8000"

echo Starting Unified Website (Next.js Production Server on Port 3000)...
start "GHOST PAPER Website" /min cmd /c "cd /d "%~dp0frontend" && node node_modules\next\dist\bin\next start -H 0.0.0.0 -p 3000"

echo Waiting for unified website + API proxy to become ready...
powershell -NoProfile -Command "$ready = $false; for ($i=0; $i -lt 30; $i++) { try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:3000/health' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { $ready = $true; break } } catch {}; Start-Sleep -Seconds 1 }; if ($ready) { Write-Host 'Unified Website + Backend READY at http://127.0.0.1:3000/' } else { Write-Host 'Still warming up, opening browser...' }"

start http://127.0.0.1:3000/
echo.
echo GHOST PAPER Website is running at: http://127.0.0.1:3000/
echo Keep the minimized server windows open while using the website.
pause
