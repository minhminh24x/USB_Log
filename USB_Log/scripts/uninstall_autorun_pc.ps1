# ==============================================================================
# SCRIPT GO CAI DAT TU DONG CHAY USB MONITOR (UNINSTALL v2.0)
# ==============================================================================

param(
    [switch]$NoPause
)

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    $extra = if ($NoPause) { " -NoPause" } else { "" }
    Start-Process powershell.exe -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`"$extra" -Verb RunAs
    exit
}

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "     GO CAI DAT TU DONG KICH HOAT GHI LOG USB             " -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Cyan

$TaskName = "AutoLaunch_USB_Logger"

# 1. Thu gui lenh dung an toan (--stop) de flush log & luu Plug-out truoc khi force-kill
Write-Host "[*] Dang dung an toan cac tien trinh USB_Monitor dang chay..." -ForegroundColor Cyan
$scriptDir = Split-Path -Parent $PSCommandPath
$parentDir = Split-Path -Parent $scriptDir
$exePath = @(
    (Join-Path $scriptDir "USB_Monitor.exe"),
    (Join-Path $parentDir "USB_Monitor.exe"),
    (Join-Path (Join-Path $parentDir "USB_Log") "USB_Monitor.exe")
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($exePath) {
    try {
        Start-Process -FilePath $exePath -ArgumentList "--stop" -WindowStyle Hidden -Wait -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 800
    } catch {}
}

$stopped = 0
Get-Process -Name "USB_Monitor" -ErrorAction SilentlyContinue | ForEach-Object {
    try {
        Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
        $stopped++
    } catch {}
}

if ($stopped -gt 0) {
    Write-Host "[+] Da dung $stopped tien trinh USB_Monitor con lai." -ForegroundColor Green
} else {
    Write-Host "[+] Tat ca tien trinh USB_Monitor da dung an toan." -ForegroundColor Green
}

# 2. Xoa Scheduled Task khoi Windows Task Scheduler
Write-Host "[*] Dang xoa Scheduled Task '$TaskName' khoi he thong..." -ForegroundColor Cyan
try {
    $delResult = schtasks.exe /delete /tn $TaskName /f 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Host "==========================================================" -ForegroundColor Green
        Write-Host "[+] GO CAI DAT THANH CONG 100%!" -ForegroundColor Green
        Write-Host "==========================================================" -ForegroundColor Green
        Write-Host "- Task '$TaskName' da duoc xoa hoan toan khoi Task Scheduler." -ForegroundColor White
        Write-Host "- Tu gio, khi cam USB vao may tinh nay se KHONG tu dong chay log nua." -ForegroundColor Yellow
    } else {
        if ($delResult -match "not exist" -or $delResult -match "khong tim thay") {
            Write-Host "[i] Task '$TaskName' chua tung duoc cai dat tren may tinh nay." -ForegroundColor Yellow
        } else {
            Write-Host "[!] Thong bao schtasks: $delResult" -ForegroundColor Yellow
        }
    }
} catch {
    Write-Host "[X] Loi khi xoa Task: $_" -ForegroundColor Red
}

# 3. Xoa thu muc launcher an trong ProgramData neu co
$HelperDir = Join-Path $env:ProgramData "USB_Monitor"
if (Test-Path $HelperDir) {
    try {
        Remove-Item $HelperDir -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host "[+] Da don dep launcher tai $HelperDir." -ForegroundColor Green
    } catch {}
}

if (-not $NoPause) {
    Write-Host "`nNhan phim bat ky de thoat..."
    $null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
}
