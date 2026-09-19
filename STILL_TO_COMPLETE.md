# Watchdog Control Center — Still to Complete

## Urgent before live use

- Rotate every Gmail and Outlook app password that appeared in the original repository history.
- Replace placeholder sender/recipient values locally; move all credentials to Windows Credential Manager or another encrypted secret store.
- Remove or rewrite the exposed credentials from Git history if the repository will ever be shared.
- Fix the VSS remediation value: PowerShell `Set-Service -StartupType` must use `Automatic`, not `Automatically`.

## Functional work

- Merge the newer Control Center snapshot with the broader Watchdog Service MVP 0.2.0 architecture instead of maintaining two separate implementations.
- Add Sysmon installation/configuration and verified Sysmon event ingestion to the Control Center build.
- Add TrueNAS, router, syslog, network-device, and remote-source collection to the GUI.
- Add chronological normalization, unified timeline, replay, and pre-crash correlation views.
- Add service health, collector health, queue/database health, and last-success timestamps.
- Add notification settings UI, test results, retry/backoff, and delivery history.
- Add configurable remediation policies, approval gates, rollback, and a full audit trail.
- Add Windows service lifecycle controls and clear installed/running/stopped indicators.
- Add exportable incident bundles with relevant logs, dumps, configuration, and timestamps.
- Add retention controls, database maintenance, log rotation, and disk-space safeguards.

## Quality and release work

- Add automated tests for the GUI and PowerShell scripts.
- Run the compiled Windows build on Windows 11 with and without administrator rights.
- Verify scheduled tasks across reboot, sleep/resume, and user logoff.
- Code-sign the executable and installer.
- Add version metadata, an application icon, checksums, and release notes.
- Add a proper installer/uninstaller with upgrade and rollback behavior.
- Add accessibility, clearer onboarding, plain-language explanations, and error recovery guidance.

