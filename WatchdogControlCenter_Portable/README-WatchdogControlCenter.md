# Watchdog Control Center

A portable Windows GUI for the watchdog PowerShell scripts in this folder.

## What the app does

- Runs `Monitor-SystemCrash.ps1` on demand to scan Windows crash and VSS/backup event IDs.
- Runs `Send-MorningBrief.ps1` on demand to append a heartbeat and send the configured daily brief.
- Runs `SimpleAlert.ps1` for a manual email/SMS test alert after confirmation.
- Launches `Deploy-Watchdog.bat` elevated to install or repair the scheduled tasks.
- Displays `watchdog-history.log` and parses `*Incident-*.json` files.
- Includes `--self-test` and `--self-test-log <path>` for non-invasive verification.

## How to use

1. Double-click `WatchdogControlCenter.exe`.
2. Use **Refresh** to confirm scripts and PowerShell are detected.
3. Use **Run Crash/Backup Sweep** or **Send Morning Brief Now** to execute one-off checks.
4. Use **Install / Repair Scheduled Tasks** when you want the scripts registered with Windows Task Scheduler. Approve the UAC prompt.

## Portable behavior

Keep the EXE in the same folder as these scripts:

- `Monitor-SystemCrash.ps1`
- `Send-MorningBrief.ps1`
- `SimpleAlert.ps1`
- `Deploy-Watchdog.bat`

If those scripts are not beside the EXE, the app falls back to `C:\Tools\Watchdog`. You can override this from a terminal:

```powershell
WatchdogControlCenter.exe --watchdog-dir "D:\Some\Other\Watchdog"
```

## Verification

From a terminal:

```powershell
WatchdogControlCenter.exe --self-test --self-test-log selftest.txt
```

A passing self-test checks that the scripts exist, PowerShell works, Tkinter can initialize, incidents are visible, and the log file is reachable.

## Security note

The existing PowerShell scripts contain SMTP addresses and app passwords. Treat this folder and the portable ZIP as private. Rotate those app passwords if the ZIP is shared outside your machine.
