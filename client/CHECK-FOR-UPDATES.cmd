@echo off
setlocal
title Start Cube-GPT
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Start-Company.ps1" -CheckUpdates
set "companyExit=%ERRORLEVEL%"
if not "%companyExit%"=="0" (
    echo.
    echo Cube-GPT could not start. Review the message above, then try again.
    pause
)
exit /b %companyExit%
