@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto install
where py >nul 2>nul
if errorlevel 1 goto python_fallback
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)"
if errorlevel 1 goto failed
py -3 -m venv .venv
if errorlevel 1 goto failed
goto install
:python_fallback
python -c "import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)"
if errorlevel 1 goto failed
python -m venv .venv
if errorlevel 1 goto failed
:install
if not exist ".venv\Scripts\python.exe" goto failed
".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install --require-hashes -r requirements.lock
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install --require-hashes -r requirements-desktop.lock
if errorlevel 1 goto failed
echo Setup complete. Run start_jarvis.cmd to open JARVIS.
exit /b 0
:failed
echo Setup stopped. Python 3.12 or 3.13 and internet are required. Check the error above.
exit /b 1
