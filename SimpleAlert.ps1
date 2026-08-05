# SimpleAlert.ps1
# Sends a single alert message to email and SMS recipients using Outlook SMTP.

# --- Update these values before running ---
$SenderEmail = 'warwick.bartrum@outlook.com'
$OutlookAppPassword = 'kwsbszbcdlkcmcuo'

# Regular email recipient(s)
$EmailRecipients = @(
    'warwick.andrew.bartrum@gmail.com'
)

# SMS recipient(s) using carrier email-to-SMS gateway addresses
# Example: AT&T -> 1234567890@txt.att.net
$SmsRecipients = @(
    '9044298301@txt.att.net'
)

$AllRecipients = $EmailRecipients + $SmsRecipients

function Send-SimpleAlert {
    param (
        [string]$Subject,
        [string]$Body
    )

    $SmtpServer = 'smtp-mail.outlook.com'
    $SmtpPort = 587

    $SecurePassword = ConvertTo-SecureString $OutlookAppPassword -AsPlainText -Force
    $Credentials = New-Object System.Management.Automation.PSCredential($SenderEmail, $SecurePassword)

    $smtpClient = New-Object System.Net.Mail.SmtpClient($SmtpServer, $SmtpPort)
    $smtpClient.EnableSsl = $true
    $smtpClient.Credentials = $Credentials

    foreach ($recipient in $AllRecipients) {
        try {
            $mail = New-Object System.Net.Mail.MailMessage
            $mail.From = $SenderEmail
            $mail.To.Add($recipient)
            $mail.Subject = $Subject
            $mail.Body = $Body

            $smtpClient.Send($mail)
            Write-Host "Sent alert to $recipient"
        }
        catch {
            Write-Host "Failed to send alert to ${recipient}: $($_)" -ForegroundColor Red
        }
    }
}

$alertSubject = 'Simple Watchdog Alert'
$alertBody = @"
This is a super simple alert sent from SimpleAlert.ps1.
Time: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
"@

Send-SimpleAlert -Subject $alertSubject -Body $alertBody
