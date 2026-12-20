@echo off
REM Start the WeChat Hook program (requires 32-bit Python).
cd /d "%~dp0."
".venv32\Scripts\python.exe" "src\hook.py"
pause
