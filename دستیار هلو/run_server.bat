@echo off
setlocal
rem ============================================================
rem  Holoo Assistant on a Windows server (binds 0.0.0.0:5005).
rem  Usage:  run_server.bat            (local AI parser, no token)
rem          set HOLOO_ACCESS_TOKEN=your-secret && run_server.bat
rem  Optional AI (leave unset for the built-in local Persian parser):
rem          set HOLOO_AI_API_KEY=sk-...
rem          set HOLOO_AI_BASE_URL=https://api.openai.com/v1
rem          set HOLOO_AI_MODEL=gpt-4o-mini
rem ============================================================
cd /d "%~dp0"
set APP_HOST=0.0.0.0
set APP_PORT=5005
where py >nul 2>nul
if errorlevel 1 (
  echo Python launcher was not found. Install Python 3.10+ and enable Add Python to PATH.
  pause
  exit /b 1
)
if not exist .venv\Scripts\python.exe (
  echo Creating Python virtual environment...
  py -3 -m venv .venv
  if errorlevel 1 goto failed
)
echo Installing required packages...
.venv\Scripts\python.exe -m pip install -r requirements.txt waitress -q
if errorlevel 1 goto failed
echo.
echo Holoo Assistant (server mode) listening on http://0.0.0.0:5005
echo Open it from another computer: http://SERVER-IP:5005
if defined HOLOO_ACCESS_TOKEN echo First visit append: ?token=YOUR_TOKEN
echo.
.venv\Scripts\python.exe run_app.py
pause
exit /b 0
:failed
echo Setup failed. Make sure Python 3.10+ is installed and internet access is available for pip.
pause
exit /b 1
