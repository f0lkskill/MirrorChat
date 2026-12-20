@echo off
REM 启动微信 Hook 程序（需要 32 位 Python 环境）。
"%~dp0.venv32\Scripts\python.exe" "%~dp0hook.py"
pause
