@echo off
setlocal
cd /d "%~dp0" || exit /b 4
if not exist ".venv\Scripts\python.exe" (
  echo First start: run setup_desktop.cmd, then open Start JARVIS Native.cmd.
  pause
  exit /b 2
)
call run_jarvis.cmd %* desktop --native-preview
exit /b %errorlevel%
