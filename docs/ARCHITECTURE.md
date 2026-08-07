# Architecture

Warwick Watchdog v1.2.2 is split into small layers:

```mermaid
flowchart LR
  Providers["GPU providers<br/>NVML, nvidia-smi, AMD Windows sensors, generic CIM"] --> Model["Vendor-neutral hardware model"]
  Model --> Collector["Adaptive telemetry collector"]
  Events["Windows Event Log<br/>WHEA, TDR, reset, Xid"] --> Collector
  Collector --> Queue["Backpressure write queue"]
  Queue --> SQLite["SQLite WAL database"]
  Collector --> API["REST + WebSocket API"]
  API --> Dashboard["Responsive dashboard"]
  API --> Exports["Versioned raw exports<br/>TXT, PDF, CSV, Word"]
  SQLite --> Freeze["Crash freeze frames"]
  Events --> Freeze
  API --> Tray["PySide6 tray client"]
```

## Provider strategy

NVIDIA uses persistent NVML first to avoid repeated subprocess polling. If NVML is unavailable or fails, the provider degrades to `nvidia-smi`. AMD uses Windows CIM for identity, optional LibreHardwareMonitor/OpenHardwareMonitor WMI sensors for live telemetry, and Windows Event Log for timeout/reset/WHEA/crash/device disappearance correlation. Generic CIM gives identity-only fallback on unsupported systems.

## Stable identities and roles

GPU index is not treated as identity. Stable IDs are built from UUID, PCI/PNP identity, or provider-specific hardware identity. Automatic role inference favors:

- AMD with display-driver events as `display`
- NVIDIA with GPU processes or utilization as `compute`
- single-GPU systems with both driver events and compute load as `mixed`
- quiet hardware as `standby`
- configured exclusions as `ignored`

Advanced overrides live in `hardware_overrides` and do not disable Automatic Mode.

## Sampling profiles

- `low_overhead`: 180 second interval for quiet or high-host-load periods.
- `balanced`: 90 second interval for normal operation on systems where NVML/provider calls are non-trivial.
- `forensic`: 0.5 second interval during incidents or manual/event-triggered bursts.

The collector self-profiles every sample and stores collection latency, estimated CPU overhead, queue depth, missed samples, dropped writes, provider health, and rolling buffer size.

## Persistence

SQLite is opened with WAL mode and `synchronous=NORMAL`. Normal telemetry is queued and batch-written. Critical incidents, WHEA/display resets, driver failures, forensic bursts, and shutdown trigger immediate flushes and pre-crash buffer preservation.

## Crash freeze frames and exports

The Raw dashboard panel calls `/api/export/raw` for versioned TXT, PDF, CSV, and Word exports. The crash freeze-frame workflow calls `/api/crashes/freeze-frame`, which correlates the latest Windows crash marker with nearby System log events, nearest Watchdog telemetry before/after the marker, active incidents, provider health, and a plain-language summary. Freeze frames are persisted in SQLite migration v4 and exported as a versioned bundle.

Repeated critical events are still flushed, but forensic-buffer preservation is throttled by reason so one duplicated driver event cannot create unbounded database growth.
