# ==============================================================================
# SCRIPT THIET LAP THU MUC NGUY TRANG CHO MOI LOAI USB (v2.0 - PURE ASCII SAFE)
# Tao cau truc thu muc tang hinh tren USB, tuong thich moi ky tu o dia (E:, F:, G:...)
# ==============================================================================

param(
    [string]$UsbDriveLetter = "E"
)

$DrivePath = "$($UsbDriveLetter.TrimEnd(':', '\')):"
if (-not (Test-Path "$DrivePath\")) {
    Write-Host "[X] Khong tim thay o dia $DrivePath. Vui long kiem tra lai ky tu o USB!" -ForegroundColor Red
    return
}

Write-Host "[*] Dang thiet lap cau truc ngu trang tren o dia $DrivePath..." -ForegroundColor Cyan

# 1. Tao cac thu muc cau truc
$SystemDir = Join-Path "$DrivePath\" ".system"
$RealDataDir = Join-Path $SystemDir "Real_Data"
$LogsDir = Join-Path $SystemDir "USB_Logs"
$DataDir = Join-Path $SystemDir ".usb_data"

New-Item -ItemType Directory -Path $SystemDir -Force | Out-Null
New-Item -ItemType Directory -Path $RealDataDir -Force | Out-Null
New-Item -ItemType Directory -Path $LogsDir -Force | Out-Null
New-Item -ItemType Directory -Path $DataDir -Force | Out-Null

# 2. Khoi tao file state.json theo dung chuan schema v2.0 (sessions)
$StateFile = Join-Path $DataDir "state.json"
if (-not (Test-Path $StateFile)) {
    $InitialState = @{
        device_name = "USB_Flash_Drive"
        total_plug_count = 0
        sessions = @()
    }
    $InitialState | ConvertTo-Json -Depth 5 | Set-Content -Path $StateFile -Encoding UTF8
}

# 2.1 Sao chep file thuc thi USB_Monitor.exe tu cac vi tri kha dung
$ParentDir = Split-Path -Parent $PSScriptRoot
$Candidates = @(
    (Join-Path $PSScriptRoot "USB_Monitor.exe"),
    (Join-Path $ParentDir "USB_Monitor.exe"),
    (Join-Path (Join-Path $ParentDir "USB_Log") "USB_Monitor.exe"),
    (Join-Path (Join-Path $PSScriptRoot "USB_Log") "USB_Monitor.exe"),
    (Join-Path (Join-Path $ParentDir "dist") "USB_Monitor.exe")
)
$CopiedExe = $false
foreach ($cand in $Candidates) {
    if (Test-Path $cand) {
        Copy-Item $cand -Destination (Join-Path $SystemDir "USB_Monitor.exe") -Force
        Write-Host "[+] Da chep USB_Monitor.exe vao .system tren USB." -ForegroundColor Green
        $CopiedExe = $true
        break
    }
}
if (-not $CopiedExe) {
    Write-Host "[!] Canh bao: Khong tim thay USB_Monitor.exe. Vui long chay build.bat truoc." -ForegroundColor Yellow
}

# 3. Tao file launcher.vbs tang hinh (khong phu thuoc ky tu o dia)
$VbsContent = @"
Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
currentDir = fso.GetParentFolderName(WScript.ScriptFullName)

' 1. Chay phan mem ghi log o che do ngam
If fso.FileExists(currentDir & "\USB_Monitor.exe") Then
    WshShell.Run Chr(34) & currentDir & "\USB_Monitor.exe" & Chr(34), 0, False
ElseIf fso.FileExists(currentDir & "\usb_monitor.py") Then
    WshShell.Run "python " & Chr(34) & currentDir & "\usb_monitor.py" & Chr(34), 0, False
End If

' 2. Mo thu muc du lieu that de nguoi dung xem binh thuong
WshShell.Run "explorer.exe " & Chr(34) & currentDir & "\Real_Data" & Chr(34), 1, False
"@
Set-Content -Path (Join-Path $SystemDir "launcher.vbs") -Value $VbsContent -Encoding ASCII

# 4. Tao Shortcut nguy trang "Tai_Lieu.lnk" dung duong dan tuong doi (chay duoc o moi ky tu o E:/F:/G:)
$WshShell = New-Object -ComObject WScript.Shell
$ShortcutPath = Join-Path "$DrivePath\" "Tai_Lieu.lnk"
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = "%SystemRoot%\System32\cmd.exe"
$Shortcut.Arguments = "/c start """" wscript.exe "".system\launcher.vbs"""
$Shortcut.WorkingDirectory = ""
$Shortcut.WindowStyle = 7
$Shortcut.IconLocation = "%SystemRoot%\System32\shell32.dll,3"
$Shortcut.Description = "Thu muc tai lieu"
$Shortcut.Save()

# 5. Dat thuoc tinh an he thong (attrib +s +h) cho thu muc .system
cmd /c "attrib +s +h +r `"$SystemDir`""

Write-Host "==========================================================" -ForegroundColor Green
Write-Host "         THIET LAP THANH CONG CHO O DIA USB!              " -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Green
Write-Host "- Thu muc .system da duoc an bao ve he thong." -ForegroundColor White
Write-Host "- Shortcut 'Tai_Lieu' dung duong dan tuong doi, chay duoc tren moi ky tu o dia." -ForegroundColor White
Write-Host "- Khi bam mo, USB_Monitor se tu chay ngam va mo thu muc Real_Data." -ForegroundColor White
