<# : chooser
@echo off
setlocal DisableDelayedExpansion
echo =========================================================
echo    Initializing Watchdog Integration Installer
echo =========================================================
echo.

:: 1. Verify Administrative Privileges
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [ERROR] This deployment script requires elevated administrator rights!
    echo Please right-click 'Deploy-Watchdog.bat' and select "Run as administrator".
    echo.
    pause
    exit /b 1
)

:: 2. Transition into the PowerShell engine silently
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ((Get-Content '%~f0') -join [Environment]::NewLine)"
echo.
echo Press any key to exit...
pause >nul
goto :EOF
#>

# =====================================================================
# POWERSHELL EXECUTION PIPELINE (Runs as Administrator)
# =====================================================================

$WatchdogDir = "C:\Tools\Watchdog"
$LogFile = "$WatchdogDir\watchdog-history.log"
$StateFile = "$WatchdogDir\last-run-state.json"
$CurrentFolder = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not (Test-Path $WatchdogDir)) {
    New-Item -ItemType Directory -Path $WatchdogDir -Force | Out-Null
}

Write-Host "[INFO] Deployment directory baseline verified: $WatchdogDir" -ForegroundColor Cyan

# Define the common telemetry alert baseline properties
$SenderEmail = "warwick.andrew.bartrum@gmail.com"
$GmailAppPassword = "xktcmtgpjnfcssyw" # Verified secure app credential
$Recipients = @(
    "warwick.andrew.bartrum@gmail.com",
    "shannonbarber1218@gmail.com"
)
$SmsRecipients = @(
    "9044298301@txt.att.net",
    "9044363401@txt.att.net"
)

# ---------------------------------------------------------------------
# BUILD COMPONENT 1: Monitor-SystemCrash.ps1 (Primary Monitor Daemon)
# ---------------------------------------------------------------------
Write-Host "[INFO] Writing Crash Monitor Daemon..." -ForegroundColor Gray

$MonitorScriptContent = @'
# C:\Tools\Watchdog\Monitor-SystemCrash.ps1
# Windows System Crash Watchdog, Backup Monitor, & Incident Auto-Healer

$WatchdogDir = "C:\Tools\Watchdog"
$LogFile = "$WatchdogDir\watchdog-history.log"
$MinidumpFolder = "C:\Windows\Minidump"
$StateFile = "$WatchdogDir\last-run-state.json"

# --- NOTIFICATION CONFIGURATION ---
$SenderEmail = "warwick.andrew.bartrum@gmail.com"
$GmailAppPassword = "xktcmtgpjnfcssyw"

$RecipientEmails = @(
    "warwick.andrew.bartrum@gmail.com",
    "shannonbarber1218@gmail.com",
    "warwick.bartrum@columbiassusex.com"
)
$RecipientTexts = @(
    "9044298301@txt.att.net",
    "9044363401@txt.att.net"
)
$AllRecipients = $RecipientEmails + $RecipientTexts

if (-not (Test-Path $WatchdogDir)) {
    New-Item -ItemType Directory -Path $WatchdogDir -Force | Out-Null
}

function Write-Log {
    param ([string]$Message)
    $Timestamp = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    "[$Timestamp] $Message" | Out-File -FilePath $LogFile -Append -Encoding utf8
}

