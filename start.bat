@echo off
REM ============================================================
REM MirrorChat start script (silent).
REM Boot order: PostgreSQL -> Hook(49152) -> Workflow + Web(8080).
REM This script relaunches itself hidden through wscript so no
REM console window stays visible. Child output goes to log\*.log.
REM ============================================================

REM First pass: relaunch hidden through wscript.
if /i not "%~1"=="--run" (
    wscript //nologo "%~dp0start_silent.vbs" >nul 2>&1
    exit /b 0
)

setlocal
cd /d "%~dp0."
set "PYTHONPATH=%CD%\src"

set "PYW=%CD%\.venv\Scripts\python.exe"
set "PY32=%CD%\.venv32\Scripts\python.exe"

if not exist "log" mkdir "log"

REM --- Read web port from .env (default 8080) ---
set "WEB_PORT=8080"
if exist ".env" (
    for /f "usebackq tokens=1,* delims==" %%A in (".env") do (
        if /i "%%A"=="MC_WEB_PORT" set "WEB_PORT=%%B"
    )
)

if not exist "%PYW%" (
    echo [ERROR] .venv not found. Run: python -m venv .venv>> "log\start.log" 2>&1
    exit /b 1
)

REM --- Start PostgreSQL when it is not running ---
set "PGCTL=%LOCALAPPDATA%\PostgreSQL\pgsql\bin\pg_ctl.exe"
set "PGDATA=%LOCALAPPDATA%\PostgreSQL\data"
if exist "%PGCTL%" (
    "%PGCTL%" -D "%PGDATA%" status >nul 2>&1
    if errorlevel 1 (
        "%PGCTL%" -D "%PGDATA%" -l "%LOCALAPPDATA%\PostgreSQL\postgres.log" start >nul 2>&1
        timeout /t 2 /nobreak >nul
    )
)

REM --- Wait for WeChat client to start at logon (up to 180 seconds) ---
REM Use PowerShell sleep because timeout.exe does not work in hidden consoles.
echo [%time%] waiting for WeChat client>> "log\start.log" 2>&1
powershell -NoProfile -Command "$deadline=(Get-Date).AddSeconds(180); while (-not (Get-Process Weixin -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 2 }" >> "log\start.log" 2>&1
echo [%time%] WeChat wait done>> "log\start.log" 2>&1

REM --- Start Hook when 49152 is not listening ---
netstat -ano -p TCP 2>nul | findstr /R /C:":49152 .*LISTENING" >nul
if errorlevel 1 (
    if exist "%PY32%" (
        start "" /b "%PY32%" "src\hook.py" >> "log\hook.log" 2>&1
        timeout /t 2 /nobreak >nul
    ) else (
        echo [WARN] .venv32 not found, skip Hook.>> "log\start.log" 2>&1
    )
)

REM --- Start workflow + web server when neither 49153 nor WEB_PORT is listening ---
netstat -ano -p TCP 2>nul | findstr /R /C:":49153 .*LISTENING" >nul
if errorlevel 1 (
    netstat -ano -p TCP 2>nul | findstr /R /C:":%WEB_PORT% .*LISTENING" >nul
)
if errorlevel 1 (
    start "" /b "%PYW%" -X utf8 -m app >> "log\app.log" 2>&1
    timeout /t 4 /nobreak >nul
    start "" "http://127.0.0.1:%WEB_PORT%"
)

endlocal
exit /b 0
