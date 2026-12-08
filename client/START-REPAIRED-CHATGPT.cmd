@echo off
title Start Cube-GPT Repair
powershell.exe -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Repair-InstalledChatGPT.ps1"
if errorlevel 1 pause
