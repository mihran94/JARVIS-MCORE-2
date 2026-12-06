@echo off
setlocal
cd /d "%~dp0"
call run_jarvis.cmd %* desktop
exit /b %errorlevel%
