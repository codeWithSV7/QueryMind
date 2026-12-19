@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  where py >nul 2>nul
  if errorlevel 1 (python -m venv .venv) else (py -3 -m venv .venv)
)
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt || goto problem
.venv\Scripts\python.exe start.py || goto problem
exit /b 0
:problem
echo Check that Python 3.11 or 3.12 is installed, then try again.
pause
