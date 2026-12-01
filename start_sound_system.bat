@echo off
setlocal EnableExtensions
REM ============================================================
REM  Sound System - one-click launcher
REM  Runs: python serve.py 8765 0.0.0.0  (falls back to python -m http.server)
REM  Always open via HTTP (not file://) so YouTube is not blocked
REM ============================================================
cd /d "%~dp0"
title Sound System - http://localhost:8765
color 0F
set "PORT=8765"

REM ---- find Python ----
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY ( where py >nul 2>nul && set "PY=py -3" )
if not defined PY (
  echo.
  echo  [ERROR] Python not found. Install Python 3 from https://www.python.org/downloads/
  echo          and tick "Add python.exe to PATH" during setup.
  echo.
  pause
  exit /b 1
)

REM ---- download sound effects if missing ----
if not exist "audio\ding.mp3" if not exist "audio\ding.wav" (
  echo  Sound files not found - downloading with setup_audio.py ...
  %PY% setup_audio.py
)

REM ---- LAN IP (adapter that holds the default route = your Wi-Fi/LAN) ----
set "LANIP="
for /f "usebackq delims=" %%i in (`powershell -NoProfile -ExecutionPolicy Bypass -Command "$r = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Sort-Object RouteMetric | Select-Object -First 1; if ($r) { (Get-NetIPAddress -InterfaceIndex $r.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object -First 1).IPAddress }"`) do set "LANIP=%%i"
if not defined LANIP set "LANIP=(not connected to Wi-Fi/LAN)"

cls
echo.
echo  ==========================================================
echo                       SOUND SYSTEM
echo  ==========================================================
echo.
echo   This computer     :  http://localhost:%PORT%
echo   iPhone / iPad     :  http://%LANIP%:%PORT%
echo                        (phone must be on the same Wi-Fi)
echo.
echo   Keep this window open while using Sound System.
echo   Close this window (or press Ctrl+C) to stop the server.
echo.
echo   First run: if Windows Firewall asks, click "Allow access"
echo   so iPhone/iPad on the same Wi-Fi can connect.
echo  ==========================================================
echo.

REM ---- already running? just open the browser ----
netstat -ano | findstr /r /c:":%PORT% .*LISTENING" >nul
if not errorlevel 1 (
  echo  Server is already running on port %PORT% - opening browser.
  start "" "http://localhost:%PORT%/"
  timeout /t 3 >nul
  exit /b 0
)

REM ---- open browser after the server has started ----
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Start-Process 'http://localhost:%PORT%/'"

REM serve.py = static server with Range support (lets the browser jump to a song's start point)
if exist "serve.py" (
  %PY% serve.py %PORT% 0.0.0.0
) else (
  %PY% -m http.server %PORT% --bind 0.0.0.0
)

echo.
echo  Server stopped.
pause