function Send-NotificationEmail {
    param (
        [string]$Type,
        [DateTime]$EventTime,
        [int]$EventID,
        [string]$EventMessage,
        [string]$ActionTaken = "None"
    )

    Write-Log "Initializing Outbound SMTP dispatch alert sequence using Gmail relay..."
    $SmtpServer = "smtp.gmail.com"
    $Port = 587
    
    [System.Net.ServicePointManager]::SecurityProtocol = [System.Net.SecurityProtocolType]::Tls12

    $SecurePassword = ConvertTo-SecureString $GmailAppPassword -AsPlainText -Force
    $Credentials = New-Object System.Management.Automation.PSCredential($SenderEmail, $SecurePassword)
    
    $SMTPClient = New-Object Net.Mail.SmtpClient($SmtpServer, $Port)
    $SMTPClient.EnableSsl = $true
    $SMTPClient.Credentials = $Credentials
    
    try {
        foreach ($Recipient in $AllRecipients) {
            $IsSMS = $Recipient -match "@txt\.att\.net$"
            $MailMessage = New-Object Net.Mail.MailMessage
            try {
                $MailMessage.From = New-Object Net.Mail.MailAddress($SenderEmail)
                $MailMessage.To.Add($Recipient)
                
                if ($IsSMS) {
                    $MailMessage.Subject = ""
                    $MailMessage.Body = "[Watchdog Alert] $Type detected on $env:COMPUTERNAME at $($EventTime.ToString('HH:mm:ss')). ID: $EventID. Auto-Healed: $ActionTaken"
                } else {
                    $MailMessage.Subject = "ALERT: Watchdog Monitored event [$Type] on $env:COMPUTERNAME"
                    $MailMessage.Body = @"
[WATCHDOG MONITOR NOTIFICATION]
A monitored system threshold has triggered an alert.

Event Diagnostics:
- Category: $Type
- Timestamp: $EventTime
- Monitored Event ID: $EventID
- Machine Target: $env:COMPUTERNAME
- Automatic Healing Status: $ActionTaken

Raw Log Details:
$EventMessage
"@
                }
                
                $SMTPClient.Send($MailMessage)
                Write-Log "Notification successfully dispatched to $Recipient."
            }
            catch {
                Write-Log "Failed to dispatch email helper to ${Recipient}. Error: $_"
            }
            finally {
                if ($MailMessage) { $MailMessage.Dispose() }
            }
        }
    }
    catch {
        Write-Log "Critical helper exception encountered inside SMTP blocks: $_"
    }
    finally {
        if ($SMTPClient) { $SMTPClient.Dispose() }
    }
}

Write-Log "Watchdog daemon triggered. Scanning system event entries..."

$LastCrashTime = [DateTime]::MinValue
if (Test-Path $StateFile) {
    try {
        $State = Get-Content $StateFile -Raw | ConvertFrom-Json
        $LastCrashTime = [DateTime]$State.LastCrashTime
    }
    catch {
        Write-Log "Unreadable tracking baseline state files. Auto-resetting thresholds."
    }
}

if ($LastCrashTime -eq [DateTime]::MinValue) {
    $LastCrashTime = (Get-Date).AddDays(-7)
    Write-Log "Establishing initial baseline of $LastCrashTime"
}

# System Crashes & Hardware Halts (System logs)
$CrashIds = @(41, 1001, 6008)
$CrashEvents = Get-WinEvent -FilterHashtable @{
    LogName   = 'System'
    Id        = $CrashIds
    StartTime = $LastCrashTime
} -ErrorAction SilentlyContinue | Where-Object { $_.TimeCreated -gt $LastCrashTime } | Sort-Object TimeCreated

foreach ($Crash in $CrashEvents) {
    $CrashTime = $Crash.TimeCreated
    Write-Log "CRITICAL METRIC MATCH: Crash event ID $($Crash.Id) discovered from baseline logs at $CrashTime"

    # Analyze dump associations
    $AssociatedDumps = Get-ChildItem -Path $MinidumpFolder -Filter "*.dmp" -ErrorAction SilentlyContinue | 
                       Where-Object { [Math]::Abs(($_.LastWriteTime - $CrashTime).TotalMinutes) -le 15 }

    $DumpInfo = @()
    foreach ($Dump in $AssociatedDumps) {
        $DumpInfo += [PSCustomObject]@{ Filename = $Dump.Name; SizeKB = [Math]::Round($Dump.Length / 1KB, 2) }
    }

    $IncidentFile = "$WatchdogDir\CrashIncident-$($CrashTime.ToString('yyyyMMdd-HHmmss')).json"
    [PSCustomObject]@{
        EventID = $Crash.Id
        Message = $Crash.Message
        Time    = $CrashTime
        Dumps   = $DumpInfo
    } | ConvertTo-Json | Out-File -FilePath $IncidentFile -Encoding utf8

    Send-NotificationEmail -Type "CRASH" -EventTime $CrashTime -EventID $Crash.Id -EventMessage $Crash.Message -ActionTaken "Dumps catalogued."

    [PSCustomObject]@{ LastCrashTime = $CrashTime } | ConvertTo-Json | Out-File -FilePath $StateFile -Encoding utf8 -Force
}

