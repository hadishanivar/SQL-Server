@echo off
setlocal EnableExtensions
rem ============================================================
rem  Holoo Live SQL Monitor - Windows EXE / installer builder
rem  Run this ON WINDOWS (double-click or from cmd).
rem  Needs: Python 3.10+ on PATH. Optional: Inno Setup 6
rem  (https://jrsoftware.org/isinfo.php) to build the Setup.exe.
rem ============================================================
cd /d "%~dp0.."
echo [1/4] Repository: %CD%

where python >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python not found on PATH. Install Python 3.10+ from python.org first.
  pause
  exit /b 1
)

if not exist ".build-venv" (
  echo [2/4] Creating build venv...
  python -m venv .build-venv || goto :fail
) else (
  echo [2/4] Build venv already exists.
)
call ".build-venv\Scripts\activate.bat" || goto :fail

echo [3/4] Installing build dependencies...
python -m pip install --upgrade pip --quiet || goto :fail
pip install --quiet -r requirements.txt waitress pyinstaller || goto :fail

echo       Building icon (if script present, otherwise committed .ico is used)...
if exist "scripts\make_icon.py" (
  pip install --quiet pillow 2>nul
  python scripts\make_icon.py 2>nul
)

echo [4/4] Running PyInstaller (onedir, windowed)...
pyinstaller --noconfirm installer\holoo_monitor.spec || goto :fail

if not exist "dist\HolooLiveSQLMonitor\HolooLiveSQLMonitor.exe" (
  echo ERROR: exe not produced.
  goto :fail
)
echo.
echo ============================================================
echo  BUILD OK
echo  Portable app : dist\HolooLiveSQLMonitor\HolooLiveSQLMonitor.exe
echo ============================================================

rem --- Inno Setup: build the real installer when ISCC is available ---
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if defined ISCC (
  echo Building installer with Inno Setup...
  "%ISCC%" installer\HolooLiveSQLMonitor.iss || goto :fail
  echo.
  echo  Installer    : installer\Output\HolooLiveSQLMonitor-Setup.exe
) else (
  echo.
  echo  NOTE: Inno Setup 6 not found - skipped Setup.exe.
  echo  Install it from https://jrsoftware.org/isinfo.php and re-run
  echo  this script, or just distribute the portable exe above.
)
echo.
pause
exit /b 0

:fail
echo.
echo BUILD FAILED - see errors above.
pause
exit /b 1
