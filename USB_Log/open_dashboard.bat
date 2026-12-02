@echo off
setlocal
title Mo Dashboard Kiem Toan USB Monitor v2.0

cd /d "%~dp0"

if exist "USB_Monitor.exe" (
    "USB_Monitor.exe" --open-dashboard
) else if exist "USB_Logs\dashboard.html" (
    start "" "USB_Logs\dashboard.html"
) else (
    echo [!] Chua co du lieu dashboard. Hay chay USB_Monitor.exe truoc!
    pause
)
