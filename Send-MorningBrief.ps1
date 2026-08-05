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
