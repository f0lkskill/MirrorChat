@echo off
REM MirrorChat quick start.
REM Starts PostgreSQL, Hook, workflow and the web management server.
setlocal
cd /d "%~dp0."
set "PYTHONPATH=%CD%\src"

REM Check virtual environments.
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv not found. Run: python -m venv .venv
    pause
    exit /b 1
)
if not exist ".venv32\Scripts\python.exe" (
    echo [WARN] .venv32 not found, Hook will not start.
)

REM Start PostgreSQL when it is not running.
set "PGCTL=%LOCALAPPDATA%\PostgreSQL\pgsql\bin\pg_ctl.exe"
set "PGDATA=%LOCALAPPDATA%\PostgreSQL\data"
"%PGCTL%" -D "%PGDATA%" status >nul 2>&1
if errorlevel 1 (
    echo Starting PostgreSQL...
    "%PGCTL%" -D "%PGDATA%" -l "%LOCALAPPDATA%\PostgreSQL\postgres.log" start
    timeout /t 2 /nobreak >nul
) else (
    echo PostgreSQL is running.
)

REM Start Hook.
start "MirrorChat Hook" cmd /k ".venv32\Scripts\python.exe src\hook.py"
timeout /t 2 /nobreak >nul

REM Start workflow and web management server in one process.
start "MirrorChat" cmd /k ".venv\Scripts\python.exe -m app"

REM Open the management page.
timeout /t 4 /nobreak >nul
start "" "http://127.0.0.1:8080"

endlocal
