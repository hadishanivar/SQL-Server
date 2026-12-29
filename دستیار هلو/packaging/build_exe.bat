@echo off
setlocal EnableExtensions
rem ============================================================
rem  Holoo Assistant (دستیار هلو) - Windows EXE / installer builder
rem  Run this ON WINDOWS (double-click or from cmd).
rem  Needs: Python 3.10+ on PATH. Optional: Inno Setup 6
rem  (https://jrsoftware.org/isinfo.php) to build the Setup.exe.
rem  Output: dist\HolooAssistant\HolooAssistant.exe  (portable)
rem          installer\Output\HolooAssistant-Setup.exe (if Inno present)
rem ============================================================
cd /d "%~dp0.."
echo [1/4] Folder: %CD%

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

echo [4/4] Running PyInstaller (onedir, windowed)...
pyinstaller --noconfirm installer\holoo_assistant.spec || goto :fail

if not exist "dist\HolooAssistant\HolooAssistant.exe" (
  echo ERROR: exe not produced.
  goto :fail
)
echo.
echo ============================================================
echo  BUILD OK
echo  Portable app : dist\HolooAssistant\HolooAssistant.exe
echo ============================================================

rem --- Inno Setup: build the real installer when ISCC is available ---
rem  Search order: preset %ISCC%, Program Files (x86), Program Files,
rem  per-user install (%LOCALAPPDATA%\Programs\Inno Setup 6), PATH
rem  (where), then the registry Uninstall keys - this also covers
rem  custom install locations.
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC (
  for /f "delims=" %%a in ('where ISCC.exe 2^>nul') do set "ISCC=%%a"
)
if not defined ISCC for /f "tokens=1,2*" %%a in ('reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1" /v InstallLocation 2^>nul') do if /i "%%b"=="REG_SZ" set "ISCC_DIR=%%c"
if not defined ISCC for /f "tokens=1,2*" %%a in ('reg query "HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1" /v InstallLocation 2^>nul') do if /i "%%b"=="REG_SZ" set "ISCC_DIR=%%c"
if not defined ISCC for /f "tokens=1,2*" %%a in ('reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1" /v InstallLocation 2^>nul') do if /i "%%b"=="REG_SZ" set "ISCC_DIR=%%c"
if not defined ISCC for /f "tokens=1,2*" %%a in ('reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 7_is1" /v InstallLocation 2^>nul') do if /i "%%b"=="REG_SZ" set "ISCC_DIR=%%c"
if not defined ISCC for /f "tokens=1,2*" %%a in ('reg query "HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 7_is1" /v InstallLocation 2^>nul') do if /i "%%b"=="REG_SZ" set "ISCC_DIR=%%c"
if not defined ISCC for /f "tokens=1,2*" %%a in ('reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 7_is1" /v InstallLocation 2^>nul') do if /i "%%b"=="REG_SZ" set "ISCC_DIR=%%c"
if not defined ISCC if defined ISCC_DIR if exist "%ISCC_DIR%\ISCC.exe" set "ISCC=%ISCC_DIR%\ISCC.exe"
if defined ISCC (
  echo Found Inno Setup compiler: %ISCC%
  echo Building installer with Inno Setup...
  "%ISCC%" installer\HolooAssistant.iss || goto :fail
  echo.
  echo  Installer    : installer\Output\HolooAssistant-Setup.exe
) else (
  echo.
  echo  NOTE: Inno Setup 6 compiler - ISCC.exe not found anywhere.
  echo  Searched Program Files, per-user Programs folder, PATH, registry.
  echo  Install Inno Setup 6 from https://jrsoftware.org/isinfo.php and
  echo  re-run this script, or just distribute the portable exe above.
)
echo.
pause
exit /b 0

:fail
echo.
echo BUILD FAILED - see errors above.
pause
exit /b 1
