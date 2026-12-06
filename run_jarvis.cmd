@echo off
rem JARVIS M-CORE 2.0 | Phase 1 launcher
rem Launch only. Installs nothing, downloads nothing, changes no PC setting.
rem
rem   run_jarvis.cmd doctor
rem   run_jarvis.cmd serve
rem   run_jarvis.cmd submit "check my PC and create a system report"
rem   run_jarvis.cmd --profile lite --provider mock serve

setlocal
cd /d "%~dp0"
set "PYTHONPATH=%~dp0src"

if exist "%~dp0.venv\Scripts\python.exe" goto local_environment

where py >nul 2>nul
if errorlevel 1 goto system_python
py -3 -m jarvis %*
exit /b %errorlevel%

:local_environment
"%~dp0.venv\Scripts\python.exe" -m jarvis %*
exit /b %errorlevel%

:system_python
python -m jarvis %*
exit /b %errorlevel%
