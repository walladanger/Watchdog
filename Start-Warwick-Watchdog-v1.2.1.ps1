$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python)) {
    $Python = "python"
}

Start-Process -FilePath $Python -ArgumentList @("-m", "warwick_watchdog.api") -WorkingDirectory $ProjectRoot -WindowStyle Hidden
Start-Sleep -Seconds 3
Start-Process "http://127.0.0.1:8765"

