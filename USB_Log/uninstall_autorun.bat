@echo off
setlocal
title Go Cai Dat Tu Dong Chay Cho USB Monitor

REM Kiem tra quyen Administrator va tu dong xin quyen UAC
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [!] Dang yeu cau quyen Administrator...
    powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Start-Process '%~f0' -Verb RunAs"
    exit /b
)

cd /d "%~dp0"

set "PS_SCRIPT=%~dp0scripts\uninstall_autorun_pc.ps1"
if not exist "%PS_SCRIPT%" set "PS_SCRIPT=%~dp0uninstall_autorun_pc.ps1"

if not exist "%PS_SCRIPT%" (
    echo [X] Khong tim thay uninstall_autorun_pc.ps1!
    pause
    exit /b 1
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%PS_SCRIPT%" -NoPause

echo.
pause
