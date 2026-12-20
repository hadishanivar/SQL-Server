@echo off
setlocal
cd /d "%~dp0"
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
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo Opening SQL Server Database Explorer at http://127.0.0.1:5000
start "" http://127.0.0.1:5000
.venv\Scripts\python.exe app.py
pause
exit /b 0
:failed
echo Setup failed. Make sure Python 3.10+ is installed and internet access is available for pip.
pause
exit /b 1
