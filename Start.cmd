@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto problem
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r runtime.txt
if errorlevel 1 goto problem
".venv\Scripts\python.exe" launch.py
if errorlevel 1 goto problem
exit /b 0
:problem
echo Setup failed. Check Python 3.14, network access and ports 8000 through 8003.
pause
exit /b 1
