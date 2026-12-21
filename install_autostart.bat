@echo off
REM ============================================================
REM MirrorChat autostart manager
REM Creates a shortcut in the current user's Startup folder,
REM so no administrator rights are needed.
REM Usage:
REM   install_autostart.bat install   - register logon autostart
REM   install_autostart.bat uninstall - remove logon autostart
REM   install_autostart.bat status    - show autostart status
REM ============================================================
setlocal
cd /d "%~dp0."

set "RUNNER=%CD%\start_silent.vbs"
set "WORKDIR=%CD%"
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "LNK=%STARTUP%\MirrorChat.lnk"

if "%~1"=="" goto usage
if /i "%~1"=="install" goto install
if /i "%~1"=="uninstall" goto uninstall
if /i "%~1"=="status" goto status

:usage
echo.
echo MirrorChat autostart manager
echo   install   - register logon autostart
echo   uninstall - remove logon autostart
echo   status    - show autostart status
echo.
goto end

:install
if not exist "%RUNNER%" (
    echo [ERROR] Launcher not found: %RUNNER%
    goto end
)
echo Registering logon autostart shortcut...
powershell -NoProfile -Command "$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut($env:LNK); $s.TargetPath='wscript.exe'; $q=[char]34; $s.Arguments=$q+$env:RUNNER+$q; $s.WorkingDirectory=$env:WORKDIR; $s.WindowStyle=7; $s.Description='MirrorChat'; $s.Save()"
if errorlevel 1 (
    echo [ERROR] Register failed.
) else (
    echo [OK] Logon autostart registered: %LNK%
    echo      MirrorChat will start silently after logon.
)
goto end

:uninstall
echo Removing logon autostart shortcut...
if exist "%LNK%" (
    del /f /q "%LNK%"
    echo [OK] Logon autostart removed.
) else (
    echo [INFO] Autostart shortcut not found.
)
goto end

:status
echo.
if exist "%LNK%" (
    echo [STATUS] Autostart is registered: %LNK%
) else (
    echo [STATUS] Autostart is not registered.
)
echo.
goto end

:end
endlocal
