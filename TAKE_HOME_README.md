# Watchdog Control Center — Take-Home Package

This package is based on the newest GitHub snapshot found on 2026-08-11:

- Repository: `walladanger/Watchdog`
- Source commit: `80e7429084489b5414bfcaa4081baacd07a46cda`
- Source date: 2026-08-05

## Start

Use `WatchdogControlCenter.exe` on Windows. Keep the EXE beside:

- `Monitor-SystemCrash.ps1`
- `Send-MorningBrief.ps1`
- `SimpleAlert.ps1`
- `Deploy-Watchdog.bat`

Run `Configure-Watchdog.ps1` first to replace the safe placeholder notification settings in your private local copy.

## Important security action

The original GitHub snapshot contained plaintext SMTP app passwords. They were removed from this package. Rotate the old Gmail and Outlook app passwords before using notification features.

## Verification

From PowerShell:

```powershell
.\WatchdogControlCenter.exe --self-test --self-test-log .\selftest.txt
```

The full completion status is in `FINISHED_ITEMS.md` and `STILL_TO_COMPLETE.md`.

