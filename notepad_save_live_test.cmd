@echo off
rem JARVIS M-CORE 2.0 | verified Notepad save live test
rem
rem Installs nothing. Downloads nothing. Changes no PC setting.
rem Uses its own data root, so the owner's real JARVIS installation is not touched.
rem The owner approves each step by typing "approve" at the prompt.
rem
rem   notepad_save_live_test.cmd
rem   notepad_save_live_test.cmd --root D:\jarvis-notepad-live-test
rem
rem Set JARVIS_PY to the absolute path of the Python 3.12+ interpreter that already
rem has this checkout's dependencies, when "py -3" would select a different one.

setlocal
cd /d "%~dp0"
set "PYTHONPATH=%~dp0src"

if defined JARVIS_PY (
  echo Using JARVIS_PY=%JARVIS_PY%
  "%JARVIS_PY%" scripts\notepad_save_live_test.py %*
  exit /b %errorlevel%
)

where py >nul 2>nul
if errorlevel 1 (
  python scripts\notepad_save_live_test.py %*
) else (
  py -3 scripts\notepad_save_live_test.py %*
)
exit /b %errorlevel%
