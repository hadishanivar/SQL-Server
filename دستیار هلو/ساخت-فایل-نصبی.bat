@echo off
rem ============================================================
rem  Holoo Assistant - installer builder shortcut
rem  Double-click this file and the full build runs from
rem  packaging\build_exe.bat:
rem    - portable exe : dist\HolooAssistant\HolooAssistant.exe
rem    - Setup.exe    : installer\Output\HolooAssistant-Setup.exe
rem      (when Inno Setup 6 is installed)
rem ============================================================
cd /d "%~dp0"
call packaging\build_exe.bat
