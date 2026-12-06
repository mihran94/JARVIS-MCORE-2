@echo off
rem Explicit dependency setup. Installs only when the owner runs this command.
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python scripts\setup_runtime.py
) else (
  py -3 scripts\setup_runtime.py
)
exit /b %errorlevel%
