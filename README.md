# Watchdog

A Windows GUI and set of PowerShell scripts for system monitoring and email
notifications.

![CI](https://img.shields.io/github/actions/workflow/status/walladanger/Watchdog/build-watchdog-063.yml?branch=main&label=CI)
![Release](https://img.shields.io/github/v/release/walladanger/Watchdog)

<!-- SCREENSHOT PLACEHOLDER: hero image of Watchdog Control Center main window -->
_Screenshot coming soon._

## Features

- **Crash and Backup Scanning**: Runs `Monitor-SystemCrash.ps1` on demand to
  scan Windows crash and VSS/backup event IDs.
- **Morning Briefs**: Runs `Send-MorningBrief.ps1` to send configured daily
  briefs with a heartbeat check.
- **Test Alerts**: Executes `SimpleAlert.ps1` for manual email/SMS test alerts.
- **Task Deployment**: Launches `Deploy-Watchdog.bat` with elevated privileges
  to install or repair Windows scheduled tasks.
- **Log and Incident Viewer**: Displays `watchdog-history.log` and parses local
  `*Incident-*.json` files.
- **Self-Testing Verification**: Includes non-invasive packaging checks via the
  `--self-test` CLI argument.

## Architecture

```mermaid
flowchart TD
    GUI[WatchdogControlCenter.exe]
    GUI -->|Executes| Monitor[Monitor-SystemCrash.ps1]
    GUI -->|Executes| Brief[Send-MorningBrief.ps1]
    GUI -->|Executes| Alert[SimpleAlert.ps1]
    GUI -->|Elevates| Deploy[Deploy-Watchdog.bat]

    Monitor -->|Writes| IncidentLogs[Crash/Backup Incident JSON files]
    Brief -->|Appends| HistoryLog[watchdog-history.log]

    GUI -->|Reads| IncidentLogs
    GUI -->|Reads| HistoryLog
```

The system centers around `WatchdogControlCenter.exe`, a Python Tkinter/PyQt6
based portable Windows GUI that orchestrates a suite of PowerShell monitoring
scripts. When executed, these scripts interact with Windows Event Logs and
VSS services, generating local JSON incident files and appending to a history
log, which the GUI then parses and displays.

## Quick start

Keep the executable in the same directory as the `.ps1` and `.bat` scripts.

Run the Control Center:

```powershell
.\WatchdogControlCenter.exe
```

Run a non-invasive self-test and output to a log:

```powershell
.\WatchdogControlCenter.exe --self-test --self-test-log .\selftest.txt
```

## Configuration

| Environment Variable / Config | Purpose | Default |
| --- | --- | --- |
| `WATCHDOG_DIR` | Overrides watchdog folder | Directory of executable |
| `Configure-Watchdog.ps1` | Setup script | N/A |

## Screenshots

<!-- SCREENSHOT PLACEHOLDER: hero image of Watchdog Control Center main window -->
_Screenshot coming soon._

## Roadmap

- Rotate every Gmail and Outlook app password that appeared in the original
  repository history.
- Merge the Control Center snapshot with the Watchdog Service MVP 0.2.0
  architecture.
- Add Sysmon installation, configuration, and verified event ingestion.
- Add chronological normalization, unified timeline, replay, and pre-crash
  correlation views.
- Add automated tests for the GUI and PowerShell scripts.

## License & credits

No explicit license provided.

- For detailed GUI documentation, see
  [Watchdog Control Center Docs](docs/watchdog-control-center.md).
- See the [Take-Home README](TAKE_HOME_README.md) for package specific
  information.
