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
