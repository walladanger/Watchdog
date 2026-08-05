# Warwick Watchdog

Warwick Watchdog v1.2 is a Windows-focused hardware forensics collector for GPU-heavy local AI workstations. It keeps the original portable control-center scripts in place and adds a structured collector service, REST/WebSocket API, PySide6 tray app, responsive dashboard, SQLite WAL persistence, adaptive sampling, and test fixtures.

## What is new in v1.2

- NVIDIA monitoring uses persistent NVML through `pynvml` and automatically falls back to `nvidia-smi`.
- AMD monitoring discovers Windows AMD adapters and optional LibreHardwareMonitor/OpenHardwareMonitor sensors, then correlates AMD display-driver, WHEA, reset, timeout, crash, and disappearance events.
- GPU records are normalized into a vendor-neutral schema with stable IDs and inferred roles: display, compute, mixed, standby, or ignored.
- Adaptive profiles support low-overhead, balanced, and forensic sampling, including event-triggered 250–500 ms burst capture.
- SQLite runs in WAL mode with batched normal writes, immediate critical flushes, retention controls, and migrations for v1/v1.1 databases.
- The dashboard is API-backed and defaults to plain-language summaries with expandable Standard, Verbose, Forensic, and Raw views.
- The tray UI is a client, not the collector; closing it does not stop the service.

## Quick start

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -U pip
.\.venv\Scripts\python -m pip install -e ".[test]"
copy config.example.json config.json
.\.venv\Scripts\python -m warwick_watchdog.api
```

Open <http://127.0.0.1:8765>.

Run the tray UI in a second terminal:

```powershell
.\.venv\Scripts\python -m warwick_watchdog.tray
```

## Safety and secrets

No notification password is stored in source. Use environment variables:

```powershell
$env:WATCHDOG_SMTP_SENDER="you@example.com"
$env:WATCHDOG_SMTP_PASSWORD="app-password"
```

## Validation

```powershell
python -m compileall warwick_watchdog
pytest
python scripts\benchmark_overhead.py --samples 20
python scripts\smoke_test.py
python scripts\package_release.py
```

Physical GPU validation is still required for AMD hotspot/fan/power availability, mixed AMD-display/NVIDIA-compute role inference, NVML throttle masks, and real Xid/TDR/WHEA correlation.

