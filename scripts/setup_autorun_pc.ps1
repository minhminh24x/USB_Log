# ==============================================================================
# SCRIPT CAI DAT TU DONG CHAY KHI CAM USB VAO MAY (v2.0 - ZERO CONSOLE FLASH)
# ==============================================================================

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Start-Process powershell.exe -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`"" -Verb RunAs
    exit
}

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "     THIET LAP TU DONG KICH HOAT GHI LOG CHO MOI USB      " -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Cyan

$TaskName = "AutoLaunch_USB_Logger"
$HelperDir = Join-Path $env:ProgramData "USB_Monitor"
$LauncherVbs = Join-Path $HelperDir "launch_hidden.vbs"

# 1. Tao script VBScript chay qua wscript.exe (GUI subsystem -> 0% chop man hinh PowerShell/CMD)
New-Item -ItemType Directory -Path $HelperDir -Force | Out-Null

$VbsScript = @'
Option Explicit
Dim fso, shell, attempt, drv, root, launched, candidates, p
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

launched = False
For attempt = 1 To 5
    On Error Resume Next
    For Each drv In fso.Drives
        If drv.IsReady Then
            root = drv.DriveLetter & ":"
            candidates = Array( _
                root & "\USB_Log\USB_Monitor.exe", _
                root & "\USB_Monitor.exe", _
                root & "\.system\USB_Monitor.exe" _
            )
            For Each p In candidates
                If fso.FileExists(p) Then
                    shell.Run Chr(34) & p & Chr(34), 0, False
                    launched = True
                    Exit For
                End If
            Next
        End If
    Next
    On Error GoTo 0
    If launched Then Exit For
    WScript.Sleep 1000
Next
'@

Set-Content -Path $LauncherVbs -Value $VbsScript -Encoding ASCII

# 2. Bat log DriverFrameworks neu chua bat
wevtutil sl "Microsoft-Windows-DriverFrameworks-UserMode/Operational" /e:true 2>$null

# 3. Dang ky Task Scheduler goi wscript.exe (tuyet doi khong mo cua so console)
$TaskXml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Tu dong kich hoat USB Monitor v2.0 khi cam USB (Zero Console Flash)</Description>
  </RegistrationInfo>
  <Triggers>
    <EventTrigger>
      <Enabled>true</Enabled>
      <Subscription>&lt;QueryList&gt;&lt;Query Id="0" Path="Microsoft-Windows-DriverFrameworks-UserMode/Operational"&gt;&lt;Select Path="Microsoft-Windows-DriverFrameworks-UserMode/Operational"&gt;*[System[(EventID=2003 or EventID=2100)]]&lt;/Select&gt;&lt;/Query&gt;&lt;/QueryList&gt;</Subscription>
    </EventTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>HighestAvailable</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>true</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>wscript.exe</Command>
      <Arguments>//B //Nologo "$LauncherVbs"</Arguments>
    </Exec>
  </Actions>
</Task>
"@

$TempXml = [System.IO.Path]::GetTempFileName() + ".xml"
[System.IO.File]::WriteAllText($TempXml, $TaskXml, [System.Text.Encoding]::Unicode)

Write-Host "[*] Dang dang ky Scheduled Task: $TaskName (che do Zero-Flash wscript)..." -ForegroundColor Cyan

try {
    $regResult = schtasks.exe /create /tn $TaskName /xml $TempXml /f
    if ($LASTEXITCODE -eq 0) {
        Write-Host "==========================================================" -ForegroundColor Green
        Write-Host "[+] CAI DAT THANH CONG 100% (KHONG CON CHOP POWERSHELL)!" -ForegroundColor Green
        Write-Host "==========================================================" -ForegroundColor Green
        Write-Host "- Task '$TaskName' da chuyen sang wscript.exe (an tuyet doi 100%)." -ForegroundColor White
        Write-Host "- File launcher: $LauncherVbs" -ForegroundColor Gray

        $scriptDir = Split-Path -Parent $PSCommandPath
        $parentDir = Split-Path -Parent $scriptDir
        $exePath = @(
            (Join-Path $scriptDir "USB_Monitor.exe"),
            (Join-Path $parentDir "USB_Monitor.exe"),
            (Join-Path (Join-Path $parentDir "USB_Log") "USB_Monitor.exe")
        ) | Where-Object { Test-Path $_ } | Select-Object -First 1

        if ($exePath) {
            Write-Host "- Dang kich hoat ngam USB_Monitor.exe cho phien cam nay..." -ForegroundColor Cyan
            Start-Process $exePath -WindowStyle Hidden
            Write-Host "  -> Da bat dau ghi log va tao thu muc USB_Logs ngay lap tuc!" -ForegroundColor Green
        }
    } else {
        throw "Loi schtasks: $regResult"
    }
} catch {
    Write-Host "[X] Loi khi tao Task: $_" -ForegroundColor Red
} finally {
    if (Test-Path $TempXml) { Remove-Item $TempXml -Force }
}
