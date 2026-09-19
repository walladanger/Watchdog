param(
    [Parameter(Mandatory=$true)][string]$SenderEmail,
    [Parameter(Mandatory=$true)][string]$AppPassword,
    [Parameter(Mandatory=$true)][string]$PrimaryRecipient,
    [string]$SecondaryRecipient = "second-recipient@example.com",
    [string]$PrimarySms = "5551234567@txt.att.net",
    [string]$SecondarySms = "5559876543@txt.att.net"
)

$files = @(
    "Monitor-SystemCrash.ps1",
    "Send-MorningBrief.ps1",
    "SimpleAlert.ps1",
    "Deploy-Watchdog.bat"
)

foreach ($name in $files) {
    $path = Join-Path $PSScriptRoot $name
    if (-not (Test-Path $path)) { continue }
    $content = Get-Content $path -Raw
    $content = $content.Replace("your-email@example.com", $SenderEmail)
    $content = $content.Replace("your-outlook@example.com", $SenderEmail)
    $content = $content.Replace("REPLACE_WITH_GMAIL_APP_PASSWORD", $AppPassword)
    $content = $content.Replace("REPLACE_WITH_OUTLOOK_APP_PASSWORD", $AppPassword)
    $content = $content.Replace("second-recipient@example.com", $SecondaryRecipient)
    $content = $content.Replace("work-recipient@example.com", $PrimaryRecipient)
    $content = $content.Replace("5551234567@txt.att.net", $PrimarySms)
    $content = $content.Replace("5559876543@txt.att.net", $SecondarySms)
    Set-Content -Path $path -Value $content -Encoding UTF8
}

Write-Host "Watchdog notification placeholders updated in this local folder."
Write-Warning "This compatibility step writes the app password into local scripts. Do not commit or share the configured folder."