# Backup Subsystem Failures & Auto-Heal (Application logs)
$BackupFailureIds = @(8193, 517, 521)
$BackupEvents = Get-WinEvent -FilterHashtable @{
    LogName   = 'Application'
    Id        = $BackupFailureIds
    StartTime = $LastCrashTime
} -ErrorAction SilentlyContinue | Where-Object { $_.TimeCreated -gt $LastCrashTime } | Sort-Object TimeCreated

foreach ($BackupEvent in $BackupEvents) {
    $FailureTime = $BackupEvent.TimeCreated
    Write-Log "WARNING METRIC MATCH: Backup failure Event ID $($BackupEvent.Id) logged at $FailureTime."

    try {
        Set-Service -Name "VSS" -StartupType Automatically
        Restart-Service -Name "VSS" -Force -ErrorAction SilentlyContinue
        Set-Service -Name "SwPrv" -StartupType Automatically
        Restart-Service -Name "SwPrv" -Force -ErrorAction SilentlyContinue
        vssadmin resize shadowstorage /for=C: /on=C: /maxsize=UNBOUNDED | Out-Null
        $HealActionReport = "Yes (Restarted services & un-capped shadow limits)"
        Write-Log "Auto-healing algorithms successfully applied to resolve VSS failure parameters."
    }
    catch {
        $HealActionReport = "No (remediation failed: $_)"
        Write-Log "Auto-healer was unable to complete the service remediation pass: $_"
    }

    $IncidentFile = "$WatchdogDir\BackupIncident-$($FailureTime.ToString('yyyyMMdd-HHmmss')).json"
    [PSCustomObject]@{
        EventID      = $BackupEvent.Id
        Message      = $BackupEvent.Message
        Time         = $FailureTime
        HealingState = $HealActionReport
    } | ConvertTo-Json | Out-File -FilePath $IncidentFile -Encoding utf8

    Send-NotificationEmail `
        -Type "BACKUP_FAILURE" `
        -EventTime $FailureTime `
        -EventID $BackupEvent.Id `
        -EventMessage $BackupEvent.Message `
        -ActionTaken $HealActionReport

    [PSCustomObject]@{ LastCrashTime = $FailureTime } | ConvertTo-Json | Out-File -FilePath $StateFile -Encoding utf8 -Force
}

Write-Log "Watchdog sweep execution cycles complete."
'@

$MonitorScriptContent | Out-File -FilePath "$WatchdogDir\Monitor-SystemCrash.ps1" -Encoding utf8 -Force

# ---------------------------------------------------------------------
# BUILD COMPONENT 2: Send-MorningBrief.ps1 (Daily Heartbeat Daemon)
# ---------------------------------------------------------------------
Write-Host "[INFO] Writing Fixed Morning Health Brief Daemon..." -ForegroundColor Gray

$BriefScriptContent = @'
# C:\Tools\Watchdog\Send-MorningBrief.ps1
# Weekly/Daily Watchdog Heartbeat & System Health Briefing

$WatchdogDir = "C:\Tools\Watchdog"
$LogFile = "$WatchdogDir\watchdog-history.log"

# --- NOTIFICATION CONFIGURATION ---
$SenderEmail = "warwick.andrew.bartrum@gmail.com"
$GmailAppPassword = "xktcmtgpjnfcssyw"

$RecipientEmails = @(
    "warwick.andrew.bartrum@gmail.com",
    "shannonbarber1218@gmail.com"
)
$RecipientTexts = @(
    "9044298301@txt.att.net",
    "9044363401@txt.att.net"
)
$AllRecipients = $RecipientEmails + $RecipientTexts

try {
    $OS = Get-CimInstance Win32_OperatingSystem
    $UptimeSpan = (Get-Date) - $OS.LastBootUpTime
    $UptimeString = "$($UptimeSpan.Days)d $($UptimeSpan.Hours)h $($UptimeSpan.Minutes)m"
    
    $DiskC = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='C:'"
    $FreeC_GB = [Math]::Round($DiskC.FreeSpace / 1GB, 2)
    
    $YesterdayLimit = (Get-Date).AddDays(-1)
    
    $Crashes = Get-WinEvent -FilterHashtable @{
        LogName   = 'System'
        Id        = @(41, 1001, 6008)
        StartTime = $YesterdayLimit
    } -ErrorAction SilentlyContinue
    $CrashCount = if ($Crashes) { $Crashes.Count } else { 0 }

    $BackupIssues = Get-WinEvent -FilterHashtable @{
        LogName   = 'Application'
        Id        = @(8193, 517, 521)
        StartTime = $YesterdayLimit
    } -ErrorAction SilentlyContinue
    $BackupIssuesCount = if ($BackupIssues) { $BackupIssues.Count } else { 0 }
}
catch {
    $UptimeString = "Unknown"
    $FreeC_GB = 0
    $CrashCount = 0
    $BackupIssuesCount = 0
}

$Timestamp = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
$HeartbeatEntry = "[$Timestamp] [HEARTBEAT] System active. Uptime: $UptimeString | Core Storage Free: $FreeC_GB GB | Crashes (24h): $CrashCount | VSS/Backup Issues: $BackupIssuesCount"
$HeartbeatEntry | Out-File -FilePath $LogFile -Append -Encoding utf8

Write-Host "Compiling morning briefing payloads..."
$SmtpServer = "smtp.gmail.com"
$Port = 587

[System.Net.ServicePointManager]::SecurityProtocol = [System.Net.SecurityProtocolType]::Tls12
$SecurePassword = ConvertTo-SecureString $GmailAppPassword -AsPlainText -Force
$Credentials = New-Object System.Management.Automation.PSCredential($SenderEmail, $SecurePassword)

$SMTPClient = New-Object Net.Mail.SmtpClient($SmtpServer, $Port)
$SMTPClient.EnableSsl = $true
$SMTPClient.Credentials = $Credentials

try {
    foreach ($Recipient in $AllRecipients) {
        $IsSMS = $Recipient -match "@txt\.att\.net$"
        $MailMessage = New-Object Net.Mail.MailMessage
        try {
            $MailMessage.From = New-Object Net.Mail.MailAddress($SenderEmail)
            $MailMessage.To.Add($Recipient)
            
            if ($IsSMS) {
                $MailMessage.Subject = ""
                $MailMessage.Body = "[Watchdog] Daily Brief: $env:COMPUTERNAME is online. Uptime: $UptimeString. Crashes: $CrashCount. Backup Errors: $BackupIssuesCount. Storage Free: $FreeC_GB GB."
            } else {
                $MailMessage.Subject = "DAILY BRIEF: Watchdog status report for $env:COMPUTERNAME"
                $MailMessage.Body = @"
[DAILY WATCHDOG SYSTEM REPORT]
This daily heartbeat confirms your monitoring daemon is fully operational.

System Health Overview (Last 24 Hours):
- Host Machine: $env:COMPUTERNAME
- Current System Uptime: $UptimeString
- Drive C: Free Space: $FreeC_GB GB
- System Crashes Detected: $CrashCount
- VSS / Backup Anomalies: $BackupIssuesCount

Status Journal Log:
$HeartbeatEntry

Watchdog services are active and running in the background. No action is required.
"@
            }
            
            $SMTPClient.Send($MailMessage)
        }
        catch {
            "[$Timestamp] [HEARTBEAT-ERR] Fail to notify ${Recipient}: $_" | Out-File -FilePath $LogFile -Append -Encoding utf8
        }
        finally {
            if ($MailMessage) { $MailMessage.Dispose() }
        }
    }
}
finally {
    if ($SMTPClient) { $SMTPClient.Dispose() }
}
'@

$BriefScriptContent | Out-File -FilePath "$WatchdogDir\Send-MorningBrief.ps1" -Encoding utf8 -Force

# ---------------------------------------------------------------------
# BUILD COMPONENT 3: Register Scheduled Tasks
# ---------------------------------------------------------------------
Write-Host "[INFO] Overwriting and registering Windows Tasks..." -ForegroundColor Gray

$ActionCommand = "powershell.exe"
$ActionTaskParams = "-NoProfile -WindowStyle Hidden -File C:\Tools\Watchdog\Monitor-SystemCrash.ps1"
$ActionBriefParams = "-NoProfile -WindowStyle Hidden -File C:\Tools\Watchdog\Send-MorningBrief.ps1"

$Action1 = New-ScheduledTaskAction -Execute $ActionCommand -Argument $ActionTaskParams
$Action2 = New-ScheduledTaskAction -Execute $ActionCommand -Argument $ActionBriefParams

$TriggerStartup = New-ScheduledTaskTrigger -AtStartup
$TriggerDaily = New-ScheduledTaskTrigger -Daily -At "7:00AM"
$TriggerVss = New-ScheduledTaskTrigger -Subscription '*[System[Provider[@Name="VSS"] and (EventID=8193)]]'

$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

# Register System Crash Monitor
Register-ScheduledTask -TaskName "Watchdog - System Crashes" -Action $Action1 -Trigger $TriggerStartup -Settings $Settings -User "NT AUTHORITY\SYSTEM" -RunLevel Highest -Force | Out-Null
Write-Host " -> Task 'Watchdog - System Crashes' Registered successfully!" -ForegroundColor Green

# Register VSS AutoHealer Trigger
Register-ScheduledTask -TaskName "Watchdog - VSS AutoHeal Controller" -Action $Action1 -Trigger $TriggerVss -Settings $Settings -User "NT AUTHORITY\SYSTEM" -RunLevel Highest -Force | Out-Null
Write-Host " -> Task 'Watchdog - VSS AutoHeal Controller' Registered successfully!" -ForegroundColor Green

# Register the Daily Heartbeat Trigger
Register-ScheduledTask -TaskName "Watchdog - Daily Morning Brief" -Action $Action2 -Trigger $TriggerDaily -Settings $Settings -User "NT AUTHORITY\SYSTEM" -RunLevel Highest -Force | Out-Null
Write-Host " -> Task 'Watchdog - Daily Morning Brief' Registered successfully!" -ForegroundColor Green

# ---------------------------------------------------------------------
# BUILD COMPONENT 4: Generate Multi-Format Continuity Documentation
# ---------------------------------------------------------------------
Write-Host "[INFO] Compiling System Continuity Reference Manuals..." -ForegroundColor Gray

$DocMarkdown = @"
## Watchdog Automated System Recovery Manual
*System Core Engine Build Continuity Reference Manual*

---

### System Overview
This computer is configured with a localized self-monitoring and auto-healing watchdog orchestration pipeline. It acts as an offline-first infrastructure supervisor, tracking hardware interruptions (unexpected power events, Kernel panics, OS blue screens) and application-level structural blockages (Volume Shadow Copy anomalies, local backup failures).

All assets, configuration scripts, logs, and state caches are isolated inside the path `C:\Tools\Watchdog\`.

---

### Executable Assets Matrix
The directory contains the following component dependencies:

1. `` `Monitor-SystemCrash.ps1` `` (Primary Monitor)
   - Parses System Event Logs for `Event IDs 41` (Kernel-Power), `1001` (BugCheck), and `6008` (Dirty shutdown).
   - Resolves Application Event Logs for `Event IDs 8193` (VSS Critical Error), `517` (Backup failure), and `521` (Backup abort).
   - Inspects `C:\Windows\Minidump\` for corresponding crash dump files.
   - Triggers proactive system remediation on backup errors: restarts administrative VSS services and extends shadow storage allocation limits to `` `UNBOUNDED` ``.
   - Dispatches emergency notifications to both mobile numbers and email addresses.

2. `` `Send-MorningBrief.ps1` `` (Daily Status Daemon)
   - Executes daily at **7:00 AM local time**.
   - Generates a local status log line inside `` `watchdog-history.log` ``.
   - Records real-time computer metrics (current uptime metrics, disk storage capacities, previous 24-hour crash occurrences, backup failures).
   - Delivers a compact notification brief directly to your phone.

3. `` `watchdog-history.log` `` (Diagnostic Ledger)
   - Tracks the entire execution history of the watchdog loop.
   - Records successful SMTP connections, service resets, and alert failures.

---

### Scheduled Windows Triggers
All tasks run in highly elevated permission zones under the default `` `NT AUTHORITY\SYSTEM` `` principal to bypass execution policies:

- **Startup Trigger:** Task `` `Watchdog - System Crashes` `` fires immediately on machine startup. If the computer was rebooted dirty, this task captures the timestamp and schedules alerts.
- **Event Trigger:** Task `` `Watchdog - VSS AutoHeal Controller` `` fires immediately when the operating system logs a VSS exception (Event `8193` in the Application log), resolving backup hangs before the next backup cycle fails.
- **Daily Time Trigger:** Task `` `Watchdog - Daily Morning Brief` `` runs every single morning at exactly **7:00 AM**.

---

### Secure Outbound Pipeline
Communication is managed through an secure SSL SMTP relay with the following parameters:
- **Relay Host:** `smtp.gmail.com:587`
- **Sender Address:** `warwick.andrew.bartrum@gmail.com`
- **Recipient Matrix:**
  - *Email:* `warwick.andrew.bartrum@gmail.com`, `shannonbarber1218@gmail.com`
  - *AT&T Gateway:* `9044298301@txt.att.net`, `9044363401@txt.att.net`
"@

# 1. Write the Markdown Guide
$DocMarkdown | Out-File -FilePath "$CurrentFolder\Watchdog-Manual.md" -Encoding utf8 -Force

# 2. Write the Print-Ready HTML Document (Opens in MS Word or Chrome, prints flawlessly to PDF)
$DocHtml = @"
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
    body { font-family: 'Segoe UI', Arial, sans-serif; line-height: 1.6; color: #333; max-width: 800px; margin: 40px auto; padding: 20px; }
    h2 { color: #003366; border-bottom: 2px solid #003366; padding-bottom: 10px; font-weight: 600; }
    h3 { color: #004d80; margin-top: 30px; font-weight: 600; }
    code { font-family: Consolas, monospace; background-color: #f4f4f4; padding: 2px 5px; border-radius: 4px; font-size: 0.9em; }
    pre { background-color: #f8f9fa; border-left: 4px solid #0059b3; padding: 15px; overflow-x: auto; border-radius: 0 4px 4px 0; }
    table { width: 100%; border-collapse: collapse; margin: 20px 0; }
    th, td { border: 1px solid #ddd; padding: 12px; text-align: left; }
    th { background-color: #003366; color: white; }
    tr:nth-child(even) { background-color: #f9f9f9; }
    .card { background-color: #f1f7fc; border-left: 4px solid #1a8cff; padding: 15px; margin: 15px 0; border-radius: 0 4px 4px 0; }
</style>
</head>
<body>
    <h2>Watchdog Automated System Recovery Manual</h2>
    <p><em>System Core Engine Build Continuity Reference Manual</em></p>
    <hr>
    <h3>System Overview</h3>
    <p>This computer is configured with a localized self-monitoring and auto-healing watchdog orchestration pipeline. It acts as an offline-first infrastructure supervisor, tracking hardware interruptions (unexpected power events, Kernel panics, OS blue screens) and application-level structural blockages (Volume Shadow Copy anomalies, local backup failures).</p>
    <p>All assets, configuration scripts, logs, and state caches are isolated inside the path <code>C:\Tools\Watchdog\</code>.</p>
    
    <h3>Executable Assets Matrix</h3>
    <table>
        <tr>
            <th>Component Asset</th>
            <th>Type</th>
            <th>Function and Trigger Role</th>
        </tr>
        <tr>
            <td><code>Monitor-SystemCrash.ps1</code></td>
            <td>PowerShell Script</td>
            <td>Tracks startup crashes and backup errors; executes VSS remediation and shadow resizing.</td>
        </tr>
        <tr>
            <td><code>Send-MorningBrief.ps1</code></td>
            <td>PowerShell Script</td>
            <td>Computes active uptime, storage status, and crash records; issues notifications every morning.</td>
        </tr>
        <tr>
            <td><code>watchdog-history.log</code></td>
            <td>Diagnostic Log</td>
            <td>Plain text ledger tracking operations, SMTP dispatches, and heartbeat records.</td>
        </tr>
        <tr>
            <td><code>last-run-state.json</code></td>
            <td>Status State Cache</td>
            <td>Maintains persistent time records of last processed crash events to avoid duplicate alerts.</td>
        </tr>
    </table>

    <h3>Scheduled Windows Triggers</h3>
    <p>All tasks run under the highest elevated security privileges as <code>NT AUTHORITY\SYSTEM</code>:</p>
    <ul>
        <li><strong>Startup Trigger:</strong> Runs task <code>Watchdog - System Crashes</code> automatically when the OS boots up.</li>
        <li><strong>VSS Event Trigger:</strong> Runs task <code>Watchdog - VSS AutoHeal Controller</code> immediately when Event ID <code>8193</code> appears in the Application log.</li>
        <li><strong>Daily Heartbeat Trigger:</strong> Runs task <code>Watchdog - Daily Morning Brief</code> at exactly <code>7:00 AM</code> every single day.</li>
    </ul>

    <div class="card">
        <strong>Communication Relay Architecture:</strong><br>
        • Host Relay: <code>smtp.gmail.com:587</code> (SSL active)<br>
        • Registered Target Emails: warwick.andrew.bartrum@gmail.com, shannonbarber1218@gmail.com<br>
        • Registered Target SMS: 9044298301@txt.att.net, 9044363401@txt.att.net
    </div>
</body>
</html>
"@

$DocHtml | Out-File -FilePath "$CurrentFolder\Watchdog-Manual.html" -Encoding utf8 -Force

# 3. Write a Rich Text File suitable for Microsoft Word natively
$DocRtf = @"
{\rtf1\ansi\ansicpg1252\deff0\nouicompat{\fonttbl{\f0\fnil\fcharset0 Calibri;}{\f1\fnil\fcharset0 Consolas;}}
{\colortbl ;\red0\green51\blue102;\red120\green120\blue120;}
{\*\generator Pieces LTM RTF Writer;}
\viewkind4\uc1 
\b\fs28\cf1 Watchdog Automated System Recovery Manual\b0\fs22\cf0\par
\fs18\cf2 System Core Engine Build Continuity Reference Manual\fs22\cf0\par
\par
\b\fs24\cf1 1. System Overview\b0\fs22\cf0\par
This computer is configured with a localized self-monitoring and auto-healing watchdog orchestration pipeline. It acts as an offline-first infrastructure supervisor, tracking hardware interruptions and application-level structural blockages.\par
All assets are isolated inside the path: \f1 C:\\Tools\\Watchdog\\\f0\par
\par
\b\fs24\cf1 2. Executable Assets Matrix\b0\fs22\cf0\par
\bullet  \b Monitor-SystemCrash.ps1\b0\par
Tracks unexpected OS reboots and restarts active VSS services to un-cap shadow storage limits.\par
\par
\bullet  \b Send-MorningBrief.ps1\b0\par
Computes active uptime, storage limits, and event errors; issues daily notifications.\par
\par
\bullet  \b watchdog-history.log\b0\par
Diagnostic log ledger recording loop runs, SMTP transmissions, and healthy heartbeats.\par
\par
\b\fs24\cf1 3. Scheduled Windows System Triggers\b0\fs22\cf0\par
- Task \b Watchdog - System Crashes\b0  (Triggers on system Startup)\par
- Task \b Watchdog - VSS AutoHeal Controller\b0  (Triggers on Event ID 8193)\par
- Task \b Watchdog - Daily Morning Brief\b0  (Triggers daily at 7:00 AM)\par
}
"@

$DocRtf | Out-File -FilePath "$CurrentFolder\Watchdog-Manual.rtf" -Encoding ascii -Force

Write-Host "`n=========================================================" -ForegroundColor Green
Write-Host "   CRASH MONITOR AND DAILY HEARTBEAT INSTALLED SUCCESSFULLY!" -ForegroundColor Green
Write-Host "=========================================================" -ForegroundColor Green
Write-Host " Deployment Directory:   $WatchdogDir" -ForegroundColor Cyan
Write-Host " Active Log Location:    $LogFile" -ForegroundColor Cyan
Write-Host "`n Continuity Documents generated next to this installer:" -ForegroundColor Green
Write-Host " -> Markdown Document:   $CurrentFolder\Watchdog-Manual.md" -ForegroundColor Gray
Write-Host " -> Word-Printable HTML:  $CurrentFolder\Watchdog-Manual.html" -ForegroundColor Gray
Write-Host " -> Native Word Document: $CurrentFolder\Watchdog-Manual.rtf" -ForegroundColor Gray
Write-Host "=========================================================" -ForegroundColor Green