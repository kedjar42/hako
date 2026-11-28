@echo off
REM Double-click to start hako on Windows.
cd /d "%~dp0"

where py >nul 2>nul && (set PY=py) || (set PY=python)
%PY% --version >nul 2>nul || (
  echo Python is not installed. Get it from https://www.python.org/downloads/
  echo and tick "Add Python to PATH" during setup.
  pause & exit /b 1
)

if not exist .venv (
  echo Setting up, first run only...
  %PY% -m venv .venv || (pause & exit /b 1)
  .venv\Scripts\pip install -q -r requirements.txt || (pause & exit /b 1)
)

if not exist .env (
  copy .env.example .env >nul
  set /p RP=Router admin password: 
  call set "RP=%%RP%%"
  powershell -NoProfile -Command "(Get-Content .env) -replace '^ROUTER_PASS=.*', ('ROUTER_PASS=' + $env:RP) | Set-Content .env"
)

start "" http://127.0.0.1:8080
.venv\Scripts\python -m hako.app
pause
