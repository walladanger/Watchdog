# Warwick-Watchdog-Codex-App-0.6.2

Validated Windows release package for the Watchdog Codex App.

## Included changes

- Added real image-backed source markers to Timeline Replay and the Sources panel, beginning with an offline-embedded Windows Defender/Windows Security icon.
- Retained compact text badges as a safe fallback for sources that do not yet have a registered icon.
- Added a prominent playback clock synchronized to the selected event rather than the computer's live clock.
- Playback time now shows the full date, local timezone, and wall-clock time down to milliseconds.
- Added a subtle active-playback indicator and clearer transport-control tooltips, keyboard hints, and accessibility labels.
- Preserved the dependency-free, loopback-only dashboard and offline operation.

## Validation

- 55 automated tests passed.
- ZIP structure verified with no compressed-data errors.
- SHA-256: `2f5e20777cb1454be15f33dfabdefb75aae9ee19879b27ef1c6347fa14f6f7bb`

Use `START-HERE-Warwick-Watchdog-Codex-App-0.6.2.cmd` from inside the ZIP and run it as Administrator.
