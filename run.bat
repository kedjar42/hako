@echo off
REM Double-click to start hako on Windows.
cd /d "%~dp0"

where py >nul 2>nul && (set PY=py) || (set PY=python)
%PY% --version >nul 2>nul || (
  echo Python is not installed. Get it from https://www.python.org/downloads/
  echo and tick "Add Python to PATH" during setup.
  pause
  exit /b 1
)

if exist .venv goto venv_ok
echo Setting up, first run only...
%PY% -m venv .venv || goto fail
.venv\Scripts\pip install -q -r requirements.txt || goto fail
:venv_ok

if not exist .env goto setup

REM Show current settings and offer to change them.
for /f "tokens=1,* delims==" %%a in ('findstr /b "ROUTER_URL= ROUTER_USER=" .env') do set "CUR_%%a=%%b"
echo.
echo Router address : %CUR_ROUTER_URL%
echo Username       : %CUR_ROUTER_USER%
echo.
set "ANSWER="
set /p "ANSWER=Press Enter to start, or type C then Enter to change these settings: "
if /i "%ANSWER%"=="c" goto setup
goto start

:setup
REM Suggest the PC's default gateway, which is normally the router.
set "GW="
for /f "usebackq delims=" %%g in (`powershell -NoProfile -Command "(Get-NetRoute -DestinationPrefix 0.0.0.0/0 -ErrorAction SilentlyContinue | Sort-Object RouteMetric | Select-Object -First 1).NextHop"`) do set "GW=%%g"
if "%GW%"=="" set "GW=192.168.100.1"

echo.
echo --- Router settings (use the same login as the router's own web page) ---
set "R_URL="
set /p "R_URL=Router address [%GW%]: "
if "%R_URL%"=="" set "R_URL=%GW%"
set "R_USER="
set /p "R_USER=Username [root]: "
if "%R_USER%"=="" set "R_USER=root"
set "R_PASS="
set /p "R_PASS=Password: "

REM PowerShell writes .env so special characters in the password are kept as-is.
powershell -NoProfile -Command ^
  "$u = $env:R_URL.Trim(); if ($u -notmatch '^https?://') { $u = 'http://' + $u };" ^
  "$lines = @('ROUTER_URL=' + $u, 'ROUTER_USER=' + $env:R_USER, 'ROUTER_PASS=' + $env:R_PASS, 'HAKO_SSIDS=1,5', 'HAKO_PORT=8080');" ^
  "Set-Content -Path .env -Value $lines -Encoding UTF8" || goto fail
echo Saved. (To change these later, choose C when starting, or edit .env in Notepad.)

:start
echo.
echo Starting hako. Your browser will open http://127.0.0.1:8080 when it is ready
echo (that is hako's own page - it talks to the router for you).
echo Keep this window open while you use it.
set HAKO_OPEN_BROWSER=1
.venv\Scripts\python -m hako.app
echo.
echo hako stopped. If you see an error above, send a screenshot of this window.
pause
exit /b 0

:fail
echo.
echo Something went wrong - send a screenshot of this window.
pause
exit /b 1
