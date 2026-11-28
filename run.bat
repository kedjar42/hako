@echo off
REM Double-click to start hako on Windows.
cd /d "%~dp0"

if exist .venv\Scripts\python.exe goto venv_ok
where py >nul 2>nul && (set PY=py) || (set PY=python)
%PY% --version >nul 2>nul || goto no_python
echo Setting up, first run only...
%PY% -m venv .venv || goto fail
:venv_ok

REM Install packages if they are missing (also repairs a half-finished setup).
.venv\Scripts\python -c "import flask, requests" >nul 2>nul && goto deps_ok
echo Installing packages (needs internet)...
.venv\Scripts\python -m pip install -r requirements.txt || goto fail
:deps_ok

.venv\Scripts\python -m hako.launcher
echo.
echo hako stopped. If you see an error above, send a screenshot of this window.
pause
exit /b 0

:no_python
echo Python is not installed. Get it from https://www.python.org/downloads/
echo and tick "Add Python to PATH" during setup.
pause
exit /b 1

:fail
echo.
echo Setup failed - send a screenshot of this window.
echo If it keeps failing, delete the .venv folder and run this again.
pause
exit /b 1
